from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from draft_ai_agent.draft_store import DraftStore
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field

from .ai_providers import CompletionRequest, get_provider
from .audio import merge_ranges, seconds_to_us
from .capcut_env import default_capcut_drafts_dir
from .context_cards import (
    IMAGE_EXTENSIONS,
    VIDEO_EXTENSIONS,
    BestWindow,
    ContextCard,
    ContextCardStore,
    QualityMetrics,
    compute_reference_histogram,
    cosine_similarity,
    fold_vietnamese,
    generate_contact_sheet_and_quality,
    stream_sha256,
)
from .draft import ensure_native_template, mate_library
from .media import file_hash, probe_media
from types import SimpleNamespace
from .models import SourceSpan, Word
from .presentation import clean_placeholder_font_paths
from .project import LOCAL_ZONE, ProjectT, derive_smart_title
from .providers import AudioProviders, ProviderCache, ProviderError, environment_key
from .settings import ConfigurationStore, StudioConfiguration
from .skills import SkillRegistry
from .skills.builtins.text_effect_pack import extract_auto_keywords
from .subtitles import correct_subtitles
from .text_highlights import apply_text_highlights
from .transition_pool import resolve_transition
from .workflow import write_json

AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
SCRIPT_EXTENSIONS = {".txt", ".srt"}
JUNK_EXTENSIONS = {".sendanywhere", ".tmp", ".part", ".crdownload", ".bak"}
JUNK_FILENAMES = {"thumbs.db", ".ds_store", "desktop.ini"}
_BGM_PREFIXES = ("bgm_", "nhac_", "music_", "nhac_nen_")
_VOICE_VIDEO_HINTS = (
    "voice",
    "audio",
    "ghiam",
    "ghi_am",
    "thuam",
    "thu_am",
    "thoai",
    "loithoai",
    "loi_thoai",
    "longtieng",
    "long_tieng",
    "kichban",
    "kich_ban",
    "amthanh",
    "am_thanh",
    "record",
    "script",
    "speaking",
    "talk",
)
_VOICE_TOKEN_RE = re.compile(r"(?:^|[_\-/.\s])(?:vo|doc|hook)(?:$|[_\-/.\s\d])")
_VERSION_SUFFIX_RE = re.compile(
    r"(?:\s*\(\d+\)|\s*[-_](?:v\d+|copy|fix\d*|final\d*|\d+))+$", re.IGNORECASE
)
_CREATION_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)

STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "tiktok_fast": {
        "id": "tiktok_fast",
        "label": "⚡ Kiến thức TikTok nhanh",
        "min_sec": 1.4,
        "target_sec": 2.4,
        "max_sec": 3.2,
        "transition_name": "Hòa tan",
        "transition_ms": 280,
        "ken_burns": True,
        "color_skin": True,
    },
    "jewelry_luxury": {
        "id": "jewelry_luxury",
        "label": "💎 Trang sức sang trọng",
        "min_sec": 2.6,
        "target_sec": 3.8,
        "max_sec": 5.0,
        "transition_name": "Hòa tan",
        "transition_ms": 350,
        "ken_burns": True,
        "color_skin": True,
    },
    "storytelling": {
        "id": "storytelling",
        "label": "📖 Kể chuyện gần gũi",
        "min_sec": 3.0,
        "target_sec": 4.2,
        "max_sec": 5.8,
        "transition_name": "Hòa tan",
        "transition_ms": 350,
        "ken_burns": True,
        "color_skin": True,
    },
}


def _now_iso() -> str:
    return datetime.now(LOCAL_ZONE).isoformat(timespec="seconds")


def _stage_draft_media(src: Path, dest_dir: Path, filename: str) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    staged = dest_dir / filename
    if staged.is_file():
        return staged
    try:
        os.link(src, staged)
    except OSError:
        shutil.copy2(src, staged)
    return staged


def _safe_slug(text: str, max_len: int = 40) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", str(text or "")).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    return (cleaned[:max_len] or "AutoDraft").strip("_")


def _parse_glossary(glossary_text: str) -> tuple[list[tuple[str, str]], list[str]]:
    replacements: list[tuple[str, str]] = []
    canonical_terms: list[str] = []
    for raw_line in str(glossary_text or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=>" in line:
            left, right = line.split("=>", 1)
            wrong = left.strip()
            correct = right.strip()
            if wrong and correct:
                replacements.append((wrong, correct))
                canonical_terms.append(correct)
        else:
            canonical_terms.append(line)
    replacements.sort(key=lambda pair: len(pair[0]), reverse=True)
    return replacements, canonical_terms


def apply_stt_glossary(text: str, glossary_text: str) -> str:
    """Apply user-configured STT spelling corrections and canonical capitalization."""
    result = str(text or "")
    if not result.strip() or not str(glossary_text or "").strip():
        return result
    replacements, canonical_terms = _parse_glossary(glossary_text)
    for wrong, correct in replacements:
        pattern = re.compile(
            rf"(?<!\w){re.escape(wrong)}(?!\w)", re.IGNORECASE | re.UNICODE
        )
        result = pattern.sub(correct, result)
    for term in canonical_terms:
        pattern = re.compile(
            rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE | re.UNICODE
        )
        result = pattern.sub(term, result)
    return result


def _md5_fast(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _fast_voice_md5(path: Path, size_bytes: int) -> str:
    if size_bytes <= 50 * 1024 * 1024:
        return _md5_fast(path)
    digest = hashlib.md5()
    digest.update(str(size_bytes).encode("ascii"))
    chunk_sz = 8 * 1024 * 1024
    with path.open("rb") as stream:
        digest.update(stream.read(chunk_sz))
        if size_bytes > chunk_sz:
            stream.seek(max(0, size_bytes - chunk_sz))
            digest.update(stream.read(chunk_sz))
    return digest.hexdigest()


def _matches_voice_hint(rel_or_name: str) -> bool:
    folded = fold_vietnamese(rel_or_name).replace(" ", "_")
    if any(tok in folded for tok in _VOICE_VIDEO_HINTS):
        return True
    return bool(_VOICE_TOKEN_RE.search(folded))


def _probe_media_audio_info(path: Path) -> tuple[bool, float]:
    """Return (has_audio_stream, duration_seconds) for audio or video containers."""
    try:
        out = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=codec_type",
                "-show_entries",
                "format=duration",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=12,
            creationflags=_CREATION_FLAGS,
        )
        data = json.loads(out.stdout or "{}")
        streams = data.get("streams") or []
        has_audio = bool(streams)
        dur = max(0.0, float((data.get("format") or {}).get("duration") or 0.0))
        return has_audio, dur
    except (OSError, ValueError, subprocess.SubprocessError):
        if path.suffix.lower() == ".wav":
            try:
                with wave.open(str(path), "rb") as w:
                    rate = w.getframerate() or 44100
                    return (w.getnchannels() > 0, w.getnframes() / float(rate))
            except Exception:
                return False, 0.0
        return False, 0.0


def _probe_audio_duration_s(path: Path) -> float:
    has_audio, dur = _probe_media_audio_info(path)
    return dur if has_audio or path.suffix.lower() in AUDIO_EXTENSIONS else 0.0


def build_voice_entry(
    path: Path,
    *,
    rel_path: str = "",
    require_audio: bool = True,
) -> dict[str, Any]:
    """Inspect an audio file or .MOV/.MP4 recording and build a standardized voice entry."""
    target = Path(path).expanduser().resolve()
    if not target.is_file():
        raise ValueError(f"Không tìm thấy tệp giọng đọc: {target}")
    ext = target.suffix.lower()
    if ext not in AUDIO_EXTENSIONS and ext not in VIDEO_EXTENSIONS:
        raise ValueError(
            f"Định dạng '{target.name}' chưa hỗ trợ làm giọng đọc (hỗ trợ Audio và Video .mov/.mp4)."
        )
    st = target.stat()
    has_audio, raw_dur = _probe_media_audio_info(target)
    if require_audio and not has_audio:
        raise ValueError(
            f"Tệp '{target.name}' không có luồng âm thanh (video câm), không thể dùng làm giọng đọc."
        )
    dur_s = round(raw_dur, 2)
    is_video = ext in VIDEO_EXTENSIONS
    return {
        "path": str(target),
        "rel_path": rel_path or target.name,
        "name": target.name,
        "size_bytes": st.st_size,
        "mtime": st.st_mtime,
        "mtime_iso": datetime.fromtimestamp(st.st_mtime, LOCAL_ZONE).strftime(
            "%Y-%m-%d %H:%M"
        ),
        "duration_s": dur_s,
        "md5": _fast_voice_md5(target, st.st_size),
        "family_key": _audio_family_key(target.stem),
        "source_kind": "video_voice" if is_video else "audio",
        "is_video_voice": is_video,
        "has_audio": bool(has_audio),
        "is_exact_duplicate": False,
        "duplicate_of": "",
        "is_latest_version": True,
        "superseded_by": "",
        "short_clip_warning": 0.0 < dur_s < 5.0,
        "recommended_selected": bool(has_audio),
    }


def _audio_family_key(stem: str) -> str:
    cleaned = _VERSION_SUFFIX_RE.sub("", stem.strip())
    return fold_vietnamese(cleaned).replace(" ", "_") or fold_vietnamese(stem)


def scan_folder(
    folder_path: str,
    *,
    project_root: str = "",
    card_store: ContextCardStore | None = None,
) -> dict[str, Any]:
    """Read-only deep scan of a raw production folder (audio, MOV voice, scripts & B-roll/images)."""
    t0 = time.perf_counter()
    raw = str(folder_path or "").strip().strip('"').strip("'")
    if not raw:
        raise ValueError("Vui lòng nhập hoặc chọn đường dẫn thư mục bài quay.")
    root = Path(raw).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"Thư mục không tồn tại trên máy: {root}")

    audio_entries: list[dict[str, Any]] = []
    bgm_candidates: list[dict[str, Any]] = []
    script_files: list[dict[str, Any]] = []
    media_files: list[dict[str, Any]] = []
    subfolder_stats: dict[str, dict[str, Any]] = {}
    skipped_junk_count = 0
    total_media_bytes = 0

    for current_dir, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        cur_path = Path(current_dir)
        rel_dir = "." if cur_path == root else str(cur_path.relative_to(root)).replace("\\", "/")
        for name in sorted(filenames):
            fpath = cur_path / name
            low_name = name.casefold()
            ext = fpath.suffix.lower()
            if low_name in JUNK_FILENAMES or ext in JUNK_EXTENSIONS or name.startswith("."):
                skipped_junk_count += 1
                continue
            try:
                st = fpath.stat()
            except OSError:
                continue

            if ext in AUDIO_EXTENSIONS:
                dur_s = round(_probe_audio_duration_s(fpath), 2)
                md5_hex = _fast_voice_md5(fpath, st.st_size)
                item = {
                    "path": str(fpath),
                    "rel_path": f"{rel_dir}/{name}" if rel_dir != "." else name,
                    "name": name,
                    "size_bytes": st.st_size,
                    "mtime": st.st_mtime,
                    "mtime_iso": datetime.fromtimestamp(st.st_mtime, LOCAL_ZONE).strftime("%Y-%m-%d %H:%M"),
                    "duration_s": dur_s,
                    "md5": md5_hex,
                    "family_key": _audio_family_key(fpath.stem),
                    "source_kind": "audio",
                    "is_video_voice": False,
                    "has_audio": True,
                    "is_exact_duplicate": False,
                    "duplicate_of": "",
                    "is_latest_version": True,
                    "superseded_by": "",
                    "short_clip_warning": 0.0 < dur_s < 5.0,
                    "recommended_selected": False,
                }
                if any(low_name.startswith(pref) for pref in _BGM_PREFIXES):
                    bgm_candidates.append(item)
                else:
                    audio_entries.append(item)
            elif ext in SCRIPT_EXTENSIONS:
                preview = ""
                if st.st_size > 0:
                    try:
                        preview = fpath.read_text(encoding="utf-8", errors="replace").strip()[:500]
                    except OSError:
                        preview = ""
                script_files.append(
                    {
                        "path": str(fpath),
                        "rel_path": f"{rel_dir}/{name}" if rel_dir != "." else name,
                        "name": name,
                        "size_bytes": st.st_size,
                        "is_empty": st.st_size == 0 or not preview,
                        "preview": preview,
                    }
                )
            elif ext in VIDEO_EXTENSIONS or ext in IMAGE_EXTENSIONS:
                kind = "image" if ext in IMAGE_EXTENSIONS else "video"
                total_media_bytes += st.st_size
                bucket = subfolder_stats.setdefault(
                    rel_dir, {"folder": rel_dir, "videos": 0, "images": 0, "total_mb": 0.0}
                )
                if kind == "video":
                    bucket["videos"] += 1
                else:
                    bucket["images"] += 1
                bucket["total_mb"] = round(
                    bucket["total_mb"] + st.st_size / (1024 * 1024), 1
                )
                media_files.append(
                    {
                        "path": str(fpath),
                        "rel_path": f"{rel_dir}/{name}" if rel_dir != "." else name,
                        "name": name,
                        "subfolder": rel_dir,
                        "media_type": kind,
                        "size_bytes": st.st_size,
                        "size_mb": round(st.st_size / (1024 * 1024), 1),
                    }
                )

    # Detect video-as-voice candidates (.MOV/.MP4 recordings with audio)
    video_items = [m for m in media_files if m["media_type"] == "video"]
    priority_videos = [
        m for m in video_items if m["subfolder"] == "." or _matches_voice_hint(m["rel_path"])
    ]
    if not audio_entries and not priority_videos and video_items:
        priority_videos = sorted(
            video_items,
            key=lambda m: (0 if m["subfolder"] == "." else 1, -m["size_bytes"], m["rel_path"]),
        )[:12]

    has_pure_audio = bool(audio_entries)
    for m in priority_videos[:20]:
        try:
            ve = build_voice_entry(Path(m["path"]), rel_path=m["rel_path"], require_audio=False)
        except Exception:
            continue
        if ve["has_audio"] and ve["duration_s"] > 0.25:
            ve["_explicit_hint"] = _matches_voice_hint(m["rel_path"])
            audio_entries.append(ve)

    # Audio MD5 deduplication + family version resolution
    seen_md5: dict[str, dict[str, Any]] = {}
    for entry in sorted(audio_entries, key=lambda x: (x["mtime"], x["name"])):
        prev = seen_md5.get(entry["md5"])
        if prev:
            entry["is_exact_duplicate"] = True
            entry["duplicate_of"] = prev["name"]
        else:
            seen_md5[entry["md5"]] = entry

    by_family: dict[str, list[dict[str, Any]]] = {}
    for entry in audio_entries:
        if not entry["is_exact_duplicate"]:
            by_family.setdefault(entry["family_key"], []).append(entry)
    for fam_items in by_family.values():
        fam_items.sort(key=lambda x: (x["mtime"], x["size_bytes"], x["name"]), reverse=True)
        latest = fam_items[0]
        latest["is_latest_version"] = True
        latest["recommended_selected"] = (
            (not has_pure_audio)
            or (not latest["is_video_voice"])
            or bool(latest.get("_explicit_hint"))
        )
        for older in fam_items[1:]:
            older["is_latest_version"] = False
            older["superseded_by"] = latest["name"]
            older["recommended_selected"] = False

    for entry in audio_entries:
        entry.pop("_explicit_hint", None)

    audio_entries.sort(
        key=lambda x: (
            not x["recommended_selected"],
            x["is_exact_duplicate"],
            x["is_video_voice"],
            x["name"].lower(),
        )
    )

    video_candidates = [
        {
            "path": m["path"],
            "rel_path": m["rel_path"],
            "name": m["name"],
            "subfolder": m["subfolder"],
            "size_mb": m["size_mb"],
        }
        for m in sorted(
            video_items,
            key=lambda x: (0 if x["subfolder"] == "." else 1, x["rel_path"].lower()),
        )[:200]
    ]

    cached_count = 0
    if card_store and media_files:
        known_cards = card_store.search("", limit=2000)
        known_pairs = {(c.original_file_name.casefold(), c.size_bytes) for c in known_cards if c.size_bytes > 0}
        cached_count = sum(
            1 for m in media_files if (m["name"].casefold(), m["size_bytes"]) in known_pairs
        )

    video_count = len(video_items)
    image_count = sum(1 for m in media_files if m["media_type"] == "image")

    return {
        "ok": True,
        "folder_path": str(root),
        "folder_name": root.name,
        "project_root": project_root,
        "audios": audio_entries,
        "video_candidates": video_candidates,
        "bgm_candidates": bgm_candidates,
        "scripts": script_files,
        "media_summary": {
            "total_media": len(media_files),
            "videos": video_count,
            "images": image_count,
            "total_mb": round(total_media_bytes / (1024 * 1024), 1),
            "subfolders": sorted(subfolder_stats.values(), key=lambda s: s["folder"]),
            "skipped_junk_count": skipped_junk_count,
            "likely_cached_count": cached_count,
        },
        "style_presets": list(STYLE_PRESETS.values()),
        "scan_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }


def _detect_speech_spans_ffmpeg(
    audio_path: Path, duration_us: int
) -> tuple[list[SourceSpan], int]:
    """Use ffmpeg silencedetect (-38dB, >=0.35s) to cut long silences safely."""
    if duration_us <= 0:
        return [], 0
    silences: list[tuple[int, int]] = []
    try:
        proc = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-i",
                str(audio_path),
                "-af",
                "silencedetect=noise=-38dB:d=0.35",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            timeout=45,
            creationflags=_CREATION_FLAGS,
        )
        cur_start: int | None = None
        for line in (proc.stderr or "").splitlines():
            m_start = re.search(r"silence_start:\s*([0-9.]+)", line)
            m_end = re.search(r"silence_end:\s*([0-9.]+)", line)
            if m_start:
                cur_start = seconds_to_us(m_start.group(1))
            elif m_end and cur_start is not None:
                s_end = min(duration_us, seconds_to_us(m_end.group(1)))
                if s_end - cur_start >= 350_000:
                    silences.append((cur_start, s_end))
                cur_start = None
        if cur_start is not None and duration_us - cur_start >= 350_000:
            silences.append((cur_start, duration_us))
    except (OSError, ValueError, subprocess.SubprocessError):
        silences = []

    if not silences:
        return [
            SourceSpan(
                source_start_us=0,
                target_start_us=0,
                duration_us=duration_us,
            )
        ], duration_us

    pad = 50_000
    keep: list[tuple[int, int]] = []
    cursor = 0
    for s_start, s_end in silences:
        k_end = min(duration_us, s_start + pad)
        if k_end - cursor >= 120_000:
            keep.append((cursor, k_end))
        cursor = max(cursor, s_end - pad)
    if duration_us - cursor >= 120_000:
        keep.append((cursor, duration_us))

    if not keep:
        return [
            SourceSpan(
                source_start_us=0,
                target_start_us=0,
                duration_us=duration_us,
            )
        ], duration_us

    spans: list[SourceSpan] = []
    t_cursor = 0
    for s_a, s_b in keep:
        span_len = s_b - s_a
        spans.append(
            SourceSpan(
                source_start_us=s_a,
                target_start_us=t_cursor,
                duration_us=span_len,
            )
        )
        t_cursor += span_len
    return spans, t_cursor


def _prepare_concat_audio(audio_paths: list[Path], out_wav: Path) -> Path:
    """Normalize and concatenate >=1 selected voice-over audio or .MOV video files into one clean WAV."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if len(audio_paths) == 1:
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-i",
                    str(audio_paths[0]),
                    "-map",
                    "0:a:0",
                    "-vn",
                    "-ar",
                    "44100",
                    "-ac",
                    "2",
                    "-c:a",
                    "pcm_s16le",
                    "-y",
                    str(out_wav),
                ],
                check=True,
                capture_output=True,
                timeout=90,
                creationflags=_CREATION_FLAGS,
            )
        except subprocess.CalledProcessError as exc:
            raise ValueError(
                f"Không thể tách âm thanh từ tệp '{audio_paths[0].name}' (kiểm tra tệp có tiếng hoặc bị hỏng không)."
            ) from exc
        return out_wav

    with tempfile.TemporaryDirectory(prefix="sunny_concat_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        norm_files: list[Path] = []
        gap_wav = tmp_root / "gap.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=44100:cl=stereo",
                "-t",
                "0.15",
                "-c:a",
                "pcm_s16le",
                "-y",
                str(gap_wav),
            ],
            check=True,
            capture_output=True,
            timeout=20,
            creationflags=_CREATION_FLAGS,
        )
        for idx, src in enumerate(audio_paths):
            norm = tmp_root / f"seg_{idx}.wav"
            try:
                subprocess.run(
                    [
                        "ffmpeg",
                        "-nostdin",
                        "-v",
                        "error",
                        "-i",
                        str(src),
                        "-map",
                        "0:a:0",
                        "-vn",
                        "-ar",
                        "44100",
                        "-ac",
                        "2",
                        "-c:a",
                        "pcm_s16le",
                        "-y",
                        str(norm),
                    ],
                    check=True,
                    capture_output=True,
                    timeout=90,
                    creationflags=_CREATION_FLAGS,
                )
            except subprocess.CalledProcessError as exc:
                raise ValueError(
                    f"Không thể tách âm thanh từ tệp '{src.name}' (kiểm tra tệp có tiếng hoặc bị hỏng không)."
                ) from exc
            norm_files.append(norm)
            if idx < len(audio_paths) - 1:
                norm_files.append(gap_wav)
        concat_list = tmp_root / "list.txt"
        concat_list.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in norm_files),
            encoding="utf-8",
        )
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list),
                "-c:a",
                "pcm_s16le",
                "-y",
                str(out_wav),
            ],
            check=True,
            capture_output=True,
            timeout=90,
            creationflags=_CREATION_FLAGS,
        )
    return out_wav


def _map_word_to_target(
    source_start_us: int, source_end_us: int, spans: list[SourceSpan]
) -> tuple[int, int] | None:
    mid = (source_start_us + source_end_us) // 2
    for sp in spans:
        if sp.source_start_us <= mid <= sp.source_end_us:
            t_start = sp.target_start_us + max(0, source_start_us - sp.source_start_us)
            t_end = sp.target_start_us + min(
                sp.source_end_us - sp.source_start_us,
                max(0, source_end_us - sp.source_start_us),
            )
            if t_end <= t_start:
                t_end = min(sp.target_end_us, t_start + 120_000)
            return t_start, t_end
    return None


def _build_beats_from_words(
    mapped_words: list[Word],
    total_duration_us: int,
    *,
    target_sec: float,
    min_sec: float,
    max_sec: float,
    script_override: str,
    glossary_text: str,
) -> list[dict[str, Any]]:
    target_us = int(target_sec * 1_000_000)
    min_us = int(min_sec * 1_000_000)
    max_us = int(max_sec * 1_000_000)

    if not mapped_words:
        # Offline / fallback beat generation using script_override sentences or fixed pacing intervals
        lines = [
            apply_stt_glossary(s.strip(), glossary_text)
            for s in re.split(r"[.!?\n]+", str(script_override or "").strip())
            if s.strip()
        ]
        n_beats = max(1, min(len(lines) if lines else 24, max(1, round(total_duration_us / max(1, target_us)))))
        if lines and len(lines) != n_beats:
            n_beats = len(lines)
        step = total_duration_us // n_beats
        beats: list[dict[str, Any]] = []
        cursor = 0
        for i in range(n_beats):
            end = total_duration_us if i == n_beats - 1 else min(total_duration_us, cursor + step)
            text = lines[i] if i < len(lines) else f"Cảnh {i + 1}"
            beats.append(
                {
                    "beat_index": i,
                    "start_us": cursor,
                    "end_us": end,
                    "duration_us": end - cursor,
                    "text": text,
                }
            )
            cursor = end
        return beats

    beats = []
    bucket: list[Word] = []
    beat_start = 0
    for idx, word in enumerate(mapped_words):
        if not bucket:
            beat_start = word.start_us if beats else 0
        bucket.append(word)
        cur_span = word.end_us - beat_start
        punct = word.text.strip().endswith((".", "!", "?", ",", ";", ":"))
        is_last = idx == len(mapped_words) - 1
        next_gap = (
            mapped_words[idx + 1].start_us - word.end_us if not is_last else 0
        )
        should_split = (
            is_last
            or (cur_span >= max_us)
            or (cur_span >= target_us and (punct or next_gap >= 180_000 or len(bucket) >= 10))
            or (cur_span >= min_us and punct and next_gap >= 220_000)
        )
        if should_split:
            end_us = (
                total_duration_us
                if is_last
                else min(total_duration_us, (word.end_us + mapped_words[idx + 1].start_us) // 2)
            )
            raw_text = " ".join(w.text.strip() for w in bucket if w.text.strip())
            clean_text = apply_stt_glossary(raw_text, glossary_text)
            beats.append(
                {
                    "beat_index": len(beats),
                    "start_us": beat_start,
                    "end_us": max(beat_start + 300_000, end_us),
                    "duration_us": max(300_000, end_us - beat_start),
                    "text": clean_text,
                }
            )
            bucket = []
            beat_start = end_us

    if beats:
        beats[0]["start_us"] = 0
        beats[0]["duration_us"] = beats[0]["end_us"] - beats[0]["start_us"]
        beats[-1]["end_us"] = total_duration_us
        beats[-1]["duration_us"] = max(300_000, total_duration_us - beats[-1]["start_us"])
    return beats


def _score_and_classify_card(
    card: ContextCard,
    hist: list[float],
    ref_hists: list[list[float]],
    subject_note: str,
) -> ContextCard:
    if not card.quality.passed:
        return card.model_copy(
            update={
                "relevance": "rejected",
                "reject_reason": card.quality.reject_reason or "Chất lượng hình ảnh kém",
                "reference_match_score": 0.0,
            }
        )

    sim_score = 0.0
    if ref_hists and hist:
        sim_score = max(cosine_similarity(hist, rh) for rh in ref_hists)
    else:
        sim_score = 0.72

    note_tokens = {tok for tok in fold_vietnamese(subject_note).split() if len(tok) >= 2}
    meta_tokens = set(
        fold_vietnamese(
            f"{card.source_folder_hint} {card.original_file_name} {card.subject} {card.scene_summary} {' '.join(card.tags)}"
        ).split()
    )
    text_overlap = (
        len(note_tokens & meta_tokens) / max(1, len(note_tokens))
        if note_tokens
        else 0.0
    )

    sharp_norm = min(1.0, card.quality.sharpness / 22.0)
    combined = (
        0.55 * sim_score + 0.25 * sharp_norm + 0.10 * card.quality.stability + 0.10 * text_overlap
        if ref_hists
        else 0.50 * sharp_norm + 0.30 * card.quality.stability + 0.20 * max(0.5, text_overlap)
    )
    combined = round(min(0.99, max(0.05, combined)), 3)

    if ref_hists and sim_score < 0.38 and text_overlap == 0.0:
        relevance: Literal["matched", "illustrative", "rejected", "unreviewed"] = "rejected"
        reject_reason = f"Ít khớp với ảnh mẫu ({int(sim_score * 100)}%)"
    elif combined >= 0.62 or not ref_hists:
        relevance = "matched"
        reject_reason = ""
    else:
        relevance = "illustrative"
        reject_reason = ""

    tags = list(card.tags)
    if not tags:
        tags = ["anh_tinh" if card.media_type == "image" else ("khung_ngang" if card.orientation == "landscape" else "khung_doc")]
        if card.quality.sharpness >= 12.0:
            tags.append("can_net")
        if card.quality.stability >= 0.75:
            tags.append("on_dinh")
        if card.source_folder_hint and card.source_folder_hint != ".":
            tags.append(fold_vietnamese(card.source_folder_hint).replace(" ", "_"))
    summary = card.scene_summary
    if not summary:
        subj = subject_note.strip() or card.sku_id or "sản phẩm"
        orient_vn = (
            "ảnh tĩnh nét"
            if card.media_type == "image"
            else ("quay ngang 16:9" if card.orientation == "landscape" else "quay dọc 9:16")
        )
        summary = f"Cảnh {orient_vn} ({card.source_folder_hint or 'gốc'}) · liên quan {subj}"

    return card.model_copy(
        update={
            "subject": card.subject or subject_note.strip(),
            "reference_match_score": combined,
            "relevance": relevance,
            "reject_reason": reject_reason,
            "scene_summary": summary,
            "tags": tags,
        }
    )


def _plan_storyboard(
    beats: list[dict[str, Any]],
    cards: list[ContextCard],
    subject_note: str,
) -> tuple[list[dict[str, Any]], list[ContextCard], list[ContextCard]]:
    kept = [c for c in cards if c.relevance in {"matched", "illustrative"}]
    rejected = [c for c in cards if c.relevance not in {"matched", "illustrative"}]
    kept.sort(
        key=lambda c: (
            1 if c.relevance == "matched" else 0,
            c.reference_match_score,
            c.quality.sharpness,
        ),
        reverse=True,
    )

    # Identify top verified product close-up candidate for strict safe fallback
    safe_closeup = kept[0] if kept else None

    rows: list[dict[str, Any]] = []
    used_counts: dict[str, int] = {}
    last_sha = ""
    for beat in beats:
        beat_tokens = {
            tok for tok in fold_vietnamese(beat["text"]).split() if len(tok) >= 2
        }
        scored: list[tuple[float, int, ContextCard]] = []
        for card in kept:
            card_tokens = set(
                fold_vietnamese(
                    f"{card.subject} {card.scene_summary} {' '.join(card.tags)} {card.original_file_name} {card.source_folder_hint}"
                ).split()
            )
            hits = len(beat_tokens & card_tokens)
            base = (
                card.reference_match_score
                + 0.25 * hits
                + (0.05 if card.media_type == "video" else 0.0)
                - 0.18 * used_counts.get(card.sha256, 0)
                - (0.45 if card.sha256 == last_sha else 0.0)
            )
            scored.append((base, hits, card))
        scored.sort(key=lambda item: item[0], reverse=True)

        if not scored:
            rows.append(
                {
                    **beat,
                    "primary_sha": "",
                    "alternatives": [],
                    "flag": "suggest_replace",
                    "flag_label": "⚠ Chưa có B-roll phù hợp",
                    "fit_type": "empty",
                    "window": None,
                }
            )
            continue

        top_score, top_hits, chosen = scored[0]
        # Never pick rejected clip; mark suggest_replace when neither semantic overlap nor strong reference match exists
        is_direct = top_hits > 0 or chosen.reference_match_score >= 0.72
        if not is_direct and safe_closeup is not None:
            # Prefer unused or safe product close-up
            chosen = chosen if chosen.reference_match_score >= safe_closeup.reference_match_score * 0.9 else safe_closeup
        win = (
            chosen.best_windows[0].model_dump()
            if chosen.best_windows
            else {"start_us": 0, "end_us": min(beat["duration_us"], chosen.duration_us or 3_500_000), "score": 0.75, "stable": True, "note": ""}
        )
        alt_shas = [c.sha256 for _, _, c in scored[1:4] if c.sha256 != chosen.sha256][:2]
        fit_type = (
            "image_ken_burns"
            if chosen.media_type == "image"
            else ("landscape_crop_9x16" if chosen.orientation == "landscape" else "portrait_video")
        )
        rows.append(
            {
                **beat,
                "primary_sha": chosen.sha256,
                "alternatives": alt_shas,
                "flag": "matched" if is_direct else "suggest_replace",
                "flag_label": "✓ Khớp trực tiếp" if is_direct else "⚠ Gợi ý thay cảnh",
                "fit_type": fit_type,
                "window": win,
            }
        )
        used_counts[chosen.sha256] = used_counts.get(chosen.sha256, 0) + 1
        last_sha = chosen.sha256

    return rows, kept, rejected


def _enrich_cards_with_ai_vision(
    studio,
    cards: list[ContextCard],
    sheets_dir: Path,
    reference_paths: list[str],
    subject_note: str,
) -> list[ContextCard]:
    """Use active AI provider Vision (codex/claude/gemini/openai) on 3x2 contact sheets in small batches."""
    candidates = [
        c for c in cards
        if c.quality.passed and c.analyzer_provider != "ai_vision"
    ][:24]
    if not candidates:
        return cards
    try:
        settings = studio.ai_connections.settings()
        prov_name = str(settings.provider or "codex").lower()
        provider = get_provider(prov_name)
        health = provider.health()
        if not health.configured:
            return cards
    except Exception:
        return cards

    ref_imgs = [Path(p) for p in reference_paths[:2] if Path(p).is_file() and Path(p).suffix.lower() in IMAGE_EXTENSIONS]
    updated_map: dict[str, ContextCard] = {}
    schema = {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "sha256": {"type": "string"},
                        "relevance": {"type": "string", "enum": ["matched", "illustrative", "rejected"]},
                        "scene_summary": {"type": "string"},
                        "tags": {"type": "array", "items": {"type": "string"}},
                        "reject_reason": {"type": "string"},
                    },
                    "required": ["sha256", "relevance", "scene_summary", "tags", "reject_reason"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["items"],
        "additionalProperties": False,
    }

    for start in range(0, len(candidates), 8):
        batch = candidates[start : start + 8]
        batch_imgs = list(ref_imgs)
        manifest_rows = []
        for idx, card in enumerate(batch, 1):
            sp = sheets_dir / f"{card.sha256}.jpg"
            if sp.is_file():
                batch_imgs.append(sp)
                manifest_rows.append(
                    f"{idx}. sha256={card.sha256} | file={card.original_file_name} | folder={card.source_folder_hint}"
                )
        if not manifest_rows:
            continue
        prompt = (
            "Đánh giá nhanh ảnh lưới 3x2 (contact sheet) của các B-roll trang sức dưới đây.\n"
            f"Chủ đề chính cần giữ: {subject_note or 'Trang sức / vòng đá theo ảnh mẫu'}\n"
            + (f"Có {len(ref_imgs)} ảnh mẫu ở đầu danh sách ảnh để đối chiếu.\n" if ref_imgs else "")
            + "Với mỗi sha256, trả về JSON items gồm: relevance ('matched' nếu đúng đối tượng/sản phẩm, 'illustrative' nếu cảnh minh họa hữu ích, 'rejected' nếu hoàn toàn khác sản phẩm/mờ/rác), scene_summary (tiếng Việt 1 câu ngắn), tags (3-5 thẻ), reject_reason (rỗng nếu giữ).\n"
            + "\n".join(manifest_rows)
        )
        try:
            req = CompletionRequest(
                prompt=prompt,
                model=getattr(settings, f"{prov_name}_model", "") or settings.model or provider.default_model(),
                response_schema=schema,
                images=batch_imgs,
                timeout_sec=22.0,
                max_tokens=1400,
            )
            res = provider.complete(req)
            parsed = res.parsed_json if isinstance(res.parsed_json, dict) else None
            if not parsed and res.text:
                parsed = json.loads(res.text)
            rows = (parsed or {}).get("items") or []
            by_sha = {c.sha256: c for c in batch}
            for row in rows:
                sha = str(row.get("sha256") or "").strip()
                if sha not in by_sha:
                    continue
                rel = str(row.get("relevance") or "matched")
                if rel not in {"matched", "illustrative", "rejected"}:
                    rel = "illustrative"
                updated_map[sha] = by_sha[sha].model_copy(
                    update={
                        "relevance": rel,
                        "scene_summary": str(row.get("scene_summary") or by_sha[sha].scene_summary)[:240],
                        "tags": [str(t) for t in (row.get("tags") or [])[:6] if str(t).strip()] or by_sha[sha].tags,
                        "reject_reason": str(row.get("reject_reason") or "")[:160],
                        "analyzer_provider": prov_name,
                    }
                )
        except Exception:
            continue

    return [updated_map.get(c.sha256, c) for c in cards]


def _render_image_ken_burns(img_path: Path, sha: str, duration_us: int, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    dur_s = max(1.0, min(10.0, duration_us / 1_000_000.0))
    frames = max(30, int(round(dur_s * 30)))
    target = out_dir / f"kb_{sha[:16]}_{frames}.mp4"
    if target.is_file() and target.stat().st_size > 1024:
        return target
    with tempfile.TemporaryDirectory(prefix="sunny_kb_") as tmp_dir:
        prepped = Path(tmp_dir) / "fit_1080x1920.png"
        with Image.open(img_path) as raw:
            oriented = ImageOps.exif_transpose(raw).convert("RGB")
            fitted = ImageOps.fit(oriented, (1080, 1920), method=Image.Resampling.LANCZOS)
            fitted.save(prepped, format="PNG")
        tmp_mp4 = out_dir / f".kb_{sha[:16]}_{uuid4().hex[:8]}.mp4"
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-loop",
                    "1",
                    "-i",
                    str(prepped),
                    "-vf",
                    f"zoompan=z='min(zoom+0.0012,1.10)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30",
                    "-t",
                    f"{dur_s:.3f}",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "20",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    "-an",
                    "-y",
                    str(tmp_mp4),
                ],
                check=True,
                capture_output=True,
                timeout=60,
                creationflags=_CREATION_FLAGS,
            )
            tmp_mp4.replace(target)
        finally:
            tmp_mp4.unlink(missing_ok=True)
    return target


class FolderIntakeService:
    """Orchestrates folder scanning, context-card filtering, 15s storyboard planning, draft build & async NAS sync."""

    def __init__(self, studio):
        self.studio = studio
        self.root = (studio.store_root / "folder_intake").resolve()
        self.refs_dir = self.root / "refs"
        self.sessions_dir = self.root / "sessions"
        self.rendered_dir = self.root / "rendered"
        self.drafts_fallback_dir = self.root / "drafts"
        for d in (
            self.root,
            self.refs_dir,
            self.sessions_dir,
            self.rendered_dir,
            self.drafts_fallback_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._sessions: dict[str, dict[str, Any]] = {}

    def save_uploaded_ref(self, file_name: str, data: bytes) -> dict[str, Any]:
        if not data or len(data) > 25 * 1024 * 1024:
            raise ValueError("Ảnh/video mẫu cần từ 1 byte đến tối đa 25 MB.")
        suffix = Path(file_name or "ref.jpg").suffix.lower()
        if suffix not in IMAGE_EXTENSIONS and suffix not in VIDEO_EXTENSIONS:
            raise ValueError("Chỉ hỗ trợ ảnh (.jpg, .png, .webp) hoặc video ngắn làm mẫu.")
        digest = hashlib.sha256(data).hexdigest()
        target = self.refs_dir / f"{digest[:24]}{suffix}"
        if not target.is_file():
            target.write_bytes(data)
        return {"ok": True, "path": str(target), "name": Path(file_name or target.name).name, "sha256": digest}

    def scan(self, folder_path: str, project_root: str = "") -> dict[str, Any]:
        return scan_folder(
            folder_path, project_root=project_root, card_store=self.studio.context_cards
        )

    def inspect_voice_paths(self, paths: list[str]) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for raw_p in paths:
            cleaned = str(raw_p or "").strip().strip('"')
            if not cleaned:
                continue
            results.append(build_voice_entry(Path(cleaned), require_audio=True))
        return results

    def start_analyze(self, payload: dict[str, Any]) -> dict[str, Any]:
        folder_path = str(payload.get("folder_path") or "").strip().strip('"')
        root = Path(folder_path).expanduser().resolve()
        if not root.is_dir():
            raise ValueError(f"Thư mục không tồn tại: {root}")
        selected_audios = [str(p) for p in (payload.get("selected_audios") or []) if str(p).strip()]
        if not selected_audios:
            raise ValueError("Hãy chọn ít nhất 1 file audio voice-over để dựng.")
        for ap in selected_audios:
            if not Path(ap).is_file():
                raise ValueError(f"Không tìm thấy file audio: {ap}")

        session_id = "fi_" + uuid4().hex[:14]
        sess_dir = self.sessions_dir / session_id
        sess_dir.mkdir(parents=True, exist_ok=True)

        session_doc: dict[str, Any] = {
            "id": session_id,
            "status": "analyzing",
            "progress": 5,
            "phase": "Đang chuẩn bị giọng đọc và cắt khoảng lặng…",
            "folder_path": str(root),
            "folder_name": root.name,
            "project_root": str(payload.get("project_root") or self.studio.default_project_root),
            "audio_mode": "split" if payload.get("audio_mode") == "split" else "concat",
            "selected_audios": selected_audios,
            "script_override": str(payload.get("script_override") or ""),
            "reference_paths": [str(p) for p in (payload.get("reference_paths") or []) if Path(str(p)).is_file()],
            "sku_id": str(payload.get("sku_id") or "").strip(),
            "subject_note": str(payload.get("subject_note") or "").strip(),
            "style_preset": str(payload.get("style_preset") or "jewelry_luxury"),
            "custom_note": str(payload.get("custom_note") or "").strip(),
            "auto_build": bool(payload.get("auto_build", False)),
            "sync_to_nas": bool(payload.get("sync_to_nas", True)),
            "offline": bool(payload.get("offline", False)),
            "max_clips": int(payload.get("max_clips") or 0),
            "error": "",
            "storyboard": None,
            "build_result": None,
            "created_at": _now_iso(),
        }
        with self._lock:
            self._sessions[session_id] = session_doc

        thread = threading.Thread(
            target=self._analyze_worker, args=(session_id,), daemon=True
        )
        thread.start()
        return self.get_session(session_id)

    def get_session(self, session_id: str) -> dict[str, Any]:
        with self._lock:
            doc = self._sessions.get(session_id)
            if not doc:
                raise KeyError(f"Không tìm thấy phiên nạp thư mục: {session_id}")
            return json.loads(json.dumps(doc, ensure_ascii=False))

    def _set_session(self, session_id: str, **updates: Any) -> None:
        with self._lock:
            if session_id in self._sessions:
                self._sessions[session_id].update(updates)

    def _analyze_worker(self, session_id: str) -> None:
        try:
            sess = self.get_session(session_id)
            sess_dir = self.sessions_dir / session_id
            prefs = self.studio._load_form_preferences()
            glossary_text = str(prefs.get("stt_glossary") or "")

            preset = STYLE_PRESETS.get(
                sess["style_preset"], STYLE_PRESETS["jewelry_luxury"]
            )
            audio_paths = [Path(p) for p in sess["selected_audios"]]
            if sess["audio_mode"] == "split" and len(audio_paths) > 1:
                audio_paths = [audio_paths[0]]

            combined_wav = sess_dir / "voice_combined.wav"
            _prepare_concat_audio(audio_paths, combined_wav)
            voice_media = probe_media(combined_wav)
            spans, trimmed_duration_us = _detect_speech_spans_ffmpeg(
                combined_wav, voice_media.duration_us
            )

            self._set_session(
                session_id,
                progress=22,
                phase="Đang tách lời thoại & áp từ điển thuật ngữ…",
            )

            raw_words: list[Word] = []
            groq_key = environment_key("GROQ_API_KEY") if not sess["offline"] else ""
            if groq_key:
                try:
                    cache = ProviderCache(self.studio.store_root)
                    providers = AudioProviders(cache)
                    from .audio import AudioChunk
                    asset_model = probe_media(combined_wav)
                    chunks = [
                        AudioChunk(
                            path=combined_wav,
                            source_start_us=0,
                            source_end_us=asset_model.duration_us,
                        )
                    ]
                    tr = providers.transcribe(asset_model, chunks, approved=True)
                    raw_words = list(tr.words)
                except Exception:
                    raw_words = []

            mapped_words: list[Word] = []
            for w in raw_words:
                mapped = _map_word_to_target(w.start_us, w.end_us, spans)
                if mapped:
                    mapped_words.append(
                        Word(
                            text=apply_stt_glossary(w.text, glossary_text),
                            start_us=mapped[0],
                            end_us=mapped[1],
                        )
                    )

            if mapped_words and sess["script_override"].strip():
                corr = correct_subtitles(SimpleNamespace(mapped_words=mapped_words), sess["script_override"])
                if corr.status == "corrected" and corr.words:
                    mapped_words = corr.words

            beats = _build_beats_from_words(
                mapped_words,
                trimmed_duration_us,
                target_sec=preset["target_sec"],
                min_sec=preset["min_sec"],
                max_sec=preset["max_sec"],
                script_override=sess["script_override"],
                glossary_text=glossary_text,
            )

            self._set_session(
                session_id,
                progress=38,
                phase="Đang quét chất lượng B-roll & tạo Contact-Sheet 3×2…",
            )

            # Collect media files from folder_path (recursively), excluding videos already chosen as voice-over
            selected_audio_norm = {
                os.path.normcase(os.path.normpath(str(Path(p).expanduser().resolve())))
                for p in sess["selected_audios"]
                if str(p).strip()
            }
            root = Path(sess["folder_path"])
            media_paths: list[Path] = []
            for current_dir, dirnames, filenames in os.walk(root):
                dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
                for fname in sorted(filenames):
                    fpath = Path(current_dir) / fname
                    ext = fpath.suffix.lower()
                    if (
                        fname.casefold() in JUNK_FILENAMES
                        or ext in JUNK_EXTENSIONS
                        or fname.startswith(".")
                    ):
                        continue
                    if os.path.normcase(os.path.normpath(str(fpath.resolve()))) in selected_audio_norm:
                        continue
                    if ext in VIDEO_EXTENSIONS or ext in IMAGE_EXTENSIONS:
                        media_paths.append(fpath)
            if sess["max_clips"] > 0:
                media_paths = media_paths[: sess["max_clips"]]

            ref_hists = [
                compute_reference_histogram(Path(rp))
                for rp in sess["reference_paths"]
            ]
            ref_hists = [h for h in ref_hists if h]

            card_store = self.studio.context_cards
            shoot_date = datetime.now(LOCAL_ZONE).strftime("%Y-%m-%d")

            def _process_one(fpath: Path) -> dict[str, Any] | None:
                ext = fpath.suffix.lower()
                is_img = ext in IMAGE_EXTENSIONS
                try:
                    sha_hex, size_bytes = stream_sha256(fpath)
                    cached = card_store.get(sha_hex)
                    rel_dir = (
                        "."
                        if fpath.parent == root
                        else str(fpath.parent.relative_to(root)).replace("\\", "/")
                    )
                    if cached and (card_store.sheets_dir / f"{sha_hex}.jpg").is_file():
                        card = _score_and_classify_card(
                            cached,
                            cached.histogram,
                            ref_hists,
                            sess["subject_note"],
                        )
                        return {
                            "card": card,
                            "path": str(fpath),
                            "cached": True,
                        }

                    if is_img:
                        with Image.open(fpath) as raw:
                            oriented = ImageOps.exif_transpose(raw)
                            w, h = oriented.size
                        dur_us = 3_500_000
                        rot = 0
                        fps = 30.0
                    else:
                        meta = probe_media(fpath)
                        w, h = meta.display_width or meta.width, meta.display_height or meta.height
                        dur_us = meta.duration_us
                        rot = meta.rotation
                        fps = 30.0

                    orient: Literal["portrait", "landscape", "square"] = (
                        "portrait" if h > w else ("landscape" if w > h else "square")
                    )
                    sheet_p, quality, windows, hist = generate_contact_sheet_and_quality(
                        fpath,
                        sha_hex,
                        card_store.sheets_dir,
                        media_type="image" if is_img else "video",
                        duration_us=dur_us,
                    )
                    base_card = ContextCard(
                        sha256=sha_hex,
                        original_file_name=fpath.name,
                        source_folder_hint=rel_dir,
                        shoot_date=shoot_date,
                        media_type="image" if is_img else "video",
                        size_bytes=size_bytes,
                        duration_us=dur_us,
                        width=w,
                        height=h,
                        rotation=rot,
                        orientation=orient,
                        fps=fps,
                        sku_id=sess["sku_id"],
                        subject=sess["subject_note"],
                        best_windows=windows,
                        quality=quality,
                        contact_sheet_rel=f"sheets/{sheet_p.name}",
                        histogram=hist,
                    )
                    scored_card = _score_and_classify_card(
                        base_card, hist, ref_hists, sess["subject_note"]
                    )
                    return {"card": scored_card, "path": str(fpath), "cached": False}
                except Exception as exc:
                    return None

            processed_rows: list[dict[str, Any]] = []
            with ThreadPoolExecutor(max_workers=4) as pool:
                for res in pool.map(_process_one, media_paths):
                    if res is not None:
                        processed_rows.append(res)

            all_cards = [row["card"] for row in processed_rows]
            path_by_sha = {row["card"].sha256: row["path"] for row in processed_rows}

            if not sess["offline"] and all_cards:
                all_cards = _enrich_cards_with_ai_vision(
                    self.studio,
                    all_cards,
                    card_store.sheets_dir,
                    sess["reference_paths"],
                    sess["subject_note"],
                )

            card_store.upsert_many(all_cards)

            self._set_session(
                session_id,
                progress=82,
                phase="Đang ghép Storyboard theo từng câu nói…",
            )

            storyboard_rows, kept_cards, rejected_cards = _plan_storyboard(
                beats, all_cards, sess["subject_note"]
            )
            reused_from_cache = sum(1 for r in processed_rows if r["cached"])
            rejected_bytes = sum(c.size_bytes for c in rejected_cards)
            fallback_count = sum(
                1 for b in storyboard_rows if b["flag"] == "suggest_replace"
            )

            cards_dict = {}
            for c in all_cards:
                c_dump = c.model_dump(exclude={"histogram"})
                c_dump["local_path"] = path_by_sha.get(c.sha256, "")
                c_dump["sheet_url"] = f"/api/editor/folder-intake/sheet?sha={c.sha256}"
                cards_dict[c.sha256] = c_dump

            if sess["script_override"].strip():
                auto_title = derive_smart_title(
                    sess["script_override"],
                    fallback=sess["subject_note"] or sess["folder_name"],
                )
                title_source = "script"
            elif mapped_words:
                heard_text = " ".join(w.text for w in mapped_words if w.text.strip())
                auto_title = derive_smart_title(
                    heard_text,
                    fallback=sess["subject_note"] or sess["folder_name"],
                )
                title_source = "auto_from_audio"
            else:
                auto_title = (sess["subject_note"] or sess["folder_name"]).strip()[:64]
                title_source = "folder"

            storyboard = {
                "auto_title": auto_title,
                "title_source": title_source,
                "voice_wav_path": str(combined_wav),
                "voice_sha256": voice_media.sha256,
                "original_voice_duration_us": voice_media.duration_us,
                "trimmed_voice_duration_us": trimmed_duration_us,
                "spans": [s.model_dump() for s in spans],
                "beats": storyboard_rows,
                "kept_shas": [c.sha256 for c in kept_cards],
                "rejected_shas": [c.sha256 for c in rejected_cards],
                "cards": cards_dict,
                "stats": {
                    "total_media": len(all_cards),
                    "kept_count": len(kept_cards),
                    "rejected_count": len(rejected_cards),
                    "reused_from_cache": reused_from_cache,
                    "estimated_mb_saved": round(rejected_bytes / (1024 * 1024), 1),
                    "fallback_beats_count": fallback_count,
                },
            }
            self._set_session(
                session_id,
                status="ready",
                progress=100,
                phase=f"✓ Đã lọc xong {len(kept_cards)}/{len(all_cards)} clip sạch · Sẵn sàng duyệt Storyboard!",
                storyboard=storyboard,
            )

            if sess["auto_build"] and kept_cards:
                self.build_from_storyboard(
                    session_id, sync_to_nas=sess["sync_to_nas"]
                )
        except Exception as exc:
            self._set_session(
                session_id,
                status="failed",
                progress=100,
                phase=f"Lỗi phân tích thư mục: {exc}",
                error=str(exc),
            )

    def build_from_storyboard(
        self,
        session_id: str,
        *,
        beat_overrides: list[dict[str, Any]] | None = None,
        rescued_shas: list[str] | None = None,
        custom_note: str | None = None,
        draft_title: str | None = None,
        sync_to_nas: bool = True,
        drafts_root: Path | None = None,
    ) -> dict[str, Any]:
        sess = self.get_session(session_id)
        sb = sess.get("storyboard")
        if not sb:
            raise ValueError("Chưa có dữ liệu Storyboard để dựng bản nháp.")

        beats = json.loads(json.dumps(sb["beats"]))
        cards_map = sb["cards"]
        kept_shas = list(sb["kept_shas"])
        for r_sha in (rescued_shas or []):
            if r_sha in cards_map and r_sha not in kept_shas:
                kept_shas.append(r_sha)

        override_by_idx = {
            int(o["beat_index"]): o for o in (beat_overrides or []) if "beat_index" in o
        }
        for beat in beats:
            ov = override_by_idx.get(int(beat["beat_index"]))
            if not ov:
                continue
            if "text" in ov and str(ov["text"]).strip():
                beat["text"] = str(ov["text"]).strip()
            if ov.get("primary_sha") and ov["primary_sha"] in cards_map:
                new_sha = ov["primary_sha"]
                beat["primary_sha"] = new_sha
                c_doc = cards_map[new_sha]
                beat["fit_type"] = (
                    "image_ken_burns"
                    if c_doc["media_type"] == "image"
                    else ("landscape_crop_9x16" if c_doc["orientation"] == "landscape" else "portrait_video")
                )
                wins = c_doc.get("best_windows") or []
                beat["window"] = wins[0] if wins else {"start_us": 0, "end_us": min(beat["duration_us"], c_doc.get("duration_us") or 3_500_000)}
                beat["flag"] = "matched"
                beat["flag_label"] = "✓ Anh đã chọn"

        preset = STYLE_PRESETS.get(sess["style_preset"], STYLE_PRESETS["jewelry_luxury"])
        note_effective = custom_note if custom_note is not None else sess["custom_note"]
        prefs = self.studio._load_form_preferences()
        glossary_text = str(prefs.get("stt_glossary") or "")
        _, canonical_terms = _parse_glossary(glossary_text)

        # Resolve target CapCut drafts folder cleanly
        if drafts_root is not None:
            target_root = drafts_root
        else:
            local_cc = default_capcut_drafts_dir(create=False)
            target_root = (
                local_cc
                if local_cc and local_cc.parent.exists()
                else self.drafts_fallback_dir
            )
        target_root.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(LOCAL_ZONE).strftime("%Y%m%d_%H%M%S")
        effective_title = (
            str(draft_title or "").strip()
            or str(sb.get("auto_title") or "").strip()
            or sess["folder_name"]
        )
        draft_name = f"{_safe_slug(effective_title)}_{stamp}"
        destination = (target_root / draft_name).resolve()

        tpl = ensure_native_template(self.studio.store_root)
        draft_lib = mate_library()
        store = DraftStore()
        output = store.clone(tpl, destination, "", exclude_locks=True)
        assets_dir = output / "assets"
        video_stage_dir = assets_dir / "video"
        audio_stage_dir = assets_dir / "audio"
        video_stage_dir.mkdir(parents=True, exist_ok=True)
        audio_stage_dir.mkdir(parents=True, exist_ok=True)

        total_dur_us = int(sb["trimmed_voice_duration_us"])
        plan_shots: list[dict[str, Any]] = []
        used_shas: list[str] = []

        try:
            script = draft_lib.ScriptFile(1080, 1920, 30, False)
            script.add_track(draft_lib.TrackType.audio, "Voice-over")

            voice_wav = Path(sb["voice_wav_path"])
            if not voice_wav.is_file():
                raise ValueError("File voice đã chuẩn bị không còn tồn tại.")
            voice_staged = _stage_draft_media(
                voice_wav, audio_stage_dir, "VoiceOver_Clean.wav"
            )
            voice_mat = draft_lib.AudioMaterial(
                str(voice_staged), material_name="VoiceOver_Clean.wav"
            )
            spans = [SourceSpan.model_validate(s) for s in sb["spans"]]
            for sp in spans:
                script.add_segment(
                    draft_lib.AudioSegment(
                        voice_mat,
                        draft_lib.Timerange(sp.target_start_us, sp.duration_us),
                        source_timerange=draft_lib.Timerange(
                            sp.source_start_us, sp.duration_us
                        ),
                        volume=1.15,
                    ),
                    "Voice-over",
                )

            script.add_track(
                draft_lib.TrackType.video, "B-roll", absolute_index=0, mute=True
            )
            vid_materials: dict[str, Any] = {}

            try:
                trans_obj = resolve_transition(preset["transition_name"])
            except Exception:
                trans_obj = resolve_transition("Kết hợp")
            trans_us = int(preset["transition_ms"]) * 1000

            for idx, beat in enumerate(beats):
                sha = beat.get("primary_sha") or (kept_shas[0] if kept_shas else "")
                if not sha or sha not in cards_map:
                    continue
                c_doc = cards_map[sha]
                src_file = Path(c_doc.get("local_path") or "")
                if not src_file.is_file():
                    continue
                used_shas.append(sha)

                beat_dur = int(beat["duration_us"])
                if c_doc["media_type"] == "image":
                    clip_path = _render_image_ken_burns(
                        src_file, sha, beat_dur, self.rendered_dir
                    )
                    src_start = 0
                    mat_key = f"kb_{clip_path.name}"
                    staged_name = f"kb_{clip_path.name}"
                else:
                    clip_path = src_file
                    win = beat.get("window") or {}
                    src_dur = int(c_doc.get("duration_us") or beat_dur)
                    src_start = max(0, int(win.get("start_us") or 0))
                    if src_start + beat_dur > src_dur:
                        src_start = max(0, src_dur - beat_dur)
                    mat_key = sha
                    staged_name = f"{sha[:16]}{clip_path.suffix.lower() or '.mp4'}"

                staged_clip = _stage_draft_media(clip_path, video_stage_dir, staged_name)
                if mat_key not in vid_materials:
                    vid_materials[mat_key] = draft_lib.VideoMaterial(str(staged_clip))
                v_mat = vid_materials[mat_key]
                avail_dur = max(300_000, int(v_mat.duration or beat_dur))
                actual_dur = min(beat_dur, avail_dur)
                if src_start + actual_dur > avail_dur:
                    src_start = max(0, avail_dur - actual_dur)

                clip_settings = None
                w, h = int(c_doc.get("width") or 1080), int(c_doc.get("height") or 1920)
                if c_doc["media_type"] == "video" and w > h and h > 0:
                    fill_scale = round(
                        max(1.0, (w / float(h)) / (1080.0 / 1920.0)), 3
                    )
                    clip_settings = draft_lib.ClipSettings(
                        scale_x=fill_scale, scale_y=fill_scale
                    )

                v_seg = draft_lib.VideoSegment(
                    v_mat,
                    draft_lib.Timerange(int(beat["start_us"]), actual_dur),
                    source_timerange=draft_lib.Timerange(src_start, actual_dur),
                    volume=0,
                    clip_settings=clip_settings,
                )
                if idx < len(beats) - 1 and actual_dur > trans_us + 200_000:
                    try:
                        v_seg.add_transition(trans_obj, duration=trans_us)
                    except Exception:
                        pass
                script.add_segment(v_seg, "B-roll")
                plan_shots.append(
                    {
                        "asset": {
                            "path": str(staged_clip),
                            "sha256": sha,
                            "duration_us": avail_dur,
                            "width": 1080 if c_doc["media_type"] == "image" else w,
                            "height": 1920 if c_doc["media_type"] == "image" else h,
                        },
                        "source_start_us": src_start,
                        "target_start_us": int(beat["start_us"]),
                        "duration_us": actual_dur,
                    }
                )

            # Optional BGM from folder (bgm_*) or Studio preference bgm_library_dir
            bgm_path: Path | None = None
            for cur_f in (
                Path(sess["folder_path"]).iterdir()
                if Path(sess["folder_path"]).is_dir()
                else []
            ):
                if (
                    cur_f.is_file()
                    and cur_f.suffix.lower() in AUDIO_EXTENSIONS
                    and any(
                        cur_f.name.casefold().startswith(pref) for pref in _BGM_PREFIXES
                    )
                ):
                    bgm_path = cur_f
                    break
            if bgm_path is None and str(prefs.get("bgm_library_dir") or "").strip():
                bgm_dir = Path(str(prefs["bgm_library_dir"])).expanduser()
                if bgm_dir.is_dir():
                    bgm_files = sorted(
                        f
                        for f in bgm_dir.iterdir()
                        if f.is_file() and f.suffix.lower() in AUDIO_EXTENSIONS
                    )
                    if bgm_files:
                        bgm_path = bgm_files[0]

            if bgm_path is not None:
                try:
                    bgm_staged = _stage_draft_media(
                        bgm_path,
                        audio_stage_dir,
                        f"bgm_{_safe_slug(bgm_path.stem, 24)}{bgm_path.suffix.lower() or '.mp3'}",
                    )
                    bgm_mat = draft_lib.AudioMaterial(
                        str(bgm_staged), material_name=bgm_path.name
                    )
                    bgm_src_dur = int(bgm_mat.duration or 0)
                    if bgm_src_dur > 0:
                        script.add_track(draft_lib.TrackType.audio, "Music")
                        cur = 0
                        while cur < total_dur_us:
                            chunk = min(bgm_src_dur, total_dur_us - cur)
                            m_seg = draft_lib.AudioSegment(
                                bgm_mat,
                                draft_lib.Timerange(cur, chunk),
                                source_timerange=draft_lib.Timerange(0, chunk),
                                volume=0.14,
                            )
                            try:
                                m_seg.add_fade(
                                    min(300_000, chunk // 4),
                                    min(600_000, chunk // 3),
                                )
                            except Exception:
                                pass
                            script.add_segment(m_seg, "Music")
                            cur += chunk
                except Exception:
                    pass

            # Subtitles track + keyword highlight
            script.add_track(draft_lib.TrackType.text, "Captions")
            try:
                config = ConfigurationStore(self.studio.store_root).load()
            except Exception:
                config = StudioConfiguration()
            pres = (
                config.automation.presentation
                if config and config.automation
                else None
            )
            cap_style = pres.captions.appearance if pres and pres.captions else None
            font_size = float(cap_style.size) if cap_style else 9.0
            terms_text = "\n".join(
                canonical_terms
                + (
                    [
                        t
                        for t in str(cap_style.highlight.terms or "").splitlines()
                        if t.strip()
                    ]
                    if cap_style and cap_style.highlight
                    else []
                )
                + ([sess["sku_id"]] if sess["sku_id"] else [])
            )

            class _HLSettings:
                enabled = bool(terms_text.strip())
                terms = terms_text
                color = (
                    cap_style.highlight.color
                    if cap_style and cap_style.highlight
                    else "#FFD166"
                )
                bold = True

            class _AppearanceProxy:
                highlight = _HLSettings()

            for beat in beats:
                text_val = str(beat.get("text") or "").strip()
                if not text_val:
                    continue
                t_seg = draft_lib.TextSegment(
                    text_val,
                    draft_lib.Timerange(
                        int(beat["start_us"]), int(beat["duration_us"])
                    ),
                    style=draft_lib.TextStyle(
                        size=font_size, bold=False, color=(1.0, 1.0, 1.0)
                    ),
                    clip_settings=draft_lib.ClipSettings(transform_y=-0.65),
                )
                try:
                    apply_text_highlights(t_seg, _AppearanceProxy())
                except Exception:
                    pass
                script.add_segment(t_seg, "Captions")

            generated = json.loads(script.dumps())
            clean_placeholder_font_paths(generated)

            # Add yellow CapCut time_marks on fallback beats
            time_marks = list(generated.get("time_marks") or [])
            for beat in beats:
                if beat.get("flag") == "suggest_replace":
                    time_marks.append(
                        {
                            "id": uuid4().hex,
                            "time": int(beat["start_us"]),
                            "color": "#f59e0b",
                            "title": f"⚠ Gợi ý thay cảnh · {str(beat.get('text') or '')[:42]}",
                        }
                    )
            if time_marks:
                generated["time_marks"] = time_marks

            _, content = store.load(output)
            store.refresh_clone_identity(output, content)
            for key in ("tracks", "duration", "fps", "canvas_config"):
                content[key] = generated[key]
            if time_marks:
                content["time_marks"] = time_marks
            content["materials"].update(generated["materials"])
            content["config"]["maintrack_adsorb"] = True
            content["render_index_track_mode_on"] = True
            content["name"] = draft_name
            content["path"] = str(output)

            # Apply enabled builtin skills (adaptive_color_skin, auto_sfx, animation_pack, text_effect_pack)
            skills_reg = SkillRegistry(self.studio.store_root / "skills_registry.json")
            full_caption_text = "\n".join(str(b.get("text") or "") for b in beats)
            skill_keywords = extract_auto_keywords(
                full_caption_text,
                canonical_terms or ([sess["sku_id"]] if sess["sku_id"] else []),
                limit=6,
            )
            hook_out = skills_reg.run_hook(
                "apply_draft",
                {
                    "draft": content,
                    "plan": {
                        "audio": {"duration_us": total_dur_us},
                        "shots": plan_shots,
                        "custom_note": note_effective,
                    },
                    "assets_dir": str(assets_dir),
                    "keywords": skill_keywords,
                    "allow_video_animations": True,
                    "allow_text_animations": True,
                    "allow_text_highlights": False,
                    "allow_color_adjustment": True,
                    "has_configured_color": False,
                },
            )
            if isinstance(hook_out.get("draft"), dict):
                content = hook_out["draft"]
            store.synchronize_after_edit(output, content, display_name=draft_name)
        except Exception:
            shutil.rmtree(output, ignore_errors=True)
            raise

        # Pin into Workbench so Tab 2 Timeline opens this draft immediately
        wb_res = None
        try:
            from .capcut_workbench_http import _get_service as _get_wb_service

            wb_res = _get_wb_service(self.studio).open_external_draft(str(output))
        except Exception:
            wb_res = None

        # Async single-pass NAS sync for approved kept clips only
        nas_job_id = ""
        if sync_to_nas and sess["project_root"] and Path(sess["project_root"]).exists():
            proj = ProjectT(sess["project_root"])
            cards_to_sync = [
                ContextCard.model_validate(cards_map[s])
                for s in kept_shas
                if s in cards_map
            ]
            items_to_sync = [
                {
                    "sha256": c.sha256,
                    "path": cards_map[c.sha256].get("local_path", ""),
                    "file_name": c.original_file_name,
                    "size_bytes": c.size_bytes,
                    "width": c.width,
                    "height": c.height,
                    "rotation": c.rotation,
                    "duration_us": c.duration_us,
                }
                for c in cards_to_sync
            ]
            if items_to_sync:
                nas_job_id = self.studio.nas_syncer.enqueue(
                    proj, items_to_sync, cards_to_sync
                )

        result = {
            "ok": True,
            "session_id": session_id,
            "draft_name": draft_name,
            "draft_path": str(output),
            "draft_key": (wb_res or {}).get("summary", {}).get("draft_key", ""),
            "nas_sync_job_id": nas_job_id,
            "beats_count": len(beats),
            "used_clips_count": len(set(used_shas)),
            "stats": sb["stats"],
        }
        self._set_session(session_id, build_result=result)
        return result
