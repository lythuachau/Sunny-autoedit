from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .audio_analysis import detect_audible_onset_us
from .capcut_sfx_catalog import CapCutSfxCatalogScanner, build_catalog_profile
from .config import AgentSettings
from .custom_sfx_library import CustomSfxLibraryScanner, build_custom_sfx_profile
from .extractor import DraftExtractor
from .schemas import StyleId, TrainResponse
from .utils import json_fingerprint, median, replace_file_atomic, semantic_terms


class StyleTrainer:
    def __init__(
        self,
        settings: AgentSettings,
        extractor: DraftExtractor | None = None,
    ):
        self.settings = settings
        self.extractor = extractor or DraftExtractor()

    def train(
        self,
        draft_root: str | Path | None = None,
        dataset_path: str | Path | None = None,
        model_path: str | Path | None = None,
        rebuild_dataset: bool = True,
    ) -> TrainResponse:
        self.settings.ensure_directories()
        dataset = (
            Path(dataset_path or self.settings.dataset_path).expanduser().resolve()
        )
        model = Path(model_path or self.settings.model_path).expanduser().resolve()
        root = Path(draft_root or self.settings.draft_root).expanduser().resolve()
        warnings: list[str] = []

        if rebuild_dataset or not dataset.exists():
            dataset_result = self.extractor.build_dataset(root, dataset)
            warnings.extend(dataset_result.warnings)

        records = self._read_dataset(dataset)
        if not records:
            raise RuntimeError(f"No labeled training drafts found in: {dataset}")

        catalog_assets: list[dict[str, Any]] = []
        catalog_asset_count = 0
        previous_catalog: dict[str, Any] = {}
        if self.settings.sfx_catalog_path.is_file():
            try:
                previous_catalog = CapCutSfxCatalogScanner.load(
                    self.settings.sfx_catalog_path
                )
            except (OSError, ValueError):
                previous_catalog = {}
        try:
            catalog_result = CapCutSfxCatalogScanner(
                self.settings.capcut_cache_root
            ).scan(
                dataset,
                self.settings.sfx_catalog_path,
            )
            warnings.extend(catalog_result.warnings)
            catalog = CapCutSfxCatalogScanner.load(catalog_result.output_path)
            catalog_assets = catalog.get("assets", [])
            previous_assets = previous_catalog.get("assets", [])
            if not catalog_assets and previous_assets:
                catalog_assets = previous_assets
                self._write_catalog(
                    self.settings.sfx_catalog_path,
                    previous_catalog,
                )
                warnings.append(
                    "CapCut SFX scan returned no assets; preserved "
                    f"{len(previous_assets)} assets from the previous catalog"
                )
            catalog_asset_count = len(catalog_assets)
        except (OSError, ValueError) as exc:
            warnings.append(f"CapCut SFX catalog was not updated: {exc}")

        custom_sfx_assets: list[dict[str, Any]] = []
        custom_sfx_asset_count = 0
        previous_custom_catalog: dict[str, Any] = {}
        if self.settings.custom_sfx_catalog_path.is_file():
            try:
                previous_custom_catalog = CustomSfxLibraryScanner.load(
                    self.settings.custom_sfx_catalog_path
                )
            except (OSError, ValueError):
                previous_custom_catalog = {}
        try:
            custom_sfx_result = CustomSfxLibraryScanner(
                self.settings.custom_sfx_root
            ).scan(self.settings.custom_sfx_catalog_path)
            warnings.extend(custom_sfx_result.warnings)
            custom_sfx_catalog = CustomSfxLibraryScanner.load(
                custom_sfx_result.output_path
            )
            custom_sfx_assets = custom_sfx_catalog.get("assets", [])
            previous_custom_assets = previous_custom_catalog.get("assets", [])
            if not custom_sfx_assets and previous_custom_assets:
                custom_sfx_assets = previous_custom_assets
                self._write_catalog(
                    self.settings.custom_sfx_catalog_path,
                    previous_custom_catalog,
                )
                warnings.append(
                    "Custom SFX scan returned no assets; preserved "
                    f"{len(previous_custom_assets)} assets from the previous catalog"
                )
            custom_sfx_asset_count = len(custom_sfx_assets)
        except (OSError, ValueError) as exc:
            warnings.append(f"Custom SFX library was not updated: {exc}")

        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for record in records:
            label = record.get("label") or {}
            style_id = label.get("style_id")
            if style_id:
                grouped[str(style_id)].append(record)

        profiles: dict[str, dict[str, Any]] = {}
        for style in StyleId:
            style_records = grouped.get(style.value, [])
            if not style_records:
                warnings.append(f"No training drafts for {style.value}")
                continue
            profile = self._build_profile(style, style_records)
            profile["capcut_sfx_catalog"] = build_catalog_profile(
                catalog_assets,
                profile.get("sfx_library", {}),
            )
            profile["custom_sfx_library"] = build_custom_sfx_profile(
                custom_sfx_assets,
                profile.get("sfx_library", {}),
            )
            profiles[style.value] = profile
            if len(style_records) < 10:
                warnings.append(
                    f"{style.value} has only {len(style_records)} drafts; contextual "
                    "probabilities will use stronger deterministic fallbacks"
                )

        artifact: dict[str, Any] = {
            "schema_version": 1,
            "created_at": datetime.now(UTC).isoformat(),
            "dataset_path": str(dataset),
            "trained_drafts": len(records),
            "style_counts": {
                style: len(style_records) for style, style_records in grouped.items()
            },
            "profiles": profiles,
            "capcut_sfx_catalog": {
                "path": str(self.settings.sfx_catalog_path.resolve()),
                "asset_count": catalog_asset_count,
            },
            "custom_sfx_library": {
                "path": str(self.settings.custom_sfx_catalog_path.resolve()),
                "library_root": str(self.settings.custom_sfx_root.resolve()),
                "asset_count": custom_sfx_asset_count,
            },
            "warnings": warnings,
        }
        artifact["model_fingerprint"] = json_fingerprint(artifact)
        model.parent.mkdir(parents=True, exist_ok=True)
        temporary = model.with_suffix(model.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(artifact, handle, ensure_ascii=False, separators=(",", ":"))
        replace_file_atomic(temporary, model)

        return TrainResponse(
            model_path=str(model),
            model_fingerprint=artifact["model_fingerprint"],
            trained_drafts=len(records),
            style_counts=artifact["style_counts"],
            warnings=warnings,
            sfx_catalog_assets=catalog_asset_count,
            custom_sfx_assets=custom_sfx_asset_count,
        )

    @staticmethod
    def _write_catalog(path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        replace_file_atomic(temporary, path)

    @staticmethod
    def load_model(path: str | Path) -> dict[str, Any]:
        model_path = Path(path).expanduser().resolve()
        if not model_path.exists():
            raise FileNotFoundError(f"Trained model not found: {model_path}")
        with model_path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
        if not isinstance(value.get("profiles"), dict):
            raise ValueError(f"Invalid style model: {model_path}")
        return value

    def _build_profile(
        self,
        style: StyleId,
        records: list[dict[str, Any]],
    ) -> dict[str, Any]:
        unique_records = records
        approved_records = [
            record
            for record in unique_records
            if bool((record.get("human_approval") or {}).get("approved"))
        ]
        target_records = approved_records or unique_records
        draft_count = len(unique_records)
        effective_draft_weight = sum(
            max(int(record.get("training_weight", 1) or 1), 1)
            for record in unique_records
        )
        records = [
            record
            for record in unique_records
            for _ in range(max(int(record.get("training_weight", 1) or 1), 1))
        ]
        style_channel = {
            StyleId.channel_a_vanitosa: "A",
            StyleId.channel_a_tiso_montserrat: "A",
            StyleId.channel_b_little_things: "B",
            StyleId.channel_c_tiso_linotte: "C",
        }[style]
        expected_font = (
            "linotte" if style == StyleId.channel_c_tiso_linotte else "montserrat"
        )
        durations_minutes = [
            max(float(record["summary"].get("duration_us", 0)) / 60_000_000, 0.01)
            for record in target_records
        ]
        sfx_counts = [
            int(record["summary"].get("sfx_count", 0)) for record in target_records
        ]
        sfx_per_minute = [
            count / duration for count, duration in zip(sfx_counts, durations_minutes)
        ]
        per_draft_text_animation_rates = [
            (
                sum(
                    bool(observation.get("animation_keys"))
                    for observation in record.get("text_observations", [])
                )
                / max(len(record.get("text_observations", [])), 1)
            )
            for record in target_records
        ]
        per_draft_highlight_rates = [
            (
                sum(
                    bool(observation.get("highlights"))
                    for observation in record.get("text_observations", [])
                )
                / max(len(record.get("text_observations", [])), 1)
            )
            for record in target_records
        ]
        target_text_observations = [
            observation
            for record in target_records
            for observation in record.get("text_observations", [])
        ]
        target_loop_animation_count = sum(
            animation.get("phase") == "loop"
            for observation in target_text_observations
            for animation in observation.get("animations", [])
        )

        text_total = 0
        text_animated = 0
        highlighted_text_segments = 0
        highlight_ranges = 0
        highlight_phrase_counts: Counter[str] = Counter()
        highlight_term_counts: Counter[str] = Counter()
        context_counts: dict[str, Counter[str]] = defaultdict(Counter)
        text_style_counts: Counter[str] = Counter()
        animation_counts: Counter[str] = Counter()
        animation_durations: dict[str, list[int]] = defaultdict(list)
        animation_templates: dict[str, dict[str, Any]] = {}
        text_style_templates: dict[str, dict[str, Any]] = {}

        sfx_template_counts: Counter[str] = Counter()
        sfx_category_counts: Counter[str] = Counter()
        sfx_durations: dict[str, list[int]] = defaultdict(list)
        sfx_volumes: dict[str, list[float]] = defaultdict(list)
        sfx_templates: dict[str, dict[str, Any]] = {}
        anchor_category_counts: dict[str, Counter[str]] = defaultdict(Counter)
        anchor_offsets: dict[str, list[int]] = defaultdict(list)
        anchor_manual_nudges: dict[str, list[int]] = defaultdict(list)
        sfx_audible_onsets: dict[str, int] = {}
        sfx_manual_nudges: dict[str, list[int]] = defaultdict(list)
        text_start_context_counts: dict[str, Counter[str]] = defaultdict(Counter)
        text_start_context_categories: dict[str, Counter[str]] = defaultdict(Counter)
        text_term_counts: dict[str, Counter[str]] = defaultdict(Counter)
        text_term_categories: dict[str, Counter[str]] = defaultdict(Counter)
        text_start_category_counts: Counter[str] = Counter()
        text_sfx_animation_counts: Counter[str] = Counter()
        text_sfx_category_animations: dict[str, Counter[str]] = defaultdict(Counter)
        per_draft_text_start_rates: list[float] = []
        text_start_positive_segments = 0

        music_counts: Counter[str] = Counter()
        music_durations: dict[str, list[int]] = defaultdict(list)
        music_volumes: dict[str, list[float]] = defaultdict(list)
        music_templates: dict[str, dict[str, Any]] = {}

        color_counts: Counter[str] = Counter()
        color_templates: dict[str, dict[str, Any]] = {}
        total_video_segments = 0
        colored_video_segments = 0

        audio_effect_counts: Counter[str] = Counter()
        audio_effect_templates: dict[str, dict[str, Any]] = {}

        for record in records:
            templates = record.get("templates", {})
            human_approval = record.get("human_approval") or {}
            allow_loop_animations = bool(human_approval.get("approved")) and not bool(
                human_approval.get("exclude_loop_animations", True)
            )
            positive_text_segments: dict[str, list[str]] = defaultdict(list)
            for sfx_observation in record.get("sfx_observations", []):
                anchor = sfx_observation.get("anchor") or {}
                if anchor.get("type") != "text_start" or not anchor.get("segment_id"):
                    continue
                positive_text_segments[str(anchor["segment_id"])].append(
                    str(sfx_observation.get("category", "other"))
                )
            record_texts = record.get("text_observations", [])
            per_draft_text_start_rates.append(
                len(positive_text_segments) / max(len(record_texts), 1)
            )
            text_start_positive_segments += len(positive_text_segments)

            for observation in record.get("text_observations", []):
                text_total += 1
                animated = bool(observation.get("animation_keys"))
                text_animated += int(animated)
                highlights = observation.get("highlights", [])
                highlighted_text_segments += int(bool(highlights))
                highlight_ranges += len(highlights)
                for highlight in highlights:
                    phrase = str(highlight.get("text", "")).strip()
                    if len(phrase) < 2:
                        continue
                    highlight_phrase_counts[phrase] += 1
                    for term in semantic_terms(phrase):
                        highlight_term_counts[term] += 1
                style_key = str(observation.get("text_style_key", ""))
                if style_key:
                    text_style_counts[style_key] += 1
                    template = templates.get("text_styles", {}).get(style_key)
                    if template:
                        text_style_templates.setdefault(style_key, template)
                context_key = self._text_context_key(observation)
                context_counts[context_key]["total"] += 1
                context_counts[context_key]["animated"] += int(animated)
                segment_id = str(observation.get("segment_id", ""))
                categories = positive_text_segments.get(segment_id, [])
                has_text_start_sfx = bool(categories)
                text_start_context_counts[context_key]["total"] += 1
                text_start_context_counts[context_key]["positive"] += int(
                    has_text_start_sfx
                )
                for category in categories:
                    text_start_category_counts[category] += 1
                    text_start_context_categories[context_key][category] += 1
                for term in semantic_terms(observation.get("text", "")):
                    text_term_counts[term]["total"] += 1
                    text_term_counts[term]["positive"] += int(has_text_start_sfx)
                    for category in categories:
                        text_term_categories[term][category] += 1
                for animation in observation.get("animations", []):
                    if animation.get("phase") == "loop" and not allow_loop_animations:
                        continue
                    key = str(animation.get("key", ""))
                    if not key:
                        continue
                    animation_counts[key] += 1
                    animation_durations[key].append(
                        int(animation.get("duration_us", 0) or 0)
                    )
                    template = templates.get("animations", {}).get(key)
                    if template:
                        animation_templates.setdefault(key, template)
                    if has_text_start_sfx and animation.get("phase") == "in":
                        text_sfx_animation_counts[key] += 1
                        for category in set(categories):
                            text_sfx_category_animations[category][key] += 1

            for observation in record.get("sfx_observations", []):
                key = str(observation.get("template_key", ""))
                category = str(observation.get("category", "other"))
                if not key:
                    continue
                sfx_template_counts[key] += 1
                sfx_category_counts[category] += 1
                sfx_durations[key].append(int(observation.get("duration_us", 0) or 0))
                sfx_volumes[key].append(float(observation.get("volume", 1) or 0))
                template = templates.get("sfx", {}).get(key)
                if template:
                    sfx_templates.setdefault(key, template)
                    audio_material = template.get("audio_material", {})
                    audio_path = str(audio_material.get("path", "")).strip()
                    audio_duration_us = int(audio_material.get("duration", 0) or 0)
                    audible_onset_us = detect_audible_onset_us(
                        audio_path,
                        audio_duration_us if audio_duration_us > 0 else None,
                    )
                    if audible_onset_us is not None:
                        sfx_audible_onsets.setdefault(key, audible_onset_us)
                anchor = observation.get("anchor") or {}
                anchor_type = str(anchor.get("type", "timeline"))
                anchor_offset_us = int(anchor.get("offset_us", 0) or 0)
                anchor_category_counts[anchor_type][category] += 1
                anchor_offsets[anchor_type].append(anchor_offset_us)
                if key in sfx_audible_onsets:
                    manual_nudge_us = anchor_offset_us + sfx_audible_onsets[key]
                    anchor_manual_nudges[anchor_type].append(manual_nudge_us)
                    sfx_manual_nudges[key].append(manual_nudge_us)

            for observation in record.get("music_observations", []):
                key = str(observation.get("template_key", ""))
                if not key:
                    continue
                music_counts[key] += 1
                music_durations[key].append(int(observation.get("duration_us", 0) or 0))
                music_volumes[key].append(float(observation.get("volume", 1) or 0))
                template = templates.get("music", {}).get(key)
                if template:
                    music_templates.setdefault(key, template)

            total_video_segments += int(
                record["summary"].get("segment_counts", {}).get("video", 0)
            )
            for observation in record.get("color_observations", []):
                colored_video_segments += 1
                for key in observation.get("template_keys", []):
                    color_counts[key] += 1
                    template = templates.get("colors", {}).get(key)
                    if template:
                        color_templates.setdefault(key, template)

            for observation in record.get("audio_effect_observations", []):
                key = str(observation.get("template_key", ""))
                if not key:
                    continue
                audio_effect_counts[key] += 1
                template = templates.get("audio_effects", {}).get(key)
                if template:
                    audio_effect_templates.setdefault(key, template)

        text_style_key = self._select_text_style(
            text_style_counts, text_style_templates, expected_font
        )
        limited_animation_keys = [
            key
            for key, _ in animation_counts.most_common(64)
            if key in animation_templates
        ]
        limited_sfx_keys: list[str] = []
        per_category: Counter[str] = Counter()
        for key, _ in sfx_template_counts.most_common():
            template = sfx_templates.get(key)
            if not template or not self._audio_template_source_exists(template):
                continue
            category = str(template.get("category", "other"))
            if per_category[category] >= 8 or len(limited_sfx_keys) >= 64:
                continue
            limited_sfx_keys.append(key)
            per_category[category] += 1

        music_key = next(
            (
                key
                for key, _ in music_counts.most_common()
                if key in music_templates
                and self._audio_template_source_exists(music_templates[key])
            ),
            next(
                (
                    key
                    for key, _ in music_counts.most_common()
                    if key in music_templates
                ),
                "",
            ),
        )
        limited_color_keys = [
            key for key, _ in color_counts.most_common(16) if key in color_templates
        ]
        limited_audio_effect_keys = [
            key
            for key, _ in audio_effect_counts.most_common(16)
            if key in audio_effect_templates
        ]
        limited_text_terms = [
            term
            for term, _ in sorted(
                text_term_counts.items(),
                key=lambda item: (
                    item[1]["positive"],
                    item[1]["total"],
                ),
                reverse=True,
            )
            if text_term_counts[term]["positive"] > 0
        ][:1500]
        human_feedback = self._human_feedback_profile(unique_records)
        semantic_preferences = human_feedback.pop("semantic_preferences")
        semantic_preferences.update(
            {
                "highlight_target_probability": median(per_draft_highlight_rates),
                "highlight_examples": [
                    phrase for phrase, _ in highlight_phrase_counts.most_common(40)
                ],
                "highlight_terms": [
                    term for term, _ in highlight_term_counts.most_common(80)
                ],
            }
        )

        return {
            "style_id": style.value,
            "public_channel": style_channel,
            "draft_count": draft_count,
            "effective_draft_weight": effective_draft_weight,
            "human_approved_draft_count": sum(
                bool(record.get("human_approval")) for record in unique_records
            ),
            "expected_font_family": expected_font,
            "target_sfx_per_minute": median(sfx_per_minute),
            "target_sfx_per_draft": median(sfx_counts),
            "text_animation_probability": median(per_draft_text_animation_rates),
            "loop_animation_probability": target_loop_animation_count
            / max(len(target_text_observations), 1),
            "highlight_profile": {
                "target_probability": median(per_draft_highlight_rates),
                "color": "#ffec17",
                "highlighted_text_segments": highlighted_text_segments,
                "highlight_ranges": highlight_ranges,
                "top_phrases": {
                    phrase: count
                    for phrase, count in highlight_phrase_counts.most_common(80)
                },
                "top_terms": {
                    term: count
                    for term, count in highlight_term_counts.most_common(160)
                },
            },
            "human_feedback": human_feedback,
            "semantic_preferences": semantic_preferences,
            "text_context_stats": {
                key: dict(counts) for key, counts in context_counts.items()
            },
            "text_style": {
                "key": text_style_key,
                "template": text_style_templates.get(text_style_key, {}),
                "count": text_style_counts.get(text_style_key, 0),
            },
            "text_style_library": {
                key: {
                    "template": template,
                    "count": text_style_counts.get(key, 0),
                }
                for key, template in text_style_templates.items()
            },
            "text_position": {
                "x": median(
                    [
                        float(item.get("position_x", 0) or 0)
                        for item in target_text_observations
                    ]
                ),
                "y": median(
                    [
                        float(item.get("position_y", 0) or 0)
                        for item in target_text_observations
                    ]
                ),
                "scale_x": median(
                    [
                        float(item.get("scale_x", 1) or 1)
                        for item in target_text_observations
                    ],
                    1,
                ),
                "scale_y": median(
                    [
                        float(item.get("scale_y", 1) or 1)
                        for item in target_text_observations
                    ],
                    1,
                ),
            },
            "animation_library": {
                key: {
                    "count": animation_counts[key],
                    "duration_us": int(median(animation_durations[key], 500_000)),
                    "template": animation_templates[key],
                }
                for key in limited_animation_keys
            },
            "text_sfx_animation_counts": {
                key: text_sfx_animation_counts[key]
                for key in limited_animation_keys
                if text_sfx_animation_counts[key]
            },
            "text_sfx_category_animations": {
                category: {
                    key: counts[key] for key in limited_animation_keys if counts[key]
                }
                for category, counts in text_sfx_category_animations.items()
            },
            "sfx_category_counts": dict(sfx_category_counts),
            "sfx_anchor_categories": {
                key: dict(counts) for key, counts in anchor_category_counts.items()
            },
            "sfx_anchor_offsets_us": {
                key: int(median(values)) for key, values in anchor_offsets.items()
            },
            "sfx_anchor_manual_nudges_us": {
                key: int(median(values)) for key, values in anchor_manual_nudges.items()
            },
            "text_start_sfx_probability": median(per_draft_text_start_rates),
            "text_start_context_stats": {
                key: dict(counts) for key, counts in text_start_context_counts.items()
            },
            "text_start_context_categories": {
                key: dict(counts)
                for key, counts in text_start_context_categories.items()
            },
            "text_start_category_counts": dict(text_start_category_counts),
            "text_sfx_terms": {
                term: {
                    "total": text_term_counts[term]["total"],
                    "positive": text_term_counts[term]["positive"],
                    "categories": dict(text_term_categories[term]),
                }
                for term in limited_text_terms
            },
            "sfx_library": {
                key: {
                    "count": sfx_template_counts[key],
                    "duration_us": int(median(sfx_durations[key], 500_000)),
                    "volume": median(sfx_volumes[key], 0.5),
                    "category": sfx_templates[key].get("category", "other"),
                    "template": sfx_templates[key],
                    **(
                        {"audible_onset_us": sfx_audible_onsets[key]}
                        if key in sfx_audible_onsets
                        else {}
                    ),
                    **(
                        {"manual_nudge_us": int(median(sfx_manual_nudges[key]))}
                        if sfx_manual_nudges[key]
                        and abs(int(median(sfx_manual_nudges[key]))) <= 250_000
                        else {}
                    ),
                }
                for key in limited_sfx_keys
            },
            "music": {
                "key": music_key,
                "duration_us": int(median(music_durations.get(music_key, []))),
                "volume": median(music_volumes.get(music_key, []), 0.2),
                "template": music_templates.get(music_key, {}),
            },
            "color_application_probability": colored_video_segments
            / max(total_video_segments, 1),
            "color_library": {
                key: {
                    "count": color_counts[key],
                    "template": color_templates[key],
                }
                for key in limited_color_keys
            },
            "audio_effect_probability": sum(audio_effect_counts.values())
            / max(
                sum(
                    int(record["summary"].get("segment_counts", {}).get("audio", 0))
                    for record in records
                ),
                1,
            ),
            "audio_effect_library": {
                key: {
                    "count": audio_effect_counts[key],
                    "template": audio_effect_templates[key],
                }
                for key in limited_audio_effect_keys
            },
            "training_summary": {
                "text_segments": text_total,
                "animated_text_segments": text_animated,
                "sfx_observations": sum(sfx_template_counts.values()),
                "music_observations": sum(music_counts.values()),
                "colored_video_segments": colored_video_segments,
                "audio_effect_observations": sum(audio_effect_counts.values()),
                "text_start_sfx_segments": text_start_positive_segments,
                "highlighted_text_segments": highlighted_text_segments,
                "highlight_ranges": highlight_ranges,
            },
        }

    @staticmethod
    def _human_feedback_profile(
        records: list[dict[str, Any]],
    ) -> dict[str, Any]:
        capitalization_actions: Counter[str] = Counter()
        highlight_actions: Counter[str] = Counter()
        sfx_actions: Counter[str] = Counter()
        category_changes: Counter[str] = Counter()
        excluded_content_changes = 0
        capitalization_examples: list[dict[str, Any]] = []
        sfx_changes: list[dict[str, Any]] = []
        sfx_additions: list[dict[str, Any]] = []
        sfx_removals: list[dict[str, Any]] = []

        for record in records:
            corrections = record.get("human_corrections") or {}
            excluded_content_changes += int(
                corrections.get("excluded_content_changes", 0) or 0
            )
            for item in corrections.get("capitalization", []):
                action = str(item.get("action", "other"))
                capitalization_actions[action] += 1
                if len(capitalization_examples) < 40:
                    capitalization_examples.append(
                        {
                            "before": str(item.get("before", "")),
                            "after": str(item.get("after", "")),
                            "action": action,
                        }
                    )
            for item in corrections.get("highlights", []):
                highlight_actions[str(item.get("action", "other"))] += 1
            for item in corrections.get("sfx", []):
                action = str(item.get("action", "other"))
                sfx_actions[action] += 1
                planned = [str(value) for value in item.get("planned_categories", [])]
                final = [str(value) for value in item.get("final_categories", [])]
                if action == "changed":
                    category_changes[
                        f"{'+'.join(planned) or 'none'}->{'+'.join(final) or 'none'}"
                    ] += 1
                    if len(sfx_changes) < 40:
                        sfx_changes.append(
                            {
                                "text": str(item.get("text", "")),
                                "planned": planned,
                                "final": final,
                            }
                        )
                elif action == "added" and len(sfx_additions) < 40:
                    sfx_additions.append(
                        {
                            "text": str(item.get("text", "")),
                            "final": final,
                        }
                    )
                elif action == "removed" and len(sfx_removals) < 30:
                    sfx_removals.append(
                        {
                            "text": str(item.get("text", "")),
                            "planned": planned,
                        }
                    )

        return {
            "capitalization_actions": dict(capitalization_actions),
            "highlight_actions": dict(highlight_actions),
            "sfx_actions": dict(sfx_actions),
            "sfx_category_changes": dict(category_changes),
            "excluded_content_changes": excluded_content_changes,
            "semantic_preferences": {
                "capitalization_examples": capitalization_examples,
                "sfx_changes": sfx_changes,
                "sfx_additions": sfx_additions,
                "sfx_removals": sfx_removals,
            },
        }

    @staticmethod
    def _select_text_style(
        counts: Counter[str],
        templates: dict[str, dict[str, Any]],
        expected_font: str,
    ) -> str:
        preferred = [
            key
            for key, _ in counts.most_common()
            if templates.get(key, {}).get("font_family") == expected_font
        ]
        if preferred:
            return preferred[0]
        return counts.most_common(1)[0][0] if counts else ""

    @staticmethod
    def _text_context_key(observation: dict[str, Any]) -> str:
        return "|".join(
            [
                str(observation.get("duration_bucket", "")),
                str(observation.get("word_bucket", "")),
                str(observation.get("position_bucket", "")),
                f"q{int(bool(observation.get('has_question')))}",
                f"e{int(bool(observation.get('has_exclamation')))}",
            ]
        )

    @staticmethod
    def _read_dataset(path: Path) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        with path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    value = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Invalid JSONL at {path}:{line_number}: {exc}"
                    ) from exc
                if value.get("label"):
                    records.append(value)
        return records

    @staticmethod
    def _audio_template_source_exists(template: dict[str, Any]) -> bool:
        value = str(template.get("audio_material", {}).get("path", ""))
        return not value or Path(value).exists()
