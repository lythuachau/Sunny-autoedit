"""Gemini (Google) AIProvider via Generative Language API & Gemini CLI fallback."""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests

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

DEFAULT_GEMINI_MODELS: tuple[str, ...] = (
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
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


def _resolve_gemini_key() -> str:
    for key_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        try:
            saved = CredentialStore().read(key_name) if key_name == "GEMINI_API_KEY" else ""
        except (CredentialError, OSError):
            saved = ""
        if saved:
            return saved.strip()
        val = (environment_key(key_name) or "").strip()
        if val:
            return val
    return ""


def _find_gemini_cli() -> str | None:
    for name in ("gemini.exe", "gemini.cmd", "gemini"):
        found = shutil.which(name)
        if found:
            return found
    if os.name == "nt":
        appdata = os.environ.get("APPDATA", "").strip()
        if appdata:
            for cand in (
                Path(appdata) / "npm" / "gemini.cmd",
                Path(appdata) / "npm" / "gemini.CMD",
                Path(appdata) / "npm" / "gemini.ps1",
            ):
                if cand.is_file():
                    return str(cand)
    return None


_GEMINI_MODEL_RE = re.compile(r"^[A-Za-z0-9_.:-]+$")


def _normalize_gemini_model(model: str) -> str:
    target = str(model or "").strip()
    if target.lower().startswith("models/"):
        target = target[7:]
    if not target or "/" in target or "\\" in target or ".." in target:
        return ""
    if not _GEMINI_MODEL_RE.fullmatch(target):
        return ""
    return target


def _is_gemini_model(model: str) -> bool:
    norm = _normalize_gemini_model(model)
    if not norm:
        return False
    low = norm.lower()
    return low in {m.lower() for m in DEFAULT_GEMINI_MODELS} or low.startswith("gemini-")


class GeminiProvider(AIProvider):
    name: ProviderName = "gemini"

    def __init__(self, *, active_model: str = ""):
        self._active_model = _normalize_gemini_model(active_model)

    def available_models(self) -> list[str]:
        extra: list[str] = []
        env_model = _normalize_gemini_model(os.environ.get("GEMINI_MODEL") or "")
        if _is_gemini_model(env_model):
            extra.append(env_model)
        if _is_gemini_model(self._active_model):
            extra.append(self._active_model)
        return list(dict.fromkeys([*DEFAULT_GEMINI_MODELS, *extra]))

    def default_model(self) -> str:
        if _is_gemini_model(self._active_model):
            return self._active_model
        env_model = _normalize_gemini_model(os.environ.get("GEMINI_MODEL") or "")
        if _is_gemini_model(env_model):
            return env_model
        return DEFAULT_GEMINI_MODELS[0]

    def supports_model(self, model: str) -> bool:
        target = str(model or "").strip()
        if not target:
            return True
        norm = _normalize_gemini_model(target)
        if not norm:
            return False
        return norm in set(self.available_models()) or _is_gemini_model(norm)

    def health(self, *, active_check: bool = False) -> ProviderHealth:
        key = _resolve_gemini_key()
        cli = _find_gemini_cli()
        models = self.available_models()
        active_model = self.default_model()
        checked = datetime.now(UTC).isoformat(timespec="seconds")
        configured = bool(key)
        if configured:
            state = "connected"
            msg = "Đã phát hiện GEMINI_API_KEY / GOOGLE_API_KEY trên PC này."
        elif cli:
            state = "unchecked"
            msg = "Có Gemini CLI trên PC này; cần đăng nhập hoặc cấu hình GEMINI_API_KEY."
        else:
            state = "missing_key"
            msg = "Chưa cấu hình GEMINI_API_KEY hoặc GOOGLE_API_KEY."
        return ProviderHealth(
            provider=self.name,
            state=state,
            installed=bool(cli),
            configured=configured,
            auth_mode="api_key" if configured else ("cli" if cli else ""),
            active_model=active_model,
            available_models=models,
            message=msg,
            checked_at=checked,
        )

    def complete(self, req: CompletionRequest) -> CompletionResult:
        started = time.monotonic()
        raw_model = str(req.model or "").strip()
        target_model = _normalize_gemini_model(raw_model) if raw_model else self.default_model()
        if not target_model or not self.supports_model(target_model):
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=raw_model or target_model,
                latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                error=f"Model {(raw_model or target_model)!r} không nằm trong danh sách Gemini hỗ trợ.",
            )

        key = _resolve_gemini_key()
        if key:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{target_model}:generateContent"
            headers = {
                "x-goog-api-key": key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
            gen_cfg: dict[str, Any] = {
                "temperature": req.temperature,
                "maxOutputTokens": req.max_tokens,
            }
            if req.response_schema is not None:
                gen_cfg["responseMimeType"] = "application/json"
            payload: dict[str, Any] = {
                "contents": [{"role": "user", "parts": [{"text": req.prompt}]}],
                "generationConfig": gen_cfg,
            }
            if req.system_prompt.strip():
                payload["systemInstruction"] = {
                    "parts": [{"text": req.system_prompt.strip()}]
                }
            try:
                resp = requests.post(
                    url,
                    headers=headers,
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
                    error="Gemini API phản hồi quá thời gian chờ.",
                )
            except Exception as exc:  # noqa: BLE001
                return CompletionResult(
                    ok=False,
                    provider=self.name,
                    model=target_model,
                    latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                    error=redact_secrets(f"Lỗi kết nối Gemini API: {exc}"),
                )

            latency_ms = round((time.monotonic() - started) * 1000.0, 1)
            if 300 <= resp.status_code < 400:
                return CompletionResult(
                    ok=False,
                    provider=self.name,
                    model=target_model,
                    latency_ms=latency_ms,
                    error="Gemini API bị chặn chuyển hướng để bảo vệ khóa xác thực.",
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
                        err_txt[:300] or f"Gemini API trả HTTP {resp.status_code}."
                    ),
                )
            cands = body.get("candidates") if isinstance(body, dict) else []
            text_parts: list[str] = []
            if isinstance(cands, list) and cands:
                first = cands[0]
                if isinstance(first, dict):
                    content = first.get("content")
                    if isinstance(content, dict):
                        parts = content.get("parts")
                        if isinstance(parts, list):
                            for part in parts:
                                if isinstance(part, dict) and part.get("text"):
                                    text_parts.append(str(part["text"]))
            text = "\n".join(text_parts).strip()
            usage = body.get("usageMetadata") if isinstance(body, dict) else {}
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
                model=target_model,
                text=text,
                parsed_json=parsed,
                latency_ms=latency_ms,
                input_tokens=_safe_opt_int(usage.get("promptTokenCount")) if isinstance(usage, dict) else None,
                output_tokens=_safe_opt_int(usage.get("candidatesTokenCount")) if isinstance(usage, dict) else None,
                error="" if text else "Gemini API không trả nội dung văn bản.",
            )

        cli = _find_gemini_cli()
        if not cli:
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                error="Chưa cấu hình GEMINI_API_KEY hoặc GOOGLE_API_KEY trên PC này.",
            )
        prompt_text = (
            f"{req.system_prompt.strip()}\n\n{req.prompt}"
            if req.system_prompt.strip()
            else req.prompt
        )
        # Pass prompt via stdin (with empty -p) so large prompts never exceed Windows command-line limits.
        args = ["-m", target_model, "-p", ""]
        cmd = (
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", cli, *args]
            if Path(cli).suffix.casefold() == ".ps1"
            else [cli, *args]
        )
        try:
            proc = subprocess.run(
                cmd,
                input=prompt_text.encode("utf-8"),
                capture_output=True,
                timeout=req.timeout_sec,
                check=False,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                error=redact_secrets(f"Gemini CLI thất bại: {exc}"),
            )
        latency_ms = round((time.monotonic() - started) * 1000.0, 1)
        out_txt = (proc.stdout or b"").decode("utf-8", errors="replace").strip()
        err_txt = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
        if proc.returncode != 0 or not out_txt:
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=latency_ms,
                error=redact_secrets(
                    (err_txt or out_txt)[:300] or f"Gemini CLI trả mã lỗi {proc.returncode}."
                ),
            )
        return CompletionResult(
            ok=True,
            provider=self.name,
            model=target_model,
            text=out_txt,
            latency_ms=latency_ms,
        )
