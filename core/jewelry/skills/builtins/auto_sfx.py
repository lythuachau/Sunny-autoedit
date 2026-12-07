"""Built-in Skill: auto_sfx — Smart SFX placement aligned to captions, beats, and cuts."""

from __future__ import annotations

import copy
import json
import math
import os
import shutil
import wave
from pathlib import Path
from typing import Any
from uuid import uuid4

MANIFEST: dict[str, Any] = {
    "id": "auto_sfx",
    "name": "Tự Động Chèn SFX Khớp Nhịp",
    "version": "1.0.0",
    "description": "Phân tích mốc phụ đề, nhịp cắt B-roll và điểm nhấn để đặt SFX WAV thực khớp <= 500ms.",
    "hooks": ["plan_shots", "apply_draft", "workbench_action"],
    "entrypoint": "core/jewelry/skills/builtins/auto_sfx.py:run_skill",
    "requires_ai": False,
    "params_schema": {
        "type": "object",
        "properties": {
            "volume": {"type": "number", "default": 0.55, "minimum": 0.05, "maximum": 1.0},
            "min_gap_ms": {"type": "integer", "default": 1500, "minimum": 400, "maximum": 10000},
            "max_cues": {"type": "integer", "default": 6, "minimum": 1, "maximum": 24},
        },
    },
}

_SFX_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "sfx"


def _probe_wav_duration_us(wav_path: Path) -> int:
    try:
        with wave.open(str(wav_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if frames > 0 and rate > 0:
                return int(round(frames * 1_000_000 / rate))
    except (OSError, wave.Error):
        pass
    return 350_000


def bundled_sfx_catalog() -> list[dict[str, Any]]:
    """Return verified real SFX audio files from bundled data/sfx + optional user SFX root."""
    items: list[dict[str, Any]] = []
    manifest_path = _SFX_DATA_DIR / "manifest.json"
    if manifest_path.is_file():
        try:
            raw = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
            for row in raw.get("items") or []:
                if not isinstance(row, dict):
                    continue
                fpath = (_SFX_DATA_DIR / str(row.get("file") or "")).resolve()
                if not fpath.is_file() or fpath.stat().st_size <= 0:
                    continue
                dur_us = int(row.get("duration_ms", 0) or 0) * 1000 or _probe_wav_duration_us(fpath)
                items.append(
                    {
                        "id": str(row.get("id") or fpath.stem),
                        "name": str(row.get("name") or fpath.stem),
                        "file": fpath.name,
                        "path": str(fpath),
                        "category": str(row.get("category") or "sfx"),
                        "mood": str(row.get("mood") or "neutral"),
                        "duration_us": dur_us,
                        "duration": round(dur_us / 1_000_000, 3),
                        "volume_hint": float(row.get("volume_hint", 0.55) or 0.55),
                        "type": "sound",
                    }
                )
        except (OSError, ValueError, TypeError):
            pass

    for env_key in ("DRAFT_AI_CUSTOM_SFX_ROOT", "SUNNY_SFX_ROOT"):
        root_txt = os.environ.get(env_key, "").strip()
        if not root_txt:
            continue
        root = Path(root_txt)
        if not root.is_dir():
            continue
        for cand in sorted(root.rglob("*.wav"))[:20]:
            if not cand.is_file() or cand.stat().st_size <= 0:
                continue
            dur_us = _probe_wav_duration_us(cand)
            items.append(
                {
                    "id": f"custom_{cand.stem}",
                    "name": cand.stem,
                    "file": cand.name,
                    "path": str(cand.resolve()),
                    "category": "custom",
                    "mood": "custom",
                    "duration_us": dur_us,
                    "duration": round(dur_us / 1_000_000, 3),
                    "volume_hint": 0.55,
                    "type": "sound",
                }
            )
    return items


def _safe_int_us(val: Any, *, scale_seconds: bool = False) -> int | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        fval = float(val)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(fval):
        return None
    if scale_seconds:
        scaled = fval * 1_000_000
        if not math.isfinite(scaled):
            return None
        try:
            return round(scaled)
        except (OverflowError, ValueError):
            return None
    try:
        return int(fval)
    except (OverflowError, ValueError):
        return None


def _collect_cue_timestamps_us(
    context: dict[str, Any],
    plan: dict[str, Any],
    draft: dict[str, Any] | None,
) -> tuple[list[tuple[int, str]], int]:
    """Return sorted [(timestamp_us, kind)] and total timeline duration_us."""
    duration_us = (
        _safe_int_us(
            (draft or {}).get("duration")
            or plan.get("duration_us")
            or context.get("duration_us")
            or 0
        )
        or 0
    )
    cues: list[tuple[int, str]] = []

    if isinstance(draft, dict):
        raw_tracks = draft.get("tracks")
        for trk in raw_tracks if isinstance(raw_tracks, list) else []:
            if not isinstance(trk, dict):
                continue
            ttype = str(trk.get("type") or "")
            raw_segs = trk.get("segments")
            segs = raw_segs if isinstance(raw_segs, list) else []
            for idx, seg in enumerate(segs):
                if not isinstance(seg, dict):
                    continue
                if not isinstance(seg.get("extra_material_refs"), list):
                    seg["extra_material_refs"] = []
                tgt = seg.get("target_timerange")
                tgt_dict = tgt if isinstance(tgt, dict) else {}
                st = _safe_int_us(tgt_dict.get("start", 0) or 0) or 0
                dur = _safe_int_us(tgt_dict.get("duration", 0) or 0) or 0
                duration_us = max(duration_us, st + dur)
                if ttype == "text":
                    cues.append((max(0, st), "caption"))
                elif ttype == "video" and trk.get("name") != "Logo":
                    if idx > 0 or st > 0:
                        cues.append((max(0, st), "transition"))

    raw_beats = plan.get("beats") if isinstance(plan.get("beats"), list) else context.get("beats")
    for beat in raw_beats if isinstance(raw_beats, list) else []:
        if isinstance(beat, (int, float)) and not isinstance(beat, bool):
            fbeat = float(beat)
            if not math.isfinite(fbeat):
                continue
            val = int(fbeat) if fbeat > 1000 else round(fbeat * 1_000_000)
            cues.append((max(0, val), "highlight"))
        elif isinstance(beat, dict):
            st_us = _safe_int_us(beat.get("start_us"))
            if st_us is None:
                st_us = _safe_int_us(beat.get("time", 0) or 0, scale_seconds=True)
            if st_us is not None:
                cues.append((max(0, st_us), "highlight"))

    raw_caps = plan.get("captions") if isinstance(plan.get("captions"), list) else context.get("captions")
    for cap in raw_caps if isinstance(raw_caps, list) else []:
        if isinstance(cap, dict):
            st_us = _safe_int_us(cap.get("start_us"))
            if st_us is None:
                st_us = _safe_int_us(cap.get("start", 0) or 0, scale_seconds=True)
            dur_us = _safe_int_us(cap.get("duration_us"))
            if dur_us is None:
                dur_us = _safe_int_us(cap.get("duration", 0) or 0, scale_seconds=True)
            if st_us is None:
                continue
            duration_us = max(duration_us, st_us + max(0, dur_us or 0))
            cues.append((max(0, st_us), "caption"))

    raw_shots = plan.get("shots") if isinstance(plan.get("shots"), list) else context.get("shots")
    for shot in raw_shots if isinstance(raw_shots, list) else []:
        if isinstance(shot, dict):
            st_us = _safe_int_us(shot.get("target_start_us"))
            if st_us is None:
                st_us = _safe_int_us(shot.get("start", 0) or 0, scale_seconds=True)
            dur_us = _safe_int_us(shot.get("duration_us"))
            if dur_us is None:
                dur_us = _safe_int_us(shot.get("duration", 0) or 0, scale_seconds=True)
            if st_us is None:
                continue
            duration_us = max(duration_us, st_us + max(0, dur_us or 0))
            if st_us > 0:
                cues.append((st_us, "transition"))

    if not cues and duration_us > 0:
        cues.append((0, "intro"))
    cues.sort(key=lambda item: item[0])
    return cues, duration_us


def _select_sfx_events(
    cues: list[tuple[int, str]],
    duration_us: int,
    catalog: list[dict[str, Any]],
    *,
    volume: float,
    min_gap_us: int,
    max_cues: int,
) -> list[dict[str, Any]]:
    if duration_us <= 0 or not cues or not catalog:
        return []
    by_cat: dict[str, dict[str, Any]] = {}
    for item in catalog:
        by_cat.setdefault(item["category"], item)
    fallback_item = catalog[0]

    events: list[dict[str, Any]] = []
    last_end_us = -min_gap_us
    for cue_us, kind in cues:
        if len(events) >= max_cues:
            break
        if cue_us >= duration_us:
            continue
        sfx_item = by_cat.get(kind) or by_cat.get("highlight") or fallback_item
        raw_dur = int(sfx_item.get("duration_us") or 300_000)
        if cue_us < last_end_us + min_gap_us and events:
            continue
        start_us = max(0, min(cue_us, max(0, duration_us - min(raw_dur, duration_us))))
        if abs(start_us - cue_us) > 500_000:
            continue
        usable_dur = min(raw_dur, max(100_000, duration_us - start_us))
        if start_us + usable_dur > duration_us:
            usable_dur = max(0, duration_us - start_us)
        if usable_dur < 80_000:
            continue
        events.append(
            {
                "id": uuid4().hex,
                "sfx_id": sfx_item["id"],
                "name": sfx_item["name"],
                "file": sfx_item["file"],
                "source_path": sfx_item["path"],
                "category": kind,
                "cue_us": cue_us,
                "start_us": start_us,
                "duration_us": usable_dur,
                "source_duration_us": raw_dur,
                "volume": round(max(0.05, min(1.0, float(volume))), 3),
            }
        )
        last_end_us = start_us + usable_dur
    return events


def _inject_sfx_into_native_draft(
    draft: dict[str, Any],
    events: list[dict[str, Any]],
    *,
    assets_dir: Path | None = None,
) -> dict[str, Any]:
    if not events:
        return draft
    out = copy.deepcopy(draft)
    tracks = out.get("tracks")
    if not isinstance(tracks, list):
        tracks = []
        out["tracks"] = tracks
    materials = out.get("materials")
    if not isinstance(materials, dict):
        materials = {}
        out["materials"] = materials
    audios = materials.get("audios")
    if not isinstance(audios, list):
        audios = []
        materials["audios"] = audios
    audio_by_id = {m.get("id"): m for m in audios if isinstance(m, dict) and m.get("id")}

    # If a valid non-empty SFX track already exists, leave it intact
    for trk in tracks:
        if not isinstance(trk, dict):
            continue
        segs = trk.get("segments")
        if trk.get("type") == "audio" and isinstance(segs, list) and segs:
            is_sfx_name = "sfx" in str(trk.get("name") or "").casefold()
            has_sound = any(
                isinstance(s, dict)
                and (audio_by_id.get(s.get("material_id")) or {}).get("type") == "sound"
                for s in segs
            )
            if is_sfx_name or has_sound:
                return out

    sfx_assets_dir = (assets_dir / "sfx") if assets_dir is not None else None
    if sfx_assets_dir is not None:
        sfx_assets_dir.mkdir(parents=True, exist_ok=True)

    staged_mats: dict[str, str] = {}
    sfx_segments: list[dict[str, Any]] = []
    for ev in events:
        src = Path(ev["source_path"])
        if not src.is_file() or src.stat().st_size <= 0:
            continue
        if sfx_assets_dir is not None:
            dst = sfx_assets_dir / src.name
            if not dst.is_file():
                shutil.copy2(src, dst)
            final_path = str(dst)
        else:
            final_path = str(src)

        mat_id = staged_mats.get(final_path)
        if not mat_id:
            mat_id = uuid4().hex.upper()
            audios.append(
                {
                    "app_id": 0,
                    "category_id": "sound_effects",
                    "category_name": "Hiệu ứng âm thanh",
                    "check_flag": 1,
                    "duration": int(ev["source_duration_us"]),
                    "effect_id": "",
                    "formula_id": "",
                    "id": mat_id,
                    "local_material_id": "",
                    "music_id": "",
                    "name": src.name,
                    "path": final_path,
                    "resource_id": "",
                    "source_platform": 0,
                    "type": "sound",
                    "wave_points": [],
                }
            )
            staged_mats[final_path] = mat_id

        sfx_segments.append(
            {
                "enable_adjust": False,
                "enable_color_correct_adjust": False,
                "enable_hsl": False,
                "enable_lut": False,
                "enable_smart_color_adjust": False,
                "extra_material_refs": [],
                "group_id": "",
                "id": uuid4().hex.upper(),
                "intensifies_audio": False,
                "is_tone_modify": False,
                "material_id": mat_id,
                "render_index": 0,
                "source_timerange": {
                    "start": 0,
                    "duration": int(ev["duration_us"]),
                },
                "speed": 1.0,
                "target_timerange": {
                    "start": int(ev["start_us"]),
                    "duration": int(ev["duration_us"]),
                },
                "track_render_index": 0,
                "visible": True,
                "volume": float(ev["volume"]),
            }
        )

    if sfx_segments:
        empty_sfx_tracks = [
            trk
            for trk in tracks
            if isinstance(trk, dict)
            and trk.get("type") == "audio"
            and str(trk.get("name") or "").strip().casefold() == "sfx"
            and not (trk.get("segments") or [])
        ]
        if empty_sfx_tracks:
            primary_trk = empty_sfx_tracks[0]
            primary_trk["name"] = "SFX"
            primary_trk["segments"] = sfx_segments
            for extra_trk in empty_sfx_tracks[1:]:
                tracks.remove(extra_trk)
        else:
            tracks.append(
                {
                    "attribute": 0,
                    "flag": 0,
                    "id": uuid4().hex.upper(),
                    "is_default_name": False,
                    "name": "SFX",
                    "segments": sfx_segments,
                    "type": "audio",
                }
            )
    return out


def run_skill(context: dict[str, Any], params: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = dict(params or {})
    plan = dict(context.get("plan") or {}) if isinstance(context.get("plan"), dict) else {}
    draft = context.get("draft") if isinstance(context.get("draft"), dict) else None
    assets_raw = context.get("assets_dir")
    assets_dir = Path(assets_raw) if assets_raw else None

    raw_vol = cfg.get("volume")
    if raw_vol is None or raw_vol == "":
        volume = 0.55
    elif isinstance(raw_vol, bool):
        return {"ok": False, "skill_id": "auto_sfx", "error": "Tham số volume phải là số hợp lệ."}
    else:
        try:
            volume = float(raw_vol)
        except (TypeError, ValueError, OverflowError):
            return {"ok": False, "skill_id": "auto_sfx", "error": f"Tham số volume không hợp lệ: {raw_vol!r}."}
        if not math.isfinite(volume):
            return {"ok": False, "skill_id": "auto_sfx", "error": "Tham số volume không hợp lệ."}

    raw_gap = cfg.get("min_gap_ms")
    if raw_gap is None or raw_gap == "":
        gap_ms = 1500
    elif isinstance(raw_gap, bool) or (
        isinstance(raw_gap, float) and not math.isfinite(raw_gap)
    ):
        return {"ok": False, "skill_id": "auto_sfx", "error": "Tham số min_gap_ms phải là số nguyên hợp lệ."}
    else:
        try:
            gap_ms = int(raw_gap)
        except (TypeError, ValueError, OverflowError):
            return {"ok": False, "skill_id": "auto_sfx", "error": f"Tham số min_gap_ms không hợp lệ: {raw_gap!r}."}
    min_gap_us = max(400_000, gap_ms * 1000)

    raw_cues = cfg.get("max_cues")
    if raw_cues is None or raw_cues == "":
        cues_lim = 6
    elif isinstance(raw_cues, bool) or (
        isinstance(raw_cues, float) and not math.isfinite(raw_cues)
    ):
        return {"ok": False, "skill_id": "auto_sfx", "error": "Tham số max_cues phải là số nguyên hợp lệ."}
    else:
        try:
            cues_lim = int(raw_cues)
        except (TypeError, ValueError, OverflowError):
            return {"ok": False, "skill_id": "auto_sfx", "error": f"Tham số max_cues không hợp lệ: {raw_cues!r}."}
    max_cues = max(1, min(24, cues_lim))

    catalog = bundled_sfx_catalog()
    cues, duration_us = _collect_cue_timestamps_us(context, plan, draft)
    events = _select_sfx_events(
        cues,
        duration_us,
        catalog,
        volume=volume,
        min_gap_us=min_gap_us,
        max_cues=max_cues,
    )

    out_draft = draft
    if isinstance(draft, dict) and events and "tracks" in draft:
        out_draft = _inject_sfx_into_native_draft(draft, events, assets_dir=assets_dir)

    if plan:
        plan["sfx_events"] = events

    return {
        "ok": True,
        "skill_id": "auto_sfx",
        "sfx_events": events,
        "sfx_count": len(events),
        "plan": plan,
        "draft": out_draft,
    }
