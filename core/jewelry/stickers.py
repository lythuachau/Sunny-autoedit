from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def sticker_options() -> dict[str, str]:
    data = json.loads(
        (Path(__file__).parent / "data" / "stickers.json").read_text(encoding="utf-8")
    )
    return {item["resource_id"]: item["name"] for item in data["items"]}


def sticker_range(settings, total_us):
    start = round(settings.start_seconds * 1_000_000)
    duration = min(round(settings.duration_seconds * 1_000_000), total_us - start)
    if duration <= 0:
        raise ValueError("Sticker bắt đầu sau phần voice đã cắt")
    return start, duration


def validate_stickers(presentation, total_us):
    for item in presentation.stickers or []:
        if not item.enabled:
            continue
        if item.resource_id not in sticker_options():
            raise ValueError(
                "Sticker chưa có mẫu CapCut đối chiếu; không lấy ID Jianying thay thế"
            )
        sticker_range(item, total_us)


def add_stickers(script, presentation, total_us, library):
    for index, item in enumerate(presentation.stickers or []):
        if not item.enabled:
            continue
        start, duration = sticker_range(item, total_us)
        name = f"Sticker {item.item_id}"
        script.add_track(library.TrackType.sticker, name, absolute_index=4 + index)
        segment = library.StickerSegment(
            item.resource_id,
            library.Timerange(start, duration),
            clip_settings=library.ClipSettings(
                alpha=item.opacity_percent / 100,
                rotation=item.rotation,
                scale_x=item.scale_percent / 100,
                scale_y=item.scale_percent / 100,
                transform_x=item.x_percent / 50,
                transform_y=item.y_percent / 50,
            ),
        )
        script.add_segment(segment, name)
        if not any(
            speed.global_id == segment.speed.global_id
            for speed in script.materials.speeds
        ):
            script.materials.speeds.append(segment.speed)


def inspect_stickers(presentation, total_us, content) -> list[str]:
    from .presentation import _near, _timerange_matches

    expected = (
        {
            f"Sticker {item.item_id}": item
            for item in (presentation.stickers or [])
            if item.enabled
        }
        if presentation
        else {}
    )
    tracks = [
        track
        for track in content.get("tracks", [])
        if track.get("type") == "sticker"
        or str(track.get("name", "")).startswith("Sticker ")
    ]
    materials = {
        item["id"]: item for item in content.get("materials", {}).get("stickers", [])
    }
    if len(tracks) != len(expected) or {track.get("name") for track in tracks} != set(
        expected
    ):
        return ["Thiếu/thừa lớp sticker hoặc có sticker ngoài lựa chọn"]
    issues = []
    for track in tracks:
        item = expected[track["name"]]
        segments = track.get("segments", [])
        if track.get("type") != "sticker" or len(segments) != 1:
            issues.append("Lớp sticker sai loại hoặc số đoạn")
            continue
        segment = segments[0]
        material = materials.get(segment.get("material_id"), {})
        if any(
            material.get(key) != value
            for key, value in {
                "resource_id": item.resource_id,
                "sticker_id": item.resource_id,
                "type": "sticker",
                "source_platform": 1,
            }.items()
        ):
            issues.append("Sticker sai mã hoặc nền tảng")
        start, duration = sticker_range(item, total_us)
        if not _timerange_matches(segment, start, duration):
            issues.append("Timing sticker lệch cấu hình")
        clip = segment.get("clip", {})
        pairs = [
            (clip.get("alpha"), item.opacity_percent / 100),
            (clip.get("rotation"), item.rotation),
        ]
        pairs += [
            (clip.get("scale", {}).get(axis), item.scale_percent / 100)
            for axis in ("x", "y")
        ]
        pairs += [
            (clip.get("transform", {}).get("x"), item.x_percent / 50),
            (clip.get("transform", {}).get("y"), item.y_percent / 50),
        ]
        if any(not _near(actual, value) for actual, value in pairs):
            issues.append("Vị trí/kích thước/độ hiện rõ sticker lệch cấu hình")
        speed_ids = {
            speed["id"]
            for speed in content.get("materials", {}).get("speeds", [])
            if speed.get("type") == "speed"
            and speed.get("mode") == 0
            and _near(speed.get("speed"), 1)
            and not speed.get("curve_speed")
        }
        refs = segment.get("extra_material_refs", [])
        if (
            not _near(segment.get("speed"), 1)
            or segment.get("common_keyframes")
            or len(refs) != 1
            or refs[0] not in speed_ids
        ):
            issues.append("Sticker có hoạt ảnh/hiệu ứng ngoài cấu hình")
    return list(dict.fromkeys(issues))
