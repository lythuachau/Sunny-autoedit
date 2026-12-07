"""Pydantic models & contracts for the Sunny Editor Studio Open Skill Registry."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ALLOWED_HOOKS: tuple[str, ...] = (
    "audio_prep",
    "plan_shots",
    "apply_draft",
    "workbench_action",
)
HookName = Literal["audio_prep", "plan_shots", "apply_draft", "workbench_action"]


class SkillManifest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,119}$")
    name: str = Field(min_length=1, max_length=200)
    version: str = Field(default="1.0.0", min_length=1, max_length=40)
    description: str = Field(default="", max_length=1000)
    hooks: list[str] = Field(min_length=1, max_length=8)
    entrypoint: str = Field(min_length=1, max_length=300)
    requires_ai: bool = False
    params_schema: dict[str, Any] = Field(
        default_factory=lambda: {"type": "object", "properties": {}}
    )
    enabled: bool = True
    builtin: bool = False
    source_path: str = ""

    @field_validator("hooks")
    @classmethod
    def _validate_hooks(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        allowed = set(ALLOWED_HOOKS)
        for item in values:
            hook = str(item or "").strip()
            if hook not in allowed:
                raise ValueError(
                    f"Hook {hook!r} không hợp lệ; chỉ hỗ trợ: {', '.join(ALLOWED_HOOKS)}"
                )
            if hook not in cleaned:
                cleaned.append(hook)
        if not cleaned:
            raise ValueError("Skill phải khai báo ít nhất 1 hook hợp lệ.")
        return cleaned


class SkillRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=1000)
    enable: bool = True


class SkillToggleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_id: str = Field(min_length=1, max_length=120)
    enabled: bool


class SkillUnregisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_id: str = Field(min_length=1, max_length=120)


class SkillRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_id: str = Field(min_length=1, max_length=120)
    hook: str = Field(min_length=1, max_length=64)
    draft_id: str = Field(default="", max_length=200)
    draft_key: str = Field(default="", max_length=200)
    draft: dict[str, Any] | None = None
    plan: dict[str, Any] | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    context: dict[str, Any] = Field(default_factory=dict)
