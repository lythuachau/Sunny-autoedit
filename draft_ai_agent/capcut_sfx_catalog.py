from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .audio_analysis import detect_audible_onset_us
from .schemas import CapCutSfxCatalogScanResponse
from .utils import median, normalize_text, replace_file_atomic


SFX_TAGS = ("hieu ung am thanh", "sound effect")
MAX_SFX_DURATION_US = 5_000_000
SFX_CATEGORY_PATTERNS = {
    "whoosh": (
        "whoosh",
        "swoosh",
        "swish",
        "sweep",
        "transition",
        "fly by",
        "vuot",
        "luot",
        "嗖",
        "呼啸",
        "划过",
    ),
    "pop": (
        "pop",
        "bubble",
        "blob",
        "click",
        "tap",
        "bong bong",
        "nhap",
        "点击",
        "气泡",
        "弹出",
    ),
    "ding": (
        "ding",
        "bell",
        "chime",
        "notification",
        "xylophone",
        "correct",
        "chuong",
        "thong bao",
        "铃",
        "提示",
        "正确",
    ),
    "impact": (
        "impact",
        "punch",
        "hit",
        "boom",
        "slam",
        "kick",
        "explosion",
        "drum hit",
        "cinematic hit",
        "va cham",
        "dam",
        "no",
        "撞",
        "重击",
        "打击",
        "拳",
        "爆炸",
    ),
    "laugh": (
        "laugh",
        "giggle",
        "laughter",
        "cuoi",
        "笑",
        "哈哈",
    ),
    "awkward_pause": (
        "awkward",
        "cricket",
        "silence",
        "crow",
        "raven",
        "im lang",
        "尴尬",
        "乌鸦",
        "蟋蟀",
    ),
    "eating": (
        "eat",
        "munch",
        "bite",
        "chew",
        "slurp",
        "food",
        "an uong",
        "nhai",
        "咀嚼",
        "吃",
        "喝",
    ),
    "cash": (
        "cash",
        "money",
        "coin",
        "register",
        "payment",
        "tien",
        "dong xu",
        "金币",
        "硬币",
        "钱",
        "收银",
    ),
    "cartoon": (
        "cartoon",
        "comedy",
        "comical",
        "funny",
        "boing",
        "spring",
        "magic",
        "surprise",
        "wow",
        "whistle",
        "cute",
        "vui nhon",
        "hai huoc",
        "卡通",
        "搞笑",
        "滑稽",
        "魔法",
        "惊讶",
    ),
}


class CapCutSfxCatalogScanner:
    def __init__(self, cache_root: str | Path):
        self.cache_root = Path(cache_root).expanduser().resolve()

    def scan(
        self,
        dataset_path: str | Path,
        output_path: str | Path,
    ) -> CapCutSfxCatalogScanResponse:
        dataset = Path(dataset_path).expanduser().resolve()
        output = Path(output_path).expanduser().resolve()
        warnings: list[str] = []
        known_categories, known_counts = self._read_known_sfx(dataset, warnings)
        downloads = self._read_download_index(warnings)
        pages = self._read_collection_pages(warnings)

        sound_page_urls = {
            url
            for url, songs in pages
            if any(str(song.get("id", "")) in known_categories for song in songs)
        }
        discovered: dict[str, dict[str, Any]] = {}
        for url, songs in pages:
            for song in songs:
                effect_id = str(song.get("id", "")).strip()
                if not effect_id:
                    continue
                normalized_tag = normalize_text(song.get("tag", ""))
                is_sfx = (
                    effect_id in known_categories
                    or url in sound_page_urls
                    or any(tag in normalized_tag for tag in SFX_TAGS)
                )
                if not is_sfx:
                    continue
                current = discovered.get(effect_id)
                if current is None or int(song.get("update_time", 0) or 0) >= int(
                    current.get("update_time", 0) or 0
                ):
                    discovered[effect_id] = song

        local_assets: dict[str, dict[str, Any]] = {}
        for effect_id, song in discovered.items():
            download = downloads.get(hashlib.md5(effect_id.encode("utf-8")).hexdigest())
            if not download:
                continue
            local_path = self.cache_root / "music" / str(download.get("path", ""))
            if not local_path.is_file():
                continue
            categories = known_categories.get(effect_id)
            category = (
                categories.most_common(1)[0][0]
                if categories
                else self._categorize(str(song.get("title", "")))
            )
            duration_us = max(
                int(float(song.get("duration", 0) or 0) * 1_000_000),
                50_000,
            )
            if duration_us > MAX_SFX_DURATION_US:
                continue
            asset = {
                "effect_id": effect_id,
                "title": str(song.get("title", "")).strip()
                or f"CapCut SFX {effect_id}",
                "author": str(song.get("author", "")).strip(),
                "duration_us": duration_us,
                "path": str(local_path.resolve()),
                "category": category,
                "tag": str(song.get("tag", "")).strip(),
                "paid_type": str(song.get("paid_type", "")).strip(),
                "preview_url": str(song.get("preview_url", "")).strip(),
                "learned_count": int(known_counts.get(effect_id, 0)),
                "source": "capcut_cache",
            }
            audible_onset_us = detect_audible_onset_us(
                str(local_path),
                duration_us,
            )
            if audible_onset_us is not None:
                asset["audible_onset_us"] = audible_onset_us
            physical_key = str(local_path.resolve()).replace("\\", "/").casefold()
            existing = local_assets.get(physical_key)
            if existing is None or self._asset_priority(asset) > self._asset_priority(
                existing
            ):
                local_assets[physical_key] = asset

        assets = sorted(
            local_assets.values(),
            key=lambda value: (
                str(value["category"]),
                -int(value["learned_count"]),
                normalize_text(value["title"]),
                str(value["effect_id"]),
            ),
        )
        category_counts = dict(
            sorted(Counter(str(asset["category"]) for asset in assets).items())
        )
        artifact = {
            "schema_version": 1,
            "created_at": datetime.now(UTC).isoformat(),
            "cache_root": str(self.cache_root),
            "dataset_path": str(dataset),
            "discovered_assets": len(discovered),
            "local_assets": len(assets),
            "category_counts": category_counts,
            "assets": assets,
            "warnings": warnings,
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_suffix(output.suffix + ".tmp")
        temporary.write_text(
            json.dumps(artifact, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        replace_file_atomic(temporary, output)
        return CapCutSfxCatalogScanResponse(
            output_path=str(output),
            discovered_assets=len(discovered),
            local_assets=len(assets),
            category_counts=category_counts,
            warnings=warnings,
        )

    @staticmethod
    def load(path: str | Path) -> dict[str, Any]:
        catalog_path = Path(path).expanduser().resolve()
        if not catalog_path.is_file():
            raise FileNotFoundError(f"CapCut SFX catalog not found: {catalog_path}")
        value = json.loads(catalog_path.read_text(encoding="utf-8"))
        if not isinstance(value.get("assets"), list):
            raise ValueError(f"Invalid CapCut SFX catalog: {catalog_path}")
        return value

    def _read_download_index(
        self,
        warnings: list[str],
    ) -> dict[str, dict[str, Any]]:
        path = self.cache_root / "music" / "downLoadcfg"
        if not path.is_file():
            warnings.append(f"Không tìm thấy chỉ mục tải xuống CapCut: {path}")
            return {}
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            warnings.append(f"Không đọc được chỉ mục tải xuống CapCut: {exc}")
            return {}
        return {
            str(item["hex"]): item
            for item in value.get("list", [])
            if isinstance(item, dict) and item.get("hex") and item.get("path")
        }

    def _read_collection_pages(
        self,
        warnings: list[str],
    ) -> list[tuple[str, list[dict[str, Any]]]]:
        database_root = self.cache_root / "ressdk_db"
        if not database_root.is_dir():
            warnings.append(f"Không tìm thấy metadata cache CapCut: {database_root}")
            return []
        pages: list[tuple[str, list[dict[str, Any]]]] = []
        for database in database_root.rglob("rp.db"):
            try:
                connection = sqlite3.connect(
                    f"file:{database.as_posix()}?mode=ro",
                    uri=True,
                )
                rows = connection.execute(
                    "SELECT url, response_body FROM http_cache "
                    "WHERE url LIKE '/lv/v1/get_collection_songs_%'"
                ).fetchall()
                connection.close()
            except sqlite3.Error as exc:
                warnings.append(f"Bỏ qua metadata DB {database.name}: {exc}")
                continue
            for url, response_body in rows:
                try:
                    value = json.loads(response_body)
                except (TypeError, json.JSONDecodeError):
                    continue
                songs = (value.get("data") or {}).get("songs")
                if not isinstance(songs, list):
                    continue
                pages.append(
                    (
                        str(url),
                        [song for song in songs if isinstance(song, dict)],
                    )
                )
        return pages

    @staticmethod
    def _read_known_sfx(
        dataset_path: Path,
        warnings: list[str],
    ) -> tuple[dict[str, Counter[str]], Counter[str]]:
        categories: dict[str, Counter[str]] = defaultdict(Counter)
        counts: Counter[str] = Counter()
        if not dataset_path.is_file():
            warnings.append(f"Không tìm thấy dataset để đối chiếu SFX: {dataset_path}")
            return categories, counts
        try:
            lines = dataset_path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            warnings.append(f"Không đọc được dataset SFX: {exc}")
            return categories, counts
        for line in lines:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            templates = ((record.get("templates") or {}).get("sfx") or {}).values()
            for template in templates:
                audio = (template or {}).get("audio_material") or {}
                if audio.get("type") != "sound":
                    continue
                effect_id = str(
                    audio.get("effect_id")
                    or audio.get("resource_id")
                    or audio.get("music_id")
                    or ""
                ).strip()
                if not effect_id:
                    continue
                category = str((template or {}).get("category", "other"))
                categories[effect_id][category] += 1
                counts[effect_id] += 1
        return categories, counts

    @staticmethod
    def _categorize(title: str) -> str:
        normalized = normalize_text(title)
        raw = title.casefold()
        for category, patterns in SFX_CATEGORY_PATTERNS.items():
            if any(pattern in normalized or pattern in raw for pattern in patterns):
                return category
        return "other"

    @staticmethod
    def _asset_priority(asset: dict[str, Any]) -> tuple[int, int, int]:
        return (
            int(asset.get("learned_count", 0) or 0),
            int(str(asset.get("category", "other")) != "other"),
            -int(asset.get("duration_us", 0) or 0),
        )


def combined_sfx_library(profile: dict[str, Any]) -> dict[str, Any]:
    return {
        **profile.get("sfx_library", {}),
        **profile.get("capcut_sfx_catalog", {}),
        **profile.get("custom_sfx_library", {}),
    }


def build_catalog_profile(
    assets: list[dict[str, Any]],
    learned_library: dict[str, Any],
) -> dict[str, Any]:
    existing_ids = {
        value
        for item in learned_library.values()
        for value in _item_asset_ids(item)
        if value
    }
    volumes: dict[str, list[float]] = defaultdict(list)
    global_volumes: list[float] = []
    for item in learned_library.values():
        category = str(item.get("category", "other"))
        volume = float(item.get("volume", 0.5) or 0.5)
        volumes[category].append(volume)
        global_volumes.append(volume)
    default_volume = median(global_volumes, 0.5)

    catalog: dict[str, Any] = {}
    category_limits: Counter[str] = Counter()
    for asset in assets:
        effect_id = str(asset.get("effect_id", "")).strip()
        path = str(asset.get("path", "")).strip()
        if int(asset.get("duration_us", 0) or 0) > MAX_SFX_DURATION_US:
            continue
        identifiers = {
            f"effect:{effect_id}" if effect_id else "",
            f"path:{path.replace(chr(92), '/').casefold()}" if path else "",
        }
        if identifiers & existing_ids:
            continue
        category = str(asset.get("category", "other"))
        audible_onset_us = asset.get("audible_onset_us")
        if audible_onset_us is None:
            audible_onset_us = detect_audible_onset_us(
                path,
                int(asset.get("duration_us", 0) or 0) or None,
            )
        if category_limits[category] >= 48:
            continue
        key = f"capcut_sfx:{effect_id}:{category}"
        catalog[key] = {
            "count": 1,
            "duration_us": max(int(asset.get("duration_us", 500_000)), 50_000),
            "volume": median(volumes.get(category, []), default_volume),
            "category": category,
            "catalog_asset": asset,
        }
        if audible_onset_us is not None:
            catalog[key]["audible_onset_us"] = max(
                int(audible_onset_us or 0),
                0,
            )
        category_limits[category] += 1
    return catalog


def instantiate_catalog_bundle(
    profile: dict[str, Any],
    catalog_item: dict[str, Any],
) -> dict[str, Any]:
    learned_library = profile.get("sfx_library", {})
    base_item = next(
        (
            item
            for item in learned_library.values()
            if (item.get("template", {}).get("audio_material", {}).get("type"))
            == "sound"
        ),
        next(iter(learned_library.values()), {}),
    )
    bundle = deepcopy(base_item.get("template", {}))
    asset = catalog_item.get("catalog_asset", {})
    if not bundle or not asset:
        return {}
    audio = bundle.setdefault("audio_material", {})
    effect_id = str(asset.get("effect_id", "")).strip()
    duration_us = max(int(asset.get("duration_us", 500_000)), 50_000)
    is_custom = asset.get("source") == "custom_sfx"
    audio.update(
        {
            "type": "extract_music" if is_custom else "sound",
            "name": str(asset.get("title", "")).strip(),
            "duration": duration_us,
            "path": str(asset.get("path", "")).strip(),
            "category_name": (
                "local" if is_custom else str(asset.get("tag", "")).strip()
            ),
            "music_id": "",
            "effect_id": "" if is_custom else effect_id,
            "resource_id": "",
            "category_id": "",
            "request_id": "",
            "query": "",
            "search_id": "",
            "check_flag": 1,
        }
    )
    if is_custom:
        audio["app_id"] = 0
    segment = bundle.setdefault("segment_template", {})
    segment["source_timerange"] = {"start": 0, "duration": duration_us}
    for reference in bundle.get("referenced_materials", []):
        if reference.get("category") != "beats":
            continue
        ai_beats = (reference.get("material") or {}).get("ai_beats")
        if isinstance(ai_beats, dict):
            ai_beats.update(
                {
                    "beats_url": "",
                    "beats_path": "",
                    "melody_url": "",
                    "melody_percents": [0.0],
                    "beat_speed_infos": [],
                }
            )
    bundle["category"] = str(asset.get("category", "other"))
    return bundle


def _item_asset_ids(item: dict[str, Any]) -> set[str]:
    material = item.get("template", {}).get("audio_material", {})
    values = set()
    for key, prefix in (
        ("effect_id", "effect"),
        ("resource_id", "resource"),
        ("music_id", "music"),
    ):
        value = str(material.get(key, "")).strip()
        if value:
            values.add(f"{prefix}:{value}")
            values.add(f"effect:{value}")
    path = str(material.get("path", "")).strip()
    if path:
        values.add(f"path:{path.replace(chr(92), '/').casefold()}")
    return values
