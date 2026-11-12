"""
CapCut Native Voice Filter, Audio Compound Clip (`subdraft`), and Two-Layer Voice Engine.

Implements:
1. Applying, updating, replacing, or disabling (`off`) voice filters (`materials.audio_effects`) on existing audio/video segments.
2. Creating and unpacking (`break_apart`) audio-only compound clips (`materials.drafts` + `subdraft/<id>/draft_content.json`
   + `Resources/combination/<comb_id>_audio.aac`), preserving timeline timing and never pulling in B-roll or BGM tracks.
3. Full Two-Layer Voice (`Giọng hai lớp`) workflow:
   `Raw Voice -> Layer 1 Voice Filter ("Mic trầm") -> Audio Compound Clip -> Layer 2 Voice Filter ("Ngọt ngào")`.
4. Programmatic read-back (`read_two_layer_voice_structure`) of 1-layer and 2-layer voice structures.
5. Native `SAMIAudioEffect` (`mdsp_preset.json`) DSP graph parser & audio renderer so voice filters produce verifiable audio output.
"""

from __future__ import annotations

import copy
import json
import math
import os
import subprocess
import time
import uuid
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _upper_uuid() -> str:
    return str(uuid.uuid4()).upper()


CAPCUT_EFFECT_CACHE_ROOT = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\User Data\Cache\effect")

# Verified from CapCut 9.7.1.4203 user drafts (`2222222222_...`)
CAPCUT_VOICE_FILTERS: Dict[str, Dict[str, Any]] = {
    "7665986651075693840": {
        "name": "Mic trầm",
        "aliases": ["mic trầm", "mic tram", "bass mic", "deep mic", "7665986651075693840"],
        "resource_id": "7665986651075693840",
        "third_resource_id": "",
        "sub_type": 1,
        "source_platform": 1,
        "category_id": "sound_effect",
        "category_name": "Bộ lọc giọng nói",
        "cache_subdir": "7665986651075693840/f24a43c543ef64cda42ebec525f076ee",
        "default_strength": 1.0,
    },
    "7320193577613529602": {
        "name": "Ngọt ngào",
        "aliases": ["ngọt ngào", "ngot ngao", "sweet", "sweetie", "7320193577613529602"],
        "resource_id": "7320193577613529602",
        "third_resource_id": "7320193577613529602",
        "sub_type": 1,
        "source_platform": 1,
        "category_id": "sound_effect",
        "category_name": "Bộ lọc giọng nói",
        "cache_subdir": "7320193577613529602/ac2110d039d35ad01ca8452a6eadc921",
        "default_strength": 1.0,
    },
}


def resolve_voice_filter_spec(
    filter_name_or_id: str,
    custom_resource_id: Optional[str] = None,
    custom_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Resolve a filter name (e.g. `'Mic trầm'`, `'Ngọt ngào'`) or `resource_id` into a full CapCut spec."""
    key_norm = (filter_name_or_id or "").strip().lower()
    if custom_resource_id and custom_resource_id in CAPCUT_VOICE_FILTERS:
        spec = copy.deepcopy(CAPCUT_VOICE_FILTERS[custom_resource_id])
    else:
        spec = None
        for rid, candidate in CAPCUT_VOICE_FILTERS.items():
            if key_norm == rid.lower() or key_norm in candidate["aliases"] or key_norm == candidate["name"].lower():
                spec = copy.deepcopy(candidate)
                break

    if spec is None:
        rid = (custom_resource_id or filter_name_or_id or "").strip()
        # Check if resource exists in local CapCut effect cache
        resolved_cache = ""
        cand_dir = os.path.join(CAPCUT_EFFECT_CACHE_ROOT, rid)
        if os.path.isdir(cand_dir):
            for entry in os.listdir(cand_dir):
                full_sub = os.path.join(cand_dir, entry)
                if os.path.isdir(full_sub):
                    resolved_cache = full_sub.replace("\\", "/")
                    break
        spec = {
            "name": filter_name_or_id or rid,
            "resource_id": rid,
            "third_resource_id": rid,
            "sub_type": 1,
            "source_platform": 1,
            "category_id": "sound_effect",
            "category_name": "Bộ lọc giọng nói",
            "cache_subdir": "",
            "path": (custom_path or resolved_cache).replace("\\", "/"),
            "default_strength": 1.0,
        }
    else:
        if custom_path:
            spec["path"] = custom_path.replace("\\", "/")
        else:
            full_cache = os.path.join(CAPCUT_EFFECT_CACHE_ROOT, spec["cache_subdir"]).replace("\\", "/")
            spec["path"] = full_cache
    return spec


def _normalize_signed_param(val: Optional[float]) -> Optional[float]:
    if val is None:
        return None
    f = float(val)
    if abs(f) > 1.0:
        f = f / 100.0
    return round(max(-1.0, min(1.0, f)), 4)


def build_audio_effect_material(
    filter_name_or_id: str,
    strength: float = 1.0,
    resource_id: Optional[str] = None,
    effect_path: Optional[str] = None,
    effect_id: Optional[str] = None,
    pitch: Optional[float] = None,
    timbre: Optional[float] = None,
) -> Dict[str, Any]:
    """Build a CapCut 9.7.1.4203 `materials.audio_effects` entry."""
    spec = resolve_voice_filter_spec(filter_name_or_id, custom_resource_id=resource_id, custom_path=effect_path)
    clamped_strength = float(strength)
    if clamped_strength > 1.0:
        clamped_strength = clamped_strength / 100.0
    clamped_strength = round(max(0.0, min(1.0, clamped_strength)), 4)

    adjust_params: List[Dict[str, Any]] = [
        {
            "value": clamped_strength,
            "default_value": float(spec.get("default_strength", 1.0)),
            "parameterIndex": 0,
            "portIndex": 0,
            "name": "strength",
            "min_value": 0.0,
            "max_value": 1.0,
        }
    ]
    norm_pitch = _normalize_signed_param(pitch)
    if norm_pitch is not None:
        adjust_params.append(
            {
                "value": norm_pitch,
                "default_value": 0.0,
                "parameterIndex": 1,
                "portIndex": 0,
                "name": "pitch",
                "min_value": -1.0,
                "max_value": 1.0,
            }
        )
    norm_timbre = _normalize_signed_param(timbre)
    if norm_timbre is not None:
        adjust_params.append(
            {
                "value": norm_timbre,
                "default_value": 0.0,
                "parameterIndex": 2,
                "portIndex": 0,
                "name": "timbre",
                "min_value": -1.0,
                "max_value": 1.0,
            }
        )

    return {
        "id": effect_id or _upper_uuid(),
        "constant_material_id": _upper_uuid(),
        "type": "audio_effect",
        "name": spec["name"],
        "path": spec["path"],
        "production_path": "",
        "sub_type": int(spec.get("sub_type", 1)),
        "time_range": {"start": 0, "duration": 0},
        "speaker_id": "",
        "resource_id": spec["resource_id"],
        "third_resource_id": spec.get("third_resource_id", ""),
        "source_platform": int(spec.get("source_platform", 1)),
        "category_id": spec.get("category_id", "sound_effect"),
        "category_name": spec.get("category_name", "Bộ lọc giọng nói"),
        "audio_adjust_params": adjust_params,
        "is_vc_clone_tone": False,
        "vc_type": "none",
        "is_ugc": False,
    }


def _find_target_segment(
    draft_data: Dict[str, Any],
    segment_id: Optional[str] = None,
    track_index: Optional[int] = None,
    segment_index: int = 0,
    allowed_track_types: Sequence[str] = ("audio", "video"),
) -> Tuple[Dict[str, Any], Dict[str, Any], int, int]:
    tracks = draft_data.get("tracks", [])
    if segment_id:
        for t_idx, tr in enumerate(tracks):
            if tr.get("type") not in allowed_track_types:
                continue
            for s_idx, seg in enumerate(tr.get("segments", [])):
                if seg.get("id") == segment_id or seg.get("material_id") == segment_id:
                    return tr, seg, t_idx, s_idx
        raise KeyError(f"Segment '{segment_id}' not found on {allowed_track_types} tracks")

    if track_index is not None:
        if track_index < 0 or track_index >= len(tracks):
            raise IndexError(f"track_index {track_index} out of range (0..{len(tracks) - 1})")
        tr = tracks[track_index]
        segs = tr.get("segments", [])
        if segment_index < 0 or segment_index >= len(segs):
            raise IndexError(f"segment_index {segment_index} out of range on track {track_index}")
        return tr, segs[segment_index], track_index, segment_index

    for t_idx, tr in enumerate(tracks):
        if tr.get("type") in allowed_track_types and tr.get("segments"):
            s_idx = min(max(0, segment_index), len(tr["segments"]) - 1)
            return tr, tr["segments"][s_idx], t_idx, s_idx

    raise ValueError(f"No segments found on {allowed_track_types} tracks")


def apply_or_update_voice_filter(
    draft_data: Dict[str, Any],
    filter_name_or_id: Optional[str] = None,
    strength: float = 1.0,
    segment_id: Optional[str] = None,
    track_index: Optional[int] = None,
    segment_index: int = 0,
    resource_id: Optional[str] = None,
    effect_path: Optional[str] = None,
    enabled: bool = True,
    pitch: Optional[float] = None,
    timbre: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Apply, update, replace, or disable (`enabled=False` or `filter_name_or_id='off'`) a voice filter
    on an existing audio or video segment in `draft_data`.
    """
    materials = draft_data.setdefault("materials", {})
    audio_effects: List[Dict[str, Any]] = materials.setdefault("audio_effects", [])
    tr, seg, t_idx, s_idx = _find_target_segment(
        draft_data,
        segment_id=segment_id,
        track_index=track_index,
        segment_index=segment_index,
    )

    extra_refs: List[str] = seg.setdefault("extra_material_refs", [])
    existing_eff_ids = {e.get("id") for e in audio_effects if isinstance(e, dict)}
    seg_eff_refs = [ref for ref in extra_refs if ref in existing_eff_ids]

    should_disable = (
        not enabled
        or (filter_name_or_id is not None and str(filter_name_or_id).strip().lower() in ("off", "none", "clear", "disable", ""))
    )

    if should_disable:
        for ref in seg_eff_refs:
            extra_refs.remove(ref)
        # Remove orphaned audio_effects not referenced by any segment
        referenced_anywhere = set()
        for track in draft_data.get("tracks", []):
            for s in track.get("segments", []):
                referenced_anywhere.update(s.get("extra_material_refs", []))
        materials["audio_effects"] = [
            e for e in audio_effects if e.get("id") in referenced_anywhere
        ]
        return {
            "action": "disabled",
            "track_index": t_idx,
            "segment_index": s_idx,
            "segment_id": seg.get("id"),
            "removed_effect_ids": seg_eff_refs,
        }

    # Check if segment already has an audio_effect we should update/replace
    if seg_eff_refs:
        target_eff_id = seg_eff_refs[0]
        # Remove any duplicate audio_effect refs on the same segment
        for extra_id in seg_eff_refs[1:]:
            if extra_id in extra_refs:
                extra_refs.remove(extra_id)
        new_mat = build_audio_effect_material(
            filter_name_or_id or "Mic trầm",
            strength=strength,
            resource_id=resource_id,
            effect_path=effect_path,
            effect_id=target_eff_id,
            pitch=pitch,
            timbre=timbre,
        )
        for i, eff in enumerate(audio_effects):
            if eff.get("id") == target_eff_id:
                audio_effects[i] = new_mat
                break
        action = "updated"
    else:
        new_mat = build_audio_effect_material(
            filter_name_or_id or "Mic trầm",
            strength=strength,
            resource_id=resource_id,
            effect_path=effect_path,
            pitch=pitch,
            timbre=timbre,
        )
        audio_effects.append(new_mat)
        extra_refs.append(new_mat["id"])
        action = "applied"

    return {
        "action": action,
        "track_index": t_idx,
        "segment_index": s_idx,
        "segment_id": seg.get("id"),
        "audio_effect": new_mat,
    }


def _build_default_subdraft_shell(
    subdraft_id: str,
    name: str,
    duration_us: int,
    width: int = 1080,
    height: int = 1920,
    fps: float = 30.0,
) -> Dict[str, Any]:
    """Create a CapCut 9.7.1.4203 `subdraft/<id>/draft_content.json` structure matching `2222222222_...`."""
    return {
        "id": subdraft_id,
        "version": 360000,
        "new_version": "191.0.0",
        "name": name,
        "duration": int(duration_us),
        "create_time": 0,
        "update_time": 0,
        "fps": float(fps),
        "is_drop_frame_timecode": False,
        "color_space": 0,
        "config": {
            "video_mute": False,
            "record_audio_last_index": 1,
            "extract_audio_last_index": 1,
            "original_sound_last_index": 1,
            "subtitle_recognition_id": "",
            "subtitle_taskinfo": [],
            "lyrics_recognition_id": "",
            "lyrics_taskinfo": [],
            "subtitle_sync": True,
            "lyrics_sync": True,
            "voice_change_sync": False,
            "sticker_max_index": 1,
            "adjust_max_index": 1,
            "material_save_mode": 0,
            "export_range": None,
            "maintrack_adsorb": False,
            "combination_max_index": 1,
            "attachment_info": [],
            "zoom_info_params": None,
            "system_font_list": [],
            "multi_language_mode": "none",
            "multi_language_main": "none",
            "multi_language_current": "none",
            "multi_language_list": [],
            "subtitle_keywords_config": None,
            "use_float_render": False,
            "hdr_vivid": False,
        },
        "canvas_config": {
            "ratio": "original",
            "width": int(width),
            "height": int(height),
            "background": None,
        },
        "materials": {
            "ai_translates": [],
            "audio_balances": [],
            "audio_effects": [],
            "audio_fades": [],
            "audio_pannings": [],
            "audio_pitch_shifts": [],
            "audio_record_infos": [],
            "audio_track_indexes": [],
            "audios": [],
            "beats": [],
            "canvases": [],
            "chromas": [],
            "color_curves": [],
            "common_mask": [],
            "digital_human_model_dressing": [],
            "digital_humans": [],
            "drafts": [],
            "effects": [],
            "flowers": [],
            "green_screens": [],
            "handwrites": [],
            "hsl": [],
            "hsl_curves": [],
            "images": [],
            "log_color_wheels": [],
            "loudnesses": [],
            "manual_beautys": [],
            "manual_deformations": [],
            "material_animations": [],
            "material_colors": [],
            "multi_language_refs": [],
            "placeholder_infos": [],
            "placeholders": [],
            "plugin_effects": [],
            "primary_color_wheels": [],
            "realtime_denoises": [],
            "shapes": [],
            "smart_crops": [],
            "smart_relights": [],
            "sound_channel_mappings": [],
            "speeds": [],
            "stickers": [],
            "tail_leaders": [],
            "text_templates": [],
            "texts": [],
            "time_marks": [],
            "transitions": [],
            "video_effects": [],
            "video_radius": [],
            "video_shadows": [],
            "video_strokes": [],
            "video_trackings": [],
            "videos": [],
            "vocal_beautifys": [],
            "vocal_separations": [],
        },
        "tracks": [
            {
                "id": _upper_uuid(),
                "type": "video",
                "segments": [],
                "flag": 0,
                "attribute": 0,
                "name": "",
                "is_default_name": True,
            },
            {
                "id": _upper_uuid(),
                "type": "audio",
                "segments": [],
                "flag": 0,
                "attribute": 0,
                "name": "",
                "is_default_name": True,
            },
        ],
        "keyframes": {
            "videos": [],
            "audios": [],
            "texts": [],
            "stickers": [],
            "filters": [],
            "adjusts": [],
            "handwrites": [],
            "masks": [],
        },
    }


def _extract_audio_adjust_dict(effect_entry: Dict[str, Any]) -> Dict[str, float]:
    """Extract strength, pitch, and timbre from `effect_entry['audio_adjust_params']`."""
    out: Dict[str, float] = {"strength": 1.0, "pitch": 0.0, "timbre": 0.0}
    params = effect_entry.get("audio_adjust_params") or []
    for idx, p in enumerate(params):
        if not isinstance(p, dict):
            continue
        pname = str(p.get("name") or "").lower()
        val = float(p.get("value", 0.0))
        if pname == "strength" or (idx == 0 and not pname):
            out["strength"] = val
        elif pname == "pitch" or idx == 1:
            out["pitch"] = val
        elif pname == "timbre" or idx == 2:
            out["timbre"] = val
    return out


def _append_pitch_timbre_dsp(
    filters: List[str],
    pitch_norm: float,
    timbre_norm: float,
    sample_rate: int = 44100,
) -> List[str]:
    """Append custom pitch shift and formant/timbre EQ stages when `pitch` or `timbre` is non-zero."""
    if abs(pitch_norm) > 1e-3:
        semitones = max(-8.0, min(8.0, pitch_norm * 6.0))
        ratio = 2.0 ** (semitones / 12.0)
        inv_tempo = max(0.5, min(2.0, 1.0 / ratio))
        filters.append(f"asetrate={int(sample_rate * ratio)}")
        filters.append(f"aresample={sample_rate}")
        filters.append(f"atempo={inv_tempo:.5f}")
    if abs(timbre_norm) > 1e-3:
        formant_gain = max(-12.0, min(12.0, timbre_norm * 6.5))
        chest_gain = max(-12.0, min(12.0, -timbre_norm * 4.5))
        filters.append(f"bass=g={chest_gain:.2f}:f=220:w=0.8")
        filters.append(f"equalizer=f=2200:t=q:w=1.2:g={formant_gain:.2f}")
    return filters


def build_ffmpeg_af_from_mdsp_preset(
    effect_entry: Dict[str, Any],
    sample_rate: int = 44100,
) -> List[str]:
    """
    Parse CapCut's `SAMIAudioEffect` `mdsp_preset.json` inside `effect_entry['path']`
    and return a list of FFmpeg audio filter expressions (`-af`) that faithfully execute
    the CapCut DSP graph (`PitchAndFormantShift`, `Equaliser`, `Compressor`, `Limiter`, `Gain`),
    plus user `pitch` and `timbre` adjustments.
    """
    adj = _extract_audio_adjust_dict(effect_entry)
    strength = adj["strength"]
    pitch_norm = adj["pitch"]
    timbre_norm = adj["timbre"]
    if strength <= 0.001 and abs(pitch_norm) <= 1e-3 and abs(timbre_norm) <= 1e-3:
        return []

    eff_path = (effect_entry.get("path") or "").replace("\\", "/")
    rid = str(effect_entry.get("resource_id") or "")
    name_lower = str(effect_entry.get("name") or "").lower()

    mdsp_path = os.path.join(eff_path, "mdsp_preset.json") if eff_path else ""
    if not os.path.isfile(mdsp_path) and rid:
        cand_dir = os.path.join(CAPCUT_EFFECT_CACHE_ROOT, rid)
        if os.path.isdir(cand_dir):
            for sub in os.listdir(cand_dir):
                cand_mdsp = os.path.join(cand_dir, sub, "mdsp_preset.json")
                if os.path.isfile(cand_mdsp):
                    mdsp_path = cand_mdsp
                    break

    filters: List[str] = []
    if os.path.isfile(mdsp_path):
        try:
            with open(mdsp_path, "r", encoding="utf-8") as f:
                mdsp = json.load(f)
            for node in mdsp.get("nodes", []):
                proc_name = node.get("processor_name", "")
                pstate = node.get("processor_state", {}).get("parameters", {})
                if proc_name == "PitchAndFormantShift":
                    semitones = float(pstate.get("Pitch Shift Semitone", 0.0)) + float(
                        pstate.get("Pitch Shift Fine Tune", 0.0)
                    )
                    effective_st = semitones * strength
                    if abs(effective_st) > 0.01:
                        ratio = 2.0 ** (effective_st / 12.0)
                        inv_tempo = max(0.5, min(2.0, 1.0 / ratio))
                        filters.append(f"asetrate={int(sample_rate * ratio)}")
                        filters.append(f"aresample={sample_rate}")
                        filters.append(f"atempo={inv_tempo:.5f}")
                elif proc_name == "Equaliser":
                    pre_gain = float(pstate.get("Gain dB", 0.0)) * strength
                    if abs(pre_gain) > 0.05:
                        filters.append(f"volume={pre_gain:.2f}dB")
                    for idx in range(1, 9):
                        if pstate.get(f"Filter {idx} Bypass", True):
                            continue
                        freq = float(pstate.get(f"Filter {idx} Freq", 1000.0))
                        gain = float(pstate.get(f"Filter {idx} Gain dB", 0.0)) * strength
                        q_val = max(0.1, float(pstate.get(f"Filter {idx} Q", 1.0)))
                        mode = str(pstate.get(f"Filter {idx} Mode", "Bell"))
                        if abs(gain) < 0.05:
                            continue
                        if mode == "LowShelf":
                            filters.append(f"bass=g={gain:.2f}:f={freq:.1f}:w={q_val:.2f}")
                        elif mode == "HighShelf":
                            filters.append(f"treble=g={gain:.2f}:f={freq:.1f}:w={q_val:.2f}")
                        else:
                            filters.append(f"equalizer=f={freq:.1f}:t=q:w={q_val:.2f}:g={gain:.2f}")
                elif proc_name == "Compressor" and not pstate.get("Bypass", False):
                    ratio = max(1.0, min(20.0, float(pstate.get("Ratio", 2.0))))
                    attack = max(0.01, min(2000.0, float(pstate.get("Attack", 5.0))))
                    release = max(1.0, min(9000.0, float(pstate.get("Release", 100.0))))
                    knee = max(1.0, min(8.0, float(pstate.get("Knee dB", 2.8))))
                    filters.append(
                        f"acompressor=threshold=0.5:ratio={ratio:.2f}:attack={attack:.2f}:release={release:.2f}:knee={knee:.2f}"
                    )
                elif proc_name == "Limiter" and not pstate.get("Bypass", False):
                    ceil_db = float(pstate.get("Ceiling dB", -1.0))
                    limit_lin = max(0.0625, min(1.0, 10.0 ** (ceil_db / 20.0)))
                    release = max(1.0, min(8000.0, float(pstate.get("Release", 250.0))))
                    filters.append(f"alimiter=limit={limit_lin:.4f}:release={release:.1f}")
            if filters:
                return _append_pitch_timbre_dsp(filters, pitch_norm, timbre_norm, sample_rate)
        except Exception:
            pass

    # Fallback deterministic DSP for Mic trầm / Ngọt ngào if cache file is absent
    if rid == "7665986651075693840" or "trầm" in name_lower or "tram" in name_lower:
        base_f = [
            f"bass=g={8.5 * strength:.2f}:f=120:w=0.7",
            f"equalizer=f=250:t=q:w=1.0:g={2.5 * strength:.2f}",
            f"treble=g={5.0 * strength:.2f}:f=7500:w=0.65",
            "alimiter=limit=0.84:release=500",
        ]
        return _append_pitch_timbre_dsp(base_f, pitch_norm, timbre_norm, sample_rate)
    if rid == "7320193577613529602" or "ngọt" in name_lower or "ngot" in name_lower:
        ratio = 2.0 ** ((2.4375 * strength) / 12.0)
        inv_tempo = 1.0 / ratio
        base_f = [
            f"asetrate={int(sample_rate * ratio)}",
            f"aresample={sample_rate}",
            f"atempo={inv_tempo:.5f}",
            f"equalizer=f=1000:t=q:w=0.5:g={2.0 * strength:.2f}",
            f"equalizer=f=6000:t=q:w=0.8:g={1.5 * strength:.2f}",
            "acompressor=threshold=0.5:ratio=4.0:attack=0.25:release=150",
            "alimiter=limit=0.89:release=250",
        ]
        return _append_pitch_timbre_dsp(base_f, pitch_norm, timbre_norm, sample_rate)
    return _append_pitch_timbre_dsp([], pitch_norm, timbre_norm, sample_rate)


def render_subdraft_combination_audio(
    subdraft_data: Dict[str, Any],
    output_audio_path: str,
    sample_rate: int = 44100,
    draft_dir: Optional[str] = None,
    ffmpeg_bin: Optional[str] = None,
) -> str:
    """
    Render the audio track(s) of a `subdraft` (including its Layer 1 `materials.audio_effects` and segment volumes)
    into `output_audio_path` (`.aac` or `.wav`). Raises RuntimeError if any source audio file is missing or corrupt.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_audio_path)), exist_ok=True)
    materials = subdraft_data.get("materials", {})
    audios_by_id = {a["id"]: a for a in materials.get("audios", []) if isinstance(a, dict) and "id" in a}
    videos_by_id = {v["id"]: v for v in materials.get("videos", []) if isinstance(v, dict) and "id" in v}
    effs_by_id = {e["id"]: e for e in materials.get("audio_effects", []) if isinstance(e, dict) and "id" in e}

    segments_to_mix: List[Tuple[Dict[str, Any], str, List[Dict[str, Any]]]] = []
    for tr in subdraft_data.get("tracks", []):
        if tr.get("type") != "audio":
            continue
        if int(tr.get("attribute", 0)) & 1:
            continue
        for seg in tr.get("segments", []):
            mat_id = seg.get("material_id", "")
            mat = audios_by_id.get(mat_id) or videos_by_id.get(mat_id)
            if not mat:
                raise RuntimeError(f"Missing audio material '{mat_id}' in subdraft '{subdraft_data.get('id')}'")
            src_path = (mat.get("path") or "").strip()
            if draft_dir and src_path and not os.path.isfile(src_path):
                import re as _re
                cleaned = _re.sub(r"^##_draftpath_placeholder_[^#]+_##[\\/]*", "", src_path)
                cand = os.path.join(draft_dir, cleaned.lstrip("./\\").replace("/", os.sep))
                if os.path.isfile(cand):
                    src_path = cand
            if not src_path or not os.path.isfile(src_path):
                raise RuntimeError(f"Audio source file does not exist on disk: '{src_path}'")
            seg_effs = [effs_by_id[r] for r in seg.get("extra_material_refs", []) if r in effs_by_id]
            segments_to_mix.append((seg, src_path, seg_effs))

    if not segments_to_mix:
        raise RuntimeError(f"No playable audio segments in subdraft '{subdraft_data.get('id')}'")

    ff_bin = ffmpeg_bin or "ffmpeg"
    cmd: List[str] = [ff_bin, "-y"]
    filter_parts: List[str] = []
    mix_labels: List[str] = []

    for idx, (seg, src_path, seg_effs) in enumerate(segments_to_mix):
        cmd.extend(["-i", src_path])
        src_tr = seg.get("source_timerange") or {}
        tgt_tr = seg.get("target_timerange") or {}
        src_start_s = max(0.0, float(src_tr.get("start", 0)) / 1_000_000.0)
        tgt_dur_s = max(0.05, float(tgt_tr.get("duration", 1_000_000)) / 1_000_000.0)
        src_dur_s = max(0.05, float(src_tr.get("duration", tgt_tr.get("duration", 1_000_000))) / 1_000_000.0)
        tgt_start_ms = int(round(max(0.0, float(tgt_tr.get("start", 0)) / 1_000.0)))
        vol = max(0.0, float(seg.get("volume", 1.0)))
        speed = float(seg.get("speed", 1.0) or 1.0)

        chain: List[str] = [
            f"atrim=start={src_start_s:.4f}:duration={src_dur_s:.4f}",
            "asetpts=PTS-STARTPTS",
        ]
        if abs(speed - 1.0) > 0.01 and 0.5 <= speed <= 2.0:
            chain.append(f"atempo={speed:.5f}")
        chain.append(f"atrim=start=0:duration={tgt_dur_s:.4f}")
        chain.append("asetpts=PTS-STARTPTS")
        if abs(vol - 1.0) > 0.001:
            chain.append(f"volume={vol:.4f}")
        for eff in seg_effs:
            chain.extend(build_ffmpeg_af_from_mdsp_preset(eff, sample_rate=sample_rate))
        if tgt_start_ms > 0:
            chain.append(f"adelay={tgt_start_ms}|{tgt_start_ms}")

        lbl = f"[s{idx}]"
        filter_parts.append(f"[{idx}:a]{','.join(chain)}{lbl}")
        mix_labels.append(lbl)

    if len(mix_labels) == 1:
        filter_parts.append(f"{mix_labels[0]}aresample={sample_rate}[aout]")
    else:
        filter_parts.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=longest:dropout_transition=0:normalize=0,aresample={sample_rate}[aout]"
        )

    cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[aout]"])
    if output_audio_path.lower().endswith(".wav"):
        cmd.extend(["-c:a", "pcm_s16le", "-ar", str(sample_rate), "-ac", "2", output_audio_path])
    else:
        cmd.extend(["-c:a", "aac", "-b:a", "192k", "-ar", str(sample_rate), "-ac", "2", output_audio_path])

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0 or not os.path.isfile(output_audio_path) or os.path.getsize(output_audio_path) == 0:
        raise RuntimeError(f"Failed to render combination audio '{output_audio_path}': {proc.stderr[-600:]}")
    return output_audio_path


def create_audio_compound_clip(
    draft_data: Dict[str, Any],
    draft_dir: Optional[str] = None,
    segment_ids: Optional[Sequence[str]] = None,
    track_index: Optional[int] = None,
    compound_name: str = "Clip ghép1",
    render_combination_audio: bool = True,
) -> Dict[str, Any]:
    """
    Create a CapCut native audio compound clip (`materials.drafts` + `subdraft/<subdraft_id>/draft_content.json`
    + `Resources/combination/<combination_id>_audio.aac`) from voice-over audio segments ONLY.
    Preserves timeline timing (`min_start`, `duration`) and never pulls in B-roll video or BGM tracks.
    """
    tracks = draft_data.get("tracks", [])
    target_track: Optional[Dict[str, Any]] = None
    target_t_idx: int = -1
    selected_segs: List[Dict[str, Any]] = []

    if segment_ids:
        seg_id_list = [str(s) for s in segment_ids if str(s).strip()]
        seg_id_set = set(seg_id_list)
        for t_idx, tr in enumerate(tracks):
            if tr.get("type") != "audio":
                continue
            matches = [
                s for s in tr.get("segments", [])
                if s.get("id") in seg_id_set or s.get("material_id") in seg_id_set
            ]
            if matches:
                target_track = tr
                target_t_idx = t_idx
                selected_segs = matches
                break
        if not target_track or not selected_segs:
            raise KeyError(f"No matching voice-over audio segments found for segment_ids={seg_id_list}")
        matched_ids = set()
        for s in selected_segs:
            if s.get("id"):
                matched_ids.add(str(s["id"]))
            if s.get("material_id"):
                matched_ids.add(str(s["material_id"]))
        missing_req_ids = [req_id for req_id in seg_id_list if req_id not in matched_ids]
        if missing_req_ids:
            raise KeyError(
                f"Requested audio segment(s) missing from target audio track during compound clip creation: {missing_req_ids}"
            )
    elif track_index is not None:
        if 0 <= track_index < len(tracks) and tracks[track_index].get("type") == "audio":
            target_track = tracks[track_index]
            target_t_idx = track_index
            selected_segs = list(target_track.get("segments", []))
    else:
        for t_idx, tr in enumerate(tracks):
            if tr.get("type") == "audio" and tr.get("segments"):
                target_track = tr
                target_t_idx = t_idx
                selected_segs = list(tr.get("segments", []))
                break

    if not target_track or not selected_segs:
        raise ValueError("No matching voice-over audio segments found to compound")

    # Sort selected segments by timeline start
    selected_segs.sort(key=lambda s: int((s.get("target_timerange") or {}).get("start", 0)))
    min_start = min(int((s.get("target_timerange") or {}).get("start", 0)) for s in selected_segs)
    max_end = max(
        int((s.get("target_timerange") or {}).get("start", 0))
        + int((s.get("target_timerange") or {}).get("duration", 0))
        for s in selected_segs
    )
    compound_duration = max(1, max_end - min_start)

    subdraft_id = _upper_uuid()
    combination_id = _upper_uuid()
    draft_mat_id = _upper_uuid()
    outer_audio_mat_id = _upper_uuid()
    outer_seg_id = _upper_uuid()

    canvas = draft_data.get("canvas_config") or {}
    subdraft = _build_subdraft_from_segments(
        outer_draft=draft_data,
        selected_segs=selected_segs,
        subdraft_id=subdraft_id,
        compound_name=compound_name,
        min_start=min_start,
        compound_duration=compound_duration,
        width=int(canvas.get("width", 1080)),
        height=int(canvas.get("height", 1920)),
        fps=float(draft_data.get("fps", 30.0)),
    )

    placeholder_prefix = "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##"
    rel_comb_audio = f"Resources/combination/{combination_id}_audio.aac"
    comb_audio_placeholder = f"{placeholder_prefix}/{rel_comb_audio}"

    rendered_comb_path = ""
    if draft_dir:
        abs_draft_dir = os.path.abspath(draft_dir)
        sub_folder = os.path.join(abs_draft_dir, "subdraft", subdraft_id)
        os.makedirs(sub_folder, exist_ok=True)
        sub_dc_path = os.path.join(sub_folder, "draft_content.json")
        with open(sub_dc_path, "w", encoding="utf-8") as f:
            json.dump(subdraft, f, ensure_ascii=False, indent=2)

        now_s = int(time.time())
        sub_cfg = {
            "audio_path": f"../../{rel_comb_audio}",
            "cover_height": 0,
            "cover_path": f"{placeholder_prefix}/subdraft/{subdraft_id}/draft_cover.jpg",
            "cover_width": 0,
            "create_time": now_s,
            "draft_json_file": "draft_content.json",
            "id": subdraft_id,
            "import_time_ms": now_s * 1000,
            "is_from_multi_timeline": False,
            "is_from_sub_draft": True,
            "name": compound_name,
            "project_id": subdraft_id,
            "rough_cut_duration": compound_duration,
            "rough_cut_start": 0,
            "source": "timeline",
            "type": "audio",
        }
        with open(os.path.join(sub_folder, "sub_draft_config.json"), "w", encoding="utf-8") as f:
            json.dump(sub_cfg, f, ensure_ascii=False)

        if render_combination_audio:
            abs_comb_audio = os.path.join(abs_draft_dir, "Resources", "combination", f"{combination_id}_audio.aac")
            rendered_comb_path = render_subdraft_combination_audio(subdraft, abs_comb_audio)

    # Register materials.drafts entry on outer draft
    materials = draft_data.setdefault("materials", {})
    drafts_list: List[Dict[str, Any]] = materials.setdefault("drafts", [])
    draft_mat_entry = {
        "id": draft_mat_id,
        "type": "combination",
        "name": "",
        "category_id": "",
        "category_name": "",
        "formula_id": "",
        "combination_id": combination_id,
        "combination_type": "none",
        "aimusic_mv_template_info": None,
        "precompile_combination": False,
        "draft": copy.deepcopy(subdraft),
        "draft_file_path": f"{placeholder_prefix}\\subdraft\\{subdraft_id}\\draft_content.json",
        "draft_cover_path": f"{placeholder_prefix}\\subdraft\\{subdraft_id}\\draft_cover.jpg",
        "draft_config_path": f"{placeholder_prefix}\\subdraft\\{subdraft_id}\\sub_draft_config.json",
    }
    drafts_list.append(draft_mat_entry)

    # Register outer materials.audios entry for the compound clip using portable CapCut placeholder
    audios_list: List[Dict[str, Any]] = materials.setdefault("audios", [])
    outer_audio_mat = {
        "id": outer_audio_mat_id,
        "unique_id": "",
        "type": "music",
        "name": compound_name,
        "duration": compound_duration,
        "path": comb_audio_placeholder,
        "production_path": comb_audio_placeholder,
        "category_name": "",
        "wave_points": [],
        "music_id": "",
        "app_id": 0,
        "text_id": "",
        "tone_type": "",
        "source_platform": 0,
        "video_id": "",
        "effect_id": "",
        "resource_id": "",
        "third_resource_id": "",
        "category_id": "",
        "intensifies_path": "",
        "formula_id": "",
        "check_flag": 3,
        "team_id": "",
        "local_material_id": "",
    }
    audios_list.append(outer_audio_mat)

    # Auxiliary refs matching CapCut 9.7.1.4203 outer compound segment
    speed_id = _upper_uuid()
    materials.setdefault("speeds", []).append(
        {"id": speed_id, "type": "speed", "mode": 0, "speed": 1.0, "curve_speed": None}
    )
    placeholder_id = _upper_uuid()
    materials.setdefault("placeholder_infos", []).append(
        {
            "id": placeholder_id,
            "type": "placeholder_info",
            "meta_type": "none",
            "res_path": "",
            "res_text": "",
            "error_path": "",
            "error_text": "",
        }
    )
    beats_id = _upper_uuid()
    materials.setdefault("beats", []).append(
        {
            "id": beats_id,
            "type": "beats",
            "enable_ai_beats": False,
            "gear": 404,
            "gear_count": 0,
            "mode": 404,
            "user_beats": [],
            "user_delete_ai_beats": None,
            "ai_beats": {
                "melody_url": "",
                "melody_path": "",
                "beats_url": "",
                "beats_path": "",
                "melody_percents": [0.6],
                "beat_speed_infos": [],
            },
        }
    )
    chan_id = _upper_uuid()
    materials.setdefault("sound_channel_mappings", []).append(
        {"id": chan_id, "type": "none", "audio_channel_mapping": 0, "is_config_open": False}
    )
    vsep_id = _upper_uuid()
    materials.setdefault("vocal_separations", []).append(
        {
            "id": vsep_id,
            "type": "vocal_separation",
            "choice": 0,
            "removed_sounds": [],
            "time_range": None,
            "production_path": "",
            "final_algorithm": "",
            "enter_from": "",
        }
    )

    outer_compound_segment = {
        "id": outer_seg_id,
        "source_timerange": {"start": 0, "duration": compound_duration},
        "target_timerange": {"start": min_start, "duration": compound_duration},
        "render_timerange": {"start": 0, "duration": 0},
        "desc": "",
        "state": 0,
        "speed": 1.0,
        "is_loop": False,
        "is_tone_modify": False,
        "reverse": False,
        "intensifies_audio": False,
        "cartoon": False,
        "volume": 1.0,
        "last_nonzero_volume": 1.0,
        "clip": None,
        "uniform_scale": None,
        "material_id": outer_audio_mat_id,
        "extra_material_refs": [
            draft_mat_id,
            speed_id,
            placeholder_id,
            beats_id,
            chan_id,
            vsep_id,
        ],
        "render_index": 0,
        "keyframe_refs": [],
        "enable_lut": False,
        "enable_adjust": False,
        "enable_hsl": False,
        "visible": True,
        "group_id": "",
        "enable_color_curves": True,
        "enable_hsl_curves": True,
        "track_render_index": target_t_idx,
        "hdr_settings": None,
        "hdr_vivid_settings": None,
        "enable_color_wheels": True,
        "track_attribute": 0,
        "is_placeholder": False,
        "template_id": "",
        "enable_smart_color_adjust": False,
        "template_scene": "default",
        "common_keyframes": [],
        "caption_info": None,
        "responsive_layout": {
            "enable": False,
            "target_follow": "",
            "size_layout": 0,
            "horizontal_pos_layout": 0,
            "vertical_pos_layout": 0,
        },
        "enable_color_match_adjust": False,
        "enable_color_correct_adjust": False,
        "enable_adjust_mask": False,
        "raw_segment_id": "",
        "lyric_keyframes": None,
        "enable_video_mask": True,
        "digital_human_template_group_id": "",
        "color_correct_alg_result": "",
        "source": "segmentsourcenormal",
        "enable_mask_stroke": False,
        "enable_mask_shadow": False,
        "enable_color_adjust_pro": False,
        "segment_color_tag": "",
    }

    # Replace only the compounded segments on target_track, keeping any non-compounded segments intact
    compounded_seg_ids = {s.get("id") for s in selected_segs}
    compounded_audio_mat_ids = {
        s.get("material_id") for s in selected_segs if s.get("material_id")
    }
    remaining_segs = [s for s in target_track.get("segments", []) if s.get("id") not in compounded_seg_ids]
    remaining_segs.append(outer_compound_segment)
    remaining_segs.sort(key=lambda s: int((s.get("target_timerange") or {}).get("start", 0)))
    target_track["segments"] = remaining_segs

    # Clean up outer audio_effects and orphan audios that were moved into the subdraft
    outer_refs = set()
    outer_mat_ids = set()
    for tr in tracks:
        for s in tr.get("segments", []):
            outer_refs.update(s.get("extra_material_refs", []))
            if s.get("material_id"):
                outer_mat_ids.add(s.get("material_id"))
    materials["audio_effects"] = [
        e for e in materials.get("audio_effects", []) if e.get("id") in outer_refs
    ]
    orphan_audio_ids = compounded_audio_mat_ids - outer_mat_ids
    if orphan_audio_ids:
        materials["audios"] = [
            a for a in materials.get("audios", []) if a.get("id") not in orphan_audio_ids
        ]

    return {
        "compound_segment_id": outer_seg_id,
        "outer_audio_material_id": outer_audio_mat_id,
        "draft_material_id": draft_mat_id,
        "combination_id": combination_id,
        "subdraft_id": subdraft_id,
        "compound_name": compound_name,
        "track_index": target_t_idx,
        "target_timerange": {"start": min_start, "duration": compound_duration},
        "compounded_segment_count": len(selected_segs),
        "rendered_combination_audio": rendered_comb_path.replace("\\", "/") if rendered_comb_path else "",
        "combination_audio_path": rendered_comb_path.replace("\\", "/") if rendered_comb_path else comb_audio_placeholder,
        "combination_audio_placeholder": comb_audio_placeholder,
    }


def _build_subdraft_from_segments(
    outer_draft: Dict[str, Any],
    selected_segs: List[Dict[str, Any]],
    subdraft_id: str,
    compound_name: str,
    min_start: int,
    compound_duration: int,
    width: int,
    height: int,
    fps: float,
) -> Dict[str, Any]:
    subdraft = _build_default_subdraft_shell(
        subdraft_id=subdraft_id,
        name=compound_name,
        duration_us=compound_duration,
        width=width,
        height=height,
        fps=fps,
    )
    outer_mats = outer_draft.get("materials", {})
    sub_mats = subdraft["materials"]

    outer_audios = {a["id"]: a for a in outer_mats.get("audios", []) if isinstance(a, dict) and "id" in a}
    outer_effs = {e["id"]: e for e in outer_mats.get("audio_effects", []) if isinstance(e, dict) and "id" in a_or_e(e)}
    outer_speeds = {s["id"]: s for s in outer_mats.get("speeds", []) if isinstance(s, dict) and "id" in s}
    outer_loud = {l["id"]: l for l in outer_mats.get("loudnesses", []) if isinstance(l, dict) and "id" in l}
    outer_vsep = {v["id"]: v for v in outer_mats.get("vocal_separations", []) if isinstance(v, dict) and "id" in v}
    outer_chan = {c["id"]: c for c in outer_mats.get("sound_channel_mappings", []) if isinstance(c, dict) and "id" in c}
    outer_beats = {b["id"]: b for b in outer_mats.get("beats", []) if isinstance(b, dict) and "id" in b}
    outer_ph = {p["id"]: p for p in outer_mats.get("placeholder_infos", []) if isinstance(p, dict) and "id" in p}

    added_audio_ids = set()
    sub_audio_segs = subdraft["tracks"][1]["segments"]

    for seg in selected_segs:
        seg_copy = copy.deepcopy(seg)
        old_tgt = seg_copy.get("target_timerange") or {"start": 0, "duration": compound_duration}
        seg_copy["target_timerange"] = {
            "start": max(0, int(old_tgt.get("start", 0)) - min_start),
            "duration": int(old_tgt.get("duration", compound_duration)),
        }
        seg_copy["track_render_index"] = 1

        mat_id = seg_copy.get("material_id", "")
        if mat_id in outer_audios and mat_id not in added_audio_ids:
            sub_mats["audios"].append(copy.deepcopy(outer_audios[mat_id]))
            added_audio_ids.add(mat_id)

        for ref in seg_copy.get("extra_material_refs", []):
            if ref in outer_effs:
                sub_mats["audio_effects"].append(copy.deepcopy(outer_effs[ref]))
            elif ref in outer_speeds:
                sub_mats["speeds"].append(copy.deepcopy(outer_speeds[ref]))
            elif ref in outer_loud:
                sub_mats["loudnesses"].append(copy.deepcopy(outer_loud[ref]))
            elif ref in outer_vsep:
                sub_mats["vocal_separations"].append(copy.deepcopy(outer_vsep[ref]))
            elif ref in outer_chan:
                sub_mats["sound_channel_mappings"].append(copy.deepcopy(outer_chan[ref]))
            elif ref in outer_beats:
                sub_mats["beats"].append(copy.deepcopy(outer_beats[ref]))
            elif ref in outer_ph:
                sub_mats["placeholder_infos"].append(copy.deepcopy(outer_ph[ref]))

        sub_audio_segs.append(seg_copy)

    return subdraft


def a_or_e(item: Dict[str, Any]) -> Dict[str, Any]:
    return item


def break_apart_audio_compound_clip(
    draft_data: Dict[str, Any],
    compound_segment_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Unpack (`break-apart`) an audio compound clip back onto its outer audio track,
    restoring all inner voice segments with their original timeline offsets and Layer 1 voice filters.
    """
    materials = draft_data.setdefault("materials", {})
    drafts_by_id = {d["id"]: d for d in materials.get("drafts", []) if isinstance(d, dict) and "id" in d}
    if not drafts_by_id:
        raise ValueError("No compound clip (materials.drafts) found in draft")

    target_track = None
    target_seg = None
    target_draft_mat = None

    for tr in draft_data.get("tracks", []):
        for seg in tr.get("segments", []):
            if compound_segment_id and seg.get("id") != compound_segment_id:
                continue
            for ref in seg.get("extra_material_refs", []):
                if ref in drafts_by_id:
                    target_track = tr
                    target_seg = seg
                    target_draft_mat = drafts_by_id[ref]
                    break
            if target_seg:
                break
        if target_seg:
            break

    if not target_track or not target_seg or not target_draft_mat:
        raise KeyError(f"Compound segment '{compound_segment_id}' not found")

    outer_offset = int((target_seg.get("target_timerange") or {}).get("start", 0))
    inner_draft = target_draft_mat.get("draft") or {}
    inner_mats = inner_draft.get("materials") or {}

    existing_audio_ids = {a.get("id") for a in materials.setdefault("audios", [])}
    for aud in inner_mats.get("audios", []):
        if aud.get("id") not in existing_audio_ids:
            materials["audios"].append(copy.deepcopy(aud))
            existing_audio_ids.add(aud.get("id"))

    existing_eff_ids = {e.get("id") for e in materials.setdefault("audio_effects", [])}
    for eff in inner_mats.get("audio_effects", []):
        if eff.get("id") not in existing_eff_ids:
            materials["audio_effects"].append(copy.deepcopy(eff))
            existing_eff_ids.add(eff.get("id"))

    restored_segments: List[Dict[str, Any]] = []
    for itr in inner_draft.get("tracks", []):
        if itr.get("type") != "audio":
            continue
        for iseg in itr.get("segments", []):
            seg_copy = copy.deepcopy(iseg)
            itgt = seg_copy.get("target_timerange") or {"start": 0, "duration": 0}
            seg_copy["target_timerange"] = {
                "start": int(itgt.get("start", 0)) + outer_offset,
                "duration": int(itgt.get("duration", 0)),
            }
            restored_segments.append(seg_copy)

    # Replace compound segment with restored segments on outer track
    new_segs = [s for s in target_track.get("segments", []) if s.get("id") != target_seg.get("id")]
    new_segs.extend(restored_segments)
    new_segs.sort(key=lambda s: int((s.get("target_timerange") or {}).get("start", 0)))
    target_track["segments"] = new_segs

    # Remove the combination draft material
    materials["drafts"] = [d for d in materials.get("drafts", []) if d.get("id") != target_draft_mat.get("id")]

    return {
        "unpacked_compound_segment_id": target_seg.get("id"),
        "restored_segment_count": len(restored_segments),
        "restored_segment_ids": [s.get("id") for s in restored_segments],
    }


def apply_two_layer_voice(
    draft_data: Dict[str, Any],
    draft_dir: Optional[str] = None,
    segment_ids: Optional[Sequence[str]] = None,
    track_index: Optional[int] = None,
    layer1_filter: str = "Mic trầm",
    layer1_strength: float = 1.0,
    layer2_filter: str = "Ngọt ngào",
    layer2_strength: float = 1.0,
    compound_name: str = "Clip ghép1",
    render_combination_audio: bool = True,
    layer1_pitch: Optional[float] = None,
    layer1_timbre: Optional[float] = None,
    layer2_pitch: Optional[float] = None,
    layer2_timbre: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Execute the complete CapCut Two-Layer Voice (`Giọng hai lớp`) workflow:
    1. Apply `layer1_filter` (`"Mic trầm"` `7665986651075693840`) to the target voice-over segment(s).
    2. Compound ONLY those voice-over segment(s) into a `subdraft` (`compound_name`), preserving timing.
    3. Apply `layer2_filter` (`"Ngọt ngào"` `7320193577613529602`) onto the outer compound clip segment.
    """
    tracks = draft_data.get("tracks", [])
    target_seg_ids: List[str] = []
    if segment_ids:
        target_seg_ids = list(segment_ids)
    elif track_index is not None:
        if 0 <= track_index < len(tracks):
            target_seg_ids = [s["id"] for s in tracks[track_index].get("segments", []) if "id" in s]
    else:
        for tr in tracks:
            if tr.get("type") == "audio" and tr.get("segments"):
                target_seg_ids = [s["id"] for s in tr.get("segments", []) if "id" in s]
                break

    if not target_seg_ids:
        raise ValueError("No target voice segments found for two-layer voice")

    layer1_results = []
    for sid in target_seg_ids:
        res1 = apply_or_update_voice_filter(
            draft_data,
            filter_name_or_id=layer1_filter,
            strength=layer1_strength,
            segment_id=sid,
            enabled=True,
            pitch=layer1_pitch,
            timbre=layer1_timbre,
        )
        layer1_results.append(res1)

    compound_res = create_audio_compound_clip(
        draft_data,
        draft_dir=draft_dir,
        segment_ids=target_seg_ids,
        compound_name=compound_name,
        render_combination_audio=render_combination_audio,
    )

    layer2_res = apply_or_update_voice_filter(
        draft_data,
        filter_name_or_id=layer2_filter,
        strength=layer2_strength,
        segment_id=compound_res["compound_segment_id"],
        enabled=True,
        pitch=layer2_pitch,
        timbre=layer2_timbre,
    )

    readback = read_two_layer_voice_structure(draft_data, draft_dir=draft_dir)
    return {
        "compound_segment_id": compound_res["compound_segment_id"],
        "combination_audio_path": compound_res["combination_audio_path"],
        "rendered_combination_audio": compound_res["rendered_combination_audio"],
        "layer1": layer1_results,
        "compound": compound_res,
        "layer2": layer2_res,
        "readback": readback,
    }


def read_two_layer_voice_structure(
    draft_data: Dict[str, Any],
    draft_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Programmatically inspect and read back all 1-layer and 2-layer voice structures in a CapCut draft.
    Verifies both outer `materials.audio_effects` (Layer 2 on compound clips or Layer 1 on regular clips)
    and inner `subdraft` `materials.audio_effects` (Layer 1 inside compound clips).
    """
    materials = draft_data.get("materials") or {}
    outer_effs = {e["id"]: e for e in materials.get("audio_effects", []) if isinstance(e, dict) and "id" in e}
    outer_drafts = {d["id"]: d for d in materials.get("drafts", []) if isinstance(d, dict) and "id" in d}
    outer_audios = {a["id"]: a for a in materials.get("audios", []) if isinstance(a, dict) and "id" in a}

    audio_segments_report: List[Dict[str, Any]] = []
    two_layer_count = 0

    for t_idx, tr in enumerate(draft_data.get("tracks", [])):
        if tr.get("type") != "audio":
            continue
        track_muted = bool(int(tr.get("attribute", 0)) & 1)
        for s_idx, seg in enumerate(tr.get("segments", [])):
            refs = seg.get("extra_material_refs") or []
            seg_outer_effs = [outer_effs[r] for r in refs if r in outer_effs]
            seg_draft_mats = [outer_drafts[r] for r in refs if r in outer_drafts]
            aud_mat = outer_audios.get(seg.get("material_id", ""), {})

            entry: Dict[str, Any] = {
                "track_index": t_idx,
                "track_muted": track_muted,
                "segment_index": s_idx,
                "segment_id": seg.get("id"),
                "material_id": seg.get("material_id"),
                "material_name": aud_mat.get("name", ""),
                "material_path": aud_mat.get("path", ""),
                "target_timerange": seg.get("target_timerange"),
                "source_timerange": seg.get("source_timerange"),
                "volume": seg.get("volume", 1.0),
                "is_compound": bool(seg_draft_mats),
                "outer_voice_filters": [
                    {
                        "id": e.get("id"),
                        "name": e.get("name"),
                        "resource_id": e.get("resource_id"),
                        "third_resource_id": e.get("third_resource_id"),
                        "strength": _extract_audio_adjust_dict(e)["strength"],
                        "pitch": _extract_audio_adjust_dict(e)["pitch"],
                        "timbre": _extract_audio_adjust_dict(e)["timbre"],
                        "path": e.get("path"),
                    }
                    for e in seg_outer_effs
                ],
                "inner_compound": None,
                "is_two_layer_voice": False,
            }

            if seg_draft_mats:
                d_mat = seg_draft_mats[0]
                inner_draft = d_mat.get("draft")
                sub_id = (inner_draft or {}).get("id") or ""
                if (not inner_draft or not inner_draft.get("tracks")) and draft_dir and sub_id:
                    sub_path = os.path.join(draft_dir, "subdraft", sub_id, "draft_content.json")
                    if os.path.isfile(sub_path):
                        with open(sub_path, "r", encoding="utf-8") as f:
                            inner_draft = json.load(f)

                inner_segments_info: List[Dict[str, Any]] = []
                has_inner_filter = False
                if isinstance(inner_draft, dict):
                    sub_id = inner_draft.get("id", sub_id)
                    imats = inner_draft.get("materials") or {}
                    ieffs = {e["id"]: e for e in imats.get("audio_effects", []) if isinstance(e, dict) and "id" in e}
                    iauds = {a["id"]: a for a in imats.get("audios", []) if isinstance(a, dict) and "id" in a}
                    for itr in inner_draft.get("tracks", []):
                        if itr.get("type") != "audio":
                            continue
                        for iseg in itr.get("segments", []):
                            irefs = iseg.get("extra_material_refs") or []
                            iseg_effs = [ieffs[r] for r in irefs if r in ieffs]
                            if iseg_effs:
                                has_inner_filter = True
                            iaud = iauds.get(iseg.get("material_id", ""), {})
                            inner_segments_info.append(
                                {
                                    "segment_id": iseg.get("id"),
                                    "material_id": iseg.get("material_id"),
                                    "material_name": iaud.get("name", ""),
                                    "material_path": iaud.get("path", ""),
                                    "target_timerange": iseg.get("target_timerange"),
                                    "source_timerange": iseg.get("source_timerange"),
                                    "volume": iseg.get("volume", 1.0),
                                    "layer1_voice_filters": [
                                        {
                                            "id": e.get("id"),
                                            "name": e.get("name"),
                                            "resource_id": e.get("resource_id"),
                                            "third_resource_id": e.get("third_resource_id"),
                                            "strength": _extract_audio_adjust_dict(e)["strength"],
                                            "pitch": _extract_audio_adjust_dict(e)["pitch"],
                                            "timbre": _extract_audio_adjust_dict(e)["timbre"],
                                            "path": e.get("path"),
                                        }
                                        for e in iseg_effs
                                    ],
                                }
                            )

                entry["inner_compound"] = {
                    "draft_material_id": d_mat.get("id"),
                    "combination_id": d_mat.get("combination_id"),
                    "subdraft_id": sub_id,
                    "subdraft_name": (inner_draft or {}).get("name", ""),
                    "inner_segments": inner_segments_info,
                }
                if has_inner_filter and entry["outer_voice_filters"]:
                    entry["is_two_layer_voice"] = True
                    two_layer_count += 1

            audio_segments_report.append(entry)

    return {
        "total_audio_segments": len(audio_segments_report),
        "two_layer_voice_count": two_layer_count,
        "has_two_layer_voice": two_layer_count > 0,
        "segments": audio_segments_report,
    }

