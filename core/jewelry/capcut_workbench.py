# -*- coding: utf-8 -*-
"""CapCut Direct Workbench v5.0 — Production Backend Engine.

Supports:
- Scope B draft discovery: Sunny daily NAS drafts (via studio.jobs / delivery)
  AND local CapCut Desktop drafts (com.lveditor.draft via safe clone).
- Lossless bidirectional CapCut 9.8.0 <-> Workbench timeline adapter:
  * Main Video Track resolved via (type == 'video' and flag == 0), NEVER tracks[0].
  * Voice-Sync classification:
      - Type 1: Embedded audio on Main Video (has_audio & !has_sound_separated)
      - Type 2: CapCut detached audio (has_sound_separated=True <-> video_original_sound)
      - Type 3: Independent voice-over + B-roll
  * Preserves is_tone_modify = False (original pitch), clip-bound materials.time_marks,
    and deep-patches native JSON non-destructively while syncing duration + export_range.
- Server-side Smart Speed-Sync (TimelineElasticEngine 30fps cumulative error diffusion),
  Music Auto-Remix, Optional D1 Auto-Ducking (>= 1.2s pauses), FFmpeg Scene Edit Detection,
  Groq Whisper API (whisper-large-v3 + ProviderCache, T1), Native Structural & Lyra Lint,
  Safe Local Cloning, and Multi-Round Portable NAS Handoff.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import math
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from collections import OrderedDict
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

from draft_ai_agent.draft_store import DraftStore

from .build_history import device_identity as history_device_identity
from .build_history import load_history
from .capcut_env import (
    default_capcut_drafts_dir,
    default_capcut_local_appdata,
    find_capcut_executable,
)
from .draft import mate_library
from .material_catalog import catalog as material_catalog
from .media import prepare_audio, probe_media
from .models import MediaAsset
from .presentation import (
    font_options,
    is_local_windows_font_id,
    list_local_windows_fonts,
    resolve_local_windows_font,
)
from .project import (
    _CACHE_MISS,
    LOCAL_ZONE,
    ProjectT,
    _norm_project_key,
    _smb_cache_get,
    _smb_cache_set,
    atomic_json,
    invalidate_project_smb_cache,
)
from .providers import AudioProviders, ProviderCache, ProviderError, environment_key
from .transition_pool import transition_metadata
from .validation import DRAFTPATH_PLACEHOLDER, _resolve_draft_media_path

FPS = 30
MIN_CLIP_FRAMES = 12  # 0.4s minimum safe clip
US_PER_SEC = 1_000_000


class WorkbenchError(ValueError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


_WORKBENCH_MEDIA_EXTENSIONS = frozenset(
    {
        ".mp4",
        ".mov",
        ".mkv",
        ".m4v",
        ".avi",
        ".webm",
        ".wav",
        ".mp3",
        ".m4a",
        ".aac",
        ".flac",
        ".ogg",
        ".opus",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".gif",
        ".bmp",
    }
)
_WORKBENCH_MEDIA_CONTENT_TYPES = {
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".m4v": "video/mp4",
    ".avi": "video/x-msvideo",
    ".webm": "video/webm",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
}


def _ensure_dict(container: dict[str, Any], key: str) -> dict[str, Any]:
    val = container.get(key)
    if not isinstance(val, dict):
        val = {}
        container[key] = val
    return val


def _safe_finite_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _validate_finite_number(
    value: Any,
    field_label: str,
    *,
    allow_negative: bool = True,
) -> float:
    if value is None or isinstance(value, bool):
        raise WorkbenchError("INVALID_DRAFT", f"{field_label} không phải số hợp lệ.", 400)
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise WorkbenchError("INVALID_DRAFT", f"{field_label} không phải số hợp lệ.", 400) from exc
    if not math.isfinite(num):
        raise WorkbenchError("INVALID_DRAFT", f"{field_label} phải là số hữu hạn.", 400)
    if not allow_negative and num < 0.0:
        raise WorkbenchError("INVALID_DRAFT", f"{field_label} phải là số hữu hạn không âm.", 400)
    return num


def _validate_finite_non_negative(value: Any, field_label: str) -> float:
    return _validate_finite_number(value, field_label, allow_negative=False)


def _validate_workbench_draft_payload(wb_draft: dict[str, Any]) -> None:
    if "duration" in wb_draft and wb_draft["duration"] is not None:
        _validate_finite_non_negative(wb_draft["duration"], "Trường duration của bản dựng")

    if "export_range" in wb_draft and wb_draft["export_range"] is not None:
        exp_range = wb_draft["export_range"]
        if not isinstance(exp_range, dict):
            raise WorkbenchError("INVALID_DRAFT", "Trường export_range phải là đối tượng JSON.", 400)
        if "start" not in exp_range or "end" not in exp_range:
            raise WorkbenchError("INVALID_DRAFT", "Trường export_range thiếu start hoặc end.", 400)
        exp_start = _validate_finite_non_negative(exp_range.get("start"), "export_range.start")
        exp_end = _validate_finite_non_negative(exp_range.get("end"), "export_range.end")
        if exp_end <= exp_start:
            raise WorkbenchError("INVALID_DRAFT", "export_range.end phải lớn hơn export_range.start.", 400)

    if "time_marks" in wb_draft and wb_draft["time_marks"] is not None:
        marks = wb_draft["time_marks"]
        if not isinstance(marks, list):
            raise WorkbenchError("INVALID_DRAFT", "Danh sách time_marks của bản dựng không hợp lệ.", 400)
        for m_idx, mk in enumerate(marks):
            if not isinstance(mk, dict):
                raise WorkbenchError("INVALID_DRAFT", f"Điểm đánh dấu #{m_idx + 1} không đúng định dạng đối tượng.", 400)
            if "time" in mk and mk["time"] is not None:
                _validate_finite_non_negative(mk["time"], f"time_marks[{m_idx}].time")

    tracks = wb_draft.get("tracks")
    if tracks is None:
        return
    if not isinstance(tracks, list):
        raise WorkbenchError("INVALID_DRAFT", "Danh sách tracks của bản dựng không hợp lệ.", 400)
    for t_idx, trk in enumerate(tracks):
        if not isinstance(trk, dict):
            raise WorkbenchError("INVALID_DRAFT", f"Track #{t_idx + 1} không đúng định dạng đối tượng.", 400)
        if not str(trk.get("id") or "").strip():
            raise WorkbenchError("INVALID_DRAFT", f"Track #{t_idx + 1} thiếu mã định danh id.", 400)
        segs = trk.get("segments")
        if segs is None:
            continue
        if not isinstance(segs, list):
            raise WorkbenchError("INVALID_DRAFT", f"Track '{trk['id']}' có danh sách segments không hợp lệ.", 400)
        for s_idx, seg in enumerate(segs):
            if not isinstance(seg, dict):
                raise WorkbenchError(
                    "INVALID_DRAFT",
                    f"Segment #{s_idx + 1} trong track '{trk['id']}' không đúng định dạng đối tượng.",
                    400,
                )
            if not str(seg.get("id") or "").strip():
                raise WorkbenchError(
                    "INVALID_DRAFT",
                    f"Segment #{s_idx + 1} trong track '{trk['id']}' thiếu trường id.",
                    400,
                )
            if "start" not in seg or "end" not in seg or seg.get("start") is None or seg.get("end") is None:
                raise WorkbenchError(
                    "INVALID_DRAFT",
                    f"Segment '{seg['id']}' thiếu trường start hoặc end.",
                    400,
                )
            if isinstance(seg.get("start"), bool) or isinstance(seg.get("end"), bool):
                raise WorkbenchError(
                    "INVALID_DRAFT",
                    f"Segment '{seg['id']}' có start/end không phải số hợp lệ.",
                    400,
                )
            try:
                start_v = float(seg["start"])
                end_v = float(seg["end"])
            except (TypeError, ValueError) as exc:
                raise WorkbenchError(
                    "INVALID_DRAFT",
                    f"Segment '{seg['id']}' có start/end không phải số hợp lệ.",
                    400,
                ) from exc
            if not (math.isfinite(start_v) and math.isfinite(end_v)):
                raise WorkbenchError(
                    "INVALID_DRAFT",
                    f"Segment '{seg['id']}' có start/end không hữu hạn.",
                    400,
                )
            for num_key in ("fade_in_ms", "fade_out_ms", "speed", "in_point", "scale", "scaleY", "opacity"):
                if num_key in seg and seg[num_key] is not None:
                    _validate_finite_non_negative(seg[num_key], f"Segment '{seg['id']}' ({num_key})")
            for signed_key in ("volume_db", "posX", "posY", "rotation"):
                if signed_key in seg and seg[signed_key] is not None:
                    _validate_finite_number(
                        seg[signed_key], f"Segment '{seg['id']}' ({signed_key})", allow_negative=True
                    )
            trans_cfg = seg.get("transition")
            if isinstance(trans_cfg, dict) and "dur" in trans_cfg and trans_cfg["dur"] is not None:
                _validate_finite_non_negative(
                    trans_cfg["dur"], f"Segment '{seg['id']}' (transition.dur)"
                )
            vol_kfs = seg.get("vol_kfs")
            if isinstance(vol_kfs, list):
                for kf_idx, kf_item in enumerate(vol_kfs):
                    if not isinstance(kf_item, dict):
                        raise WorkbenchError(
                            "INVALID_DRAFT",
                            f"Segment '{seg['id']}' có vol_kfs[{kf_idx}] không hợp lệ.",
                            400,
                        )
                    _validate_finite_non_negative(
                        kf_item.get("time"), f"Segment '{seg['id']}' (vol_kfs[{kf_idx}].time)"
                    )
                    _validate_finite_number(
                        kf_item.get("db"), f"Segment '{seg['id']}' (vol_kfs[{kf_idx}].db)", allow_negative=True
                    )


def snap_frame(sec: float) -> int:
    return max(0, round(float(sec or 0.0) * FPS))


def frame_to_sec(frames: int) -> float:
    return round(max(0, round(frames)) / FPS, 4)


def round_sec(sec: float) -> float:
    return frame_to_sec(snap_frame(sec))


def round_signed_sec(sec: float) -> float:
    return round(round(float(sec or 0.0) * FPS) / FPS, 4)


def sec_to_us(sec: float) -> int:
    return max(0, int(round(float(sec or 0.0) * US_PER_SEC)))


def us_to_sec(us: int | float | None) -> float:
    return round_sec(float(us or 0) / US_PER_SEC)


def linear_to_db(vol: float) -> float:
    v = float(vol if vol is not None else 1.0)
    if v <= 0.001:
        return -30.0
    return round(max(-30.0, min(15.0, 20.0 * math.log10(v))), 1)


def db_to_linear(db: float) -> float:
    d = max(-30.0, min(15.0, float(db or 0.0)))
    if d <= -29.9:
        return 0.0
    return round(10.0 ** (d / 20.0), 4)


def _uid(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:8]}"


_LYRA_CACHE_LOCK = threading.Lock()
_LYRA_CACHE: tuple[float, Path | None] | None = None


def _find_lyra_cli() -> Path | None:
    global _LYRA_CACHE
    now = time.monotonic()
    with _LYRA_CACHE_LOCK:
        if _LYRA_CACHE is not None and (now - _LYRA_CACHE[0]) < 60.0:
            return _LYRA_CACHE[1]
    apps = default_capcut_local_appdata() / "Apps"
    found: Path | None = None
    if apps.is_dir():
        try:
            matches = sorted(
                apps.glob("*/lyra_cli_client.dll"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            found = matches[0] if matches else None
        except OSError:
            found = None
    with _LYRA_CACHE_LOCK:
        _LYRA_CACHE = (now, found)
    return found


def _draft_key(source_kind: str, raw_id: str) -> str:
    digest = hashlib.sha256(f"{source_kind}:{raw_id}".encode("utf-8")).hexdigest()[:16]
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", raw_id).strip("_")[:28] or "draft"
    return f"{source_kind}_{safe}_{digest}"


def _material_index(native: dict[str, Any]) -> dict[str, tuple[str, dict[str, Any]]]:
    idx: dict[str, tuple[str, dict[str, Any]]] = {}
    materials = native.get("materials") or {}
    if not isinstance(materials, dict):
        return idx
    for cat, items in materials.items():
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict) and item.get("id"):
                idx[str(item["id"])] = (cat, item)
    return idx


_TRANSITION_TITLE_CACHE: dict[str, str] | None = None
_FONT_NAME_CACHE: dict[str, str] | None = None
_HSL_TYPE_MAP = {
    1: "red",
    2: "orange",
    3: "yellow",
    4: "green",
    5: "cyan",
    6: "blue",
    7: "purple",
    8: "magenta",
}


def _transition_title_map() -> dict[str, str]:
    global _TRANSITION_TITLE_CACHE
    if _TRANSITION_TITLE_CACHE is not None:
        return _TRANSITION_TITLE_CACHE
    mapping: dict[str, str] = {}
    try:
        for it in material_catalog("transitions"):
            if it.resource_id and it.title:
                mapping[str(it.resource_id)] = str(it.title)
        for rid, item in transition_metadata().items():
            mapping.setdefault(str(rid), str(item.value.name))
    except Exception:
        pass
    _TRANSITION_TITLE_CACHE = mapping
    return mapping


def _font_name_map() -> dict[str, str]:
    global _FONT_NAME_CACHE
    if _FONT_NAME_CACHE is not None:
        return _FONT_NAME_CACHE
    mapping: dict[str, str] = {}
    try:
        for rid, opt in font_options(mate_library()).items():
            mapping[str(rid)] = str(getattr(opt.value, "name", "") or opt.name)
        for rid, wf in list_local_windows_fonts().items():
            mapping[str(rid)] = wf.name
    except Exception:
        pass
    _FONT_NAME_CACHE = mapping
    return mapping


_FONT_RESOLVABLE_CACHE: dict[str, bool] = {}


def _font_is_resolvable(resource_id: str) -> bool:
    rid = str(resource_id or "").strip()
    if not rid:
        return False
    if rid in _FONT_RESOLVABLE_CACHE:
        return _FONT_RESOLVABLE_CACHE[rid]
    if is_local_windows_font_id(rid):
        wf = resolve_local_windows_font(rid)
        ok = bool(wf is not None and wf.path.is_file())
        _FONT_RESOLVABLE_CACHE[rid] = ok
        return ok
    ok = False
    try:
        opt = font_options(mate_library()).get(rid)
        if opt is not None:
            from .capcut_env import default_effect_cache
            from .presentation_preview import cached_font

            cache = default_effect_cache()
            cached_font(Path(cache) if cache else None, opt.value)
            ok = True
    except Exception:
        ok = False
    _FONT_RESOLVABLE_CACHE[rid] = ok
    return ok


def _rgb01_to_hex(rgb_list: Any, fallback: str = "#ffffff") -> str:
    if isinstance(rgb_list, list) and len(rgb_list) >= 3:
        try:
            return "#{:02x}{:02x}{:02x}".format(
                *(max(0, min(255, int(round(float(c) * 255)))) for c in rgb_list[:3])
            )
        except (TypeError, ValueError):
            return fallback
    return fallback


def _parse_text_material(mat: dict[str, Any]) -> dict[str, Any]:
    raw_content = mat.get("content", "")
    text = ""
    font_resource_id = str(mat.get("font_resource_id") or mat.get("font_id") or "").strip()
    font_path_str = str(mat.get("font_path") or "").strip()
    capcut_size = 12.0
    bold = True
    italic = False
    underline = False
    color = "#ffffff"
    kw_color = "#e7ca96"
    border_width = 0.0
    stroke_color = "#000000"
    stroke_alpha = 1.0
    has_shadow = bool(mat.get("has_shadow", False))
    shadow_color = str(mat.get("shadow_color") or "#000000")
    shadow_alpha = float(mat.get("shadow_alpha", 1.0) if mat.get("shadow_alpha") is not None else 1.0)
    shadow_angle = float(mat.get("shadow_angle", -45.0) if mat.get("shadow_angle") is not None else -45.0)
    shadow_distance = float(mat.get("shadow_distance", 5.0) if mat.get("shadow_distance") is not None else 5.0)
    shadow_blur = round(float(mat.get("shadow_smoothing", 0.0) or 0.0) * 600.0, 1)
    keywords: list[str] = []
    highlight_ranges: list[dict[str, Any]] = []

    if isinstance(raw_content, str) and raw_content.strip().startswith("{"):
        try:
            obj = json.loads(raw_content)
            text = str(obj.get("text", "") or "")
            styles = obj.get("styles") or []
            if styles and isinstance(styles[0], dict):
                def _style_color(st_item: dict[str, Any]) -> str:
                    frgb = (
                        ((st_item.get("fill") or {}).get("content") or {})
                        .get("solid", {})
                        .get("color")
                    )
                    return _rgb01_to_hex(frgb, color).lower()

                def _is_achromatic(hex_col: str) -> bool:
                    h = hex_col.lstrip("#")
                    if len(h) != 6:
                        return False
                    try:
                        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
                    except ValueError:
                        return False
                    return max(r, g, b) - min(r, g, b) <= 12

                valid_runs: list[tuple[dict[str, Any], int, int, str, bool]] = []
                color_span_len: dict[str, int] = {}
                for st_item in styles:
                    if not isinstance(st_item, dict):
                        continue
                    rng = st_item.get("range")
                    if isinstance(rng, list) and len(rng) == 2:
                        a, b = int(rng[0]), int(rng[1])
                    else:
                        a, b = 0, len(text)
                    c_hex = _style_color(st_item)
                    is_bold = bool(st_item.get("bold", True))
                    valid_runs.append((st_item, a, b, c_hex, is_bold))
                    color_span_len[c_hex] = color_span_len.get(c_hex, 0) + max(0, b - a)

                distinct_colors = list(color_span_len.keys())
                base_run = styles[0]
                base_color_hex = _style_color(styles[0])
                bold_only_hl = False

                if len(distinct_colors) >= 2:
                    achromatic = [c for c in distinct_colors if _is_achromatic(c)]
                    chromatic = [c for c in distinct_colors if not _is_achromatic(c)]
                    if len(achromatic) == 1 and chromatic:
                        base_color_hex = achromatic[0]
                    else:
                        non_bold_colors = {c for _, _, _, c, bld in valid_runs if not bld}
                        if len(non_bold_colors) == 1 and len({bld for _, _, _, _, bld in valid_runs}) > 1:
                            base_color_hex = next(iter(non_bold_colors))
                        else:
                            first_c = _style_color(styles[0])
                            base_color_hex = max(
                                distinct_colors,
                                key=lambda c: (color_span_len[c], 1 if c == first_c else 0),
                            )
                    base_run = next((st for st, _, _, c, _ in valid_runs if c == base_color_hex), styles[0])
                elif len(valid_runs) >= 2 and len({bld for _, _, _, _, bld in valid_runs}) > 1:
                    bold_only_hl = True
                    base_run = next((st for st, _, _, _, bld in valid_runs if not bld), styles[0])

                st0 = base_run
                if st0.get("size") is not None:
                    capcut_size = max(2.0, min(60.0, float(st0["size"])))
                bold = bool(st0.get("bold", True))
                italic = bool(st0.get("italic", False))
                underline = bool(st0.get("underline", False))
                font_obj = st0.get("font") or {}
                if isinstance(font_obj, dict):
                    if not font_resource_id and font_obj.get("id"):
                        font_resource_id = str(font_obj["id"]).strip()
                    if not font_path_str and font_obj.get("path"):
                        font_path_str = str(font_obj["path"]).strip()
                fill_rgb = (
                    ((st0.get("fill") or {}).get("content") or {})
                    .get("solid", {})
                    .get("color")
                )
                color = _rgb01_to_hex(fill_rgb, color)
                strokes = st0.get("strokes") or []
                if strokes and isinstance(strokes[0], dict):
                    s0 = strokes[0]
                    raw_w = float(s0.get("width", 0.0) or 0.0)
                    border_width = round(max(0.0, min(100.0, raw_w / 0.2 * 100.0)), 2)
                    s_solid = ((s0.get("content") or {}).get("solid") or {})
                    stroke_color = _rgb01_to_hex(s_solid.get("color"), "#000000")
                    if s_solid.get("alpha") is not None:
                        stroke_alpha = float(s_solid.get("alpha", 1.0))
                shadows = st0.get("shadows") or []
                if shadows and isinstance(shadows[0], dict):
                    sh0 = shadows[0]
                    has_shadow = True
                    sh_solid = ((sh0.get("content") or {}).get("solid") or {})
                    shadow_color = _rgb01_to_hex(sh_solid.get("color"), shadow_color)
                    if sh0.get("alpha") is not None:
                        shadow_alpha = float(sh0["alpha"])
                    if sh0.get("angle") is not None:
                        shadow_angle = float(sh0["angle"])
                    if sh0.get("distance") is not None:
                        shadow_distance = float(sh0["distance"])
                    if sh0.get("diffuse") is not None:
                        shadow_blur = round(max(0.0, min(100.0, float(sh0["diffuse"]) * 600.0)), 1)

                if len(distinct_colors) >= 2 or bold_only_hl:
                    for st_item, a, b, c_hex, is_bold in valid_runs:
                        is_hl = is_bold if bold_only_hl else (c_hex != base_color_hex)
                        if not is_hl:
                            continue
                        kw_color = c_hex
                        if 0 <= a < b <= len(text):
                            highlight_ranges.append(
                                {
                                    "start": a,
                                    "end": b,
                                    "color": c_hex,
                                    "bold": is_bold,
                                }
                            )
                            tok = text[a:b].strip()
                            if tok and tok not in keywords:
                                keywords.append(tok)
        except (ValueError, TypeError, KeyError):
            text = raw_content
    else:
        text = str(raw_content or mat.get("text") or "")

    raw_font_title = str(mat.get("font_title") or "").strip()
    font_name = ""
    if raw_font_title and raw_font_title.casefold() != "none":
        font_name = raw_font_title
    elif font_resource_id and font_resource_id in _font_name_map():
        font_name = _font_name_map()[font_resource_id]
    elif font_path_str:
        font_name = Path(font_path_str.replace("\\", "/")).stem
    else:
        font_name = "Arial"

    low_fp = (font_path_str + " " + font_name).casefold()
    font_intrinsic_bold = any(tok in low_fp for tok in ("extrabold", "black", "heavy", "bold", "semibold"))
    font_url = ""
    if font_resource_id and _font_is_resolvable(font_resource_id):
        font_url = "/api/editor/presentation/font?" + urlencode({"resource_id": font_resource_id})

    bg_style = int(mat.get("background_style", 0) or 0)
    bg_enabled = bg_style > 0
    bg_color_raw = str(mat.get("background_color") or "#000000").strip()
    if not bg_color_raw.startswith("#"):
        bg_color_raw = "#000000"
    background = {
        "enabled": bg_enabled,
        "style": bg_style if bg_enabled else 1,
        "color": bg_color_raw[:7] if len(bg_color_raw) >= 7 else "#000000",
        "opacity_percent": round(max(0.0, min(100.0, float(mat.get("background_alpha", 0.7) if mat.get("background_alpha") is not None else 0.7) * 100.0)), 1),
        "corner_percent": round(max(0.0, min(100.0, float(mat.get("background_round_radius", 0.0) or 0.0) * 100.0)), 1),
        "width_percent": round(max(0.0, min(100.0, float(mat.get("background_width", 0.14) if mat.get("background_width") is not None else 0.14) * 100.0)), 1),
        "height_percent": round(max(0.0, min(100.0, float(mat.get("background_height", 0.14) if mat.get("background_height") is not None else 0.14) * 100.0)), 1),
        "x_percent": round(max(-50.0, min(50.0, float(mat.get("background_horizontal_offset", 0.0) or 0.0) * 50.0)), 1),
        "y_percent": round(max(-50.0, min(50.0, float(mat.get("background_vertical_offset", 0.0) or 0.0) * 50.0)), 1),
    }

    return {
        "text": text if text else "Phụ đề",
        "font": font_name,
        "font_resource_id": font_resource_id,
        "font_url": font_url,
        "font_intrinsic_bold": font_intrinsic_bold,
        "capcut_size": round(capcut_size, 2),
        "size": round(capcut_size, 2),
        "bold": bold,
        "italic": italic,
        "underline": underline,
        "alignment": int(mat.get("alignment", 1) if mat.get("alignment") is not None else 1),
        "letter_spacing": float(mat.get("letter_spacing", 0.0) or 0.0),
        "line_spacing": float(mat.get("line_spacing", 0.02) if mat.get("line_spacing") is not None else 0.02),
        "color": color,
        "kwColor": kw_color,
        "border_width": border_width,
        "strokeWidth": round(border_width, 1),
        "strokeColor": stroke_color,
        "strokeAlpha": round(stroke_alpha, 3),
        "shadow": {
            "enabled": has_shadow,
            "color": shadow_color if shadow_color.startswith("#") else "#000000",
            "opacity_percent": round(max(0.0, min(100.0, shadow_alpha * 100.0)), 1),
            "angle": round(shadow_angle, 1),
            "distance": round(shadow_distance, 1),
            "blur": shadow_blur,
        },
        "background": background,
        "bgStyle": bg_style,
        "keywords": ", ".join(keywords),
        "highlight_ranges": highlight_ranges,
    }


_BASIC_DIVISORS: dict[str, tuple[str, float]] = {
    "temperature": ("temp", 50.0),
    "tone": ("tint", 50.0),
    "saturation": ("sat", 50.0),
    "brightness": ("brightness", 50.0),
    "contrast": ("contrast", 50.0),
    "highlight": ("highlight", 50.0),
    "shadow": ("shadow", 50.0),
    "white": ("white", 50.0),
    "black": ("black", 50.0),
    "light_sensation": ("light_sensation", 50.0),
    "color_levels": ("color_levels", 50.0),
    "vignetting": ("vignette", 50.0),
    "color_soften": ("color_soften", 100.0),
    "backlight_correction": ("backlight_correction", 100.0),
    "sharpen": ("sharp", 100.0),
    "clear": ("clear", 100.0),
    "particle": ("particle", 100.0),
    "fade": ("fade", 100.0),
    "color_dehaze": ("color_dehaze", 100.0),
    "restore_detail": ("restore_detail", 100.0),
    "smart_color_adjust": ("smart_color_adjust", 100.0),
    "bloom": ("bloom", 100.0),
}

_SKIN_RESOURCE_MAP: dict[str, str] | None = None


def _skin_resource_map() -> dict[str, str]:
    global _SKIN_RESOURCE_MAP
    if _SKIN_RESOURCE_MAP is not None:
        return _SKIN_RESOURCE_MAP
    mapping: dict[str, str] = {}
    try:
        beauty = importlib.import_module(f"{mate_library().__name__}.metadata.beauty_meta")
        skin_cat = getattr(beauty, "BEAUTY_CATALOG", {}).get("skin", {})
        key_alias = {
            "smooth": "smooth",
            "whitening": "whiten",
            "acne_removal": "blemish",
            "wrinkle_removal": "wrinkle",
        }
        for k, meta in skin_cat.items():
            wb_k = key_alias.get(k, k)
            for rid in (
                getattr(meta, "resource_id", ""),
                getattr(meta, "capcut_resource_id", ""),
                getattr(meta, "third_resource_id", ""),
            ):
                if rid and rid != "0":
                    mapping[str(rid)] = wb_k
    except Exception:
        pass
    _SKIN_RESOURCE_MAP = mapping
    return mapping


def _extract_segment_color_hsl_skin(
    refs: list[str], mat_idx: dict[str, tuple[str, dict[str, Any]]]
) -> tuple[dict[str, float], dict[str, list[int]], dict[str, float], dict[str, Any]]:
    color = {
        "exposure": 0.0,
        "brightness": 0.0,
        "contrast": 0.0,
        "sat": 0.0,
        "temp": 0.0,
        "tint": 0.0,
        "sharp": 0.0,
        "highlight": 0.0,
        "shadow": 0.0,
        "white": 0.0,
        "black": 0.0,
        "vignette": 0.0,
    }
    hsl = {k: [0, 0, 0] for k in ("red", "orange", "yellow", "green", "cyan", "blue", "purple", "magenta")}
    skin = {"smooth": 0.0, "whiten": 0.0, "brighten": 0.0, "sharpen": 0.0, "blemish": 0.0, "wrinkle": 0.0}
    filter_info = {"name": "", "intensity": 0.0, "resource_id": ""}
    skin_rid_map = _skin_resource_map()

    for ref in refs:
        cat, rmat = mat_idx.get(ref, ("", {}))
        if not isinstance(rmat, dict):
            continue
        if cat == "hsl" or rmat.get("type") == "hsl":
            channels = rmat.get("channels")
            if isinstance(channels, list) and channels:
                for ch_item in channels:
                    if not isinstance(ch_item, dict):
                        continue
                    ct = int(ch_item.get("color_type", -1))
                    ch_name = _HSL_TYPE_MAP.get(ct + 1)
                    if ch_name:
                        hsl[ch_name] = [
                            int(round(float(ch_item.get("hue", 0) or 0))),
                            int(round(float(ch_item.get("saturation", 0) or 0))),
                            int(round(float(ch_item.get("lightness", 0) or 0))),
                        ]
            else:
                ch_name = _HSL_TYPE_MAP.get(int(rmat.get("hsl_color_type", 0) or 0))
                if ch_name:
                    hsl[ch_name] = [
                        int(round(float(rmat.get("hue", 0) or 0))),
                        int(round(float(rmat.get("saturation", 0) or 0))),
                        int(round(float(rmat.get("lightness", 0) or 0))),
                    ]
        elif cat == "effects":
            e_type = str(rmat.get("type") or "").casefold()
            val = float(rmat.get("value", 0.0) or 0.0)
            if e_type == "filter":
                filter_info = {
                    "name": str(rmat.get("name") or ""),
                    "intensity": round(val * 100.0, 1),
                    "resource_id": str(rmat.get("resource_id") or rmat.get("effect_id") or ""),
                }
            elif e_type in _BASIC_DIVISORS:
                wb_key, div = _BASIC_DIVISORS[e_type]
                scaled = round(val * div, 2)
                color[wb_key] = scaled
                if e_type == "brightness":
                    color["exposure"] = scaled
            elif e_type == "exposure":
                color["exposure"] = round(val * 50.0, 2)
                color["brightness"] = color["exposure"]
            elif e_type == "figure":
                fig_val = val
                if fig_val == 0.0:
                    ap = rmat.get("adjust_params") or []
                    if isinstance(ap, list) and ap and isinstance(ap[0], dict):
                        fig_val = float(ap[0].get("value", 0.0) or 0.0)
                pct = round(fig_val * 100.0, 1)
                rid = str(rmat.get("resource_id") or "")
                mapped_key = skin_rid_map.get(rid)
                if mapped_key and mapped_key in skin:
                    skin[mapped_key] = pct
                    if mapped_key == "whiten":
                        skin["brighten"] = pct
                else:
                    low_n = str(rmat.get("name") or "").casefold()
                    if "mịn" in low_n or "smooth" in low_n:
                        skin["smooth"] = pct
                    elif "trắng" in low_n or "white" in low_n:
                        skin["whiten"] = pct
                        skin["brighten"] = pct
                    elif "sáng" in low_n or "bright" in low_n:
                        skin["brighten"] = pct
                    elif "thâm" in low_n or "blemish" in low_n:
                        skin["blemish"] = pct
                    elif "nhăn" in low_n or "wrinkle" in low_n:
                        skin["wrinkle"] = pct
                    else:
                        skin["sharpen"] = pct
    return color, hsl, skin, filter_info


def _hex_to_rgb01(hex_color: str) -> list[float]:
    cleaned = str(hex_color or "#ffffff").strip().lstrip("#")
    if len(cleaned) != 6:
        return [1.0, 1.0, 1.0]
    try:
        return [round(int(cleaned[i : i + 2], 16) / 255.0, 4) for i in (0, 2, 4)]
    except ValueError:
        return [1.0, 1.0, 1.0]


def get_main_video_track(wb_draft: dict[str, Any]) -> dict[str, Any] | None:
    tracks = wb_draft.get("tracks") or []
    for t in tracks:
        if t.get("type") == "video" and int(t.get("flag", 0) or 0) == 0:
            return t
    for t in tracks:
        if t.get("type") == "video":
            return t
    return None


def recompute_duration(wb_draft: dict[str, Any]) -> float:
    max_end = 1.0
    for trk in wb_draft.get("tracks") or []:
        for seg in trk.get("segments") or []:
            end = float(seg.get("end", 0.0) or 0.0)
            if end > max_end:
                max_end = end
    wb_draft["duration"] = round_sec(max_end)
    wb_draft["export_range"] = {"start": 0.0, "end": wb_draft["duration"]}
    return wb_draft["duration"]


def _clamp_audio_fades(seg: dict[str, Any]) -> None:
    dur_ms = max(0, int(round((float(seg.get("end", 0)) - float(seg.get("start", 0))) * 1000)))
    fi = int(seg.get("fade_in_ms", 0) or 0)
    fo = int(seg.get("fade_out_ms", 0) or 0)
    if dur_ms > 0 and fi + fo > dur_ms:
        k = dur_ms / (fi + fo)
        seg["fade_in_ms"] = int(math.floor(fi * k))
        seg["fade_out_ms"] = int(math.floor(fo * k))


def _clamp_main_transitions(main_trk: dict[str, Any] | None) -> None:
    if not main_trk:
        return
    segs = main_trk.get("segments") or []
    for i, s in enumerate(segs):
        if i == len(segs) - 1:
            s["transition"] = None
            continue
        tr = s.get("transition")
        if not isinstance(tr, dict):
            continue
        nxt = segs[i + 1]
        max_allow = min(
            (float(s["end"]) - float(s["start"])) * 0.45,
            (float(nxt["end"]) - float(nxt["start"])) * 0.45,
        )
        if float(tr.get("dur", 0.35)) > max_allow:
            tr["dur"] = round(max(0.1, max_allow), 2)


def _segments_overlap(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return float(a["start"]) < float(b["end"]) - 0.015 and float(a["end"]) > float(b["start"]) + 0.015


def detect_duplicate_broll(wb_draft: dict[str, Any]) -> list[dict[str, Any]]:
    """S9: Exact source-range overlap & adjacent same-file reuse detector (exempts A-roll)."""
    brolls: list[dict[str, Any]] = []
    for trk in wb_draft.get("tracks") or []:
        if trk.get("type") != "video":
            continue
        for idx, seg in enumerate(trk.get("segments") or []):
            if seg.get("is_aroll") or seg.get("enabled") is False:
                continue
            src_key = str(seg.get("origin_hash") or seg.get("name") or "")
            seg_s = _safe_finite_float(seg.get("start"))
            seg_e = _safe_finite_float(seg.get("end"))
            if seg_s is None or seg_e is None:
                continue
            src_start = _safe_finite_float(seg.get("in_point")) or 0.0
            seg_speed = _safe_finite_float(seg.get("speed"))
            if seg_speed is None or seg_speed <= 0.0:
                seg_speed = 1.0
            src_end = src_start + max(0.0, seg_e - seg_s) * seg_speed
            brolls.append(
                {
                    "seg": seg,
                    "track_id": trk["id"],
                    "idx": idx,
                    "hash": src_key,
                    "src_start": src_start,
                    "src_end": src_end,
                }
            )
    warnings: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for i in range(len(brolls)):
        for j in range(i + 1, len(brolls)):
            a, b = brolls[i], brolls[j]
            if not a["hash"] or a["hash"] != b["hash"]:
                continue
            ov = min(a["src_end"], b["src_end"]) - max(a["src_start"], b["src_start"])
            if ov > 0.2:
                for cur, other in ((a, b), (b, a)):
                    if cur["seg"]["id"] not in seen_ids:
                        seen_ids.add(cur["seg"]["id"])
                        warnings.append(
                            {
                                "seg_id": cur["seg"]["id"],
                                "level": "overlap",
                                "overlap_sec": round(ov, 2),
                                "message": f"Trùng {ov:.1f}s khung hình nguồn với {other['seg'].get('name')}",
                            }
                        )
            elif a["track_id"] == b["track_id"] and abs(a["idx"] - b["idx"]) == 1:
                for cur in (a, b):
                    if cur["seg"]["id"] not in seen_ids:
                        seen_ids.add(cur["seg"]["id"])
                        warnings.append(
                            {
                                "seg_id": cur["seg"]["id"],
                                "level": "adjacent",
                                "overlap_sec": 0.0,
                                "message": "2 cảnh liền kề dùng cùng 1 file B-roll nguồn",
                            }
                        )
    return warnings


def classify_voice_sync_type(
    wb_draft: dict[str, Any], track: dict[str, Any], seg: dict[str, Any]
) -> dict[str, Any]:
    if (
        track.get("type") == "video"
        and seg.get("has_audio")
        and not seg.get("has_sound_separated")
        and not track.get("muted")
    ):
        return {
            "type": 1,
            "label": "Type 1 · Voice+Video gắn liền (Khóa Lip-Sync ±0ms)",
            "linked": None,
        }
    pair_id = seg.get("linked_pair_id")
    if pair_id:
        for t in wb_draft.get("tracks") or []:
            for other in t.get("segments") or []:
                if other.get("id") != seg.get("id") and other.get("linked_pair_id") == pair_id:
                    return {
                        "type": 2,
                        "label": "Type 2 · Tách âm CapCut (has_sound_separated ↔ video_original_sound · Khóa đồng tốc)",
                        "linked": {"track": t, "seg": other},
                    }
    if track.get("type") == "audio" and seg.get("role") == "voice":
        return {
            "type": 3,
            "label": "Type 3 · Voice-over độc lập + B-roll 1.0x tự khớp",
            "linked": None,
        }
    return {"type": 0, "label": "Clip độc lập", "linked": None}


def apply_elastic_warp(
    wb_draft: dict[str, Any],
    regions: list[dict[str, float]],
    *,
    skip_seg_ids: set[str] | None = None,
    broll_policy: str = "fit_1x",
    magnet: bool = True,
) -> dict[str, Any]:
    """30fps cumulative error-diffusion piecewise elastic warp across entire timeline."""
    old_total = float(wb_draft.get("duration", 0.0) or 0.0)
    sorted_regions = sorted(regions, key=lambda r: float(r["t0"]))
    spans: list[dict[str, float]] = []
    cum_shift = 0.0
    for r in sorted_regions:
        t0, t1 = float(r["t0"]), float(r["t1"])
        old_dur = max(0.0334, t1 - t0)
        req_dur = float(r["new_dur"])
        snapped_new_dur = 0.0 if req_dur <= 0 else max(frame_to_sec(MIN_CLIP_FRAMES), round_sec(req_dur))
        new_start = round_sec(t0 + cum_shift)
        new_end = round_sec(new_start + snapped_new_dur)
        spans.append(
            {
                "t0": t0,
                "t1": t1,
                "old_dur": old_dur,
                "new_start": new_start,
                "new_end": new_end,
                "new_dur": snapped_new_dur,
                "shift_before": cum_shift,
            }
        )
        cum_shift = round_signed_sec(cum_shift + (snapped_new_dur - old_dur))

    def warp_t(t: float) -> float:
        for sp in spans:
            if t <= sp["t0"]:
                return round_sec(t + sp["shift_before"])
            if t < sp["t1"]:
                frac = (t - sp["t0"]) / sp["old_dur"]
                return round_sec(sp["new_start"] + frac * sp["new_dur"])
        return round_sec(t + cum_shift)

    skip = skip_seg_ids or set()
    warnings: list[str] = []
    main_trk = get_main_video_track(wb_draft)

    for trk in wb_draft.get("tracks") or []:
        next_segs: list[dict[str, Any]] = []
        for seg in trk.get("segments") or []:
            if seg["id"] in skip:
                next_segs.append(seg)
                continue
            s_start = float(seg["start"])
            s_end = float(seg["end"])
            is_blanket = s_start <= 0.05 and abs(s_end - old_total) <= 0.35

            if trk.get("type") == "audio" and seg.get("role") == "music":
                seg["end"] = max(1.0, warp_t(old_total))
                _clamp_audio_fades(seg)
                wb_draft["stale_audio_sync"] = True
                next_segs.append(seg)
                continue

            if trk.get("type") == "audio" and seg.get("role") == "sfx":
                orig_len = s_end - s_start
                if any(sp["new_dur"] == 0 and sp["t0"] <= s_start <= sp["t1"] for sp in spans):
                    continue
                seg["start"] = warp_t(s_start)
                seg["end"] = round_sec(seg["start"] + orig_len)
                _clamp_audio_fades(seg)
                next_segs.append(seg)
                continue

            if is_blanket and trk.get("type") in {"adjust", "sticker"}:
                seg["end"] = max(1.0, warp_t(old_total))
                next_segs.append(seg)
                continue

            ns = warp_t(s_start)
            ne = warp_t(s_end)
            new_dur = round_sec(ne - ns)
            if new_dur < 0.05:
                continue

            if trk.get("type") == "video" and not seg.get("is_aroll") and broll_policy == "keep":
                next_segs.append(seg)
                continue

            old_dur = max(0.0334, s_end - s_start)
            seg["start"] = ns
            seg["end"] = ne

            if trk.get("type") == "video" and not seg.get("is_aroll"):
                if broll_policy == "sync_speed":
                    seg["speed"] = round(max(0.5, min(3.0, float(seg.get("speed", 1.0)) * (old_dur / new_dur))), 2)
                else:
                    # R1 default: preserve natural 1.0x B-roll speed, trim tail or extend handle cleanly
                    speed = float(seg.get("speed", 1.0) or 1.0)
                    needed_src = new_dur * speed
                    max_src = float(seg.get("source_max_dur", 16.0) or 16.0)
                    in_pt = float(seg.get("in_point", 0.0) or 0.0)
                    avail_tail = max_src - in_pt
                    if needed_src > avail_tail:
                        shift_back = min(in_pt, needed_src - avail_tail)
                        in_pt = round(max(0.0, in_pt - shift_back), 2)
                        seg["in_point"] = in_pt
                        if needed_src > max_src - in_pt:
                            seg["speed"] = round(max(0.75, min(1.0, (max_src - in_pt) / max(0.1, new_dur))), 2)
                            warnings.append(f"Clip '{seg.get('name')}' thiếu footage gốc → slow-mo nhẹ {seg['speed']}x.")
                if new_dur < 1.0:
                    warnings.append(f"Cảnh B-roll '{seg.get('name')}' ngắn còn {new_dur:.1f}s.")

            # S12: Clamp material_animations & audio_fades!
            anim = seg.get("animations")
            if isinstance(anim, dict):
                a_in = float(anim.get("in_dur", 0.0) or 0.0)
                a_out = float(anim.get("out_dur", 0.0) or 0.0)
                if a_in + a_out > new_dur and (a_in + a_out) > 0:
                    k = new_dur / (a_in + a_out)
                    anim["in_dur"] = round(a_in * k, 2)
                    anim["out_dur"] = round(a_out * k, 2)
            if trk.get("type") == "audio":
                _clamp_audio_fades(seg)
            next_segs.append(seg)
        trk["segments"] = next_segs

    # Normalize main track & check overlaps (K13)
    if main_trk and magnet:
        cur = 0.0
        for s in main_trk.get("segments") or []:
            dur = max(frame_to_sec(MIN_CLIP_FRAMES), round_sec(float(s["end"]) - float(s["start"])))
            s["start"] = round_sec(cur)
            s["end"] = round_sec(cur + dur)
            cur = s["end"]
        _clamp_main_transitions(main_trk)

    for trk in list(wb_draft.get("tracks") or []):
        if trk is main_trk:
            continue
        segs = sorted(trk.get("segments") or [], key=lambda x: float(x["start"]))
        trk["segments"] = segs
        i = 1
        while i < len(trk["segments"]):
            if _segments_overlap(trk["segments"][i - 1], trk["segments"][i]):
                moved = trk["segments"].pop(i)
                sibling = {
                    "id": _uid("trk_" + str(trk.get("type", "fx"))),
                    "type": trk.get("type"),
                    "flag": trk.get("flag", 0),
                    "label": re.sub(r"\s+#\d+$", "", str(trk.get("label", "Track"))) + " #2",
                    "locked": False,
                    "hidden": False,
                    "muted": bool(trk.get("muted", False)),
                    "segments": [moved],
                }
                wb_draft["tracks"].append(sibling)
            else:
                i += 1

    # S14: Warp ONLY top-level time_marks (clip-bound materials.time_marks untouched!)
    for mk in wb_draft.get("time_marks") or []:
        mk["time"] = warp_t(float(mk.get("time", 0.0) or 0.0))

    recompute_duration(wb_draft)
    return {"duration": wb_draft["duration"], "warnings": warnings}


def elastic_speed_sync(
    wb_draft: dict[str, Any],
    track_id: str,
    seg_id: str,
    new_speed: float,
    *,
    broll_policy: str = "fit_1x",
    sync_enabled: bool = True,
) -> dict[str, Any]:
    work = deepcopy(wb_draft)
    target_speed = round(max(0.5, min(2.5, float(new_speed))), 2)
    w_trk = next((t for t in work.get("tracks") or [] if t.get("id") == track_id), None)
    w_seg = next((s for s in (w_trk or {}).get("segments") or [] if s.get("id") == seg_id), None)
    if not w_trk or not w_seg:
        raise WorkbenchError("SEGMENT_NOT_FOUND", "Không tìm thấy đoạn clip cần đổi tốc.", 404)

    info = classify_voice_sync_type(work, w_trk, w_seg)
    old_speed = float(w_seg.get("speed", 1.0) or 1.0)
    old_t0, old_t1 = float(w_seg["start"]), float(w_seg["end"])
    src_dur = (old_t1 - old_t0) * old_speed
    new_dur = max(frame_to_sec(MIN_CLIP_FRAMES), round_sec(src_dur / target_speed))

    w_seg["speed"] = target_speed
    w_seg["is_tone_modify"] = False
    w_seg["end"] = round_sec(w_seg["start"] + new_dur)
    _clamp_audio_fades(w_seg)

    skip_ids = {w_seg["id"]}
    if info["type"] == 2 and info["linked"]:
        p_seg = info["linked"]["seg"]
        p_seg["speed"] = target_speed
        p_seg["is_tone_modify"] = False
        p_seg["start"] = w_seg["start"]
        p_seg["end"] = w_seg["end"]
        _clamp_audio_fades(p_seg)
        skip_ids.add(p_seg["id"])

    warnings: list[str] = []
    if sync_enabled:
        res = apply_elastic_warp(
            work,
            [{"t0": old_t0, "t1": old_t1, "new_dur": new_dur}],
            skip_seg_ids=skip_ids,
            broll_policy=broll_policy,
        )
        warnings = res["warnings"]
    else:
        recompute_duration(work)
    return {
        "draft": work,
        "sync_info": {"type": info["type"], "label": info["label"]},
        "target_speed": target_speed,
        "warnings": warnings,
    }


def auto_remix_music(wb_draft: dict[str, Any]) -> dict[str, Any]:
    work = deepcopy(wb_draft)
    total = recompute_duration(work)
    remixed = 0
    for trk in work.get("tracks") or []:
        if trk.get("type") != "audio":
            continue
        for seg in trk.get("segments") or []:
            if seg.get("role") == "music":
                seg["start"] = 0.0
                seg["end"] = total
                seg["fade_out_ms"] = min(1100, int(total * 200))
                seg["remixed"] = True
                _clamp_audio_fades(seg)
                remixed += 1
    work["stale_audio_sync"] = False
    return {"draft": work, "remixed_count": remixed, "duration": total}


def smart_auto_ducking(wb_draft: dict[str, Any]) -> dict[str, Any]:
    """D1: Optional Auto-Ducking creating KFTypeVolume ONLY on voice pauses >= 1.2s."""
    work = deepcopy(wb_draft)
    music_seg = None
    voice_spans: list[tuple[float, float]] = []
    for trk in work.get("tracks") or []:
        if trk.get("type") == "audio":
            for s in trk.get("segments") or []:
                if s.get("role") == "music" and music_seg is None:
                    music_seg = s
                elif s.get("role") == "voice":
                    voice_spans.append((float(s["start"]), float(s["end"])))
        elif trk.get("type") == "video" and int(trk.get("flag", 0) or 0) == 0 and not trk.get("muted"):
            for s in trk.get("segments") or []:
                if s.get("has_audio") and not s.get("has_sound_separated"):
                    voice_spans.append((float(s["start"]), float(s["end"])))

    if not music_seg:
        return {"draft": work, "applied": False, "reason": "Không tìm thấy track nhạc nền.", "gaps": 0}
    if not voice_spans:
        return {"draft": work, "applied": False, "reason": "Không có giọng đọc để căn ducking.", "gaps": 0}

    voice_spans.sort()
    merged: list[list[float]] = []
    for a, b in voice_spans:
        if not merged or a > merged[-1][1] + 0.15:
            merged.append([a, b])
        else:
            merged[-1][1] = max(merged[-1][1], b)

    gaps: list[tuple[float, float]] = []
    for i in range(len(merged) - 1):
        if merged[i + 1][0] - merged[i][1] >= 1.2:
            gaps.append((merged[i][1], merged[i + 1][0]))

    if not gaps:
        return {
            "draft": work,
            "applied": False,
            "reason": "Giọng đọc nối liên tục (0 khoảng nghỉ ≥ 1.2s) — giữ nền phẳng êm mượt, không cần tạo keyframe ducking.",
            "gaps": 0,
        }

    kfs: list[dict[str, float]] = []
    for gs, ge in gaps:
        kfs.extend(
            [
                {"time": round_sec(gs), "db": -16.0},
                {"time": round_sec(gs + 0.35), "db": -8.0},
                {"time": round_sec(ge - 0.25), "db": -8.0},
                {"time": round_sec(ge), "db": -16.0},
            ]
        )
    music_seg["vol_kfs"] = kfs
    music_seg["ducked"] = True
    return {
        "draft": work,
        "applied": True,
        "reason": f"Đã tạo {len(kfs)} keyframe KFTypeVolume tại {len(gaps)} khoảng nghỉ thoại ≥ 1.2s.",
        "gaps": len(gaps),
    }


def detect_scene_cuts(
    draft_dir: Path | None,
    native: dict[str, Any] | None,
    wb_draft: dict[str, Any],
    seg_id: str | None = None,
    mode: str = "markers",
) -> dict[str, Any]:
    work = deepcopy(wb_draft)
    main_trk = get_main_video_track(work)
    if not main_trk or not main_trk.get("segments"):
        return {"draft": work, "cuts": [], "method": "none"}

    target = next((s for s in main_trk["segments"] if s["id"] == seg_id), main_trk["segments"][0])
    seg_start = float(target["start"])
    seg_end = float(target["end"])
    seg_dur = seg_end - seg_start
    cuts: list[float] = []
    method = "heuristic"

    # Try real FFmpeg scene change detection if ffmpeg & source video file exist
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin and draft_dir and native and target.get("material_id"):
        mat_idx = _material_index(native)
        entry = mat_idx.get(str(target["material_id"]))
        if entry:
            raw_path = str(entry[1].get("path") or "")
            resolved = _resolve_draft_media_path(raw_path, draft_dir) if raw_path else None
            if resolved and resolved.is_file():
                in_pt = float(target.get("in_point", 0.0) or 0.0)
                cmd = [
                    ffmpeg_bin,
                    "-hide_banner",
                    "-ss",
                    f"{in_pt:.3f}",
                    "-t",
                    f"{seg_dur * float(target.get('speed', 1.0) or 1.0):.3f}",
                    "-i",
                    str(resolved),
                    "-vf",
                    "select='gt(scene,0.32)',showinfo",
                    "-f",
                    "null",
                    "-",
                ]
                try:
                    proc = subprocess.run(
                        cmd,
                        capture_output=True,
                        text=True,
                        timeout=15,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                    )
                    pts = [
                        float(m.group(1))
                        for m in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", proc.stderr or "")
                    ]
                    speed = float(target.get("speed", 1.0) or 1.0)
                    for t_rel in pts:
                        tl_t = round_sec(seg_start + t_rel / speed)
                        if seg_start + 0.6 < tl_t < seg_end - 0.6 and (not cuts or tl_t - cuts[-1] >= 0.8):
                            cuts.append(tl_t)
                    method = "ffmpeg_scene"
                except (OSError, subprocess.SubprocessError):
                    pass

    if not cuts and seg_dur >= 2.2:
        cuts = [
            round_sec(seg_start + seg_dur * 0.38),
            round_sec(seg_start + seg_dur * 0.72),
        ]

    if mode == "split" and cuts:
        idx = main_trk["segments"].index(target)
        pieces: list[dict[str, Any]] = []
        points = [seg_start, *cuts, seg_end]
        base_in = float(target.get("in_point", 0.0) or 0.0)
        sp = float(target.get("speed", 1.0) or 1.0)
        for p_idx in range(len(points) - 1):
            piece = deepcopy(target)
            if p_idx > 0:
                piece["id"] = _uid("v")
            piece["start"] = points[p_idx]
            piece["end"] = points[p_idx + 1]
            piece["in_point"] = round(base_in + (points[p_idx] - seg_start) * sp, 2)
            if p_idx < len(points) - 2:
                piece["transition"] = None
            pieces.append(piece)
        main_trk["segments"][idx : idx + 1] = pieces
    else:
        marks = work.setdefault("time_marks", [])
        for i, cut_t in enumerate(cuts, 1):
            marks.append(
                {
                    "id": _uid("tm"),
                    "time": cut_t,
                    "color": "#00c1cd",
                    "title": f"Scene Cut #{i} ({method})",
                }
            )
    return {"draft": work, "cuts": cuts, "method": method}


def lint_workbench_draft(
    draft_dir: Path | None, native: dict[str, Any] | None, wb_draft: dict[str, Any]
) -> dict[str, Any]:
    main_trk = get_main_video_track(wb_draft)
    tracks = [t for t in (wb_draft.get("tracks") or []) if isinstance(t, dict)]
    seg_total = sum(len(t.get("segments") or []) for t in tracks)
    overlaps = 0
    tone_violations = 0
    fade_violations = 0
    invalid_timeranges = 0

    for trk in tracks:
        raw_segs = [s for s in (trk.get("segments") or []) if isinstance(s, dict)]
        valid_segs: list[tuple[float, float, dict[str, Any]]] = []
        for s in raw_segs:
            if s.get("is_tone_modify") is True:
                tone_violations += 1
            s_start = _safe_finite_float(s.get("start"))
            s_end = _safe_finite_float(s.get("end"))
            if s_start is None or s_end is None or s_start < 0.0 or s_end <= s_start:
                invalid_timeranges += 1
                continue
            valid_segs.append((s_start, s_end, s))

        valid_segs.sort(key=lambda item: item[0])
        prev_max_seg: dict[str, Any] | None = valid_segs[0][2] if valid_segs else None
        prev_max_end: float = valid_segs[0][1] if valid_segs else 0.0
        for _, cur_end, cur in valid_segs[1:]:
            if prev_max_seg is not None and _segments_overlap(prev_max_seg, cur):
                overlaps += 1
            if prev_max_seg is None or cur_end > prev_max_end:
                prev_max_seg = cur
                prev_max_end = cur_end

        for s_start, s_end, s in valid_segs:
            dur_ms = int(round((s_end - s_start) * 1000))
            raw_fi = s.get("fade_in_ms", 0)
            raw_fo = s.get("fade_out_ms", 0)
            fi_val = 0.0 if raw_fi is None else _safe_finite_float(raw_fi)
            fo_val = 0.0 if raw_fo is None else _safe_finite_float(raw_fo)
            if fi_val is None or fo_val is None or fi_val < 0.0 or fo_val < 0.0:
                fade_violations += 1
            elif int(round(fi_val)) + int(round(fo_val)) > dur_ms + 50:
                fade_violations += 1

    dups = detect_duplicate_broll(wb_draft)
    exp_range = wb_draft.get("export_range")
    raw_dur = wb_draft.get("duration", 0)
    dur_parsed = 0.0 if raw_dur is None else _safe_finite_float(raw_dur)
    dur_val = dur_parsed if dur_parsed is not None else 0.0
    if isinstance(exp_range, dict):
        raw_exp_start = exp_range.get("start", 0.0)
        raw_exp_end = exp_range.get("end", dur_val)
        exp_start = 0.0 if raw_exp_start is None else _safe_finite_float(raw_exp_start)
        exp_end = dur_val if raw_exp_end is None else _safe_finite_float(raw_exp_end)
        export_ok = (
            dur_parsed is not None
            and exp_start is not None
            and exp_end is not None
            and exp_start >= 0.0
            and exp_end >= exp_start
            and abs(exp_end - dur_val) <= 0.05
        )
    else:
        export_ok = dur_parsed is not None
    lyra_dll = _find_lyra_cli()
    err_code = (
        0
        if (
            main_trk is not None
            and overlaps == 0
            and tone_violations == 0
            and fade_violations == 0
            and invalid_timeranges == 0
            and export_ok
        )
        else 1
    )

    return {
        "ok": True,
        "err_code": err_code,
        "lyra_available": bool(lyra_dll),
        "lyra_path": str(lyra_dll) if lyra_dll else "",
        "segment_count": seg_total,
        "overlap_count": overlaps,
        "invalid_timerange_count": invalid_timeranges,
        "main_track_label": main_trk.get("label") if main_trk else "",
        "duration_sec": dur_val,
        "export_range_ok": export_ok,
        "tone_modify_ok": tone_violations == 0,
        "fade_anim_ok": fade_violations == 0,
        "invalid_timeranges_ok": invalid_timeranges == 0,
        "duplicate_broll_warnings": dups,
    }


def capcut_to_workbench(
    *,
    draft_key: str,
    draft_dir: Path,
    native: dict[str, Any],
    meta: dict[str, Any],
    source_kind: str,
    title: str = "",
    subtitle: str = "",
    foreign_device: bool = False,
    device_name: str = "",
    revision: int = 1,
    nas_status: str = "",
    job_id: str = "",
) -> dict[str, Any]:
    mat_idx = _material_index(native)
    canvas_cfg = native.get("canvas_config") or {}
    width = int(canvas_cfg.get("width", 1080) or 1080)
    height = int(canvas_cfg.get("height", 1920) or 1920)
    fps = int(native.get("fps", 30) or 30)
    new_version = str(native.get("new_version") or "193.0.0")

    wb_tracks: list[dict[str, Any]] = []
    separated_video_segs: list[tuple[dict[str, Any], dict[str, Any], str]] = []
    orig_sound_segs: list[tuple[dict[str, Any], str]] = []

    raw_tracks = native.get("tracks") or []
    for t_idx, trk in enumerate(raw_tracks):
        if not isinstance(trk, dict):
            continue
        t_type = str(trk.get("type") or "")
        if t_type not in {"video", "audio", "text", "effect", "sticker", "filter", "adjust"}:
            continue
        t_flag = int(trk.get("flag", 0) or 0)
        t_id = str(trk.get("id") or f"trk_{t_type}_{t_idx}")
        norm_type = "adjust" if t_type in {"adjust", "filter"} else t_type

        default_label = {
            "video": "Video chính (Main)" if t_flag == 0 else "Video phủ (Overlay)",
            "text": "Phụ đề" if t_flag == 1 else "Văn bản (Text)",
            "audio": "Audio",
            "effect": "Hiệu ứng (Effect)",
            "sticker": "Nhãn dán (Sticker)",
            "adjust": "Điều chỉnh (Adjust)",
        }.get(norm_type, t_type)
        t_name = str(trk.get("name") or "").strip()
        label = t_name or default_label
        if norm_type == "video" and t_flag == 0 and "Main" not in label and "chính" not in label.lower():
            label = f"{label} (Main)"

        wb_segs: list[dict[str, Any]] = []
        raw_segs = trk.get("segments") or []
        for s_idx, seg in enumerate(raw_segs):
            if not isinstance(seg, dict):
                continue
            tr = seg.get("target_timerange") or {}
            sr = seg.get("source_timerange") or {}
            raw_start_us = int(tr.get("start", 0) or 0)
            raw_dur_us = max(0, int(tr.get("duration", 0) or 0))
            start_s = us_to_sec(raw_start_us)
            if raw_dur_us > 0:
                end_s = us_to_sec(raw_start_us + raw_dur_us)
                if end_s <= start_s:
                    end_s = round_sec(start_s + 1.0 / 30.0)
                dur_s = max(0.001, round_sec(end_s - start_s))
            else:
                end_s = round_sec(start_s + 0.05)
                dur_s = 0.05
            in_pt = us_to_sec(sr.get("start", 0))
            seg_id = str(seg.get("id") or f"{t_id}_s{s_idx}")
            mat_id = str(seg.get("material_id") or "")
            mat = mat_idx.get(mat_id, ("", {}))[1]
            speed = round(float(seg.get("speed", 1.0) or 1.0), 2)
            refs = [str(r) for r in (seg.get("extra_material_refs") or []) if r]

            # Check animations & fades & transitions in extra_material_refs
            anim_in = 0.0
            anim_out = 0.0
            fade_in_ms = 0
            fade_out_ms = 0
            trans_obj = None
            for ref in refs:
                cat, rmat = mat_idx.get(ref, ("", {}))
                if cat == "audio_fades":
                    fade_in_ms = int(round(float(rmat.get("fade_in_duration", 0) or 0) / 1000))
                    fade_out_ms = int(round(float(rmat.get("fade_out_duration", 0) or 0) / 1000))
                elif cat == "transitions":
                    rid = str(rmat.get("resource_id") or rmat.get("effect_id") or rmat.get("id") or "")
                    t_title_map = _transition_title_map()
                    resolved_name = t_title_map.get(rid) or str(rmat.get("name") or "Chuyển cảnh")
                    trans_obj = {
                        "id": str(rmat.get("effect_id") or rid),
                        "resource_id": rid,
                        "effect_id": str(rmat.get("effect_id") or rid),
                        "material_id": str(rmat.get("id") or ""),
                        "name": resolved_name,
                        "dur": round(max(0.1, float(rmat.get("duration", 350000) or 350000) / US_PER_SEC), 2),
                        "is_overlap": bool(rmat.get("is_overlap", True)),
                    }
                elif cat == "material_animations":
                    for a_item in rmat.get("animations") or []:
                        if not isinstance(a_item, dict):
                            continue
                        a_dur = round(float(a_item.get("duration", 0) or 0) / US_PER_SEC, 2)
                        if a_item.get("type") == "in":
                            anim_in = a_dur
                        elif a_item.get("type") == "out":
                            anim_out = a_dur

            if norm_type == "video":
                raw_path = str(mat.get("path") or "")
                fname = Path(raw_path.replace("\\", "/")).name if raw_path else str(mat.get("material_name") or f"Clip_{s_idx + 1}.mp4")
                ext_low = Path(fname).suffix.casefold()
                is_photo = str(mat.get("type") or "").casefold() == "photo" or ext_low in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
                clip_cfg = seg.get("clip") or {}
                scale_x = float((clip_cfg.get("scale") or {}).get("x", 1.0) if (clip_cfg.get("scale") or {}).get("x") is not None else 1.0)
                scale_y = float((clip_cfg.get("scale") or {}).get("y", scale_x) if (clip_cfg.get("scale") or {}).get("y") is not None else scale_x)
                tx = float((clip_cfg.get("transform") or {}).get("x", 0.0) or 0.0)
                ty = float((clip_cfg.get("transform") or {}).get("y", 0.0) or 0.0)
                rot = float(clip_cfg.get("rotation", 0.0) or 0.0)
                alpha = float(clip_cfg.get("alpha", 1.0) if clip_cfg.get("alpha") is not None else 1.0)
                flip_x = bool((clip_cfg.get("flip") or {}).get("horizontal", False))
                flip_y = bool((clip_cfg.get("flip") or {}).get("vertical", False))
                has_sep = bool(mat.get("has_sound_separated", False))
                vol = float(seg.get("volume", 1.0) if seg.get("volume") is not None else 1.0)
                has_aud = (not is_photo) and bool(mat.get("has_audio", True)) and (vol > 0.01 or has_sep)
                src_max = max(dur_s * speed, us_to_sec(mat.get("duration", 0)) or 16.0)
                origin_hash = hashlib.sha1((raw_path or fname).casefold().encode("utf-8")).hexdigest()[:12]
                media_url = (
                    "/api/editor/workbench/media?" + urlencode({"draft_key": draft_key, "material_id": mat_id})
                    if mat_id and raw_path
                    else ""
                )
                seg_color, seg_hsl, seg_skin, seg_filter = _extract_segment_color_hsl_skin(refs, mat_idx)
                wb_seg: dict[str, Any] = {
                    "id": seg_id,
                    "material_id": mat_id,
                    "media_type": "photo" if is_photo else "video",
                    "source_path": raw_path,
                    "source_width": int(mat.get("width", 0) or 0),
                    "source_height": int(mat.get("height", 0) or 0),
                    "start": start_s,
                    "end": end_s,
                    "name": fname,
                    "media_url": media_url,
                    "origin_hash": origin_hash,
                    "in_point": in_pt,
                    "source_max_dur": src_max,
                    "proxy": bool(mat.get("is_proxy", False)),
                    "speed": speed,
                    "is_tone_modify": bool(seg.get("is_tone_modify", False)),
                    "volume_db": linear_to_db(vol),
                    "has_audio": has_aud,
                    "has_sound_separated": has_sep,
                    "is_aroll": bool(t_flag == 0 and (has_aud or has_sep)),
                    "scale": round(max(1.0, min(500.0, scale_x * 100.0)), 1),
                    "scaleY": round(max(1.0, min(500.0, scale_y * 100.0)), 1),
                    "transform_x": round(tx, 5),
                    "transform_y": round(ty, 5),
                    "posX": round(max(-100.0, min(100.0, tx * 50.0)), 1),
                    "posY": round(max(-100.0, min(100.0, -ty * 50.0)), 1),
                    "rotation": round(max(-360.0, min(360.0, rot)), 1),
                    "opacity": max(0, min(100, int(round(alpha * 100)))),
                    "flipX": flip_x,
                    "flipY": flip_y,
                    "mixMode": str(seg.get("mix_mode") or "normal"),
                    "mask": "none",
                    "enabled": bool(seg.get("visible", True)),
                    "skin": seg_skin,
                    "color": seg_color,
                    "hsl": seg_hsl,
                    "filter": seg_filter,
                    "transition": trans_obj,
                    "animations": {"in_dur": anim_in, "out_dur": anim_out},
                }
                wb_segs.append(wb_seg)
                if has_sep:
                    separated_video_segs.append((wb_seg, mat, raw_path))
            elif norm_type == "text":
                parsed_tx = _parse_text_material(mat)
                clip_cfg = seg.get("clip") or {}
                tx = float((clip_cfg.get("transform") or {}).get("x", 0.0) or 0.0)
                ty = float((clip_cfg.get("transform") or {}).get("y", -0.56) or -0.56)
                t_scale = float((clip_cfg.get("scale") or {}).get("x", 1.0) if (clip_cfg.get("scale") or {}).get("x") is not None else 1.0)
                txt_effect_obj = None
                txt_glow_obj = None
                txt_bubble_obj = None
                for ref in refs:
                    ecat, emat = mat_idx.get(ref, ("", {}))
                    if ecat == "effects" and isinstance(emat, dict):
                        et = str(emat.get("type") or "")
                        if et == "text_effect":
                            txt_effect_obj = {
                                "enabled": True,
                                "effect_id": str(emat.get("effect_id") or ""),
                                "resource_id": str(emat.get("resource_id") or emat.get("effect_id") or ""),
                            }
                        elif et == "bloom" and emat.get("panel_id") == "text_glow":
                            bp = emat.get("bloom_params") or {}
                            txt_glow_obj = {
                                "enabled": True,
                                "effect_id": str(emat.get("effect_id") or ""),
                                "resource_id": str(emat.get("resource_id") or ""),
                                "color": _rgb01_to_hex(bp.get("color"), "#ffd700"),
                                "intensity": float(bp.get("strength") if bp.get("strength") is not None else 0.55),
                            }
                        elif et == "text_shape":
                            txt_bubble_obj = {
                                "enabled": True,
                                "effect_id": str(emat.get("effect_id") or ""),
                                "resource_id": str(emat.get("resource_id") or ""),
                            }
                wb_segs.append(
                    {
                        "id": seg_id,
                        "material_id": mat_id,
                        "start": start_s,
                        "end": end_s,
                        **parsed_tx,
                        "text_effect": txt_effect_obj,
                        "glow": txt_glow_obj,
                        "bubble": txt_bubble_obj,
                        "transform_x": round(tx, 5),
                        "transform_y": round(ty, 5),
                        "x_percent": round(tx * 50.0, 2),
                        "y_percent": round(ty * 50.0, 2),
                        "posX": round(max(-100.0, min(100.0, tx * 50.0)), 1),
                        "posY": round(max(0.0, min(100.0, (1.0 - ty) * 50.0)), 1),
                        "scale": round(max(10.0, min(500.0, t_scale * 100.0)), 1),
                        "rotation": round(float(clip_cfg.get("rotation", 0.0) or 0.0), 1),
                        "opacity": max(0, min(100, int(round(float(clip_cfg.get("alpha", 1.0) if clip_cfg.get("alpha") is not None else 1.0) * 100)))),
                        "animations": {"in_dur": anim_in, "out_dur": anim_out},
                    }
                )
            elif norm_type == "audio":
                raw_path = str(mat.get("path") or "")
                fname = Path(raw_path.replace("\\", "/")).name if raw_path else str(mat.get("name") or f"Audio_{s_idx + 1}.mp3")
                a_type = str(mat.get("type") or "")
                a_type_low = a_type.strip().lower()
                a_cat_low = str(mat.get("category_id") or "").strip().lower()
                mat_name = str(mat.get("name") or "")
                low_name = f"{fname} {mat_name} {label}".lower()
                if a_type_low == "video_original_sound":
                    role = "voice"
                elif (
                    a_type_low in {"sound", "sound_effect", "sound_effects"}
                    or "sound_effect" in a_type_low
                    or a_cat_low == "sound_effects"
                    or "sfx" in low_name
                ):
                    role = "sfx"
                elif "voice" in low_name or "giọng" in low_name:
                    role = "voice"
                elif "music" in low_name or "nhạc" in low_name or "bgm" in low_name or a_type_low == "music":
                    role = "music"
                elif "audio" == label.lower():
                    role = "voice"
                elif dur_s <= 4.0:
                    role = "sfx"
                else:
                    role = "voice" if dur_s > 4.0 and not any(k in low_name for k in ("bgm", "piano", "music")) else "music"

                vol_kfs: list[dict[str, float]] = []
                for kfl in seg.get("common_keyframes") or []:
                    if isinstance(kfl, dict) and kfl.get("property_type") == "KFTypeVolume":
                        for kf in kfl.get("keyframe_list") or []:
                            vals = kf.get("values") or [1.0]
                            kf_t = round_sec(start_s + us_to_sec(kf.get("time_offset", 0)))
                            vol_kfs.append({"time": kf_t, "db": linear_to_db(float(vals[0]))})
                media_url = (
                    "/api/editor/workbench/media?" + urlencode({"draft_key": draft_key, "material_id": mat_id})
                    if mat_id and raw_path
                    else ""
                )
                wb_aud: dict[str, Any] = {
                    "id": seg_id,
                    "material_id": mat_id,
                    "start": start_s,
                    "end": end_s,
                    "name": fname,
                    "media_url": media_url,
                    "role": role,
                    "audio_type": a_type or "extract_music",
                    "in_point": in_pt,
                    "source_max_dur": max(dur_s * speed, us_to_sec(mat.get("duration", 0)) or dur_s),
                    "speed": speed,
                    "is_tone_modify": bool(seg.get("is_tone_modify", False)),
                    "volume_db": linear_to_db(float(seg.get("volume", 1.0) if seg.get("volume") is not None else 1.0)),
                    "fade_in_ms": fade_in_ms,
                    "fade_out_ms": fade_out_ms,
                    "voice_2layer": False,
                    "denoise": False,
                    "remixed": False,
                    "ducked": bool(vol_kfs),
                    "vol_kfs": vol_kfs,
                }
                wb_segs.append(wb_aud)
                if a_type == "video_original_sound":
                    orig_sound_segs.append((wb_aud, raw_path))
            elif norm_type == "effect":
                params = []
                for p in mat.get("adjust_params") or []:
                    if isinstance(p, dict) and p.get("name"):
                        params.append(
                            {
                                "key": str(p["name"]),
                                "label": str(p["name"]).replace("effects_adjust_", "").title(),
                                "min": 0,
                                "max": 1,
                                "step": 0.05,
                                "value": round(float(p.get("value", 0.4) or 0.4), 2),
                            }
                        )
                ef_name = str(mat.get("name") or "Hiệu ứng")
                fx_key = "blur" if "blur" in ef_name.lower() or "mờ" in ef_name.lower() else ("speed_lines" if "speed" in ef_name.lower() or "tốc" in ef_name.lower() else "heaven_glow")
                wb_segs.append(
                    {
                        "id": seg_id,
                        "material_id": mat_id,
                        "start": start_s,
                        "end": end_s,
                        "resource_id": str(mat.get("resource_id") or mat.get("effect_id") or ""),
                        "name": ef_name,
                        "fxKey": fx_key,
                        "params": params or [{"key": "effects_adjust_intensity", "label": "Cường độ", "min": 0, "max": 1, "step": 0.05, "value": 0.4}],
                    }
                )
            elif norm_type == "sticker":
                clip_cfg = seg.get("clip") or {}
                wb_segs.append(
                    {
                        "id": seg_id,
                        "material_id": mat_id,
                        "start": start_s,
                        "end": end_s,
                        "resource_id": str(mat.get("resource_id") or mat.get("sticker_id") or ""),
                        "name": str(mat.get("name") or "Nhãn dán"),
                        "icon": str(mat.get("unicode") or "💎"),
                        "scale": int(round(float((clip_cfg.get("scale") or {}).get("x", 1.0) or 1.0) * 100)),
                        "posX": int(round(float((clip_cfg.get("transform") or {}).get("x", 0.0) or 0.0) * 50)),
                        "posY": int(round(-float((clip_cfg.get("transform") or {}).get("y", 0.0) or 0.0) * 50)),
                        "rotation": int(round(float(clip_cfg.get("rotation", 0.0) or 0.0))),
                        "opacity": int(round(float(clip_cfg.get("alpha", 1.0) or 1.0) * 100)),
                    }
                )
            elif norm_type == "adjust":
                adj_color, adj_hsl, _, adj_filter = _extract_segment_color_hsl_skin(refs, mat_idx)
                wb_segs.append(
                    {
                        "id": seg_id,
                        "material_id": mat_id,
                        "start": start_s,
                        "end": end_s,
                        "name": str(mat.get("name") or "Lớp Điều chỉnh"),
                        "color": adj_color,
                        "hsl": adj_hsl,
                        "filter": adj_filter,
                    }
                )

        wb_tracks.append(
            {
                "id": t_id,
                "type": norm_type,
                "flag": t_flag,
                "label": label,
                "locked": False,
                "hidden": False,
                "muted": bool(int(trk.get("attribute", 0) or 0) & 1),
                "segments": wb_segs,
            }
        )

    # Link Type 2 CapCut separated audio pairs (has_sound_separated <-> video_original_sound)
    for v_seg, _v_mat, v_path in separated_video_segs:
        v_stem = Path(v_path.replace("\\", "/")).stem.casefold() if v_path else ""
        for a_seg, a_path in orig_sound_segs:
            if a_seg.get("linked_pair_id"):
                continue
            a_stem = Path(a_path.replace("\\", "/")).stem.casefold() if a_path else ""
            time_match = abs(float(v_seg["start"]) - float(a_seg["start"])) <= 0.15 and abs(float(v_seg["end"]) - float(a_seg["end"])) <= 0.15
            if time_match or (v_stem and v_stem == a_stem and abs(float(v_seg["start"]) - float(a_seg["start"])) <= 0.5):
                pair_id = f"pair_{v_seg['id'][:8]}"
                v_seg["linked_pair_id"] = pair_id
                a_seg["linked_pair_id"] = pair_id
                break

    # Extract top-level time_marks ONLY (S14: clip-bound materials.time_marks untouched!)
    top_marks: list[dict[str, Any]] = []
    for idx, mk in enumerate(native.get("time_marks") or []):
        if isinstance(mk, dict):
            top_marks.append(
                {
                    "id": str(mk.get("id") or f"tm_{idx + 1}"),
                    "time": us_to_sec((mk.get("time_range") or {}).get("start", mk.get("time", 0))),
                    "color": str(mk.get("color") or "#00c1cd"),
                    "title": str(mk.get("title") or f"Điểm đánh dấu {idx + 1:02d}"),
                }
            )

    disp_title = title or str(meta.get("draft_name") or draft_dir.name)
    has_type2 = any(s.get("linked_pair_id") for t in wb_tracks for s in t["segments"])
    has_type1 = any(
        t["type"] == "video" and t["flag"] == 0 and any(s.get("has_audio") and not s.get("has_sound_separated") for s in t["segments"])
        for t in wb_tracks
    )
    auto_sub = subtitle or (
        "CapCut cục bộ · Tách âm" if source_kind == "local_capcut" and has_type2 else
        "CapCut cục bộ · Clone an toàn" if source_kind == "local_capcut" else
        "Người nói + B-roll" if has_type1 else
        "Audio 100% B-roll"
    )
    duration_s = max(us_to_sec(native.get("duration", 0)), 1.0)
    wb_draft: dict[str, Any] = {
        "job_id": draft_key,
        "sunny_job_id": job_id,
        "draft_dir": str(draft_dir),
        "source_kind": source_kind,
        "title": disp_title,
        "subtitle": auto_sub,
        "foreign_device": foreign_device,
        "device_name": device_name,
        "revision": revision,
        "nas_status": nas_status or ("Clone an toàn" if source_kind == "local_capcut" else f"NAS · Rev #{revision}"),
        "duration": duration_s,
        "width": width,
        "height": height,
        "fps": fps,
        "new_version": new_version,
        "cover_label": "Ảnh bìa",
        "export_range": {"start": 0.0, "end": duration_s},
        "stale_audio_sync": False,
        "project_common": {"auto_enhance": False, "color_match": False, "loudness_norm": True},
        "time_marks": top_marks,
        "op_log": [f"[Nạp] {disp_title} ({len(wb_tracks)} tracks · {new_version})"],
        "tracks": wb_tracks,
    }
    recompute_duration(wb_draft)
    return wb_draft


def _clone_material(
    out: dict[str, Any],
    mat_idx: dict[str, tuple[str, dict[str, Any]]],
    cat: str,
    src_mat: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    new_id = uuid4().hex.upper()
    cloned = deepcopy(src_mat)
    cloned["id"] = new_id
    out.setdefault("materials", {}).setdefault(cat, []).append(cloned)
    mat_idx[new_id] = (cat, cloned)
    return new_id, cloned


def _build_transition_material(trans: dict[str, Any]) -> dict[str, Any]:
    rid = str(trans.get("resource_id") or trans.get("effect_id") or trans.get("id") or "6724845717472416269").strip()
    meta_map = transition_metadata()
    m_item = meta_map.get(rid)
    eff_id = str(trans.get("effect_id") or (m_item.value.effect_id if m_item else rid))
    t_title_map = _transition_title_map()
    t_name = str(trans.get("name") or t_title_map.get(rid) or (m_item.value.name if m_item else "Kết hợp"))
    dur_us = max(100_000, sec_to_us(float(trans.get("dur", 0.35) or 0.35)))
    is_overlap = bool(trans.get("is_overlap", m_item.value.is_overlap if m_item else True))
    return {
        "category_id": "",
        "category_name": "",
        "duration": dur_us,
        "effect_id": eff_id,
        "id": uuid4().hex.upper(),
        "is_overlap": is_overlap,
        "name": t_name,
        "platform": "all",
        "resource_id": rid,
        "type": "transition",
    }


def _norm_media_key(path_str: str) -> str:
    s = str(path_str or "").strip()
    if not s:
        return ""
    if s.startswith(DRAFTPATH_PLACEHOLDER) or s.startswith(("http://", "https://")):
        return s
    return os.path.normcase(os.path.normpath(s))


def _resolve_or_create_video_material(
    out: dict[str, Any],
    mat_idx: dict[str, tuple[str, dict[str, Any]]],
    wb_seg: dict[str, Any],
    *,
    allow_name_only: bool = False,
) -> str | None:
    """Resolve existing video/photo material by path/id/origin_hash or create a new entry."""
    req_mid = str(wb_seg.get("material_id") or "").strip()
    src_path_str = str(wb_seg.get("path") or wb_seg.get("source_path") or "").strip()
    src_name = str(wb_seg.get("name") or "").strip()
    origin_hash = str(wb_seg.get("origin_hash") or "").strip()
    existing_videos = [
        v for v in (out.get("materials", {}).get("videos") or []) if isinstance(v, dict) and v.get("id")
    ]

    if src_path_str:
        want_key = _norm_media_key(src_path_str)
        if req_mid and req_mid in mat_idx and mat_idx[req_mid][0] == "videos":
            if _norm_media_key(str(mat_idx[req_mid][1].get("path") or "")) == want_key:
                return req_mid
        for vmat in existing_videos:
            if _norm_media_key(str(vmat.get("path") or "")) == want_key:
                return str(vmat["id"])
    else:
        if req_mid and req_mid in mat_idx and mat_idx[req_mid][0] == "videos":
            return req_mid
        if origin_hash:
            for vmat in existing_videos:
                v_raw_p = str(vmat.get("path") or "")
                v_fname = (
                    Path(v_raw_p.replace("\\", "/")).name
                    if v_raw_p
                    else str(vmat.get("material_name") or "")
                )
                v_hash = hashlib.sha1((v_raw_p or v_fname).casefold().encode("utf-8")).hexdigest()[:12]
                if v_hash == origin_hash:
                    return str(vmat["id"])
        if src_name:
            name_low = src_name.casefold()
            for vmat in existing_videos:
                v_raw_p = str(vmat.get("path") or "")
                v_fname = Path(v_raw_p.replace("\\", "/")).name if v_raw_p else ""
                v_mname = str(vmat.get("material_name") or "")
                if (v_mname and v_mname.casefold() == name_low) or (v_fname and v_fname.casefold() == name_low):
                    return str(vmat["id"])
        if not (allow_name_only and src_name):
            return None

    ext_low = Path((src_path_str or src_name).replace("\\", "/")).suffix.casefold()
    is_photo = (
        str(wb_seg.get("media_type") or "").casefold() == "photo"
        or ext_low in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
    )
    mat_type = "photo" if is_photo else "video"

    width = int(_safe_finite_float(wb_seg.get("source_width") or wb_seg.get("width")) or 0)
    height = int(_safe_finite_float(wb_seg.get("source_height") or wb_seg.get("height")) or 0)
    dur_hint_s = _safe_finite_float(wb_seg.get("source_max_dur") or wb_seg.get("duration")) or 0.0
    dur_us = sec_to_us(dur_hint_s) if dur_hint_s > 0 else 0
    has_audio = bool(wb_seg.get("has_audio", not is_photo))

    if src_path_str and not src_path_str.startswith((DRAFTPATH_PLACEHOLDER, "http://", "https://")):
        try:
            p_obj = Path(src_path_str)
            if p_obj.is_file():
                if is_photo and (width <= 0 or height <= 0):
                    from PIL import Image

                    with Image.open(p_obj) as im:
                        if width <= 0:
                            width = int(im.width or 0)
                        if height <= 0:
                            height = int(im.height or 0)
                elif (not is_photo) and (width <= 0 or height <= 0 or dur_us <= 0) and p_obj.stat().st_size > 64:
                    probed = probe_media(p_obj)
                    if width <= 0:
                        width = int(probed.display_width or probed.width or 0)
                    if height <= 0:
                        height = int(probed.display_height or probed.height or 0)
                    if dur_us <= 0 and probed.duration_us > 0:
                        dur_us = int(probed.duration_us)
                    if "has_audio" not in wb_seg:
                        has_audio = bool(probed.has_audio)
        except Exception:
            pass

    canvas = out.get("canvas_config") or {}
    if width <= 0:
        width = int(canvas.get("width", 1080) or 1080)
    if height <= 0:
        height = int(canvas.get("height", 1920) or 1920)
    s_start = _safe_finite_float(wb_seg.get("start")) or 0.0
    s_end = _safe_finite_float(wb_seg.get("end"))
    seg_dur_us = max(100_000, sec_to_us((s_end - s_start) if (s_end is not None and s_end > s_start) else 1.0))
    if is_photo:
        dur_us = dur_us or 10_800_000_000
    else:
        dur_us = max(dur_us, seg_dur_us)

    mat_name = (
        src_name
        or (Path(src_path_str.replace("\\", "/")).name if src_path_str else "")
        or f"Clip_{uuid4().hex[:6]}.mp4"
    )
    new_mid = uuid4().hex.upper()
    mat_entry = {
        "audio_fade": None,
        "category_id": "",
        "category_name": "local",
        "check_flag": 62978047,
        "crop": {
            "lower_left_x": 0.0,
            "lower_left_y": 1.0,
            "lower_right_x": 1.0,
            "lower_right_y": 1.0,
            "upper_left_x": 0.0,
            "upper_left_y": 0.0,
            "upper_right_x": 1.0,
            "upper_right_y": 0.0,
        },
        "crop_ratio": "free",
        "crop_scale": 1.0,
        "duration": dur_us,
        "extra_type_option": 0,
        "has_audio": has_audio,
        "height": height,
        "id": new_mid,
        "is_set_beauty_mode": False,
        "is_unified_beauty_mode": False,
        "local_material_id": "",
        "material_id": new_mid,
        "material_name": mat_name,
        "media_path": "",
        "path": src_path_str,
        "type": mat_type,
        "width": width,
    }
    out.setdefault("materials", {}).setdefault("videos", []).append(mat_entry)
    mat_idx[new_mid] = ("videos", mat_entry)
    return new_mid


def _resolve_or_create_audio_material(
    out: dict[str, Any],
    mat_idx: dict[str, tuple[str, dict[str, Any]]],
    wb_seg: dict[str, Any],
    trk_label: str,
) -> str | None:
    """Resolve existing non-voice audio material or create a real SFX/music material entry."""
    from .skills.builtins.auto_sfx import bundled_sfx_catalog

    req_mid = str(wb_seg.get("material_id") or "").strip()
    if req_mid and req_mid in mat_idx and mat_idx[req_mid][0] == "audios":
        return req_mid

    role = str(wb_seg.get("role") or "").strip().lower()
    if not role and "sfx" in trk_label.casefold():
        role = "sfx"
    mat_type = "music" if role == "music" else "sound"

    src_path_str = str(wb_seg.get("path") or wb_seg.get("source_path") or "").strip()
    src_name = str(wb_seg.get("name") or "").strip()
    dur_us = max(100_000, sec_to_us(float(wb_seg.get("end", 0.5)) - float(wb_seg.get("start", 0.0))))

    if not src_path_str:
        sfx_id = str(wb_seg.get("sfx_id") or "").strip()
        catalog = bundled_sfx_catalog()
        hit = next(
            (
                it
                for it in catalog
                if (sfx_id and it["id"] == sfx_id)
                or (src_name and (src_name.casefold() in it["name"].casefold() or src_name.casefold() == it["file"].casefold()))
            ),
            catalog[0] if (catalog and role == "sfx") else None,
        )
        if hit:
            src_path_str = hit["path"]
            src_name = src_name or hit["file"]
            dur_us = int(hit.get("duration_us") or dur_us)

    if not src_path_str:
        return None

    new_mid = uuid4().hex.upper()
    mat_entry = {
        "app_id": 0,
        "category_id": "sound_effects" if mat_type == "sound" else "",
        "category_name": "Hiệu ứng âm thanh" if mat_type == "sound" else "local",
        "check_flag": 1,
        "duration": dur_us,
        "effect_id": "",
        "formula_id": "",
        "id": new_mid,
        "local_material_id": "",
        "music_id": "",
        "name": src_name or Path(src_path_str).name,
        "path": src_path_str,
        "resource_id": "",
        "source_platform": 0,
        "type": mat_type,
        "wave_points": [],
    }
    out.setdefault("materials", {}).setdefault("audios", []).append(mat_entry)
    mat_idx[new_mid] = ("audios", mat_entry)
    return new_mid


def _resolve_or_create_sticker_material(
    out: dict[str, Any],
    mat_idx: dict[str, tuple[str, dict[str, Any]]],
    wb_seg: dict[str, Any],
) -> str:
    req_mid = str(wb_seg.get("material_id") or "").strip()
    if req_mid and req_mid in mat_idx and mat_idx[req_mid][0] == "stickers":
        return req_mid
    rid = str(wb_seg.get("resource_id") or wb_seg.get("sticker_id") or "").strip()
    name = str(wb_seg.get("name") or "Nhãn dán").strip() or "Nhãn dán"
    new_mid = uuid4().hex.upper()
    mat_entry = {
        "aigc_type": "none",
        "background_alpha": 1.0,
        "background_color": "",
        "border_color": "",
        "border_line_style": 0,
        "border_width": 0.0,
        "category_id": "",
        "category_name": "",
        "check_flag": 1,
        "combo_info": {"text_templates": []},
        "corner_pin": None,
        "cycle_setting": True,
        "formula_id": "",
        "global_alpha": 1.0,
        "has_shadow": False,
        "icon_url": "",
        "id": new_mid,
        "multi_language_current": "none",
        "name": name,
        "original_size": [],
        "path": "",
        "platform": "all",
        "preview_cover_url": "",
        "radius": {"bottom_left": 0.0, "bottom_right": 0.0, "top_left": 0.0, "top_right": 0.0},
        "request_id": "",
        "resource_id": rid,
        "sequence_type": False,
        "shadow_alpha": 0.8,
        "shadow_angle": 0.0,
        "shadow_color": "",
        "shadow_distance": 0.0,
        "shadow_point": {"x": 0.0, "y": 0.0},
        "shadow_smoothing": 0.0,
        "shape_param": {"custom_points": [], "roundness": [], "shape_size": [], "shape_type": 0},
        "source_platform": 1,
        "sticker_id": rid,
        "sub_type": 0,
        "team_id": "",
        "type": "sticker",
        "unicode": str(wb_seg.get("icon") or ""),
        "unique_id": "",
        "update_params": "",
    }
    out.setdefault("materials", {}).setdefault("stickers", []).append(mat_entry)
    mat_idx[new_mid] = ("stickers", mat_entry)
    return new_mid


def _resolve_or_create_effect_material(
    out: dict[str, Any],
    mat_idx: dict[str, tuple[str, dict[str, Any]]],
    wb_seg: dict[str, Any],
) -> str:
    req_mid = str(wb_seg.get("material_id") or "").strip()
    if req_mid and req_mid in mat_idx and mat_idx[req_mid][0] in {"video_effects", "effects"}:
        return req_mid
    rid = str(wb_seg.get("resource_id") or wb_seg.get("effect_id") or "").strip()
    eid = str(wb_seg.get("effect_id") or rid).strip()
    name = str(wb_seg.get("name") or "Hiệu ứng").strip() or "Hiệu ứng"
    adjust_params: list[dict[str, Any]] = []
    for p in wb_seg.get("params") or []:
        if not isinstance(p, dict) or not p.get("key"):
            continue
        raw_val = p.get("value", 0.4)
        val_f = round(max(0.0, min(1.0, float(0.4 if raw_val is None else raw_val))), 4)
        adjust_params.append(
            {
                "default_value": val_f,
                "name": str(p["key"]),
                "value": val_f,
            }
        )
    new_mid = uuid4().hex.upper()
    mat_entry = {
        "adjust_params": adjust_params,
        "apply_target_type": 2,
        "apply_time_range": None,
        "category_id": "",
        "category_name": "",
        "common_keyframes": [],
        "disable_effect_faces": [],
        "effect_id": eid,
        "formula_id": "",
        "id": new_mid,
        "name": name,
        "platform": "all",
        "render_index": 11000,
        "resource_id": rid,
        "source_platform": 0,
        "time_range": None,
        "track_render_index": 0,
        "type": "video_effect",
        "value": 1.0,
        "version": "",
    }
    out.setdefault("materials", {}).setdefault("video_effects", []).append(mat_entry)
    mat_idx[new_mid] = ("video_effects", mat_entry)
    return new_mid


def _resolve_or_create_adjust_material(
    out: dict[str, Any],
    mat_idx: dict[str, tuple[str, dict[str, Any]]],
    wb_seg: dict[str, Any],
) -> str:
    req_mid = str(wb_seg.get("material_id") or "").strip()
    if req_mid and req_mid in mat_idx:
        return req_mid
    new_mid = uuid4().hex.upper()
    name = str(wb_seg.get("name") or "Lớp Điều chỉnh").strip() or "Lớp Điều chỉnh"
    mat_entry = {
        "adjust_params": [],
        "apply_target_type": 2,
        "category_id": "",
        "category_name": "",
        "effect_id": "",
        "formula_id": "",
        "id": new_mid,
        "name": name,
        "platform": "all",
        "resource_id": "",
        "source_platform": 0,
        "time_range": None,
        "type": "adjust",
        "value": 1.0,
        "version": "",
    }
    out.setdefault("materials", {}).setdefault("effects", []).append(mat_entry)
    mat_idx[new_mid] = ("effects", mat_entry)
    return new_mid


def _resolve_or_create_text_material(
    out: dict[str, Any],
    mat_idx: dict[str, tuple[str, dict[str, Any]]],
    wb_seg: dict[str, Any],
) -> tuple[str, bool]:
    req_mid = str(wb_seg.get("material_id") or "").strip()
    if req_mid and req_mid in mat_idx and mat_idx[req_mid][0] == "texts":
        return req_mid, False
    new_mid = uuid4().hex.upper()
    text_val = str(wb_seg.get("text") or "Phụ đề")
    size_val = round(max(2.0, min(60.0, float(wb_seg.get("capcut_size") or wb_seg.get("size") or 12.0))), 2)
    color_hex = str(wb_seg.get("color") or "#ffffff").strip() or "#ffffff"
    font_name = str(wb_seg.get("font") or "").strip()
    font_rid = str(wb_seg.get("font_resource_id") or "").strip()
    bold_flag = bool(wb_seg.get("bold", True))
    italic_flag = bool(wb_seg.get("italic", False))
    underline_flag = bool(wb_seg.get("underline", False))
    align_val = int(wb_seg.get("alignment", 1) if wb_seg.get("alignment") is not None else 1)
    base_style: dict[str, Any] = {
        "fill": {"content": {"solid": {"color": _hex_to_rgb01(color_hex)}}},
        "range": [0, len(text_val)],
        "size": size_val,
        "bold": bold_flag,
    }
    if italic_flag:
        base_style["italic"] = True
    if underline_flag:
        base_style["underline"] = True
    if font_rid:
        base_style["font"] = {"id": font_rid, "path": "D:"}
    content_obj = {"styles": [base_style], "text": text_val}
    mat_entry: dict[str, Any] = {
        "add_type": 0,
        "alignment": align_val,
        "background_alpha": 1.0,
        "background_color": "",
        "background_height": 0.14,
        "background_horizontal_offset": 0.0,
        "background_round_radius": 0.0,
        "background_style": 0,
        "background_vertical_offset": 0.0,
        "background_width": 0.14,
        "base_content": "",
        "bold_width": 0.0,
        "border_alpha": 1.0,
        "border_color": "",
        "border_width": 0.08,
        "check_flag": 7,
        "combo_info": {"text_templates": []},
        "content": json.dumps(content_obj, ensure_ascii=False),
        "fixed_height": -1.0,
        "fixed_width": -1.0,
        "font_category_id": "",
        "font_category_name": "",
        "font_id": font_rid,
        "font_name": font_name,
        "font_path": "",
        "font_resource_id": font_rid,
        "font_size": size_val,
        "font_source_platform": 0,
        "font_team_id": "",
        "font_title": font_name or "none",
        "font_url": "",
        "fonts": [],
        "force_apply_line_max_width": False,
        "global_alpha": 1.0,
        "group_id": "",
        "has_shadow": False,
        "id": new_mid,
        "initial_scale": 1.0,
        "inner_padding": -1.0,
        "is_rich_text": False,
        "italic_degree": 0,
        "ktv_color": "",
        "language": "",
        "layer_weight": 1,
        "letter_spacing": float(wb_seg.get("letter_spacing", 0.0) or 0.0),
        "line_feed": 1,
        "line_max_width": 0.82,
        "line_spacing": float(wb_seg.get("line_spacing", 0.02) if wb_seg.get("line_spacing") is not None else 0.02),
        "multi_language_current": "none",
        "name": "",
        "original_size": [],
        "recognize_task_id": "",
        "recognize_type": 0,
        "relevance_segment": [],
        "shadow_alpha": 0.9,
        "shadow_angle": -45.0,
        "shadow_color": "",
        "shadow_distance": 5.0,
        "shadow_point": {"x": 0.636, "y": -0.636},
        "shadow_smoothing": 0.45,
        "shape_clip_x": False,
        "shape_clip_y": False,
        "source_from": "",
        "style_name": "",
        "sub_type": 0,
        "subtitle_keywords": None,
        "subtitle_template_original_fontsize": 0,
        "text_alpha": 1.0,
        "text_color": color_hex,
        "text_curve": None,
        "text_preset_resource_id": "",
        "text_size": 30,
        "text_to_audio_ids": [],
        "tts_auto_update": False,
        "type": "text",
        "typesetting": 0,
        "underline": underline_flag,
        "underline_offset": 0.22,
        "underline_width": 0.05,
        "use_effect_default_color": True,
        "words": {"end_time": [], "start_time": [], "text": []},
    }
    out.setdefault("materials", {}).setdefault("texts", []).append(mat_entry)
    mat_idx[new_mid] = ("texts", mat_entry)
    return new_mid, True


def _sync_video_color_hsl_skin(
    out: dict[str, Any],
    mat_idx: dict[str, tuple[str, dict[str, Any]]],
    pending_video_edits: list[tuple[dict[str, Any], dict[str, Any]]],
) -> None:
    if not pending_video_edits:
        return
    lib = mate_library()
    colors = importlib.import_module(f"{lib.__name__}.color_adjustment")
    beauty = importlib.import_module(f"{lib.__name__}.metadata.beauty_meta")
    figures = importlib.import_module(f"{lib.__name__}.video_segment")

    effects = out.setdefault("materials", {}).setdefault("effects", [])
    eff_by_id = {e["id"]: e for e in effects if isinstance(e, dict) and e.get("id")}
    vid_mats_by_id = {
        v["id"]: v
        for v in out.get("materials", {}).get("videos", [])
        if isinstance(v, dict) and v.get("id")
    }

    wb_to_canonical_basic = {
        "brightness": "brightness",
        "exposure": "brightness",
        "contrast": "contrast",
        "sat": "saturation",
        "saturation": "saturation",
        "temp": "temperature",
        "temperature": "temperature",
        "tint": "tone",
        "tone": "tone",
        "sharp": "sharpen",
        "sharpen": "sharpen",
        "highlight": "highlight",
        "highlights": "highlight",
        "shadow": "shadow",
        "shadows": "shadow",
        "white": "white",
        "whites": "white",
        "black": "black",
        "blacks": "black",
        "vignette": "vignetting",
        "vignetting": "vignetting",
        "light_sensation": "light_sensation",
        "color_levels": "color_levels",
        "color_soften": "color_soften",
        "backlight_correction": "backlight_correction",
        "clear": "clear",
        "particle": "particle",
        "fade": "fade",
        "color_dehaze": "color_dehaze",
        "restore_detail": "restore_detail",
        "smart_color_adjust": "smart_color_adjust",
        "bloom": "bloom",
    }
    wb_skin_map = {
        "smooth": "smooth",
        "whiten": "whitening",
        "whitening": "whitening",
        "brighten": "whitening",
        "blemish": "acne_removal",
        "acne_removal": "acne_removal",
        "wrinkle": "wrinkle_removal",
        "wrinkle_removal": "wrinkle_removal",
        "face_lift": "face_lift",
        "even": "even",
    }

    for n_seg, wb_seg in pending_video_edits:
        seg_id = str(n_seg.get("id") or "")
        if not seg_id:
            continue
        refs = list(n_seg.get("extra_material_refs") or [])
        orig_color, orig_hsl, orig_skin, orig_filter = _extract_segment_color_hsl_skin(refs, mat_idx)

        basic_payload: dict[str, float] = {}
        wb_color = wb_seg.get("color")
        if isinstance(wb_color, dict):
            grouped_basic: dict[str, list[tuple[str, float]]] = {}
            for k, raw_v in wb_color.items():
                if isinstance(raw_v, bool) or not isinstance(raw_v, (int, float)):
                    continue
                k_low = str(k).strip().lower()
                can = wb_to_canonical_basic.get(k_low)
                if not can:
                    continue
                grouped_basic.setdefault(can, []).append((k_low, float(raw_v)))

            for can, entries in grouped_basic.items():
                ui_key = _BASIC_DIVISORS.get(can, (can, 1.0))[0]
                orig_val = float(orig_color.get(ui_key, orig_color.get(can, 0.0)) or 0.0)
                changed = [v for _, v in entries if abs(v - orig_val) > 1e-6]
                if len(changed) == 1:
                    val_f = changed[0]
                elif len(changed) > 1:
                    canon_changed = [v for k_low, v in entries if k_low == can and abs(v - orig_val) > 1e-6]
                    val_f = canon_changed[-1] if canon_changed else changed[0]
                else:
                    val_f = entries[0][1]
                spec = colors.BASIC_COLOR_SPECS.get(can)
                if spec is not None:
                    basic_payload[can] = max(spec.ui_min, min(spec.ui_max, val_f))

        hsl_payload: dict[str, dict[str, int]] = {}
        wb_hsl = wb_seg.get("hsl")
        if isinstance(wb_hsl, dict):
            for ch, ch_vals in wb_hsl.items():
                if ch not in {"red", "orange", "yellow", "green", "cyan", "blue", "purple", "magenta"}:
                    continue
                if isinstance(ch_vals, list) and len(ch_vals) >= 3:
                    h_i, s_i, l_i = (
                        max(-100, min(100, int(round(float(ch_vals[0] or 0))))),
                        max(-100, min(100, int(round(float(ch_vals[1] or 0))))),
                        max(-100, min(100, int(round(float(ch_vals[2] or 0))))),
                    )
                    if h_i or s_i or l_i or any(orig_hsl.get(ch, [0, 0, 0])):
                        hsl_payload[ch] = {"hue": h_i, "saturation": s_i, "lightness": l_i}

        has_color_edit = any(abs(v) > 1e-6 for v in basic_payload.values()) or any(
            abs(v) > 1e-6 for v in orig_color.values()
        )
        has_hsl_edit = bool(hsl_payload)
        if has_color_edit or has_hsl_edit:
            colors.apply_color_adjustment(
                out,
                segment_ids=[seg_id],
                basic=basic_payload if has_color_edit else None,
                hsl=hsl_payload if has_hsl_edit else None,
            )
            effects = out.setdefault("materials", {}).setdefault("effects", [])
            eff_by_id = {e["id"]: e for e in effects if isinstance(e, dict) and e.get("id")}
            mat_idx.update({e["id"]: ("effects", e) for e in effects if isinstance(e, dict) and e.get("id")})
            for h_item in out.get("materials", {}).get("hsl", []) or []:
                if isinstance(h_item, dict) and h_item.get("id"):
                    mat_idx[h_item["id"]] = ("hsl", h_item)

        wb_skin = wb_seg.get("skin")
        if isinstance(wb_skin, dict):
            skin_targets: dict[str, float] = {}
            for sk_k, sk_v in wb_skin.items():
                if isinstance(sk_v, bool) or not isinstance(sk_v, (int, float)):
                    continue
                can_sk = wb_skin_map.get(str(sk_k).strip().lower())
                if not can_sk:
                    continue
                clamped = max(0.0, min(100.0, float(sk_v)))
                if str(sk_k).strip().lower() == "brighten" and can_sk in skin_targets and skin_targets[can_sk] > 0:
                    continue
                skin_targets[can_sk] = clamped

            has_skin_edit = any(v > 0 for v in skin_targets.values()) or any(v > 0 for v in orig_skin.values())
            if has_skin_edit:
                seg_refs = n_seg.setdefault("extra_material_refs", [])
                for b_key, b_val in skin_targets.items():
                    try:
                        meta = beauty.find_beauty_type("skin", b_key)
                    except Exception:
                        continue
                    ids = {meta.resource_id, meta.capcut_resource_id, meta.third_resource_id} - {""}
                    seg_refs[:] = [
                        r
                        for r in seg_refs
                        if not ((eff_by_id.get(r) or {}).get("type") == "figure" and (eff_by_id.get(r) or {}).get("resource_id") in ids)
                    ]
                    if b_val > 0:
                        eff = figures.FigureEffect(meta, b_val).export_json()
                        effects.append(eff)
                        eff_by_id[eff["id"]] = eff
                        mat_idx[eff["id"]] = ("effects", eff)
                        seg_refs.append(eff["id"])

                has_fig = any((eff_by_id.get(r) or {}).get("type") == "figure" for r in seg_refs)
                if has_fig and not any((eff_by_id.get(r) or {}).get("type") == "makeup_root" for r in seg_refs):
                    root_eff = figures.FigureEffect(beauty.MAKEUP_ROOT, 0).export_json()
                    effects.append(root_eff)
                    eff_by_id[root_eff["id"]] = root_eff
                    mat_idx[root_eff["id"]] = ("effects", root_eff)
                    seg_refs.append(root_eff["id"])

                if has_fig:
                    vmat = vid_mats_by_id.get(n_seg.get("material_id"))
                    if vmat is not None:
                        vmat["check_flag"] = int(vmat.get("check_flag", 62978047) or 62978047) | 0x01000010
                        vmat["is_unified_beauty_mode"] = True
                        vmat["is_set_beauty_mode"] = True

        wb_filter = wb_seg.get("filter")
        if isinstance(wb_filter, dict):
            f_name = str(wb_filter.get("name") or "").strip()
            f_rid = str(wb_filter.get("resource_id") or wb_filter.get("effect_id") or "").strip()
            f_eid = str(wb_filter.get("effect_id") or f_rid).strip()
            raw_int = wb_filter.get("intensity")
            raw_val = wb_filter.get("value")
            if raw_int is not None and not isinstance(raw_int, bool):
                f_val = max(0.0, min(1.0, float(raw_int) / 100.0))
            elif raw_val is not None and not isinstance(raw_val, bool):
                f_val = max(0.0, min(1.0, float(raw_val)))
            else:
                f_val = 0.5 if (f_rid or f_name) else 0.0

            is_active = (wb_filter.get("enabled") is not False) and bool(f_rid or f_name) and f_val > 0.0
            orig_active = bool(orig_filter.get("resource_id") or orig_filter.get("name")) and float(orig_filter.get("intensity") or 0.0) > 0.0
            filter_changed = (is_active != orig_active) or (
                is_active
                and (
                    f_name != str(orig_filter.get("name") or "")
                    or f_rid != str(orig_filter.get("resource_id") or "")
                    or abs(round(f_val * 100.0, 1) - float(orig_filter.get("intensity") or 0.0)) > 0.05
                )
            )
            if filter_changed:
                seg_refs = n_seg.setdefault("extra_material_refs", [])
                seg_refs[:] = [
                    r for r in seg_refs if (eff_by_id.get(r) or {}).get("type") != "filter"
                ]
                if is_active:
                    fid = uuid4().hex
                    flt_obj = {
                        "adjust_params": [],
                        "algorithm_artifact_path": "",
                        "apply_target_type": 0,
                        "bloom_params": None,
                        "category_id": "",
                        "category_name": "",
                        "color_match_info": {
                            "source_feature_path": "",
                            "target_feature_path": "",
                            "target_image_path": "",
                        },
                        "effect_id": f_eid or f_name,
                        "enable_skin_tone_correction": False,
                        "exclusion_group": [],
                        "face_adjust_params": [],
                        "formula_id": "",
                        "id": fid,
                        "intensity_key": "",
                        "multi_language_current": "",
                        "name": f_name,
                        "panel_id": "",
                        "platform": "all",
                        "resource_id": f_rid or f_eid,
                        "source_platform": 1,
                        "sub_type": "none",
                        "time_range": None,
                        "type": "filter",
                        "value": round(f_val, 4),
                        "version": "",
                    }
                    effects.append(flt_obj)
                    eff_by_id[fid] = flt_obj
                    mat_idx[fid] = ("effects", flt_obj)
                    seg_refs.append(fid)
                    n_seg["enable_adjust"] = True


def workbench_to_capcut(native: dict[str, Any], wb_draft: dict[str, Any]) -> dict[str, Any]:
    """Non-destructively patch a real CapCut 9.8.0 draft_content.json from edited Workbench state."""
    out = deepcopy(native)
    materials = out.setdefault("materials", {})
    mat_idx = _material_index(out)
    has_wb_track_list = isinstance(wb_draft.get("tracks"), list)
    wb_tracks = [t for t in (wb_draft.get("tracks") or []) if isinstance(t, dict)]
    wb_tracks_by_id = {str(t["id"]): t for t in wb_tracks if t.get("id") is not None}
    native_tracks = out.setdefault("tracks", [])
    orig_native_count = len(native_tracks)
    supported_native_types = {"video", "audio", "text", "effect", "sticker", "filter", "adjust"}
    existing_track_ids = {
        str(t.get("id") or f"trk_{t.get('type') or ''}_{idx}")
        for idx, t in enumerate(native_tracks)
        if isinstance(t, dict)
    }

    # Append any newly created tracks (+ Thêm lớp / K13 split lane) so edits are never silently lost!
    for wb_trk in wb_tracks:
        t_id = str(wb_trk.get("id") or "")
        if not t_id or t_id in existing_track_ids:
            continue
        t_type = str(wb_trk.get("type") or "video")
        capcut_type = "adjust" if t_type == "adjust" else t_type
        native_tracks.append(
            {
                "attribute": 1 if wb_trk.get("muted") else 0,
                "flag": int(wb_trk.get("flag", 1 if capcut_type == "video" else 0) or 0),
                "id": t_id,
                "is_default_name": False,
                "name": str(wb_trk.get("label") or ""),
                "segments": [],
                "type": capcut_type,
            }
        )
        existing_track_ids.add(t_id)

    # Global pool of original segments by id/material_id/type so newly split/moved segments can clone safely
    all_orig_segs_by_id: dict[str, dict[str, Any]] = {}
    all_orig_segs_by_type: dict[str, list[dict[str, Any]]] = {}
    for n_trk in native_tracks:
        if not isinstance(n_trk, dict):
            continue
        tt = str(n_trk.get("type") or "")
        for s in n_trk.get("segments") or []:
            if isinstance(s, dict) and s.get("id"):
                all_orig_segs_by_id[str(s["id"])] = s
                all_orig_segs_by_type.setdefault(tt, []).append(s)

    used_extra_refs: set[str] = set()
    used_text_mats: set[str] = set()
    pending_video_edits: list[tuple[dict[str, Any], dict[str, Any]]] = []
    kept_native_tracks: list[Any] = []

    for n_idx, n_trk in enumerate(native_tracks):
        if not isinstance(n_trk, dict):
            kept_native_tracks.append(n_trk)
            continue
        n_type = str(n_trk.get("type") or "")
        if n_type not in supported_native_types:
            kept_native_tracks.append(n_trk)
            continue
        t_id = str(n_trk.get("id") or (f"trk_{n_type}_{n_idx}" if n_idx < orig_native_count else ""))
        wb_trk = wb_tracks_by_id.get(t_id)
        if not wb_trk:
            if not has_wb_track_list:
                kept_native_tracks.append(n_trk)
            continue
        kept_native_tracks.append(n_trk)
        cur_attr = int(n_trk.get("attribute", 0) or 0)
        n_trk["attribute"] = (cur_attr | 1) if wb_trk.get("muted") else (cur_attr & ~1)
        orig_segs_by_id = {str(s.get("id") or ""): s for s in n_trk.get("segments") or [] if isinstance(s, dict)}
        new_native_segs: list[dict[str, Any]] = []
        trk_type = str(wb_trk.get("type") or n_trk.get("type") or "")

        for wb_seg in wb_trk.get("segments") or []:
            seg_id = str(wb_seg["id"])
            n_seg = deepcopy(orig_segs_by_id.get(seg_id) or all_orig_segs_by_id.get(seg_id))
            is_cloned_seg = False
            created_fresh_text = False
            if n_seg is None:
                is_cloned_seg = True
                req_mid = str(wb_seg.get("material_id") or "")
                if trk_type == "video":
                    has_existing_vid_template = bool(
                        orig_segs_by_id or all_orig_segs_by_type.get("video")
                    )
                    resolved_mid = _resolve_or_create_video_material(
                        out,
                        mat_idx,
                        wb_seg,
                        allow_name_only=not has_existing_vid_template,
                    )
                    if resolved_mid:
                        n_seg = {
                            "cartoon": False,
                            "clip": {
                                "alpha": 1.0,
                                "flip": {"horizontal": False, "vertical": False},
                                "rotation": 0.0,
                                "scale": {"x": 1.0, "y": 1.0},
                                "transform": {"x": 0.0, "y": 0.0},
                            },
                            "common_keyframes": [],
                            "enable_adjust": True,
                            "enable_color_correct_adjust": False,
                            "enable_color_curves": True,
                            "enable_color_match_adjust": False,
                            "enable_color_wheels": True,
                            "enable_lut": True,
                            "enable_smart_color_adjust": False,
                            "extra_material_refs": [],
                            "group_id": "",
                            "hdr_settings": {"intensity": 1.0, "mode": 1, "nits": 1000},
                            "id": seg_id,
                            "intensifies_audio": False,
                            "is_tone_modify": False,
                            "keyframe_refs": [],
                            "last_nonzero_volume": 1.0,
                            "material_id": resolved_mid,
                            "mix_mode": str(wb_seg.get("mixMode") or "normal"),
                            "render_index": 0,
                            "reverse": False,
                            "source_timerange": {"start": 0, "duration": 300_000},
                            "speed": 1.0,
                            "target_timerange": {"start": 0, "duration": 300_000},
                            "track_attribute": 0,
                            "track_render_index": 0,
                            "uniform_scale": {"on": True, "value": 1.0},
                            "visible": True,
                            "volume": 1.0,
                        }
                elif trk_type == "audio":
                    resolved_mid = _resolve_or_create_audio_material(
                        out, mat_idx, wb_seg, str(wb_trk.get("label") or n_trk.get("name") or "")
                    )
                    if resolved_mid:
                        n_seg = {
                            "enable_adjust": False,
                            "enable_color_correct_adjust": False,
                            "enable_hsl": False,
                            "enable_lut": False,
                            "enable_smart_color_adjust": False,
                            "extra_material_refs": [],
                            "group_id": "",
                            "id": seg_id,
                            "intensifies_audio": False,
                            "is_tone_modify": False,
                            "material_id": resolved_mid,
                            "render_index": 0,
                            "source_timerange": {"start": 0, "duration": 300_000},
                            "speed": 1.0,
                            "target_timerange": {"start": 0, "duration": 300_000},
                            "track_render_index": 0,
                            "visible": True,
                            "volume": 0.6,
                        }
                elif trk_type == "sticker":
                    resolved_mid = _resolve_or_create_sticker_material(out, mat_idx, wb_seg)
                    n_seg = {
                        "cartoon": False,
                        "clip": {
                            "alpha": 1.0,
                            "flip": {"horizontal": False, "vertical": False},
                            "rotation": 0.0,
                            "scale": {"x": 1.0, "y": 1.0},
                            "transform": {"x": 0.0, "y": 0.0},
                        },
                        "common_keyframes": [],
                        "enable_adjust": False,
                        "enable_color_curves": True,
                        "enable_color_wheels": True,
                        "enable_lut": True,
                        "extra_material_refs": [],
                        "group_id": "",
                        "id": seg_id,
                        "intensifies_audio": False,
                        "is_tone_modify": False,
                        "keyframe_refs": [],
                        "material_id": resolved_mid,
                        "render_index": 14000,
                        "reverse": False,
                        "speed": 1.0,
                        "target_timerange": {"start": 0, "duration": 33_333},
                        "track_attribute": 0,
                        "track_render_index": 0,
                        "uniform_scale": {"on": True, "value": 1.0},
                        "visible": True,
                        "volume": 1.0,
                    }
                elif trk_type == "effect":
                    resolved_mid = _resolve_or_create_effect_material(out, mat_idx, wb_seg)
                    n_seg = {
                        "common_keyframes": [],
                        "enable_adjust": True,
                        "enable_color_correct_adjust": False,
                        "enable_color_curves": True,
                        "enable_color_match_adjust": False,
                        "enable_color_wheels": True,
                        "enable_lut": True,
                        "enable_smart_color_adjust": False,
                        "extra_material_refs": [],
                        "group_id": "",
                        "id": seg_id,
                        "keyframe_refs": [],
                        "material_id": resolved_mid,
                        "render_index": 11000,
                        "reverse": False,
                        "speed": 1.0,
                        "target_timerange": {"start": 0, "duration": 33_333},
                        "track_attribute": 0,
                        "track_render_index": 0,
                        "visible": True,
                    }
                elif trk_type in {"adjust", "filter"}:
                    resolved_mid = _resolve_or_create_adjust_material(out, mat_idx, wb_seg)
                    n_seg = {
                        "common_keyframes": [],
                        "enable_adjust": True,
                        "enable_color_correct_adjust": False,
                        "enable_color_curves": True,
                        "enable_color_match_adjust": False,
                        "enable_color_wheels": True,
                        "enable_lut": True,
                        "enable_smart_color_adjust": False,
                        "extra_material_refs": [],
                        "group_id": "",
                        "id": seg_id,
                        "keyframe_refs": [],
                        "material_id": resolved_mid,
                        "render_index": 12000,
                        "reverse": False,
                        "speed": 1.0,
                        "target_timerange": {"start": 0, "duration": 33_333},
                        "track_attribute": 0,
                        "track_render_index": 0,
                        "visible": True,
                    }
                elif trk_type == "text":
                    resolved_mid, created_fresh_text = _resolve_or_create_text_material(out, mat_idx, wb_seg)
                    n_seg = {
                        "caption_info": None,
                        "cartoon": False,
                        "clip": {
                            "alpha": 1.0,
                            "flip": {"horizontal": False, "vertical": False},
                            "rotation": 0.0,
                            "scale": {"x": 1.0, "y": 1.0},
                            "transform": {"x": 0.0, "y": -0.56},
                        },
                        "common_keyframes": [],
                        "enable_adjust": False,
                        "enable_color_correct_adjust": False,
                        "enable_lut": False,
                        "extra_material_refs": [],
                        "group_id": "",
                        "hdr_settings": None,
                        "id": seg_id,
                        "intensifies_audio": False,
                        "is_placeholder": False,
                        "is_tone_modify": False,
                        "keyframe_refs": [],
                        "material_id": resolved_mid,
                        "render_index": 15000,
                        "responsive_layout": {
                            "enable": False,
                            "horizontal_pos_layout": 0,
                            "size_layout": 0,
                            "target_follow": "",
                            "vertical_pos_layout": 0,
                        },
                        "reverse": False,
                        "speed": 1.0,
                        "target_timerange": {"start": 0, "duration": 33_333},
                        "template_id": "",
                        "template_scene": "default",
                        "track_attribute": 0,
                        "track_render_index": 0,
                        "uniform_scale": {"on": True, "value": 1.0},
                        "visible": True,
                        "volume": 1.0,
                    }
                if n_seg is None:
                    template_seg = next(
                        (s for s in orig_segs_by_id.values() if req_mid and str(s.get("material_id", "")) == req_mid),
                        next(
                            (s for s in all_orig_segs_by_type.get(trk_type, []) if req_mid and str(s.get("material_id", "")) == req_mid),
                            next(iter(orig_segs_by_id.values()), next(iter(all_orig_segs_by_type.get(trk_type, [])), None)),
                        ),
                    )
                    if template_seg is None:
                        continue
                    n_seg = deepcopy(template_seg)
                    n_seg["id"] = seg_id
                    if req_mid and req_mid in mat_idx:
                        n_seg["material_id"] = req_mid

            swapped_video_mat = False
            if trk_type == "video" and not is_cloned_seg:
                want_path = str(wb_seg.get("path") or wb_seg.get("source_path") or "").strip()
                cur_mid = str(n_seg.get("material_id") or "")
                cur_mat = mat_idx.get(cur_mid, ("", {}))[1]
                cur_path = str(cur_mat.get("path") or "").strip()
                if want_path and _norm_media_key(want_path) != _norm_media_key(cur_path):
                    swap_seg = dict(wb_seg)
                    swap_seg["material_id"] = ""
                    resolved_mid = _resolve_or_create_video_material(out, mat_idx, swap_seg)
                    if resolved_mid:
                        n_seg["material_id"] = resolved_mid
                        swapped_video_mat = True

            # Ensure split/duplicated segments NEVER share mutable extra_material_refs (speeds/fades/transitions/animations)
            raw_refs = [str(r) for r in (n_seg.get("extra_material_refs") or []) if r]
            fixed_refs: list[str] = []
            for ref in raw_refs:
                cat, rmat = mat_idx.get(ref, ("", {}))
                if cat in {"speeds", "audio_fades", "transitions", "material_animations"} and (is_cloned_seg or ref in used_extra_refs):
                    if isinstance(rmat, dict) and rmat:
                        new_ref_id, _ = _clone_material(out, mat_idx, cat, rmat)
                        fixed_refs.append(new_ref_id)
                        used_extra_refs.add(new_ref_id)
                        continue
                fixed_refs.append(ref)
                used_extra_refs.add(ref)
            n_seg["extra_material_refs"] = fixed_refs

            # Ensure split/duplicated text segments get their own text material so editing one never overwrites the other
            if trk_type == "text":
                t_mid = str(n_seg.get("material_id") or wb_seg.get("material_id") or "")
                if t_mid and not created_fresh_text and (is_cloned_seg or t_mid in used_text_mats):
                    cat, tmat = mat_idx.get(t_mid, ("", {}))
                    if cat == "texts" and isinstance(tmat, dict):
                        new_tmid, _ = _clone_material(out, mat_idx, "texts", tmat)
                        n_seg["material_id"] = new_tmid
                        wb_seg = dict(wb_seg)
                        wb_seg["material_id"] = new_tmid
                        t_mid = new_tmid
                if t_mid:
                    used_text_mats.add(t_mid)

            start_us = sec_to_us(wb_seg["start"])
            min_dur_us = 33_333 if trk_type in {"text", "sticker", "effect", "adjust"} else 100_000
            dur_us = max(min_dur_us, sec_to_us(float(wb_seg["end"]) - float(wb_seg["start"])))
            speed = round(max(0.25, min(4.0, float(wb_seg.get("speed", 1.0) or 1.0))), 2)
            n_seg["target_timerange"] = {"start": start_us, "duration": dur_us}
            if isinstance(n_seg.get("source_timerange"), dict) or trk_type in {"video", "audio"}:
                src_start_us = sec_to_us(wb_seg.get("in_point", 0.0))
                src_dur_us = max(min_dur_us, int(round(dur_us * speed)))
                if swapped_video_mat and trk_type == "video":
                    resolved_vmat = mat_idx.get(str(n_seg.get("material_id") or ""), ("", {}))[1]
                    mat_dur_us = int(resolved_vmat.get("duration", 0) or 0)
                    if mat_dur_us >= min_dur_us:
                        src_dur_us = min(src_dur_us, mat_dur_us)
                        src_start_us = min(src_start_us, max(0, mat_dur_us - src_dur_us))
                n_seg["source_timerange"] = {
                    "start": src_start_us,
                    "duration": src_dur_us,
                }
            n_seg["speed"] = speed
            n_seg["is_tone_modify"] = False  # Always preserve vocal pitch!

            # Sync transitions: support ADD, REPLACE, UPDATE, and REMOVE cleanly!
            want_trans = wb_seg.get("transition") if isinstance(wb_seg.get("transition"), dict) else None
            existing_trans_refs = [
                r for r in n_seg.get("extra_material_refs") or [] if mat_idx.get(str(r), ("", {}))[0] == "transitions"
            ]
            if want_trans is None:
                if existing_trans_refs:
                    n_seg["extra_material_refs"] = [
                        r for r in n_seg["extra_material_refs"] if r not in existing_trans_refs
                    ]
            else:
                new_rid = str(want_trans.get("resource_id") or want_trans.get("effect_id") or want_trans.get("id") or "").strip()
                new_dur_us = max(100_000, sec_to_us(float(want_trans.get("dur", 0.35) or 0.35)))
                new_overlap = bool(want_trans.get("is_overlap", True))
                t_title_map = _transition_title_map()
                meta_map = transition_metadata()
                m_item = meta_map.get(new_rid)
                new_eff_id = str(want_trans.get("effect_id") or (m_item.value.effect_id if m_item else new_rid))
                new_name = str(want_trans.get("name") or t_title_map.get(new_rid) or (m_item.value.name if m_item else "Kết hợp"))
                if existing_trans_refs:
                    _, rmat = mat_idx.get(existing_trans_refs[0], ("", {}))
                    if isinstance(rmat, dict):
                        rmat["duration"] = new_dur_us
                        rmat["is_overlap"] = new_overlap
                        if new_rid:
                            rmat["resource_id"] = new_rid
                            rmat["effect_id"] = new_eff_id
                            rmat["name"] = new_name
                else:
                    t_mat = _build_transition_material(want_trans)
                    materials.setdefault("transitions", []).append(t_mat)
                    mat_idx[t_mat["id"]] = ("transitions", t_mat)
                    n_seg["extra_material_refs"].append(t_mat["id"])
                    used_extra_refs.add(t_mat["id"])

            # Sync speeds / fades / material_animations references
            has_audio_fade_ref = False
            fi_us = min(max(0, int(round(float(wb_seg.get("fade_in_ms", 0) or 0)))) * 1000, dur_us // 2)
            fo_us = min(max(0, int(round(float(wb_seg.get("fade_out_ms", 0) or 0)))) * 1000, dur_us // 2)
            for ref in n_seg.get("extra_material_refs") or []:
                cat, rmat = mat_idx.get(str(ref), ("", {}))
                if cat == "speeds":
                    rmat["speed"] = speed
                elif cat == "audio_fades":
                    has_audio_fade_ref = True
                    rmat["fade_in_duration"] = fi_us
                    rmat["fade_out_duration"] = fo_us
                elif cat == "material_animations" and isinstance(wb_seg.get("animations"), dict):
                    a_in = sec_to_us(wb_seg["animations"].get("in_dur", 0.0))
                    a_out = sec_to_us(wb_seg["animations"].get("out_dur", 0.0))
                    if a_in + a_out > dur_us and (a_in + a_out) > 0:
                        scale_k = dur_us / (a_in + a_out)
                        a_in = int(a_in * scale_k)
                        a_out = int(a_out * scale_k)
                    for a_item in rmat.get("animations") or []:
                        if isinstance(a_item, dict):
                            if a_item.get("type") == "in":
                                a_item["duration"] = a_in
                            elif a_item.get("type") == "out":
                                a_item["duration"] = a_out
            if trk_type == "audio" and not has_audio_fade_ref and (fi_us > 0 or fo_us > 0):
                fade_id = uuid4().hex.upper()
                fade_mat = {
                    "fade_in_duration": fi_us,
                    "fade_out_duration": fo_us,
                    "fade_type": 0,
                    "id": fade_id,
                    "type": "audio_fade",
                }
                materials.setdefault("audio_fades", []).append(fade_mat)
                mat_idx[fade_id] = ("audio_fades", fade_mat)
                n_seg.setdefault("extra_material_refs", []).append(fade_id)
                used_extra_refs.add(fade_id)

            if trk_type in {"video", "audio"} and "volume_db" in wb_seg:
                n_seg["volume"] = db_to_linear(float(wb_seg["volume_db"]))
            if trk_type == "video":
                if "enabled" in wb_seg:
                    n_seg["visible"] = bool(wb_seg.get("enabled", True))
                elif "visible" not in n_seg:
                    n_seg["visible"] = True
                if "mixMode" in wb_seg or "mix_mode" not in n_seg:
                    n_seg["mix_mode"] = str(wb_seg.get("mixMode") or n_seg.get("mix_mode") or "normal")

            if trk_type in {"video", "text", "sticker"}:
                clip_cfg = _ensure_dict(n_seg, "clip")
                sc_x = round(max(0.01, min(5.0, float(wb_seg.get("scale", 100) or 100) / 100.0)), 4)
                sc_y = round(max(0.01, min(5.0, float(wb_seg.get("scaleY", wb_seg.get("scale", 100)) or 100) / 100.0)), 4)
                clip_cfg["scale"] = {"x": sc_x, "y": sc_y}
                if trk_type == "text":
                    tx = round(float(wb_seg.get("posX", 0) or 0) / 50.0, 4)
                    ty = round(1.0 - float(wb_seg.get("posY", 78) or 78) / 50.0, 4)
                else:
                    tx = round(float(wb_seg.get("posX", 0) or 0) / 50.0, 4)
                    ty = round(-float(wb_seg.get("posY", 0) or 0) / 50.0, 4)
                clip_cfg["transform"] = {"x": tx, "y": ty}
                clip_cfg["rotation"] = round(max(-360.0, min(360.0, float(wb_seg.get("rotation", 0.0) or 0.0))), 2)
                clip_cfg["alpha"] = round(max(0.0, min(1.0, float(wb_seg.get("opacity", 100) if wb_seg.get("opacity") is not None else 100) / 100.0)), 4)
                if trk_type == "video":
                    flip_cfg = _ensure_dict(clip_cfg, "flip")
                    flip_cfg["horizontal"] = bool(wb_seg.get("flipX", False))
                    if "flipY" in wb_seg:
                        flip_cfg["vertical"] = bool(wb_seg.get("flipY", False))

            if trk_type == "audio" and isinstance(wb_seg.get("vol_kfs"), list):
                existing_kfs = [
                    k for k in (n_seg.get("common_keyframes") or [])
                    if isinstance(k, dict) and k.get("property_type") != "KFTypeVolume"
                ]
                if wb_seg["vol_kfs"]:
                    existing_kfs.append(
                        {
                            "id": uuid4().hex.upper(),
                            "material_id": "",
                            "property_type": "KFTypeVolume",
                            "keyframe_list": [
                                {
                                    "id": uuid4().hex.upper(),
                                    "curveType": "Line",
                                    "time_offset": max(0, sec_to_us(float(k["time"]) - float(wb_seg["start"]))),
                                    "values": [db_to_linear(float(k["db"]))],
                                }
                                for k in wb_seg["vol_kfs"]
                            ],
                        }
                    )
                n_seg["common_keyframes"] = existing_kfs

            if trk_type == "text" and n_seg.get("material_id"):
                cat, tmat = mat_idx.get(str(n_seg["material_id"]), ("", {}))
                if cat == "texts" and isinstance(tmat, dict):
                    raw_c = tmat.get("content", "")
                    new_text = str(wb_seg.get("text") or "")
                    try:
                        obj = json.loads(raw_c) if isinstance(raw_c, str) and raw_c.strip().startswith("{") else {"text": new_text, "styles": []}
                    except ValueError:
                        obj = {"text": new_text, "styles": []}
                    obj["text"] = new_text
                    styles = obj.get("styles") or [{}]
                    base_st = deepcopy(styles[0]) if isinstance(styles[0], dict) else {}
                    base_st["range"] = [0, len(new_text)]
                    if wb_seg.get("capcut_size") or wb_seg.get("size"):
                        base_st["size"] = round(max(2.0, min(60.0, float(wb_seg.get("capcut_size") or wb_seg.get("size")))), 2)
                    if wb_seg.get("color"):
                        fill_cfg = _ensure_dict(base_st, "fill")
                        content_cfg = _ensure_dict(fill_cfg, "content")
                        solid_cfg = _ensure_dict(content_cfg, "solid")
                        solid_cfg["color"] = _hex_to_rgb01(wb_seg["color"])
                    # Sync stroke
                    bw_val = wb_seg.get("border_width", wb_seg.get("strokeWidth"))
                    if bw_val is not None:
                        bw_f = max(0.0, min(100.0, float(bw_val)))
                        if bw_f <= 0.0:
                            base_st.pop("strokes", None)
                        else:
                            base_st["strokes"] = [
                                {
                                    "content": {
                                        "solid": {
                                            "alpha": float(wb_seg.get("strokeAlpha", 1.0) or 1.0),
                                            "color": _hex_to_rgb01(str(wb_seg.get("strokeColor") or "#000000")),
                                        }
                                    },
                                    "width": round(bw_f / 100.0 * 0.2, 5),
                                }
                            ]
                    # Sync shadow
                    sh_cfg = wb_seg.get("shadow")
                    if isinstance(sh_cfg, dict):
                        if sh_cfg.get("enabled"):
                            sh_a = round(max(0.0, min(1.0, float(sh_cfg.get("opacity_percent", 100) or 100) / 100.0)), 3)
                            sh_ang = float(sh_cfg.get("angle", -45.0) or -45.0)
                            sh_dist = float(sh_cfg.get("distance", 5.0) or 5.0)
                            sh_diff = round(max(0.0, min(100.0, float(sh_cfg.get("blur", 0.0) or 0.0))) / 600.0, 5)
                            sh_col = str(sh_cfg.get("color") or "#000000")
                            base_st["shadows"] = [
                                {
                                    "alpha": sh_a,
                                    "angle": sh_ang,
                                    "content": {"solid": {"color": _hex_to_rgb01(sh_col)}},
                                    "diffuse": sh_diff,
                                    "distance": sh_dist,
                                }
                            ]
                            tmat["has_shadow"] = True
                            tmat["shadow_alpha"] = sh_a
                            tmat["shadow_angle"] = sh_ang
                            tmat["shadow_color"] = sh_col
                            tmat["shadow_distance"] = sh_dist
                            tmat["shadow_smoothing"] = sh_diff
                        else:
                            base_st.pop("shadows", None)
                            tmat["has_shadow"] = False
                    # Sync background
                    bg_cfg = wb_seg.get("background")
                    if isinstance(bg_cfg, dict):
                        if bg_cfg.get("enabled"):
                            tmat["background_style"] = max(1, int(bg_cfg.get("style", 1) or 1))
                            tmat["background_color"] = str(bg_cfg.get("color") or "#000000")
                            tmat["background_alpha"] = round(max(0.0, min(1.0, float(bg_cfg.get("opacity_percent", 70) or 70) / 100.0)), 3)
                            tmat["background_round_radius"] = round(max(0.0, min(1.0, float(bg_cfg.get("corner_percent", 0) or 0) / 100.0)), 3)
                            tmat["background_width"] = round(max(0.0, min(1.0, float(bg_cfg.get("width_percent", 14) or 14) / 100.0)), 3)
                            tmat["background_height"] = round(max(0.0, min(1.0, float(bg_cfg.get("height_percent", 14) or 14) / 100.0)), 3)
                            tmat["background_horizontal_offset"] = round(float(bg_cfg.get("x_percent", 0) or 0) / 50.0, 3)
                            tmat["background_vertical_offset"] = round(float(bg_cfg.get("y_percent", 0) or 0) / 50.0, 3)
                        else:
                            tmat["background_style"] = 0

                    new_styles = [base_st]
                    kws = [k.strip() for k in str(wb_seg.get("keywords") or "").split(",") if k.strip()]
                    if kws and new_text:
                        from .presentation_models import TextHighlightSettings
                        from .text_highlights import style_ranges

                        kw_hex = str(wb_seg.get("kwColor") or "#e7ca96")
                        if not re.fullmatch(r"#[0-9a-fA-F]{6}", kw_hex):
                            kw_hex = "#e7ca96"
                        kw_rgb = _hex_to_rgb01(kw_hex)
                        hl_cfg = TextHighlightSettings(
                            enabled=True,
                            terms="\n".join(kws),
                            color=kw_hex,
                            bold=True,
                        )
                        ranges = style_ranges(new_text, hl_cfg)
                        if ranges:
                            new_styles = []
                            for r_idx, (r_start, r_end, is_hl) in enumerate(ranges):
                                st_part = deepcopy(base_st)
                                st_part["range"] = [r_start, r_end]
                                if r_idx > 0:
                                    st_part.pop("effectStyle", None)
                                if is_hl:
                                    hl_fill = _ensure_dict(st_part, "fill")
                                    hl_content = _ensure_dict(hl_fill, "content")
                                    hl_solid = _ensure_dict(hl_content, "solid")
                                    hl_solid["color"] = kw_rgb
                                    st_part["bold"] = True
                                new_styles.append(st_part)

                    # Sync native TextEffect, TextGlow, TextBubble
                    effects_list = materials.setdefault("effects", [])
                    seg_refs = n_seg.setdefault("extra_material_refs", [])

                    te_cfg = wb_seg.get("text_effect")
                    if isinstance(te_cfg, dict):
                        seg_refs[:] = [
                            r
                            for r in seg_refs
                            if (mat_idx.get(r, ("", {}))[1] or {}).get("type") != "text_effect"
                        ]
                        if te_cfg.get("enabled"):
                            te_eid = str(te_cfg.get("effect_id") or te_cfg.get("resource_id") or "7331666577588276485")
                            te_rid = str(te_cfg.get("resource_id") or te_eid)
                            gid = uuid4().hex.upper()
                            eff_obj = {
                                "apply_target_type": 0,
                                "effect_id": te_eid,
                                "id": gid,
                                "resource_id": te_rid,
                                "source_platform": 1,
                                "type": "text_effect",
                                "value": 1.0,
                            }
                            effects_list.append(eff_obj)
                            mat_idx[gid] = ("effects", eff_obj)
                            seg_refs.append(gid)
                            if new_styles:
                                new_styles[0]["effectStyle"] = {"id": te_eid, "path": "C:"}
                        elif new_styles:
                            new_styles[0].pop("effectStyle", None)

                    gl_cfg = wb_seg.get("glow")
                    if isinstance(gl_cfg, dict):
                        seg_refs[:] = [
                            r
                            for r in seg_refs
                            if not (
                                (mat_idx.get(r, ("", {}))[1] or {}).get("type") == "bloom"
                                and (mat_idx.get(r, ("", {}))[1] or {}).get("panel_id") == "text_glow"
                            )
                        ]
                        if gl_cfg.get("enabled"):
                            gl_eid = str(gl_cfg.get("effect_id") or gl_cfg.get("resource_id") or "7275977688924295736")
                            gl_rid = str(gl_cfg.get("resource_id") or gl_eid)
                            gl_col = _hex_to_rgb01(str(gl_cfg.get("color") or "#ffd700"))
                            raw_int = gl_cfg.get("intensity")
                            gl_strength = max(0.0, min(1.0, float(raw_int if raw_int is not None else 0.6)))
                            gid = uuid4().hex.upper()
                            glow_obj = {
                                "adjust_params": [],
                                "algorithm_artifact_path": "",
                                "apply_target_type": 0,
                                "bloom_params": {
                                    "color": [*gl_col, 1.0],
                                    "dir_x": 0.0,
                                    "dir_y": 0.0,
                                    "range": 0.35,
                                    "strength": gl_strength,
                                },
                                "category_id": "",
                                "category_name": "",
                                "color_match_info": None,
                                "effect_id": gl_eid,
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
                                "resource_id": gl_rid,
                                "source_platform": 0,
                                "sub_type": "none",
                                "time_range": None,
                                "type": "bloom",
                                "value": 0.0,
                                "version": "",
                            }
                            effects_list.append(glow_obj)
                            mat_idx[gid] = ("effects", glow_obj)
                            seg_refs.append(gid)
                            tmat["check_flag"] = int(tmat.get("check_flag", 7) or 7) | 64

                    bb_cfg = wb_seg.get("bubble")
                    if isinstance(bb_cfg, dict):
                        seg_refs[:] = [
                            r
                            for r in seg_refs
                            if (mat_idx.get(r, ("", {}))[1] or {}).get("type") != "text_shape"
                        ]
                        if bb_cfg.get("enabled"):
                            bb_eid = str(bb_cfg.get("effect_id") or bb_cfg.get("resource_id") or "7106436387146108187")
                            bb_rid = str(bb_cfg.get("resource_id") or bb_eid)
                            gid = uuid4().hex.upper()
                            bub_obj = {
                                "apply_target_type": 0,
                                "effect_id": bb_eid,
                                "id": gid,
                                "resource_id": bb_rid,
                                "type": "text_shape",
                                "value": 1.0,
                            }
                            effects_list.append(bub_obj)
                            mat_idx[gid] = ("effects", bub_obj)
                            seg_refs.append(gid)

                    obj["styles"] = new_styles
                    tmat["content"] = json.dumps(obj, ensure_ascii=False)

            if trk_type in {"video", "adjust"} and (
                isinstance(wb_seg.get("color"), dict)
                or isinstance(wb_seg.get("hsl"), dict)
                or isinstance(wb_seg.get("skin"), dict)
                or isinstance(wb_seg.get("filter"), dict)
            ):
                pending_video_edits.append((n_seg, wb_seg))

            if trk_type == "effect" and n_seg.get("material_id"):
                cat, emat = mat_idx.get(str(n_seg["material_id"]), ("", {}))
                if cat in {"video_effects", "effects"} and isinstance(emat, dict):
                    p_map = {str(p["key"]): float(p["value"]) for p in (wb_seg.get("params") or []) if isinstance(p, dict) and p.get("key")}
                    for ap in emat.get("adjust_params") or []:
                        if isinstance(ap, dict) and str(ap.get("name")) in p_map:
                            ap["value"] = p_map[str(ap["name"])]

            new_native_segs.append(n_seg)
        n_trk["segments"] = new_native_segs

    if has_wb_track_list:
        out["tracks"] = kept_native_tracks

    _sync_video_color_hsl_skin(out, mat_idx, pending_video_edits)

    # S14: Sync ONLY top-level time_marks
    if isinstance(wb_draft.get("time_marks"), list):
        out["time_marks"] = [
            {
                "id": str(mk.get("id") or uuid4().hex.upper()),
                "color": str(mk.get("color") or "#00c1cd"),
                "title": str(mk.get("title") or "Điểm đánh dấu"),
                "time_range": {"start": sec_to_us(mk.get("time", 0.0)), "duration": 0},
            }
            for mk in wb_draft["time_marks"]
        ]

    total_us = sec_to_us(recompute_duration(wb_draft))
    out["duration"] = total_us
    out["export_range"] = {"start": 0, "duration": total_us}
    return out


class CapCutWorkbenchService:
    """Thread-safe production service powering /api/editor/workbench/*."""

    def __init__(self, studio):
        self.studio = studio
        self.store = DraftStore()
        self.clones_root = (Path(studio.store_root).resolve() / "workbench_clones")
        self.clones_root.mkdir(parents=True, exist_ok=True)
        self.index_path = self.clones_root / "index.json"
        self.external_pins_path = self.clones_root / "external_pins.json"
        self.proxy_root = self.clones_root / "media_proxies"
        self.proxy_root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._entry_cache: dict[str, dict[str, Any]] = {}
        self._media_index_cache: dict[str, tuple[str, int, dict[str, tuple[str, dict[str, Any]]]]] = {}
        self._discovery_cache: dict[tuple[str, str, bool], tuple[float, list[dict[str, Any]]]] = {}
        self._draft_meta_cache: OrderedDict[tuple[str, int, int], dict[str, Any]] = OrderedDict()

    def invalidate_discovery_cache(self, project_root: str = "", day_str: str = "") -> None:
        norm_root = os.path.normcase(os.path.normpath(project_root.strip())) if project_root.strip() else ""
        target_day = day_str.strip()
        with self._lock:
            if not norm_root and not target_day:
                self._discovery_cache.clear()
                return
            to_drop = [
                key
                for key in self._discovery_cache
                if (not norm_root or key[0] == norm_root)
                and (not target_day or key[1] == target_day)
            ]
            for key in to_drop:
                self._discovery_cache.pop(key, None)

    def _read_draft_meta_cached(self, d_dir: Path) -> dict[str, Any]:
        meta_path = d_dir / "draft_meta_info.json"
        if not meta_path.is_file():
            return {}
        try:
            st = meta_path.stat()
            key = (os.path.normcase(os.path.normpath(str(d_dir))), st.st_size, st.st_mtime_ns)
            with self._lock:
                hit = self._draft_meta_cache.get(key)
                if hit is not None:
                    self._draft_meta_cache.move_to_end(key)
                    return dict(hit)
            meta = self.store.read_json(meta_path)
            if not isinstance(meta, dict):
                return {}
            with self._lock:
                self._draft_meta_cache.pop(key, None)
                self._draft_meta_cache[key] = meta
                while len(self._draft_meta_cache) > 512:
                    self._draft_meta_cache.popitem(last=False)
            return dict(meta)
        except (OSError, ValueError):
            return {}

    def _display_name_cached(self, d_dir: Path) -> str:
        meta = self._read_draft_meta_cached(d_dir)
        return str(meta.get("draft_name") or d_dir.name) if meta else d_dir.name

    def _read_clone_index(self) -> dict[str, dict[str, Any]]:
        if not self.index_path.is_file():
            return {}
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_clone_index(self, data: dict[str, dict[str, Any]]) -> None:
        atomic_json(self.index_path, data)

    def _read_external_pins(self) -> list[dict[str, Any]]:
        if not self.external_pins_path.is_file():
            return []
        try:
            data = json.loads(self.external_pins_path.read_text(encoding="utf-8"))
            return [row for row in data if isinstance(row, dict) and row.get("path")] if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _write_external_pins(self, rows: list[dict[str, Any]]) -> None:
        atomic_json(self.external_pins_path, rows)

    def _local_device_ids(self) -> tuple[set[str], str]:
        ids: set[str] = set()
        runtime_dev = str((getattr(self.studio, "runtime_identity", {}) or {}).get("device_id") or "").strip()
        if runtime_dev:
            ids.add(runtime_dev.casefold())
        try:
            hist_id = history_device_identity(self.studio)
            if hist_id.get("device_id"):
                ids.add(str(hist_id["device_id"]).strip().casefold())
        except Exception:
            pass
        hostname = socket.gethostname().strip().casefold()
        return ids, hostname

    def _is_foreign_device(self, owner_device_id: str, owner_device_name: str = "") -> bool:
        own_ids, own_host = self._local_device_ids()
        dev_low = str(owner_device_id or "").strip().casefold()
        name_low = str(owner_device_name or "").strip().casefold()
        if dev_low:
            if dev_low in own_ids:
                return False
            if name_low and own_host and name_low == own_host:
                return False
            return bool(own_ids)
        if name_low and own_host:
            return name_low != own_host
        return False

    def _has_valid_draft(self, d_dir: Path) -> bool:
        try:
            if not d_dir.is_dir():
                return False
            self.store.resolve_content_path(d_dir)
            return True
        except (OSError, ValueError):
            return False

    def _discover_entries(
        self,
        project_root: str = "",
        day_str: str = "",
        *,
        include_external_pins: bool = True,
    ) -> list[dict[str, Any]]:
        """Discover ONLY scripts built for the selected day (production_date == D OR built_date == D)
        plus any explicitly user-pinned external draft folders. NEVER auto-scans com.lveditor.draft!"""
        target_day = str(day_str or "").strip() or datetime.now(LOCAL_ZONE).date().isoformat()
        root_str = (project_root or getattr(self.studio, "default_project_root", "") or "").strip()
        norm_root = os.path.normcase(os.path.normpath(root_str)) if root_str else ""
        cache_key = (norm_root, target_day, bool(include_external_pins))
        now_ts = time.monotonic()
        with self._lock:
            cached = self._discovery_cache.get(cache_key)
            if cached is not None and (now_ts - cached[0]) < 5.0:
                return [dict(item) for item in cached[1]]

        entries: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        seen_paths: set[str] = set()
        clone_idx = self._read_clone_index()
        own_ids, own_host = self._local_device_ids()

        def _is_foreign(owner_device_id: str, owner_device_name: str = "") -> bool:
            dev_low = str(owner_device_id or "").strip().casefold()
            name_low = str(owner_device_name or "").strip().casefold()
            if dev_low:
                if dev_low in own_ids:
                    return False
                if name_low and own_host and name_low == own_host:
                    return False
                return bool(own_ids)
            if name_low and own_host:
                return name_low != own_host
            return False

        def _norm_p(p: Path | str) -> str:
            return os.path.normcase(os.path.normpath(str(p)))

        def _add_entry(ent: dict[str, Any]) -> None:
            dk = ent["draft_key"]
            cand_norms = [
                _norm_p(p)
                for p in (ent.get("original_dir"), ent.get("draft_dir"), ent.get("nas_dir"))
                if str(p or "").strip()
            ]
            if dk in seen_keys or any(cn in seen_paths for cn in cand_norms):
                return
            seen_keys.add(dk)
            for cn in cand_norms:
                seen_paths.add(cn)
            entries.append(ent)
            with self._lock:
                self._entry_cache[dk] = dict(ent)

        # Load day content_ids + titles from Project T so we match scripts belonging to target_day
        proj: ProjectT | None = None
        day_content_titles: dict[str, str] = {}
        day_content_dates: dict[str, str] = {}
        if root_str:
            try:
                proj = ProjectT(root_str)
                for pkt in proj.contents(target_day):
                    cid = str(pkt.get("content_id") or "").strip()
                    if cid:
                        day_content_titles[cid] = str(pkt.get("title") or pkt.get("audio_name") or cid)
                        day_content_dates[cid] = str(pkt.get("production_date") or target_day)
            except Exception:
                proj = None

        # 1. Local Studio build jobs (batched SQLite query)
        jobs_mgr = getattr(self.studio, "jobs", None)
        all_jobs: list[Any] = []
        requests_by_batch: dict[str, Any] = {}
        if jobs_mgr is not None:
            try:
                if hasattr(jobs_mgr, "list_with_requests"):
                    all_jobs, requests_by_batch = jobs_mgr.list_with_requests()
                else:
                    all_jobs = jobs_mgr.list() if hasattr(jobs_mgr, "list") else []
            except Exception:
                all_jobs = []
                requests_by_batch = {}
            for job in all_jobs[:80]:
                verif = getattr(job, "verification", {}) or {}
                cid = str(getattr(job, "content_id", "") or verif.get("content_id") or "").strip()
                req_day = ""
                req_root = ""
                req = requests_by_batch.get(job.batch_id)
                if req is None and hasattr(jobs_mgr, "request"):
                    try:
                        req = jobs_mgr.request(job.batch_id)
                        requests_by_batch[job.batch_id] = req
                    except Exception:
                        req = None
                if req is not None:
                    req_day = str(getattr(req, "production_date", "") or "").strip()
                    req_root = str(getattr(req, "project_root", "") or "").strip()
                if root_str and req_root:
                    if os.path.normcase(os.path.normpath(req_root)) != norm_root:
                        continue
                built_day = str(getattr(job, "updated_at", "") or getattr(job, "created_at", "") or "")[:10]
                prod_day = req_day or day_content_dates.get(cid, "")
                # Option 1B: production_date == target_day OR built on target_day
                if target_day and not (prod_day == target_day or built_day == target_day or (cid and cid in day_content_titles)):
                    continue

                owner_dev = str(verif.get("device_id") or "")
                owner_name = str(verif.get("device_name") or "")
                is_foreign = _is_foreign(owner_dev, owner_name)
                local_p = str(verif.get("local_draft_path") or "").strip()
                nas_p = str(verif.get("nas_draft_path") or getattr(job, "working_project_path", "") or getattr(job, "project_path", "") or "").strip()
                chosen_dir = None
                if not is_foreign and local_p and self._has_valid_draft(Path(local_p)):
                    chosen_dir = Path(local_p)
                elif nas_p and self._has_valid_draft(Path(nas_p)):
                    chosen_dir = Path(nas_p)
                elif local_p and self._has_valid_draft(Path(local_p)):
                    chosen_dir = Path(local_p)
                if chosen_dir is None:
                    continue

                d_key = _draft_key("sunny_nas", str(job.job_id))
                c_meta = clone_idx.get(d_key, {})
                work_dir = Path(c_meta["working_dir"]) if c_meta.get("working_dir") and self._has_valid_draft(Path(c_meta["working_dir"])) else chosen_dir
                disp_title = (
                    day_content_titles.get(cid)
                    or str(verif.get("title") or "").strip()
                    or str(getattr(job, "audio_name", "") or "").strip()
                    or self._display_name_cached(chosen_dir)
                )
                rev_num = int(c_meta.get("revision", getattr(job, "revision", 1) or 1))
                _add_entry(
                    {
                        "draft_key": d_key,
                        "source_kind": "sunny_nas",
                        "draft_dir": work_dir,
                        "original_dir": chosen_dir,
                        "nas_dir": nas_p,
                        "job_id": str(job.job_id),
                        "content_id": cid,
                        "production_date": prod_day or target_day,
                        "built_date": built_day or target_day,
                        "title": disp_title,
                        "revision": rev_num,
                        "nas_status": str(c_meta.get("nas_status") or f"NAS · Rev #{rev_num}"),
                        "foreign_device": is_foreign,
                        "device_name": owner_name,
                        "is_external": False,
                    }
                )

        # 2. NAS + Local Auto-Build History (covers builds created on ANY PC in LAN!)
        if proj is not None:
            try:
                hist_rows = load_history(
                    self.studio,
                    proj,
                    decorate=False,
                    jobs_list=all_jobs if jobs_mgr is not None else None,
                    requests_by_batch=requests_by_batch if jobs_mgr is not None else None,
                )
            except Exception:
                hist_rows = []
            for row in hist_rows[:80]:
                batch_prod_day = str(row.get("production_date") or "").strip()
                batch_built_day = str(row.get("timestamp") or row.get("updated_at") or "")[:10]
                owner_dev = str(row.get("device_id") or "")
                owner_name = str(row.get("device_name") or "")
                is_foreign = _is_foreign(owner_dev, owner_name)
                for item in row.get("projects") or []:
                    if not isinstance(item, dict):
                        continue
                    cid = str(item.get("content_id") or "").strip()
                    item_prod_day = str(item.get("production_date") or batch_prod_day or day_content_dates.get(cid, "")).strip()
                    item_built_day = str(item.get("updated_at") or batch_built_day)[:10]
                    # Option 1B match: production_date == target_day OR built on target_day
                    if target_day and not (
                        item_prod_day == target_day
                        or item_built_day == target_day
                        or (cid and cid in day_content_titles)
                    ):
                        continue
                    local_p = str(item.get("local_draft_path") or "").strip()
                    nas_p = str(item.get("nas_draft_path") or item.get("project_path") or "").strip()
                    if (not is_foreign and local_p and _norm_p(local_p) in seen_paths) or (
                        nas_p and _norm_p(nas_p) in seen_paths
                    ):
                        continue
                    chosen_dir = None
                    if not is_foreign and local_p and self._has_valid_draft(Path(local_p)):
                        chosen_dir = Path(local_p)
                    elif nas_p and self._has_valid_draft(Path(nas_p)):
                        chosen_dir = Path(nas_p)
                    if chosen_dir is None:
                        continue
                    raw_id = str(item.get("job_id") or cid or chosen_dir.name)
                    d_key = _draft_key("sunny_nas", raw_id)
                    if d_key in seen_keys:
                        continue
                    c_meta = clone_idx.get(d_key, {})
                    work_dir = Path(c_meta["working_dir"]) if c_meta.get("working_dir") and self._has_valid_draft(Path(c_meta["working_dir"])) else chosen_dir
                    disp_title = (
                        day_content_titles.get(cid)
                        or str(item.get("title") or item.get("audio_name") or "").strip()
                        or self._display_name_cached(chosen_dir)
                    )
                    rev_num = int(c_meta.get("revision", 1))
                    _add_entry(
                        {
                            "draft_key": d_key,
                            "source_kind": "sunny_nas",
                            "draft_dir": work_dir,
                            "original_dir": chosen_dir,
                            "nas_dir": nas_p,
                            "job_id": str(item.get("job_id") or ""),
                            "content_id": cid,
                            "production_date": item_prod_day or target_day,
                            "built_date": item_built_day or target_day,
                            "title": disp_title,
                            "revision": rev_num,
                            "nas_status": str(
                                c_meta.get("nas_status")
                                or (f"Clone cục bộ · {owner_name or 'PC khác'}" if is_foreign else f"NAS · Rev #{rev_num}")
                            ),
                            "foreign_device": False,
                            "origin_foreign_device": is_foreign,
                            "device_name": owner_name,
                            "is_external": False,
                        }
                    )

            # 3. Direct NAS delivery folder for target_day (03_BÀN_GIAO/{target_day}/*)
            day_delivery = proj.delivery / target_day
            if day_delivery.is_dir():
                def _safe_mtime(p: Path) -> float:
                    try:
                        return float(p.stat().st_mtime)
                    except OSError:
                        return 0.0

                try:
                    raw_candidates: list[Path] = []
                    for p in day_delivery.iterdir():
                        try:
                            if p.is_dir() and not p.name.startswith("."):
                                raw_candidates.append(p)
                        except OSError:
                            continue
                    candidates = sorted(raw_candidates, key=_safe_mtime, reverse=True)
                except OSError:
                    candidates = []
                for cand in candidates:
                    if _norm_p(cand) in seen_paths:
                        continue
                    try:
                        if not cand.is_dir():
                            continue
                        if self._has_valid_draft(cand):
                            draft_dirs = [cand]
                        else:
                            draft_dirs = []
                            for sub in cand.iterdir():
                                try:
                                    if sub.is_dir() and _norm_p(sub) not in seen_paths and self._has_valid_draft(sub):
                                        draft_dirs.append(sub)
                                except OSError:
                                    continue
                    except OSError:
                        continue
                    for d_dir in draft_dirs:
                        if _norm_p(d_dir) in seen_paths:
                            continue
                        d_key = _draft_key("sunny_nas", f"delivery_{target_day}_{d_dir.name}")
                        if d_key in seen_keys:
                            continue
                        c_meta = clone_idx.get(d_key, {})
                        work_dir = Path(c_meta["working_dir"]) if c_meta.get("working_dir") and self._has_valid_draft(Path(c_meta["working_dir"])) else d_dir
                        rev_num = int(c_meta.get("revision", 1))
                        _add_entry(
                            {
                                "draft_key": d_key,
                                "source_kind": "sunny_nas",
                                "draft_dir": work_dir,
                                "original_dir": d_dir,
                                "nas_dir": str(d_dir),
                                "job_id": "",
                                "content_id": "",
                                "production_date": target_day,
                                "built_date": target_day,
                                "title": self._display_name_cached(d_dir),
                                "revision": rev_num,
                                "nas_status": str(c_meta.get("nas_status") or f"NAS · 03_BÀN_GIAO/{target_day}"),
                                "foreign_device": False,
                                "device_name": "",
                                "is_external": False,
                            }
                        )

        # 4. Explicitly user-opened external draft folders ONLY (manual pin, ZERO auto-scan of PC!)
        if include_external_pins:
            for pin in self._read_external_pins():
                p_dir = Path(str(pin.get("path") or ""))
                if _norm_p(p_dir) in seen_paths:
                    continue
                if not self._has_valid_draft(p_dir):
                    continue
                d_key = str(pin.get("draft_key") or _draft_key("external_manual", str(p_dir.resolve())))
                c_meta = clone_idx.get(d_key, {})
                work_dir = Path(c_meta["working_dir"]) if c_meta.get("working_dir") and self._has_valid_draft(Path(c_meta["working_dir"])) else p_dir
                rev_num = int(c_meta.get("revision", 1))
                _add_entry(
                    {
                        "draft_key": d_key,
                        "source_kind": "local_capcut",
                        "draft_dir": work_dir,
                        "original_dir": p_dir,
                        "nas_dir": "",
                        "job_id": "",
                        "content_id": "",
                        "production_date": target_day,
                        "built_date": target_day,
                        "title": str(pin.get("title") or self._display_name_cached(p_dir)),
                        "revision": rev_num,
                        "nas_status": str(c_meta.get("nas_status") or "Draft ngoài (Clone an toàn)"),
                        "foreign_device": False,
                        "device_name": "",
                        "is_external": True,
                    }
                )
        with self._lock:
            self._discovery_cache[cache_key] = (
                time.monotonic(),
                [dict(item) for item in entries],
            )
        return entries

    def _entry_summary(self, entry: dict[str, Any]) -> dict[str, Any]:
        d_dir = Path(entry["draft_dir"])
        dur_s = 0.0
        track_count = 0
        seg_count = 0
        width = 1080
        height = 1920
        fps = 30
        new_version = "193.0.0"
        title = str(entry.get("title") or d_dir.name)
        meta = self._read_draft_meta_cached(d_dir)
        if meta:
            if meta.get("tm_duration"):
                dur_s = us_to_sec(meta.get("tm_duration"))
            if not entry.get("title") and meta.get("draft_name"):
                title = str(meta["draft_name"])
        if dur_s <= 0.0:
            try:
                _, native = self.store.load(d_dir)
                dur_s = max(us_to_sec(native.get("duration", 0)), 0.0)
                tracks = native.get("tracks") or []
                track_count = len(tracks)
                seg_count = sum(len(t.get("segments") or []) for t in tracks if isinstance(t, dict))
                cc = native.get("canvas_config") or {}
                width = int(cc.get("width", 1080) or 1080)
                height = int(cc.get("height", 1920) or 1920)
                fps = int(native.get("fps", 30) or 30)
                new_version = str(native.get("new_version") or "193.0.0")
            except (OSError, ValueError):
                pass
        return {
            "job_id": entry["draft_key"],
            "draft_key": entry["draft_key"],
            "sunny_job_id": entry.get("job_id", ""),
            "content_id": entry.get("content_id", ""),
            "source_kind": entry["source_kind"],
            "is_external": bool(entry.get("is_external", False)),
            "title": title,
            "production_date": entry.get("production_date", ""),
            "built_date": entry.get("built_date", ""),
            "foreign_device": bool(entry.get("foreign_device", False)),
            "device_name": str(entry.get("device_name") or ""),
            "revision": int(entry.get("revision", 1)),
            "nas_status": str(entry.get("nas_status") or ""),
            "duration": dur_s,
            "width": width,
            "height": height,
            "fps": fps,
            "new_version": new_version,
            "track_count": track_count,
            "segment_count": seg_count,
            "draft_dir": str(d_dir),
            "summary_only": True,
        }

    def list_drafts(self, project_root: str = "", day_str: str = "", *, full: bool = False) -> dict[str, Any]:
        target_day = str(day_str or "").strip() or datetime.now(LOCAL_ZONE).date().isoformat()
        entries = self._discover_entries(project_root, target_day)
        drafts: list[dict[str, Any]] = []
        for entry in entries:
            try:
                if full:
                    drafts.append(self._load_entry_full(entry))
                else:
                    drafts.append(self._entry_summary(entry))
            except (OSError, ValueError, KeyError):
                continue
        return {
            "ok": True,
            "date": target_day,
            "scope": "day_scripts_only",
            "summary_only": not full,
            "capcut_drafts_dir": str(default_capcut_drafts_dir(create=False)),
            "lyra_available": bool(_find_lyra_cli()),
            "drafts": drafts,
        }

    def _load_entry_full(self, entry: dict[str, Any]) -> dict[str, Any]:
        d_dir = Path(entry["draft_dir"])
        _, native = self.store.load(d_dir)
        meta_path = d_dir / "draft_meta_info.json"
        meta = self.store.read_json(meta_path) if meta_path.is_file() else {}
        wb = capcut_to_workbench(
            draft_key=entry["draft_key"],
            draft_dir=d_dir,
            native=native,
            meta=meta,
            source_kind=entry["source_kind"],
            title=entry["title"],
            foreign_device=entry["foreign_device"],
            device_name=entry["device_name"],
            revision=entry["revision"],
            nas_status=entry["nas_status"],
            job_id=entry["job_id"],
        )
        wb["is_external"] = bool(entry.get("is_external", False))
        wb["production_date"] = entry.get("production_date", "")
        wb["built_date"] = entry.get("built_date", "")
        wb["content_id"] = entry.get("content_id", "")
        return wb

    def get_draft(self, draft_key: str, project_root: str = "", day_str: str = "") -> dict[str, Any]:
        entry = self._resolve_entry(draft_key, project_root=project_root, day_str=day_str)
        wb = self._load_entry_full(entry)
        return {"ok": True, "draft": wb}

    def open_external_draft(self, folder_path: str) -> dict[str, Any]:
        raw = str(folder_path or "").strip().strip('"').strip("'")
        if not raw:
            raise WorkbenchError("EXTERNAL_PATH_EMPTY", "Vui lòng chọn hoặc nhập đường dẫn thư mục draft CapCut.", 400)
        d_dir = Path(raw).expanduser().resolve()
        if not self._has_valid_draft(d_dir):
            raise WorkbenchError(
                "INVALID_CAPCUT_DRAFT",
                f"Thư mục không chứa tệp draft_content.json / draft_info.json hợp lệ: {d_dir}",
                400,
            )
        d_key = _draft_key("external_manual", str(d_dir))
        title = self.store.display_name(d_dir)
        pins = [p for p in self._read_external_pins() if str(p.get("draft_key")) != d_key]
        pins.insert(0, {"draft_key": d_key, "path": str(d_dir), "title": title, "added_at": time.time()})
        self._write_external_pins(pins[:12])

        clone_idx = self._read_clone_index()
        c_meta = clone_idx.get(d_key, {})
        work_dir = Path(c_meta["working_dir"]) if c_meta.get("working_dir") and self._has_valid_draft(Path(c_meta["working_dir"])) else d_dir
        entry = {
            "draft_key": d_key,
            "source_kind": "local_capcut",
            "draft_dir": work_dir,
            "original_dir": d_dir,
            "nas_dir": "",
            "job_id": "",
            "content_id": "",
            "production_date": datetime.now(LOCAL_ZONE).date().isoformat(),
            "built_date": datetime.now(LOCAL_ZONE).date().isoformat(),
            "title": title,
            "revision": int(c_meta.get("revision", 1)),
            "nas_status": str(c_meta.get("nas_status") or "Draft ngoài (Clone an toàn)"),
            "foreign_device": False,
            "device_name": "",
            "is_external": True,
        }
        with self._lock:
            self._entry_cache[d_key] = dict(entry)
        self.invalidate_discovery_cache()
        return {"ok": True, "summary": self._entry_summary(entry), "draft": self._load_entry_full(entry)}

    def pick_external_draft_folder(self) -> dict[str, Any]:
        if os.name != "nt":
            raise WorkbenchError("PICKER_UNSUPPORTED", "Hộp thoại chọn thư mục trực tiếp chỉ hỗ trợ Windows.", 400)
        initial = str(default_capcut_drafts_dir(create=False))
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
            "$d.Description = 'Chon thu muc draft CapCut de mo trong Timeline Canvas (Clone an toan)'; "
            f"$d.SelectedPath = '{initial.replace(chr(39), chr(39) * 2)}'; "
            "$d.ShowNewFolderButton = $false; "
            "$top = New-Object System.Windows.Forms.Form; $top.TopMost = $true; "
            "if ($d.ShowDialog($top) -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.SelectedPath }"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        chosen = (proc.stdout or "").strip()
        if not chosen:
            return {"ok": True, "cancelled": True}
        return self.open_external_draft(chosen)

    def unpin_external_draft(self, draft_key: str) -> dict[str, Any]:
        dk = str(draft_key or "").strip()
        pins = [p for p in self._read_external_pins() if str(p.get("draft_key")) != dk]
        self._write_external_pins(pins)
        with self._lock:
            self._entry_cache.pop(dk, None)
            self._media_index_cache.pop(dk, None)
        self.invalidate_discovery_cache()
        return {"ok": True, "removed": dk}

    def list_transition_catalog(self, query: str = "", limit: int = 80) -> dict[str, Any]:
        q_low = str(query or "").strip().casefold()
        meta_map = transition_metadata()
        popular_ids = [
            "6724845717472416269",  # Kết hợp
            "6916426617455645186",  # Mờ
            "6724239388189921806",  # Mờ đen
            "6724227717195108867",  # Bên trái
            "6724227599616184836",  # Phải
            "6724849456891564557",  # Kéo lên
            "6724849752921346573",  # Kéo xuống
            "7637430738480139541",  # Chớp sáng
        ]
        all_items = material_catalog("transitions")
        rows: list[dict[str, Any]] = []
        seen: set[str] = set()

        def _append_item(rid: str, title: str, category: str = "", thumb: str = "", is_pro: bool = False) -> None:
            if not rid or rid in seen:
                return
            m = meta_map.get(rid)
            if m is None:
                return
            eff_name = title or m.value.name
            if q_low and q_low not in eff_name.casefold() and q_low not in rid.casefold() and q_low not in category.casefold():
                return
            seen.add(rid)
            rows.append(
                {
                    "id": rid,
                    "resource_id": rid,
                    "effect_id": str(m.value.effect_id or rid),
                    "name": eff_name,
                    "dur": round(max(0.1, min(2.0, float(m.value.default_duration or 500_000) / US_PER_SEC)), 2),
                    "is_overlap": bool(m.value.is_overlap),
                    "category": category or "CapCut",
                    "thumb": thumb,
                    "is_pro": is_pro,
                }
            )

        if not q_low:
            by_id = {str(it.resource_id): it for it in all_items}
            for pid in popular_ids:
                it = by_id.get(pid)
                _append_item(
                    pid,
                    str(it.title) if it else "",
                    category="Phổ biến",
                    thumb=str(getattr(it, "thumb_url", "") or getattr(it, "icon_url", "") or "") if it else "",
                    is_pro=bool(getattr(it, "is_vip", False) or getattr(it, "is_pro", False)) if it else False,
                )
        for it in all_items:
            _append_item(
                str(it.resource_id),
                str(it.title or ""),
                category=str(getattr(it, "category_name", "") or getattr(it, "category", "") or "CapCut"),
                thumb=str(getattr(it, "thumb_url", "") or getattr(it, "icon_url", "") or ""),
                is_pro=bool(getattr(it, "is_vip", False) or getattr(it, "is_pro", False)),
            )
            if len(rows) >= max(10, min(500, int(limit or 80))):
                break
        return {"ok": True, "total": len(meta_map), "items": rows}

    def list_audio_catalog(self, query: str = "", limit: int = 120) -> dict[str, Any]:
        from .skills.builtins.auto_sfx import bundled_sfx_catalog

        q_low = str(query or "").strip().casefold()
        rows: list[dict[str, Any]] = []
        for it in bundled_sfx_catalog():
            name = str(it.get("name") or "")
            cat = str(it.get("category") or "sfx")
            if q_low and q_low not in name.casefold() and q_low not in cat.casefold() and q_low not in str(it.get("file") or "").casefold():
                continue
            rows.append(
                {
                    "id": it["id"],
                    "sfx_id": it["id"],
                    "name": name,
                    "file": it["file"],
                    "path": it["path"],
                    "category": cat,
                    "mood": it.get("mood", "neutral"),
                    "duration": it.get("duration", 0.35),
                    "duration_us": it.get("duration_us", 350_000),
                    "volume": it.get("volume_hint", 0.55),
                    "type": "sound",
                    "role": "sfx",
                }
            )
            if len(rows) >= max(10, min(500, int(limit or 120))):
                break
        return {"ok": True, "kind": "audio", "total": len(rows), "items": rows}

    def list_workbench_catalog(self, kind: str, query: str = "", limit: int = 120) -> dict[str, Any]:
        q_low = str(query or "").strip().casefold()
        cap = max(10, min(500, int(limit or 120)))
        rows: list[dict[str, Any]] = []
        if kind == "text_effects":
            presets = [
                {"id": "7331666577588276485", "effect_id": "7331666577588276485", "resource_id": "7331666577588276485", "name": "Chữ Viền Đen Nổi Bật", "type": "text_effect"},
                {"id": "7331666553760451846", "effect_id": "7331666553760451846", "resource_id": "7331666553760451846", "name": "Bóng Hai Lớp Sang Trọng", "type": "text_effect"},
                {"id": "7275977688924295736", "effect_id": "7275977688924295736", "resource_id": "7275977688924295736", "name": "Phát Sáng Ấm Áp", "type": "bloom"},
                {"id": "7106436387146108187", "effect_id": "7106436387146108187", "resource_id": "7106436387146108187", "name": "Khung Bóng Chữ Mềm", "type": "text_shape"},
            ]
            for item in presets:
                if q_low and q_low not in item["name"].casefold() and q_low not in item["id"]:
                    continue
                rows.append(item)
        else:
            panel = "effects2" if kind == "effects" else "sticker"
            for it in material_catalog(panel):
                title = str(getattr(it, "title", "") or "")
                rid = str(getattr(it, "resource_id", "") or "")
                if not rid:
                    continue
                if q_low and q_low not in title.casefold() and q_low not in rid:
                    continue
                rows.append(
                    {
                        "id": rid,
                        "resource_id": rid,
                        "name": title or rid,
                        "category": str(getattr(it, "category_name", "") or panel),
                        "thumb": str(getattr(it, "thumb_url", "") or getattr(it, "icon_url", "") or ""),
                    }
                )
                if len(rows) >= cap:
                    break
        return {"ok": True, "kind": kind, "total": len(rows), "items": rows}

    def _resolve_entry(self, draft_key: str, project_root: str = "", day_str: str = "") -> dict[str, Any]:
        with self._lock:
            cached = self._entry_cache.get(draft_key)
        if cached and self._has_valid_draft(Path(cached["draft_dir"])):
            return dict(cached)
        for entry in self._discover_entries(project_root=project_root, day_str=day_str):
            if entry["draft_key"] == draft_key:
                return entry
        # Check clone index / external pins directly for drafts from another day still open in a tab
        clone_idx = self._read_clone_index()
        rec = clone_idx.get(draft_key)
        if rec and rec.get("working_dir") and self._has_valid_draft(Path(rec["working_dir"])):
            w_dir = Path(rec["working_dir"])
            orig_dir = Path(rec.get("original_dir") or w_dir)
            ent = {
                "draft_key": draft_key,
                "source_kind": str(rec.get("source_kind") or ("local_capcut" if draft_key.startswith("external_manual_") else "sunny_nas")),
                "draft_dir": w_dir,
                "original_dir": orig_dir,
                "nas_dir": str(rec.get("nas_dir") or ""),
                "job_id": str(rec.get("job_id") or ""),
                "content_id": str(rec.get("content_id") or ""),
                "production_date": str(rec.get("production_date") or ""),
                "built_date": str(rec.get("built_date") or ""),
                "title": str(rec.get("title") or self.store.display_name(w_dir)),
                "revision": int(rec.get("revision", 1)),
                "nas_status": str(rec.get("nas_status") or "Clone an toàn"),
                "foreign_device": False,
                "device_name": "",
                "is_external": draft_key.startswith("external_manual_"),
            }
            with self._lock:
                self._entry_cache[draft_key] = dict(ent)
            return ent
        raise WorkbenchError("DRAFT_NOT_FOUND", "Không tìm thấy bản dựng trong ngày đang chọn.", 404)

    def _ensure_safe_working_dir(self, entry: dict[str, Any]) -> Path:
        clone_idx = self._read_clone_index()
        d_key = entry["draft_key"]
        orig_dir = Path(entry["original_dir"]).resolve()
        # Always clone external drafts, cross-PC drafts, OR NAS-hosted drafts into local workbench_clones before editing!
        needs_clone = (
            entry["source_kind"] == "local_capcut"
            or str(orig_dir).startswith("\\\\")
            or bool(entry.get("origin_foreign_device"))
        )
        if needs_clone:
            existing = clone_idx.get(d_key, {}).get("working_dir", "")
            if existing and self._has_valid_draft(Path(existing)):
                return Path(existing).resolve()
            dest = (self.clones_root / d_key).resolve()
            if not dest.is_dir():
                self.store.clone(orig_dir, dest, entry["title"], exclude_locks=True)
            clone_idx[d_key] = {
                "working_dir": str(dest),
                "original_dir": str(orig_dir),
                "source_kind": entry["source_kind"],
                "nas_dir": str(entry.get("nas_dir") or ""),
                "job_id": str(entry.get("job_id") or ""),
                "content_id": str(entry.get("content_id") or ""),
                "title": entry["title"],
                "revision": int(entry.get("revision", 1)),
                "nas_status": "Draft ngoài (Clone an toàn)" if entry.get("is_external") else f"Clone an toàn · Rev #{entry.get('revision', 1)}",
                "updated_at": time.time(),
            }
            self._write_clone_index(clone_idx)
            with self._lock:
                if d_key in self._entry_cache:
                    self._entry_cache[d_key]["draft_dir"] = dest
            return dest
        return Path(entry["draft_dir"]).resolve()

    def _cached_material_index(self, draft_key: str, d_dir: Path) -> dict[str, tuple[str, dict[str, Any]]]:
        content_path = self.store.resolve_content_path(d_dir)
        mtime_ns = content_path.stat().st_mtime_ns
        with self._lock:
            hit = self._media_index_cache.get(draft_key)
            if hit and hit[0] == str(content_path) and hit[1] == mtime_ns:
                return hit[2]
        _, native = self.store.load(d_dir)
        mat_idx = _material_index(native)
        with self._lock:
            self._media_index_cache[draft_key] = (str(content_path), mtime_ns, mat_idx)
        return mat_idx

    def _get_or_build_proxy(self, src_path: Path) -> Path:
        """Build lightweight 540p faststart MP4 proxy for large/MOV files so Chromium seeks smoothly at 60 FPS."""
        try:
            st = src_path.stat()
            ext = src_path.suffix.casefold()
            # Small H.264 MP4 (<12 MB) streams fast directly; proxy large >12MB or QuickTime .MOV files
            if ext == ".mp4" and st.st_size < 12 * 1024 * 1024:
                return src_path
            if ext not in {".mp4", ".mov", ".mkv", ".m4v", ".avi"}:
                return src_path
            key = hashlib.sha1(f"{src_path}|{st.st_size}|{st.st_mtime_ns}".encode("utf-8")).hexdigest()[:20]
            proxy_path = self.proxy_root / f"px_{key}.mp4"
            if proxy_path.is_file() and proxy_path.stat().st_size > 1024:
                return proxy_path
            ffmpeg_bin = shutil.which("ffmpeg")
            if not ffmpeg_bin:
                return src_path
            tmp_path = self.proxy_root / f".px_{key}_{uuid4().hex[:6]}.mp4"
            cmd = [
                ffmpeg_bin,
                "-y",
                "-v",
                "error",
                "-i",
                str(src_path),
                "-vf",
                "scale='min(540,iw)':-2",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-crf",
                "26",
                "-pix_fmt",
                "yuv420p",
                "-g",
                "30",
                "-c:a",
                "aac",
                "-b:a",
                "96k",
                "-movflags",
                "+faststart",
                str(tmp_path),
            ]
            res = subprocess.run(
                cmd,
                capture_output=True,
                timeout=25,
                check=False,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            if res.returncode == 0 and tmp_path.is_file() and tmp_path.stat().st_size > 1024:
                tmp_path.replace(proxy_path)
                return proxy_path
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        return src_path

    def _allowed_media_roots(self, entry: dict[str, Any], d_dir: Path) -> list[Path]:
        candidates: list[Path] = [d_dir, self.clones_root, self.proxy_root]
        for raw_dir in (
            entry.get("original_dir"),
            entry.get("nas_dir"),
            entry.get("project_root"),
            getattr(self.studio, "default_project_root", ""),
            os.environ.get("SUNNY_PROJECT_ROOT", ""),
            os.environ.get("SUNNY_SFX_DIR", ""),
            os.environ.get("SUNNY_MUSIC_DIR", ""),
            os.environ.get("CAPCUT_DRAFTS_DIR", ""),
        ):
            text = str(raw_dir or "").strip()
            if text:
                candidates.append(Path(text))

        # Infer Project T root if draft resides under 03_BÀN_GIAO / 04_XUẤT / 01_NGUỒN_HÀNG
        for anchor in (d_dir, entry.get("original_dir"), entry.get("nas_dir")):
            text = str(anchor or "").strip()
            if not text:
                continue
            try:
                cur = Path(text).resolve()
                for parent in (cur, *cur.parents):
                    if parent.name.casefold() in {"03_bàn_giao", "03_ban_giao", "04_xuất", "04_xuat"} and parent.parent != parent:
                        candidates.append(parent.parent)
            except (OSError, ValueError):
                continue

        for loc in getattr(self.studio, "source_locations", ()) or ():
            if isinstance(loc, (str, Path)) and str(loc).strip():
                candidates.append(Path(str(loc).strip()))
            elif isinstance(loc, dict) and str(loc.get("path") or "").strip():
                candidates.append(Path(str(loc["path"]).strip()))

        try:
            candidates.append(default_capcut_drafts_dir())
        except Exception:
            pass
        try:
            candidates.append(default_capcut_local_appdata())
        except Exception:
            pass

        repo_root = Path(__file__).resolve().parents[2]
        candidates.extend(
            [
                repo_root / "assets",
                repo_root / "data" / "sfx",
                repo_root / "data" / "music",
                Path(self.studio.store_root) / "assets",
                Path(self.studio.store_root) / "sfx",
                Path(self.studio.store_root) / "music",
                Path(self.studio.store_root) / "media",
            ]
        )

        roots: list[Path] = []
        seen: set[str] = set()
        for cand in candidates:
            try:
                res = cand.resolve()
                key = os.path.normcase(str(res))
                if key not in seen:
                    seen.add(key)
                    roots.append(res)
            except (OSError, ValueError):
                continue
        return roots

    def resolve_media_file(self, draft_key: str, material_id: str, *, use_proxy: bool = False) -> tuple[Path, str]:
        entry = self._resolve_entry(draft_key)
        d_dir = Path(entry["draft_dir"]).resolve()
        mat_idx = self._cached_material_index(draft_key, d_dir)
        item = mat_idx.get(material_id)
        if not item:
            raise WorkbenchError("MEDIA_NOT_FOUND", "Không tìm thấy media trong bản dựng.", 404)
        raw_path = str(item[1].get("path") or "")
        if not raw_path:
            raise WorkbenchError("MEDIA_MISSING", "Media chưa có đường dẫn cục bộ.", 404)
        norm_raw = raw_path.strip().replace("\\", "/")
        resolved = _resolve_draft_media_path(raw_path, d_dir)
        if norm_raw.startswith(DRAFTPATH_PLACEHOLDER) and not str(resolved):
            raise WorkbenchError("MEDIA_FORBIDDEN", "Đường dẫn media vượt ngoài phạm vi bản dựng.", 403)
        if not str(resolved):
            raise WorkbenchError("MEDIA_OFFLINE", "Tệp media gốc không còn trên ổ đĩa.", 404)
        try:
            resolved_real = resolved.resolve()
        except (OSError, ValueError) as exc:
            raise WorkbenchError("MEDIA_FORBIDDEN", "Đường dẫn media không hợp lệ.", 403) from exc

        ext = resolved_real.suffix.casefold()
        if ext not in _WORKBENCH_MEDIA_EXTENSIONS:
            raise WorkbenchError("MEDIA_FORBIDDEN", "Định dạng tệp media không được phép.", 403)

        allowed_roots = self._allowed_media_roots(entry, d_dir)
        is_allowed = any(resolved_real.is_relative_to(root) for root in allowed_roots)
        if not is_allowed:
            sources = getattr(self.studio, "sources", None)
            if sources is not None:
                want_norm = os.path.normcase(str(resolved_real))
                with sources.local_sources_lock:
                    is_allowed = any(
                        os.path.normcase(os.path.normpath(str(rec.get("path") or ""))) == want_norm
                        for rec in (sources.local_sources or {}).values()
                    )
        if not is_allowed:
            raise WorkbenchError("MEDIA_FORBIDDEN", "Tệp media nằm ngoài thư mục được phép.", 403)

        if not resolved_real.is_file():
            raise WorkbenchError("MEDIA_OFFLINE", "Tệp media gốc không còn trên ổ đĩa.", 404)

        final_path = resolved_real
        if use_proxy and item[0] == "videos" and str(item[1].get("type") or "").casefold() != "photo":
            proxied = self._get_or_build_proxy(resolved_real)
            try:
                proxied_real = proxied.resolve()
                if proxied_real.suffix.casefold() in _WORKBENCH_MEDIA_EXTENSIONS and any(
                    proxied_real.is_relative_to(root) for root in allowed_roots
                ):
                    final_path = proxied_real
            except (OSError, ValueError):
                final_path = resolved_real

        ctype = _WORKBENCH_MEDIA_CONTENT_TYPES.get(final_path.suffix.casefold(), "application/octet-stream")
        return final_path, ctype

    def _populate_video_swap_paths(self, wb_draft: dict[str, Any], entry: dict[str, Any]) -> None:
        """Resolve real NAS or local PC file paths when a swapped video segment carries only sha256."""
        tracks = wb_draft.get("tracks") or []
        needed: list[tuple[dict[str, Any], str]] = []
        for trk in tracks:
            if not isinstance(trk, dict) or trk.get("type") != "video":
                continue
            for seg in trk.get("segments") or []:
                if not isinstance(seg, dict):
                    continue
                if str(seg.get("path") or seg.get("source_path") or "").strip():
                    continue
                sha = str(seg.get("source_hash") or seg.get("origin_hash") or "").strip().lower()
                if len(sha) == 64 and all(ch in "0123456789abcdef" for ch in sha):
                    needed.append((seg, sha))
        if not needed:
            return
        sources = getattr(self.studio, "sources", None)
        catalog = None
        proj_root = str(wb_draft.get("project_root") or entry.get("project_root") or getattr(self.studio, "default_project_root", "") or "").strip()
        if proj_root:
            try:
                from .project import ProjectT
                from .source_catalog import SourceCatalog

                catalog = SourceCatalog(ProjectT(proj_root), self.studio.store_root)
            except Exception:
                catalog = None
        for seg, sha in needed:
            if sources is not None:
                local_ent = sources._local_source_entry(sha)
                if local_ent and local_ent.get("resolved_path"):
                    seg["path"] = str(local_ent["resolved_path"])
                    continue
            if catalog is not None:
                asset = catalog.preview_asset(sha, snapshot_only=self.studio.mode == "editor-local")
                if asset and asset.get("path"):
                    seg["path"] = str(asset["path"])

    def save_draft(self, draft_key: str, wb_draft: dict[str, Any], *, reason: str = "Workbench edit") -> dict[str, Any]:
        if not isinstance(wb_draft, dict):
            raise WorkbenchError("INVALID_DRAFT", "Dữ liệu bản dựng không hợp lệ.", 400)
        _validate_workbench_draft_payload(wb_draft)
        entry = self._resolve_entry(draft_key)
        work_dir = self._ensure_safe_working_dir(entry)
        self._populate_video_swap_paths(wb_draft, entry)
        _, native = self.store.load(work_dir)
        patched = workbench_to_capcut(native, wb_draft)
        synced_paths = self.store.synchronize_after_edit(work_dir, patched, display_name=wb_draft.get("title") or entry["title"])

        with self._lock:
            self._media_index_cache.pop(draft_key, None)

        clone_idx = self._read_clone_index()
        rec = clone_idx.get(
            draft_key,
            {
                "working_dir": str(work_dir),
                "original_dir": str(entry["original_dir"]),
                "source_kind": entry["source_kind"],
                "nas_dir": str(entry.get("nas_dir") or ""),
                "job_id": str(entry.get("job_id") or ""),
                "title": entry["title"],
                "revision": entry["revision"],
            },
        )
        rec["revision"] = int(rec.get("revision", 1)) + 1
        rec["nas_status"] = (
            f"Đã lưu Clone ngoài (Rev #{rec['revision']})"
            if entry["source_kind"] == "local_capcut"
            else f"Chưa gửi NAS (Rev #{rec['revision']})"
        )
        rec["last_reason"] = reason
        rec["updated_at"] = time.time()
        clone_idx[draft_key] = rec
        self._write_clone_index(clone_idx)
        with self._lock:
            self._entry_cache.pop(draft_key, None)
        self.invalidate_discovery_cache()

        lint_res = lint_workbench_draft(work_dir, patched, wb_draft)
        return {
            "ok": True,
            "draft_key": draft_key,
            "working_dir": str(work_dir),
            "revision": rec["revision"],
            "nas_status": rec["nas_status"],
            "synced_files": [str(p) for p in synced_paths],
            "lint": lint_res,
        }

    def run_action(self, payload: dict[str, Any]) -> dict[str, Any]:
        action = str(payload.get("action") or "").strip()
        draft_key = str(payload.get("draft_key") or "").strip()
        wb_draft = payload.get("draft")
        if not isinstance(wb_draft, dict):
            raise WorkbenchError("INVALID_DRAFT", "Thiếu dữ liệu bản dựng để xử lý.", 400)
        if action in {"speed_sync", "auto_remix", "auto_ducking", "scene_detect", "lint", "groq_transcript", "handoff_nas"}:
            _validate_workbench_draft_payload(wb_draft)

        entry = None
        work_dir = None
        native = None
        if draft_key:
            try:
                entry = self._resolve_entry(draft_key)
                work_dir = Path(entry["draft_dir"]).resolve()
                _, native = self.store.load(work_dir)
            except (WorkbenchError, OSError, ValueError):
                pass

        if action == "speed_sync":
            raw_speed = payload.get("speed", 1.0)
            if isinstance(raw_speed, bool):
                raise WorkbenchError("INVALID_SPEED", "Tốc độ speed không hợp lệ.", 400)
            try:
                speed_val = float(raw_speed)
            except (TypeError, ValueError) as exc:
                raise WorkbenchError("INVALID_SPEED", "Tốc độ speed không phải số hợp lệ.", 400) from exc
            if not math.isfinite(speed_val):
                raise WorkbenchError("INVALID_SPEED", "Tốc độ speed không hữu hạn.", 400)
            res = elastic_speed_sync(
                wb_draft,
                str(payload.get("track_id") or ""),
                str(payload.get("seg_id") or ""),
                speed_val,
                broll_policy=str(payload.get("broll_policy") or "fit_1x"),
                sync_enabled=bool(payload.get("sync_enabled", True)),
            )
            return {"ok": True, **res}

        if action == "auto_remix":
            return {"ok": True, **auto_remix_music(wb_draft)}

        if action == "auto_ducking":
            return {"ok": True, **smart_auto_ducking(wb_draft)}

        if action == "scene_detect":
            res = detect_scene_cuts(
                work_dir,
                native,
                wb_draft,
                seg_id=str(payload.get("seg_id") or "") or None,
                mode=str(payload.get("mode") or "markers"),
            )
            return {"ok": True, **res}

        if action == "lint":
            return lint_workbench_draft(work_dir, native, wb_draft)

        if action == "groq_transcript":
            return self._run_groq_transcript(work_dir, native, wb_draft)

        if action == "open_capcut":
            exe = find_capcut_executable()
            if not exe:
                raise WorkbenchError("CAPCUT_MISSING", "Không tìm thấy CapCut.exe trên PC này.", 404)
            target_dir = work_dir or Path(str(wb_draft.get("draft_dir") or ""))
            if target_dir.is_dir() and (target_dir / "draft_lock").exists():
                raise WorkbenchError("DRAFT_LOCKED", "Bản dựng đang mở trong CapCut Desktop.", 409)
            subprocess.Popen(
                [str(exe)],
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            return {"ok": True, "message": "Đã mở CapCut Desktop (kiểm tra khóa draft_lock an toàn)."}

        if action == "handoff_nas":
            if not entry:
                raise WorkbenchError("DRAFT_NOT_FOUND", "Không tìm thấy bản dựng cần gửi NAS.", 404)
            save_res = self.save_draft(draft_key, wb_draft, reason="Multi-round NAS handoff")
            if entry["source_kind"] == "sunny_nas" and entry.get("job_id") and hasattr(self.studio.jobs, "sync_pc_to_nas"):
                try:
                    expected_rev = None
                    try:
                        job_obj = self.studio.jobs.get(entry["job_id"])
                        ver = getattr(job_obj, "verification", {}) or {}
                        expected_rev = (
                            str(ver.get("local_base_nas_revision") or ver.get("nas_revision") or "").strip() or None
                        )
                    except Exception:
                        expected_rev = None
                    self.studio.jobs.sync_pc_to_nas(entry["job_id"], expected_revision=expected_rev)
                except Exception as exc:
                    raise WorkbenchError("NAS_SYNC_FAILED", f"Chưa đồng bộ được lên NAS: {exc}", 409) from exc
            elif entry["source_kind"] == "sunny_nas" and entry.get("nas_dir") and not entry.get("foreign_device") and not entry.get("origin_foreign_device"):
                try:
                    from .capcut_env import sync_local_pc_draft_to_nas

                    sync_local_pc_draft_to_nas(Path(save_res["working_dir"]), Path(entry["nas_dir"]), expected_revision=None)
                except Exception as exc:
                    raise WorkbenchError("NAS_SYNC_FAILED", f"Chưa đồng bộ được lên NAS: {exc}", 409) from exc
            clone_idx = self._read_clone_index()
            if draft_key in clone_idx:
                clone_idx[draft_key]["nas_status"] = (
                    f"Đã lưu Clone ngoài (Rev #{save_res['revision']})"
                    if entry["source_kind"] == "local_capcut"
                    else f"NAS · Rev #{save_res['revision']}"
                )
                self._write_clone_index(clone_idx)
                save_res["nas_status"] = clone_idx[draft_key]["nas_status"]
            with self._lock:
                self._entry_cache.pop(draft_key, None)
            self.invalidate_discovery_cache()
            return save_res

        raise WorkbenchError("UNKNOWN_ACTION", f"Chưa hỗ trợ thao tác workbench: {action}", 400)

    def _run_groq_transcript(
        self, work_dir: Path | None, native: dict[str, Any] | None, wb_draft: dict[str, Any]
    ) -> dict[str, Any]:
        # T1: Groq Whisper API (whisper-large-v3 + ProviderCache) for stutter deletion (NO duplicate silence trim)
        if work_dir and native and environment_key("GROQ_API_KEY"):
            mat_idx = _material_index(native)
            voice_path: Path | None = None
            for trk in wb_draft.get("tracks") or []:
                if trk.get("type") == "audio":
                    for s in trk.get("segments") or []:
                        if s.get("role") == "voice" and s.get("material_id"):
                            ent = mat_idx.get(str(s["material_id"]))
                            if ent:
                                p = _resolve_draft_media_path(str(ent[1].get("path") or ""), work_dir)
                                if p and p.is_file():
                                    voice_path = p
                                    break
                if voice_path:
                    break
            if voice_path:
                try:
                    asset = probe_media(voice_path)
                    cache_dir = Path(self.studio.store_root).resolve() / "provider_cache"
                    tmp_chunks_dir = cache_dir / "workbench_chunks" / asset.sha256[:16]
                    tmp_chunks_dir.mkdir(parents=True, exist_ok=True)
                    chunks = prepare_audio(asset, tmp_chunks_dir)
                    providers = AudioProviders(ProviderCache(cache_dir))
                    transcript = providers.transcribe(asset, chunks, approved=True)
                    return {
                        "ok": True,
                        "engine": "groq/whisper-large-v3",
                        "text": transcript.text,
                        "words": [
                            {"start": us_to_sec(w.start_us), "end": us_to_sec(w.end_us), "word": w.text}
                            for w in transcript.words
                        ],
                    }
                except (ProviderError, OSError, ValueError) as exc:
                    return {
                        "ok": True,
                        "engine": "subtitle_fallback",
                        "warning": f"Groq API chưa chạy được trực tiếp ({exc}); hiển thị lời thoại từ track Phụ đề.",
                        "words": [],
                    }
        # Clean fallback using existing subtitle track segments
        subs = [
            {"id": s["id"], "start": s["start"], "end": s["end"], "text": s.get("text", "")}
            for t in wb_draft.get("tracks") or []
            if t.get("type") == "text"
            for s in t.get("segments") or []
        ]
        return {
            "ok": True,
            "engine": "groq/whisper-large-v3 (cached subtitles)",
            "segments": subs,
        }


def save_content_production_mode(project_root: str, content_id: str, production_mode: str) -> dict[str, Any]:
    """Persist production_mode sidecar on Project T without ever changing script_hash."""
    if production_mode not in {"talking_head_broll", "audio_full_broll"}:
        raise WorkbenchError("INVALID_MODE", "Chọn đúng chế độ talking_head_broll hoặc audio_full_broll.", 400)
    proj = ProjectT(project_root)
    packet = proj.content(content_id)
    sidecar = proj.root / "02_DANH_MỤC" / "production_modes.json"
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, str] = {}
    if sidecar.is_file():
        try:
            raw = json.loads(sidecar.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict):
                data = {str(k): str(v) for k, v in raw.items()}
        except (OSError, ValueError):
            data = {}
    data[content_id] = production_mode
    atomic_json(sidecar, data)
    invalidate_project_smb_cache(proj.root, scopes={"production_modes"})
    return {
        "ok": True,
        "content_id": content_id,
        "production_mode": production_mode,
        "script_hash": packet.get("script_hash", ""),
    }


def load_content_production_modes(project_root: str) -> dict[str, str]:
    try:
        proj = ProjectT(project_root)
        cache_key = (_norm_project_key(proj.root), "production_modes")
        cached = _smb_cache_get(cache_key)
        if cached is not _CACHE_MISS:
            return cached
        sidecar = proj.root / "02_DANH_MỤC" / "production_modes.json"
        if not sidecar.is_file():
            return _smb_cache_set(cache_key, {})
        raw = json.loads(sidecar.read_text(encoding="utf-8-sig"))
        res = {str(k): str(v) for k, v in raw.items()} if isinstance(raw, dict) else {}
        return _smb_cache_set(cache_key, res)
    except (OSError, ValueError):
        return {}
