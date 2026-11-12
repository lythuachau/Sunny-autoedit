from __future__ import annotations

import json
from collections import Counter
from copy import deepcopy
from pathlib import Path
from typing import Any

from .config import AgentSettings
from .draft_store import DraftStore
from .human_feedback import HumanCorrectionBuilder, HumanFeedbackRegistry
from .labeling import StyleLabeler
from .schemas import DatasetBuildResponse, DraftSummary
from .utils import (
    bucket,
    json_fingerprint,
    normalize_text,
    path_name,
    replace_file_atomic,
    semantic_terms,
    timerange,
)


TEXT_STYLE_FIELDS = {
    "alignment",
    "autoAdaptCanvasEnabled",
    "background_alpha",
    "background_color",
    "background_fill",
    "background_height",
    "background_horizontal_offset",
    "background_round_radius",
    "background_style",
    "background_vertical_offset",
    "background_width",
    "bold_width",
    "border_alpha",
    "border_color",
    "border_mode",
    "border_width",
    "fixed_height",
    "fixed_width",
    "font_category_id",
    "font_category_name",
    "font_id",
    "font_name",
    "font_path",
    "font_resource_id",
    "font_size",
    "font_source_platform",
    "font_team_id",
    "font_third_resource_id",
    "font_title",
    "font_url",
    "fonts",
    "global_alpha",
    "has_shadow",
    "initial_scale",
    "italic_degree",
    "letter_spacing",
    "line_max_width",
    "line_spacing",
    "shadow_alpha",
    "shadow_angle",
    "shadow_color",
    "shadow_distance",
    "shadow_point",
    "shadow_smoothing",
    "text_alpha",
    "text_color",
    "text_size",
    "style_name",
    "underline",
    "underline_offset",
    "underline_width",
    "use_effect_default_color",
}

COLOR_TYPES = {
    "brightness",
    "temperature",
    "contrast",
    "highlight",
    "saturation",
    "shadow",
    "white",
    "black",
    "tone",
    "light_sensation",
    "filter",
    "sharpen",
    "smart_color_adjust",
}

SFX_CATEGORY_PATTERNS = {
    "whoosh": ("whoosh", "swoosh", "swish", "transition"),
    "pop": ("pop", "blob", "bubble"),
    "ding": ("ding", "bell", "notification", "xylophone"),
    "impact": ("impact", "punch", "hit", "boom"),
    "laugh": ("laugh", "giggle"),
    "awkward_pause": ("awkward", "cricket"),
    "eating": ("eat", "munch", "bite", "chew"),
    "cash": ("cash", "money", "register"),
    "cartoon": ("cartoon", "comedy", "comical"),
}

HIGHLIGHT_COLOR = "#ffec17"
TEXT_START_ANCHOR_WINDOW_US = 250_000


class DraftExtractor:
    def __init__(
        self,
        store: DraftStore | None = None,
        labeler: StyleLabeler | None = None,
        settings: AgentSettings | None = None,
    ):
        self.store = store or DraftStore()
        self.labeler = labeler or StyleLabeler()
        self.settings = settings or AgentSettings()
        self.human_feedback = HumanFeedbackRegistry(self.settings.human_approvals_path)
        self.correction_builder = HumanCorrectionBuilder()

    def summarize(self, draft_path: str | Path) -> DraftSummary:
        content_path, content = self.store.load(draft_path)
        record = self.extract_content(
            self.store.draft_dir_for_content(content_path),
            content,
        )
        return DraftSummary.model_validate(record["summary"])

    def extract(self, draft_path: str | Path) -> dict[str, Any]:
        content_path, content = self.store.load(draft_path)
        draft_dir = self.store.draft_dir_for_content(content_path)
        record = self.extract_content(
            draft_dir,
            content,
        )
        return self._apply_human_feedback(record, draft_dir)

    def extract_content(
        self,
        draft_dir: Path,
        content: dict[str, Any],
    ) -> dict[str, Any]:
        from .draft_inspection import active_content, inspect_content
        inventory = inspect_content(content)
        content = active_content(content)
        materials = content.get("materials", {})
        index = self._material_index(materials)
        style = self.labeler.label(content)
        fonts = self.labeler.font_counts(content)
        music_keys = sorted(self.labeler.music_keys(content))

        templates: dict[str, dict[str, Any]] = {
            "text_styles": {},
            "animations": {},
            "sfx": {},
            "music": {},
            "colors": {},
            "audio_effects": {},
        }
        text_observations: list[dict[str, Any]] = []
        highlight_observations: list[dict[str, Any]] = []
        sfx_observations: list[dict[str, Any]] = []
        color_observations: list[dict[str, Any]] = []
        audio_effect_observations: list[dict[str, Any]] = []
        music_observations: list[dict[str, Any]] = []

        track_counts: Counter[str] = Counter()
        segment_counts: Counter[str] = Counter()
        transitions = 0
        text_animations = 0
        video_animations = 0
        video_effects = 0
        active_colors = 0
        audio_effects = 0
        sfx_count = 0

        text_events = self._text_events(content, index)
        video_events = self._video_events(content)

        for track in content.get("tracks", []):
            track_type = str(track.get("type", "unknown"))
            track_counts[track_type] += 1
            segments = track.get("segments", [])
            segment_counts[track_type] += len(segments)
            if track_type == "effect":
                video_effects += len(segments)

            for segment_index, segment in enumerate(segments):
                references = [
                    index[reference]
                    for reference in segment.get("extra_material_refs", [])
                    if reference in index
                ]
                transitions += sum(
                    category == "transitions" for category, _ in references
                )

                if track_type == "text":
                    observation, template_data = self._extract_text(
                        segment,
                        segment_index,
                        len(segments),
                        index,
                        references,
                    )
                    if observation:
                        text_observations.append(observation)
                        for highlight in observation.get("highlights", []):
                            highlight_observations.append(
                                {
                                    "segment_id": observation["segment_id"],
                                    "material_id": observation["material_id"],
                                    "text": observation["text"],
                                    **highlight,
                                }
                            )
                        templates["text_styles"].update(template_data["text_styles"])
                        templates["animations"].update(template_data["animations"])
                        text_animations += len(observation["animation_keys"])
                elif track_type == "video":
                    animation_count = sum(
                        len(item.get("animations", []))
                        for category, item in references
                        if category == "material_animations"
                    )
                    video_animations += animation_count
                    color_keys: list[str] = []
                    for category, item in references:
                        if category != "effects" or not self._is_active_color(item):
                            continue
                        key = self._color_key(item)
                        templates["colors"].setdefault(key, deepcopy(item))
                        color_keys.append(key)
                    if color_keys:
                        active_colors += len(color_keys)
                        color_observations.append(
                            {
                                "segment_id": str(segment.get("id", "")),
                                "template_keys": color_keys,
                            }
                        )
                elif track_type == "audio":
                    audio = self._material_for_segment(segment, index, "audios")
                    if not audio:
                        continue
                    audio_kind = self._audio_kind(audio, segment, music_keys)
                    if audio_kind == "sfx":
                        sfx_count += 1
                        observation, key, bundle = self._extract_audio_bundle(
                            track,
                            segment,
                            audio,
                            references,
                            draft_dir,
                            text_events,
                            video_events,
                            index,
                            kind="sfx",
                        )
                        sfx_observations.append(observation)
                        templates["sfx"].setdefault(key, bundle)
                    elif audio_kind == "music":
                        observation, key, bundle = self._extract_audio_bundle(
                            track,
                            segment,
                            audio,
                            references,
                            draft_dir,
                            text_events,
                            video_events,
                            index,
                            kind="music",
                        )
                        music_observations.append(observation)
                        templates["music"].setdefault(key, bundle)

                    for category, item in references:
                        if category != "audio_effects":
                            continue
                        key = self._audio_effect_key(item)
                        templates["audio_effects"].setdefault(key, deepcopy(item))
                        audio_effect_observations.append(
                            {
                                "segment_id": str(segment.get("id", "")),
                                "template_key": key,
                                "audio_kind": audio_kind,
                            }
                        )
                        audio_effects += 1

        summary = DraftSummary(
            draft_path=str(draft_dir),
            duration_us=int(content.get("duration", 0) or 0),
            track_counts=dict(track_counts),
            segment_counts=dict(segment_counts),
            music=music_keys,
            font_counts=dict(fonts),
            sfx_count=sfx_count,
            text_animation_count=text_animations,
            video_animation_count=video_animations,
            transition_count=transitions,
            video_effect_count=inventory["active_resource_counts"].get("video_effects", 0),
            audio_effect_count=inventory["active_resource_counts"].get("audio_effects", 0),
            active_color_adjustment_count=active_colors,
            detected_style=style,
        )
        return {
            "schema_version": 1,
            "draft_path": str(draft_dir),
            "draft_name": draft_dir.name,
            "draft_content_id": str(content.get("id", "")),
            "label": style.model_dump(mode="json") if style else None,
            "summary": summary.model_dump(mode="json"),
            "text_observations": text_observations,
            "highlight_observations": highlight_observations,
            "sfx_observations": sfx_observations,
            "music_observations": music_observations,
            "color_observations": color_observations,
            "audio_effect_observations": audio_effect_observations,
            "templates": templates,
        }

    def build_dataset(
        self,
        draft_root: str | Path,
        output_path: str | Path,
    ) -> DatasetBuildResponse:
        output = Path(output_path).expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        records: list[dict[str, Any]] = []
        corrections: list[dict[str, Any]] = []
        warnings: list[str] = []
        parsed = 0
        skipped = 0
        style_counts: Counter[str] = Counter()

        for draft_dir in self.store.iter_drafts(draft_root):
            if normalize_text(draft_dir.name) == "backup":
                continue
            try:
                record = self.extract(draft_dir)
                parsed += 1
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                skipped += 1
                warnings.append(f"{draft_dir.name}: {exc}")
                continue
            if not record.get("label"):
                continue
            style_id = record["label"]["style_id"]
            style_counts[style_id] += 1
            records.append(record)
            if record.get("human_corrections"):
                corrections.append(
                    {
                        "draft_name": record["draft_name"],
                        "style_id": style_id,
                        "training_weight": int(record.get("training_weight", 1)),
                        **record["human_corrections"],
                    }
                )

        temporary = output.with_suffix(output.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            for record in records:
                handle.write(
                    json.dumps(record, ensure_ascii=False, separators=(",", ":"))
                )
                handle.write("\n")
        replace_file_atomic(temporary, output)
        corrections_path = self.settings.human_corrections_path
        corrections_path.parent.mkdir(parents=True, exist_ok=True)
        corrections_temporary = corrections_path.with_suffix(
            corrections_path.suffix + ".tmp"
        )
        with corrections_temporary.open(
            "w",
            encoding="utf-8",
            newline="\n",
        ) as handle:
            for correction in corrections:
                handle.write(
                    json.dumps(
                        correction,
                        ensure_ascii=False,
                        separators=(",", ":"),
                    )
                )
                handle.write("\n")
        replace_file_atomic(corrections_temporary, corrections_path)

        return DatasetBuildResponse(
            output_path=str(output),
            parsed_drafts=parsed,
            labeled_drafts=len(records),
            skipped_drafts=skipped,
            style_counts=dict(style_counts),
            warnings=warnings,
        )

    def _extract_text(
        self,
        segment: dict[str, Any],
        segment_index: int,
        segment_count: int,
        index: dict[str, tuple[str, dict[str, Any]]],
        references: list[tuple[str, dict[str, Any]]],
    ) -> tuple[dict[str, Any] | None, dict[str, dict[str, Any]]]:
        material = self._material_for_segment(segment, index, "texts")
        if not material:
            return None, {"text_styles": {}, "animations": {}}
        text = self._text_value(material)
        start, duration = timerange(segment)
        clip = segment.get("clip") or {}
        transform = clip.get("transform") or {}
        scale = clip.get("scale") or {}
        style_template = self._text_style_template(material)
        style_key = f"text:{json_fingerprint(style_template)[:20]}"
        highlights = self._highlight_ranges(material, text)
        animation_keys: list[str] = []
        animation_templates: dict[str, dict[str, Any]] = {}
        animation_details: list[dict[str, Any]] = []
        for category, item in references:
            if category != "material_animations":
                continue
            for animation in item.get("animations", []):
                phase = str(animation.get("type", "in"))
                key = self._animation_key(animation)
                animation_keys.append(key)
                animation_details.append(
                    {
                        "key": key,
                        "phase": phase,
                        "duration_us": int(animation.get("duration", 0) or 0),
                    }
                )
                animation_templates.setdefault(
                    key,
                    {
                        "container": deepcopy(item),
                        "selected_animation": deepcopy(animation),
                    },
                )
        return (
            {
                "segment_id": str(segment.get("id", "")),
                "material_id": str(segment.get("material_id", "")),
                "start_us": start,
                "duration_us": duration,
                "text": text,
                "recognize_text": str(material.get("recognize_text", "")),
                "operation_type": int(material.get("operation_type", 0) or 0),
                "word_count": len(text.split()),
                "character_count": len(text),
                "has_question": "?" in text,
                "has_exclamation": "!" in text,
                "duration_bucket": bucket(duration / 1_000_000, [0.6, 1.2, 2.0, 3.5]),
                "word_bucket": bucket(len(text.split()), [2, 5, 9, 15]),
                "position_bucket": bucket(
                    segment_index / max(segment_count - 1, 1),
                    [0.1, 0.35, 0.65, 0.9],
                ),
                "font_family": self.labeler.detect_font_family(material).value,
                "text_style_key": style_key,
                "position_x": float(transform.get("x", 0) or 0),
                "position_y": float(transform.get("y", 0) or 0),
                "scale_x": float(scale.get("x", 1) or 1),
                "scale_y": float(scale.get("y", 1) or 1),
                "animation_keys": animation_keys,
                "animations": animation_details,
                "highlights": highlights,
            },
            {
                "text_styles": {style_key: style_template},
                "animations": animation_templates,
            },
        )

    def _extract_audio_bundle(
        self,
        track: dict[str, Any],
        segment: dict[str, Any],
        audio: dict[str, Any],
        references: list[tuple[str, dict[str, Any]]],
        draft_dir: Path,
        text_events: list[dict[str, Any]],
        video_events: list[dict[str, Any]],
        index: dict[str, tuple[str, dict[str, Any]]],
        kind: str,
    ) -> tuple[dict[str, Any], str, dict[str, Any]]:
        start, duration = timerange(segment)
        resource = str(audio.get("resource_id") or audio.get("music_id") or "")
        normalized_name = normalize_text(
            audio.get("name") or path_name(str(audio.get("path", "")))
        )
        if kind == "sfx":
            category = self._sfx_category(normalized_name)
            key = f"sfx:{resource or normalized_name}:{category}"
        else:
            category = next(
                (
                    music
                    for music in ("vanitosa", "little_things", "tiso")
                    if music.replace("_", " ") in normalized_name
                ),
                normalized_name,
            )
            key = f"music:{resource or normalized_name}:{category}"

        anchor = self._nearest_anchor(start, text_events, video_events)
        referenced_materials: list[dict[str, Any]] = []
        for reference in segment.get("extra_material_refs", []):
            if reference not in index:
                continue
            material_category, item = index[reference]
            referenced_materials.append(
                {"category": material_category, "material": deepcopy(item)}
            )

        track_template = {
            key_name: deepcopy(value)
            for key_name, value in track.items()
            if key_name not in {"id", "segments", "name"}
        }
        bundle = {
            "source_draft_path": str(draft_dir),
            "track_template": track_template,
            "audio_material": deepcopy(audio),
            "segment_template": deepcopy(segment),
            "referenced_materials": referenced_materials,
            "category": category,
        }
        observation = {
            "start_us": start,
            "duration_us": duration,
            "relative_position": start / max(int(duration or 0) + start, 1),
            "template_key": key,
            "category": category,
            "volume": float(segment.get("volume", 1) or 0),
            "anchor": anchor,
        }
        return observation, key, bundle

    def _text_events(
        self,
        content: dict[str, Any],
        index: dict[str, tuple[str, dict[str, Any]]],
    ) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        for track in content.get("tracks", []):
            if track.get("type") != "text":
                continue
            for segment in track.get("segments", []):
                material = self._material_for_segment(segment, index, "texts")
                start, duration = timerange(segment)
                text = self._text_value(material or {})
                events.append(
                    {
                        "type": "text_start",
                        "time_us": start,
                        "segment_id": str(segment.get("id", "")),
                        "word_bucket": bucket(len(text.split()), [2, 5, 9, 15]),
                        "has_question": "?" in text,
                        "has_exclamation": "!" in text,
                        "text": text,
                        "normalized_text": normalize_text(text),
                        "semantic_terms": semantic_terms(text),
                    }
                )
                events.append(
                    {
                        "type": "text_end",
                        "time_us": start + duration,
                        "segment_id": str(segment.get("id", "")),
                        "word_bucket": bucket(len(text.split()), [2, 5, 9, 15]),
                        "has_question": "?" in text,
                        "has_exclamation": "!" in text,
                        "text": text,
                        "normalized_text": normalize_text(text),
                        "semantic_terms": semantic_terms(text),
                    }
                )
        return events

    def _video_events(self, content: dict[str, Any]) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        for track in content.get("tracks", []):
            if track.get("type") != "video":
                continue
            for segment in track.get("segments", []):
                start, _ = timerange(segment)
                events.append(
                    {
                        "type": "video_cut",
                        "time_us": start,
                        "segment_id": str(segment.get("id", "")),
                    }
                )
        return events

    @staticmethod
    def _nearest_anchor(
        time_us: int,
        text_events: list[dict[str, Any]],
        video_events: list[dict[str, Any]],
    ) -> dict[str, Any]:
        nearby_text_starts = [
            event
            for event in text_events
            if event.get("type") == "text_start"
            and abs(int(event["time_us"]) - time_us) <= TEXT_START_ANCHOR_WINDOW_US
        ]
        if nearby_text_starts:
            nearest = min(
                nearby_text_starts,
                key=lambda event: abs(int(event["time_us"]) - time_us),
            )
            anchor = deepcopy(nearest)
            anchor["offset_us"] = time_us - int(nearest["time_us"])
            anchor.pop("time_us", None)
            return anchor

        candidates = text_events + video_events
        if not candidates:
            return {"type": "timeline", "offset_us": time_us}
        nearest = min(candidates, key=lambda event: abs(event["time_us"] - time_us))
        if abs(nearest["time_us"] - time_us) > 1_500_000:
            return {"type": "timeline", "offset_us": time_us}
        anchor = deepcopy(nearest)
        anchor["offset_us"] = time_us - nearest["time_us"]
        anchor.pop("time_us", None)
        return anchor

    @staticmethod
    def _highlight_ranges(
        material: dict[str, Any],
        text: str,
    ) -> list[dict[str, Any]]:
        try:
            content = json.loads(material.get("content") or "{}")
        except (TypeError, json.JSONDecodeError):
            return []
        highlights: list[dict[str, Any]] = []
        for style in content.get("styles") or []:
            color = DraftExtractor._style_color_hex(style)
            if color != HIGHLIGHT_COLOR:
                continue
            value_range = style.get("range") or []
            if not isinstance(value_range, list) or len(value_range) < 2:
                continue
            start = max(int(value_range[0] or 0), 0)
            end = min(max(int(value_range[1] or 0), start), len(text))
            if end <= start:
                continue
            highlights.append(
                {
                    "start": start,
                    "end": end,
                    "text": text[start:end],
                    "color": color,
                }
            )
        return highlights

    @staticmethod
    def _style_color_hex(style: dict[str, Any]) -> str:
        color = (
            ((style.get("fill") or {}).get("content") or {}).get("solid") or {}
        ).get("color")
        if not isinstance(color, list) or len(color) < 3:
            return ""
        channels = [max(0, min(round(float(value) * 255), 255)) for value in color[:3]]
        return "#" + "".join(f"{channel:02x}" for channel in channels)

    def _apply_human_feedback(
        self,
        record: dict[str, Any],
        draft_dir: Path,
    ) -> dict[str, Any]:
        approval = self.human_feedback.find(draft_dir.name)
        if not approval:
            return record

        approved_content: dict[str, Any] | None = None
        if approval.approved_draft_path:
            approved_path = Path(approval.approved_draft_path).expanduser().resolve()
            content_path, approved_content = self.store.load(approved_path)
            approved_dir = self.store.draft_dir_for_content(content_path)
            record = self.extract_content(approved_dir, approved_content)
            record["draft_name"] = approval.draft_name
            record["draft_path"] = str(approved_dir)

        public_channel = (
            "C"
            if approval.style_id.value.startswith("channel_c")
            else "B"
            if approval.style_id.value.startswith("channel_b")
            else "A"
        )
        record["label"] = {
            "style_id": approval.style_id.value,
            "public_channel": public_channel,
            "confidence": 1.0,
            "evidence": ["human_approved", f"locked_style={approval.style_id.value}"],
            "warnings": [],
        }
        record["training_weight"] = approval.training_weight
        record["human_approval"] = {
            "approved": True,
            "source_draft_name": approval.source_draft_name,
            "approved_draft_path": approval.approved_draft_path,
            "style_id": approval.style_id.value,
            "training_weight": approval.training_weight,
            "exclude_loop_animations": approval.exclude_loop_animations,
            "exclude_music_tail": approval.exclude_music_tail,
            "learn_text_content_changes": approval.learn_text_content_changes,
            "learn_video_changes": approval.learn_video_changes,
        }

        if approval.exclude_loop_animations:
            self._remove_loop_animations(record)
        if not approval.learn_video_changes:
            record["color_observations"] = []
            record["templates"]["colors"] = {}
            record["summary"]["active_color_adjustment_count"] = 0
        if approval.exclude_music_tail:
            if approved_content is None:
                _, approved_content = self.store.load(draft_dir)
            self._trim_music_to_video_end(record, approved_content)

        feedback_warnings: list[str] = []
        source_dir = draft_dir.parent / approval.source_draft_name
        try:
            source_path, source_content = self.store.load(source_dir)
            source_record = self.extract_content(
                self.store.draft_dir_for_content(source_path),
                source_content,
            )
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            source_record = {
                "draft_path": str(source_dir),
                "text_observations": [],
            }
            feedback_warnings.append(f"Không đọc được draft nguồn: {exc}")

        ai_decisions: dict[str, dict[str, Any]] = {}
        cache_path = self.settings.context_cache_dir / approval.ai_cache_file
        if approval.ai_cache_file:
            try:
                with cache_path.open("r", encoding="utf-8") as handle:
                    cache = json.load(handle)
                ai_decisions = {
                    str(key): value
                    for key, value in (cache.get("results") or {}).items()
                    if isinstance(value, dict)
                }
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                feedback_warnings.append(f"Không đọc được AI cache: {exc}")

        corrections = self.correction_builder.build(
            source_record,
            record,
            ai_decisions,
        )
        corrections["ai_cache_path"] = str(cache_path)
        corrections["learn_text_content_changes"] = approval.learn_text_content_changes
        corrections["warnings"] = feedback_warnings
        record["human_corrections"] = corrections
        return record

    @staticmethod
    def _trim_music_to_video_end(
        record: dict[str, Any],
        content: dict[str, Any],
    ) -> None:
        video_end_us = max(
            (
                sum(timerange(segment))
                for track in content.get("tracks", [])
                if track.get("type") == "video"
                for segment in track.get("segments", [])
            ),
            default=0,
        )
        if video_end_us <= 0:
            return

        trimmed_music = []
        for observation in record.get("music_observations", []):
            start_us = int(observation.get("start_us", 0) or 0)
            duration_us = min(
                int(observation.get("duration_us", 0) or 0),
                max(video_end_us - start_us, 0),
            )
            if duration_us <= 0:
                continue
            trimmed_music.append({**observation, "duration_us": duration_us})
        record["music_observations"] = trimmed_music
        record["summary"]["duration_us"] = min(
            int(record["summary"].get("duration_us", video_end_us) or video_end_us),
            video_end_us,
        )

    @staticmethod
    def _remove_loop_animations(record: dict[str, Any]) -> None:
        for observation in record.get("text_observations", []):
            animations = [
                item
                for item in observation.get("animations", [])
                if item.get("phase") != "loop"
            ]
            observation["animations"] = animations
            observation["animation_keys"] = [
                str(item.get("key", "")) for item in animations if item.get("key")
            ]
        animation_templates = record.get("templates", {}).get("animations", {})
        record["templates"]["animations"] = {
            key: value
            for key, value in animation_templates.items()
            if ":loop:" not in key
        }
        record["summary"]["text_animation_count"] = sum(
            len(item.get("animation_keys", []))
            for item in record.get("text_observations", [])
        )

    def _text_style_template(self, material: dict[str, Any]) -> dict[str, Any]:
        fields = {
            key: deepcopy(value)
            for key, value in material.items()
            if key in TEXT_STYLE_FIELDS
        }
        content_style: dict[str, Any] = {}
        try:
            content = json.loads(material.get("content") or "{}")
            styles = content.get("styles") or []
            if styles:
                content_style = deepcopy(styles[0])
                content_style.pop("range", None)
        except (TypeError, json.JSONDecodeError):
            pass
        return {
            "font_family": self.labeler.detect_font_family(material).value,
            "fields": fields,
            "content_style": content_style,
        }

    @staticmethod
    def _text_value(material: dict[str, Any]) -> str:
        try:
            content = json.loads(material.get("content") or "{}")
            if content.get("text"):
                return str(content["text"])
        except (TypeError, json.JSONDecodeError):
            pass
        return str(material.get("base_content") or material.get("recognize_text") or "")

    @staticmethod
    def _material_index(
        materials: dict[str, Any],
    ) -> dict[str, tuple[str, dict[str, Any]]]:
        return {
            str(item["id"]): (category, item)
            for category, items in materials.items()
            if isinstance(items, list)
            for item in items
            if isinstance(item, dict) and item.get("id")
        }

    @staticmethod
    def _material_for_segment(
        segment: dict[str, Any],
        index: dict[str, tuple[str, dict[str, Any]]],
        expected_category: str,
    ) -> dict[str, Any] | None:
        value = index.get(str(segment.get("material_id", "")))
        if value and value[0] == expected_category:
            return value[1]
        return None

    @staticmethod
    def _animation_key(animation: dict[str, Any]) -> str:
        phase = str(animation.get("type", "in"))
        identity = (
            animation.get("resource_id")
            or animation.get("id")
            or normalize_text(animation.get("name"))
        )
        return f"animation:{phase}:{identity}"

    @staticmethod
    def _color_key(item: dict[str, Any]) -> str:
        identity = {
            "type": item.get("type"),
            "resource_id": item.get("resource_id"),
            "effect_id": item.get("effect_id"),
            "value": item.get("value"),
            "name": item.get("name"),
            "adjust_params": item.get("adjust_params"),
        }
        return f"color:{json_fingerprint(identity)[:20]}"

    @staticmethod
    def _audio_effect_key(item: dict[str, Any]) -> str:
        identity = item.get("resource_id") or item.get("effect_id") or item.get("name")
        return f"audio_effect:{normalize_text(identity)}"

    @staticmethod
    def _is_active_color(item: dict[str, Any]) -> bool:
        item_type = normalize_text(item.get("type")).replace(" ", "_")
        if item_type not in COLOR_TYPES:
            return False
        if item_type == "filter":
            return bool(item.get("resource_id") or item.get("effect_id"))
        value = item.get("value")
        if isinstance(value, (int, float)) and abs(float(value)) > 1e-8:
            return True
        return bool(item.get("adjust_params"))

    @staticmethod
    def _audio_kind(
        audio: dict[str, Any],
        segment: dict[str, Any],
        music_keys: list[str],
    ) -> str:
        value = normalize_text(
            audio.get("name") or path_name(str(audio.get("path", "")))
        )
        if any(key.replace("_", " ") in value for key in music_keys):
            return "music"
        _, duration = timerange(segment)
        path_value = normalize_text(audio.get("path"))
        if audio.get("type") == "sound" or "sfx" in path_value or duration <= 5_000_000:
            return "sfx"
        return "other"

    @staticmethod
    def _sfx_category(name: str) -> str:
        for category, patterns in SFX_CATEGORY_PATTERNS.items():
            if any(pattern in name for pattern in patterns):
                return category
        return "other"
