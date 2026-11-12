"""In-memory O(1) index over CapCut International (app_id=359289) rp.db catalog dump."""

from __future__ import annotations

from functools import lru_cache
import json
import os
from typing import Any, Dict, List, Optional, Tuple
import unicodedata

import config


def normalize_search_text(text: str) -> str:
    """Fold Unicode diacritics and case for fast Vietnamese/English search."""
    s = unicodedata.normalize("NFC", str(text or "").strip()).casefold()
    s_fold = s.replace("đ", "d")
    s_ascii = "".join(ch for ch in unicodedata.normalize("NFKD", s_fold) if not unicodedata.combining(ch))
    return s_ascii


@lru_cache(maxsize=1)
def _load_capcut_catalog_tables() -> Tuple[Dict[str, Dict[str, Any]], Dict[int, List[Dict[str, Any]]]]:
    dump_path = os.path.join(config.PROJECT_ROOT, "re_artifacts", "rp_db_catalog_dump.json")
    by_rid: Dict[str, Dict[str, Any]] = {}
    by_et: Dict[int, List[Dict[str, Any]]] = {}
    if not os.path.isfile(dump_path):
        return by_rid, by_et
    try:
        with open(dump_path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
    except Exception:
        return by_rid, by_et

    seen_per_et: Dict[int, set[str]] = {}
    for panel, items in (payload.get("by_panel") or {}).items():
        if not isinstance(items, list):
            continue
        for raw in items:
            if not isinstance(raw, dict):
                continue
            if int(raw.get("app_id", 359289)) != 359289:
                continue
            rid = str(raw.get("resource_id") or raw.get("effect_id") or "").strip()
            if not rid:
                continue
            item = dict(raw)
            item.setdefault("panel", panel)
            by_rid.setdefault(rid, item)
            et = item.get("effect_type")
            if et is not None:
                et_int = int(et)
                bucket_seen = seen_per_et.setdefault(et_int, set())
                if rid not in bucket_seen:
                    bucket_seen.add(rid)
                    by_et.setdefault(et_int, []).append(item)
    return by_rid, by_et


def get_catalog_item(resource_id: str) -> Optional[Dict[str, Any]]:
    """Lookup CapCut International catalog metadata by resource_id."""
    by_rid, _ = _load_capcut_catalog_tables()
    return by_rid.get(str(resource_id or "").strip())


def get_catalog_items_by_effect_type(effect_type: int) -> List[Dict[str, Any]]:
    """Return all CapCut International items matching effect_type."""
    _, by_et = _load_capcut_catalog_tables()
    return list(by_et.get(int(effect_type), ()))


def get_capcut_stickers_list() -> List[Dict[str, Any]]:
    """Return all CapCut International stickers (effect_type=2) from the indexed rp.db catalog."""
    return get_catalog_items_by_effect_type(2)
