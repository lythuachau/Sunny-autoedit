from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]


def assert_isolated_path(path: Path) -> None:
    raw = str(path)
    low = raw.casefold()
    for forbidden in ("capcut rv", "111926", "mycloudpr4100", "s_2eca65909dbd"):
        if forbidden in low:
            raise AssertionError(f"Path {raw!r} violates unit test isolation ({forbidden})")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_pcm_wav(
    path: Path,
    *,
    duration_sec: float = 2.0,
    sample_rate: int = 16000,
    freq_hz: float = 440.0,
    silence_segments: list[tuple[float, float]] | None = None,
) -> Path:
    assert_isolated_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    total_frames = int(round(duration_sec * sample_rate))
    silence = silence_segments or []
    frames = bytearray()
    for i in range(total_frames):
        t = i / sample_rate
        in_silence = any(s <= t < e for s, e in silence)
        val = 0 if in_silence else int(12000 * math.sin(2 * math.pi * freq_hz * t))
        frames.extend(struct.pack("<h", val))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))
    return path


def has_ffmpeg() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def make_synthetic_mp4(
    path: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    duration_sec: float = 1.0,
    color: str = "0x2b6cb0",
    display_rotation: int | None = None,
    with_audio: bool = False,
) -> Path:
    assert_isolated_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color}:s={width}x{height}:r=30:d={duration_sec:.2f}",
    ]
    if with_audio:
        cmd.extend(
            [
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=440:sample_rate=44100:duration={duration_sec:.2f}",
            ]
        )
    if display_rotation is not None:
        raw_tmp = path.with_name(f".raw_{path.name}")
        cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast"])
        if with_audio:
            cmd.extend(["-c:a", "aac"])
        else:
            cmd.append("-an")
        cmd.append(str(raw_tmp))
        try:
            subprocess.run(cmd, check=True, capture_output=True, timeout=60)
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-display_rotation:v:0",
                    str(display_rotation),
                    "-i",
                    str(raw_tmp),
                    "-c",
                    "copy",
                    str(path),
                ],
                check=True,
                capture_output=True,
                timeout=60,
            )
        finally:
            raw_tmp.unlink(missing_ok=True)
        return path
    cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast"])
    if with_audio:
        cmd.extend(["-c:a", "aac"])
    else:
        cmd.append("-an")
    cmd.append(str(path))
    subprocess.run(cmd, check=True, capture_output=True, timeout=60)
    return path


def make_synthetic_mp3(path: Path, *, duration_sec: float = 2.0) -> Path:
    assert_isolated_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wav_tmp = path.with_suffix(".tmp.wav")
    write_pcm_wav(wav_tmp, duration_sec=duration_sec)
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(wav_tmp),
                "-c:a",
                "libmp3lame",
                "-b:a",
                "128k",
                str(path),
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )
    finally:
        wav_tmp.unlink(missing_ok=True)
    return path


def make_minimal_capcut_draft(
    draft_dir: Path,
    *,
    name: str = "TestDraft",
    duration_us: int = 3_000_000,
    timeline_id: str = "11111111-1111-4111-8111-111111111111",
    project_id: str = "22222222-2222-4222-8222-222222222222",
    media_files: dict[str, bytes] | None = None,
) -> Path:
    assert_isolated_path(draft_dir)
    tl_dir = draft_dir / "Timelines" / timeline_id
    tl_dir.mkdir(parents=True, exist_ok=True)
    materials_videos = []
    if media_files:
        res_dir = draft_dir / "Resources"
        res_dir.mkdir(parents=True, exist_ok=True)
        for fname, raw in media_files.items():
            fpath = res_dir / fname
            fpath.parent.mkdir(parents=True, exist_ok=True)
            fpath.write_bytes(raw)
            materials_videos.append(
                {
                    "id": f"mat_{fname}",
                    "path": fpath.as_posix(),
                    "material_name": fname,
                    "duration": duration_us,
                    "width": 1080,
                    "height": 1920,
                    "type": "video",
                }
            )
    content: dict[str, Any] = {
        "id": timeline_id,
        "name": name,
        "path": str(draft_dir),
        "duration": duration_us,
        "export_range": {"start": 0, "duration": duration_us},
        "fps": 30,
        "canvas_config": {"width": 1080, "height": 1920, "ratio": "9:16"},
        "config": {"maintrack_adsorb": True},
        "tracks": [
            {
                "id": "trk_v1",
                "type": "video",
                "flag": 0,
                "segments": [],
            }
        ],
        "materials": {"videos": materials_videos, "audios": [], "texts": []},
    }
    raw_content = json.dumps(content, ensure_ascii=False)
    (draft_dir / "draft_content.json").write_text(raw_content, encoding="utf-8")
    (tl_dir / "draft_content.json").write_text(raw_content, encoding="utf-8")
    (draft_dir / "Timelines" / "project.json").write_text(
        json.dumps(
            {
                "id": project_id,
                "main_timeline_id": timeline_id,
                "timelines": [{"id": timeline_id, "update_time": 0}],
                "update_time": 0,
            }
        ),
        encoding="utf-8",
    )
    (draft_dir / "draft_meta_info.json").write_text(
        json.dumps(
            {
                "draft_id": project_id,
                "draft_name": name,
                "draft_fold_path": draft_dir.as_posix(),
                "draft_root_path": str(draft_dir.parent),
                "draft_need_rename_folder": False,
                "tm_draft_create": 0,
                "tm_draft_modified": 0,
                "tm_duration": duration_us,
            }
        ),
        encoding="utf-8",
    )
    return draft_dir


def init_temp_project_t(project_root: Path):
    from core.jewelry.project import ProjectT

    assert_isolated_path(project_root)
    project_root.mkdir(parents=True, exist_ok=True)
    proj = ProjectT(project_root)
    proj.initialize()
    return proj
