"""Claude (Anthropic) AIProvider via HTTP Messages API + Claude CLI fallback."""

from __future__ import annotations

import json
import math
import os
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

DEFAULT_CLAUDE_MODELS: tuple[str, ...] = (
    "claude-sonnet-4-5-20250929",
    "claude-opus-4-1-20250805",
    "claude-3-7-sonnet-latest",
    "claude-3-5-haiku-latest",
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


def _read_claude_settings_env() -> dict[str, str]:
    settings_path = Path.home() / ".claude" / "settings.json"
    if not settings_path.is_file():
        return {}
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return {}
    env_block = data.get("env") if isinstance(data, dict) else None
    if not isinstance(env_block, dict):
        return {}
    return {
        str(k): str(v)
        for k, v in env_block.items()
        if isinstance(k, str) and v is not None
    }


def _find_claude_cli() -> str | None:
    for name in ("claude.exe", "claude.cmd", "claude"):
        found = shutil.which(name)
        if found:
            return found
    if os.name == "nt":
        appdata = os.environ.get("APPDATA", "").strip()
        if appdata:
            for cand in (
                Path(appdata) / "npm" / "claude.cmd",
                Path(appdata) / "npm" / "claude.CMD",
                Path(appdata) / "npm" / "claude.ps1",
            ):
                if cand.is_file():
                    return str(cand)
    return None


def _resolve_claude_credentials() -> tuple[str, str, str]:
    """Return (token, auth_kind, base_url). auth_kind is 'api_key' or 'bearer'."""
    settings_env = _read_claude_settings_env()
    base_url = (
        os.environ.get("ANTHROPIC_BASE_URL")
        or settings_env.get("ANTHROPIC_BASE_URL")
        or "https://api.anthropic.com"
    ).strip().rstrip("/")

    api_key = ""
    try:
        api_key = CredentialStore().read("ANTHROPIC_API_KEY") or ""
    except (CredentialError, OSError):
        api_key = ""
    if not api_key:
        api_key = environment_key("ANTHROPIC_API_KEY") or ""
    if api_key:
        return api_key.strip(), "api_key", base_url

    auth_token = ""
    try:
        auth_token = CredentialStore().read("ANTHROPIC_AUTH_TOKEN") or ""
    except (CredentialError, OSError):
        auth_token = ""
    if not auth_token:
        auth_token = (
            os.environ.get("ANTHROPIC_AUTH_TOKEN")
            or settings_env.get("ANTHROPIC_AUTH_TOKEN")
            or ""
        )
    if auth_token:
        return auth_token.strip(), "bearer", base_url

    return "", "", base_url


class ClaudeProvider(AIProvider):
    name: ProviderName = "claude"

    def __init__(self, *, active_model: str = ""):
        self._active_model = str(active_model or "").strip()

    def _env_models(self) -> list[str]:
        settings_env = _read_claude_settings_env()
        out: list[str] = []
        for env_key in (
            "ANTHROPIC_MODEL",
            "ANTHROPIC_DEFAULT_SONNET_MODEL",
            "ANTHROPIC_DEFAULT_OPUS_MODEL",
            "ANTHROPIC_DEFAULT_HAIKU_MODEL",
        ):
            val = (os.environ.get(env_key) or settings_env.get(env_key) or "").strip()
            if val and val.lower().startswith("claude-") and val not in out:
                out.append(val)
        return out

    def _is_claude_model(self, model: str, env_models: list[str] | None = None) -> bool:
        target = str(model or "").strip()
        if not target:
            return False
        low = target.lower()
        if low in {m.lower() for m in DEFAULT_CLAUDE_MODELS} or low.startswith("claude-"):
            return True
        configured = env_models if env_models is not None else self._env_models()
        return target in set(configured)

    def available_models(self) -> list[str]:
        env_models = self._env_models()
        extra = list(env_models)
        if self._is_claude_model(self._active_model, env_models):
            extra.append(self._active_model)
        return list(dict.fromkeys([*DEFAULT_CLAUDE_MODELS, *extra]))

    def default_model(self) -> str:
        env_models = self._env_models()
        if self._is_claude_model(self._active_model, env_models):
            return self._active_model
        settings_env = _read_claude_settings_env()
        env_model = (
            os.environ.get("ANTHROPIC_MODEL")
            or settings_env.get("ANTHROPIC_MODEL")
            or ""
        ).strip()
        if env_model.lower().startswith("claude-"):
            return env_model
        return env_models[0] if env_models else DEFAULT_CLAUDE_MODELS[0]

    def supports_model(self, model: str) -> bool:
        target = str(model or "").strip()
        if not target:
            return True
        return target in set(self.available_models()) or target.lower().startswith("claude-")

    def health(self, *, active_check: bool = False) -> ProviderHealth:
        token, auth_kind, _ = _resolve_claude_credentials()
        cli = _find_claude_cli()
        models = self.available_models()
        active_model = self.default_model()
        checked = datetime.now(UTC).isoformat(timespec="seconds")
        configured = bool(token)
        if configured:
            state = "connected"
            msg = "Đã phát hiện cấu hình Claude API / Auth Token trên PC này."
        elif cli:
            state = "unchecked"
            msg = "Có Claude CLI trên PC này; cần đăng nhập hoặc cấu hình ANTHROPIC_API_KEY."
        else:
            state = "missing_key"
            msg = "Chưa cấu hình ANTHROPIC_API_KEY hoặc ANTHROPIC_AUTH_TOKEN."
        return ProviderHealth(
            provider=self.name,
            state=state,
            installed=bool(cli),
            configured=configured,
            auth_mode=auth_kind or ("cli" if cli else ""),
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
                error=f"Model {target_model!r} không nằm trong danh sách Claude hỗ trợ.",
            )

        token, auth_kind, base_url = _resolve_claude_credentials()
        if token:
            url = f"{base_url}/v1/messages"
            headers = {
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
                "accept": "application/json",
            }
            if auth_kind == "api_key":
                headers["x-api-key"] = token
            else:
                headers["Authorization"] = f"Bearer {token}"

            payload: dict[str, Any] = {
                "model": target_model,
                "max_tokens": req.max_tokens,
                "temperature": req.temperature,
                "messages": [{"role": "user", "content": req.prompt}],
            }
            if req.system_prompt.strip():
                payload["system"] = req.system_prompt.strip()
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
                    error="Claude API phản hồi quá thời gian chờ.",
                )
            except Exception as exc:  # noqa: BLE001
                return CompletionResult(
                    ok=False,
                    provider=self.name,
                    model=target_model,
                    latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                    error=redact_secrets(f"Lỗi kết nối Claude API: {exc}"),
                )

            latency_ms = round((time.monotonic() - started) * 1000.0, 1)
            if 300 <= resp.status_code < 400:
                return CompletionResult(
                    ok=False,
                    provider=self.name,
                    model=target_model,
                    latency_ms=latency_ms,
                    error="Claude API bị chặn chuyển hướng để bảo vệ khóa xác thực.",
                )
            try:
                body = resp.json()
            except ValueError:
                body = {}
            if resp.status_code != 200:
                err_txt = ""
                if isinstance(body, dict):
                    err_obj = body.get("error")
                    if isinstance(err_obj, dict):
                        err_txt = str(err_obj.get("message") or err_obj.get("type") or "")
                    elif err_obj:
                        err_txt = str(err_obj)
                return CompletionResult(
                    ok=False,
                    provider=self.name,
                    model=target_model,
                    latency_ms=latency_ms,
                    error=redact_secrets(
                        err_txt[:300] or f"Claude API trả HTTP {resp.status_code}."
                    ),
                )
            blocks = body.get("content") if isinstance(body, dict) else []
            text_parts = [
                str(blk.get("text") or "")
                for blk in (blocks if isinstance(blocks, list) else [])
                if isinstance(blk, dict) and blk.get("type") == "text"
            ]
            text = "\n".join(p for p in text_parts if p).strip()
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
                input_tokens=_safe_opt_int(usage.get("input_tokens")) if isinstance(usage, dict) else None,
                output_tokens=_safe_opt_int(usage.get("output_tokens")) if isinstance(usage, dict) else None,
                error="" if text else "Claude API không trả nội dung văn bản.",
            )

        # CLI fallback (pass prompt via stdin so variadic --tools "" never consumes it)
        cli = _find_claude_cli()
        if not cli:
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                error="Chưa cấu hình ANTHROPIC_API_KEY/ANTHROPIC_AUTH_TOKEN và chưa thấy Claude CLI.",
            )
        prompt_text = (
            f"{req.system_prompt.strip()}\n\n{req.prompt}"
            if req.system_prompt.strip()
            else req.prompt
        )
        args = [
            "-p",
            "--output-format",
            "json",
            "--no-session-persistence",
            "--tools",
            "",
            "--model",
            target_model,
        ]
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
                error=redact_secrets(f"Claude CLI thất bại: {exc}"),
            )
        latency_ms = round((time.monotonic() - started) * 1000.0, 1)
        raw_out = (proc.stdout or b"").decode("utf-8", errors="replace").strip()
        raw_err = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
        if proc.returncode != 0:
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=latency_ms,
                error=redact_secrets((raw_err or raw_out)[:300] or f"Claude CLI mã lỗi {proc.returncode}."),
            )
        text = raw_out
        parsed = None
        if raw_out.startswith("{"):
            try:
                cli_obj = json.loads(raw_out)
                if isinstance(cli_obj, dict) and "result" in cli_obj:
                    text = str(cli_obj.get("result") or "")
                    if cli_obj.get("is_error"):
                        return CompletionResult(
                            ok=False,
                            provider=self.name,
                            model=target_model,
                            latency_ms=latency_ms,
                            error=redact_secrets(text[:300] or "Claude CLI báo lỗi."),
                        )
            except ValueError:
                pass
        if text.strip().startswith(("{", "[")):
            try:
                val = json.loads(text.strip())
                if isinstance(val, (dict, list)):
                    parsed = val
            except ValueError:
                parsed = None
        return CompletionResult(
            ok=bool(text.strip()),
            provider=self.name,
            model=target_model,
            text=text.strip(),
            parsed_json=parsed,
            latency_ms=latency_ms,
            error="" if text.strip() else "Claude CLI không trả nội dung.",
        )
