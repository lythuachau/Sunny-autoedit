from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from uuid import uuid4

from sunny_workstation import VERSION
from sunny_workstation.common import atomic_json, extract_archive, read_json
from sunny_workstation.nas_releases import NasReleases
from sunny_workstation.updater import validate_release


class ServerUpdates:
    def __init__(self, hub):
        self.hub = hub
        self.kind = (
            "editor"
            if getattr(hub.studio, "mode", "both") == "editor-local"
            else "server"
        )
        self.label = "Editor trên PC này" if self.kind == "editor" else "máy Content"
        self.root = hub.root / "server_updates"
        self.root.mkdir(exist_ok=True)
        self.releases = (
            NasReleases(self.root) if self.kind == "editor" else hub.releases
        )
        self.state_file = self.root / "state.json"
        self.active_file = hub.studio.store_root / "server_active.json"
        self.lock = threading.Lock()
        self.maintenance = False
        self.active_requests = 0

    def status(self):
        result = read_json(
            self.state_file,
            {
                "state": "idle",
                "message": f"{self.label} giữ bản hiện tại. Chọn kiểm tra để tải bản phát hành mới.",
            },
        )
        return {
            k: result[k] for k in ("state", "message", "version", "at") if k in result
        }

    def save(self, state, message, **extra):
        atomic_json(
            self.state_file,
            {"state": state, "message": message, "at": time.time(), **extra},
        )

    def prepare(self):
        with self.lock:
            state = read_json(self.state_file, {})
            if (
                state.get("state") in {"preparing", "activating"}
                and time.time() - state.get("at", 0) < 1800
            ):
                raise ValueError("Máy chủ đang chuẩn bị hoặc chuyển phiên bản.")
            self.save(
                "preparing",
                f"Đang tải và kiểm tra {self.label} từ {'NAS' if self.kind == 'editor' else 'GitHub'}; bản đang chạy vẫn phục vụ bình thường.",
            )
            threading.Thread(target=self._prepare, daemon=True).start()
        return {"ok": True, "update": self.status()}

    def _prepare(self):
        try:
            release = self.releases.check(kind=self.kind)
            if tuple(map(int, release["version"].split("."))) <= tuple(
                map(int, VERSION.split("."))
            ):
                self.save(
                    "current",
                    f"{self.label} đã ở phiên bản mới nhất đã phát hành.",
                    version=VERSION,
                )
                return
            self.releases.stage(release)
            destination = (
                self.root / "versions" / (release["version"] + "-" + uuid4().hex[:12])
            )
            destination.parent.mkdir(exist_ok=True)
            extract_archive(
                self.releases.asset_path(release["sha256"]), destination, code=True
            )
            validate_release(destination, kind=self.kind, version=release["version"])
            python = destination / ".venv/Scripts/python.exe"
            with (self.root / "prepare.log").open("w", encoding="utf-8") as log:
                for command in (
                    [sys.executable, "-m", "venv", str(destination / ".venv")],
                    [
                        str(python),
                        "-m",
                        "pip",
                        "--isolated",
                        "install",
                        "--only-binary=:all:",
                        "--index-url",
                        "https://pypi.org/simple",
                        "-r",
                        str(destination / "requirements.lock.txt"),
                    ],
                    [str(python), "-m", "pip", "check"],
                    [
                        str(python),
                        "-B",
                        "-c",
                        "from core.jewelry.web_studio import StudioWebServer; from core.jewelry.draft import mate_library; mate_library(); print('ready')",
                    ],
                ):
                    subprocess.run(
                        command,
                        cwd=destination,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        timeout=900,
                        check=True,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
            self.save(
                "ready",
                "Bản mới đã kiểm tra trong môi trường riêng. Chọn Chuyển phiên bản khi cả nhóm đã ngừng thao tác.",
                version=release["version"],
                workspace=str(destination),
                python=str(python),
            )
        except Exception as exc:  # noqa: BLE001
            self.save("failed", "Chưa chuyển bản máy chủ: " + str(exc)[:600])

    def apply(self):
        with self.lock, self.hub.lock:
            state = read_json(self.state_file, {})
            if state.get("state") != "ready":
                raise ValueError("Chuẩn bị và kiểm tra bản máy chủ trước khi chuyển.")
            if tuple(map(int, state["version"].split("."))) <= tuple(
                map(int, VERSION.split("."))
            ):
                raise ValueError(
                    "Gói đã chuẩn bị không mới hơn bản đang chạy. Chọn kiểm tra bản mới trước khi cập nhật."
                )
            self.maintenance = True
            try:
                if self.active_requests:
                    raise ValueError(
                        "Máy chủ còn thao tác đang chạy. Chờ hoàn tất rồi chuyển phiên bản."
                    )
                with self.hub.studio.sources.lock:
                    if self.hub.studio.sources.running:
                        raise ValueError(
                            "Còn lượt chuyển/phân loại video đang chạy; chờ gửi NAS hoàn tất trước khi cập nhật."
                        )
                from .studio_runtime import runtime_status

                if runtime_status(self.hub.studio)["active_builds"]:
                    raise ValueError(
                        "Còn lượt dựng đang chạy; chờ hoàn tất trước khi cập nhật."
                    )
                with self.hub.connect() as db:
                    if db.execute(
                        "SELECT id FROM tasks WHERE state IN ('queued','running') LIMIT 1"
                    ).fetchone():
                        raise ValueError(
                            "Còn tác vụ máy trạm; chờ hoàn tất trước khi cập nhật máy chủ."
                        )
                if self.hub.studio.speech.has_active_tasks():
                    raise ValueError(
                        "Còn tác vụ giọng đọc; chờ hoàn tất trước khi chuyển."
                    )
                if self.hub.studio.ai_connections.has_active_login():
                    raise ValueError(
                        "Còn lượt đăng nhập Codex; hoàn tất hoặc hủy trước khi cập nhật Editor."
                    )
                workspace = Path(state["workspace"]).resolve()
                if not workspace.is_relative_to((self.root / "versions").resolve()):
                    raise ValueError("Bản máy chủ nằm ngoài thư mục phiên bản.")
                old = self.hub.studio
                from .material_catalog import CATALOG_PATH
                from .mix import DEFAULT_MIX_REFERENCE

                environment = {
                    "SUNNY_MATERIAL_CATALOG": str(CATALOG_PATH),
                    "SUNNY_MIX_REFERENCE": str(DEFAULT_MIX_REFERENCE),
                    "DRAFT_AI_ARTIFACT_DIR": str(old.store_root.parent),
                    "DRAFT_AI_CUSTOM_SFX_ROOT": os.environ.get(
                        "DRAFT_AI_CUSTOM_SFX_ROOT", str(old.workspace / "sfx_library")
                    ),
                    "SUNNY_STUDIO_CONFIG_ROOT": os.environ.get(
                        "SUNNY_STUDIO_CONFIG_ROOT", str(old.workspace / "config")
                    ),
                    "SUNNY_STUDIO_STORE_ROOT": str(old.store_root),
                    "SUNNY_PROJECT_ROOT": str(old.default_project_root),
                    "SUNNY_CONTENT_PORT": os.environ.get("SUNNY_CONTENT_PORT", "8781"),
                    "SUNNY_EDITOR_PORT": os.environ.get("SUNNY_EDITOR_PORT", "8782"),
                    "SUNNY_WORKSTATION_PORT": str(
                        self.hub.server.server_port if self.hub.server else 8783
                    ),
                    "SUNNY_STUDIO_MODE": old.mode,
                    "SUNNY_EDITOR_HOME": os.environ.get("SUNNY_EDITOR_HOME", ""),
                    "SUNNY_SOURCE_CATALOG_ROOT": os.environ.get(
                        "SUNNY_SOURCE_CATALOG_ROOT",
                        str(old.store_root / "source_catalog"),
                    ),
                    "SUNNY_CONTENT_URL": os.environ.get("SUNNY_CONTENT_URL", ""),
                    "SUNNY_HEALTH_PORT": str(old.actual_port),
                }
                if old.mode == "editor-local":
                    environment.pop("SUNNY_PROJECT_ROOT", None)
                    environment.pop("SUNNY_CONTENT_URL", None)
                configuration = {
                    "pid": os.getpid(),
                    "new": {
                        "workspace": str(workspace),
                        "python": state["python"],
                        "version": state["version"],
                    },
                    "old": {
                        "workspace": str(old.workspace),
                        "python": sys.executable,
                        "version": VERSION,
                    },
                    "env": environment,
                    "state_file": str(self.state_file),
                    "active_file": str(self.active_file),
                }
                runner = self.root / "server_update_runner.py"
                shutil.copy2(old.workspace / "scripts/server_update_runner.py", runner)
                config_path = self.root / "transition.json"
                atomic_json(config_path, configuration)
                self.save(
                    "activating",
                    "Đang chuyển phiên bản máy chủ; trang sẽ tự kết nối lại.",
                    version=state["version"],
                )
                subprocess.Popen(
                    [sys.executable, str(runner), str(config_path)],
                    cwd=self.root,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception:
                self.maintenance = False
                raise
        return {
            "ok": True,
            "message": "Đang chuyển bản máy chủ. Giữ trang mở để kết nối lại.",
        }


def dispatch_updated_server(store_root: Path):
    if os.environ.get("SUNNY_SERVER_DISPATCHED") == "1":
        return
    active = read_json(store_root / "server_active.json", {})
    if not active:
        return
    workspace = Path(active["workspace"]).resolve()
    base = (store_root / "workstations/server_updates/versions").resolve()
    if (
        not workspace.is_relative_to(base)
        or not Path(active["python"]).resolve().is_relative_to(workspace)
        or not (workspace / "core/jewelry/web_studio.py").is_file()
    ):
        raise ValueError(
            "Bản máy chủ đã chọn chưa hợp lệ; kiểm tra server_active.json."
        )
    os.chdir(workspace)
    dispatch_env = dict(active.get("env", {}))
    if (
        dispatch_env.get("SUNNY_STUDIO_MODE", os.environ.get("SUNNY_STUDIO_MODE"))
        == "editor-local"
    ):
        dispatch_env.pop("SUNNY_PROJECT_ROOT", None)
        dispatch_env.pop("SUNNY_CONTENT_URL", None)
    env = os.environ.copy() | dispatch_env | {"SUNNY_SERVER_DISPATCHED": "1"}
    os.execve(
        active["python"], [active["python"], "-B", "-m", "core.jewelry.web_studio"], env
    )
