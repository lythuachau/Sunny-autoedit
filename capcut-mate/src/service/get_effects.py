"""CapCut International (app_id=359289) Video Effects Library Service."""

from typing import Any, Dict, List

import config
from exceptions import CustomError, CustomException
from src.pyJianYingDraft.metadata.video_scene_effect import VideoSceneEffectType
from src.utils.capcut_catalog_index import get_catalog_item
from src.utils.logger import logger


def get_effects(mode: int = 0) -> List[Dict[str, Any]]:
    """Return CapCut International video scene effects (0=all, 1=Pro, 2=Free)."""
    if mode not in (0, 1, 2):
        logger.error(f"Invalid mode: {mode}")
        raise CustomException(CustomError.EFFECT_GET_FAILED)

    try:
        return _get_effects_by_mode(mode=mode)
    except CustomException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in get_effects: {e}")
        raise CustomException(CustomError.EFFECT_GET_FAILED)


def _get_effects_by_mode(mode: int) -> List[Dict[str, Any]]:
    app_ver = getattr(config, "CAPCUT_APP_VERSION", "9.7.1")
    all_effects: List[Dict[str, Any]] = []
    for effect_type in VideoSceneEffectType:
        meta = effect_type.value
        cat_item = get_catalog_item(meta.resource_id) or {}
        cover_url = str(cat_item.get("cover_url") or "")
        video_preview = str(cat_item.get("video_preview_url") or "")
        if video_preview == cover_url:
            video_preview = ""
        is_vip = bool(meta.is_vip)
        param_defs = [
            {
                "name": p.name,
                "default_value": p.default_value,
                "min_value": p.min_value,
                "max_value": p.max_value,
            }
            for p in meta.params
        ]
        all_effects.append(
            {
                "name": meta.name,
                "is_vip": is_vip,
                "is_pro": is_vip,
                "is_free": not is_vip,
                "commercial_status": "pro" if is_vip else "free",
                "resource_id": meta.resource_id,
                "effect_id": meta.effect_id,
                "effect_type": int(cat_item.get("effect_type", 7)),
                "app_id": 359289,
                "app_target": "capcut",
                "app_version": app_ver,
                "icon_url": cover_url,
                "cover_url": cover_url,
                "video_preview_url": video_preview,
                "has_params": len(param_defs) > 0,
                "params": param_defs,
            }
        )

    if mode == 1:
        return [e for e in all_effects if e["is_vip"]]
    if mode == 2:
        return [e for e in all_effects if not e["is_vip"]]
    return all_effects
