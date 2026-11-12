from __future__ import annotations

import copy
import importlib
import math
from collections import defaultdict

from .settings import StudioConfiguration

SKIN_PARAMETERS = {
    "smooth": "smooth",
    "whitening": "whitening",
    "blemish": "acne_removal",
    "wrinkle": "wrinkle_removal",
}
BASIC_PARAMETERS = {
    "exposure": "brightness",
    "tint": "tone",
    "highlights": "highlight",
    "shadows": "shadow",
    "whites": "white",
    "blacks": "black",
}


def capabilities() -> dict:
    return {
        "backend": "draft_json",
        "skin_parameters": list(SKIN_PARAMETERS),
        "color_and_hsl": "draft_json_readback",
        "track_mute": "draft_json_readback",
        "native_engine_verified": False,
        "native_template_preview": False,
        "pc_review_required": True,
        "export_automatic": False,
    }


def prepare_configuration(
    content: dict, configuration: StudioConfiguration, library
) -> tuple[dict, dict]:
    colors = importlib.import_module(f"{library.__name__}.color_adjustment")
    beauty = importlib.import_module(f"{library.__name__}.metadata.beauty_meta")
    figures = importlib.import_module(f"{library.__name__}.video_segment")
    updated = copy.deepcopy(content)
    video_tracks = [
        track for track in updated.get("tracks", []) if track.get("type") == "video"
    ]
    selected_tracks = [track for track in video_tracks if track.get("name") == "B-roll"]
    if (
        not selected_tracks
        and len(video_tracks) == 1
        and video_tracks[0].get("name") != "Logo"
    ):
        selected_tracks = video_tracks
    videos = [
        segment for track in selected_tracks for segment in track.get("segments", [])
    ]
    if not videos:
        raise ValueError("Chưa có video để áp cấu hình bằng request")
    basic = {}
    hsl = defaultdict(dict)
    skin = {}
    applied = []
    pending = []
    for target in configuration.targets:
        group, name = target.key.split(".", 1)
        reason = "Chưa có ánh xạ request đã đối chiếu; cần kiểm tra trên CapCut PC"
        supported = False
        if group == "skin" and name in SKIN_PARAMETERS:
            supported = 0 <= target.value <= 100
            if supported:
                skin[name] = target.value
            else:
                reason = "Giá trị Làn da nằm ngoài miền 0–100 của adapter"
        elif group == "basic":
            canonical = BASIC_PARAMETERS.get(
                name, colors.COLOR_PARAM_ALIASES.get(name, name)
            )
            spec = colors.BASIC_COLOR_SPECS.get(canonical)
            supported = spec is not None and spec.ui_min <= target.value <= spec.ui_max
            if supported:
                basic[canonical] = target.value
            elif spec is not None:
                reason = (
                    "Giá trị nằm ngoài miền của adapter; cần đối chiếu thang số trên PC"
                )
        elif group == "hsl":
            channel, field = name.split(".", 1)
            supported = -100 <= target.value <= 100
            if supported:
                hsl[channel][field] = target.value
            else:
                reason = "Giá trị HSL nằm ngoài miền −100 đến 100"
        entry = {
            "key": target.key,
            "label": target.label,
            "panel": target.panel,
            "channel": target.channel,
            "value": target.value,
        }
        if supported and target.key == "basic.exposure":
            entry.update(
                native_parameter="brightness",
                native_value=target.value / spec.divisor,
                mapping_reference="CapCut 9.7.1.4203 · mẫu Phơi sáng 6 = brightness 0.12 do người dùng lưu",
            )
        (applied if supported else pending).append(
            entry if supported else entry | {"reason": reason}
        )

    colors.apply_color_adjustment(
        updated, segment_ids=[s["id"] for s in videos], basic=basic, hsl=dict(hsl)
    )
    effects = updated.setdefault("materials", {}).setdefault("effects", [])
    video_materials_by_id = {
        item["id"]: item
        for item in updated.get("materials", {}).get("videos", [])
        if isinstance(item, dict) and "id" in item
    }
    stale = set()
    by_id = {item["id"]: item for item in effects}
    for segment in videos:
        refs = segment.setdefault("extra_material_refs", [])
        for key, value in skin.items():
            meta = beauty.find_beauty_type("skin", SKIN_PARAMETERS[key])
            ids = {
                meta.resource_id,
                meta.capcut_resource_id,
                meta.third_resource_id,
            } - {""}
            for ref in list(refs):
                existing = by_id.get(ref, {})
                if (
                    existing.get("type") == "figure"
                    and existing.get("resource_id") in ids
                ):
                    refs.remove(ref)
                    stale.add(ref)
            if value:
                effect = figures.FigureEffect(meta, value).export_json()
                effects.append(effect)
                by_id[effect["id"]] = effect
                refs.append(effect["id"])
        active = any(by_id.get(ref, {}).get("type") == "figure" for ref in refs)
        if active and not any(
            by_id.get(ref, {}).get("type") == "makeup_root" for ref in refs
        ):
            root = figures.FigureEffect(beauty.MAKEUP_ROOT, 0).export_json()
            effects.append(root)
            by_id[root["id"]] = root
            refs.append(root["id"])
        if active:
            vid_mat = video_materials_by_id.get(segment.get("material_id", ""))
            if vid_mat is not None:
                vid_mat["check_flag"] = (
                    int(vid_mat.get("check_flag", 62978047)) | 0x01000010
                )
                vid_mat["is_unified_beauty_mode"] = True
                vid_mat["is_set_beauty_mode"] = True
        segment["volume"] = 0
    referenced = {
        ref
        for track in updated.get("tracks", [])
        for segment in track.get("segments", [])
        for ref in segment.get("extra_material_refs", [])
    }
    effects[:] = [
        item for item in effects if item["id"] not in stale or item["id"] in referenced
    ]
    colors.set_track_mute(updated, muted=True, track_type="video")
    readback = colors.read_color_adjustments(updated)
    color_by_id = {item["segment_id"]: item for item in readback["segments"]}
    for segment in videos:
        observed = color_by_id[segment["id"]]
        for key, expected in basic.items():
            actual = observed["basic_color"].get(key, {}).get("ui_slider_value", 0)
            if not math.isclose(actual, expected, abs_tol=1e-6):
                raise ValueError(f"Đọc lại màu {key} chưa khớp cấu hình")
        for channel, values in hsl.items():
            for field, expected in values.items():
                actual = observed.get("hsl_channels", {}).get(channel, {}).get(field, 0)
                if not math.isclose(actual, expected, abs_tol=1e-6):
                    raise ValueError(
                        f"Đọc lại HSL {channel}.{field} chưa khớp cấu hình"
                    )
        for key, expected in skin.items():
            meta = beauty.find_beauty_type("skin", SKIN_PARAMETERS[key])
            matches = [
                by_id[ref]
                for ref in segment["extra_material_refs"]
                if by_id.get(ref, {}).get("resource_id") == meta.resource_id
            ]
            actual = float(matches[0].get("value", 0)) * 100 if matches else 0
            if not math.isclose(actual, expected, abs_tol=1e-6):
                raise ValueError(f"Đọc lại Làn da {key} chưa khớp cấu hình")
    report = capabilities() | {
        "configuration_fingerprint": configuration.fingerprint(),
        "selected_video_count": len(videos),
        "applied_targets": applied,
        "pending_targets": pending,
        "color_readback": readback,
        "skin_readback": [
            {
                "segment_id": segment["id"],
                "effects": [
                    by_id[ref]
                    for ref in segment.get("extra_material_refs", [])
                    if by_id.get(ref, {}).get("type") == "figure"
                ],
            }
            for segment in videos
        ],
        "track_mute_readback": colors.read_track_mute_states(updated),
        "status": "draft_applied_pc_review_pending",
    }
    return updated, report
