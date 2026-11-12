from __future__ import annotations

import json
import shutil
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from config.settings import Settings
from core.draft_installer import rewrite_draft_paths
from core.keyframe_presets import build_keyframe_tracks, select_keyframe_preset

LogFn = Callable[[str], None]

BASE_DIR = Path(__file__).resolve().parent.parent
CAPCUT_MATE_DIR = BASE_DIR / "capcut-mate"
if str(CAPCUT_MATE_DIR) not in sys.path:
    sys.path.insert(0, str(CAPCUT_MATE_DIR))

from src.pyJianYingDraft import ScriptFile, TrackType  # type: ignore  # noqa: E402
from src.pyJianYingDraft.keyframe import KeyframeList, KeyframeProperty  # type: ignore  # noqa: E402
from src.pyJianYingDraft.metadata import TransitionType  # type: ignore  # noqa: E402
from src.pyJianYingDraft.video_segment import Transition  # type: ignore  # noqa: E402
from src.service.add_effects import add_effect_to_draft  # type: ignore  # noqa: E402


@dataclass
class EnhanceDraftOptions:
    draft_dir: str
    enable_effects: bool = True
    enable_transitions: bool = True
    enable_keyframes: bool = True
    preferred_effects: list[str] | None = None
    preferred_transitions: list[str] | None = None
    preferred_keyframes: list[str] | None = None
    channel: str = ""
    clone_name: str = ""


@dataclass
class EnhanceDraftResult:
    source_draft_dir: str
    enhanced_draft_dir: str
    segments: int
    effects_added: int
    transitions_added: int
    keyframes_added: int


class DraftEnhancer:
    def __init__(self, settings: Settings, log: Optional[LogFn] = None):
        self.settings = settings
        self.log = log or (lambda msg: None)

    def enhance(self, options: EnhanceDraftOptions) -> EnhanceDraftResult:
        source_dir = Path(options.draft_dir).resolve()
        source_content_path = source_dir / "draft_content.json"
        if not source_content_path.exists():
            raise FileNotFoundError(f"Khong tim thay draft_content.json trong: {source_dir}")

        clone_dir = self._clone_draft(source_dir, options)
        try:
            content_path = clone_dir / "draft_content.json"
            self._normalize_draft_content(content_path)
            script = ScriptFile.load_template(str(content_path))
            segments = self._visual_segments(script)
            if not segments:
                raise RuntimeError("Draft khong co segment hinh/video de them hieu ung.")

            effects_added = 0
            transitions_added = 0
            keyframes_added = 0

            if options.enable_effects:
                effects_added = self._add_effects(script, segments, options)
            if options.enable_transitions:
                transitions_added = self._add_transitions(script, segments, options)
            if options.enable_keyframes:
                keyframes_added = self._add_keyframes(segments, options)

            script.save()
            self._sync_active_timeline(clone_dir, content_path)
        except Exception:
            if clone_dir.exists():
                shutil.rmtree(clone_dir)
            self.log(f"[ENHANCE] Loi, da xoa clone chua hoan tat: {clone_dir}")
            raise

        self.log(
            f"[ENHANCE] Xong clone: {len(segments)} segment, {effects_added} effect, "
            f"{transitions_added} chuyen canh, {keyframes_added} keyframe."
        )
        return EnhanceDraftResult(
            source_draft_dir=str(source_dir),
            enhanced_draft_dir=str(clone_dir),
            segments=len(segments),
            effects_added=effects_added,
            transitions_added=transitions_added,
            keyframes_added=keyframes_added,
        )

    def _normalize_draft_content(self, content_path: Path) -> None:
        with content_path.open("r", encoding="utf-8") as f:
            content = json.load(f)

        changed = False
        if "fps" not in content:
            content["fps"] = 30.0
            changed = True
        if "duration" not in content:
            content["duration"] = self._detect_duration(content)
            changed = True
        content.setdefault("config", {})
        if "maintrack_adsorb" not in content["config"]:
            content["config"]["maintrack_adsorb"] = True
            changed = True
        content.setdefault("canvas_config", {})
        if "width" not in content["canvas_config"]:
            content["canvas_config"]["width"] = 1080
            changed = True
        if "height" not in content["canvas_config"]:
            content["canvas_config"]["height"] = 1920
            changed = True

        if changed:
            with content_path.open("w", encoding="utf-8") as f:
                json.dump(content, f, ensure_ascii=False, indent=4)
            self.log("[ENHANCE] Da bo sung metadata draft thieu: fps/config/canvas/duration.")

    @staticmethod
    def _detect_duration(content: dict) -> int:
        duration = 0
        for track in content.get("tracks", []):
            for segment in track.get("segments", []):
                target_timerange = segment.get("target_timerange") or {}
                start = int(target_timerange.get("start", 0) or 0)
                segment_duration = int(target_timerange.get("duration", 0) or 0)
                duration = max(duration, start + segment_duration)
        return duration

    def _clone_draft(self, source_dir: Path, options: EnhanceDraftOptions) -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        clone_base_name = self._build_clone_base_name(source_dir, options, stamp)
        clone_dir = source_dir.with_name(clone_base_name)
        suffix = 2
        while clone_dir.exists():
            clone_dir = source_dir.with_name(f"{clone_base_name}_{suffix}")
            suffix += 1

        try:
            shutil.copytree(source_dir, clone_dir)
            rewritten = rewrite_draft_paths(clone_dir, source_dir, clone_dir)
            self._assign_clone_identity(clone_dir)
        except Exception:
            if clone_dir.exists():
                shutil.rmtree(clone_dir)
            raise

        rewritten_count = sum(rewritten.values())
        self.log(f"[ENHANCE] Da tao clone: {clone_dir}")
        self.log(f"[ENHANCE] Da cap nhat {rewritten_count} duong dan noi bo trong clone.")
        return clone_dir

    @staticmethod
    def _build_clone_base_name(source_dir: Path, options: EnhanceDraftOptions, stamp: str) -> str:
        channel = options.channel.strip().upper()
        clone_name = options.clone_name.strip()
        if clone_name:
            return DraftEnhancer._safe_clone_name(f"{clone_name}_{stamp}")
        if channel:
            return DraftEnhancer._safe_clone_name(f"{source_dir.name}_channel_{channel}_enhanced_{stamp}")
        return f"{source_dir.name}_enhanced_{stamp}"

    @staticmethod
    def _safe_clone_name(value: str) -> str:
        invalid = '<>:"/' + '\\' + '|?*'
        cleaned = ''.join('_' if char in invalid or ord(char) < 32 else char for char in value).strip()
        while '__' in cleaned:
            cleaned = cleaned.replace('__', '_')
        return cleaned.strip(' ._') or 'draft_clone'

    @staticmethod
    def _assign_clone_identity(clone_dir: Path) -> None:
        meta_path = clone_dir / "draft_meta_info.json"
        if not meta_path.exists():
            return
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        now_us = time.time_ns() // 1_000
        meta["draft_id"] = str(uuid.uuid4()).upper()
        meta["draft_name"] = clone_dir.name
        meta["draft_fold_path"] = clone_dir.as_posix()
        meta["draft_root_path"] = str(clone_dir.parent)
        meta["draft_need_rename_folder"] = False
        meta["tm_draft_create"] = now_us
        meta["tm_draft_modified"] = now_us
        meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    def _sync_active_timeline(self, clone_dir: Path, content_path: Path) -> None:
        content = json.loads(content_path.read_text(encoding="utf-8"))
        timeline_id = str(content.get("id", "")).strip()
        if not timeline_id:
            return
        timeline_content_path = clone_dir / "Timelines" / timeline_id / "draft_content.json"
        if not timeline_content_path.exists():
            return
        shutil.copyfile(content_path, timeline_content_path)
        self.log(f"[ENHANCE] Da dong bo timeline dang hoat dong: {timeline_id}")

    @staticmethod
    def _visual_segments(script: ScriptFile) -> list:
        items = []
        tracks = list(script.tracks.values()) + list(getattr(script, "imported_tracks", []))
        for track in tracks:
            if getattr(track, "track_type", None) != TrackType.video:
                continue
            for seg in getattr(track, "segments", []):
                duration = getattr(seg, "duration", 0)
                if not duration and hasattr(seg, "target_timerange"):
                    duration = getattr(seg.target_timerange, "duration", 0)
                if duration > 0:
                    items.append(seg)
        items.sort(key=lambda x: getattr(x, "start", getattr(getattr(x, "target_timerange", None), "start", 0)))
        return items

    def _add_effects(self, script: ScriptFile, segments: list, options: EnhanceDraftOptions) -> int:
        pool = options.preferred_effects or self.settings.video_effects
        if not pool:
            return 0
        track_name = "autocapsync_effect_blueprint"
        script.add_track_ordered(track_type=TrackType.effect, track_name=track_name)
        added = 0
        for index, seg in enumerate(segments):
            effect = {
                "effect_title": pool[index % len(pool)],
                "start": int(seg.start),
                "end": int(seg.end),
            }
            try:
                add_effect_to_draft(script, track_name, effect)
                added += 1
            except Exception as exc:
                self.log(f"[WARN] Bo qua effect {effect['effect_title']}: {exc}")
        return added

    def _add_transitions(
        self,
        script: ScriptFile,
        segments: list,
        options: EnhanceDraftOptions,
    ) -> int:
        pool = options.preferred_transitions or self.settings.transitions
        if not pool or len(segments) < 2:
            return 0
        transition_map = {item.value.name: item for item in TransitionType}
        transition_ids = {
            item.get("id")
            for item in script.imported_materials.get("transitions", [])
            if isinstance(item, dict)
        }
        added = 0
        for index, seg in enumerate(segments[:-1]):
            name = pool[index % len(pool)]
            transition_type = transition_map.get(name)
            if transition_type is None:
                continue
            try:
                raw_data = getattr(seg, "raw_data", None)
                extra_refs = raw_data.get("extra_material_refs", []) if raw_data else []
                if any(ref in transition_ids for ref in extra_refs):
                    continue
                if hasattr(seg, "add_transition") and getattr(seg, "transition", None) is None:
                    seg.add_transition(transition_type, duration=self.settings.transition_duration_us)
                    transition = seg.transition
                elif raw_data is not None:
                    transition = Transition(
                        transition_type,
                        duration=self.settings.transition_duration_us,
                    )
                    raw_data.setdefault("extra_material_refs", []).append(transition.global_id)
                else:
                    continue
                script.materials.transitions.append(transition)
                transition_ids.add(transition.global_id)
                added += 1
            except Exception as exc:
                self.log(f"[WARN] Bo qua chuyen canh {name}: {exc}")
        return added

    def _add_keyframes(self, segments: list, options: EnhanceDraftOptions) -> int:
        total = 0
        preferred = options.preferred_keyframes or []
        for index, seg in enumerate(segments):
            dur = int(getattr(seg, "duration", 0))
            if dur <= 0 and hasattr(seg, "target_timerange"):
                dur = int(getattr(seg.target_timerange, "duration", 0))
            if dur <= 0:
                continue
            preset = select_keyframe_preset(preferred, index=index)
            tracks = build_keyframe_tracks(
                preset,
                dur,
                base_scale=self.settings.zoom_base_scale,
                zoom_in_scale=self.settings.zoom_in_scale,
                zoom_out_scale=self.settings.zoom_out_scale,
                zoom_in_ratio=self.settings.zoom_in_ratio,
                zoom_out_ratio=self.settings.zoom_out_ratio,
            )
            for property_value, points in tracks.items():
                keyframe_property = KeyframeProperty(property_value)
                total += self._add_keyframe_track(seg, keyframe_property, points)
        return total

    @staticmethod
    def _add_keyframe_track(
        segment,
        keyframe_property: KeyframeProperty,
        points: list[tuple[int, float]],
    ) -> int:
        if hasattr(segment, "add_keyframe"):
            for time_offset, value in points:
                segment.add_keyframe(keyframe_property, time_offset, value)
            return len(points)

        raw_data = getattr(segment, "raw_data", None)
        if raw_data is None:
            return 0
        keyframe_list = KeyframeList(keyframe_property)
        for time_offset, value in points:
            keyframe_list.add_keyframe(time_offset, value)
        common_keyframes = raw_data.setdefault("common_keyframes", [])
        raw_data["common_keyframes"] = [
            item
            for item in common_keyframes
            if item.get("property_type") != keyframe_property.value
        ]
        raw_data["common_keyframes"].append(keyframe_list.export_json())
        return len(points)
