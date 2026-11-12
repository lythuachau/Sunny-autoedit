"""
FFmpeg draft timeline preview and a separate Lyra CLI bridge.
Effect rendering is an explicitly enabled approximation, not execution of CapCut native templates.
"""

import os
import re
import json
import math
import time
import shutil
import subprocess
from typing import Dict, List, Optional, Tuple, Any

import config
from src.utils.logger import logger
from src.pyJianYingDraft.color_adjustment import (
    read_color_adjustments,
    build_ffmpeg_vf_from_color_adjustments,
    read_track_mute_states,
)
from src.pyJianYingDraft.voice_compound import (
    build_ffmpeg_af_from_mdsp_preset,
    render_subdraft_combination_audio,
    read_two_layer_voice_structure,
)


RESOLUTION_MAP: Dict[str, Tuple[int, int]] = {
    "480P": (854, 480),
    "720P": (1280, 720),
    "1080P": (1920, 1080),
    "2K": (2560, 1440),
    "4K": (3840, 2160),
    "8K": (7680, 4320),
}

# CapCut 9.7.1.4203 4 Skin ("Làn da") resource IDs
CAPCUT_SKIN_RESOURCE_IDS = {
    "7408393759580327174": "smooth",           # Làm mịn da
    "6976822940608238093": "smooth",
    "7408430474407791877": "brighten",         # Làm sáng da
    "6998408303826965006": "brighten",
    "7445181021638627841": "acne_removal",     # Xóa vết thâm (catalog ID: 7445181021638627841)
    "7502287385028218129": "wrinkle_removal",  # Xóa nhăn (catalog ID: 7502287385028218129)
    "7127560078508429831": "wrinkle_removal",
}


def resolve_ffmpeg_binary() -> str:
    """Locate CapCut's bundled ffmpeg.exe or fall back to system ffmpeg."""
    if os.path.isfile(config.CAPCUT_FFMPEG_PATH):
        return config.CAPCUT_FFMPEG_PATH
    which_ff = shutil.which("ffmpeg")
    if which_ff:
        return which_ff
    raise FileNotFoundError(
        f"ffmpeg binary not found at {config.CAPCUT_FFMPEG_PATH} or in system PATH"
    )


def resolve_ffprobe_binary() -> Optional[str]:
    """Locate CapCut's bundled ffprobe.exe or system ffprobe."""
    cand = os.path.join(config.CAPCUT_APP_DIR, "ffprobe.exe")
    if os.path.isfile(cand):
        return cand
    return shutil.which("ffprobe")


def resolve_draft_media_path(raw_path: str, draft_dir: str) -> str:
    """Resolve ##_draftpath_placeholder_<UUID>_##/ relative paths to absolute paths."""
    if not raw_path:
        return ""
    cleaned = re.sub(r"^##_draftpath_placeholder_[^#]+_##[\\/]*", "", raw_path)
    if cleaned != raw_path:
        candidate = os.path.join(draft_dir, cleaned.replace("/", os.sep))
        if os.path.exists(candidate):
            return os.path.abspath(candidate)
    if os.path.exists(raw_path):
        return os.path.abspath(raw_path)
    rel_candidate = os.path.join(draft_dir, raw_path.lstrip("./\\").replace("/", os.sep))
    if os.path.exists(rel_candidate):
        return os.path.abspath(rel_candidate)
    return raw_path


class LyraCliBridge:
    """
    Bridge to CapCut 9.7.1.4203 built-in headless CLI engine (`lyra_cli_client.dll`).
    """

    PIPE_NAME = r"\\.\pipe\vecreator-lyra-cli-v1-capcut"

    def __init__(self, dll_path: Optional[str] = None):
        self.dll_path = dll_path or config.CAPCUT_LYRA_DLL_PATH

    def is_available(self) -> Dict[str, Any]:
        pipe_exists = os.path.exists(self.PIPE_NAME)
        dll_exists = os.path.isfile(self.dll_path)
        return {
            "dll_path": self.dll_path,
            "dll_exists": dll_exists,
            "pipe_name": self.PIPE_NAME,
            "pipe_active": pipe_exists,
            "supported_namespaces": [
                "lyra-cli draft project (create, list, duplicate, delete, import, info)",
                "lyra-cli draft video / audio / text / sticker / effect / filter / transition / mask / keyframe",
                "lyra-cli draft export --ref local://<draft> --output <mp4>",
                "lyra-cli lint draft --input <draft_path> --suite basic --fail-on error",
                "lyra-cli media asr / beats / vad / loudness / compress / trim-video",
                "lyra-cli draft algo tts",
            ],
        }


class FFmpegDirectDraftRenderer:
    """
    Strict Multi-Segment CapCut Draft Renderer.
    Reads `draft_content.json` / `draft_info.json` from a CapCut draft folder or server draft dir
    and renders the complete video/image/audio timeline directly to MP4 via CapCut's `ffmpeg.exe`.
    """

    def __init__(self, ffmpeg_bin: Optional[str] = None):
        self.ffmpeg_bin = ffmpeg_bin or resolve_ffmpeg_binary()
        self.ffprobe_bin = resolve_ffprobe_binary()

    def _validate_media_file(self, path: str, raw_path: str, kind: str, seg_id: str) -> None:
        """Strictly verify media file existence, non-zero size, and container/stream readability."""
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(
                f"[HeadlessRenderer] Missing {kind} media file for segment {seg_id}: "
                f"raw_path={raw_path!r}, resolved_path={path!r}"
            )
        if os.path.getsize(path) <= 0:
            raise RuntimeError(
                f"[HeadlessRenderer] Empty (0-byte) {kind} media file for segment {seg_id}: {path!r}"
            )
        if self.ffprobe_bin:
            proc = subprocess.run(
                [
                    self.ffprobe_bin,
                    "-v",
                    "error",
                    "-show_entries",
                    "stream=codec_type",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    path,
                ],
                capture_output=True,
                text=True,
                timeout=8,
            )
            if proc.returncode != 0 or not (proc.stdout or "").strip():
                raise RuntimeError(
                    f"[HeadlessRenderer] Corrupt or unreadable {kind} media file for segment {seg_id}: "
                    f"{path!r} ({(proc.stderr or 'no valid media streams').strip()[:160]})"
                )

    def _has_audio_stream(self, path: str) -> bool:
        ext = os.path.splitext(path)[1].lower()
        if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
            return False
        if not self.ffprobe_bin:
            return True
        try:
            proc = subprocess.run(
                [
                    self.ffprobe_bin,
                    "-v",
                    "error",
                    "-select_streams",
                    "a:0",
                    "-show_entries",
                    "stream=codec_type",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    path,
                ],
                capture_output=True,
                text=True,
                timeout=5,
            )
            return proc.returncode == 0 and "audio" in proc.stdout.lower()
        except Exception:
            return False

    @staticmethod
    def _extract_skin_vf_for_segment(
        seg: Dict[str, Any],
        effects_by_id: Dict[str, Dict[str, Any]],
    ) -> Tuple[List[str], Dict[str, float]]:
        """Extract CapCut 4-item Skin ('Làn da') intensities and convert to FFmpeg filters."""
        skin_vals: Dict[str, float] = {}
        for ref_id in seg.get("extra_material_refs") or []:
            eff = effects_by_id.get(ref_id)
            if not eff or eff.get("type") != "figure":
                continue
            rid = str(eff.get("resource_id") or "")
            trid = str(eff.get("third_resource_id") or "")
            skin_key = CAPCUT_SKIN_RESOURCE_IDS.get(rid) or CAPCUT_SKIN_RESOURCE_IDS.get(trid)
            if not skin_key:
                continue
            val = float(eff.get("value") or 0.0)
            if val <= 0.0 and eff.get("adjust_params"):
                val = float((eff["adjust_params"][0] or {}).get("value") or 0.0)
            if val > 0.0:
                skin_vals[skin_key] = round(val, 4)

        vf_parts: List[str] = []
        smooth_v = skin_vals.get("smooth", 0.0)
        acne_v = skin_vals.get("acne_removal", 0.0)
        wrinkle_v = skin_vals.get("wrinkle_removal", 0.0)
        bright_v = skin_vals.get("brighten", 0.0)

        # 1. Smooth (`7408393759580327174`) + Acne Removal (`7445181021638627841`) + Wrinkle Removal (`7502287385028218129`)
        denoise_strength = max(0.0, min(10.0, smooth_v * 4.8 + acne_v * 2.8 + wrinkle_v * 2.6))
        if denoise_strength > 0.02:
            sigma_s = round(max(0.5, min(12.0, denoise_strength * 0.95)), 2)
            sigma_r = round(max(0.05, min(0.65, denoise_strength * 0.045)), 3)
            vf_parts.append(f"bilateral=sigmaS={sigma_s}:sigmaR={sigma_r}")

        # 2. Acne Removal (`7445181021638627841`): targeted red-blemish neutralization + micro-texture softening
        if acne_v > 0.01:
            red_calm = round(-0.22 * acne_v, 3)
            yellow_warm = round(0.12 * acne_v, 3)
            k_lift = round(-0.18 * acne_v, 3)
            vf_parts.append(
                f"selectivecolor=correction_method=absolute:reds='{red_calm:.3f} {red_calm:.3f} {yellow_warm:.3f} {k_lift:.3f}'"
            )

        # 3. Wrinkle Removal (`7502287385028218129`): shadow crease lift + fine-line softening
        if wrinkle_v > 0.01:
            sh_lift = round(0.18 * wrinkle_v, 3)
            soft_amt = round(-0.55 * wrinkle_v, 2)
            vf_parts.append(f"colorbalance=rs={sh_lift:.3f}:gs={sh_lift:.3f}:bs={sh_lift:.3f}")
            vf_parts.append(f"unsharp=5:5:{soft_amt:.2f}:5:5:0.0")

        # 4. Brighten / Whitening (`7408430474407791877`): skin luma & warm-white radiance boost
        if bright_v > 0.01:
            b_boost = round(bright_v * 0.42, 4)
            hi_lift = round(bright_v * 0.14, 3)
            vf_parts.append(f"hue=b={b_boost}:s=1.03")
            vf_parts.append(f"colorbalance=rh={hi_lift:.3f}:gh={hi_lift:.3f}:bh={hi_lift:.3f}")

        return vf_parts, skin_vals

    def _ensure_subdraft_combination_audio(
        self,
        draft_data: Dict[str, Any],
        draft_dir: str,
    ) -> int:
        """
        Inspect all compound audio segments (`type == "combination"` or referencing `materials.drafts`)
        and `materials.drafts`. Whenever a referenced `Resources/combination/*.aac` file is missing on disk,
        regenerate it automatically from its embedded `inner_subdraft` via `render_subdraft_combination_audio`.
        """
        materials = draft_data.get("materials") or {}
        draft_mats = [d for d in (materials.get("drafts") or []) if isinstance(d, dict) and isinstance(d.get("draft"), dict)]
        if not draft_mats:
            return 0

        audio_mats_by_id = {
            str(m.get("id", "")): m
            for m in (materials.get("audios") or [])
            if isinstance(m, dict) and m.get("id")
        }
        draft_mats_by_id = {
            str(d.get("id") or ""): d
            for d in draft_mats
            if d.get("id")
        }
        draft_mats_by_comb_id = {
            str(d.get("combination_id") or d.get("id") or ""): d
            for d in draft_mats
        }

        regenerated = 0
        for trk in draft_data.get("tracks") or []:
            if not isinstance(trk, dict) or trk.get("type") != "audio":
                continue
            for seg in trk.get("segments") or []:
                if not isinstance(seg, dict):
                    continue
                mat_id = str(seg.get("material_id") or "")
                amat = audio_mats_by_id.get(mat_id)
                if not amat:
                    continue
                refs = [str(r) for r in (seg.get("extra_material_refs") or [])]
                matched_d_mat = next((draft_mats_by_id[r] for r in refs if r in draft_mats_by_id), None)
                raw_p = str(amat.get("path") or "")
                is_comb_seg = (
                    matched_d_mat is not None
                    or seg.get("type") == "combination"
                    or amat.get("type") == "combination"
                    or "Resources/combination/" in raw_p.replace("\\", "/")
                )
                if not is_comb_seg:
                    continue

                resolved_p = resolve_draft_media_path(raw_p, draft_dir)
                if os.path.isfile(resolved_p) and os.path.getsize(resolved_p) > 0:
                    continue

                # Compute target path inside draft_dir if raw_p uses placeholder or relative path
                d_mat = matched_d_mat
                if d_mat is None:
                    comb_id = str(amat.get("combination_id") or "")
                    d_mat = draft_mats_by_comb_id.get(comb_id) or (draft_mats[0] if draft_mats else None)

                cleaned = re.sub(r"^##_draftpath_placeholder_[^#]+_##[\\/]*", "", raw_p)
                if cleaned and cleaned != raw_p:
                    target_aac = os.path.join(draft_dir, cleaned.replace("/", os.sep))
                elif raw_p and os.path.isabs(raw_p):
                    target_aac = raw_p
                elif raw_p:
                    target_aac = os.path.join(draft_dir, raw_p.lstrip("./\\").replace("/", os.sep))
                else:
                    comb_id = str((d_mat or {}).get("combination_id") or (d_mat or {}).get("id") or "compound")
                    target_aac = os.path.join(draft_dir, "Resources", "combination", f"{comb_id}_audio.aac")

                if d_mat and isinstance(d_mat.get("draft"), dict):
                    os.makedirs(os.path.dirname(os.path.abspath(target_aac)), exist_ok=True)
                    render_subdraft_combination_audio(
                        d_mat["draft"],
                        target_aac,
                        draft_dir=draft_dir,
                        ffmpeg_bin=self.ffmpeg_bin,
                    )
                    amat["path"] = os.path.abspath(target_aac).replace("\\", "/")
                    regenerated += 1
        return regenerated

    def render_draft(
        self,
        draft_dir_or_file: str,
        output_mp4_path: str,
        resolution: Optional[str] = None,
        framerate: Optional[str] = None,
        timeout: float = 600.0,
        strict: bool = True,
        allow_approximate_effects: bool = False,
    ) -> Dict[str, Any]:
        """
        Render a CapCut draft folder or JSON file directly to an MP4 file.
        Supports >8 segments, transitions, Basic Color + HSL, Skin ('Làn da'),
        1-layer and 2-layer voice filters, track mute, and strict fail-fast validation.
        """
        start_ts = time.time()
        if os.path.isdir(draft_dir_or_file):
            draft_dir = os.path.abspath(draft_dir_or_file)
            json_path = os.path.join(draft_dir, "draft_content.json")
            if not os.path.isfile(json_path):
                json_path = os.path.join(draft_dir, "draft_info.json")
        else:
            json_path = os.path.abspath(draft_dir_or_file)
            draft_dir = os.path.dirname(json_path)

        if not os.path.isfile(json_path):
            raise FileNotFoundError(f"CapCut draft JSON not found at: {json_path}")

        with open(json_path, "r", encoding="utf-8") as f:
            draft_data = json.load(f)

        effect_groups = ("effects", "video_effects", "audio_effects", "hsl", "transitions", "drafts", "filters", "masks", "material_animations")
        has_effects = any((draft_data.get("materials") or {}).get(key) for key in effect_groups)
        if has_effects and not allow_approximate_effects:
            raise ValueError("This draft needs CapCut native effects. FFmpeg preview requires explicit allow_approximate_effects=True and is not native-verified.")

        # If draft has subdrafts (2-layer voice compound clips), ensure their combination audio exists on disk
        self._ensure_subdraft_combination_audio(draft_data, draft_dir)
        two_layer_info = read_two_layer_voice_structure(draft_data, draft_dir=draft_dir)

        canvas_cfg = draft_data.get("canvas_config") or {}
        width = int(canvas_cfg.get("width") or 1920)
        height = int(canvas_cfg.get("height") or 1080)

        if resolution and resolution.upper() in RESOLUTION_MAP:
            base_w, base_h = RESOLUTION_MAP[resolution.upper()]
            if height > width:
                width, height = base_h, base_w
            else:
                width, height = base_w, base_h

        width = max(16, (width // 2) * 2)
        height = max(16, (height // 2) * 2)

        fps = float(draft_data.get("fps") or 30.0)
        if framerate:
            m = re.search(r"(\d+)", str(framerate))
            if m:
                fps = float(m.group(1))
        fps_int = max(1, int(round(fps)))

        duration_us = int(draft_data.get("duration") or 0)
        materials = draft_data.get("materials") or {}
        tracks = draft_data.get("tracks") or []

        # Map materials by id
        video_mats = {m["id"]: m for m in (materials.get("videos") or []) if isinstance(m, dict) and "id" in m}
        audio_mats = {m["id"]: m for m in (materials.get("audios") or []) if isinstance(m, dict) and "id" in m}
        text_mats = {m["id"]: m for m in (materials.get("texts") or []) if isinstance(m, dict) and "id" in m}
        speed_mats = {m["id"]: m for m in (materials.get("speeds") or []) if isinstance(m, dict) and "id" in m}
        effects_by_id = {m["id"]: m for m in (materials.get("effects") or []) if isinstance(m, dict) and "id" in m}
        transitions_by_id = {m["id"]: m for m in (materials.get("transitions") or []) if isinstance(m, dict) and "id" in m}
        audio_effects_by_id = {m["id"]: m for m in (materials.get("audio_effects") or []) if isinstance(m, dict) and "id" in m}
        audio_fades_by_id = {m["id"]: m for m in (materials.get("audio_fades") or []) if isinstance(m, dict) and "id" in m}

        # Read back color adjustments per segment
        color_report = read_color_adjustments(draft_data)
        color_by_seg_id = {s["segment_id"]: s for s in color_report.get("segments", [])}

        # Collect timeline segments across all tracks, honoring track mute (attribute & 1)
        video_segments: List[Tuple[int, bool, Dict[str, Any]]] = []
        audio_segments: List[Tuple[int, Dict[str, Any]]] = []
        text_segments: List[Dict[str, Any]] = []
        muted_tracks_skipped: List[Dict[str, Any]] = []

        max_end_us = duration_us
        for trk_idx, trk in enumerate(tracks):
            if not isinstance(trk, dict):
                continue
            t_type = trk.get("type", "")
            attr = int(trk.get("attribute") or 0)
            is_muted = bool(attr & 1)
            if is_muted:
                muted_tracks_skipped.append({
                    "track_index": trk_idx,
                    "track_id": trk.get("id", ""),
                    "track_type": t_type,
                    "attribute": attr,
                })

            for seg in trk.get("segments") or []:
                if not isinstance(seg, dict):
                    continue
                if seg.get("visible") is False:
                    continue
                tr = seg.get("target_timerange") or {}
                s_us = int(tr.get("start") or 0)
                d_us = int(tr.get("duration") or 0)
                if s_us + d_us > max_end_us:
                    max_end_us = s_us + d_us

                if t_type == "video":
                    video_segments.append((trk_idx, is_muted, seg))
                elif t_type == "audio":
                    if not is_muted:
                        audio_segments.append((trk_idx, seg))
                elif t_type == "text":
                    text_segments.append(seg)

        total_duration_s = max(0.5, max_end_us / 1_000_000.0)
        os.makedirs(os.path.dirname(os.path.abspath(output_mp4_path)), exist_ok=True)

        # Validate & prepare ALL video segments (NO 8-segment cap!)
        prepared_video_items: List[Dict[str, Any]] = []
        prepared_audio_items: List[Dict[str, Any]] = []
        color_applied_count = 0
        skin_applied_count = 0
        transitions_applied_count = 0
        voice_filters_applied_count = 0

        for trk_idx, is_trk_muted, seg in video_segments:
            seg_id = str(seg.get("id", ""))
            mat_id = str(seg.get("material_id", ""))
            mat = video_mats.get(mat_id)
            if not mat:
                if strict:
                    raise RuntimeError(
                        f"[HeadlessRenderer] Missing video material {mat_id!r} referenced by segment {seg_id!r}"
                    )
                continue

            raw_p = str(mat.get("path") or "")
            resolved_p = resolve_draft_media_path(raw_p, draft_dir)
            if strict:
                self._validate_media_file(resolved_p, raw_p, "video/image", seg_id)
            elif not os.path.isfile(resolved_p):
                continue

            tr = seg.get("target_timerange") or {}
            src_tr = seg.get("source_timerange") or {}
            t_start = max(0.0, float(tr.get("start") or 0) / 1_000_000.0)
            t_dur = max(0.05, float(tr.get("duration") or 1_000_000) / 1_000_000.0)
            s_start = max(0.0, float(src_tr.get("start") or 0) / 1_000_000.0)
            s_dur = max(0.05, float(src_tr.get("duration") or tr.get("duration") or 1_000_000) / 1_000_000.0)

            speed_val = float(seg.get("speed") or 1.0)
            for ref_id in seg.get("extra_material_refs") or []:
                if ref_id in speed_mats:
                    spd_num = float(speed_mats[ref_id].get("speed") or 1.0)
                    if spd_num > 0:
                        speed_val = spd_num
                    break

            # Color adjustments VF
            seg_vf: List[str] = []
            seg_color = color_by_seg_id.get(seg_id)
            if seg_color:
                c_vf = build_ffmpeg_vf_from_color_adjustments(seg_color)
                if c_vf:
                    seg_vf.extend(c_vf)
                    color_applied_count += 1

            # Skin ('Làn da') VF
            skin_vf, skin_vals = self._extract_skin_vf_for_segment(seg, effects_by_id)
            if skin_vf:
                seg_vf.extend(skin_vf)
                skin_applied_count += 1

            # Filter (`type == "filter"`) VF
            for ref_id in seg.get("extra_material_refs") or []:
                eff = effects_by_id.get(ref_id)
                if eff and eff.get("type") == "filter":
                    f_val = float(eff.get("value") or 0.0)
                    if f_val > 0.01:
                        seg_vf.append(f"hue=s={1.0 + f_val * 0.25:.3f}:b={f_val * 0.15:.3f}")

            # Transition metadata on this segment
            trans_dur_s = 0.0
            trans_rid = ""
            trans_name = ""
            for ref_id in seg.get("extra_material_refs") or []:
                tr_mat = transitions_by_id.get(ref_id)
                if tr_mat:
                    trans_dur_s = max(0.0, float(tr_mat.get("duration") or 500_000) / 1_000_000.0)
                    trans_rid = str(tr_mat.get("resource_id") or tr_mat.get("effect_id") or ref_id)
                    trans_name = str(tr_mat.get("name") or "")
                    if trans_dur_s > 0:
                        transitions_applied_count += 1
                    break

            prepared_video_items.append({
                "segment_id": seg_id,
                "path": resolved_p,
                "t_start": t_start,
                "t_dur": t_dur,
                "s_start": s_start,
                "s_dur": s_dur,
                "speed": speed_val,
                "vf_extra": seg_vf,
                "transition_dur_s": trans_dur_s,
                "transition_resource_id": trans_rid,
                "transition_name": trans_name,
            })

            # If the video track is NOT muted and segment volume > 0 and file has an audio stream, include its audio!
            seg_vol = float(seg.get("volume", 1.0))
            if (not is_trk_muted) and seg_vol > 1e-4 and self._has_audio_stream(resolved_p):
                af_extra: List[str] = []
                for ref_id in seg.get("extra_material_refs") or []:
                    ae = audio_effects_by_id.get(ref_id)
                    if ae:
                        af_res = build_ffmpeg_af_from_mdsp_preset(ae)
                        if isinstance(af_res, list):
                            af_extra.extend([x for x in af_res if x and x != "anull"])
                            if af_res:
                                voice_filters_applied_count += 1
                        elif af_res and af_res != "anull":
                            af_extra.append(str(af_res))
                            voice_filters_applied_count += 1
                prepared_audio_items.append({
                    "segment_id": f"{seg_id}_vaudio",
                    "path": resolved_p,
                    "t_start": t_start,
                    "t_dur": t_dur,
                    "s_start": s_start,
                    "s_dur": s_dur,
                    "speed": speed_val,
                    "volume": seg_vol,
                    "af_extra": af_extra,
                    "fade_in_s": 0.0,
                    "fade_out_s": 0.0,
                })

        # Validate & prepare ALL audio segments on non-muted audio tracks
        for trk_idx, seg in audio_segments:
            seg_id = str(seg.get("id", ""))
            mat_id = str(seg.get("material_id", ""))
            mat = audio_mats.get(mat_id)
            if not mat:
                if strict:
                    raise RuntimeError(
                        f"[HeadlessRenderer] Missing audio material {mat_id!r} referenced by segment {seg_id!r}"
                    )
                continue

            raw_p = str(mat.get("path") or "")
            resolved_p = resolve_draft_media_path(raw_p, draft_dir)
            if strict:
                self._validate_media_file(resolved_p, raw_p, "audio", seg_id)
            elif not os.path.isfile(resolved_p):
                continue

            tr = seg.get("target_timerange") or {}
            src_tr = seg.get("source_timerange") or {}
            t_start = max(0.0, float(tr.get("start") or 0) / 1_000_000.0)
            t_dur = max(0.05, float(tr.get("duration") or 1_000_000) / 1_000_000.0)
            s_start = max(0.0, float(src_tr.get("start") or 0) / 1_000_000.0)
            s_dur = max(0.05, float(src_tr.get("duration") or tr.get("duration") or 1_000_000) / 1_000_000.0)
            vol = float(seg.get("volume", 1.0))

            speed_val = float(seg.get("speed") or 1.0)
            for ref_id in seg.get("extra_material_refs") or []:
                if ref_id in speed_mats:
                    spd_num = float(speed_mats[ref_id].get("speed") or 1.0)
                    if spd_num > 0:
                        speed_val = spd_num
                    break

            af_extra: List[str] = []
            fade_in_s = 0.0
            fade_out_s = 0.0
            for ref_id in seg.get("extra_material_refs") or []:
                ae = audio_effects_by_id.get(ref_id)
                if ae:
                    af_res = build_ffmpeg_af_from_mdsp_preset(ae)
                    if isinstance(af_res, list):
                        af_extra.extend([x for x in af_res if x and x != "anull"])
                        if af_res:
                            voice_filters_applied_count += 1
                    elif af_res and af_res != "anull":
                        af_extra.append(str(af_res))
                        voice_filters_applied_count += 1
                afade = audio_fades_by_id.get(ref_id)
                if afade:
                    fade_in_s = float(afade.get("fade_in_duration") or 0) / 1_000_000.0
                    fade_out_s = float(afade.get("fade_out_duration") or 0) / 1_000_000.0

            prepared_audio_items.append({
                "segment_id": seg_id,
                "path": resolved_p,
                "t_start": t_start,
                "t_dur": t_dur,
                "s_start": s_start,
                "s_dur": s_dur,
                "speed": speed_val,
                "volume": vol,
                "af_extra": af_extra,
                "fade_in_s": fade_in_s,
                "fade_out_s": fade_out_s,
            })

        cmd = [
            self.ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            # Base canvas input [0:v]
            "-f",
            "lavfi",
            "-i",
            f"color=c=#12131a:s={width}x{height}:r={fps_int}:d={total_duration_s:.3f}",
            # Base silent stereo audio [1:a]
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=channel_layout=stereo:sample_rate=44100:d={total_duration_s:.3f}",
        ]

        # Add ALL video/image inputs (no [:8] limit!)
        input_idx = 2
        v_input_specs: List[Tuple[int, Dict[str, Any]]] = []
        for v_item in prepared_video_items:
            v_path = v_item["path"]
            t_dur = v_item["t_dur"]
            s_start = v_item["s_start"]
            s_dur = v_item["s_dur"]
            ext = os.path.splitext(v_path)[1].lower()
            if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
                cmd.extend(["-loop", "1", "-t", f"{t_dur:.3f}", "-i", v_path])
            else:
                read_dur = max(t_dur, s_dur)
                cmd.extend(["-ss", f"{s_start:.3f}", "-t", f"{read_dur:.3f}", "-i", v_path])
            v_input_specs.append((input_idx, v_item))
            input_idx += 1

        # Add ALL audio inputs (no [:8] limit!)
        a_input_specs: List[Tuple[int, Dict[str, Any]]] = []
        for a_item in prepared_audio_items:
            a_path = a_item["path"]
            t_dur = a_item["t_dur"]
            s_start = a_item["s_start"]
            s_dur = a_item["s_dur"]
            read_dur = max(t_dur, s_dur)
            cmd.extend(["-ss", f"{s_start:.3f}", "-t", f"{read_dur:.3f}", "-i", a_path])
            a_input_specs.append((input_idx, a_item))
            input_idx += 1

        # Construct filter_complex
        filter_parts: List[str] = []
        last_v = "0:v"

        for idx_i, (in_idx, v_item) in enumerate(v_input_specs):
            t_start = v_item["t_start"]
            t_dur = v_item["t_dur"]
            speed_val = v_item["speed"]
            vf_extra = v_item["vf_extra"]
            trans_dur = min(v_item["transition_dur_s"], t_dur * 0.45)

            scaled_lbl = f"vscaled{idx_i}"
            out_lbl = f"vout{idx_i}"

            chain = [
                f"scale={width}:{height}:force_original_aspect_ratio=decrease",
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black",
            ]
            if abs(speed_val - 1.0) > 0.01 and speed_val > 0:
                chain.append(f"setpts=(PTS-STARTPTS)/{speed_val:.4f}")
            else:
                chain.append("setpts=PTS-STARTPTS")

            if vf_extra:
                chain.extend(vf_extra)

            overlay_x = "0"
            overlay_y = "0"
            if trans_dur > 0.02:
                fade_out_st = max(0.0, t_dur - trans_dur)
                chain.append("format=yuva420p")
                chain.append(f"fade=t=out:st={fade_out_st:.3f}:d={trans_dur:.3f}:alpha=1")

            chain.append(f"setpts=PTS+{t_start:.3f}/TB")
            filter_parts.append(f"[{in_idx}:v]{','.join(chain)}[{scaled_lbl}]")

            end_t = t_start + t_dur
            filter_parts.append(
                f"[{last_v}][{scaled_lbl}]overlay=x={overlay_x}:y={overlay_y}:enable='between(t,{t_start:.3f},{end_t:.3f})'[{out_lbl}]"
            )
            last_v = out_lbl

        # Mix audio tracks with normalize=0 so exact clip volumes are preserved!
        if a_input_specs:
            mix_labels = ["[1:a]"]
            for idx_a, (in_idx, a_item) in enumerate(a_input_specs):
                t_start = a_item["t_start"]
                t_dur = a_item["t_dur"]
                vol = a_item["volume"]
                speed_val = a_item["speed"]
                af_extra = a_item["af_extra"]
                fade_in_s = a_item["fade_in_s"]
                fade_out_s = a_item["fade_out_s"]

                delay_ms = int(round(t_start * 1000))
                albl = f"adelay{idx_a}"
                achain: List[str] = []

                if abs(speed_val - 1.0) > 0.01 and 0.5 <= speed_val <= 2.0:
                    achain.append(f"atempo={speed_val:.4f}")
                if af_extra:
                    achain.extend(af_extra)
                if fade_in_s > 0.01:
                    achain.append(f"afade=t=in:st=0:d={fade_in_s:.3f}")
                if fade_out_s > 0.01 and t_dur > fade_out_s:
                    achain.append(f"afade=t=out:st={max(0.0, t_dur - fade_out_s):.3f}:d={fade_out_s:.3f}")

                achain.append(f"volume={vol:.4f}")
                achain.append(f"adelay={delay_ms}|{delay_ms}")

                filter_parts.append(f"[{in_idx}:a]{','.join(achain)}[{albl}]")
                mix_labels.append(f"[{albl}]")

            filter_parts.append(
                f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0[aout]"
            )
            last_a = "[aout]"
        else:
            last_a = "1:a"

        # Use -filter_complex_script when filter graph is large (>12 segments) to avoid Windows command line length limits
        filter_script_path: Optional[str] = None
        if filter_parts:
            filter_graph_str = ";".join(filter_parts)
            if len(filter_graph_str) > 6000:
                filter_script_path = f"{output_mp4_path}.filter_complex.txt"
                with open(filter_script_path, "w", encoding="utf-8") as fsf:
                    fsf.write(filter_graph_str)
                cmd.extend(["-filter_complex_script", filter_script_path])
            else:
                cmd.extend(["-filter_complex", filter_graph_str])
            v_map = f"[{last_v}]" if last_v != "0:v" else "0:v"
            cmd.extend(["-map", v_map, "-map", last_a])
        else:
            cmd.extend(["-map", "0:v", "-map", "1:a"])

        cmd.extend([
            "-c:v",
            "mpeg4",
            "-q:v",
            "3",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(fps_int),
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-t",
            f"{total_duration_s:.3f}",
            "-movflags",
            "+faststart",
            output_mp4_path,
        ])

        logger.info(
            f"[HeadlessRenderer] Rendering draft {json_path} -> {output_mp4_path} "
            f"({width}x{height} @ {fps_int}fps, {total_duration_s:.2f}s, "
            f"video_segs={len(prepared_video_items)}, audio_segs={len(prepared_audio_items)})"
        )
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        finally:
            if filter_script_path and os.path.isfile(filter_script_path):
                try:
                    os.remove(filter_script_path)
                except OSError:
                    pass

        if proc.returncode != 0:
            # Strict error reporting: NEVER silently substitute a blank canvas!
            err_msg = (proc.stderr or proc.stdout or "Unknown FFmpeg error").strip()
            logger.error(f"[HeadlessRenderer] Render failed with exit code {proc.returncode}: {err_msg}")
            if os.path.isfile(output_mp4_path):
                try:
                    os.remove(output_mp4_path)
                except OSError:
                    pass
            raise RuntimeError(f"FFmpeg headless render failed (exit {proc.returncode}): {err_msg}")

        if not os.path.isfile(output_mp4_path) or os.path.getsize(output_mp4_path) <= 0:
            raise RuntimeError(f"FFmpeg headless render produced an empty or missing file: {output_mp4_path}")

        elapsed = round(time.time() - start_ts, 3)
        file_size = os.path.getsize(output_mp4_path)
        return {
            "status": "completed",
            "engine": "ffmpeg_preview",
            "native_equivalence_verified": False,
            "approximate_effects": has_effects,
            "native_templates_rendered": False,
            "ffmpeg_binary": self.ffmpeg_bin,
            "draft_json": json_path,
            "output_path": os.path.abspath(output_mp4_path),
            "file_size_bytes": file_size,
            "width": width,
            "height": height,
            "fps": fps_int,
            "duration_sec": round(total_duration_s, 3),
            "video_segments_rendered": len(prepared_video_items),
            "audio_segments_rendered": len(prepared_audio_items),
            "text_segments_count": len(text_segments),
            "muted_tracks_skipped": muted_tracks_skipped,
            "color_adjustments_applied": color_applied_count,
            "skin_effects_applied": skin_applied_count,
            "transitions_applied": transitions_applied_count,
            "voice_filters_applied": voice_filters_applied_count,
            "two_layer_voice_compounds": two_layer_info.get("two_layer_voice_count", 0),
            "elapsed_sec": elapsed,
        }
