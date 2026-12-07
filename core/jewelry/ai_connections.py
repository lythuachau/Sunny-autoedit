from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .ai_providers import (
    DEFAULT_CODEX_MODELS,
    SUPPORTED_PROVIDERS,
    all_provider_statuses,
    codex_command,
    codex_environment,
    codex_process,
    discover_codex_models,
    get_provider,
    redact_object,
    resolve_command,
)
from .connections import check_connection
from .credentials import CredentialError, CredentialStore
from .project import atomic_json, find_codex_executable
from .providers import environment_key

LOGIN_SECONDS = 15 * 60
ACTIVE_LOGIN = {"starting", "pending"}
DEVICE_URLS = {
    "https://auth.openai.com/codex/device",
    "https://chatgpt.com/codex/device",
}


class AIConnectionSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    provider: Literal["codex", "claude", "gemini", "openai"] = "codex"
    model: str = Field(default="", max_length=160, pattern=r"^[A-Za-z0-9_.:/-]*$")
    api_model: str = Field(default="", max_length=160, pattern=r"^[A-Za-z0-9_.:/-]*$")
    codex_model: str = Field(default="", max_length=160, pattern=r"^[A-Za-z0-9_.:/-]*$")
    claude_model: str = Field(default="", max_length=160, pattern=r"^[A-Za-z0-9_.:/-]*$")
    gemini_model: str = Field(default="", max_length=160, pattern=r"^[A-Za-z0-9_.:/-]*$")
    codex_reasoning_effort: Literal["", "low", "medium", "high", "xhigh", "max"] = ""
    reasoning_effort: Literal["", "low", "medium", "high", "xhigh", "max"] = ""
    stt_engine: Literal["groq"] = "groq"
    stt_model: str = Field(default="whisper-large-v3", max_length=80, pattern=r"^[A-Za-z0-9_.:/-]*$")

    @staticmethod
    def _validate_gemini_model_name(value: str) -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        rem = raw[7:] if raw.lower().startswith("models/") else raw
        if not rem or "/" in rem or "\\" in rem or ".." in rem or not re.fullmatch(r"[A-Za-z0-9_.:-]+", rem):
            raise ValueError("Tên model Gemini không hợp lệ; không được chứa đường dẫn hoặc '..'.")
        return rem

    @field_validator("gemini_model")
    @classmethod
    def _check_gemini_model(cls, value: str) -> str:
        return cls._validate_gemini_model_name(value)

    @model_validator(mode="after")
    def _check_provider_model_safety(self) -> AIConnectionSettings:
        if self.provider == "gemini" and self.model:
            self.model = self._validate_gemini_model_name(self.model)
        return self


def checked_at() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def device_challenge(output: str) -> dict[str, str]:
    clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output)
    urls = re.findall(r"https://[^\s<>\"']+", clean)
    url = next((url for url in urls if url.rstrip("/") in DEVICE_URLS), "")
    code = re.search(r"\b[A-Z0-9]{4,5}-[A-Z0-9]{4,5}\b", clean)
    if not url or not code or urlsplit(url).query:
        return {}
    return {"verification_url": url, "user_code": code.group()}


class AIConnections:
    def __init__(self, root: Path):
        self.path = root.resolve() / "ai_connection.json"
        if str(self.path).startswith("\\\\"):
            raise ValueError(
                "Thiết lập kết nối AI phải lưu trên PC, không đặt trên NAS."
            )
        if os.name == "nt":
            import ctypes

            if ctypes.windll.kernel32.GetDriveTypeW(str(self.path.anchor)) == 4:
                raise ValueError("Thiết lập kết nối AI không dùng ổ mạng được ánh xạ.")
        self.lock = threading.RLock()
        self.operation = threading.Lock()
        self.stop_login = threading.Event()
        self.worker: threading.Thread | None = None
        self.codex = {
            "state": "unchecked",
            "message": "Chọn Kiểm tra Codex để dùng phiên đăng nhập trên PC này.",
            "checked_at": "",
        }
        self.api = {
            "state": "unchecked",
            "credential_accepted": False,
            "quota_checked": False,
            "details": {},
            "checked_at": "",
            "message": "Chưa kiểm tra OpenAI API trên PC này.",
        }
        self.api_key_digest = ""
        self.login = {"state": "idle", "id": ""}

    def settings(self) -> AIConnectionSettings:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            return AIConnectionSettings()
        except (ValueError, OSError):
            raise ValueError("Chưa đọc được lựa chọn kết nối AI của PC này.") from None
        return AIConnectionSettings.model_validate(value)

    def status(self) -> dict:
        with self.lock:
            installed = bool(find_codex_executable())
            try:
                saved_key = CredentialStore().read("OPENAI_API_KEY")
                key = saved_key or environment_key("OPENAI_API_KEY")
                saved = bool(saved_key)
                configured = bool(key)
                digest = hashlib.sha256(key.encode()).hexdigest() if key else ""
                storage_error = False
            except (CredentialError, OSError):
                saved = configured = False
                digest = ""
                storage_error = True
            if self.api.get("credential_accepted") and digest != self.api_key_digest:
                self._reset_api(
                    "Khóa API đã thay đổi hoặc chưa đọc được. Kiểm tra API lại để tải danh sách model của đúng khóa."
                )
            codex = dict(self.codex)
            if not installed:
                codex = {
                    "state": "missing_cli",
                    "checked_at": "",
                    "message": "PC này chưa tìm thấy Codex CLI. Cài Codex hoặc chọn OpenAI API.",
                }
            from .vision import DEFAULT_CODEX_VISION_EFFORT, DEFAULT_CODEX_VISION_MODEL

            cur_settings = self.settings()
            codex_models = discover_codex_models()
            active_codex_model = cur_settings.codex_model or DEFAULT_CODEX_VISION_MODEL
            active_codex_effort = (
                cur_settings.codex_reasoning_effort
                or cur_settings.reasoning_effort
                or DEFAULT_CODEX_VISION_EFFORT
            )
            cached_openai = self.api.get("details", {}).get("models", [])
            providers_map = all_provider_statuses(
                cur_settings,
                active_check=False,
                openai_cached_models=cached_openai if isinstance(cached_openai, list) else None,
            )
            if codex.get("state") in {"connected", "other_auth", "signed_out", "error"}:
                providers_map["codex"]["state"] = codex["state"]
                providers_map["codex"]["message"] = codex.get("message") or providers_map["codex"]["message"]
            active_prov = get_provider(
                cur_settings.provider,
                cur_settings,
                openai_cached_models=cached_openai if isinstance(cached_openai, list) else None,
            )
            active_models = active_prov.available_models()
            active_model = active_prov.default_model()
            return redact_object(
                {
                    "ok": True,
                    "provider": cur_settings.provider,
                    "active_model": active_model,
                    "reasoning_effort": active_codex_effort,
                    "available_models": active_models,
                    "stt_engine": cur_settings.stt_engine,
                    "stt_model": cur_settings.stt_model,
                    "providers": providers_map,
                    "settings": cur_settings.model_dump(),
                    "codex": codex
                    | {
                        "installed": installed,
                        "login": dict(self.login),
                        "model": active_codex_model,
                        "reasoning_effort": active_codex_effort,
                        "available_models": codex_models,
                    },
                    "api": dict(self.api)
                    | {
                        "stored_in_windows": saved,
                        "configured_anywhere": configured,
                        "storage_error": storage_error,
                    },
                }
            )

    def save_settings(self, settings: AIConnectionSettings) -> dict:
        with self.lock:
            if self.login["state"] in ACTIVE_LOGIN:
                raise ValueError(
                    "Hoàn tất hoặc hủy lượt đăng nhập trước khi đổi kết nối."
                )
            self.status()
            prev = self.settings()
            model_changed = (
                settings.provider == "openai"
                and settings.api_model
                and settings.api_model != prev.api_model
            )
            model_available = self.api.get(
                "credential_accepted"
            ) and settings.api_model in self.api.get("details", {}).get("models", [])
            if model_changed and not model_available:
                raise ValueError(
                    "Xác thực API trước, rồi chọn model đọc ảnh từ danh sách tài khoản được phép dùng."
                )
            atomic_json(self.path, settings.model_dump())
            return self.status()

    def probe_model(
        self,
        *,
        provider: str = "",
        model: str = "",
        reasoning_effort: str = "",
    ) -> dict:
        cur_settings = self.settings()
        target_provider = str(provider or cur_settings.provider).strip().lower()
        target_model = str(model or "").strip()
        target_effort = str(
            reasoning_effort
            or cur_settings.codex_reasoning_effort
            or cur_settings.reasoning_effort
            or ""
        ).strip()
        if target_provider not in SUPPORTED_PROVIDERS:
            snap = self.status()
            return redact_object(
                snap
                | {
                    "ok": False,
                    "provider": target_provider,
                    "model": target_model,
                    "latency_ms": 0.0,
                    "response_preview": "",
                    "error": f"Nhà cung cấp AI {target_provider!r} chưa được hỗ trợ.",
                }
            )
        cached_openai = self.api.get("details", {}).get("models", [])
        prov = get_provider(
            target_provider,
            cur_settings,
            openai_cached_models=cached_openai if isinstance(cached_openai, list) else None,
        )
        probe_res = prov.probe_model(
            model=target_model,
            reasoning_effort=target_effort,
        )
        if target_provider == "codex":
            with self.operation, self.lock:
                self.codex = {
                    "state": "connected" if probe_res.ok else "error",
                    "checked_at": checked_at(),
                    "message": (
                        f"Đã thử model {probe_res.model} ({probe_res.latency_ms:.0f}ms): {probe_res.response_preview or 'OK'}"
                        if probe_res.ok
                        else probe_res.error
                    ),
                }
        snap = self.status()
        return redact_object(
            snap
            | {
                "ok": probe_res.ok,
                "provider": probe_res.provider,
                "model": probe_res.model,
                "latency_ms": probe_res.latency_ms,
                "response_preview": probe_res.response_preview,
                "error": probe_res.error,
            }
        )

    def run_command(
        self,
        command: str,
        *,
        context: dict | None = None,
        draft_key: str = "",
        offline: bool = False,
        provider: str = "",
        model: str = "",
    ) -> dict:
        cur_settings = self.settings()
        return redact_object(
            resolve_command(
                command,
                settings=cur_settings,
                context=context,
                draft_key=draft_key,
                offline=offline,
                provider_override=provider,
                model_override=model,
            )
        )

    def _probe_codex(self) -> dict:
        executable = find_codex_executable()
        result = {"state": "error", "checked_at": checked_at()}
        if not executable:
            return result | {
                "state": "missing_cli",
                "message": "Chưa tìm thấy Codex CLI trên PC này.",
            }
        try:
            with codex_process(executable, "login", "status") as process:
                try:
                    output, _ = process.communicate(timeout=12)
                except subprocess.TimeoutExpired:
                    return result | {
                        "message": "Codex phản hồi quá chậm. Chọn kiểm tra lại; chưa kết luận đã đăng xuất."
                    }
                text = output[:16384].decode("utf-8", errors="replace").casefold()
                if process.returncode == 0 and "logged in using chatgpt" in text:
                    return result | {
                        "state": "connected",
                        "auth_mode": "chatgpt",
                        "message": "Đã có phiên Codex / ChatGPT trên PC này. Chưa gửi ảnh hoặc kiểm tra hạn mức AI.",
                    }
                if process.returncode == 0:
                    return result | {
                        "state": "other_auth",
                        "message": "Codex đang dùng phương thức xác thực khác. Phiên hiện tại được giữ nguyên; chọn OpenAI API hoặc đổi tài khoản trực tiếp trong Codex.",
                    }
                if "not logged in" in text:
                    return result | {
                        "state": "signed_out",
                        "message": "Codex CLI chưa đăng nhập trên PC này.",
                    }
        except (OSError, subprocess.SubprocessError):
            pass
        return result | {
            "message": "Chưa xác minh được Codex. Kiểm tra CLI, mạng hoặc chính sách tài khoản; không hiển thị log xác thực."
        }

    def check_codex(self) -> dict:
        if not self.operation.acquire(blocking=False):
            raise ValueError("Đang kiểm tra kết nối AI. Chờ lượt hiện tại hoàn tất.")
        try:
            with self.lock:
                if self.login["state"] in ACTIVE_LOGIN:
                    return self.status()
            result = self._probe_codex()
            with self.lock:
                self.codex = result
                return self.status()
        finally:
            self.operation.release()

    def start_login(self) -> dict:
        self.check_codex()
        with self.lock:
            if (
                self.login["state"] in ACTIVE_LOGIN
                or self.codex["state"] == "connected"
            ):
                return self.status()
            if self.codex["state"] != "signed_out":
                raise ValueError(self.codex["message"])
            login_id = uuid4().hex
            self.stop_login = threading.Event()
            self.login = {
                "state": "starting",
                "id": login_id,
                "expires_at": time.time() + LOGIN_SECONDS,
                "message": "Đang yêu cầu mã đăng nhập từ Codex chính thức…",
            }
            self.worker = threading.Thread(
                target=self._login_worker,
                args=(login_id, self.stop_login),
                daemon=True,
            )
            self.worker.start()
            return self.status()

    def cancel_login(self, login_id: str) -> dict:
        with self.lock:
            if login_id != self.login["id"]:
                raise ValueError(
                    "Lượt đăng nhập đã thay đổi. Tải lại trạng thái trước khi hủy."
                )
            self.stop_login.set()
            return self.status()

    def has_active_login(self) -> bool:
        with self.lock:
            return bool(self.worker and self.worker.is_alive())

    def _login_worker(self, login_id: str, stop: threading.Event) -> None:
        deadline = time.monotonic() + LOGIN_SECONDS
        state, message = (
            "failed",
            "Đăng nhập chưa hoàn tất. Kiểm tra mạng và bật đăng nhập bằng mã thiết bị trong cài đặt bảo mật ChatGPT.",
        )
        try:
            executable = find_codex_executable()
            with codex_process(executable, "login", "--device-auth") as process:
                reader = threading.Thread(
                    target=self._read_challenge,
                    args=(process, login_id),
                    daemon=True,
                )
                reader.start()
                challenge_deadline = time.monotonic() + 30
                while process.poll() is None:
                    if stop.wait(0.2):
                        state, message = (
                            "cancelled",
                            "Đã hủy chờ đăng nhập. Không chạy lệnh đăng xuất Codex.",
                        )
                        break
                    with self.lock:
                        waiting_for_code = self.login["state"] == "starting"
                    if waiting_for_code and time.monotonic() >= challenge_deadline:
                        message = "Codex chưa cấp mã sau 30 giây. Kiểm tra mạng, cập nhật Codex CLI và bật đăng nhập bằng mã thiết bị trong ChatGPT rồi thử lại."
                        break
                    if time.monotonic() >= deadline:
                        state, message = (
                            "expired",
                            "Đã hết thời gian chờ. Chọn đăng nhập lại để lấy mã mới.",
                        )
                        break
                else:
                    if process.returncode == 0:
                        state, message = (
                            "succeeded",
                            "Đã hoàn tất đăng nhập; chọn Kiểm tra Codex để xác minh phiên.",
                        )
            reader.join(timeout=2)
        except (OSError, subprocess.SubprocessError):
            pass
        with self.lock:
            if self.login["id"] == login_id:
                self.login = {"state": state, "id": login_id, "message": message}
                self.codex = {
                    "state": "unchecked",
                    "checked_at": "",
                    "message": message,
                }

    def _read_challenge(self, process, login_id: str) -> None:
        output = ""
        try:
            while block := os.read(process.stdout.fileno(), 1024):
                output = (output + block.decode("utf-8", errors="replace"))[-16384:]
                challenge = device_challenge(output)
                if challenge:
                    with self.lock:
                        if (
                            self.login["id"] != login_id
                            or self.login["state"] not in ACTIVE_LOGIN
                        ):
                            return
                        self.login.update(
                            state="pending",
                            message="Mở trang OpenAI và nhập mã trên PC này để hoàn tất đăng nhập.",
                            **challenge,
                        )
        except (OSError, ValueError):
            return

    def save_api_key(self, value: str, *, key_name: str = "OPENAI_API_KEY") -> dict:
        allowed_keys = {"OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "GEMINI_API_KEY"}
        if key_name not in allowed_keys:
            raise ValueError("Loại khóa API chưa được hỗ trợ.")
        with self.operation, self.lock:
            CredentialStore().write(key_name, value)
            if key_name == "OPENAI_API_KEY":
                self._reset_api(
                    "Đã lưu khóa trong Windows Credential Manager của PC này. Chọn Kiểm tra API để xác minh."
                )
            return self.status()

    def delete_api_key(self, *, key_name: str = "OPENAI_API_KEY") -> dict:
        allowed_keys = {"OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "GEMINI_API_KEY"}
        if key_name not in allowed_keys:
            raise ValueError("Loại khóa API chưa được hỗ trợ.")
        with self.operation, self.lock:
            CredentialStore().delete(key_name)
            if key_name == "OPENAI_API_KEY":
                self._reset_api(
                    "Đã xóa khóa OpenAI trong Windows. Khóa từ biến môi trường, nếu có, vẫn do Windows quản lý."
                )
            return self.status()

    def _reset_api(self, message: str) -> None:
        self.api_key_digest = ""
        self.api = {
            "state": "unchecked",
            "credential_accepted": False,
            "quota_checked": False,
            "details": {},
            "checked_at": "",
            "message": message,
        }

    def check_api(self) -> dict:
        if not self.operation.acquire(blocking=False):
            raise ValueError("Đang kiểm tra kết nối AI. Chờ lượt hiện tại hoàn tất.")
        try:
            try:
                key_before = environment_key("OPENAI_API_KEY")
            except (CredentialError, OSError):
                key_before = ""
            result = check_connection("OPENAI_API_KEY").as_dict()
            with self.lock:
                self.api_key_digest = (
                    hashlib.sha256(key_before.encode()).hexdigest()
                    if key_before
                    else ""
                )
                self.api = result
                return self.status()
        finally:
            self.operation.release()
