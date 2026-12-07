"""Built-in Skill: animation_pack — Extensible video & text animation presets."""

from __future__ import annotations

import copy
import math
from typing import Any
from uuid import uuid4

from ...animations import animation_options

ANIMATION_PRESETS: dict[str, dict[str, Any]] = {
    "default": {
        "video_intro_id": "6740868384637850120",
        "video_outro_id": "",
        "text_intro_id": "6724921217721045515",
        "text_outro_id": "",
        "text_loop_id": "",
        "duration_ms": 280,
        "scope": "edges",
    },
    "luxury_subtle": {
        "video_intro_id": "6740868384637850120",
        "video_outro_id": "7535372963302886709",
        "text_intro_id": "7309782178110378498",
        "text_outro_id": "",
        "text_loop_id": "7648858733195365653",
        "duration_ms": 300,
        "scope": "edges",
    },
    "dynamic_jewelry": {
        "video_intro_id": "6798332733694153230",
        "video_outro_id": "",
        "text_intro_id": "7232172522752446977",
        "text_outro_id": "",
        "text_loop_id": "",
        "duration_ms": 250,
        "scope": "all",
    },
    "fade_clean": {
        "video_intro_id": "6740868384637850120",
        "video_outro_id": "7535372963302886709",
        "text_intro_id": "6724921217721045515",
        "text_outro_id": "",
        "text_loop_id": "",
        "duration_ms": 320,
        "scope": "edges",
    },
}

MANIFEST: dict[str, Any] = {
    "id": "animation_pack",
    "name": "Gói Hoạt Ảnh Chuyển Động & Chữ",
    "version": "1.0.0",
    "description": "Áp dụng bộ hoạt ảnh vào/ra/lặp đã xác minh từ CapCut catalog cho B-roll và phụ đề.",
    "hooks": ["plan_shots", "apply_draft", "workbench_action"],
    "entrypoint": "core/jewelry/skills/builtins/animation_pack.py:run_skill",
    "requires_ai": False,
    "params_schema": {
        "type": "object",
        "properties": {
            "preset": {
                "type": "string",
                "enum": list(ANIMATION_PRESETS.keys()),
                "default": "luxury_subtle",
            },
            "intro_id": {"type": "string", "default": ""},
            "outro_id": {"type": "string", "default": ""},
            "loop_id": {"type": "string", "default": ""},
            "duration_ms": {"type": "integer", "default": 280, "minimum": 100, "maximum": 2000},
            "scope": {"type": "string", "enum": ["edges", "all"], "default": "edges"},
        },
    },
}


def _ensure_refs_list(seg: dict[str, Any]) -> list[Any]:
    refs = seg.get("extra_material_refs")
    if not isinstance(refs, list):
        refs = []
        seg["extra_material_refs"] = refs
    return refs


def _safe_int(val: Any, default: int = 0) -> int:
    if isinstance(val, bool) or val is None:
        return default
    if isinstance(val, float) and not math.isfinite(val):
        return default
    try:
        return int(val)
    except (TypeError, ValueError, OverflowError):
        return default


def run_skill(context: dict[str, Any], params: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = dict(params or {})
    preset_name = str(cfg.get("preset") or "luxury_subtle").strip()
    if preset_name not in ANIMATION_PRESETS:
        return {
            "ok": False,
            "skill_id": "animation_pack",
            "error": f"Preset hoạt ảnh {preset_name!r} không tồn tại; chọn trong: {', '.join(ANIMATION_PRESETS)}.",
        }
    preset_cfg = dict(ANIMATION_PRESETS[preset_name])

    vid_in_opts = animation_options("in", media="video")
    vid_out_opts = animation_options("out", media="video")
    txt_in_opts = animation_options("in", media="text")
    txt_out_opts = animation_options("out", media="text")
    txt_loop_opts = animation_options("loop", media="text")

    intro_id = str(cfg.get("intro_id") or preset_cfg["video_intro_id"]).strip()
    outro_id = str(cfg.get("outro_id") or preset_cfg["video_outro_id"]).strip()
    text_intro_id = str(cfg.get("text_intro_id") or preset_cfg["text_intro_id"]).strip()
    text_outro_id = str(cfg.get("text_outro_id") or preset_cfg["text_outro_id"]).strip()
    loop_id = str(cfg.get("loop_id") or preset_cfg["text_loop_id"]).strip()

    if intro_id and intro_id not in vid_in_opts:
        return {
            "ok": False,
            "skill_id": "animation_pack",
            "error": f"Mã hoạt ảnh vào {intro_id!r} không có trong catalog CapCut đã xác minh.",
        }
    if outro_id and outro_id not in vid_out_opts:
        return {
            "ok": False,
            "skill_id": "animation_pack",
            "error": f"Mã hoạt ảnh ra {outro_id!r} không có trong catalog CapCut đã xác minh.",
        }
    if loop_id and loop_id not in txt_loop_opts:
        return {
            "ok": False,
            "skill_id": "animation_pack",
            "error": f"Mã hoạt ảnh lặp {loop_id!r} không có trong catalog CapCut đã xác minh.",
        }
    if text_intro_id and text_intro_id not in txt_in_opts:
        return {
            "ok": False,
            "skill_id": "animation_pack",
            "error": f"Mã hoạt ảnh chữ {text_intro_id!r} không hợp lệ.",
        }
    if text_outro_id and text_outro_id not in txt_out_opts:
        return {
            "ok": False,
            "skill_id": "animation_pack",
            "error": f"Mã hoạt ảnh chữ ra {text_outro_id!r} không hợp lệ.",
        }

    raw_dur = cfg.get("duration_ms")
    if raw_dur is None or raw_dur == "":
        raw_dur = preset_cfg["duration_ms"]
    if isinstance(raw_dur, bool) or (
        isinstance(raw_dur, float) and not math.isfinite(raw_dur)
    ):
        return {
            "ok": False,
            "skill_id": "animation_pack",
            "error": "Tham số duration_ms phải là số nguyên hợp lệ.",
        }
    try:
        parsed_dur = int(raw_dur)
    except (TypeError, ValueError, OverflowError):
        return {
            "ok": False,
            "skill_id": "animation_pack",
            "error": f"Tham số duration_ms không hợp lệ: {raw_dur!r}.",
        }
    duration_ms = max(100, min(2000, parsed_dur))
    scope = str(cfg.get("scope", preset_cfg["scope"]) or "edges").strip()
    if scope not in {"edges", "all"}:
        scope = "edges"

    plan = dict(context.get("plan") or {}) if isinstance(context.get("plan"), dict) else {}
    draft = context.get("draft") if isinstance(context.get("draft"), dict) else None

    if plan:
        plan["animation_preset"] = {
            "preset": preset_name,
            "intro_id": intro_id,
            "outro_id": outro_id,
            "text_intro_id": text_intro_id,
            "text_outro_id": text_outro_id,
            "loop_id": loop_id,
            "duration_ms": duration_ms,
            "scope": scope,
        }

    out_draft = draft
    applied_count = 0
    allow_video = bool(context.get("allow_video_animations", True))
    allow_text = bool(context.get("allow_text_animations", True))
    if isinstance(draft, dict) and "tracks" in draft:
        out_draft = copy.deepcopy(draft)
        tracks = out_draft.get("tracks")
        if not isinstance(tracks, list):
            tracks = []
            out_draft["tracks"] = tracks
        materials = out_draft.get("materials")
        if not isinstance(materials, dict):
            materials = {}
            out_draft["materials"] = materials
        mat_anims = materials.get("material_animations")
        if not isinstance(mat_anims, list):
            mat_anims = []
            materials["material_animations"] = mat_anims
        anims_by_id = {
            a.get("id"): a
            for a in mat_anims
            if isinstance(a, dict) and a.get("id")
        }
        for trk in tracks:
            if not isinstance(trk, dict):
                continue
            ttype = trk.get("type")
            if ttype == "video" and trk.get("name") != "Logo" and allow_video:
                raw_segs = trk.get("segments")
                segs = raw_segs if isinstance(raw_segs, list) else []
                for idx, seg in enumerate(segs):
                    if not isinstance(seg, dict):
                        continue
                    refs = _ensure_refs_list(seg)
                    if any(
                        isinstance(r, str) and r in anims_by_id and anims_by_id[r].get("animations")
                        for r in refs
                    ):
                        continue
                    tgt_tr = seg.get("target_timerange")
                    seg_dur = _safe_int(tgt_tr.get("duration") if isinstance(tgt_tr, dict) else 0)
                    if seg_dur <= 0:
                        continue
                    items: list[dict[str, Any]] = []
                    if intro_id in vid_in_opts and (scope == "all" or idx == 0):
                        a_dur = min(duration_ms * 1000, seg_dur // 2 if outro_id in vid_out_opts else seg_dur)
                        if a_dur > 0:
                            items.append(
                                dict(vid_in_opts[intro_id])
                                | {"start": 0, "duration": a_dur, "platform": "all", "anim_adjust_params": None}
                            )
                    if outro_id in vid_out_opts and (scope == "all" or idx == len(segs) - 1):
                        a_dur = min(duration_ms * 1000, seg_dur // 2 if items else seg_dur)
                        if a_dur > 0:
                            items.append(
                                dict(vid_out_opts[outro_id])
                                | {"start": seg_dur - a_dur, "duration": a_dur, "platform": "all", "anim_adjust_params": None}
                            )
                    if items:
                        aid = uuid4().hex
                        rec = {
                            "id": aid,
                            "type": "sticker_animation",
                            "multi_language_current": "none",
                            "animations": items,
                        }
                        mat_anims.append(rec)
                        anims_by_id[aid] = rec
                        refs.append(aid)
                        applied_count += 1
            elif ttype == "text" and allow_text:
                raw_text_segs = trk.get("segments")
                for seg in raw_text_segs if isinstance(raw_text_segs, list) else []:
                    if not isinstance(seg, dict):
                        continue
                    refs = _ensure_refs_list(seg)
                    if any(
                        isinstance(r, str) and r in anims_by_id and anims_by_id[r].get("animations")
                        for r in refs
                    ):
                        continue
                    tgt_tr = seg.get("target_timerange")
                    seg_dur = _safe_int(tgt_tr.get("duration") if isinstance(tgt_tr, dict) else 0)
                    if seg_dur <= 0:
                        continue
                    items = []
                    count = (
                        int(text_intro_id in txt_in_opts)
                        + int(text_outro_id in txt_out_opts)
                        + int(loop_id in txt_loop_opts)
                    )
                    if count and seg_dur >= count:
                        edge_dur = min(duration_ms * 1000, seg_dur // count)
                        in_dur = edge_dur if text_intro_id in txt_in_opts else 0
                        out_dur = edge_dur if text_outro_id in txt_out_opts else 0
                        loop_dur = max(0, seg_dur - in_dur - out_dur)
                        if text_intro_id in txt_in_opts and in_dur > 0:
                            items.append(
                                dict(txt_in_opts[text_intro_id])
                                | {"start": 0, "duration": in_dur, "platform": "all", "anim_adjust_params": None}
                            )
                        if text_outro_id in txt_out_opts and out_dur > 0:
                            items.append(
                                dict(txt_out_opts[text_outro_id])
                                | {"start": seg_dur - out_dur, "duration": out_dur, "platform": "all", "anim_adjust_params": None}
                            )
                        if loop_id in txt_loop_opts and loop_dur > 0:
                            items.append(
                                dict(txt_loop_opts[loop_id])
                                | {"start": in_dur, "duration": loop_dur, "platform": "all", "anim_adjust_params": None}
                            )
                    if items:
                        aid = uuid4().hex
                        rec = {
                            "id": aid,
                            "type": "sticker_animation",
                            "multi_language_current": "none",
                            "animations": items,
                        }
                        mat_anims.append(rec)
                        anims_by_id[aid] = rec
                        refs.append(aid)
                        applied_count += 1

    return {
        "ok": True,
        "skill_id": "animation_pack",
        "preset": preset_name,
        "applied_count": applied_count,
        "plan": plan,
        "draft": out_draft,
    }
