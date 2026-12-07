"""Built-in Skill: adaptive_color_skin — Automatic skin beauty & basic/HSL color grading."""

from __future__ import annotations

import copy
import importlib
import math
import sys
from pathlib import Path
from typing import Any

MANIFEST: dict[str, Any] = {
    "id": "adaptive_color_skin",
    "name": "Chỉnh Màu & Làm Đẹp Da Tự Động",
    "version": "1.0.0",
    "description": "Tự động cân bằng 22 thông số màu cơ bản, 8 kênh HSL và làm đẹp da (auto-beauty2/skin_management) theo cảnh quay.",
    "hooks": ["plan_shots", "apply_draft", "workbench_action"],
    "entrypoint": "core/jewelry/skills/builtins/adaptive_color_skin.py:run_skill",
    "requires_ai": False,
    "params_schema": {
        "type": "object",
        "properties": {
            "preset": {
                "type": "string",
                "enum": ["jewelry_natural", "warm_luxury", "cool_jade", "studio_bright"],
                "default": "jewelry_natural",
            },
            "brightness": {"type": "number", "default": 5.0, "minimum": -50.0, "maximum": 50.0},
            "contrast": {"type": "number", "default": 8.0, "minimum": -50.0, "maximum": 50.0},
            "saturation": {"type": "number", "default": 6.0, "minimum": -50.0, "maximum": 50.0},
            "temperature": {"type": "number", "default": 2.0, "minimum": -50.0, "maximum": 50.0},
            "skin_smooth": {"type": "number", "default": 38.0, "minimum": 0.0, "maximum": 100.0},
            "skin_whiten": {"type": "number", "default": 25.0, "minimum": 0.0, "maximum": 100.0},
        },
    },
}

_PRESETS: dict[str, dict[str, Any]] = {
    "jewelry_natural": {
        "basic": {"brightness": 5.0, "contrast": 8.0, "saturation": 6.0, "temperature": 2.0, "sharpen": 14.0, "clear": 8.0},
        "hsl": {"red": {"saturation": 12}, "orange": {"saturation": 8, "lightness": 4}},
        "skin": {"smooth": 38.0, "whitening": 25.0, "acne_removal": 24.0, "wrinkle_removal": 20.0},
    },
    "warm_luxury": {
        "basic": {"brightness": 6.0, "contrast": 10.0, "saturation": 8.0, "temperature": 6.0, "highlight": -4.0, "sharpen": 16.0},
        "hsl": {"orange": {"saturation": 12, "lightness": 5}, "yellow": {"saturation": 10}},
        "skin": {"smooth": 40.0, "whitening": 22.0, "acne_removal": 25.0, "wrinkle_removal": 22.0},
    },
    "cool_jade": {
        "basic": {"brightness": 4.0, "contrast": 8.0, "saturation": 9.0, "temperature": -4.0, "clear": 12.0, "sharpen": 15.0},
        "hsl": {"green": {"saturation": 16, "lightness": 4}, "cyan": {"saturation": 10}},
        "skin": {"smooth": 36.0, "whitening": 28.0, "acne_removal": 22.0, "wrinkle_removal": 18.0},
    },
    "studio_bright": {
        "basic": {"brightness": 9.0, "contrast": 6.0, "saturation": 5.0, "shadow": 8.0, "sharpen": 12.0},
        "hsl": {"red": {"saturation": 10}, "orange": {"lightness": 6}},
        "skin": {"smooth": 42.0, "whitening": 30.0, "acne_removal": 25.0, "wrinkle_removal": 20.0},
    },
}

_SKIN_KEY_MAP = {
    "smooth": "smooth",
    "skin_smooth": "smooth",
    "whiten": "whitening",
    "whitening": "whitening",
    "skin_whiten": "whitening",
    "brighten": "whitening",
    "blemish": "acne_removal",
    "acne_removal": "acne_removal",
    "wrinkle": "wrinkle_removal",
    "wrinkle_removal": "wrinkle_removal",
    "face_lift": "face_lift",
    "even": "even",
}


def _mate_lib():
    root = Path(__file__).resolve().parents[4] / "capcut-mate" / "src"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return importlib.import_module("pyJianYingDraft")


def _parse_hsl_int(val: Any) -> int | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    fval = float(val)
    if not math.isfinite(fval):
        return None
    return max(-100, min(100, int(round(fval))))


def _safe_check_flag(val: Any, default: int) -> int:
    if val is None or isinstance(val, bool):
        return default
    if isinstance(val, int):
        return val or default
    if isinstance(val, float):
        if not math.isfinite(val):
            return default
        return int(val) or default
    if isinstance(val, str):
        txt = val.strip()
        if not txt:
            return default
        try:
            return int(txt, 10) or default
        except ValueError:
            return default
    return default


def _clamp_params(cfg: dict[str, Any], preset_name: str) -> tuple[dict[str, float], dict[str, dict[str, int]], dict[str, float]]:
    lib = _mate_lib()
    colors_mod = importlib.import_module(f"{lib.__name__}.color_adjustment")
    base_preset = _PRESETS.get(preset_name, _PRESETS["jewelry_natural"])

    basic: dict[str, float] = dict(base_preset["basic"])
    basic_override = cfg.get("basic_color") or cfg.get("color") or {}
    merged_basic_inputs = {**cfg, **(basic_override if isinstance(basic_override, dict) else {})}
    for raw_k, raw_v in merged_basic_inputs.items():
        if isinstance(raw_v, bool) or not isinstance(raw_v, (int, float)):
            continue
        fval = float(raw_v)
        if not math.isfinite(fval):
            continue
        k_str = str(raw_k).strip().lower()
        if k_str in {"sat"}:
            k_str = "saturation"
        elif k_str in {"exposure"}:
            k_str = "brightness"
        elif k_str in {"sharp"}:
            k_str = "sharpen"
        canonical = colors_mod.COLOR_PARAM_ALIASES.get(k_str, k_str)
        spec = colors_mod.BASIC_COLOR_SPECS.get(canonical)
        if spec is not None:
            basic[canonical] = round(max(spec.ui_min, min(spec.ui_max, fval)), 2)

    hsl: dict[str, dict[str, int]] = {k: dict(v) for k, v in base_preset["hsl"].items()}
    raw_hsl = cfg.get("hsl")
    if isinstance(raw_hsl, dict):
        for ch, ch_val in raw_hsl.items():
            if ch in {"red", "orange", "yellow", "green", "cyan", "blue", "purple", "magenta"}:
                base_ch = base_preset["hsl"].get(ch, {})
                if isinstance(ch_val, list) and len(ch_val) >= 3:
                    parsed_ch: dict[str, int] = {}
                    for fld, raw_el in zip(("hue", "saturation", "lightness"), ch_val[:3]):
                        parsed_v = _parse_hsl_int(raw_el)
                        if parsed_v is not None:
                            parsed_ch[fld] = parsed_v
                        elif fld in base_ch:
                            parsed_ch[fld] = int(base_ch[fld])
                    if parsed_ch:
                        hsl[ch] = parsed_ch
                elif isinstance(ch_val, dict):
                    parsed_ch = dict(base_ch) if ch in base_preset["hsl"] else {}
                    for fld, val in ch_val.items():
                        if fld in {"hue", "saturation", "lightness"}:
                            parsed_v = _parse_hsl_int(val)
                            if parsed_v is not None:
                                parsed_ch[fld] = parsed_v
                    if parsed_ch:
                        hsl[ch] = parsed_ch

    skin: dict[str, float] = dict(base_preset["skin"])
    raw_skin = cfg.get("skin") or {}
    merged_skin = {**cfg, **(raw_skin if isinstance(raw_skin, dict) else {})}
    for raw_k, raw_v in merged_skin.items():
        if isinstance(raw_v, bool) or not isinstance(raw_v, (int, float)):
            continue
        fval = float(raw_v)
        if not math.isfinite(fval):
            continue
        mapped = _SKIN_KEY_MAP.get(str(raw_k).strip().lower())
        if mapped:
            skin[mapped] = round(max(0.0, min(100.0, fval)), 2)

    return basic, hsl, skin


def _apply_to_native_draft(
    draft: dict[str, Any],
    basic: dict[str, float],
    hsl: dict[str, dict[str, int]],
    skin: dict[str, float],
    *,
    force_overwrite: bool = False,
    allow_color_adjustment: bool = True,
) -> dict[str, Any]:
    lib = _mate_lib()
    colors = importlib.import_module(f"{lib.__name__}.color_adjustment")
    beauty = importlib.import_module(f"{lib.__name__}.metadata.beauty_meta")
    figures = importlib.import_module(f"{lib.__name__}.video_segment")

    out = copy.deepcopy(draft)
    tracks = out.get("tracks")
    if not isinstance(tracks, list):
        tracks = []
        out["tracks"] = tracks
    materials = out.get("materials")
    if not isinstance(materials, dict):
        materials = {}
        out["materials"] = materials
    effects = materials.get("effects")
    if not isinstance(effects, list):
        effects = []
        materials["effects"] = effects
    videos = materials.get("videos")
    if not isinstance(videos, list):
        videos = []
        materials["videos"] = videos

    video_tracks = [t for t in tracks if isinstance(t, dict) and t.get("type") == "video"]
    main_tracks = [t for t in video_tracks if t.get("name") == "B-roll"] or [
        t for t in video_tracks if t.get("name") != "Logo" and _safe_check_flag(t.get("flag"), 0) == 0
    ]
    if not main_tracks and video_tracks:
        main_tracks = [t for t in video_tracks if t.get("name") != "Logo"]
    segments = [
        s
        for t in main_tracks
        for s in (t.get("segments") if isinstance(t.get("segments"), list) else [])
        if isinstance(s, dict)
    ]
    if not segments:
        return out

    by_id = {e.get("id"): e for e in effects if isinstance(e, dict) and e.get("id")}
    vid_mats_by_id = {
        v.get("id"): v
        for v in videos
        if isinstance(v, dict) and v.get("id")
    }

    # Apply color adjustment if allowed and not already active on segments (or if forced)
    has_existing_color = not allow_color_adjustment
    if allow_color_adjustment and not force_overwrite:
        rb = colors.read_color_adjustments(out)
        has_existing_color = any(
            any(abs(float(v.get("ui_slider_value") or 0.0)) > 1e-6 for v in (it.get("basic_color") or {}).values())
            or any(bool(v.get("is_active")) for v in (it.get("hsl_channels") or {}).values())
            for it in (rb.get("segments") or [])
        )
    if allow_color_adjustment and not has_existing_color:
        colors.apply_color_adjustment(
            out,
            segment_ids=[s["id"] for s in segments if s.get("id")],
            basic=basic,
            hsl=hsl,
            reset_unspecified=force_overwrite,
        )

    # Refresh effects index after apply_color_adjustment
    materials = out.get("materials")
    if not isinstance(materials, dict):
        materials = {}
        out["materials"] = materials
    effects = materials.get("effects")
    if not isinstance(effects, list):
        effects = []
        materials["effects"] = effects
    by_id = {e.get("id"): e for e in effects if isinstance(e, dict) and e.get("id")}

    for seg in segments:
        seg["enable_adjust"] = True
        refs = seg.get("extra_material_refs")
        if not isinstance(refs, list):
            refs = []
            seg["extra_material_refs"] = refs
        has_fig = any(isinstance(r, str) and (by_id.get(r) or {}).get("type") == "figure" for r in refs)
        has_root = any(isinstance(r, str) and (by_id.get(r) or {}).get("type") == "makeup_root" for r in refs)

        if force_overwrite or not has_fig:
            for b_key, b_val in skin.items():
                try:
                    meta = beauty.find_beauty_type("skin", b_key)
                except Exception:
                    continue
                ids = {meta.resource_id, meta.capcut_resource_id, meta.third_resource_id} - {""}
                if force_overwrite:
                    refs[:] = [
                        r
                        for r in refs
                        if not (
                            isinstance(r, str)
                            and (by_id.get(r) or {}).get("type") == "figure"
                            and (by_id.get(r) or {}).get("resource_id") in ids
                        )
                    ]
                if b_val <= 0:
                    continue
                eff = figures.FigureEffect(meta, b_val).export_json()
                effects.append(eff)
                by_id[eff["id"]] = eff
                refs.append(eff["id"])
                has_fig = True

        if has_fig and not has_root:
            root_eff = figures.FigureEffect(beauty.MAKEUP_ROOT, 0).export_json()
            effects.append(root_eff)
            by_id[root_eff["id"]] = root_eff
            refs.append(root_eff["id"])

        if has_fig:
            vmat = vid_mats_by_id.get(seg.get("material_id"))
            if vmat is not None:
                vmat["check_flag"] = _safe_check_flag(vmat.get("check_flag"), 62978047) | 0x01000010
                vmat["is_unified_beauty_mode"] = True
                vmat["is_set_beauty_mode"] = True

    if force_overwrite:
        referenced_ids = {
            r
            for trk in (out.get("tracks") if isinstance(out.get("tracks"), list) else [])
            if isinstance(trk, dict)
            for seg in (trk.get("segments") if isinstance(trk.get("segments"), list) else [])
            if isinstance(seg, dict)
            for r in (
                seg.get("extra_material_refs")
                if isinstance(seg.get("extra_material_refs"), list)
                else []
            )
            if isinstance(r, str)
        }
        effects[:] = [
            e
            for e in effects
            if not (
                isinstance(e, dict)
                and e.get("type") == "figure"
                and e.get("id") not in referenced_ids
            )
        ]

    return out


def run_skill(context: dict[str, Any], params: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = dict(params or {})
    preset_name = str(cfg.get("preset") or "jewelry_natural").strip()
    basic, hsl, skin = _clamp_params(cfg, preset_name)

    plan = dict(context.get("plan") or {}) if isinstance(context.get("plan"), dict) else {}
    draft = context.get("draft") if isinstance(context.get("draft"), dict) else None

    if plan:
        plan["adaptive_color_skin"] = {
            "preset": preset_name,
            "basic_color": basic,
            "hsl": hsl,
            "skin": skin,
        }

    out_draft = draft
    allow_color = bool(context.get("allow_color_adjustment", True)) and not bool(
        context.get("has_configured_color", False)
    )
    if isinstance(draft, dict) and "tracks" in draft:
        force = bool(cfg)
        out_draft = _apply_to_native_draft(
            draft,
            basic,
            hsl,
            skin,
            force_overwrite=force,
            allow_color_adjustment=allow_color,
        )

    return {
        "ok": True,
        "skill_id": "adaptive_color_skin",
        "preset": preset_name,
        "basic_color": basic,
        "color": basic,
        "hsl": hsl,
        "skin": skin,
        "plan": plan,
        "draft": out_draft,
    }
