from __future__ import annotations

import io
import re
import subprocess
import threading
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated
from uuid import uuid4

from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field

from .caption_display import title_case_products
from .caption_timing import layout_captions
from .media import file_hash
from .models import Word
from .presentation_models import CaptionSettings
from .subtitles import spoken_script


class TextLayoutPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=2000)
    title: str = Field(default="", max_length=500)
    settings: CaptionSettings = Field(default_factory=CaptionSettings)
    products: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(
        default_factory=list, max_length=500
    )
    title_case: bool = True


def preview_text_layout(data: dict) -> dict:
    request = TextLayoutPreview.model_validate(data)
    words = [
        Word(text=text, start_us=index * 300_000, end_us=(index + 1) * 300_000)
        for index, text in enumerate(spoken_script(request.text).split())
    ]
    layout = layout_captions(
        SimpleNamespace(mapped_words=words, duration_us=max(1, len(words) * 300_000)),
        request.settings,
        products=request.products,
        title_case=request.title_case,
    )
    return {
        "ok": True,
        "rows": [row["text"] for row in layout.rows] or [""],
        "title": title_case_products(request.title, request.products)
        if request.title_case
        else request.title,
        "warnings": list(
            dict.fromkeys(
                reason for item in layout.review_items for reason in item["reasons"]
            )
        ),
        "timing_mode": "illustrative",
    }


class PresentationPreview:
    def __init__(self):
        self.assets: OrderedDict[str, tuple[Path, str, Path | None, str]] = (
            OrderedDict()
        )
        self.lock = threading.RLock()
        self.broll: OrderedDict[str, tuple[Path, dict[str, Path]]] = OrderedDict()

    def register(
        self, path: Path, kind: str, root: Path | None = None, digest: str = ""
    ) -> str:
        value = (path, kind, root, digest)
        with self.lock:
            token = next(
                (key for key, item in self.assets.items() if item == value), None
            )
            if token is None:
                token = uuid4().hex
                self.assets[token] = value
            self.assets.move_to_end(token)
            while len(self.assets) > 512:
                self.assets.popitem(last=False)
        return f"/api/editor/presentation/image?token={token}"

    def broll_index(self, index: dict, root: Path) -> dict:
        with self.lock:
            token = (
                next(
                    (key for key, value in self.broll.items() if value[0] == root), None
                )
                or uuid4().hex
            )
            sources = {
                row["asset_id"]: root / str(row.get("relative_path") or "")
                for row in index.get("items", [])
                if re.fullmatch(r"BR_[a-f0-9]{16}", str(row.get("asset_id", "")))
            }
            self.broll[token] = (root, sources)
            self.broll.move_to_end(token)
            while len(self.broll) > 16:
                self.broll.popitem(last=False)
        return index | {
            "items": [
                row
                | {
                    "preview_url": f"/api/editor/presentation/image?token={token}.{row['asset_id']}"
                    if row.get("asset_id") in sources
                    else ""
                }
                for row in index.get("items", [])
            ]
        }

    def image(self, token: str) -> bytes:
        with self.lock:
            value = (
                self.assets.get(token) if re.fullmatch(r"[a-f0-9]{32}", token) else None
            )
            if re.fullmatch(r"[a-f0-9]{32}\.BR_[a-f0-9]{16}", token):
                project_token, asset_id = token.split(".")
                project = self.broll.get(project_token)
                if project and asset_id in project[1]:
                    value = (project[1][asset_id], "video", project[0], "")
        if value is None:
            raise ValueError("Ảnh xem trước đã hết hạn; tải lại dữ liệu Editor.")
        path, kind, root, digest = value
        resolved = path.resolve(strict=True)
        if root is not None and not resolved.is_relative_to(root.resolve()):
            raise ValueError("Nguồn xem trước phải nằm trong kho B-roll đã mở.")
        if resolved.suffix.lower() not in (
            {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
            if kind == "video"
            else {".png", ".jpg", ".jpeg", ".webp"}
        ):
            raise ValueError("Định dạng nguồn xem trước chưa được hỗ trợ.")
        if digest and file_hash(resolved) != digest:
            raise ValueError(
                "Ảnh logo đã thay đổi; xác minh lại để xem trước đúng tệp."
            )
        stat = resolved.stat()
        return self._image(str(resolved), kind, stat.st_size, stat.st_mtime_ns)

    @staticmethod
    @lru_cache(maxsize=32)
    def _image(path: str, kind: str, size: int, modified: int) -> bytes:
        if kind == "video":
            result = subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-nostdin",
                    "-threads",
                    "1",
                    "-ss",
                    "0",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-i",
                    path,
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=540:960:force_original_aspect_ratio=decrease",
                    "-f",
                    "image2pipe",
                    "-vcodec",
                    "png",
                    "-threads",
                    "1",
                    "pipe:1",
                ],
                capture_output=True,
                timeout=15,
                check=True,
            )
            return result.stdout
        with Image.open(path) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail((1080, 1920))
            buffer = io.BytesIO()
            image.convert("RGBA").save(buffer, format="PNG")
            return buffer.getvalue()


def cached_font(cache: Path | None, meta) -> Path:
    if (
        cache is None
        or not re.fullmatch(r"\d+", meta.resource_id)
        or not re.fullmatch(r"[a-f0-9]{32}", meta.md5)
    ):
        raise ValueError("Font chưa có tài nguyên xem trước.")
    root = cache.resolve()
    package = (root / meta.resource_id / meta.md5).resolve()
    if not package.is_relative_to(root) or not package.is_dir():
        raise ValueError("Font chưa được tải trên máy chủ; preview dùng font thay thế.")
    for index, candidate in enumerate(package.rglob("*")):
        if index >= 256:
            break
        if candidate.suffix.lower() not in {".ttf", ".otf", ".woff", ".woff2"}:
            continue
        resolved = candidate.resolve()
        if (
            resolved.is_relative_to(package)
            and resolved.is_file()
            and resolved.stat().st_size <= 16 * 1024**2
        ):
            return resolved
    raise ValueError("Gói font chưa có tệp phù hợp để xem trên web.")
