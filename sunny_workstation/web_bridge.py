from __future__ import annotations

import ctypes
import hashlib
import hmac
import re
import secrets
import threading
import time
from collections.abc import Callable
from pathlib import Path

from .common import atomic_json, exclusive, read_json

ORIGIN = "https://barotool.indevs.in"
SCHEMA = 1
GRANT_TTL = 60
APPROVAL_TTL = 15 * 60
NONCE = re.compile(r"[a-f0-9]{32}")


def confirm_pc() -> bool:
    if not hasattr(ctypes, "windll"):
        return False
    return (
        ctypes.windll.user32.MessageBoxW(
            None,
            "Cho phép https://barotool.indevs.in mở Editor trên PC này trong 15 phút?\n\n"
            "Dựng và draft vẫn nằm trên PC này. Website khác không được kết nối.\n"
            "Cài đặt, cập nhật và các thao tác dựng vẫn cần bạn chủ động xác nhận.",
            "SunnyTool · Xác nhận kết nối web với PC",
            0x4 | 0x20 | 0x100 | 0x10000,
        )
        == 6
    )


def grant_folder(home: Path) -> Path:
    folder = home / "data/web-bridge"
    if folder.is_symlink() or (hasattr(folder, "is_junction") and folder.is_junction()):
        raise ValueError("Thư mục xác nhận web cần được kiểm tra trên PC.")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def consume_grant(home: Path, capability: str, *, instance: str, port: int) -> str:
    if not re.fullmatch(r"[a-f0-9]{32}\.[a-f0-9]{64}", capability):
        raise ValueError(
            "Xác nhận web không hợp lệ. Bấm Kiểm tra PC này để kết nối lại."
        )
    nonce = capability.split(".", 1)[0]
    folder = grant_folder(home)
    path = folder / (nonce + ".json")
    with exclusive(folder / "grants.lock"):
        value = read_json(path, {})
        now = time.time()
        if (
            value.get("schema") != SCHEMA
            or value.get("origin") != ORIGIN
            or value.get("instance") != instance
            or value.get("port") != port
            or not instance
            or not 0 <= now - value.get("created_at", 0) <= GRANT_TTL
            or now > value.get("expires_at", 0)
            or not hmac.compare_digest(
                str(value.get("digest", "")),
                hashlib.sha256(capability.encode("ascii")).hexdigest(),
            )
        ):
            raise ValueError(
                "Xác nhận đã hết hạn hoặc thuộc phiên khác. Kết nối lại PC."
            )
        path.unlink()
    return nonce


class BridgeBroker:
    def __init__(
        self,
        home: Path,
        start: Callable[[], dict],
        confirm: Callable[[], bool] = confirm_pc,
    ):
        self.home = home
        self.start = start
        self.confirm = confirm
        self.lock = threading.Lock()
        self.sessions: dict[str, dict] = {}
        self.approved_until = 0.0
        self.prompt_open = False
        self.last_request = 0.0

    def status(self) -> dict:
        return {"schema": SCHEMA, "can_resume": time.time() < self.approved_until}

    def authorize(self, nonce: str) -> dict:
        if not isinstance(nonce, str) or not NONCE.fullmatch(nonce):
            raise ValueError("Mã phiên kết nối không hợp lệ.")
        with self.lock:
            now = time.time()
            self.sessions = {
                key: value
                for key, value in self.sessions.items()
                if now - value["created_at"] < 180 or value["state"] == "pending"
            }
            if nonce in self.sessions:
                return self.session(nonce, locked=True)
            if (
                self.prompt_open
                or len(self.sessions) >= 8
                or now - self.last_request < 2
            ):
                raise ValueError(
                    "Đang chờ xác nhận trên PC. Đóng hộp thoại cũ rồi thử lại."
                )
            self.last_request = now
            self.sessions[nonce] = {"state": "pending", "created_at": now}
            self.prompt_open = True
        threading.Thread(target=self._approve, args=(nonce,), daemon=True).start()
        return {"ok": True, "state": "pending"}

    def _approve(self, nonce: str) -> None:
        try:
            approved = time.time() < self.approved_until or self.confirm()
            if not approved:
                self.sessions[nonce]["state"] = "denied"
                return
            if time.time() - self.sessions[nonce]["created_at"] > 120:
                raise ValueError("Xác nhận hết hạn. Bấm Kiểm tra PC này để thử lại.")
            report = self.start()
            if report.get("web_bridge_schema") != SCHEMA:
                raise ValueError("Editor đang chạy cần cập nhật để dùng giao diện web.")
            capability = nonce + "." + secrets.token_hex(32)
            now = time.time()
            folder = grant_folder(self.home)
            with exclusive(folder / "grants.lock"):
                for old in folder.glob("*.json"):
                    if NONCE.fullmatch(old.stem) and now - old.stat().st_mtime > 180:
                        old.unlink()
                atomic_json(
                    folder / (nonce + ".json"),
                    {
                        "schema": SCHEMA,
                        "origin": ORIGIN,
                        "instance": report["instance"],
                        "port": 8782,
                        "created_at": now,
                        "expires_at": now + GRANT_TTL,
                        "digest": hashlib.sha256(
                            capability.encode("ascii")
                        ).hexdigest(),
                    },
                )
            with self.lock:
                self.approved_until = now + APPROVAL_TTL
                self.sessions[nonce].update(
                    state="ready", capability=capability, expires_at=now + GRANT_TTL
                )
        except (OSError, ValueError, RuntimeError, KeyError):
            with self.lock:
                self.sessions[nonce].update(
                    state="error",
                    error="Chưa mở được Editor đúng phiên bản trên PC này. Dùng Sửa lỗi bằng AI hoặc cập nhật tool rồi thử lại.",
                )
        finally:
            self.prompt_open = False

    def session(self, nonce: str, *, locked: bool = False) -> dict:
        if not isinstance(nonce, str) or not NONCE.fullmatch(nonce):
            raise ValueError("Mã phiên kết nối không hợp lệ.")
        if not locked:
            with self.lock:
                return self.session(nonce, locked=True)
        value = self.sessions.get(nonce)
        if not value or time.time() - value["created_at"] > 180:
            return {"ok": True, "state": "expired"}
        if value["state"] == "ready":
            if time.time() >= value["expires_at"]:
                return {"ok": True, "state": "expired"}
            return {"ok": True, "state": "ready", "capability": value["capability"]}
        return {key: value[key] for key in ("state", "error") if key in value} | {
            "ok": True
        }
