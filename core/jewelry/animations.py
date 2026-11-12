from __future__ import annotations

import json
import uuid
from functools import lru_cache
from pathlib import Path

from .material_catalog import catalog


@lru_cache(maxsize=2)
def _samples(media: str) -> tuple[dict, ...]:
    if media not in {"video", "text"}:
        raise ValueError("Loại thư viện hoạt ảnh chưa được hỗ trợ")
    data = json.loads(
        (Path(__file__).parent / "data" / f"{media}_animations.json").read_text(
            encoding="utf-8"
        )
    )
    return tuple(data["items"])


def animation_options(kind: str, *, media: str = "video") -> dict[str, dict]:
    allowed = {
        item.resource_id for panel in ("video", "unknown") for item in catalog(panel)
    }
    return {
        item["native"]["resource_id"]: dict(item["native"])
        for item in _samples(media)
        if item["native"]["type"] == kind and item["native"]["resource_id"] in allowed
    }


def validate_animations(settings) -> None:
    if not settings or not settings.enabled:
        return
    for kind, resource_id in (("in", settings.intro_id), ("out", settings.outro_id)):
        if resource_id and resource_id not in animation_options(kind):
            raise ValueError(
                "Hoạt ảnh chưa có mẫu CapCut đúng loại vào/ra; giữ nguyên lựa chọn để kiểm tra"
            )


def expected_animations(
    settings, index: int, count: int, duration_us: int
) -> list[dict]:
    if not settings or not settings.enabled:
        return []
    if count is None or count <= 0 or not 0 <= index < count or duration_us <= 0:
        raise ValueError("Thiếu vị trí hoặc thời lượng cảnh để áp hoạt ảnh")
    validate_animations(settings)
    selected = []
    for kind, rid, edge in (
        ("in", settings.intro_id, 0),
        ("out", settings.outro_id, count - 1),
    ):
        if rid and (settings.scope == "all" or index == edge):
            selected.append(animation_options(kind)[rid])
    if not selected:
        return []
    duration = min(settings.duration_ms * 1000, duration_us // len(selected))
    if duration <= 0:
        raise ValueError("Cảnh quá ngắn để thêm hoạt ảnh đã chọn")
    return [
        item
        | {
            "start": 0 if item["type"] == "in" else duration_us - duration,
            "duration": duration,
            "platform": "all",
            "anim_adjust_params": None,
        }
        for item in selected
    ]


def apply_video_animations(content: dict, configuration) -> None:
    creative = (
        configuration.automation.creative
        if configuration and configuration.automation
        else None
    )
    settings = creative.animations if creative else None
    if not settings or not settings.enabled:
        return
    segments = [
        s
        for t in content["tracks"]
        if t.get("name") == "B-roll" and t.get("type") == "video"
        for s in t["segments"]
    ]
    materials = content["materials"].setdefault("material_animations", [])
    for index, segment in enumerate(segments):
        expected = expected_animations(
            settings, index, len(segments), segment["target_timerange"]["duration"]
        )
        if not expected:
            continue
        identity = uuid.uuid4().hex
        materials.append(
            {
                "id": identity,
                "type": "sticker_animation",
                "multi_language_current": "none",
                "animations": expected,
            }
        )
        segment.setdefault("extra_material_refs", []).append(identity)


def inspect_video_animations(
    segment, index, count, duration_us, materials, settings
) -> list[str]:
    try:
        expected = expected_animations(settings, index, count, duration_us)
    except ValueError as error:
        return [str(error)]
    return inspect_animation_records(segment, materials, expected)


def inspect_animation_records(segment, materials, expected) -> list[str]:
    records = {item["id"]: item for item in materials.get("material_animations", [])}
    linked = [
        records[r] for r in segment.get("extra_material_refs", []) if r in records
    ]
    active = [record for record in linked if record.get("animations")]
    if not expected:
        return ["Có hoạt ảnh ngoài phạm vi/cấu hình đã chọn"] if active else []
    if len(active) != 1 or len(active[0]["animations"]) != len(expected):
        return ["Thiếu hoặc thừa hoạt ảnh đã chọn"]
    if active[0].get("type") != "sticker_animation":
        return ["Sai loại material chứa hoạt ảnh"]
    for actual, required in zip(active[0]["animations"], expected):
        if any(actual.get(key) != value for key, value in required.items()):
            return ["Hoạt ảnh sai mã/loại/thời lượng hoặc nằm ngoài cảnh"]
        if actual.get("path") or actual.get("request_id"):
            return ["Hoạt ảnh mang đường dẫn hoặc request của mẫu khác"]
    return []


def validate_text_animations(settings) -> None:
    if not settings or not settings.enabled:
        return
    for kind, rid in (
        ("in", settings.intro_id),
        ("out", settings.outro_id),
        ("loop", settings.loop_id),
    ):
        if rid and rid not in animation_options(kind, media="text"):
            raise ValueError(
                "Hoạt ảnh chữ chưa có mẫu CapCut đúng loại; giữ nguyên để đối chiếu"
            )


def expected_text_animations(settings, duration_us: int) -> list[dict]:
    if not settings or not settings.enabled:
        return []
    validate_text_animations(settings)
    count = bool(settings.intro_id) + bool(settings.outro_id) + bool(settings.loop_id)
    if not count or duration_us < count:
        raise ValueError("Đoạn chữ quá ngắn hoặc chưa chọn hoạt ảnh")
    edge_duration = min(settings.duration_ms * 1000, duration_us // count)
    intro_duration = edge_duration if settings.intro_id else 0
    outro_duration = edge_duration if settings.outro_id else 0
    spans = [
        ("in", settings.intro_id, 0, intro_duration),
        ("out", settings.outro_id, duration_us - outro_duration, outro_duration),
        (
            "loop",
            settings.loop_id,
            intro_duration,
            duration_us - intro_duration - outro_duration,
        ),
    ]
    return [
        animation_options(kind, media="text")[rid]
        | {
            "start": start,
            "duration": duration,
            "platform": "all",
            "anim_adjust_params": None,
        }
        for kind, rid, start, duration in spans
        if rid
    ]


def apply_text_animations(content: dict, configuration) -> None:
    presentation = (
        configuration.automation.presentation
        if configuration and configuration.automation
        else None
    )
    if not presentation:
        return
    materials = content["materials"].setdefault("material_animations", [])
    for name, options in (
        ("Title", presentation.title),
        ("Captions", presentation.captions),
    ):
        if (
            not options.enabled
            or not options.appearance.animations
            or not options.appearance.animations.enabled
        ):
            continue
        for track in content["tracks"]:
            if track.get("name") != name or track.get("type") != "text":
                continue
            for segment in track["segments"]:
                expected = expected_text_animations(
                    options.appearance.animations,
                    segment["target_timerange"]["duration"],
                )
                identity = uuid.uuid4().hex
                materials.append(
                    {
                        "id": identity,
                        "type": "sticker_animation",
                        "multi_language_current": "none",
                        "animations": expected,
                    }
                )
                segment.setdefault("extra_material_refs", []).append(identity)
