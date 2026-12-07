"""Built-in Skill: text_effect_pack — Native TextEffect, TextGlow, TextBubble & Vietnamese highlights."""

from __future__ import annotations

import copy
import json
import math
import re
import unicodedata
from typing import Any
from uuid import uuid4

from ...presentation_models import TextHighlightSettings
from ...text_highlights import highlight_ranges, style_ranges

DEFAULT_TEXT_EFFECT_ID = "7331666577588276485"
DEFAULT_TEXT_GLOW_EFFECT_ID = "7275977688924295736"
DEFAULT_TEXT_GLOW_RESOURCE_ID = "7275977688924295736"
DEFAULT_TEXT_BUBBLE_EFFECT_ID = "7106436387146108187"
DEFAULT_TEXT_BUBBLE_RESOURCE_ID = "7106436387146108187"
DEFAULT_HIGHLIGHT_COLOR = "#FFEC17"

DEFAULT_BLOOM_PARAMS: dict[str, Any] = {
    "color": [1.0, 0.9255, 0.0902, 1.0],
    "dir_x": 0.0,
    "dir_y": 0.0,
    "range": 0.35,
    "strength": 0.55,
}

MANIFEST: dict[str, Any] = {
    "id": "text_effect_pack",
    "name": "Gói Hiệu Ứng Chữ & Nhấn Từ Khóa",
    "version": "1.0.0",
    "description": "Áp dụng TextEffect, TextGlow, TextBubble và tô màu từ khóa tiếng Việt chuẩn UTF-8 NFD.",
    "hooks": ["plan_shots", "apply_draft", "workbench_action"],
    "entrypoint": "core/jewelry/skills/builtins/text_effect_pack.py:run_skill",
    "requires_ai": False,
    "params_schema": {
        "type": "object",
        "properties": {
            "text_effect_id": {"type": "string", "default": DEFAULT_TEXT_EFFECT_ID},
            "glow_id": {"type": "string", "default": DEFAULT_TEXT_GLOW_RESOURCE_ID},
            "bubble_id": {"type": "string", "default": ""},
            "highlight_color": {"type": "string", "default": DEFAULT_HIGHLIGHT_COLOR},
            "keywords": {"type": "array", "items": {"type": "string"}},
        },
    },
}


def _ensure_dict_path(root: dict[str, Any], *keys: str) -> dict[str, Any]:
    cur = root
    for k in keys:
        nxt = cur.get(k)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[k] = nxt
        cur = nxt
    return cur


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


def _hex_to_rgb01(hex_color: str, fallback: list[float] | None = None) -> list[float]:
    cleaned = str(hex_color or "").strip().lstrip("#")
    if len(cleaned) != 6:
        return list(fallback or [1.0, 1.0, 1.0])
    try:
        return [round(int(cleaned[i : i + 2], 16) / 255.0, 4) for i in (0, 2, 4)]
    except ValueError:
        return list(fallback or [1.0, 1.0, 1.0])


def extract_auto_keywords(text: str, extra_terms: list[str] | None = None, limit: int = 6) -> list[str]:
    max_limit = max(0, int(limit))
    if max_limit == 0:
        return []

    raw_text = str(text or "")
    cleaned_extras: list[str] = []
    seen_extras: set[str] = set()
    for t in extra_terms or []:
        cleaned = " ".join(str(t or "").split())
        if not cleaned:
            continue
        folded = unicodedata.normalize("NFC", cleaned).casefold()
        if folded not in seen_extras:
            seen_extras.add(folded)
            cleaned_extras.append(cleaned)

    if not raw_text.strip():
        return cleaned_extras[:max_limit]

    terms: list[str] = []
    matched_folded: set[str] = set()
    for cleaned in cleaned_extras:
        if len(cleaned) <= 2000 and highlight_ranges(
            raw_text, TextHighlightSettings(enabled=True, terms=cleaned)
        ):
            terms.append(cleaned)
            matched_folded.add(unicodedata.normalize("NFC", cleaned).casefold())
            if len(terms) >= max_limit:
                return terms

    min_target = max(1, min(max_limit, 3))
    if len(terms) < min_target:
        words = [w.strip(".,!?;:\"'()[]{}…“”‘’") for w in re.split(r"\s+", raw_text)]
        candidates = [w for w in words if len(w) >= 3 and any(ch.isalpha() for ch in w)]
        for w in candidates:
            folded = unicodedata.normalize("NFC", w).casefold()
            if folded in matched_folded:
                continue
            matched_folded.add(folded)
            terms.append(w)
            if len(terms) >= min_target:
                break

    return terms[:max_limit]


def build_styled_caption(
    cap: dict[str, Any],
    *,
    effect_id: str = DEFAULT_TEXT_EFFECT_ID,
    glow_id: str = DEFAULT_TEXT_GLOW_RESOURCE_ID,
    bubble_id: str = "",
    highlight_color: str = DEFAULT_HIGHLIGHT_COLOR,
    default_keywords: list[str] | None = None,
) -> dict[str, Any]:
    txt = str(cap.get("text") or "")
    raw_kws = cap.get("keywords")
    if isinstance(raw_kws, str):
        kws = [k.strip() for k in raw_kws.split(",") if k.strip()]
    elif isinstance(raw_kws, list):
        kws = [str(k).strip() for k in raw_kws if str(k).strip()]
    else:
        kws = list(default_keywords or [])
    if not kws and txt.strip():
        kws = extract_auto_keywords(txt, limit=3)

    base_color = str(cap.get("color") or "#FFFFFF")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", base_color):
        base_color = "#FFFFFF"
    kw_hex = str(highlight_color or DEFAULT_HIGHLIGHT_COLOR)
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", kw_hex):
        kw_hex = DEFAULT_HIGHLIGHT_COLOR

    hl_settings = (
        TextHighlightSettings(
            enabled=True,
            terms="\n".join(kws),
            color=kw_hex,
            bold=True,
        )
        if kws and txt
        else None
    )
    ranges = style_ranges(txt, hl_settings) if txt else [(0, 0, False)]
    raw_size = cap.get("size")
    try:
        size = float(raw_size if raw_size is not None else 9.5)
    except (TypeError, ValueError, OverflowError):
        size = 9.5
    if not math.isfinite(size) or size <= 0:
        size = 9.5
    base_rgb = _hex_to_rgb01(base_color)
    kw_rgb = _hex_to_rgb01(kw_hex)

    styles: list[dict[str, Any]] = []
    for idx, (start, end, is_hl) in enumerate(ranges):
        st: dict[str, Any] = {
            "range": [int(start), int(end)],
            "size": size,
            "bold": True if is_hl else bool(cap.get("bold", True)),
            "fill": {"content": {"solid": {"color": kw_rgb if is_hl else base_rgb}}},
            "font": {"id": str(cap.get("font_resource_id") or ""), "path": ""},
        }
        if idx == 0 and effect_id:
            st["effectStyle"] = {"id": str(effect_id), "path": "C:"}
        styles.append(st)

    out_cap = dict(cap)
    out_cap["text"] = txt
    out_cap["styles"] = styles
    out_cap["content"] = json.dumps({"text": txt, "styles": styles}, ensure_ascii=False)
    out_cap["text_effect"] = {"enabled": bool(effect_id), "effect_id": effect_id, "resource_id": effect_id}
    out_cap["glow"] = {"enabled": bool(glow_id), "effect_id": glow_id, "resource_id": glow_id, "color": kw_hex}
    if bubble_id:
        out_cap["bubble"] = {"enabled": True, "effect_id": bubble_id, "resource_id": bubble_id}
    return out_cap


def _apply_native_draft_text_effects(
    draft: dict[str, Any],
    *,
    effect_id: str,
    glow_id: str,
    bubble_id: str,
    highlight_color: str,
    keywords: list[str],
    allow_text_highlights: bool = True,
) -> dict[str, Any]:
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
    raw_texts = materials.get("texts")
    if not isinstance(raw_texts, list):
        raw_texts = []
        materials["texts"] = raw_texts
    texts_by_id = {
        str(t.get("id")): t
        for t in raw_texts
        if isinstance(t, dict) and t.get("id")
    }
    effects_by_id = {
        str(e.get("id")): e
        for e in effects
        if isinstance(e, dict) and e.get("id")
    }

    for trk in tracks:
        if not isinstance(trk, dict) or trk.get("type") != "text":
            continue
        raw_segs = trk.get("segments")
        for seg in raw_segs if isinstance(raw_segs, list) else []:
            if not isinstance(seg, dict):
                continue
            refs = seg.get("extra_material_refs")
            if not isinstance(refs, list):
                refs = []
                seg["extra_material_refs"] = refs
            linked_types = {
                str((effects_by_id.get(r) or {}).get("type") or "")
                for r in refs
                if isinstance(r, str)
            }
            tmat = texts_by_id.get(str(seg.get("material_id") or ""))

            if effect_id and "text_effect" not in linked_types:
                eid = uuid4().hex.upper()
                eff_obj = {
                    "apply_target_type": 0,
                    "effect_id": str(effect_id),
                    "id": eid,
                    "resource_id": str(effect_id),
                    "source_platform": 1,
                    "type": "text_effect",
                    "value": 1.0,
                }
                effects.append(eff_obj)
                effects_by_id[eid] = eff_obj
                refs.append(eid)

            if glow_id and "bloom" not in linked_types:
                gid = uuid4().hex.upper()
                glow_obj = {
                    "adjust_params": [],
                    "algorithm_artifact_path": "",
                    "apply_target_type": 0,
                    "bloom_params": dict(DEFAULT_BLOOM_PARAMS),
                    "category_id": "",
                    "category_name": "",
                    "color_match_info": None,
                    "effect_id": str(glow_id),
                    "enable_skin_tone_correction": False,
                    "exclusion_group": [],
                    "face_adjust_params": [],
                    "formula_id": "",
                    "id": gid,
                    "intensity_key": "",
                    "multi_language_current": "",
                    "panel_id": "text_glow",
                    "platform": "all",
                    "request_id": "",
                    "resource_id": str(glow_id),
                    "source_platform": 0,
                    "sub_type": "none",
                    "time_range": None,
                    "type": "bloom",
                    "value": 0.0,
                    "version": "",
                }
                effects.append(glow_obj)
                effects_by_id[gid] = glow_obj
                refs.append(gid)
                if tmat is not None:
                    tmat["check_flag"] = _safe_check_flag(tmat.get("check_flag"), 7) | 64

            if bubble_id and "text_shape" not in linked_types:
                bid = uuid4().hex.upper()
                bub_obj = {
                    "apply_target_type": 0,
                    "effect_id": str(bubble_id),
                    "id": bid,
                    "resource_id": str(bubble_id),
                    "type": "text_shape",
                    "value": 1.0,
                }
                effects.append(bub_obj)
                effects_by_id[bid] = bub_obj
                refs.append(bid)

            if tmat is not None:
                raw_c = tmat.get("content", "")
                if isinstance(raw_c, str) and raw_c.strip().startswith("{"):
                    try:
                        obj = json.loads(raw_c)
                    except ValueError:
                        obj = None
                    if isinstance(obj, dict):
                        txt = str(obj.get("text") or "")
                        styles = obj.get("styles")
                        if isinstance(styles, list) and styles and isinstance(styles[0], dict):
                            eff_style = styles[0].get("effectStyle")
                            if effect_id and not (isinstance(eff_style, dict) and eff_style.get("id")):
                                styles[0]["effectStyle"] = {"id": str(effect_id), "path": "C:"}
                            if allow_text_highlights and len(styles) == 1 and txt.strip() and keywords:
                                hl_settings = TextHighlightSettings(
                                    enabled=True,
                                    terms="\n".join(keywords),
                                    color=highlight_color,
                                    bold=True,
                                )
                                ranges = style_ranges(txt, hl_settings)
                                if len(ranges) >= 2:
                                    kw_rgb = _hex_to_rgb01(highlight_color)
                                    new_styles = []
                                    for r_idx, (s_pos, e_pos, is_hl) in enumerate(ranges):
                                        st_copy = copy.deepcopy(styles[0])
                                        st_copy["range"] = [s_pos, e_pos]
                                        if r_idx > 0:
                                            st_copy.pop("effectStyle", None)
                                        if is_hl:
                                            _ensure_dict_path(st_copy, "fill", "content", "solid")["color"] = kw_rgb
                                            st_copy["bold"] = True
                                        new_styles.append(st_copy)
                                    obj["styles"] = new_styles
                        tmat["content"] = json.dumps(obj, ensure_ascii=False)
    return out


def run_skill(context: dict[str, Any], params: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = dict(params or {})
    plan = dict(context.get("plan") or {}) if isinstance(context.get("plan"), dict) else {}
    draft = context.get("draft") if isinstance(context.get("draft"), dict) else None

    effect_id = str(cfg.get("text_effect_id", DEFAULT_TEXT_EFFECT_ID) or DEFAULT_TEXT_EFFECT_ID).strip()
    glow_id = str(cfg.get("glow_id", DEFAULT_TEXT_GLOW_RESOURCE_ID) or DEFAULT_TEXT_GLOW_RESOURCE_ID).strip()
    bubble_id = str(cfg.get("bubble_id", "") or "").strip()
    hl_color = str(cfg.get("highlight_color", DEFAULT_HIGHLIGHT_COLOR) or DEFAULT_HIGHLIGHT_COLOR).strip()
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", hl_color):
        hl_color = DEFAULT_HIGHLIGHT_COLOR

    raw_kws = cfg.get("keywords") or plan.get("keywords") or context.get("keywords") or []
    if isinstance(raw_kws, str):
        keywords = [k.strip() for k in raw_kws.split(",") if k.strip()]
    elif isinstance(raw_kws, list):
        keywords = [str(k).strip() for k in raw_kws if str(k).strip()]
    else:
        keywords = []

    raw_captions = plan.get("captions") or context.get("captions") or []
    styled_captions: list[dict[str, Any]] = []
    if isinstance(raw_captions, list):
        for item in raw_captions:
            if isinstance(item, dict):
                styled_captions.append(
                    build_styled_caption(
                        item,
                        effect_id=effect_id,
                        glow_id=glow_id,
                        bubble_id=bubble_id,
                        highlight_color=hl_color,
                        default_keywords=keywords,
                    )
                )
        if styled_captions and "captions" in plan:
            plan["captions"] = styled_captions

    out_draft = draft
    allow_highlights = bool(context.get("allow_text_highlights", True))
    if isinstance(draft, dict) and "tracks" in draft:
        out_draft = _apply_native_draft_text_effects(
            draft,
            effect_id=effect_id,
            glow_id=glow_id,
            bubble_id=bubble_id,
            highlight_color=hl_color,
            keywords=keywords,
            allow_text_highlights=allow_highlights,
        )

    return {
        "ok": True,
        "skill_id": "text_effect_pack",
        "captions": styled_captions,
        "text_effect_id": effect_id,
        "glow_id": glow_id,
        "bubble_id": bubble_id,
        "highlight_color": hl_color,
        "plan": plan,
        "draft": out_draft,
    }
