from __future__ import annotations

import hashlib
import json
from pathlib import Path

from PIL import Image

MAX_COVER_BYTES = 6_000_000
MAX_COVER_FRAMES = 240
MAX_COVER_PIXELS = 16_000_000


class CoverPreviewError(ValueError):
    pass


def decode_cover(image, size=(280, 280)):
    count = getattr(image, "n_frames", 1)
    if image.format not in {"PNG", "JPEG", "GIF", "WEBP"}:
        raise CoverPreviewError("Định dạng ảnh thư viện chưa hỗ trợ")
    if (
        count > MAX_COVER_FRAMES
        or image.width * image.height * count > MAX_COVER_PIXELS
    ):
        raise CoverPreviewError("Ảnh động vượt giới hạn giải mã")
    frames, durations = [], []
    for index in range(count):
        image.seek(index)
        image.load()
        duration = int(image.info.get("duration", 100) or 100)
        if count > 1 and not 10 <= duration <= 10000:
            raise CoverPreviewError("Nhịp ảnh động nằm ngoài giới hạn hỗ trợ")
        frame = image.convert("RGBA")
        frame.thumbnail(size)
        frames.append(frame.copy())
        durations.append(duration)
    return frames, durations


def motion_source_path(cover: Path) -> Path:
    return cover.with_suffix(".source")


def motion_info_path(cover: Path) -> Path:
    return cover.with_suffix(".preview.json")


def cached_motion_info(cover: Path) -> dict:
    path = motion_info_path(cover)
    try:
        if path.stat().st_size > 10000:
            return {}
        result = json.loads(path.read_text(encoding="utf-8"))
        if (
            result.get("schema_version") != 1
            or type(result.get("frame_count")) is not int
            or not 1 <= result["frame_count"] <= MAX_COVER_FRAMES
        ):
            return {}
        source = motion_source_path(cover)
        if not 0 < source.stat().st_size <= MAX_COVER_BYTES:
            return {}
        return result
    except (OSError, ValueError, AttributeError):
        return {}


def load_motion_cover(cover: Path):
    info = cached_motion_info(cover)
    source = motion_source_path(cover)
    if not info:
        raise ValueError("Ảnh động cần tải lại từ thư viện")
    with source.open("rb") as stream:
        data = stream.read(MAX_COVER_BYTES + 1)
    if len(data) > MAX_COVER_BYTES:
        raise CoverPreviewError("Ảnh vượt giới hạn 6 MB")
    if hashlib.sha256(data).hexdigest() != info.get("sha256"):
        raise ValueError("Ảnh thư viện đã đổi; tải lại trước khi xem")
    from io import BytesIO

    with Image.open(BytesIO(data)) as image:
        frames, durations = decode_cover(image)
    if len(frames) != info["frame_count"]:
        raise ValueError("Số khung ảnh động không khớp cache")
    return frames, durations
