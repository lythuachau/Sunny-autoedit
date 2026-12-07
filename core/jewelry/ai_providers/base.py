"""Unified AIProvider interface and request/response schemas."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .redact import redact_secrets

ProviderName = Literal["codex", "claude", "gemini", "openai"]
ReasoningEffort = Literal["", "low", "medium", "high", "xhigh", "max"]
SUPPORTED_PROVIDERS: tuple[str, ...] = ("codex", "claude", "gemini", "openai")
VALID_REASONING_EFFORTS: frozenset[str] = frozenset(
    {"", "low", "medium", "high", "xhigh", "max"}
)


class CompletionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=1)
    system_prompt: str = ""
    model: str = ""
    reasoning_effort: str = ""
    response_schema: dict[str, Any] | None = None
    images: list[Path] = Field(default_factory=list)
    max_tokens: int = Field(default=1024, ge=1, le=32768)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    timeout_sec: float = Field(default=45.0, gt=0.0, le=300.0)


class CompletionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool
    provider: str
    model: str
    text: str = ""
    parsed_json: dict[str, Any] | list[Any] | None = None
    latency_ms: float = 0.0
    input_tokens: int | None = None
    output_tokens: int | None = None
    error: str = ""
    raw_meta: dict[str, Any] = Field(default_factory=dict)


class ProviderHealth(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    state: str
    installed: bool = False
    configured: bool = False
    auth_mode: str = ""
    active_model: str = ""
    available_models: list[str] = Field(default_factory=list)
    message: str = ""
    checked_at: str = ""


class ProbeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool
    provider: str
    model: str
    latency_ms: float = 0.0
    response_preview: str = ""
    error: str = ""


class AIProvider(ABC):
    """Abstract interface implemented by every Sunny Editor Studio AI backend."""

    name: ProviderName

    @abstractmethod
    def default_model(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def available_models(self) -> list[str]:
        raise NotImplementedError

    def supports_model(self, model: str) -> bool:
        target = str(model or "").strip()
        if not target:
            return True
        return target in set(self.available_models())

    @abstractmethod
    def health(self, *, active_check: bool = False) -> ProviderHealth:
        raise NotImplementedError

    @abstractmethod
    def complete(self, req: CompletionRequest) -> CompletionResult:
        raise NotImplementedError

    def probe_model(
        self, model: str = "", reasoning_effort: str = ""
    ) -> ProbeResult:
        started = time.monotonic()
        target_model = str(model or "").strip() or self.default_model()
        effort = str(reasoning_effort or "").strip()
        if effort not in VALID_REASONING_EFFORTS:
            return ProbeResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                response_preview="",
                error=f"Mức suy luận {effort!r} chưa hợp lệ.",
            )
        if not self.supports_model(target_model):
            return ProbeResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                response_preview="",
                error=f"Model {target_model!r} không nằm trong danh sách hỗ trợ của {self.name}.",
            )
        res = self.complete(
            CompletionRequest(
                prompt="Reply with exactly: OK",
                model=target_model,
                reasoning_effort=effort,
                max_tokens=16,
                temperature=0.0,
                timeout_sec=35.0,
            )
        )
        elapsed_ms = res.latency_ms or (time.monotonic() - started) * 1000.0
        return ProbeResult(
            ok=bool(res.ok),
            provider=self.name,
            model=res.model or target_model,
            latency_ms=round(max(0.0, float(elapsed_ms)), 1),
            response_preview=redact_secrets(res.text.strip())[:160],
            error=redact_secrets(res.error or ""),
        )
