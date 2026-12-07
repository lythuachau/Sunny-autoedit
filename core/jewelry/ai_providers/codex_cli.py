"""Codex CLI AIProvider backed by active ChatGPT login & ~/.codex/models_cache.json."""

from __future__ import annotations

import json
import math
import os
import subprocess
import tempfile
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..project import find_codex_executable
from ..source_previews import child_process_guard
from .base import (
    AIProvider,
    CompletionRequest,
    CompletionResult,
    ProviderHealth,
    ProviderName,
)
from .redact import redact_secrets

DEFAULT_CODEX_MODELS: tuple[str, ...] = (
    "gpt-6.2-sol",
    "gpt-6.2-astra",
    "gpt-6.1-terra",
    "gpt-6.1-sol",
    "gpt-6-astra",
    "gpt-6-sol",
    "gpt-6-luna",
    "gpt-5.6-sol",
    "gpt-5.6-terra",
    "gpt-5.6-luna",
)

CODEX_EXEC_OPTIONS: dict[str, Any] = {
    "model_provider": "sunny_codex",
    "model_providers.sunny_codex.name": "OpenAI",
    "model_providers.sunny_codex.base_url": "https://chatgpt.com/backend-api/codex",
    "model_providers.sunny_codex.wire_api": "responses",
    "model_providers.sunny_codex.requires_openai_auth": True,
    "model_providers.sunny_codex.request_max_retries": 0,
    "model_providers.sunny_codex.stream_max_retries": 0,
    "model_providers.sunny_codex.supports_websockets": False,
    "model_providers.sunny_codex.stream_idle_timeout_ms": 90_000,
    "forced_login_method": "chatgpt",
    "approval_policy": "never",
    "web_search": "disabled",
    "project_doc_max_bytes": 0,
    "features.shell_tool": False,
    "features.view_image": False,
    "features.multi_agent": False,
    "features.apps": False,
    "features.hooks": False,
    "features.plugins": False,
    "features.image_generation": False,
    "features.skill_search": False,
    "features.skill_mcp_dependency_install": False,
    "features.shell_snapshot": False,
    "memories.generate_memories": False,
    "memories.use_memories": False,
    "history.persistence": "none",
    "hide_agent_reasoning": True,
}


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


def _codex_home() -> Path:
    env_home = os.environ.get("CODEX_HOME", "").strip()
    if env_home:
        return Path(env_home).expanduser()
    return Path.home() / ".codex"


def discover_codex_models(*, include_hidden: bool = True) -> list[str]:
    """Discover all models from ~/.codex/models_cache.json with fallback defaults."""
    cache = _codex_home() / "models_cache.json"
    if cache.is_file():
        try:
            raw = json.loads(cache.read_text(encoding="utf-8-sig"))
            items = raw.get("models") if isinstance(raw, dict) else raw
            if isinstance(items, list):
                listed: list[str] = []
                hidden: list[str] = []
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    slug = str(item.get("slug") or item.get("id") or "").strip()
                    if not slug:
                        continue
                    vis = str(item.get("visibility") or "list").strip().lower()
                    if vis == "hide":
                        hidden.append(slug)
                    else:
                        listed.append(slug)
                merged = list(dict.fromkeys([*listed, *(hidden if include_hidden else [])]))
                if merged:
                    return merged
        except (OSError, ValueError, TypeError):
            pass
    return list(DEFAULT_CODEX_MODELS)


def codex_environment() -> dict[str, str]:
    environment = os.environ.copy()
    for name in tuple(environment):
        if name.startswith(("OPENAI_", "AZURE_OPENAI_", "OTEL_")) or name in {
            "CODEX_API_KEY",
            "CODEX_ACCESS_TOKEN",
            "CODEX_AUTH_TOKEN",
        }:
            environment.pop(name)
    environment["NO_COLOR"] = "1"
    environment.setdefault("RUST_LOG", "error")
    return environment


def codex_command(executable: str, *arguments: str) -> list[str]:
    if Path(executable).suffix.casefold() == ".ps1":
        return [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-File",
            executable,
            *arguments,
        ]
    return [executable, *arguments]


@contextmanager
def codex_process(executable: str, *arguments: str):
    process = subprocess.Popen(
        codex_command(executable, *arguments),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=codex_environment(),
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    try:
        with child_process_guard() as attach:
            try:
                attach(process.pid)
                yield process
            finally:
                if process.poll() is None:
                    process.kill()
    finally:
        if process.poll() is None:
            process.kill()
        try:
            process.wait(timeout=5)
        finally:
            if process.stdout is not None:
                process.stdout.close()


def _find_native_codex_exe() -> str | None:
    if os.name == "nt":
        appdata = os.environ.get("APPDATA", "").strip()
        if appdata:
            cand = (
                Path(appdata)
                / "npm"
                / "node_modules"
                / "@openai"
                / "codex"
                / "node_modules"
                / "@openai"
                / "codex-win32-x64"
                / "vendor"
                / "x86_64-pc-windows-msvc"
                / "bin"
                / "codex.exe"
            )
            if cand.is_file():
                return str(cand)
    return find_codex_executable()


def _has_passive_codex_auth() -> tuple[bool, str]:
    auth_path = _codex_home() / "auth.json"
    if not auth_path.is_file():
        return False, ""
    try:
        raw = json.loads(auth_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return False, ""
    if not isinstance(raw, dict):
        return False, ""
    tokens = raw.get("tokens")
    if isinstance(tokens, dict) and str(tokens.get("access_token") or "").strip():
        return True, str(raw.get("auth_mode") or "chatgpt")
    if str(raw.get("OPENAI_API_KEY") or "").strip():
        return True, "api_key"
    return False, ""


class CodexCLIProvider(AIProvider):
    name: ProviderName = "codex"

    def __init__(self, *, active_model: str = "", reasoning_effort: str = ""):
        self._active_model = str(active_model or "").strip()
        self._reasoning_effort = str(reasoning_effort or "").strip()

    def default_model(self) -> str:
        if self._active_model and self.supports_model(self._active_model):
            return self._active_model
        return "gpt-6.2-sol"

    def available_models(self) -> list[str]:
        return discover_codex_models(include_hidden=True)

    def health(self, *, active_check: bool = False) -> ProviderHealth:
        exe = find_codex_executable()
        models = self.available_models()
        active_model = self.default_model()
        checked = datetime.now(UTC).isoformat(timespec="seconds")
        if not exe:
            return ProviderHealth(
                provider=self.name,
                state="missing_cli",
                installed=False,
                configured=False,
                active_model=active_model,
                available_models=models,
                message="PC này chưa tìm thấy Codex CLI.",
                checked_at=checked,
            )
        has_auth, auth_mode = _has_passive_codex_auth()
        if not active_check:
            return ProviderHealth(
                provider=self.name,
                state="connected" if has_auth else "unchecked",
                installed=True,
                configured=has_auth,
                auth_mode=auth_mode,
                active_model=active_model,
                available_models=models,
                message=(
                    "Đã phát hiện phiên đăng nhập Codex/ChatGPT trên PC này."
                    if has_auth
                    else "Chọn Kiểm tra Codex để xác minh phiên đăng nhập."
                ),
                checked_at=checked,
            )
        try:
            with codex_process(exe, "login", "status") as proc:
                output, _ = proc.communicate(timeout=12)
                text = output[:16384].decode("utf-8", errors="replace").casefold()
                if proc.returncode == 0 and "logged in using chatgpt" in text:
                    return ProviderHealth(
                        provider=self.name,
                        state="connected",
                        installed=True,
                        configured=True,
                        auth_mode="chatgpt",
                        active_model=active_model,
                        available_models=models,
                        message="Đã có phiên Codex / ChatGPT trên PC này.",
                        checked_at=checked,
                    )
                if proc.returncode == 0:
                    return ProviderHealth(
                        provider=self.name,
                        state="other_auth",
                        installed=True,
                        configured=True,
                        auth_mode="other",
                        active_model=active_model,
                        available_models=models,
                        message="Codex đang dùng phương thức xác thực khác.",
                        checked_at=checked,
                    )
                if "not logged in" in text:
                    return ProviderHealth(
                        provider=self.name,
                        state="signed_out",
                        installed=True,
                        configured=False,
                        active_model=active_model,
                        available_models=models,
                        message="Codex CLI chưa đăng nhập trên PC này.",
                        checked_at=checked,
                    )
        except (OSError, subprocess.SubprocessError):
            pass
        return ProviderHealth(
            provider=self.name,
            state="error",
            installed=True,
            configured=has_auth,
            auth_mode=auth_mode,
            active_model=active_model,
            available_models=models,
            message="Chưa xác minh được Codex CLI.",
            checked_at=checked,
        )

    def complete(self, req: CompletionRequest) -> CompletionResult:
        started = time.monotonic()
        target_model = str(req.model or "").strip() or self.default_model()
        effort = str(req.reasoning_effort or self._reasoning_effort or "low").strip() or "low"
        if not self.supports_model(target_model):
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                error=f"Model {target_model!r} không có trong danh sách Codex CLI khả dụng.",
            )
        exe = _find_native_codex_exe()
        if not exe:
            return CompletionResult(
                ok=False,
                provider=self.name,
                model=target_model,
                latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                error="PC này chưa tìm thấy Codex CLI.",
            )

        full_prompt = req.prompt
        if req.system_prompt.strip():
            full_prompt = f"{req.system_prompt.strip()}\n\n{req.prompt}"

        with tempfile.TemporaryDirectory(prefix="sunny_codex_") as tmp_dir:
            tmp_path = Path(tmp_dir)
            out_file = tmp_path / "reply.txt"
            schema_file = tmp_path / "schema.json"
            args: list[str] = [
                "exec",
                "--ignore-user-config",
                "--strict-config",
                "--ephemeral",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                "--model",
                target_model,
                "--color",
                "never",
                "--json",
                "--output-last-message",
                str(out_file),
                "--cd",
                str(tmp_path),
            ]
            if req.response_schema is not None:
                schema_file.write_text(
                    json.dumps(req.response_schema, ensure_ascii=False),
                    encoding="utf-8",
                )
                args.extend(["--output-schema", str(schema_file)])
            for img in req.images:
                args.extend(["--image", str(Path(img))])
            opts = dict(CODEX_EXEC_OPTIONS)
            opts["model_reasoning_effort"] = effort
            for k, v in opts.items():
                args.extend(["-c", f"{k}={json.dumps(v)}"])
            args.append("-")

            cmd = codex_command(exe, *args)
            try:
                proc = subprocess.run(
                    cmd,
                    input=full_prompt.encode("utf-8"),
                    capture_output=True,
                    env=codex_environment(),
                    cwd=str(tmp_path),
                    timeout=req.timeout_sec,
                    check=False,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
            except subprocess.TimeoutExpired:
                return CompletionResult(
                    ok=False,
                    provider=self.name,
                    model=target_model,
                    latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                    error="Codex CLI phản hồi quá thời gian chờ.",
                )
            except OSError as exc:
                return CompletionResult(
                    ok=False,
                    provider=self.name,
                    model=target_model,
                    latency_ms=round((time.monotonic() - started) * 1000.0, 1),
                    error=redact_secrets(f"Không chạy được Codex CLI: {exc}"),
                )

            latency_ms = round((time.monotonic() - started) * 1000.0, 1)
            stdout_txt = (proc.stdout or b"").decode("utf-8", errors="replace")
            stderr_txt = (proc.stderr or b"").decode("utf-8", errors="replace")

            in_tok: int | None = None
            out_tok: int | None = None
            last_msg = ""
            err_msg = ""
            for line in stdout_txt.splitlines():
                sline = line.strip()
                if not sline or not sline.startswith("{"):
                    continue
                try:
                    ev = json.loads(sline)
                except ValueError:
                    continue
                if not isinstance(ev, dict):
                    continue
                etype = ev.get("type")
                if etype == "turn.completed":
                    usage = ev.get("usage")
                    if isinstance(usage, dict):
                        in_tok = _safe_opt_int(usage.get("input_tokens"))
                        out_tok = _safe_opt_int(usage.get("output_tokens"))
                elif etype == "item.completed":
                    item = ev.get("item")
                    if isinstance(item, dict) and item.get("type") == "agent_message" and item.get("text"):
                        last_msg = str(item["text"])
                elif etype in {"error", "turn.failed"}:
                    err_obj = ev.get("error")
                    nested_err = (
                        err_obj.get("message")
                        if isinstance(err_obj, dict)
                        else (err_obj if isinstance(err_obj, str) else "")
                    )
                    err_msg = str(ev.get("message") or nested_err or err_msg)

            if out_file.is_file():
                try:
                    file_txt = out_file.read_text(encoding="utf-8", errors="replace").strip()
                    if file_txt:
                        last_msg = file_txt
                except OSError:
                    pass

            if proc.returncode != 0 or not last_msg:
                detail = err_msg or stderr_txt.strip() or stdout_txt.strip()
                return CompletionResult(
                    ok=False,
                    provider=self.name,
                    model=target_model,
                    latency_ms=latency_ms,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    error=redact_secrets(
                        detail[:300] or f"Codex CLI trả mã lỗi {proc.returncode}."
                    ),
                )

            parsed: dict[str, Any] | list[Any] | None = None
            stripped = last_msg.strip()
            if stripped.startswith(("{", "[")):
                try:
                    val = json.loads(stripped)
                    if isinstance(val, (dict, list)):
                        parsed = val
                except ValueError:
                    parsed = None

            return CompletionResult(
                ok=True,
                provider=self.name,
                model=target_model,
                text=last_msg,
                parsed_json=parsed,
                latency_ms=latency_ms,
                input_tokens=in_tok,
                output_tokens=out_tok,
            )
