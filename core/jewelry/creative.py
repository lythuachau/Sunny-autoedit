from __future__ import annotations

import json
import math
import subprocess
from fractions import Fraction

from .animations import inspect_video_animations, validate_animations
from .creative_models import CreativeSettings
from .effect_parameters import inspect_effect_parameters, validate_effect_parameters
from .material_catalog import catalog

MASK_NAMES = {
    "circle": "Circle",
    "rectangle": "Rectangle",
    "horizontal": "Horizontal",
    "heart": "Heart",
    "star": "Star",
}


def material_options(panel: str, library) -> dict:
    enum = library.FilterType if panel == "filter" else library.VideoSceneEffectType
    allowed = {item.resource_id for item in catalog(panel)}
    return {
        str(item.value.resource_id): item
        for item in enum
        if str(item.value.resource_id) in allowed
    }


MASK_IDS = {
    "circle": "6791700663249146381",
    "rectangle": "6791700809454195207",
    "horizontal": "6791652175668843016",
    "heart": "7444423106988428600",
    "star": "7444421740526112055",
}


def creative_for(configuration) -> CreativeSettings | None:
    return (
        configuration.automation.creative
        if configuration and configuration.automation
        else None
    )


def validate_creative_materials(configuration, library) -> None:
    creative = creative_for(configuration)
    if creative is None:
        return
    validate_animations(creative.animations)
    validate_effect_parameters(creative.effects)
    if (
        creative.color_filter.enabled
        and creative.color_filter.resource_id not in material_options("filter", library)
    ):
        raise ValueError("Bộ lọc đã chọn chưa có ánh xạ CapCut trong repo")
    if creative.effects.enabled:
        mapped = material_options("effects2", library)
        missing = set(creative.effects.resource_ids) - mapped.keys()
        if missing:
            raise ValueError(
                "Hiệu ứng đã chọn chưa có ánh xạ CapCut: " + ", ".join(sorted(missing))
            )


def validate_creative(configuration, library, shot_count: int | None = None) -> None:
    validate_creative_materials(configuration, library)
    creative = creative_for(configuration)
    if creative and creative.color_filter.enabled and creative.color_filter.scope:
        if shot_count is None or shot_count <= 0:
            raise ValueError("Chưa có số cảnh để xác định phạm vi bộ lọc màu")
        if not any(
            filter_applies(creative, index, shot_count) for index in range(shot_count)
        ):
            raise ValueError(
                "Phạm vi bộ lọc không có cảnh nào trong video này; chỉnh lại nhóm cảnh trước khi dựng"
            )


def filter_applies(
    creative: CreativeSettings, index: int, shot_count: int | None
) -> bool:
    selected = creative.color_filter
    if not selected.enabled:
        return False
    scope = selected.scope
    if scope is None or scope.mode == "all":
        return True
    if shot_count is None or not 0 <= index < shot_count:
        raise ValueError("Thiếu số cảnh/vị trí để đối chiếu phạm vi bộ lọc")
    if scope.mode == "opening":
        return index < scope.edge_shots
    if scope.mode == "ending":
        return index >= shot_count - scope.edge_shots
    return scope.edge_shots <= index < shot_count - scope.edge_shots


def effect_for(creative: CreativeSettings, index: int) -> str | None:
    effects = creative.effects
    if not effects.enabled or (index + 1) % effects.every_n_shots:
        return None
    return effects.resource_ids[
        ((index + 1) // effects.every_n_shots - 1) % len(effects.resource_ids)
    ]


def validate_framing_sources(plan, configuration) -> None:
    creative = creative_for(configuration)
    if not creative or not creative.framing.enabled or creative.framing.mode is None:
        return
    checked = {}
    for shot in plan.shots:
        if shot.asset.sha256 not in checked:
            result = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_streams",
                    "-of",
                    "json",
                    shot.asset.path,
                ],
                capture_output=True,
                check=True,
                timeout=60,
            )
            streams = json.loads(result.stdout).get("streams", [])
            if len(streams) != 1:
                raise ValueError("Tự căn khung cần xác định đúng luồng video nguồn")
            stream = streams[0]
            rotations = [stream.get("tags", {}).get("rotate", 0)] + [
                entry.get("rotation", 0) for entry in stream.get("side_data_list", [])
            ]
            if any(
                not math.isclose(float(value) % 360, 0, abs_tol=1e-6)
                for value in rotations
            ):
                raise ValueError(
                    f"{shot.asset.file_name}: nguồn có metadata xoay; cần kiểm chứng hướng hiển thị trước tự căn khung"
                )
            aspect = stream.get("sample_aspect_ratio", "1:1")
            if (
                aspect not in {"N/A", "0:1", "1:1", "1/1"}
                and Fraction(aspect.replace(":", "/")) != 1
            ):
                raise ValueError(
                    f"{shot.asset.file_name}: pixel nguồn không vuông; cần kiểm chứng tỷ lệ hiển thị trước tự căn khung"
                )
            checked[shot.asset.sha256] = (stream.get("width"), stream.get("height"))
        size = checked[shot.asset.sha256]
        if size != (shot.asset.width, shot.asset.height):
            raise ValueError(
                "Kích thước trong kế hoạch lệch B-roll thật; kiểm tra lại nguồn"
            )
        framing_scale(creative.framing, size, (1080, 1920))


def framing_scale(framing, source_size, canvas_size) -> float:
    if framing.mode is None:
        return 1.0
    if source_size is None or any(
        not isinstance(size, (int, float)) or not math.isfinite(size) or size <= 0
        for size in (*source_size, *canvas_size)
    ):
        raise ValueError("Thiếu kích thước nguồn/khung hình để tự căn B-roll")
    width, height = source_size
    canvas_width, canvas_height = canvas_size
    baseline = min(canvas_width / width, canvas_height / height)
    angle = math.radians(framing.rotation)
    cosine, sine = abs(math.cos(angle)), abs(math.sin(angle))
    if framing.mode == "fit":
        fitted = min(
            canvas_width / (width * cosine + height * sine),
            canvas_height / (width * sine + height * cosine),
        )
    else:
        fitted = max(
            (canvas_width * cosine + canvas_height * sine) / width,
            (canvas_width * sine + canvas_height * cosine) / height,
        )
    return fitted / baseline


def clip_values(
    creative: CreativeSettings, source_size=None, canvas_size=(1080, 1920)
) -> dict:
    framing = creative.framing
    if not framing.enabled:
        return {
            "alpha": 1.0,
            "rotation": 0.0,
            "scale_x": 1.0,
            "scale_y": 1.0,
            "transform_x": 0.0,
            "transform_y": 0.0,
        }
    scale = (
        framing.scale_percent / 100 * framing_scale(framing, source_size, canvas_size)
    )
    return {
        "alpha": framing.opacity_percent / 100,
        "rotation": framing.rotation,
        "scale_x": scale,
        "scale_y": scale,
        "transform_x": framing.x_percent / 50,
        "transform_y": framing.y_percent / 50,
    }


def motion_values(
    creative: CreativeSettings, source_size=None, canvas_size=(1080, 1920)
) -> tuple[str, float, float] | None:
    mode = creative.motion.mode
    clip = clip_values(creative, source_size, canvas_size)
    amount = creative.motion.amount_percent
    if mode == "zoom_in":
        return "KFTypeScaleX", clip["scale_x"], clip["scale_x"] * (1 + amount / 100)
    if mode == "zoom_out":
        return "KFTypeScaleX", clip["scale_x"] * (1 + amount / 100), clip["scale_x"]
    if mode in {"pan_left", "pan_right"}:
        return (
            "KFTypePositionX",
            clip["transform_x"],
            clip["transform_x"] + (amount / 50) * (-1 if mode == "pan_left" else 1),
        )
    return None


def apply_creative(
    segment,
    index: int,
    configuration,
    library,
    canvas_size=(1080, 1920),
    shot_count: int | None = None,
) -> None:
    creative = creative_for(configuration)
    if creative is None:
        return
    segment.clip_settings = library.ClipSettings(
        **clip_values(creative, segment.material_size, canvas_size)
    )
    if filter_applies(creative, index, shot_count):
        segment.add_filter(
            material_options("filter", library)[creative.color_filter.resource_id],
            creative.color_filter.intensity,
        )
    effect = effect_for(creative, index)
    if effect:
        segment.add_effect(material_options("effects2", library)[effect])
    motion = motion_values(creative, segment.material_size, canvas_size)
    if motion:
        key = (
            library.KeyframeProperty.uniform_scale
            if motion[0] == "KFTypeScaleX"
            else library.KeyframeProperty.position_x
        )
        segment.add_keyframe(key, 0, motion[1])
        segment.add_keyframe(key, segment.target_timerange.duration, motion[2])
    mask = creative.mask
    if mask.enabled:
        options = {
            "center_x": mask.x_percent * segment.material_size[0] / 100,
            "center_y": mask.y_percent * segment.material_size[1] / 100,
            "size": mask.height_percent / 100,
            "rotation": mask.rotation,
            "feather": mask.feather,
            "invert": mask.invert,
        }
        if mask.shape == "rectangle":
            options["rect_width"] = mask.width_percent / 100
        segment.add_mask(getattr(library.MaskType, MASK_NAMES[mask.shape]), **options)


def _close(actual, expected) -> bool:
    return isinstance(actual, (int, float)) and math.isclose(
        actual, expected, abs_tol=1e-6
    )


def inspect_creative(
    segment,
    index: int,
    shot,
    materials: dict,
    configuration,
    canvas_size=(1080, 1920),
    shot_count: int | None = None,
) -> list[str]:
    creative = creative_for(configuration)
    keyframes = segment.get("common_keyframes", [])
    animation_issues = inspect_video_animations(
        segment,
        index,
        shot_count,
        shot.duration_us,
        materials,
        creative.animations if creative else None,
    )
    if creative is None:
        return animation_issues + (
            ["Có keyframe ngoài cấu hình đã chốt"] if keyframes else []
        )
    issues = animation_issues
    clip = segment.get("clip", {})
    source_size = (shot.asset.width, shot.asset.height)
    try:
        expected = clip_values(creative, source_size, canvas_size)
    except ValueError as error:
        return [str(error)]
    if creative.framing.enabled and creative.framing.mode:
        material = next(
            (
                item
                for item in materials.get("videos", [])
                if item.get("id") == segment.get("material_id")
            ),
            {},
        )
        if (material.get("width"), material.get("height")) != source_size:
            issues.append("Kích thước B-roll lệch nguồn dùng để tự căn khung")
    actual = {
        "alpha": clip.get("alpha"),
        "rotation": clip.get("rotation"),
        "scale_x": clip.get("scale", {}).get("x"),
        "scale_y": clip.get("scale", {}).get("y"),
        "transform_x": clip.get("transform", {}).get("x"),
        "transform_y": clip.get("transform", {}).get("y"),
    }
    if any(not _close(actual[key], value) for key, value in expected.items()):
        issues.append("Vị trí/kích thước/độ mờ video lệch cấu hình")
    by_id = {
        item["id"]: item
        for values in materials.values()
        if isinstance(values, list)
        for item in values
        if isinstance(item, dict) and "id" in item
    }
    linked = [
        by_id[ref] for ref in segment.get("extra_material_refs", []) if ref in by_id
    ]
    filters = [item for item in linked if item.get("type") == "filter"]
    try:
        expected_filter = filter_applies(creative, index, shot_count)
    except ValueError as error:
        issues.append(str(error))
        expected_filter = False
    if expected_filter:
        if (
            len(filters) != 1
            or str(filters[0].get("resource_id")) != creative.color_filter.resource_id
            or not _close(
                filters[0].get("value"), creative.color_filter.intensity / 100
            )
        ):
            issues.append("Bộ lọc màu hoặc cường độ lệch lựa chọn")
    elif filters:
        issues.append("Có bộ lọc màu ngoài cấu hình/phạm vi đã chọn")
    effects = [
        str(item.get("resource_id"))
        for item in linked
        if item.get("type") == "video_effect"
    ]
    expected_effect = effect_for(creative, index)
    if effects != ([expected_effect] if expected_effect else []):
        issues.append("Hiệu ứng video ngoài pool hoặc sai tần suất")
    if expected_effect:
        issues.extend(
            inspect_effect_parameters(creative.effects, expected_effect, linked)
        )
    motion = motion_values(creative, source_size, canvas_size)
    if motion is None:
        if keyframes:
            issues.append("Có chuyển động keyframe dù chưa bật")
    else:
        if motion[0] == "KFTypeScaleX" and not segment.get("uniform_scale", {}).get(
            "on"
        ):
            issues.append("Chuyển động zoom mất khóa tỷ lệ đồng đều")
        frames = keyframes[0].get("keyframe_list", []) if len(keyframes) == 1 else []
        if len(frames) != 2 or keyframes[0].get("property_type") != motion[0]:
            issues.append("Chuyển động trong cảnh sai loại hoặc số mốc")
        else:
            for frame, time, value in zip(frames, [0, shot.duration_us], motion[1:]):
                values = frame.get("values", [])
                if (
                    abs(frame.get("time_offset", -999999) - time) > 33334
                    or len(values) != 1
                    or not _close(values[0], value)
                ):
                    issues.append("Mốc chuyển động trong cảnh lệch cấu hình")
    masks = [item for item in linked if item.get("type") == "mask"]
    mask = creative.mask
    if not mask.enabled:
        if masks:
            issues.append("Có mặt nạ dù chưa bật")
    elif len(masks) != 1:
        issues.append("Thiếu hoặc thừa mặt nạ")
    else:
        observed = masks[0].get("config", {})
        expected_mask = {
            "centerX": mask.x_percent / 50,
            "centerY": mask.y_percent / 50,
            "height": mask.height_percent / 100,
            "rotation": mask.rotation,
            "feather": mask.feather / 100,
        }
        if mask.shape == "rectangle":
            expected_mask["width"] = mask.width_percent / 100
        elif shot.asset.width and shot.asset.height:
            expected_mask["width"] = (
                mask.height_percent
                / 100
                * shot.asset.height
                / shot.asset.width
                * {"heart": 1.115, "star": 1.05}.get(mask.shape, 1.0)
            )
        else:
            issues.append("Thiếu kích thước nguồn để đối chiếu mặt nạ")
        if (
            masks[0].get("resource_type")
            != {
                "circle": "circle",
                "rectangle": "rectangle",
                "horizontal": "line",
                "heart": "geometric_shape",
                "star": "geometric_shape",
            }[mask.shape]
        ):
            issues.append("Mặt nạ sai hình dạng")
        if str(masks[0].get("resource_id")) != MASK_IDS[mask.shape]:
            issues.append("Mặt nạ sai tài nguyên")
        if (
            any(
                not _close(observed.get(key), value)
                for key, value in expected_mask.items()
            )
            or observed.get("invert") is not mask.invert
        ):
            issues.append("Thông số mặt nạ lệch cấu hình")
    return issues
