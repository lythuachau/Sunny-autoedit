from __future__ import annotations

import hashlib
import importlib
import json
import os
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from PIL import Image

from .material_previews import (
    MAX_COVER_BYTES,
    CoverPreviewError,
    cached_motion_info,
    decode_cover,
    load_motion_cover,
    motion_info_path,
    motion_source_path,
)


@dataclass(frozen=True)
class CatalogItem:
    resource_id: str
    title: str
    panel: str
    commercial_status: str
    cover_url: str
    preview_url: str
    listed: bool = True


def with_selected_items(
    items: tuple[CatalogItem, ...], selected: set[str]
) -> list[CatalogItem]:
    known = {item.resource_id for item in items}
    missing = [
        CatalogItem(
            resource_id=resource_id,
            title="Mục đã chọn không còn trong catalog",
            panel="",
            commercial_status="unknown",
            cover_url="",
            preview_url="",
            listed=False,
        )
        for resource_id in sorted(selected - known - {""})
    ]
    return [*missing, *items]


CATALOG_PATH = Path(
    os.environ.get(
        "SUNNY_MATERIAL_CATALOG",
        Path(__file__).resolve().parents[2]
        / "capcut-mate/re_artifacts/rp_db_catalog_dump.json",
    )
)


@lru_cache(maxsize=4)
def _load(path: str, modified: int, size: int) -> tuple[CatalogItem, ...]:
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    items = {}
    for panel, values in data.get("by_panel", {}).items():
        for item in values:
            resource_id = str(item.get("resource_id", ""))
            if item.get("app_target") != "capcut" or not resource_id.isdecimal():
                continue
            items[(panel, resource_id)] = CatalogItem(
                resource_id=resource_id,
                title=str(item.get("title") or resource_id),
                panel=panel,
                commercial_status=str(item.get("commercial_status") or "unknown"),
                cover_url=str(item.get("cover_url") or ""),
                preview_url=str(item.get("video_preview_url") or ""),
            )
    return tuple(items.values())


@lru_cache(maxsize=16)
def _fallback_catalog(panel: str) -> tuple[CatalogItem, ...]:
    try:
        from .draft import mate_library

        lib = mate_library()
        enum_map = {
            "transitions": getattr(lib, "TransitionType", ()),
            "filter": getattr(lib, "FilterType", ()),
            "filters": getattr(lib, "FilterType", ()),
            "effects": getattr(lib, "VideoSceneEffectType", ()),
            "effects2": getattr(lib, "VideoSceneEffectType", ()),
            "body_effects": getattr(lib, "VideoCharacterEffectType", ()),
        }
        values = (
            {
                "resource_id": str(getattr(entry.value, "resource_id", "") or ""),
                "name": str(getattr(entry.value, "name", "") or ""),
            }
            for entry in enum_map.get(panel, ())
        )
        if panel == "voice-change":
            voice = importlib.import_module(f"{lib.__name__}.voice_compound")
            values = voice.CAPCUT_VOICE_FILTERS.values()
        elif panel in {"video", "unknown"}:
            media = "video" if panel == "video" else "text"
            samples = json.loads(
                (Path(__file__).parent / "data" / f"{media}_animations.json").read_text(
                    encoding="utf-8"
                )
            )
            values = (item["native"] for item in samples["items"])
        items = {}
        for value in values:
            rid = str(value.get("resource_id") or "")
            if not rid.isdecimal():
                continue
            title = str(value.get("name") or rid)
            items[rid] = CatalogItem(
                resource_id=rid,
                title=title,
                panel=panel,
                commercial_status="free" if panel in enum_map else "unknown",
                cover_url="",
                preview_url="",
            )
        return tuple(items.values())
    except Exception:  # noqa: BLE001
        return ()


def catalog(panel: str) -> tuple[CatalogItem, ...]:
    if not CATALOG_PATH.is_file():
        return _fallback_catalog(panel)
    stat = CATALOG_PATH.stat()
    primary = [
        item
        for item in _load(str(CATALOG_PATH), stat.st_mtime_ns, stat.st_size)
        if item.panel == panel
    ]
    if panel in {"transitions", "filter", "filters", "effects", "effects2", "body_effects"}:
        seen = {item.resource_id for item in primary}
        for fb in _fallback_catalog(panel):
            if fb.resource_id not in seen:
                primary.append(fb)
                seen.add(fb.resource_id)
    return tuple(primary)


def cover_path(root: Path, item: CatalogItem) -> Path:
    digest = hashlib.sha256(item.cover_url.encode()).hexdigest()
    return root / "material_covers" / f"{digest}.png"


def cache_covers(root: Path, items: list[CatalogItem]) -> dict:
    results = {"saved": 0, "failed": 0, "animated": 0, "issues": []}
    for item in items[:12]:
        destination = cover_path(root, item)
        if destination.is_file() and cached_motion_info(destination):
            try:
                frames, durations = load_motion_cover(destination)
                info = cached_motion_info(destination)
                if info.get("durations_ms") != durations:
                    info["durations_ms"] = durations
                    temporary_info = destination.with_suffix(f".{uuid4().hex}.json.tmp")
                    try:
                        temporary_info.write_text(json.dumps(info), encoding="utf-8")
                        temporary_info.replace(motion_info_path(destination))
                    finally:
                        temporary_info.unlink(missing_ok=True)
                results["saved"] += 1
                results["animated"] += len(frames) > 1
                continue
            except (OSError, ValueError, EOFError, Image.DecompressionBombError):
                pass
        try:
            try:
                parsed = urlsplit(item.cover_url)
                valid_url = (
                    parsed.scheme == "https"
                    and parsed.hostname == "p16-heycan-image-sign-sg.ibyteimg.com"
                    and parsed.username is None
                    and parsed.password is None
                    and parsed.port in {None, 443}
                )
            except ValueError:
                valid_url = False
            if not valid_url:
                raise CoverPreviewError("Đường dẫn ảnh catalog chưa được hỗ trợ")
            with requests.Session() as session:
                session.trust_env = False
                with session.get(
                    item.cover_url, timeout=(5, 10), stream=True, allow_redirects=False
                ) as response:
                    if response.is_redirect:
                        raise CoverPreviewError(
                            "Ảnh catalog đã chuyển địa chỉ; cần cập nhật"
                        )
                    response.raise_for_status()
                    data = bytearray()
                    for chunk in response.iter_content(65536):
                        data.extend(chunk)
                        if len(data) > MAX_COVER_BYTES:
                            raise CoverPreviewError("Ảnh vượt giới hạn 6 MB")
            with Image.open(BytesIO(data)) as image:
                frames, durations = decode_cover(image, (240, 160))
                destination.parent.mkdir(parents=True, exist_ok=True)
                temporary = destination.with_suffix(f".{uuid4().hex}.tmp")
                source_tmp = motion_source_path(temporary)
                info_tmp = motion_info_path(temporary)
                try:
                    frames[0].save(temporary, format="PNG")
                    source_tmp.write_bytes(data)
                    info_tmp.write_text(
                        json.dumps(
                            {
                                "schema_version": 1,
                                "sha256": hashlib.sha256(data).hexdigest(),
                                "frame_count": len(frames),
                                "durations_ms": durations,
                                "format": image.format,
                            }
                        ),
                        encoding="utf-8",
                    )
                    source_tmp.replace(motion_source_path(destination))
                    temporary.replace(destination)
                    info_tmp.replace(motion_info_path(destination))
                finally:
                    temporary.unlink(missing_ok=True)
                    source_tmp.unlink(missing_ok=True)
                    info_tmp.unlink(missing_ok=True)
            results["saved"] += 1
            results["animated"] += len(frames) > 1
        except (
            requests.RequestException,
            OSError,
            ValueError,
            EOFError,
            Image.DecompressionBombError,
        ) as error:
            results["failed"] += 1
            results["issues"].append(
                {
                    "resource_id": item.resource_id,
                    "message": str(error)
                    if isinstance(error, CoverPreviewError)
                    else "Lỗi kết nối khi tải ảnh; thử lại sau"
                    if isinstance(error, requests.RequestException)
                    else "Chưa đọc hoặc lưu được ảnh; kiểm tra cache rồi tải lại",
                }
            )
    return results
