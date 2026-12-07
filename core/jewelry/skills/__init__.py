"""Open Skill Registry package for Sunny Editor Studio."""

from __future__ import annotations

from .http_handler import handle_skills
from .models import (
    ALLOWED_HOOKS,
    HookName,
    SkillManifest,
    SkillRegisterRequest,
    SkillRunRequest,
    SkillToggleRequest,
    SkillUnregisterRequest,
)
from .registry import (
    SkillDisabledError,
    SkillNotFoundError,
    SkillRegistry,
    SkillRegistryError,
    SkillValidationError,
)

__all__ = [
    "ALLOWED_HOOKS",
    "HookName",
    "SkillDisabledError",
    "SkillManifest",
    "SkillNotFoundError",
    "SkillRegisterRequest",
    "SkillRegistry",
    "SkillRegistryError",
    "SkillRunRequest",
    "SkillToggleRequest",
    "SkillUnregisterRequest",
    "SkillValidationError",
    "handle_skills",
]
