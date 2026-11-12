"""
CapCut 9.7.1.4203 Native Color Adjustment (Basic Color + 8-Channel HSL) & Track Mute Engine.
Reverse-engineered from VECreator.dll (0x41e2e00..0x41e3500) and lumi_hub_path (7501974767453474064).

Provides:
  - apply_color_adjustment(): Apply/update/reset Basic Color & 8-channel HSL on specific video segments or adjustment layers.
  - read_color_adjustments(): Programmatically read back all Basic Color & HSL parameters in both normalized and UI slider units.
  - set_track_mute() / read_track_mute_states(): Mute/unmute tracks by track_id, track_index, or track_type and read back state.
  - build_ffmpeg_vf_from_color_adjustments(): Convert a segment's Basic Color + HSL adjustments into an accurate FFmpeg video filter chain.
"""

import os
import uuid
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple, Union


LUMI_HUB_RESOURCE_ID = "7501974767453474064"
LUMI_HUB_MD5 = "20cd8db6531c21bf7e4053026d20e395"
BLOOM_RESOURCE_ID = "7194814295517958657"


@dataclass(frozen=True)
class ColorParamSpec:
    """Binary-verified CapCut 9.7.1.4203 Basic Color adjustment parameter specification."""

    key: str
    vi_name: str
    en_name: str
    panel_section: str
    ui_min: float
    ui_max: float
    ui_default: float
    draft_min: float
    draft_max: float
    divisor: float
    resource_id: str = LUMI_HUB_RESOURCE_ID
    effect_id: str = LUMI_HUB_RESOURCE_ID
    version: str = "v2"


BASIC_COLOR_SPECS: Dict[str, ColorParamSpec] = {
    # Color (Màu sắc) — signed [-50, +50] UI -> [-1.0, +1.0] draft
    "temperature": ColorParamSpec(
        "temperature", "Nhiệt độ màu", "Temp", "Màu sắc (Color)", -50.0, 50.0, 0.0, -1.0, 1.0, 50.0
    ),
    "tone": ColorParamSpec(
        "tone", "Tông màu", "Tint / Hue", "Màu sắc (Color)", -50.0, 50.0, 0.0, -1.0, 1.0, 50.0
    ),
    "saturation": ColorParamSpec(
        "saturation", "Độ bão hòa", "Saturation", "Màu sắc (Color)", -50.0, 50.0, 0.0, -1.0, 1.0, 50.0
    ),
    "color_soften": ColorParamSpec(
        "color_soften", "Làm dịu màu", "Color Soften", "Màu sắc (Color)", 0.0, 100.0, 0.0, 0.0, 1.0, 100.0
    ),
    # Lightness (Độ sáng) — signed [-50, +50] UI -> [-1.0, +1.0] draft (except backlight_correction)
    "brightness": ColorParamSpec(
        "brightness", "Độ sáng", "Brightness", "Độ sáng (Lightness)", -50.0, 50.0, 0.0, -1.0, 1.0, 50.0
    ),
    "contrast": ColorParamSpec(
        "contrast", "Độ tương phản", "Contrast", "Độ sáng (Lightness)", -50.0, 50.0, 0.0, -1.0, 1.0, 50.0
    ),
    "highlight": ColorParamSpec(
        "highlight", "Vùng sáng", "Highlight", "Độ sáng (Lightness)", -50.0, 50.0, 0.0, -1.0, 1.0, 50.0
    ),
    "shadow": ColorParamSpec(
        "shadow", "Vùng tối", "Shadow", "Độ sáng (Lightness)", -50.0, 50.0, 0.0, -1.0, 1.0, 50.0
    ),
    "white": ColorParamSpec(
        "white", "Trắng", "Whites", "Độ sáng (Lightness)", -50.0, 50.0, 0.0, -1.0, 1.0, 50.0
    ),
    "black": ColorParamSpec(
        "black", "Đen", "Blacks", "Độ sáng (Lightness)", -50.0, 50.0, 0.0, -1.0, 1.0, 50.0
    ),
    "light_sensation": ColorParamSpec(
        "light_sensation", "Cảm nhận ánh sáng", "Brilliance", "Độ sáng (Lightness)", -50.0, 50.0, 0.0, -1.0, 1.0, 50.0
    ),
    "color_levels": ColorParamSpec(
        "color_levels", "Mức màu", "Color Levels", "Độ sáng (Lightness)", -50.0, 50.0, 0.0, -1.0, 1.0, 50.0
    ),
    "backlight_correction": ColorParamSpec(
        "backlight_correction", "Hiệu chỉnh ngược sáng", "Backlight Correction", "Độ sáng (Lightness)", 0.0, 100.0, 0.0, 0.0, 1.0, 100.0
    ),
    # Effects (Hiệu ứng) — unsigned [0, 100] UI -> [0.0, 1.0] draft (except vignetting [-50, 50])
    "sharpen": ColorParamSpec(
        "sharpen", "Làm sắc nét", "Sharpen", "Hiệu ứng (Effects)", 0.0, 100.0, 0.0, 0.0, 1.0, 100.0
    ),
    "clear": ColorParamSpec(
        "clear", "Độ rõ nét", "Clarity", "Hiệu ứng (Effects)", 0.0, 100.0, 0.0, 0.0, 1.0, 100.0
    ),
    "particle": ColorParamSpec(
        "particle", "Hạt", "Grain / Particle", "Hiệu ứng (Effects)", 0.0, 100.0, 0.0, 0.0, 1.0, 100.0
    ),
    "fade": ColorParamSpec(
        "fade", "Phai màu", "Fade", "Hiệu ứng (Effects)", 0.0, 100.0, 0.0, 0.0, 1.0, 100.0
    ),
    "vignetting": ColorParamSpec(
        "vignetting", "Làm mờ viền", "Vignette", "Hiệu ứng (Effects)", -50.0, 50.0, 0.0, -1.0, 1.0, 50.0
    ),
    "color_dehaze": ColorParamSpec(
        "color_dehaze", "Khử sương mù", "Dehaze", "Hiệu ứng (Effects)", 0.0, 100.0, 0.0, 0.0, 1.0, 100.0
    ),
    "restore_detail": ColorParamSpec(
        "restore_detail", "Khôi phục chi tiết", "Restore Detail", "Hiệu ứng (Effects)", 0.0, 100.0, 0.0, 0.0, 1.0, 100.0
    ),
    "smart_color_adjust": ColorParamSpec(
        "smart_color_adjust", "Chỉnh màu thông minh", "Smart Color Adjust", "Cơ bản (Basic)", 0.0, 100.0, 0.0, 0.0, 1.0, 100.0
    ),
    "bloom": ColorParamSpec(
        "bloom", "Phát sáng", "Glow / Bloom", "Hiệu ứng (Effects)", 0.0, 100.0, 0.0, 0.0, 1.0, 100.0,
        resource_id=BLOOM_RESOURCE_ID, effect_id=BLOOM_RESOURCE_ID, version=""
    ),
}

# Friendly aliases accepted by API callers
COLOR_PARAM_ALIASES: Dict[str, str] = {
    "temp": "temperature",
    "tint": "tone",
    "hue": "tone",
    "whites": "white",
    "blacks": "black",
    "brilliance": "light_sensation",
    "illumination": "light_sensation",
    "clarity": "clear",
    "grain": "particle",
    "vignette": "vignetting",
    "dehaze": "color_dehaze",
    "glow": "bloom",
}

HSL_CHANNELS: Dict[Union[int, str], Tuple[int, str, str]] = {
    0: (0, "red", "Đỏ"),
    1: (1, "orange", "Cam"),
    2: (2, "yellow", "Vàng"),
    3: (3, "green", "Xanh lá"),
    4: (4, "cyan", "Xanh lơ (Cyan)"),
    5: (5, "blue", "Xanh dương"),
    6: (6, "purple", "Tím"),
    7: (7, "magenta", "Hồng sẫm (Magenta)"),
    "red": (0, "red", "Đỏ"),
    "đỏ": (0, "red", "Đỏ"),
    "orange": (1, "orange", "Cam"),
    "cam": (1, "orange", "Cam"),
    "yellow": (2, "yellow", "Vàng"),
    "vàng": (2, "yellow", "Vàng"),
    "green": (3, "green", "Xanh lá"),
    "xanh lá": (3, "green", "Xanh lá"),
    "cyan": (4, "cyan", "Xanh lơ (Cyan)"),
    "xanh lơ": (4, "cyan", "Xanh lơ (Cyan)"),
    "blue": (5, "blue", "Xanh dương"),
    "xanh dương": (5, "blue", "Xanh dương"),
    "purple": (6, "purple", "Tím"),
    "tím": (6, "purple", "Tím"),
    "magenta": (7, "magenta", "Hồng sẫm (Magenta)"),
    "hồng": (7, "magenta", "Hồng sẫm (Magenta)"),
}


def _resolve_lumi_hub_paths() -> Tuple[str, str]:
    local_app = os.environ.get("LOCALAPPDATA", os.path.expanduser(r"~\AppData\Local"))
    base = os.path.join(
        local_app,
        "CapCut",
        "User Data",
        "Cache",
        "effect",
        LUMI_HUB_RESOURCE_ID,
        LUMI_HUB_MD5,
    ).replace("\\", "/")
    return base, f"{base}/lumi_hub_path"


def _normalize_param_value(spec: ColorParamSpec, raw_val: float, unit: str = "ui") -> float:
    """
    Convert user value to normalized draft `value`.
    - If unit == "ui" (default): divides by `spec.divisor` (50.0 for [-50, 50] sliders, 100.0 for [0, 100] sliders).
    - If unit == "normalized": uses `raw_val` directly inside [spec.draft_min, spec.draft_max].
    """
    val = float(raw_val)
    if unit == "normalized":
        if not (spec.draft_min - 1e-6 <= val <= spec.draft_max + 1e-6):
            raise ValueError(
                f"{spec.key} normalized value {val} out of range [{spec.draft_min}, {spec.draft_max}]"
            )
        return max(spec.draft_min, min(spec.draft_max, val))

    if not (spec.ui_min - 1e-6 <= val <= spec.ui_max + 1e-6):
        raise ValueError(
            f"{spec.key} UI slider value {val} out of range [{spec.ui_min}, {spec.ui_max}]"
        )
    norm = val / spec.divisor
    return max(spec.draft_min, min(spec.draft_max, norm))


def _build_color_effect_entry(spec: ColorParamSpec, norm_value: float, existing_id: Optional[str] = None) -> Dict[str, Any]:
    path_str, lumi_path_str = _resolve_lumi_hub_paths()
    eff_id = existing_id or str(uuid.uuid4()).upper()
    entry: Dict[str, Any] = {
        "adjust_params": [],
        "algorithm_artifact_path": "",
        "apply_target_type": 0,
        "bloom_params": (
            {"intensity": norm_value, "range": 0.5, "threshold": 0.5}
            if spec.key == "bloom"
            else None
        ),
        "category_id": "",
        "category_name": "",
        "color_match_info": {
            "source_feature_path": "",
            "target_feature_path": "",
            "target_image_path": "",
        },
        "effect_id": spec.effect_id,
        "enable_skin_tone_correction": False,
        "exclusion_group": [],
        "face_adjust_params": [],
        "formula_id": "",
        "id": eff_id,
        "intensity_key": "",
        "multi_language_current": "",
        "name": "",
        "panel_id": "",
        "platform": "all",
        "resource_id": spec.resource_id,
        "source_platform": 1,
        "sub_type": "none",
        "time_range": None,
        "type": spec.key,
        "value": round(float(norm_value), 6),
        "version": spec.version,
    }
    if spec.resource_id == LUMI_HUB_RESOURCE_ID:
        entry["path"] = path_str
        entry["lumi_hub_path"] = lumi_path_str
    return entry


HSL_CUSTOM_COLORS: Dict[int, str] = {
    0: "#FFE64444",  # 1: Red / Đỏ
    1: "#FFE69444",  # 2: Orange / Cam
    2: "#FFF2F224",  # 3: Yellow / Vàng
    3: "#FF45E644",  # 4: Green / Xanh lá
    4: "#FF45E6E6",  # 5: Cyan / Xanh lơ
    5: "#FF4595E6",  # 6: Blue / Xanh dương
    6: "#FF9545E6",  # 7: Purple / Tím
    7: "#FFE644E6",  # 8: Magenta / Hồng sẫm
}


def _default_hsl_channels() -> List[Dict[str, Any]]:
    return [
        {
            "color_type": idx,
            "enable": True,
            "hue": 0,
            "lightness": 0,
            "saturation": 0,
        }
        for idx in range(8)
    ]


def _build_capcut_hsl_channel_entry(
    ch_idx: int,
    hue: int = 0,
    saturation: int = 0,
    lightness: int = 0,
    interacting: bool = False,
    existing_id: Optional[str] = None,
) -> Dict[str, Any]:
    path_str, lumi_path_str = _resolve_lumi_hub_paths()
    return {
        "constant_material_id": str(uuid.uuid4()).upper(),
        "custom_color": HSL_CUSTOM_COLORS.get(ch_idx, "#FFE64444"),
        "hsl_color_type": int(ch_idx) + 1,
        "hue": int(hue),
        "id": existing_id or str(uuid.uuid4()).upper(),
        "interacting": bool(interacting),
        "lightness": int(lightness),
        "lumi_hub_path": lumi_path_str,
        "path": path_str,
        "resource_id": LUMI_HUB_RESOURCE_ID,
        "saturation": int(saturation),
        "source_platform": 1,
        "type": "hsl",
        "version": "1",
    }


def apply_color_adjustment(
    draft_data: Dict[str, Any],
    *,
    segment_ids: Optional[List[str]] = None,
    segment_id: Optional[str] = None,
    basic: Optional[Dict[str, float]] = None,
    basic_params: Optional[Dict[str, float]] = None,
    hsl: Optional[Union[Dict[str, Dict[str, float]], List[Dict[str, Any]]]] = None,
    hsl_channels: Optional[Union[Dict[str, Dict[str, float]], List[Dict[str, Any]]]] = None,
    hsl_enabled: Optional[bool] = None,
    unit: str = "ui",
    reset_unspecified: bool = False,
) -> Dict[str, Any]:
    """
    Apply, update, or reset Basic Color adjustments and 8-channel HSL on target video segments
    in a CapCut `draft_content.json` dictionary.

    - Passing `0` (or `0.0`) for any Basic Color slider removes that adjustment entry from the segment
      and `materials.effects`, matching CapCut's native reset behavior.
    - Passing `0` for `hue`, `saturation`, and `lightness` of all 8 HSL channels removes the HSL material
      when all channels are zero.
    """
    if segment_ids is None and segment_id:
        segment_ids = [segment_id]
    if basic is None and basic_params is not None:
        basic = basic_params
    if hsl is None and hsl_channels is not None:
        hsl = hsl_channels
    materials = draft_data.setdefault("materials", {})
    effects_list: List[Dict[str, Any]] = materials.setdefault("effects", [])
    hsl_list: List[Dict[str, Any]] = materials.setdefault("hsl", [])
    tracks: List[Dict[str, Any]] = draft_data.get("tracks") or []

    # Resolve canonical basic parameters
    resolved_basic: Dict[str, Tuple[ColorParamSpec, float]] = {}
    for raw_k, raw_v in (basic or {}).items():
        if raw_v is None:
            continue
        canon_k = COLOR_PARAM_ALIASES.get(raw_k.strip().lower(), raw_k.strip().lower())
        if canon_k not in BASIC_COLOR_SPECS:
            raise ValueError(
                f"Unsupported basic color parameter: {raw_k!r}. "
                f"Supported: {', '.join(sorted(BASIC_COLOR_SPECS.keys()))}"
            )
        spec = BASIC_COLOR_SPECS[canon_k]
        norm_v = _normalize_param_value(spec, float(raw_v), unit=unit)
        resolved_basic[canon_k] = (spec, norm_v)

    # Resolve canonical HSL channel updates: {channel_index: {"hue": int, "saturation": int, "lightness": int}}
    resolved_hsl: Dict[int, Dict[str, int]] = {}
    if isinstance(hsl, dict):
        for ch_key, ch_vals in hsl.items():
            key_norm = ch_key.strip().lower() if isinstance(ch_key, str) else ch_key
            if isinstance(key_norm, str) and key_norm.isdigit():
                key_norm = int(key_norm)
            if key_norm not in HSL_CHANNELS:
                raise ValueError(f"Unsupported HSL channel: {ch_key!r}")
            ch_idx = HSL_CHANNELS[key_norm][0]
            resolved_hsl[ch_idx] = {}
            for field_name in ("hue", "saturation", "lightness"):
                if field_name in ch_vals and ch_vals[field_name] is not None:
                    v_int = int(round(float(ch_vals[field_name])))
                    if not (-100 <= v_int <= 100):
                        raise ValueError(f"HSL {ch_key}.{field_name}={v_int} out of range [-100, 100]")
                    resolved_hsl[ch_idx][field_name] = v_int
    elif isinstance(hsl, list):
        for item in hsl:
            if not isinstance(item, dict):
                continue
            ch_raw = item.get("channel", item.get("color_type", 0))
            key_norm = ch_raw.strip().lower() if isinstance(ch_raw, str) else ch_raw
            if isinstance(key_norm, str) and key_norm.isdigit():
                key_norm = int(key_norm)
            if key_norm not in HSL_CHANNELS:
                raise ValueError(f"Unsupported HSL channel: {ch_raw!r}")
            ch_idx = HSL_CHANNELS[key_norm][0]
            resolved_hsl[ch_idx] = {}
            for field_name in ("hue", "saturation", "lightness"):
                if field_name in item and item[field_name] is not None:
                    v_int = int(round(float(item[field_name])))
                    if not (-100 <= v_int <= 100):
                        raise ValueError(f"HSL channel {ch_idx} {field_name}={v_int} out of range [-100, 100]")
                    resolved_hsl[ch_idx][field_name] = v_int

    # Locate target video segments
    target_segs: List[Dict[str, Any]] = []
    target_id_set = set(segment_ids) if segment_ids else None
    for trk in tracks:
        if not isinstance(trk, dict) or trk.get("type") not in ("video", "adjust"):
            continue
        for seg in trk.get("segments") or []:
            if not isinstance(seg, dict):
                continue
            if target_id_set is None or seg.get("id") in target_id_set:
                target_segs.append(seg)

    if target_id_set is not None and len(target_segs) != len(target_id_set):
        found_ids = {s.get("id") for s in target_segs}
        missing = [sid for sid in (segment_ids or []) if sid not in found_ids]
        raise KeyError(f"Video segment(s) not found: {', '.join(missing)}")

    effects_by_id: Dict[str, Dict[str, Any]] = {
        e["id"]: e for e in effects_list if isinstance(e, dict) and "id" in e
    }
    hsl_by_id: Dict[str, Dict[str, Any]] = {
        h["id"]: h for h in hsl_list if isinstance(h, dict) and "id" in h
    }

    affected_segment_ids: List[str] = []
    for seg in target_segs:
        seg_id = str(seg.get("id", ""))
        affected_segment_ids.append(seg_id)
        refs: List[str] = seg.setdefault("extra_material_refs", [])

        # Map existing basic color effects attached to this segment
        seg_color_eff_by_type: Dict[str, Dict[str, Any]] = {}
        for ref_id in list(refs):
            eff = effects_by_id.get(ref_id)
            if eff and eff.get("type") in BASIC_COLOR_SPECS:
                seg_color_eff_by_type[eff["type"]] = eff

        if reset_unspecified:
            for c_type, eff in list(seg_color_eff_by_type.items()):
                if c_type not in resolved_basic:
                    eid = eff["id"]
                    if eid in refs:
                        refs.remove(eid)
                    if eff in effects_list:
                        effects_list.remove(eff)
                    effects_by_id.pop(eid, None)
                    seg_color_eff_by_type.pop(c_type, None)

        # Apply basic color adjustments
        for c_type, (spec, norm_v) in resolved_basic.items():
            existing_eff = seg_color_eff_by_type.get(c_type)
            if abs(norm_v) < 1e-7:
                # Value 0 disables/removes the entry
                if existing_eff is not None:
                    eid = existing_eff["id"]
                    if eid in refs:
                        refs.remove(eid)
                    if existing_eff in effects_list:
                        effects_list.remove(existing_eff)
                    effects_by_id.pop(eid, None)
                    seg_color_eff_by_type.pop(c_type, None)
                if c_type == "smart_color_adjust":
                    seg["enable_smart_color_adjust"] = False
            else:
                if existing_eff is not None:
                    existing_eff["value"] = round(float(norm_v), 6)
                    if c_type == "bloom" and isinstance(existing_eff.get("bloom_params"), dict):
                        existing_eff["bloom_params"]["intensity"] = round(float(norm_v), 6)
                else:
                    new_eff = _build_color_effect_entry(spec, norm_v)
                    effects_list.append(new_eff)
                    effects_by_id[new_eff["id"]] = new_eff
                    refs.append(new_eff["id"])
                    seg_color_eff_by_type[c_type] = new_eff
                if c_type == "smart_color_adjust":
                    seg["enable_smart_color_adjust"] = True

        # Update HSL if requested (CapCut PC 9.7.1 native per-channel hsl_color_type 1..8 schema)
        if resolved_hsl or reset_unspecified:
            seg_hsl_by_ch: Dict[int, Dict[str, Any]] = {}
            for ref_id in list(refs):
                h_mat = hsl_by_id.get(ref_id)
                if not h_mat:
                    continue
                if "channels" in h_mat:
                    # Migrate legacy multi-channel HSL entry into per-channel entries
                    for ch_obj in h_mat.get("channels") or []:
                        c_idx = int(ch_obj.get("color_type", -1))
                        h_v = int(ch_obj.get("hue", 0))
                        s_v = int(ch_obj.get("saturation", 0))
                        l_v = int(ch_obj.get("lightness", 0))
                        if 0 <= c_idx <= 7 and (h_v != 0 or s_v != 0 or l_v != 0):
                            new_h = _build_capcut_hsl_channel_entry(c_idx, h_v, s_v, l_v)
                            hsl_list.append(new_h)
                            hsl_by_id[new_h["id"]] = new_h
                            refs.append(new_h["id"])
                            seg_hsl_by_ch[c_idx] = new_h
                    if ref_id in refs:
                        refs.remove(ref_id)
                    if h_mat in hsl_list:
                        hsl_list.remove(h_mat)
                    hsl_by_id.pop(ref_id, None)
                else:
                    ctype = int(h_mat.get("hsl_color_type") or 0)
                    if 1 <= ctype <= 8:
                        seg_hsl_by_ch[ctype - 1] = h_mat

            if reset_unspecified:
                for c_idx, h_mat in list(seg_hsl_by_ch.items()):
                    if c_idx not in resolved_hsl:
                        hid = h_mat["id"]
                        if hid in refs:
                            refs.remove(hid)
                        if h_mat in hsl_list:
                            hsl_list.remove(h_mat)
                        hsl_by_id.pop(hid, None)
                        seg_hsl_by_ch.pop(c_idx, None)

            for ch_idx, updates in resolved_hsl.items():
                existing_h = seg_hsl_by_ch.get(ch_idx)
                h_val = int(updates.get("hue", existing_h.get("hue", 0) if existing_h else 0))
                s_val = int(updates.get("saturation", existing_h.get("saturation", 0) if existing_h else 0))
                l_val = int(updates.get("lightness", existing_h.get("lightness", 0) if existing_h else 0))
                if h_val == 0 and s_val == 0 and l_val == 0:
                    if existing_h is not None:
                        hid = existing_h["id"]
                        if hid in refs:
                            refs.remove(hid)
                        if existing_h in hsl_list:
                            hsl_list.remove(existing_h)
                        hsl_by_id.pop(hid, None)
                        seg_hsl_by_ch.pop(ch_idx, None)
                else:
                    if existing_h is not None:
                        existing_h["hue"] = h_val
                        existing_h["saturation"] = s_val
                        existing_h["lightness"] = l_val
                        existing_h["custom_color"] = HSL_CUSTOM_COLORS.get(ch_idx, "#FFE64444")
                        existing_h["resource_id"] = LUMI_HUB_RESOURCE_ID
                        existing_h["source_platform"] = 1
                    else:
                        new_h = _build_capcut_hsl_channel_entry(ch_idx, h_val, s_val, l_val)
                        hsl_list.append(new_h)
                        hsl_by_id[new_h["id"]] = new_h
                        refs.append(new_h["id"])
                        seg_hsl_by_ch[ch_idx] = new_h

            # Mark first active HSL channel as interacting=True, others False
            for idx_order, (_, h_mat) in enumerate(sorted(seg_hsl_by_ch.items())):
                h_mat["interacting"] = (idx_order == 0)

            seg["enable_hsl"] = bool(seg_hsl_by_ch)

        has_any_adjust = bool(seg_color_eff_by_type) or bool(seg.get("enable_hsl"))
        seg["enable_adjust"] = has_any_adjust
        seg["enable_color_correct_adjust"] = has_any_adjust

    readback = read_color_adjustments(draft_data, segment_ids=affected_segment_ids)
    return {
        "affected_segments": affected_segment_ids,
        "segments": readback["segments"],
    }


def read_color_adjustments(
    draft_data: Dict[str, Any],
    *,
    segment_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Programmatically read back all Basic Color adjustments and 8-channel HSL parameters
    from a CapCut `draft_content.json` dictionary without vision.
    """
    materials = draft_data.get("materials") or {}
    effects_by_id = {
        e["id"]: e for e in (materials.get("effects") or []) if isinstance(e, dict) and "id" in e
    }
    hsl_by_id = {
        h["id"]: h for h in (materials.get("hsl") or []) if isinstance(h, dict) and "id" in h
    }

    target_set = set(segment_ids) if segment_ids else None
    segments_report: List[Dict[str, Any]] = []

    for trk_idx, trk in enumerate(draft_data.get("tracks") or []):
        if not isinstance(trk, dict) or trk.get("type") not in ("video", "adjust"):
            continue
        for seg_idx, seg in enumerate(trk.get("segments") or []):
            if not isinstance(seg, dict):
                continue
            seg_id = str(seg.get("id", ""))
            if target_set is not None and seg_id not in target_set:
                continue

            refs = seg.get("extra_material_refs") or []
            basic_readback: Dict[str, Dict[str, Any]] = {}
            hsl_readback: Dict[str, Dict[str, Any]] = {}
            has_hsl_ref = any(r in hsl_by_id for r in refs) or bool(seg.get("enable_hsl", False))
            if has_hsl_ref:
                for c_idx in range(8):
                    _, ch_en, ch_vi = HSL_CHANNELS[c_idx]
                    hsl_readback[ch_en] = {
                        "color_type": c_idx,
                        "vi_name": ch_vi,
                        "enable": True,
                        "hue": 0,
                        "saturation": 0,
                        "lightness": 0,
                        "is_active": False,
                    }

            for ref_id in refs:
                eff = effects_by_id.get(ref_id)
                if eff and eff.get("type") in BASIC_COLOR_SPECS:
                    c_type = eff["type"]
                    spec = BASIC_COLOR_SPECS[c_type]
                    norm_val = float(eff.get("value") or 0.0)
                    ui_val = round(norm_val * spec.divisor, 2)
                    basic_readback[c_type] = {
                        "effect_material_id": eff["id"],
                        "resource_id": str(eff.get("resource_id", "")),
                        "version": str(eff.get("version", "")),
                        "panel_section": spec.panel_section,
                        "vi_name": spec.vi_name,
                        "en_name": spec.en_name,
                        "normalized_value": round(norm_val, 6),
                        "ui_slider_value": ui_val,
                        "ui_range": [spec.ui_min, spec.ui_max],
                    }

                hsl_mat = hsl_by_id.get(ref_id)
                if hsl_mat:
                    if "channels" in hsl_mat:
                        for ch in hsl_mat.get("channels") or []:
                            c_idx = int(ch.get("color_type", 0))
                            _, ch_en, ch_vi = HSL_CHANNELS.get(c_idx, (c_idx, f"ch_{c_idx}", f"Kênh {c_idx}"))
                            h_val = int(ch.get("hue", 0))
                            s_val = int(ch.get("saturation", 0))
                            l_val = int(ch.get("lightness", 0))
                            hsl_readback[ch_en] = {
                                "color_type": c_idx,
                                "vi_name": ch_vi,
                                "enable": bool(ch.get("enable", True)),
                                "hue": h_val,
                                "saturation": s_val,
                                "lightness": l_val,
                                "is_active": bool(h_val != 0 or s_val != 0 or l_val != 0),
                            }
                    else:
                        ctype = int(hsl_mat.get("hsl_color_type") or 0)
                        if 1 <= ctype <= 8:
                            c_idx = ctype - 1
                            _, ch_en, ch_vi = HSL_CHANNELS[c_idx]
                            h_val = int(hsl_mat.get("hue", 0))
                            s_val = int(hsl_mat.get("saturation", 0))
                            l_val = int(hsl_mat.get("lightness", 0))
                            hsl_readback[ch_en] = {
                                "color_type": c_idx,
                                "vi_name": ch_vi,
                                "enable": True,
                                "hue": h_val,
                                "saturation": s_val,
                                "lightness": l_val,
                                "is_active": bool(h_val != 0 or s_val != 0 or l_val != 0),
                            }

            segments_report.append({
                "segment_id": seg_id,
                "track_index": trk_idx,
                "segment_index": seg_idx,
                "enable_adjust": bool(seg.get("enable_adjust", False)),
                "enable_hsl": bool(seg.get("enable_hsl", False)),
                "enable_smart_color_adjust": bool(seg.get("enable_smart_color_adjust", False)),
                "basic_color": basic_readback,
                "hsl_channels": hsl_readback,
            })

    return {
        "segment_count": len(segments_report),
        "segments": segments_report,
    }


def set_track_mute(
    draft_data: Dict[str, Any],
    *,
    muted: bool = True,
    track_id: Optional[str] = None,
    track_index: Optional[int] = None,
    track_type: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Mute or unmute one or more tracks in a CapCut `draft_content.json` dictionary.
    CapCut stores track mute in bit 0 of `track["attribute"]` (`1` = muted, `0` = unmuted).
    """
    tracks = draft_data.get("tracks") or []
    updated_tracks: List[Dict[str, Any]] = []

    for idx, trk in enumerate(tracks):
        if not isinstance(trk, dict):
            continue
        match = False
        if track_id is not None and trk.get("id") == track_id:
            match = True
        elif track_index is not None and idx == int(track_index):
            match = True
        elif track_id is None and track_index is None and track_type is not None and trk.get("type") == track_type:
            match = True

        if match:
            curr_attr = int(trk.get("attribute") or 0)
            if muted:
                new_attr = curr_attr | 1
            else:
                new_attr = curr_attr & ~1
            trk["attribute"] = new_attr
            updated_tracks.append({
                "track_index": idx,
                "track_id": trk.get("id", ""),
                "track_type": trk.get("type", ""),
                "attribute": new_attr,
                "muted": bool(new_attr & 1),
            })

    if not updated_tracks:
        raise KeyError(
            f"No matching track found for track_id={track_id!r}, track_index={track_index!r}, track_type={track_type!r}"
        )

    return {
        "updated_count": len(updated_tracks),
        "updated_tracks": updated_tracks,
        "all_tracks": read_track_mute_states(draft_data),
    }


def read_track_mute_states(draft_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Read mute state (`attribute & 1`) of all tracks in a CapCut draft."""
    result: List[Dict[str, Any]] = []
    for idx, trk in enumerate(draft_data.get("tracks") or []):
        if not isinstance(trk, dict):
            continue
        attr = int(trk.get("attribute") or 0)
        result.append({
            "track_index": idx,
            "track_id": str(trk.get("id", "")),
            "track_type": str(trk.get("type", "")),
            "track_name": str(trk.get("name", "")),
            "segment_count": len(trk.get("segments") or []),
            "attribute": attr,
            "muted": bool(attr & 1),
        })
    return result


def build_ffmpeg_vf_from_color_adjustments(
    seg_color_info: Dict[str, Any],
) -> List[str]:
    """
    Translate a segment's Basic Color (all 22/22 CapCut parameters) + 8-Channel HSL adjustments
    (from `read_color_adjustments`) into FFmpeg video filters (`selectivecolor`, `vibrance`,
    `hue`, `colorlevels`, `colorbalance`, `unsharp`, `vignette`, `noise`) supported natively
    by CapCut's bundled `ffmpeg.exe`.
    """
    vf_chain: List[str] = []
    basic = seg_color_info.get("basic_color") or {}
    hsl = seg_color_info.get("hsl_channels") or {}

    def _norm(key: str) -> float:
        return float((basic.get(key) or {}).get("normalized_value", 0.0))

    # 1. Per-channel 8-Color HSL via `selectivecolor` (isolates Red, Orange, Yellow, Green, Cyan, Blue, Purple, Magenta)
    # CMYK accumulators per selectivecolor range: [C, M, Y, K]
    sel_ranges: Dict[str, List[float]] = {
        "reds": [0.0, 0.0, 0.0, 0.0],
        "yellows": [0.0, 0.0, 0.0, 0.0],
        "greens": [0.0, 0.0, 0.0, 0.0],
        "cyans": [0.0, 0.0, 0.0, 0.0],
        "blues": [0.0, 0.0, 0.0, 0.0],
        "magentas": [0.0, 0.0, 0.0, 0.0],
        "whites": [0.0, 0.0, 0.0, 0.0],
        "blacks": [0.0, 0.0, 0.0, 0.0],
    }

    def _add_cmyk(target: str, c: float, m: float, y: float, k: float) -> None:
        arr = sel_ranges[target]
        arr[0] = max(-1.0, min(1.0, arr[0] + c))
        arr[1] = max(-1.0, min(1.0, arr[1] + m))
        arr[2] = max(-1.0, min(1.0, arr[2] + y))
        arr[3] = max(-1.0, min(1.0, arr[3] + k))

    for ch_name, ch_data in hsl.items():
        if not isinstance(ch_data, dict) or not ch_data.get("is_active"):
            continue
        h = float(ch_data.get("hue", 0.0)) / 100.0
        s = float(ch_data.get("saturation", 0.0)) / 100.0
        l = float(ch_data.get("lightness", 0.0)) / 100.0
        if ch_name == "red":
            _add_cmyk("reds", -0.85 * s, 0.45 * s - 0.50 * h, 0.45 * s + 0.50 * h, -0.65 * l)
        elif ch_name == "orange":
            _add_cmyk("reds", -0.50 * s, 0.15 * s - 0.35 * h, 0.45 * s + 0.35 * h, -0.40 * l)
            _add_cmyk("yellows", -0.40 * s, 0.10 * s - 0.30 * h, 0.45 * s + 0.30 * h, -0.35 * l)
        elif ch_name == "yellow":
            _add_cmyk("yellows", -0.45 * s + 0.50 * h, -0.45 * s - 0.50 * h, 0.85 * s, -0.65 * l)
        elif ch_name == "green":
            _add_cmyk("greens", 0.55 * s + 0.50 * h, -0.85 * s, 0.55 * s - 0.50 * h, -0.65 * l)
        elif ch_name == "cyan":
            _add_cmyk("cyans", 0.85 * s, -0.45 * s + 0.50 * h, -0.45 * s - 0.50 * h, -0.65 * l)
        elif ch_name == "blue":
            _add_cmyk("blues", 0.45 * s - 0.50 * h, 0.45 * s + 0.50 * h, -0.85 * s, -0.65 * l)
        elif ch_name == "purple":
            _add_cmyk("blues", 0.15 * s - 0.35 * h, 0.50 * s + 0.35 * h, -0.50 * s, -0.40 * l)
            _add_cmyk("magentas", 0.10 * s - 0.30 * h, 0.50 * s + 0.30 * h, -0.45 * s, -0.35 * l)
        elif ch_name == "magenta":
            _add_cmyk("magentas", -0.45 * s - 0.50 * h, 0.85 * s, -0.45 * s + 0.50 * h, -0.65 * l)

    # White & Black point Basic Color parameters (`white`, `black`) also map cleanly into selectivecolor whites/blacks
    white_norm = _norm("white")
    black_norm = _norm("black")
    if abs(white_norm) > 1e-4:
        _add_cmyk("whites", 0.0, 0.0, 0.0, -0.65 * white_norm)
    if abs(black_norm) > 1e-4:
        _add_cmyk("blacks", 0.0, 0.0, 0.0, -0.65 * black_norm)

    sel_parts: List[str] = []
    for rng_name, cmyk in sel_ranges.items():
        if any(abs(v) > 1e-4 for v in cmyk):
            sel_parts.append(f"{rng_name}='{cmyk[0]:.3f} {cmyk[1]:.3f} {cmyk[2]:.3f} {cmyk[3]:.3f}'")
    if sel_parts:
        vf_chain.append("selectivecolor=correction_method=absolute:" + ":".join(sel_parts))

    # 2. Brightness, Light Sensation, Backlight Correction & Saturation (`hue` filter)
    b_norm = _norm("brightness")
    light_norm = _norm("light_sensation")
    backlight_norm = _norm("backlight_correction")
    s_norm = _norm("saturation")
    fade_norm = _norm("fade")
    smart_norm = _norm("smart_color_adjust")

    hue_b = max(
        -5.0,
        min(
            5.0,
            (
                b_norm * 0.35
                + light_norm * 0.22
                + backlight_norm * 0.18
                + fade_norm * 0.08
                + smart_norm * 0.06
            )
            * 3.0,
        ),
    )
    hue_s = max(0.0, min(3.0, 1.0 + s_norm * 0.85 + smart_norm * 0.18))

    if abs(hue_b) > 1e-4 or abs(hue_s - 1.0) > 1e-4:
        vf_chain.append(f"hue=h=0.00:s={hue_s:.4f}:b={hue_b:.4f}")

    # 3. Color Soften, Dehaze & Smart Color Vibrance (`vibrance` filter)
    color_soften_norm = _norm("color_soften")
    dehaze_norm = _norm("color_dehaze")
    vib_intensity = max(
        -2.0,
        min(2.0, -color_soften_norm * 0.75 + dehaze_norm * 0.45 + smart_norm * 0.55),
    )
    if abs(vib_intensity) > 1e-4:
        vf_chain.append(f"vibrance=intensity={vib_intensity:.3f}")

    # 4. Contrast, Fade, Color Levels, White/Black & Dehaze (`colorlevels` filter)
    c_norm = _norm("contrast")
    levels_norm = _norm("color_levels")
    eff_contrast = (
        c_norm * 0.20
        + levels_norm * 0.16
        + dehaze_norm * 0.14
        + smart_norm * 0.08
        - fade_norm * 0.10
    )
    if abs(eff_contrast) > 1e-4 or abs(white_norm) > 1e-4 or abs(black_norm) > 1e-4:
        imin = max(0.0, min(0.40, max(0.0, eff_contrast) + max(0.0, -black_norm * 0.12)))
        imax = max(0.60, min(1.0, 1.0 - max(0.0, eff_contrast) - max(0.0, white_norm * 0.12)))
        omin = max(0.0, min(0.40, max(0.0, -eff_contrast) + max(0.0, black_norm * 0.12)))
        omax = max(0.60, min(1.0, 1.0 - max(0.0, -eff_contrast) - max(0.0, -white_norm * 0.12)))
        vf_chain.append(
            f"colorlevels=rimin={imin:.4f}:gimin={imin:.4f}:bimin={imin:.4f}:"
            f"rimax={imax:.4f}:gimax={imax:.4f}:bimax={imax:.4f}:"
            f"romin={omin:.4f}:gomin={omin:.4f}:bomin={omin:.4f}:"
            f"romax={omax:.4f}:gomax={omax:.4f}:bomax={omax:.4f}"
        )

    # 5. Temperature, Tone, Highlight, Shadow, Backlight & Bloom (`colorbalance`)
    temp_norm = _norm("temperature")
    tone_norm = _norm("tone")
    hi_norm = _norm("highlight")
    sh_norm = _norm("shadow")
    bloom_norm = _norm("bloom")

    if any(abs(x) > 1e-4 for x in (temp_norm, tone_norm, hi_norm, sh_norm, backlight_norm, bloom_norm)):
        rm = max(-1.0, min(1.0, temp_norm * 0.30 + tone_norm * 0.15))
        gm = max(-1.0, min(1.0, -tone_norm * 0.25))
        bm = max(-1.0, min(1.0, -temp_norm * 0.30 + tone_norm * 0.15))
        hi_total = hi_norm * 0.25 + bloom_norm * 0.22 - backlight_norm * 0.12
        sh_total = sh_norm * 0.25 + backlight_norm * 0.28
        rh = max(-1.0, min(1.0, hi_total))
        gh = max(-1.0, min(1.0, hi_total))
        bh = max(-1.0, min(1.0, hi_total))
        rs = max(-1.0, min(1.0, sh_total))
        gs = max(-1.0, min(1.0, sh_total))
        bs = max(-1.0, min(1.0, sh_total))
        vf_chain.append(
            f"colorbalance=rm={rm:.3f}:gm={gm:.3f}:bm={bm:.3f}:"
            f"rh={rh:.3f}:gh={gh:.3f}:bh={bh:.3f}:rs={rs:.3f}:gs={gs:.3f}:bs={bs:.3f}"
        )

    # 6. Sharpen, Clear, Restore Detail & Bloom Soft-Glow (`unsharp`)
    sharpen_norm = _norm("sharpen")
    clear_norm = _norm("clear")
    restore_norm = _norm("restore_detail")
    if any(abs(x) > 1e-4 for x in (sharpen_norm, clear_norm, restore_norm, bloom_norm)):
        luma_amount = max(
            -1.5,
            min(
                3.5,
                sharpen_norm * 2.0
                + clear_norm * 1.25
                + restore_norm * 1.10
                - bloom_norm * 0.45,
            ),
        )
        if abs(luma_amount) > 1e-4:
            vf_chain.append(f"unsharp=5:5:{luma_amount:.2f}:5:5:0.0")

    # 7. Vignetting (`vignette`)
    vig_norm = _norm("vignetting")
    if abs(vig_norm) > 1e-4:
        angle = max(0.1, min(1.5, abs(vig_norm) * 0.8))
        mode = "backward" if vig_norm < 0 else "forward"
        vf_chain.append(f"vignette=angle={angle:.3f}:mode={mode}")

    # 8. Particle / Film Grain (`noise`)
    particle_norm = _norm("particle")
    if particle_norm > 1e-4:
        strength = max(1, min(40, int(round(particle_norm * 30))))
        vf_chain.append(f"noise=alls={strength}:allf=t+u")

    return vf_chain
