from __future__ import annotations

import hashlib
import math
import subprocess
import sys
import wave
from array import array
from pathlib import Path

from .caption_repair_models import RepairWindow
from .media_runtime import ffmpeg_executable


SAMPLE_RATE = 48000


def file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def quiet_intervals(path: Path, offset_us: int) -> list[dict]:
    with wave.open(str(path), "rb") as stream:
        if (stream.getnchannels(), stream.getsampwidth(), stream.getframerate()) != (1, 2, SAMPLE_RATE):
            raise ValueError("Trích đoạn cần PCM mono 48 kHz / 16 bit")
        samples = array("h", stream.readframes(stream.getnframes()))
    if sys.byteorder != "little":
        samples.byteswap()
    step, threshold, start, intervals = SAMPLE_RATE // 100, 32768 * 0.01, None, []
    for index in range(0, len(samples), step):
        chunk = samples[index:index + step]
        quiet = sum(x * x for x in chunk) / len(chunk) < threshold * threshold
        if quiet and start is None:
            start = index
        if not quiet and start is not None:
            intervals.append((start, index))
            start = None
    if start is not None:
        intervals.append((start, len(samples)))
    return [{"start_us": offset_us + round(a * 1e6 / SAMPLE_RATE),
             "end_us": offset_us + round(b * 1e6 / SAMPLE_RATE)}
            for a, b in intervals if b - a >= SAMPLE_RATE * 0.25]


def audio_mapping(content: dict, window: RepairWindow) -> list[dict]:
    materials = {str(m["id"]): (kind, m) for kind, rows in content.get("materials", {}).items()
                 if isinstance(rows, list) for m in rows if isinstance(m, dict) and "id" in m}
    selected = []
    for track in content["tracks"]:
        for segment in track.get("segments", []):
            if segment["id"] not in window.speech_segment_ids:
                continue
            if (track.get("type") not in {"audio", "video"} or not track.get("visible", True)
                    or not segment.get("visible", True) or track.get("attribute", 0) or track.get("flag", 0)):
                raise ValueError("Đoạn thoại đã chọn bị ẩn/tắt hoặc chưa hỗ trợ cấu trúc track")
            if any(segment.get(k) for k in ("reverse", "is_tone_modify", "is_loop", "common_keyframes", "keyframe_refs")):
                raise ValueError("Audio có đảo chiều/pitch/loop/keyframe: cần render từ CapCut, không ghép gần đúng")
            for ref in segment.get("extra_material_refs", []):
                kind, material = materials.get(str(ref), ("unknown", {}))
                supported = {
                    "speeds": not material.get("curve_speed") and material.get("mode", 0) == 0,
                    "loudnesses": not material.get("enable"),
                    "vocal_separations": not material.get("choice") and not material.get("production_path"),
                    "placeholder_infos": True, "beats": True,
                    "sound_channel_mappings": material.get("audio_channel_mapping", 0) == 0,
                    "audio_fades": not material.get("fade_in_duration") and not material.get("fade_out_duration"),
                    "canvases": True,
                    "material_colors": True,
                    "material_animations": not material.get("animations") and material.get("multi_language_current", "none") == "none",
                }
                if not supported.get(kind, False):
                    raise ValueError(f"Xử lý audio chưa có bộ dựng đã kiểm chứng: {kind}")
            target, source = segment.get("target_timerange"), segment.get("source_timerange")
            if not target or not source or source["start"] < 0 or source["duration"] <= 0 or target["duration"] <= 0:
                raise ValueError("Thiếu source/target timing audio hợp lệ")
            speed, volume = float(segment.get("speed", 1)), float(segment.get("volume", 1))
            if not math.isfinite(speed) or not 0.5 <= speed <= 2 or not math.isfinite(volume) or not 0 < volume <= 10:
                raise ValueError("Tốc độ/âm lượng audio ngoài phạm vi bộ dựng trích đoạn")
            a, b = max(window.start_us, target["start"]), min(window.end_us, target["start"] + target["duration"])
            if a >= b:
                raise ValueError("Đoạn thoại đã chọn không nằm trong cửa sổ nhận dạng")
            source_start = source["start"] + (a - target["start"]) * speed
            source_end = min(source["start"] + source["duration"], source["start"] + (b - target["start"]) * speed)
            pad = (b - a - (source_end - source_start) / speed) / 1000
            if source_end <= source_start or pad > 50:
                raise ValueError("Audio nguồn thiếu quá 50 ms so với timeline; dừng để tránh tạo khoảng lặng giả")
            kind, material = materials.get(str(segment.get("material_id")), ("unknown", {}))
            path = Path(material.get("path", "")).expanduser()
            if kind not in {"audios", "videos"} or not path.is_file():
                raise ValueError("Thiếu media local hoặc clip ghép chưa được hỗ trợ")
            selected.append({"segment_id": segment["id"], "source_path": str(path.resolve()),
                             "source_start_us": source_start, "source_end_us": source_end,
                             "target_start_us": a, "target_end_us": b, "speed": speed, "volume": volume,
                             "samples": round((b - window.start_us) * SAMPLE_RATE / 1e6) - round((a - window.start_us) * SAMPLE_RATE / 1e6),
                             "delay_samples": round((a - window.start_us) * SAMPLE_RATE / 1e6), "rounding_pad_ms": max(0, pad)})
    selected.sort(key=lambda r: r["target_start_us"])
    if len(selected) != len(window.speech_segment_ids) or not selected:
        raise ValueError("Danh sách đoạn thoại thiếu/trùng ID")
    if any(a["target_end_us"] > b["target_start_us"] for a, b in zip(selected, selected[1:])):
        raise ValueError("Nhiều đoạn thoại chồng nhau; cần kiểm tra chọn track trước nhận dạng")
    return selected


def render_excerpt(content: dict, window: RepairWindow, folder: Path) -> dict:
    mapping = audio_mapping(content, window)
    paths = list(dict.fromkeys(row["source_path"] for row in mapping))
    source_hashes = {p: file_hash(Path(p)) for p in paths}
    filters = []
    for source_index, path in enumerate(paths):
        indices = [i for i, row in enumerate(mapping) if row["source_path"] == path]
        filters.append(f"[{source_index}:a]asplit={len(indices)}" + "".join(f"[s{i}]" for i in indices))
    for i, row in enumerate(mapping):
        filters.append(f"[s{i}]atrim=start={row['source_start_us']/1e6:.9f}:end={row['source_end_us']/1e6:.9f},"
                       f"asetpts=PTS-STARTPTS,atempo={row['speed']:.12f},aresample={SAMPLE_RATE},"
                       f"aformat=channel_layouts=mono,volume={row['volume']},apad,atrim=end_sample={row['samples']},"
                       f"adelay={row['delay_samples']}S:all=1[a{i}]")
    frames = round((window.end_us - window.start_us) * SAMPLE_RATE / 1e6)
    filters.append("".join(f"[a{i}]" for i in range(len(mapping))) +
                   f"amix=inputs={len(mapping)}:normalize=0:duration=longest,apad,atrim=end_sample={frames}[out]")
    folder.mkdir(parents=True, exist_ok=True)
    filter_path, audio_path = folder / (window.window_id + ".filter"), folder / (window.window_id + ".wav")
    if audio_path.exists():
        raise ValueError("Trích đoạn đã tồn tại; giữ kết quả để kiểm tra, không ghi đè")
    filter_path.write_text(";\n".join(filters), encoding="utf-8")
    command = [ffmpeg_executable(), "-hide_banner", "-loglevel", "error", "-nostdin", "-n"]
    for path in paths:
        command.extend(["-i", path])
    command.extend(["-filter_complex_script", str(filter_path), "-map", "[out]", "-ar", str(SAMPLE_RATE),
                    "-ac", "1", "-c:a", "pcm_s16le", str(audio_path)])
    process = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=120,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if process.returncode:
        raise ValueError("FFmpeg tạo trích đoạn lỗi: " + process.stderr[-1500:])
    with wave.open(str(audio_path), "rb") as stream:
        if stream.getnframes() != frames or stream.getframerate() != SAMPLE_RATE:
            raise ValueError("Trích đoạn lệch độ dài timeline")
    if any(file_hash(Path(p)) != digest for p, digest in source_hashes.items()):
        raise ValueError("Media nguồn thay đổi trong lúc dựng trích đoạn")
    return {**window.model_dump(), "file": str(audio_path.resolve()), "file_name": audio_path.name,
            "size_bytes": audio_path.stat().st_size, "sha256": file_hash(audio_path),
            "mapping": mapping, "source_hashes": source_hashes, "quiet_intervals": quiet_intervals(audio_path, window.start_us),
            "audio_method": "timeline_trims_constant_speed_not_native_capcut_render",
            "quiet_method": "10ms RMS below -40 dBFS for >=250ms; review only, not speech detection"}
