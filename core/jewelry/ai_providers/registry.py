"""Provider registry & health aggregator for Multi-Model AI."""

from __future__ import annotations

from typing import Any

from .base import SUPPORTED_PROVIDERS, AIProvider
from .claude import ClaudeProvider
from .codex_cli import CodexCLIProvider
from .gemini import GeminiProvider
from .openai_api import OpenAIProvider


def _setting_attr(settings: Any, attr: str, default: str = "") -> str:
    if settings is None:
        return default
    if isinstance(settings, dict):
        return str(settings.get(attr, default) or default)
    return str(getattr(settings, attr, default) or default)


def get_provider(
    name: str,
    settings: Any = None,
    *,
    openai_cached_models: list[str] | None = None,
) -> AIProvider:
    key = str(name or "").strip().lower()
    if key == "codex":
        model = _setting_attr(settings, "codex_model") or (
            _setting_attr(settings, "model")
            if _setting_attr(settings, "provider") == "codex"
            else ""
        )
        effort = _setting_attr(settings, "codex_reasoning_effort") or _setting_attr(
            settings, "reasoning_effort"
        )
        return CodexCLIProvider(active_model=model, reasoning_effort=effort)
    if key == "claude":
        model = _setting_attr(settings, "claude_model") or (
            _setting_attr(settings, "model")
            if _setting_attr(settings, "provider") == "claude"
            else ""
        )
        return ClaudeProvider(active_model=model)
    if key == "gemini":
        model = _setting_attr(settings, "gemini_model") or (
            _setting_attr(settings, "model")
            if _setting_attr(settings, "provider") == "gemini"
            else ""
        )
        return GeminiProvider(active_model=model)
    if key == "openai":
        model = _setting_attr(settings, "api_model") or (
            _setting_attr(settings, "model")
            if _setting_attr(settings, "provider") == "openai"
            else ""
        )
        return OpenAIProvider(
            active_model=model, cached_models=openai_cached_models
        )
    raise ValueError(
        f"Nhà cung cấp AI {name!r} chưa được hỗ trợ; chọn trong: {', '.join(SUPPORTED_PROVIDERS)}."
    )


def all_provider_statuses(
    settings: Any = None,
    *,
    active_check: bool = False,
    openai_cached_models: list[str] | None = None,
) -> dict[str, dict[str, Any]]:
    statuses: dict[str, dict[str, Any]] = {}
    for pname in SUPPORTED_PROVIDERS:
        prov = get_provider(
            pname, settings, openai_cached_models=openai_cached_models
        )
        statuses[pname] = prov.health(active_check=active_check).model_dump()
    return statuses
