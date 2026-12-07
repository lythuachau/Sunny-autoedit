from __future__ import annotations

import io
import os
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


_LOCAL_FONT_INDEX_LOCK = threading.Lock()
_LOCAL_FONT_INDEX: dict[str, dict[str, Path]] = {}


def _norm_font_stem(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(name or "").casefold())


def _fallback_local_font(cache: Path | None, meta) -> Path | None:
    raw_name = str(getattr(meta, "name", "") or "").strip()
    if not raw_name:
        return None
    target = _norm_font_stem(raw_name)
    if not target:
        return None
    cache_key = str(cache.resolve()) if cache is not None else ""
    with _LOCAL_FONT_INDEX_LOCK:
        index = _LOCAL_FONT_INDEX.get(cache_key)
        if index is None:
            index = {}
            roots: list[Path] = []
            if cache is not None:
                c_res = cache.resolve()
                ai_res = c_res.parent / "AITextTemplate" / "Resource"
                if ai_res.is_dir():
                    roots.append(ai_res)
                if c_res.is_dir():
                    roots.append(c_res)
            local_app = os.environ.get("LOCALAPPDATA", "")
            if local_app:
                user_fonts = Path(local_app) / "Microsoft" / "Windows" / "Fonts"
                if user_fonts.is_dir():
                    roots.append(user_fonts)
            win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
            if win_fonts.is_dir():
                roots.append(win_fonts)
            for root_dir in roots:
                try:
                    for dirpath, dirnames, filenames in os.walk(root_dir):
                        dirnames[:] = [d for d in dirnames if d != "__MACOSX"]
                        for fn in filenames:
                            if fn.startswith("._"):
                                continue
                            ext = os.path.splitext(fn)[1].lower()
                            if ext not in {".ttf", ".otf", ".woff", ".woff2"}:
                                continue
                            stem_norm = _norm_font_stem(os.path.splitext(fn)[0])
                            if stem_norm and stem_norm not in index:
                                full = Path(dirpath) / fn
                                try:
                                    if full.is_file() and full.stat().st_size <= 16 * 1024**2:
                                        index[stem_norm] = full
                                except OSError:
                                    continue
                except OSError:
                    continue
            _LOCAL_FONT_INDEX[cache_key] = index
    hit = index.get(target)
    if hit and hit.is_file():
        return hit
    # Secondary match: strip trailing weight alias or match prefix if unique
    for k, p in index.items():
        if k == target or (len(target) >= 6 and k.startswith(target)):
            if p.is_file():
                return p
    return None


def cached_font(cache: Path | None, meta) -> Path:
    if (
        cache is not None
        and re.fullmatch(r"\d+", meta.resource_id)
        and re.fullmatch(r"[a-f0-9]{32}", meta.md5)
    ):
        root = cache.resolve()
        package = (root / meta.resource_id / meta.md5).resolve()
        if package.is_relative_to(root) and package.is_dir():
            for index, candidate in enumerate(package.rglob("*")):
                if index >= 256:
                    break
                if candidate.suffix.lower() not in {".ttf", ".otf", ".woff", ".woff2"} or candidate.name.startswith("._"):
                    continue
                resolved = candidate.resolve()
                if (
                    resolved.is_relative_to(package)
                    and resolved.is_file()
                    and resolved.stat().st_size <= 16 * 1024**2
                ):
                    return resolved
    fallback = _fallback_local_font(cache, meta)
    if fallback is not None:
        return fallback
    raise ValueError("Font chưa được tải trên máy chủ; preview dùng font thay thế.")
