from __future__ import annotations

import subprocess
import threading
import time

from requests import RequestException

from .studio_runtime import runtime_status


class RuntimeReadiness:
    def __init__(self, studio):
        self.studio = studio
        self.lock = threading.Lock()
        self.running = False
        self.checked_at = float("-inf")
        self.result = {"state": "checking"}

    def status(self) -> dict:
        with self.lock:
            ttl = 300 if self.result["state"] == "verified" else 60
            if not self.running and time.monotonic() - self.checked_at >= ttl:
                self.running = True
                threading.Thread(target=self._check_release, daemon=True).start()
            release = dict(self.result)
        return runtime_status(self.studio) | {"release": release}

    def _check_release(self) -> None:
        from .workstation_hub import workstation_hub

        try:
            kind = "editor" if self.studio.mode == "editor-local" else "server"
            release = workstation_hub(self.studio).updates.releases.check(kind=kind)
            result = {"state": "verified", "latest_version": release["version"]}
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            subprocess.SubprocessError,
            RequestException,
        ):
            result = {
                "state": "unverified",
                "code": "NAS_RELEASE_CHECK_FAILED"
                if self.studio.mode == "editor-local"
                else "GITHUB_RELEASE_CHECK_FAILED",
                "message": "Kiểm tra kho cập nhật NAS qua web nội bộ; không cần đăng nhập GitHub."
                if self.studio.mode == "editor-local"
                else "Kiểm tra quyền đọc bản phát hành GitHub trên máy chạy dịch vụ.",
            }
        with self.lock:
            self.result = result
            self.checked_at = time.monotonic()
            self.running = False


def readiness_status(studio) -> dict:
    with studio.lock:
        if not hasattr(studio, "runtime_readiness"):
            studio.runtime_readiness = RuntimeReadiness(studio)
        readiness = studio.runtime_readiness
    return readiness.status()
