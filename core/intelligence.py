"""
core/intelligence.py
Bộ xử lý timeline của AutoCapSync Pro (KHÔNG dùng STT/whisper).

Quy trình tối ưu tốc độ:
  1. Lấy độ dài audio bằng ffprobe (gần như tức thì, không nạp model).
  2. Chia độ dài audio theo thời lượng mỗi ảnh do người dùng chọn.
  3. Rải ảnh trong thư viện tuần tự (round-robin) theo timeline.

Phần chữ (lời nói -> phụ đề) để CapCut tự nhận diện bằng Smart Captions
(智能字幕) sau khi mở draft, vì backend capcut-mate không có chức năng STT.
"""
from __future__ import annotations

import json
import math
import random
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from config.settings import IMAGE_EXTENSIONS, Settings

# Callback log: nhận 1 chuỗi, trả None (UI sẽ đẩy vào ô log)
LogFn = Callable[[str], None]


# ---------------------------------------------------------------------------
# DATA MODELS
# ---------------------------------------------------------------------------
@dataclass
class Transcript:
    """Thông tin audio tối giản (chỉ còn thời lượng)."""

    duration: float


@dataclass
class TimelineClip:
    """Một clip ảnh trên timeline."""

    image_path: str
    start: float
    end: float

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


# ---------------------------------------------------------------------------
# AUDIO ANALYZER (chỉ lấy thời lượng, không nhận dạng giọng nói)
# ---------------------------------------------------------------------------
class AudioAnalyzer:
    """Lấy thời lượng audio bằng ffprobe."""

    def __init__(self, settings: Settings, log: Optional[LogFn] = None):
        self.settings = settings
        self.log = log or (lambda msg: None)

    def get_duration(self, audio_path: str) -> float:
        """Trả về thời lượng audio (giây) qua ffprobe."""
        if not Path(audio_path).exists():
            raise FileNotFoundError(f"Không tìm thấy file audio: {audio_path}")

        if shutil.which("ffprobe") is None:
            raise RuntimeError(
                "Không tìm thấy ffprobe trong PATH. Cài ffmpeg: winget install Gyan.FFmpeg"
            )

        cmd = [
            "ffprobe", "-v", "quiet",
            "-print_format", "json",
            "-show_format", audio_path,
        ]
        try:
            out = subprocess.run(cmd, capture_output=True, check=True).stdout
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"ffprobe lỗi khi đọc audio: {exc.stderr[:300]!r}") from exc

        info = json.loads(out or b"{}")
        duration = float(info.get("format", {}).get("duration", 0.0))
        self.log(f"[AUDIO] {Path(audio_path).name}: thời lượng {duration:.2f}s")
        return duration


# ---------------------------------------------------------------------------
# IMAGE LIBRARY
# ---------------------------------------------------------------------------
class ImageLibrary:
    """Quản lý thư viện ảnh (quét tuần tự theo tên file)."""

    def __init__(self, images_dir: str, log: Optional[LogFn] = None):
        self.images_dir = Path(images_dir)
        self.log = log or (lambda msg: None)
        self._all_images: list[str] = []
        self._scan()

    def _scan(self) -> None:
        if not self.images_dir.exists():
            self.log(f"[IMG] Cảnh báo: thư mục ảnh không tồn tại: {self.images_dir}")
            return

        for path in sorted(self.images_dir.rglob("*")):
            if path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            self._all_images.append(str(path))

        self.log(f"[IMG] Quét được {len(self._all_images)} ảnh.")

    @property
    def is_empty(self) -> bool:
        return len(self._all_images) == 0

    @property
    def all_images(self) -> list[str]:
        return list(self._all_images)


# ---------------------------------------------------------------------------
# TIMELINE BUILDER
# ---------------------------------------------------------------------------
class TimelineBuilder:
    """Chia thời lượng audio thành clip và rải ảnh tuần tự."""

    def __init__(self, settings: Settings, log: Optional[LogFn] = None):
        self.settings = settings
        self.log = log or (lambda msg: None)

    def _split_duration(self, duration: float) -> list[tuple[float, float]]:
        """Chia timeline thành các clip có độ dài cố định theo cấu hình."""
        clip_duration = max(0.1, self.settings.clip_duration)
        clip_count = max(1, math.ceil(duration / clip_duration))
        return [
            (
                index * clip_duration,
                min((index + 1) * clip_duration, duration),
            )
            for index in range(clip_count)
        ]

    def build(self, duration: float, library: ImageLibrary) -> list[TimelineClip]:
        """Sinh danh sách TimelineClip phủ toàn bộ thời lượng audio."""
        if library.is_empty:
            raise RuntimeError("Thư viện ảnh trống, không thể dựng timeline.")
        if duration <= 0:
            raise RuntimeError("Thời lượng audio không hợp lệ.")

        clips: list[TimelineClip] = []
        all_images = library.all_images
        random.shuffle(all_images)
        self.log("[TL] Da random thu tu anh cho lan dung nay.")
        for idx, (start, end) in enumerate(self._split_duration(duration)):
            image_path = all_images[idx % len(all_images)]
            clips.append(
                TimelineClip(
                    image_path=image_path,
                    start=round(start, 3),
                    end=round(end, 3),
                )
            )

        self.log(
            f"[TL] Dung {len(clips)} clip, moi anh toi da "
            f"{self.settings.clip_duration:.2f}s (anh cuoi phu phan audio con lai)."
        )
        return clips


# ---------------------------------------------------------------------------
# FACADE
# ---------------------------------------------------------------------------
class IntelligenceEngine:
    """Điểm vào duy nhất: audio + thư viện ảnh -> (Transcript, timeline)."""

    def __init__(self, settings: Settings, log: Optional[LogFn] = None):
        self.settings = settings
        self.log = log or (lambda msg: None)
        self.audio = AudioAnalyzer(settings, log)
        self.timeline_builder = TimelineBuilder(settings, log)

    def process(
        self, audio_path: str, images_dir: str
    ) -> tuple[Transcript, list[TimelineClip]]:
        duration = self.audio.get_duration(audio_path)
        library = ImageLibrary(images_dir, self.log)
        timeline = self.timeline_builder.build(duration, library)
        return Transcript(duration=duration), timeline
