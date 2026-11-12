from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from .applier import DraftPlanApplier
from .extractor import DraftExtractor
from .schemas import EditPlan
from .utils import json_fingerprint


def text_snapshot(content: dict) -> dict:
    materials = {str(item["id"]): item for item in content.get("materials", {}).get("texts", [])}
    return {
        str(segment["id"]): {
            "text": DraftExtractor._text_value(materials.get(str(segment.get("material_id")), {})).casefold(),
            "source": segment.get("source_timerange"), "target": segment.get("target_timerange"),
        }
        for track in content.get("tracks", []) if track.get("type") == "text"
        for segment in track.get("segments", [])
    }


def verify_clone(before: dict, after: dict, source_now: dict, plan: EditPlan, applied: dict) -> dict:
    expected_text = deepcopy(before)
    if plan.subtitle_plan is not None:
        from .subtitle_pipeline import append_subtitles
        from .style_configuration import ClipConfiguration
        append_subtitles(expected_text, plan.subtitle_plan, ClipConfiguration.model_validate(plan.configuration).subtitles)
    protected_tracks = lambda content: [track for track in content.get("tracks", []) if track.get("type") not in {"audio", "text"}]
    protected_materials = lambda content: {key: content.get("materials", {}).get(key) for key in (
        "videos", "video_effects", "filters", "transitions", "canvases",
    )}
    new_refs = DraftPlanApplier._unresolved_references(after) - DraftPlanApplier._unresolved_references(before)
    checks = {
        "source_unchanged": json_fingerprint(before) == json_fingerprint(source_now),
        "duration_unchanged": before.get("duration") == after.get("duration"),
        "video_and_other_tracks_unchanged": protected_tracks(before) == protected_tracks(after),
        "video_colors_materials_unchanged": protected_materials(before) == protected_materials(after),
        "text_content_and_timing_unchanged": text_snapshot(expected_text) == text_snapshot(after),
        "no_new_unresolved_refs": not new_refs,
    }
    expected = {"text_rewrites": len(plan.text_rewrites), "text_styles": len(plan.text_styles),
                "text_animations": len(plan.text_animations), "sfx": len(plan.sfx),
                "text_highlights": sum(bool(item.highlights) for item in plan.text_rewrites)}
    if plan.subtitle_plan is not None:
        expected["subtitles"] = len(plan.subtitle_plan.cues)
    checks["planned_actions_applied"] = all(applied.get(key, 0) == count for key, count in expected.items())
    checks["music_applied_if_planned"] = not plan.music or applied.get("music", 0) > 0
    segments = {str(item["id"]): item for track in after.get("tracks", []) for item in track.get("segments", [])}
    materials = {str(item["id"]): item for item in after.get("materials", {}).get("texts", [])}
    text_matches, highlight_matches = True, True
    for action in plan.text_rewrites:
        material = materials.get(str(segments.get(action.segment_id, {}).get("material_id")), {})
        text_matches = text_matches and DraftExtractor._text_value(material) == action.text
        payload = json.loads(material.get("content") or "{}")
        for highlight in action.highlights:
            expected_rgb = DraftPlanApplier._hex_to_rgb(highlight.color)
            ranges = [style.get("range", []) for style in payload.get("styles", [])
                      if style.get("fill", {}).get("content", {}).get("solid", {}).get("color") == expected_rgb]
            highlight_matches = highlight_matches and all(
                any(len(span) == 2 and span[0] <= index < span[1] for span in ranges)
                for index in range(highlight.start, highlight.end)
            )
    checks["planned_case_applied"] = text_matches
    checks["planned_highlight_ranges_applied"] = highlight_matches
    if plan.configuration:
        from .style_configuration import ClipConfiguration
        config = ClipConfiguration.model_validate(plan.configuration)
        expected_font = str(Path(config.typography.font_path).resolve()).replace("\\", "/")
        typography_matches = True
        for action in plan.text_rewrites:
            segment = segments[action.segment_id]
            material = materials[segment["material_id"]]
            styles = json.loads(material["content"]).get("styles", [])
            if config.typography.mode == "custom":
                typo = config.typography
                typography_matches &= bool(styles) and all(
                    style.get("font", {}).get("path") == expected_font and style.get("size") == typo.size
                    and style.get("strokes", [{}])[0].get("width") == typo.border_width
                    and style.get("shadows", [{}])[0].get("alpha") == typo.shadow_alpha for style in styles)
                typography_matches &= segment.get("clip", {}).get("transform") == {"x": typo.x, "y": typo.y}
        checks["configured_typography_applied"] = bool(typography_matches)
        untouched = deepcopy(before)
        if plan.remove_existing_sfx:
            DraftPlanApplier._remove_existing_sfx(untouched)
        permitted = set(config.music.replace_segment_ids) if plan.music else set()
        original_audio = [s for t in untouched.get("tracks", []) if t.get("type") == "audio" for s in t.get("segments", []) if s["id"] not in permitted]
        checks["unrequested_audio_unchanged"] = all(segments.get(s["id"]) == s for s in original_audio)
        before_materials = {m["id"]: m for m in before.get("materials", {}).get("texts", [])}
        rewritten = {a.segment_id for a in plan.text_rewrites}
        untouched_text = [s for t in before.get("tracks", []) if t.get("type") == "text" for s in t.get("segments", []) if s["id"] not in rewritten]
        checks["inactive_text_unchanged"] = all(segments.get(s["id"]) == s and materials.get(s["material_id"]) == before_materials.get(s["material_id"]) for s in untouched_text)
    return {
        "passed": all(checks.values()), "checks": checks,
        "expected": expected, "applied": applied, "new_unresolved_refs": sorted(new_refs),
        "visual_preview_verified": False, "audio_alignment_listened": False,
        "note": "Đã kiểm tra cấu trúc và dữ liệu. Cần nghe/xem trong CapCut để xác minh cảm quan.",
    }
