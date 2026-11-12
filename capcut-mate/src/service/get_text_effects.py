"""CapCut International (app_id=359289) Text Effects & Subtitle Templates Service."""

from typing import Any, Dict, List, Optional

import config
from exceptions import CustomError, CustomException
from src.utils.capcut_catalog_index import (
    get_catalog_items_by_effect_type,
    normalize_search_text,
)
from src.utils.logger import logger

_TEXT_EFFECT_DATA: List[Dict[str, Any]] = []
_TEXT_EFFECT_BY_NAME: Dict[str, Dict[str, Any]] = {}
_TEXT_EFFECT_BY_NORM: Dict[str, Dict[str, Any]] = {}
_TEXT_EFFECT_BY_ID: Dict[str, Dict[str, Any]] = {}


def _load_capcut_text_effects() -> None:
    global _TEXT_EFFECT_DATA, _TEXT_EFFECT_BY_NAME, _TEXT_EFFECT_BY_NORM, _TEXT_EFFECT_BY_ID
    _TEXT_EFFECT_DATA = []
    _TEXT_EFFECT_BY_NAME = {}
    _TEXT_EFFECT_BY_NORM = {}
    _TEXT_EFFECT_BY_ID = {}

    seen_ids: set[str] = set()
    # effect_type=1: CapCut Word Art / Text Effects; effect_type=48: CapCut Subtitle Templates
    for et in (1, 48):
        for item in get_catalog_items_by_effect_type(et):
            rid = str(item.get("resource_id") or item.get("effect_id") or "").strip()
            title = str(item.get("title") or "").strip()
            if not rid or rid in seen_ids or not title:
                continue
            seen_ids.add(rid)
            is_vip = bool(item.get("is_pro", False))
            cover_url = str(item.get("cover_url") or "")
            video_preview = str(item.get("video_preview_url") or "")
            if video_preview == cover_url:
                video_preview = ""
            entry = {
                "id": rid,
                "effect_id": str(item.get("effect_id") or rid),
                "resource_id": rid,
                "title": title,
                "effect_type": et,
                "is_vip": is_vip,
                "is_pro": is_vip,
                "is_free": not is_vip,
                "commercial_status": "pro" if is_vip else "free",
                "app_id": 359289,
                "app_target": "capcut",
                "app_version": getattr(config, "CAPCUT_APP_VERSION", "9.7.1"),
                "cover_url": cover_url,
                "video_preview_url": video_preview,
            }
            _TEXT_EFFECT_DATA.append(entry)
            _TEXT_EFFECT_BY_ID[rid] = entry
            _TEXT_EFFECT_BY_NAME.setdefault(title, entry)
            norm = normalize_search_text(title)
            if norm:
                _TEXT_EFFECT_BY_NORM.setdefault(norm, entry)

    logger.info(f"Loaded {len(_TEXT_EFFECT_DATA)} CapCut International text effects into memory")


_load_capcut_text_effects()
TEXT_EFFECT_MAP = _TEXT_EFFECT_BY_NAME


def resolve_text_effect(effect_identifier: str) -> Optional[Dict[str, Any]]:
    """Resolve CapCut International text effect by resource_id or title."""
    ident = str(effect_identifier or "").strip()
    if not ident:
        return None
    if not _TEXT_EFFECT_DATA:
        _load_capcut_text_effects()

    hit = (
        _TEXT_EFFECT_BY_ID.get(ident)
        or _TEXT_EFFECT_BY_NAME.get(ident)
        or _TEXT_EFFECT_BY_NORM.get(normalize_search_text(ident))
    )
    if hit is not None:
        return {"resource_id": hit["resource_id"], "effect_id": hit["effect_id"]}

    if ident.isdigit():
        return {"resource_id": ident, "effect_id": ident}

    logger.warning(f"CapCut text effect not found: {ident}")
    return None


def get_text_effects(mode: int = 0) -> List[Dict[str, Any]]:
    """Return CapCut International text effects filtered by mode (0=all, 1=Pro, 2=Free)."""
    if mode not in (0, 1, 2):
        raise CustomException(CustomError.TEXT_EFFECT_GET_FAILED)

    if not _TEXT_EFFECT_DATA:
        _load_capcut_text_effects()

    if mode == 0:
        return list(_TEXT_EFFECT_DATA)
    if mode == 1:
        return [e for e in _TEXT_EFFECT_DATA if e["is_vip"]]
    return [e for e in _TEXT_EFFECT_DATA if not e["is_vip"]]
