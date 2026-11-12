from __future__ import annotations

import math
import os
from pathlib import Path

from draft_ai_agent.draft_store import DraftStore

from .models import MixSettings
from .validation import draft_fingerprint

DEFAULT_MIX_REFERENCE = Path(
    os.environ.get(
        "SUNNY_MIX_REFERENCE",
        Path(__file__).resolve().parents[2] / "work" / "jewelry_mix_reference.json",
    )
)


def read_mix(project_path: Path) -> dict:
    fingerprint = draft_fingerprint(project_path)
    _, content = DraftStore().load(project_path)
    materials = {m["id"]: m for m in content.get("materials", {}).get("audios", [])}
    tracks = []
    for track in content.get("tracks", []):
        if track.get("type") != "audio":
            continue
        segments = []
        for segment in track.get("segments", []):
            volume = float(segment.get("volume", 1))
            if not math.isfinite(volume) or volume <= 0:
                raise ValueError(
                    "Mức âm bị mute/không hợp lệ; cần cấu hình riêng thay vì học gain"
                )
            material = materials.get(segment.get("material_id"), {})
            segments.append(
                {
                    "source_name": material.get("name"),
                    "volume_linear": volume,
                    "gain_db": 20 * math.log10(volume),
                    "source_timerange": segment.get("source_timerange"),
                    "target_timerange": segment.get("target_timerange"),
                }
            )
        tracks.append({"name": track.get("name"), "segments": segments})
    if draft_fingerprint(project_path) != fingerprint:
        raise ValueError("CapCut đang lưu thay đổi; đợi lưu xong rồi đọc lại mức âm")
    return {"draft_fingerprint": fingerprint, "tracks": tracks}


def learn_mix(
    project_path: Path, *, job_id: str, previous_project: Path | None = None
) -> dict:
    current = read_mix(project_path)
    gains = {}
    for name in ("Voice-over", "Music"):
        matching = [t for t in current["tracks"] if t["name"] == name]
        if len(matching) != 1 or not matching[0]["segments"]:
            raise ValueError(f"Cần đúng một track {name} để học mức âm")
        values = [s["gain_db"] for s in matching[0]["segments"]]
        if max(values) - min(values) > 0.001:
            raise ValueError(
                "Các đoạn đang có mức âm khác nhau; không rút thành một gain chung"
            )
        gains[name] = values[0]
    settings = MixSettings(
        voice_gain_db=gains["Voice-over"],
        music_gain_db=gains["Music"],
        reference=f"User-adjusted pilot {job_id}; draft {current['draft_fingerprint']}",
    )
    return {
        "source_job_id": job_id,
        "project_path": str(project_path.resolve()),
        "current": current,
        "previous": read_mix(previous_project) if previous_project else None,
        "suggested_mix_settings": settings.model_dump(),
        "relative_gain_db": gains["Voice-over"] - gains["Music"],
        "scope": "starting_reference_not_universal_default",
        "notes": [
            "Gain dB được tính từ volume linear bằng 20*log10(volume), chưa thay thế đọc UI hoặc nghe.",
            "Chênh gain không phải chênh độ to thực tế; mức thu gốc của giọng và nhạc khác nhau.",
            "Dùng để tham chiếu bản mới, điều chỉnh theo nguồn/peak và kiểm tra nghe; giữ nguyên bản người dùng vừa chỉnh.",
        ],
        "listening_verified": False,
        "exported": False,
    }
