"""CapCut International (app_id=359289) Video/Image Animations Library Service."""

from typing import Any, Dict, List, Optional, Type

import config
from exceptions import CustomError, CustomException
from src.pyJianYingDraft.metadata import GroupAnimationType, IntroType, OutroType
from src.pyJianYingDraft.metadata.effect_meta import AnimationMeta, EffectEnum
from src.utils.capcut_catalog_index import get_catalog_item
from src.utils.logger import logger

_CATEGORY_MAP = {
    "in": ("video_in", "Video Intro"),
    "out": ("video_out", "Video Outro"),
    "loop": ("video_group", "Combo"),
}

_ANIMATION_ENUM_MAP = {
    "in": IntroType,
    "out": OutroType,
    "loop": GroupAnimationType,
}


def get_image_animations(mode: int = 0, type: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return CapCut International video/image animations (mode: 0=all, 1=Pro, 2=Free; type: in/out/loop)."""
    try:
        if type is not None and type not in _ANIMATION_ENUM_MAP:
            raise CustomException(CustomError.IMAGE_ANIMATION_GET_FAILED)
        if mode not in (0, 1, 2):
            raise CustomException(CustomError.IMAGE_ANIMATION_GET_FAILED)

        types_to_load = [type] if type else list(_ANIMATION_ENUM_MAP.keys())
        effects: List[Dict[str, Any]] = []
        for anim_type in types_to_load:
            items = _load_animations_from_enum(_ANIMATION_ENUM_MAP[anim_type], anim_type)
            if mode == 1:
                items = [x for x in items if x["is_vip"]]
            elif mode == 2:
                items = [x for x in items if not x["is_vip"]]
            effects.extend(items)
        return effects
    except CustomException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in get_image_animations: {e}")
        raise CustomException(CustomError.IMAGE_ANIMATION_GET_FAILED)


def _load_animations_from_enum(enum_cls: Type[EffectEnum], anim_type: str) -> List[Dict[str, Any]]:
    category_id, category_name = _CATEGORY_MAP[anim_type]
    app_ver = getattr(config, "CAPCUT_APP_VERSION", "9.7.1")
    out: List[Dict[str, Any]] = []
    for member in enum_cls:
        meta: AnimationMeta = member.value
        cat_item = get_catalog_item(meta.resource_id) or {}
        cover_url = str(cat_item.get("cover_url") or "")
        video_preview = str(cat_item.get("video_preview_url") or "")
        if video_preview == cover_url:
            video_preview = ""
        is_vip = bool(meta.is_vip)
        out.append(
            {
                "resource_id": meta.resource_id,
                "type": anim_type,
                "category_id": category_id,
                "category_name": category_name,
                "duration": meta.duration,
                "id": meta.effect_id,
                "name": meta.title,
                "request_id": "",
                "start": 0,
                "icon_url": cover_url,
                "cover_url": cover_url,
                "video_preview_url": video_preview,
                "material_type": "video",
                "panel": "video",
                "path": "",
                "platform": "all",
                "effect_type": int(cat_item.get("effect_type", 13)),
                "is_vip": is_vip,
                "is_pro": is_vip,
                "is_free": not is_vip,
                "commercial_status": "pro" if is_vip else "free",
                "app_id": 359289,
                "app_target": "capcut",
                "app_version": app_ver,
            }
        )
    return out
