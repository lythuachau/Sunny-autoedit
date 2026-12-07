from __future__ import annotations

from .product_planning import is_nearest_source
from .timeline_native import TRACKS


def preview_description(source, manifest) -> dict:
    if source.configuration.automation is None:
        raise ValueError("Bài chưa có cấu hình preview đã đóng băng.")
    presentation = source.configuration.automation.presentation
    scenes = []
    for index, shot in enumerate(source.plan.shots):
        proof = shot.source_evidence or {}
        visual = proof.get("visual") or {}
        candidate = visual.get("candidate") or {}
        assessment = visual.get("assessment") or {}
        nearest = is_nearest_source(shot)
        scenes.append(
            {
                "scene_id": f"scene_{index + 1:04d}",
                "placeholder": proof.get("placeholder") is True,
                "rationale": shot.rationale
                if nearest
                else assessment.get("rationale", shot.rationale),
                "fit": assessment.get("fit", "insufficient_evidence"),
                "nearest": nearest,
                "evidence": assessment.get("evidence", []),
                "warnings": candidate.get("warnings", []),
            }
        )
    clips = {}
    for native_track in source.native["tracks"]:
        kind = TRACKS.get((native_track.get("type"), native_track.get("name")))
        track = next((t for t in manifest.tracks if t.kind == kind), None)
        if track is None:
            continue
        for clip, segment in zip(track.clips, native_track["segments"], strict=True):
            target = segment["target_timerange"]
            geometry = segment.get("clip") or {}
            if not isinstance(geometry, dict):
                raise TypeError("Bố cục video native chưa hợp lệ.")
            clips[clip.clip_id] = {
                "start_us": target["start"],
                "end_us": target["start"] + target["duration"],
                "gain": segment.get("volume", 1),
                "geometry": {
                    key: geometry[key]
                    for key in ("alpha", "flip", "rotation", "scale", "transform")
                    if key in geometry
                }
                if kind == "video"
                else None,
            }
    return {
        "schema": 1,
        "scope": "basic source preview; native effects and fonts are not reproduced",
        "width": 1080,
        "height": 1920,
        "captions": presentation.captions.appearance.model_dump(
            mode="json", exclude={"font_resource_id", "animations"}
        ),
        "logo": presentation.logo.model_dump(
            mode="json", exclude={"path", "sha256", "start_seconds", "duration_seconds"}
        ),
        "clips": clips,
        "scenes": scenes,
        "omits_stickers": any(
            t.get("type") == "sticker" and t.get("segments")
            for t in source.native["tracks"]
        ),
    }
