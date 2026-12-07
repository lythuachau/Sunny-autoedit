from __future__ import annotations

import json
from dataclasses import replace

from .models import JewelryPlan
from .visual_models import (
    ObservationReference,
    TimelineClip,
    TimelineManifest,
    TimelineTrack,
    VisualRange,
    VoiceCue,
    timeline_time_us,
)

TRACKS = {
    ("video", "B-roll"): "video",
    ("audio", "Voice-over"): "voice",
    ("audio", "Music"): "music",
    ("text", "Captions"): "subtitle",
    ("video", "Logo"): "logo",
}


def preview_voice_source(source):
    auto = source.configuration.automation
    layers = [i for i in auto.voice.layers[:2] if i] if auto and auto.voice else []
    if len(layers) != 2:
        return source, False
    native = source.native
    voice = [
        t
        for t in native["tracks"]
        if (t.get("type"), t.get("name")) == ("audio", "Voice-over")
    ]
    if len(voice) != 1 or len(voice[0]["segments"]) != 1:
        raise ValueError("Không tìm được clip voice ghép hai lớp trong draft.")
    compound = voice[0]["segments"][0]
    references = set(compound.get("extra_material_refs") or [])
    sub = [
        d["draft"]
        for d in native["materials"].get("drafts", [])
        if d.get("id") in references and d.get("draft")
    ]
    if len(sub) != 1:
        raise ValueError("Voice ghép chưa có đúng một subdraft nguồn.")
    inner = [
        t for t in sub[0]["tracks"] if t.get("type") == "audio" and t.get("segments")
    ]
    if len(inner) != 1:
        raise ValueError("Không tìm được lớp giọng gốc trong clip ghép.")
    offset = compound["target_timerange"]["start"]
    segments = [
        s
        | {
            "target_timerange": s["target_timerange"]
            | {
                "start": s["target_timerange"]["start"] + offset,
            }
        }
        for s in inner[0]["segments"]
    ]
    outer_audio = native["materials"]["audios"]
    inner_ids = {s["material_id"] for s in segments}
    audios = [a for a in sub[0]["materials"]["audios"] if a["id"] in inner_ids]
    if {a["id"] for a in audios} != inner_ids or inner_ids & {
        a["id"] for a in outer_audio
    }:
        raise ValueError("Định danh giọng gốc xung đột với lớp âm thanh ngoài.")
    return replace(
        source,
        native=native
        | {
            "tracks": [
                t | {"segments": segments} if t is voice[0] else t
                for t in native["tracks"]
            ],
            "materials": native["materials"] | {"audios": [*outer_audio, *audios]},
        },
    ), True


def frame_at(microseconds: int) -> int:
    if type(microseconds) is not int or microseconds < 0:
        raise ValueError("Mốc native phải là số nguyên microsecond không âm.")
    return (microseconds * 30 + 500_000) // 1_000_000


def voice_cues(plan: JewelryPlan) -> list[VoiceCue]:
    cues = []
    for index, shot in enumerate(plan.shots):
        start = shot.target_start_us
        end = min(start + shot.duration_us, plan.audio.duration_us)
        proof = shot.source_evidence or {}
        text = plan.caption_script[
            proof.get("script_start", 0) : proof.get("script_end", 0)
        ]
        if not text.strip():
            text = " ".join(
                w.text for w in plan.audio.mapped_words if start <= w.start_us < end
            )
        cues.append(
            VoiceCue(
                cue_id=f"cue_{index + 1:04d}",
                audio_hash=plan.audio.source_hash,
                range=VisualRange(start_us=start, end_us=end),
                text=text.strip() or "Khoảng nghỉ (không có lời)",
            )
        )
    return cues


def native_manifest(
    job, plan, native: dict, media_for, *, draft_hash: str, inventory_hash: str
) -> TimelineManifest:
    from .validation import plan_fingerprint

    if (
        native.get("fps") != 30
        or native.get("canvas_config", {}).get("width") != 1080
        or native.get("canvas_config", {}).get("height") != 1920
    ):
        raise ValueError("Preview cần draft 1080×1920, 30fps đã kiểm chứng.")
    cues = voice_cues(plan)
    for group in ("texts", "audios", "videos"):
        ids = [part["id"] for part in native["materials"].get(group, [])]
        if len(ids) != len(set(ids)):
            raise ValueError("ID media native bị trùng; cần kiểm tra draft.")
    texts = {part["id"]: part for part in native["materials"].get("texts", [])}
    tracks = []
    for track in native.get("tracks", []):
        if not track.get("segments"):
            continue
        if track.get("type") == "sticker":
            continue
        kind = TRACKS.get((track.get("type"), track.get("name")))
        if kind is None:
            raise ValueError(
                "Draft có lớp chưa hỗ trợ; giữ draft, chưa mở preview cơ bản."
            )
        clips = []
        for index, segment in enumerate(track["segments"]):
            target = segment["target_timerange"]
            start = frame_at(target["start"])
            stop = frame_at(target["start"] + target["duration"])
            cue_ids = [
                cue.cue_id
                for cue in cues
                if cue.range.end_us > timeline_time_us(start)
                and cue.range.start_us < timeline_time_us(stop)
            ]
            values = {
                "clip_id": f"{kind}_{index + 1:04d}",
                "kind": "audio" if kind in {"voice", "music"} else kind,
                "start_frame": start,
                "frame_count": stop - start,
                "voice_cue_ids": cue_ids,
            }
            if kind == "subtitle":
                values["text"] = json.loads(texts[segment["material_id"]]["content"])[
                    "text"
                ]
            else:
                media = media_for(kind, segment["material_id"], index)
                values["media"] = media
                if kind != "logo":
                    source = segment["source_timerange"]
                    if (
                        segment.get("speed", 1) != 1
                        or abs(source["duration"] - target["duration"]) > 1
                    ):
                        raise ValueError("Preview cơ bản chưa hỗ trợ đổi tốc độ media.")
                    end = source["start"] + source["duration"]
                    if kind in {"voice", "music"} and end <= media.duration_us + 33_334:
                        end = min(end, media.duration_us)
                    values["source_range"] = VisualRange(
                        start_us=source["start"], end_us=end
                    )
            if kind == "video":
                if index >= len(plan.shots):
                    raise ValueError("Draft có thêm cảnh ngoài kế hoạch.")
                shot = plan.shots[index]
                if (
                    abs(target["start"] - timeline_time_us(start)) > 1
                    or abs(
                        target["start"] + target["duration"] - timeline_time_us(stop)
                    )
                    > 1
                    or abs(target["start"] - shot.target_start_us) > 1
                    or abs(target["duration"] - shot.duration_us) > 1
                    or values["media"].sha256 != shot.asset.sha256
                    or abs(values["source_range"].start_us - shot.source_start_us) > 1
                ):
                    raise ValueError("Cảnh native khác kế hoạch đã chốt.")
                proof = shot.source_evidence or {}
                candidate = (proof.get("visual") or {}).get("candidate") or {}
                values.update(
                    scene_id=f"scene_{index + 1:04d}",
                    review_state="needs_review",
                    observations=[
                        ObservationReference.model_validate(r)
                        for r in candidate.get("observations", [])
                    ],
                    review_reasons=[
                        "Chờ bổ sung nguồn."
                        if proof.get("placeholder")
                        else "Chưa có xác nhận riêng cho cảnh dựng này."
                    ],
                )
            if kind == "voice":
                if index >= len(plan.audio.spans):
                    raise ValueError("Voice native có thêm mối cắt ngoài kế hoạch.")
                span = plan.audio.spans[index]
                source = segment["source_timerange"]
                if (
                    max(
                        abs(source["start"] - span.source_start_us),
                        abs(source["duration"] - span.duration_us),
                        abs(target["start"] - span.target_start_us),
                        abs(target["duration"] - span.duration_us),
                    )
                    > 33_334
                ):
                    raise ValueError("Voice native lệch kế hoạch quá một frame.")
            clips.append(TimelineClip(**values))
        tracks.append(TimelineTrack(kind=kind, clips=clips))
    result = TimelineManifest(
        job_id=job.job_id,
        job_revision=job.revision,
        plan_fingerprint=plan_fingerprint(plan),
        draft_fingerprint=draft_hash,
        configuration_fingerprint=plan.configuration_fingerprint,
        source_scope_fingerprint=plan.source_scope_fingerprint,
        inventory_fingerprint=inventory_hash,
        voice_hash=plan.audio.source_hash,
        voice_duration_us=plan.audio.duration_us,
        duration_frames=frame_at(plan.audio.duration_us),
        cues=cues,
        tracks=tracks,
    )
    video = next(t for t in result.tracks if t.kind == "video")
    if len(video.clips) != len(plan.shots):
        raise ValueError("Draft thiếu cảnh so với kế hoạch.")
    voice = next(t for t in result.tracks if t.kind == "voice")
    if len(voice.clips) != len(plan.audio.spans):
        raise ValueError("Draft thiếu mối cắt voice so với kế hoạch.")
    return result
