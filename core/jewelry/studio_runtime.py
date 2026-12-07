from __future__ import annotations

import os
import socket
import sys
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from sunny_workstation import VERSION
from sunny_workstation.common import atomic_json, read_json

PORTAL_URL = "https://barotool.indevs.in"
MODES = {"both", "content-host", "editor-local"}


def editor_home() -> Path:
    return Path(
        os.environ.get("SUNNY_EDITOR_HOME")
        or Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        / "SunnyTool"
    ).resolve()


def device_identity(root: Path) -> dict:
    from .editor_operations import file_lock

    path = root / "device.json"
    with file_lock(root / "device.lock", timeout=5):
        result = read_json(path, {})
        if not result.get("device_id"):
            result = {"device_id": uuid4().hex}
            atomic_json(path, result)
    return {"device_id": result["device_id"], "device_name": socket.gethostname()}


def register_editor_instance(studio) -> None:
    studio.runtime_identity = device_identity(studio.store_root / "runtime")
    studio.instance = os.environ.get("SUNNY_SERVER_INSTANCE") or uuid4().hex
    if studio.mode != "editor-local" or os.name != "nt":
        return
    from sunny_workstation.local_editor import process_identity

    process = process_identity(os.getpid())
    atomic_json(
        studio.store_root / "runtime/editor-instance.json",
        {
            "pid": os.getpid(),
            "instance": studio.instance,
            "device_id": studio.runtime_identity["device_id"],
            "workspace": str(studio.workspace),
            "python": sys.executable,
            "image": process["image"],
            "process_created": process["process_created"],
        },
    )


def configure_editor_environment(home: Path | None = None) -> Path:
    root = (home or editor_home()).resolve()
    settings = read_json(root / "settings.json", {})
    defaults = {
        "SUNNY_EDITOR_HOME": str(root),
        "SUNNY_STUDIO_MODE": "editor-local",
        "SUNNY_STUDIO_STORE_ROOT": str(root / "data/agent_jobs"),
        "DRAFT_AI_ARTIFACT_DIR": str(root / "data"),
        "SUNNY_SOURCE_CATALOG_ROOT": str(root / "data/source_catalog"),
        "SUNNY_STUDIO_CONFIG_ROOT": str(root / "config"),
        "DRAFT_AI_CUSTOM_SFX_ROOT": str(root / "data/sfx_library"),
        "SUNNY_MIX_REFERENCE": str(root / "data/mix_reference.json"),
    }
    for key, value in defaults.items():
        os.environ.setdefault(key, value)
    for key, field in (
        ("SUNNY_PROJECT_ROOT", "project_root"),
        ("SUNNY_CONTENT_URL", "content_url"),
    ):
        if field in settings:
            os.environ[key] = str(settings[field])
    root.mkdir(parents=True, exist_ok=True)
    return root


def runtime_status(studio) -> dict:
    builds = 0
    for path in studio.build_tasks.folder.glob("*.json"):
        task = read_json(path, {})
        builds += task.get("status") not in {
            "success",
            "partial",
            "failed",
            "interrupted",
        }
    identity = getattr(studio, "runtime_identity", None) or device_identity(
        studio.store_root / "runtime"
    )
    return {
        "ok": True,
        "application": "SunnyTool",
        "runtime_schema": 1,
        "mode": studio.mode,
        "role": studio.role,
        "version": VERSION,
        "pid": os.getpid(),
        "instance": getattr(
            studio, "instance", os.environ.get("SUNNY_SERVER_INSTANCE", "")
        ),
        "local_execution": studio.mode == "editor-local",
        "web_bridge_schema": 1 if studio.mode == "editor-local" else 0,
        "active_builds": builds,
        "portal_url": PORTAL_URL,
        "content_url": os.environ.get("SUNNY_CONTENT_URL", ""),
        **identity,
    }


def allows_request(mode: str, path: str, method: str) -> bool:
    if mode != "both" and path.startswith("/api/editor/workstation/"):
        return False
    if path in {"/api/health", "/api/runtime", "/api/editor/server-health"}:
        return True
    if mode == "content-host":
        if path == "/api/editor/product-scope/intent" and method == "POST":
            return True
        return not path.startswith(("/api/editor/", "/api/sources/"))
    if mode == "editor-local" and path.startswith("/api/content/"):
        allowed_content_posts = {
            "/api/content/run-daily-scan",
            "/api/content/submit-single",
            "/api/content/update-script",
            "/api/content/attach-audio",
            "/api/content/submit-batch",
            "/api/content/delete",
            "/api/content/check-tiktok-draft",
            "/api/content/set-production-mode",
        }
        return (
            method != "POST"
            or path in allowed_content_posts
            or path.startswith("/api/content/tts/")
        )
    return True


def content_url() -> str:
    value = os.environ.get("SUNNY_CONTENT_URL", "").strip()
    parsed = urlsplit(value)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        return PORTAL_URL + "/content"
    return value
