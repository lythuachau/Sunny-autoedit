"""Secret redaction utilities for AI provider logs and HTTP responses."""

from __future__ import annotations

import os
import re
from typing import Any

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}"), "[REDACTED_ANTHROPIC_KEY]"),
    (re.compile(r"sk-proj-[A-Za-z0-9_\-]{8,}"), "[REDACTED_OPENAI_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}"), "[REDACTED_OPENAI_KEY]"),
    (re.compile(r"\bgsk_[A-Za-z0-9_\-]{12,}"), "[REDACTED_GROQ_KEY]"),
    (re.compile(r"\bal_[A-Za-z0-9_\-]{12,}"), "[REDACTED_AUDIOLAB_KEY]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{16,}"), "[REDACTED_GEMINI_KEY]"),
    (
        re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._\-]{12,}"),
        r"\1[REDACTED_TOKEN]",
    ),
    (
        re.compile(r"(?i)((?:x-api-key|x-goog-api-key|xi-api-key|authorization)\s*[:=]\s*)[^\s,;\"']+"),
        r"\1[REDACTED]",
    ),
)

_ENV_SECRET_NAMES: tuple[str, ...] = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "GROQ_API_KEY",
    "AUDIOLAB_KEY",
    "VIBI_API_KEY",
)


def redact_secrets(text: str) -> str:
    """Mask API keys, bearer tokens, and known environment secrets from strings."""
    cleaned = str(text or "")
    if not cleaned:
        return ""
    for env_name in _ENV_SECRET_NAMES:
        val = os.environ.get(env_name, "").strip()
        if len(val) >= 10 and val in cleaned:
            cleaned = cleaned.replace(val, f"[REDACTED_{env_name}]")
    for pattern, replacement in _SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def redact_object(value: Any) -> Any:
    """Recursively redact secrets across nested dicts and lists."""
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, dict):
        return {k: redact_object(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_object(v) for v in value]
    if isinstance(value, tuple):
        return tuple(redact_object(v) for v in value)
    return value
