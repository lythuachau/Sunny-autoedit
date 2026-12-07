from __future__ import annotations

import hashlib
import json
import math
import subprocess
import threading
import wave
from array import array
from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .audio import seconds_to_us
from .models import MediaAsset

_FRAMING_META_LOCK = threading.Lock()
_FRAMING_META_CACHE: OrderedDict[tuple[str, int, int], dict] = OrderedDict()
_VALIDATED_WAV_LOCK = threading.Lock()
_VALIDATED_WAV_CHUNKS: dict[tuple[str, int, int], bool] = {}


def input_path(value: str) -> Path:
    value = value.strip()
    if len(value) > 1 and value[0] == value[-1] == '"':
        value = value[1:-1]
    return Path(value).expanduser().resolve(strict=True)


@lru_cache(maxsize=2048)
def _cached_file_hash(resolved_path: str, size: int, mtime_ns: int) -> str:
    with Path(resolved_path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def file_hash(path: Path) -> str:
    resolved = path.resolve()
    st = resolved.stat()
    return _cached_file_hash(str(resolved), st.st_size, st.st_mtime_ns)


@lru_cache(maxsize=2048)
def _cached_probe_media(resolved_path: str, size: int, mtime_ns: int) -> dict:
    p = Path(resolved_path)
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(p),
        ],
        capture_output=True,
        check=True,
        timeout=90,
    )
    info = json.loads(result.stdout)
    streams = info.get("streams", [])
    video_streams = [
        s
        for s in streams
        if s.get("codec_type") == "video"
        and not s.get("disposition", {}).get("attached_pic")
    ]
    video = video_streams[0] if video_streams else {}
    duration = info.get("format", {}).get("duration") or video.get("duration")
    if duration is None:
        raise ValueError(f"Thiếu thời lượng: {p.name}")
    raw_w = int(video.get("width", 0) or 0)
    raw_h = int(video.get("height", 0) or 0)
    rot_invalid = False
    rot_deg_raw = 0.0
    signed_rotation = 0
    if video:
        rotations = [video.get("tags", {}).get("rotate", 0)] + [
            entry.get("rotation", 0) for entry in video.get("side_data_list", [])
        ]
        for value in rotations:
            try:
                deg = float(value or 0)
            except (TypeError, ValueError):
                deg = 0.0
            if not math.isclose(deg % 360, 0, abs_tol=1e-6):
                rounded_signed = int(round(deg))
                rounded_mod = rounded_signed % 360
                if (
                    not math.isclose(deg, rounded_signed, abs_tol=1e-3)
                    or rounded_mod not in {0, 90, 180, 270}
                ):
                    rot_invalid = True
                    rot_deg_raw = deg
                else:
                    if abs(rounded_signed) >= 360:
                        rounded_signed = (
                            -(abs(rounded_signed) % 360)
                            if rounded_signed < 0
                            else rounded_signed % 360
                        )
                    signed_rotation = rounded_signed
    if raw_w and raw_h:
        if abs(signed_rotation) % 180 == 90:
            display_w, display_h = raw_h, raw_w
        else:
            display_w, display_h = raw_w, raw_h
    else:
        display_w, display_h = 0, 0
        signed_rotation = 0
    cache_key = (resolved_path, size, mtime_ns)
    framing_meta = {
        "video_stream_count": len(video_streams),
        "sample_aspect_ratio": video.get("sample_aspect_ratio", "1:1") if video else "1:1",
        "rot_invalid": rot_invalid,
        "rot_deg_raw": rot_deg_raw,
    }
    with _FRAMING_META_LOCK:
        _FRAMING_META_CACHE.pop(cache_key, None)
        _FRAMING_META_CACHE[cache_key] = framing_meta
        while len(_FRAMING_META_CACHE) > 1024:
            _FRAMING_META_CACHE.popitem(last=False)
    return {
        "path": str(p),
        "file_name": p.name,
        "sha256": _cached_file_hash(resolved_path, size, mtime_ns),
        "duration_us": seconds_to_us(duration),
        "width": raw_w,
        "height": raw_h,
        "display_width": display_w,
        "display_height": display_h,
        "rotation": signed_rotation,
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
    }


def probe_media(path: Path) -> MediaAsset:
    resolved = path.resolve()
    st = resolved.stat()
    data = _cached_probe_media(str(resolved), st.st_size, st.st_mtime_ns)
    return MediaAsset(**data)


def probe_framing_meta(path: Path) -> dict:
    resolved = path.resolve()
    st = resolved.stat()
    key = (str(resolved), st.st_size, st.st_mtime_ns)
    with _FRAMING_META_LOCK:
        meta = _FRAMING_META_CACHE.get(key)
        if meta is not None:
            _FRAMING_META_CACHE.move_to_end(key)
            return dict(meta)
    _cached_probe_media(*key)
    with _FRAMING_META_LOCK:
        meta = _FRAMING_META_CACHE.get(key)
        if meta is not None:
            _FRAMING_META_CACHE.move_to_end(key)
            return dict(meta)
    _cached_probe_media.__wrapped__(*key)
    with _FRAMING_META_LOCK:
        meta = _FRAMING_META_CACHE.get(key)
        if meta is not None:
            _FRAMING_META_CACHE.move_to_end(key)
            return dict(meta)
    return {
        "video_stream_count": 0,
        "sample_aspect_ratio": "1:1",
        "rot_invalid": False,
        "rot_deg_raw": 0.0,
    }


@dataclass(frozen=True)
class AudioChunk:
    path: Path
    source_start_us: int
    source_end_us: int
    core_start_us: int
    core_end_us: int


def expected_audio_chunks(source: MediaAsset, folder: Path) -> list[AudioChunk]:
    if not source.has_audio:
        raise ValueError("Nguồn voice-over không có luồng audio")
    chunks = []
    for index, core_start in enumerate(range(0, source.duration_us, 90_000_000)):
        core_end = min(source.duration_us, core_start + 90_000_000)
        start, end = (
            max(0, core_start - 250000),
            min(source.duration_us, core_end + 250000),
        )
        path = folder / f"analysis_{index:04d}.wav"
        chunks.append(AudioChunk(path, start, end, core_start, core_end))
    return chunks


def _validate_wav_chunk(chunk: AudioChunk, *, raise_on_error: bool = False) -> bool:
    if not chunk.path.is_file():
        return False
    st = chunk.path.stat()
    key = (str(chunk.path.resolve()), st.st_size, st.st_mtime_ns)
    with _VALIDATED_WAV_LOCK:
        if _VALIDATED_WAV_CHUNKS.get(key) and 0 < st.st_size <= 4_000_000:
            return True
    expected_dur = chunk.source_end_us - chunk.source_start_us
    with wave.open(str(chunk.path), "rb") as stream:
        actual = round(stream.getnframes() * 1_000_000 / stream.getframerate())
        if (
            abs(actual - expected_dur) > 50000
            or stream.getsampwidth() != 2
            or stream.getnchannels() != 1
        ):
            if raise_on_error:
                raise ValueError("Audio phân tích không khớp timebase nguồn")
            return False
    if st.st_size <= 0 or st.st_size > 4_000_000:
        if raise_on_error:
            raise ValueError("Audio phân tích vượt giới hạn upload trực tiếp")
        return False
    with _VALIDATED_WAV_LOCK:
        if len(_VALIDATED_WAV_CHUNKS) >= 1024:
            _VALIDATED_WAV_CHUNKS.clear()
        _VALIDATED_WAV_CHUNKS[key] = True
    return True


def load_cached_audio_chunks(source: MediaAsset, folder: Path) -> list[AudioChunk] | None:
    if not source.has_audio or source.duration_us <= 0:
        return None
    chunks = expected_audio_chunks(source, folder)
    if not chunks:
        return None
    try:
        for chunk in chunks:
            if not _validate_wav_chunk(chunk, raise_on_error=False):
                return None
    except (OSError, wave.Error):
        return None
    return chunks


def prepare_audio(source: MediaAsset, folder: Path) -> list[AudioChunk]:
    chunks = expected_audio_chunks(source, folder)
    folder.mkdir(parents=True, exist_ok=True)
    for chunk in chunks:
        path = chunk.path
        if not path.exists():
            temporary = path.with_suffix(".part.wav")
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-ss",
                    f"{chunk.source_start_us / 1_000_000:.6f}",
                    "-i",
                    source.path,
                    "-t",
                    f"{(chunk.source_end_us - chunk.source_start_us) / 1_000_000:.6f}",
                    "-map",
                    "0:a:0",
                    "-vn",
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-c:a",
                    "pcm_s16le",
                    str(temporary),
                ],
                check=True,
                capture_output=True,
                timeout=180,
            )
            temporary.replace(path)
        _validate_wav_chunk(chunk, raise_on_error=True)
    return chunks


def quiet_waveform_guard(chunks: list[AudioChunk], threshold_db: float = -45):
    ceiling = 32768 * math.pow(10, threshold_db / 20)

    def is_quiet(start_us: int, end_us: int) -> bool:
        covered = 0
        for chunk in chunks:
            start, end = (
                max(start_us, chunk.core_start_us),
                min(end_us, chunk.core_end_us),
            )
            if end <= start:
                continue
            with wave.open(str(chunk.path), "rb") as stream:
                rate = stream.getframerate()
                stream.setpos(round((start - chunk.source_start_us) * rate / 1_000_000))
                remaining = round((end - start) * rate / 1_000_000)
                while remaining > 0:
                    count = min(remaining, max(1, round(rate * 0.01)))
                    samples = array("h", stream.readframes(count))
                    if not samples:
                        return False
                    rms = math.sqrt(sum(v * v for v in samples) / len(samples))
                    if rms > ceiling:
                        return False
                    remaining -= len(samples)
            covered += end - start
        return covered == end_us - start_us

    return is_quiet
