from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path


def ffmpeg_executable() -> str:
    explicit = os.environ.get("DRAFT_AI_FFMPEG")
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise FileNotFoundError("DRAFT_AI_FFMPEG không trỏ tới file FFmpeg")
        return str(path.resolve())
    installed = shutil.which("ffmpeg")
    if installed:
        return installed
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except (ImportError, RuntimeError) as exc:
        raise FileNotFoundError("Thiếu FFmpeg; chạy bộ cài CapCut Story Editor") from exc


def audio_duration_us(path: Path) -> int:
    process = subprocess.run([ffmpeg_executable(), "-hide_banner", "-i", str(path)], capture_output=True,
                             text=True, errors="replace", timeout=15,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", process.stderr)
    if not match:
        raise ValueError(f"Chưa đọc được thời lượng audio: {path.name}")
    duration = (int(match[1]) * 3600 + int(match[2]) * 60 + float(match[3])) * 1_000_000
    if duration <= 0:
        raise ValueError(f"Audio rỗng hoặc không hợp lệ: {path.name}")
    return round(duration)
