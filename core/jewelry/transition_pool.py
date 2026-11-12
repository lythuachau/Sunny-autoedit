from __future__ import annotations

import hashlib
import random
import re
from collections import Counter
from itertools import pairwise

from .material_catalog import catalog
from .settings import StudioConfiguration


def transition_metadata():
    from .draft import mate_library

    return {str(item.value.resource_id): item for item in mate_library().TransitionType}


def transition_options(configuration: StudioConfiguration | None) -> list[dict]:
    if not configuration or not configuration.automation:
        return [
            {
                "resource_id": "6724845717472416269",
                "title": "Kết hợp",
                "plan_name": "Kết hợp",
                "draft_mapping_available": True,
                "native_preview_verified": False,
            }
        ]
    selected = configuration.automation.transitions.resource_ids
    metadata = transition_metadata()
    counts = Counter(item.value.name for item in metadata.values())
    titles = {item.resource_id: item.title for item in catalog("transitions")}
    return [
        {
            "resource_id": resource_id,
            "title": titles.get(resource_id, resource_id),
            "plan_name": (
                f"{metadata[resource_id].value.name} [{resource_id}]"
                if counts[metadata[resource_id].value.name] > 1
                else metadata[resource_id].value.name
            )
            if resource_id in metadata
            else None,
            "draft_mapping_available": resource_id in metadata,
            "native_preview_verified": False,
        }
        for resource_id in selected
    ]


def resolve_transition(name: str):
    from .draft import mate_library

    qualified = re.fullmatch(r"(.+) \[([0-9]+)\]", name)
    if qualified:
        item = transition_metadata().get(qualified[2])
        if item is None or item.value.name != qualified[1]:
            raise ValueError("Tên và mã chuyển cảnh không khớp thư viện")
        return item
    if name in {"Kết hợp", "Hòa tan", "叠化"}:
        default_mix = transition_metadata().get("6724845717472416269")
        if default_mix is not None:
            return default_mix
    matches = [
        item for item in mate_library().TransitionType if item.value.name == name
    ]
    if len(matches) != 1:
        raise ValueError(f"Chuyển cảnh chưa có ánh xạ duy nhất trong thư viện: {name}")
    return matches[0]


def balanced_transitions(
    configuration: StudioConfiguration, joins: int, seed: str
) -> list[str]:
    options = transition_options(configuration)
    if any(not item["draft_mapping_available"] for item in options):
        raise ValueError(
            "Pool có chuyển cảnh chưa được ánh xạ; cần bổ sung trước khi phân bổ"
        )
    names = sorted(item["plan_name"] for item in options)
    rng = random.Random(hashlib.sha256(seed.encode()).hexdigest())
    usage = dict.fromkeys(names, 0)
    result = []
    for _ in range(joins):
        eligible = [
            name
            for name in names
            if len(names) == 1 or not result or name != result[-1]
        ]
        minimum = min(usage[name] for name in eligible)
        chosen = rng.choice([name for name in eligible if usage[name] == minimum])
        result.append(chosen)
        usage[chosen] += 1
    return result


def select_transitions_for_plan(
    configuration: StudioConfiguration | None,
    joins: int,
    seed: str,
    *,
    shot_descriptions: list[str] | None = None,
) -> list[str]:
    if joins <= 0:
        return []
    if not configuration or not configuration.automation:
        return ["Kết hợp"] * joins
    auto = configuration.automation
    if auto.transitions.mode == "balanced" or not shot_descriptions:
        return balanced_transitions(configuration, joins, seed)
    options = transition_options(configuration)
    if any(not item["draft_mapping_available"] for item in options):
        raise ValueError(
            "Pool có chuyển cảnh chưa được ánh xạ; cần bổ sung trước khi phân bổ"
        )
    names = sorted(item["plan_name"] for item in options)
    if len(names) == 1:
        return [names[0]] * joins
    rng = random.Random(hashlib.sha256(seed.encode()).hexdigest())
    usage = dict.fromkeys(names, 0)
    result: list[str] = []
    light_keywords = ("ánh", "sáng", "hào quang", "lướt", "lăng kính", "mờ", "kết hợp", "hòa tan", "bùng")
    motion_keywords = ("kéo", "xoay", "lật", "camera", "trượt", "thu", "phóng", "chuyển")
    for idx in range(joins):
        eligible = [
            name
            for name in names
            if not auto.transitions.avoid_adjacent_repeat
            or len(names) == 1
            or not result
            or name != result[-1]
        ]
        minimum = min(usage[name] for name in eligible)
        least_used = [name for name in eligible if usage[name] == minimum]
        desc = (shot_descriptions[idx] if idx < len(shot_descriptions) else "").casefold()
        preferred = []
        if any(k in desc for k in ("ánh sáng", "cận cảnh", "macro", "trong", "bóng", "lấp lánh")):
            preferred = [n for n in least_used if any(lk in n.casefold() for lk in light_keywords)]
        elif any(k in desc for k in ("xoay", "nghiêng", "góc", "đeo", "hộp")):
            preferred = [n for n in least_used if any(mk in n.casefold() for mk in motion_keywords)]
        pool = preferred or least_used
        chosen = rng.choice(pool)
        result.append(chosen)
        usage[chosen] += 1
    return result


def validate_automation_plan(plan, configuration: StudioConfiguration | None):
    if not configuration or not configuration.automation:
        return
    auto = configuration.automation
    options = transition_options(configuration)
    missing = [item["title"] for item in options if not item["draft_mapping_available"]]
    if missing:
        raise ValueError("Chuyển cảnh đã chọn đang thiếu ánh xạ: " + ", ".join(missing))
    allowed = {item["plan_name"] for item in options}
    names = [shot.transition_name for shot in plan.shots[:-1]]
    if any(name not in allowed for name in names):
        raise ValueError("Kế hoạch dùng chuyển cảnh ngoài danh sách người dùng đã tick")
    if (
        auto.transitions.avoid_adjacent_repeat
        and len(allowed) > 1
        and any(a == b for a, b in pairwise(names))
    ):
        raise ValueError("Hai mối nối liên tiếp lặp chuyển cảnh dù pool còn lựa chọn")
    if auto.transitions.mode == "balanced":
        expected = balanced_transitions(configuration, len(names), plan.job_id)
        if names != expected:
            raise ValueError(
                "Kế hoạch cần dùng thứ tự từ balanced_transitions với job_id làm seed"
            )
    max_limit_us = round(auto.pacing.maximum_seconds * 1_000_000)
    min_limit_us = round(auto.pacing.minimum_seconds * 1_000_000)
    for index, shot in enumerate(plan.shots):
        if shot.duration_us > max_limit_us + 33_334:
            raise ValueError(f"B-roll {index + 1} dài hơn giới hạn nhịp cảnh của lô")
        if index < len(plan.shots) - 1:
            if shot.duration_us < max(1, min_limit_us - 33_334):
                raise ValueError(
                    f"B-roll {index + 1} ngắn hơn giới hạn nhịp cảnh của lô"
                )
            if shot.transition_duration_us != auto.transitions.duration_ms * 1000:
                raise ValueError("Thời lượng chuyển cảnh lệch cấu hình đã chốt")


def require_automation_backend(configuration: StudioConfiguration | None):
    if not configuration or not configuration.automation:
        return
    auto = configuration.automation
    if auto.backend_mode == "request_only":
        raise ValueError(
            "Request-only: engine CapCut còn lỗi native -100146; chưa có xác minh preset/preview đầy đủ"
        )
    if auto.voice.layers:
        if len(auto.voice.layers) > 2:
            raise ValueError("Chỉ hỗ trợ tối đa 2 lớp bộ lọc giọng nói native CapCut")
        valid_voice_ids = {item.resource_id for item in catalog("voice-change")}
        for rid in auto.voice.layers:
            if str(rid).strip() and str(rid).strip() not in valid_voice_ids:
                raise ValueError(f"Bộ lọc giọng chưa có trong danh mục CapCut: {rid}")
