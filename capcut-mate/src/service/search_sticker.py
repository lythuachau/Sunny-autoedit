"""CapCut International (app_id=359289) Sticker Search Service."""

from typing import Any, Dict, List

from src.utils.capcut_catalog_index import (
    get_catalog_items_by_effect_type,
    normalize_search_text,
)
from src.utils.logger import logger


def search_sticker(keyword: str) -> List[Dict[str, Any]]:
    """Search CapCut International stickers (effect_type=2).

    Returns up to 50 exact/substring matches on title or resource_id, or [] when no sticker matches
    (never falls back to random stickers).
    """
    raw_kw = str(keyword or "").strip()
    logger.info(f"Searching CapCut International stickers with keyword: {raw_kw!r}")
    if not raw_kw:
        return []

    norm_kw = normalize_search_text(raw_kw)
    raw_lower = raw_kw.casefold()
    stickers = get_catalog_items_by_effect_type(2)

    matched: List[Dict[str, Any]] = []
    for item in stickers:
        rid = str(item.get("resource_id") or item.get("effect_id") or "").strip()
        title = str(item.get("title") or "").strip()
        if not rid or not title:
            continue
        title_lower = title.casefold()
        title_norm = normalize_search_text(title)
        if raw_kw == rid or raw_lower in title_lower or (norm_kw and norm_kw in title_norm):
            is_vip = bool(item.get("is_pro", False))
            matched.append(
                {
                    "title": title,
                    "sticker_id": rid,
                    "image_url": str(item.get("cover_url") or ""),
                    "app_id": int(item.get("app_id", 359289)),
                    "app_target": str(item.get("app_target") or "capcut"),
                    "is_vip": is_vip,
                    "commercial_status": "pro" if is_vip else "free",
                }
            )
            if len(matched) >= 50:
                break

    logger.info(f"Found {len(matched)} CapCut stickers matching keyword: {raw_kw!r}")
    return matched
