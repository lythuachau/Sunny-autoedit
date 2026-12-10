"""OpenAI API AIProvider using CredentialStore / OPENAI_API_KEY."""

from __future__ import annotations

import base64
import json
import math
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests

from ..connections import VISION_MODEL_FAMILIES
from ..credentials import CredentialError, CredentialStore
from ..providers import environment_key
from .base import (
    AIProvider,
    CompletionRequest,
    CompletionResult,
    ProviderHealth,
    ProviderName,
)
from .redact import redact_secrets

DEFAULT_OPENAI_MODELS: tuple[str, ...] = (
    "gpt-6.2-sol",
    "gpt-6.2-astra",
    "gpt-6.1-terra",
    "gpt-6-luna",
    "gpt-6.1-sol",
    "gpt-6-sol",
    "gpt-6-astra",
    "gpt-5.6-sol",
    "gpt-5.6-luna",
    "gpt-5.4",
    "gpt-5.4-mini",
    "gpt-4.1",
    "gpt-4.1-mini",
)


def _safe_opt_int(val: Any) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    if isinstance(val, float):
        if math.isfinite(val) and val.is_integer():
            return int(val)
        return None
    if isinstance(val, str):
        txt = val.strip()
        if txt.isascii() and txt.isdigit():
            return int(txt, 10)
        return None
    return None


def _resolve_openai_key() -> str:
    try:
        saved = CredentialStore().read("OPENAI_API_KEY") or ""
    except (CredentialError, OSError):
        saved = ""
    if saved:
        return saved.strip()
    return (environment_key("OPENAI_API_KEY") or "").strip()


def _schema_supports_strict(node: Any) -> bool:
    if not isinstance(node, dict):
        return True
    if node.get("type") == "object":
        if node.get("additionalProperties") is not False:
            return False
        props = node.get("properties")
        if isinstance(props, dict) and props:
            req = node.get("required")
            if not isinstance(req, list) or not set(props).issubset(set(req)):
                return False
            for val in props.values():
                if not _schema_supports_strict(val):
                    return False
    if "items" in node and not _schema_supports_strict(node["items"]):
        return False
    for key in ("anyOf", "oneOf", "allOf"):
        seq = node.get(key)
        if isinstance(seq, list) and any(not _schema_supports_strict(it) for it in seq):
            return False
    return True


class OpenAIProvider(AIProvider):
    name: ProviderName = "openai"

    def __init__(self, *, active_model: str = "", cached_models: list[str] | None = None):
        self._active_model = str(active_model or "").strip()
        self._cached_models = [str(m).strip() for m in (cached_models or []) if str(m).strip()]

    def _is_openai_model(self, model: str) -> bool:
        target = str(model or "").strip()
        if not target:
            return False
        low = target.lower()
        known = {
            *(m.lower() for m in self._cached_models),
            *(m.lower() for m in DEFAULT_OPENAI_MODELS),
            *(m.lower() for m in VISION_MODEL_FAMILIES),
        }
        return low in known or low.startswith(("gpt-", "o1", "o3", "o4", "chatgpt-"))

    def available_models(self) -> list[str]:
        extra = [self._active_model] if self._is_openai_model(self._active_model) else []
        merged = [*self._cached_models, *DEFAULT_OPENAI_MODELS, *sorted(VISION_MODEL_FAMILIES), *extra]
        return list(dict.fromkeys(m for m in merged if m))

    def default_model(self) -> str:
        if self._is_openai_model(self._active_model):
            return self._active_model
        if self._cached_models:
            return self._cached_models[0]
        return DEFAULT_OPENAI_MODELS[0]

    def supports_model(self, model: str) -> bool:
        target = str(model or "").strip()
        if not target:
            return True
        return target in set(self.available_models()) or self._is_openai_model(target)

    def health(self, *, active_check: bool = False) -> ProviderHealth:
        key = _resolve_openai_key()
        configured = bool(key)
        models = self.available_models()
        active_model = self.default_model()
        checked = datetime.now(UTC).isoformat(timespec="seconds")
        if configured:
            state = "connected"
            msg = "Đã có OPENAI_API_KEY trong kho Windows hoặc môi trường."
        else:
            state = "missing_key"
            msg = "Chưa có OPENAI_API_KEY trong kho Windows hoặc môi trường."
        return ProviderHealth(
            provider=self.name,
            state=state,
            installed=configured,
            configured=configured,
            auth_mode="api_key" if configured else "",
            active_model=active_model,
            available_models=models,
            message=msg,
            checked_at=checked,
        )

    def complete(self, req: CompletionRequest) -> CompletionResult:
        started = time.monotonic()
        target_model = str(req.model or "").strip() or self.default_model()
        if not self.supports_model(target_model):
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                error=f"Model {target_model!r} không nằm trong danh sách OpenAI hỗ trợ.",
            )
        key = _resolve_openai_key()
        if not key:
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                error="Chưa cấu hình OPENAI_API_KEY trên PC này.",
            )
        messages: list[dict[str, Any]] = []
        if req.system_prompt.strip():
            messages.append({"role": "system", "content": req.system_prompt.strip()})
        valid_images = [Path(img) for img in req.images if Path(img).is_file()]
        if valid_images:
            content_parts: list[dict[str, Any]] = [{"type": "text", "text": req.prompt}]
            for img_path in valid_images:
                suffix = img_path.suffix.lower()
                mime = (
                    "image/png"
                    if suffix == ".png"
                    else "image/webp"
                    if suffix == ".webp"
                    else "image/jpeg"
                )
                encoded = base64.b64encode(img_path.read_bytes()).decode("ascii")
                content_parts.append(
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime};base64,{encoded}",
                            "detail": "low",
                        },
                    }
                )
            messages.append({"role": "user", "content": content_parts})
        else:
            messages.append({"role": "user", "content": req.prompt})
        payload: dict[str, Any] = {
            "model": target_model,
            "messages": messages,
            "max_completion_tokens": req.max_tokens,
            "temperature": req.temperature,
        }
        if req.response_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "sunny_response",
                    "strict": _schema_supports_strict(req.response_schema),
                    "schema": req.response_schema,
                },
            }
        try:
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json=payload,
                allow_redirects=False,
                timeout=(5, req.timeout_sec),
            )
        except requests.Timeout:
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                error="OpenAI API phản hồi quá thời gian chờ.",
            )
        except Exception as exc:  # noqa: BLE001
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                error=redact_secrets(f"Lỗi kết nối OpenAI API: {exc}"),
            )

        latency_ms = round((time.monotonic() - started) * 1000.0, 1)
        if 300 <= resp.status_code < 400:
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=latency_ms,
                error="OpenAI API bị chặn chuyển hướng để bảo vệ khóa xác thực.",
            )
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code != 200:
            err_obj = body.get("error") if isinstance(body, dict) else {}
            err_txt = (
                str(err_obj.get("message") or "")
                if isinstance(err_obj, dict)
                else str(err_obj or "")
            )
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=latency_ms,
                error=redact_secrets(
                    err_txt[:300] or f"OpenAI API trả HTTP {resp.status_code}."
                ),
            )
        choices = body.get("choices") if isinstance(body, dict) else []
        text = ""
        if isinstance(choices, list) and choices:
            first = choices[0]
            if isinstance(first, dict):
                msg = first.get("message")
                if isinstance(msg, dict):
                    content = msg.get("content")
                    if isinstance(content, str):
                        text = content.strip()
                    elif isinstance(content, list):
                        text = "\n".join(
                            str(p.get("text") or "")
                            for p in content
                            if isinstance(p, dict) and p.get("text")
                        ).strip()
                    elif content is not None:
                        text = str(content).strip()
        usage = body.get("usage") if isinstance(body, dict) else {}
        parsed = None
        if text.startswith(("{", "[")):
            try:
                val = json.loads(text)
                if isinstance(val, (dict, list)):
                    parsed = val
            except ValueError:
                parsed = None
        return CompletionResult(
            ok=bool(text),
            provider=self.name,
            model=str(body.get("model") or target_model) if isinstance(body, dict) else target_model,
            text=text,
            parsed_json=parsed,
            latency_ms=latency_ms,
            input_tokens=_safe_opt_int(usage.get("prompt_tokens")) if isinstance(usage, dict) else None,
            output_tokens=_safe_opt_int(usage.get("completion_tokens")) if isinstance(usage, dict) else None,
            error="" if text else "OpenAI API không trả nội dung văn bản.",
        )
