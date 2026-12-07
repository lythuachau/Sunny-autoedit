from __future__ import annotations

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageOps

from .media import input_path, probe_media
from .workflow import write_json

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}


def catalog_sources(repo_root: str, output: Path) -> dict:
    root = input_path(repo_root)
    if not root.is_dir():
        raise ValueError("Kho B-roll phải là thư mục")
    assets = []
    for path in sorted(root.rglob("*")):
        if path.suffix.casefold() not in VIDEO_EXTENSIONS or not path.is_file():
            continue
        resolved = path.resolve(strict=True)
        if not resolved.is_relative_to(root):
            raise ValueError("Kho có liên kết dẫn ra ngoài thư mục B-roll đã chọn")
        stat = resolved.stat()
        assets.append(
            {
                "path": str(resolved),
                "relative_path": str(path.relative_to(root)),
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "visual_reviewed": False,
            }
        )
    result = {
        "repo_root": str(root),
        "assets": assets,
        "count": len(assets),
        "note": "Tên thư mục chỉ giúp tìm ứng viên, chưa chứng minh nội dung sản phẩm",
    }
    write_json(output, result)
    return {"catalog_path": str(output.resolve()), "count": len(assets)}


def inspect_source(
    repo_root: str, source_path: str, output: Path, *, start_us: int, duration_us: int
) -> dict:
    root, source = input_path(repo_root), input_path(source_path)
    if (
        not source.is_relative_to(root)
        or source.suffix.casefold() not in VIDEO_EXTENSIONS
    ):
        raise ValueError("Chỉ kiểm tra video nằm trong kho B-roll đã chọn")
    st_before = source.stat()
    asset = probe_media(source)
    if not asset.width or not asset.height or start_us < 0 or duration_us <= 0:
        raise ValueError("Cần video hợp lệ và khoảng nguồn có độ dài dương")
    if start_us + duration_us > asset.duration_us:
        raise ValueError("Khoảng xem vượt thời lượng thật của B-roll")
    folder = output / asset.sha256 / f"{start_us}_{duration_us}"
    insp_file = folder / "inspection.json"
    contact_path = folder / "contact.png"
    if insp_file.is_file() and contact_path.is_file():
        try:
            cached = json.loads(insp_file.read_text(encoding="utf-8"))
            cached_frames = cached.get("frames", [])
            if (
                cached.get("asset", {}).get("sha256") == asset.sha256
                and cached.get("start_us") == start_us
                and cached.get("duration_us") == duration_us
                and cached_frames
                and all(
                    Path(f).is_file() and Path(f).stat().st_size > 0
                    for f in cached_frames
                )
            ):
                return cached
        except (OSError, ValueError, KeyError):
            pass
    folder.mkdir(parents=True, exist_ok=True)
    end = start_us + duration_us
    inset = min(50000, duration_us // 4)
    times = sorted({start_us + inset, start_us + duration_us // 2, end - inset})

    def _extract_frame(timestamp: int) -> str:
        frame = folder / f"frame_{timestamp}.png"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-threads",
                "1",
                "-ss",
                f"{timestamp / 1_000_000:.6f}",
                "-i",
                str(source),
                "-frames:v",
                "1",
                "-vf",
                "scale=360:640:force_original_aspect_ratio=decrease,format=rgb24",
                "-threads",
                "1",
                str(frame),
            ],
            check=True,
            capture_output=True,
            timeout=90,
        )
        if not frame.is_file() or frame.stat().st_size == 0:
            raise ValueError(
                "FFmpeg chưa trả ảnh thật; không coi exit 0 là đã xem được cảnh"
            )
        with Image.open(frame) as image:
            image.verify()
        return str(frame.resolve())

    if len(times) > 1:
        with ThreadPoolExecutor(max_workers=min(3, len(times))) as pool:
            frames = list(pool.map(_extract_frame, times))
    else:
        frames = [_extract_frame(timestamp) for timestamp in times]
    st_after = source.stat()
    if (st_after.st_size, st_after.st_mtime_ns) != (
        st_before.st_size,
        st_before.st_mtime_ns,
    ) and probe_media(source).model_dump() != asset.model_dump():
        raise ValueError("Nguồn thay đổi trong khi tạo ảnh kiểm tra")
    contact_path = folder / "contact.png"
    contact = Image.new("RGB", (360 * len(frames), 640), "#17191c")
    for index, frame in enumerate(frames):
        with Image.open(frame) as image:
            fitted = ImageOps.contain(image.convert("RGB"), (360, 640))
            contact.paste(
                fitted,
                (index * 360 + (360 - fitted.width) // 2, (640 - fitted.height) // 2),
            )
    contact.save(contact_path)
    result = {
        "asset": asset.model_dump(),
        "start_us": start_us,
        "duration_us": duration_us,
        "timestamps_us": times,
        "frames": frames,
        "contact_path": str(contact_path.resolve()),
        "semantic_match_confirmed": False,
    }
    write_json(folder / "inspection.json", result)
    return result
