from __future__ import annotations

import re
import subprocess
from functools import lru_cache
from pathlib import Path

from .media_runtime import ffmpeg_executable


SILENCE_START_PATTERN = re.compile(r"silence_start:\s*([0-9.]+)")
SILENCE_END_PATTERN = re.compile(r"silence_end:\s*([0-9.]+)")


@lru_cache(maxsize=1024)
def detect_audible_onset_us(
    path_value: str,
    duration_us: int | None = None,
) -> int | None:
    path = Path(path_value).expanduser()
    if not path.is_file():
        return None
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        process = subprocess.run(
            [
                ffmpeg_executable(),
                "-hide_banner",
                "-nostats",
                "-i",
                str(path),
                "-t",
                "3",
                "-af",
                "silencedetect=noise=-42dB:d=0.0125",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=15,
            check=False,
            creationflags=creation_flags,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return None
    if process.returncode != 0:
        return None
    silence_started_at: float | None = None
    for line in process.stderr.splitlines():
        start_match = SILENCE_START_PATTERN.search(line)
        if start_match and silence_started_at is None:
            silence_started_at = float(start_match.group(1))
            if silence_started_at > 0.025:
                return 0
            continue
        end_match = SILENCE_END_PATTERN.search(line)
        if end_match and silence_started_at is not None:
            onset_us = max(int(float(end_match.group(1)) * 1_000_000), 0)
            if duration_us is not None:
                onset_us = min(onset_us, max(int(duration_us) - 50_000, 0))
            return onset_us
    return 0 if silence_started_at is None else None
