"""Built-in 8-step editing skills for Sunny Editor Studio."""

from __future__ import annotations

from typing import Any, Callable

from . import adaptive_color_skin, animation_pack, auto_sfx, text_effect_pack

BuiltinEntry = tuple[dict[str, Any], Callable[[dict[str, Any], dict[str, Any] | None], dict[str, Any]]]

BUILTIN_SKILLS: dict[str, BuiltinEntry] = {
    "auto_sfx": (auto_sfx.MANIFEST, auto_sfx.run_skill),
    "text_effect_pack": (text_effect_pack.MANIFEST, text_effect_pack.run_skill),
    "animation_pack": (animation_pack.MANIFEST, animation_pack.run_skill),
    "adaptive_color_skin": (adaptive_color_skin.MANIFEST, adaptive_color_skin.run_skill),
}

__all__ = [
    "BUILTIN_SKILLS",
    "adaptive_color_skin",
    "animation_pack",
    "auto_sfx",
    "text_effect_pack",
]
