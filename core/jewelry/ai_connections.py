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

from pydantic import BaseModel, ConfigDict, Field

from .connections import check_connection
from .credentials import CredentialError, CredentialStore
from .project import atomic_json, find_codex_executable
from .providers import environment_key
from .source_previews import child_process_guard

LOGIN_SECONDS = 15 * 60
ACTIVE_LOGIN = {"starting", "pending"}
DEVICE_URLS = {
    "https://auth.openai.com/codex/device",
    "https://chatgpt.com/codex/device",
}


class AIConnectionSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    provider: Literal["codex", "openai"] = "codex"
    api_model: str = Field(default="", max_length=160, pattern=r"^[A-Za-z0-9_.:/-]*$")


def checked_at() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def codex_environment() -> dict[str, str]:
    environment = os.environ.copy()
    for name in tuple(environment):
        if name.startswith(("OPENAI_", "AZURE_OPENAI_")) or name in {
            "CODEX_API_KEY",
            "CODEX_ACCESS_TOKEN",
            "CODEX_AUTH_TOKEN",
        }:
            environment.pop(name)
    environment["NO_COLOR"] = "1"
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
            process.stdout.close()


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
            return {
                "ok": True,
                "settings": self.settings().model_dump(),
                "codex": codex | {"installed": installed, "login": dict(self.login)},
                "api": dict(self.api)
                | {
                    "stored_in_windows": saved,
                    "configured_anywhere": configured,
                    "storage_error": storage_error,
                },
            }

    def save_settings(self, settings: AIConnectionSettings) -> dict:
        with self.lock:
            if self.login["state"] in ACTIVE_LOGIN:
                raise ValueError(
                    "Hoàn tất hoặc hủy lượt đăng nhập trước khi đổi kết nối."
                )
            self.status()
            model_changed = (
                settings.api_model and settings.api_model != self.settings().api_model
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

    def save_api_key(self, value: str) -> dict:
        with self.operation, self.lock:
            CredentialStore().write("OPENAI_API_KEY", value)
            self._reset_api(
                "Đã lưu khóa trong Windows Credential Manager của PC này. Chọn Kiểm tra API để xác minh."
            )
            return self.status()

    def delete_api_key(self) -> dict:
        with self.operation, self.lock:
            CredentialStore().delete("OPENAI_API_KEY")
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
