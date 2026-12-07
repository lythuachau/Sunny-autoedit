from __future__ import annotations

import json
import os
import shutil
from urllib.parse import urlsplit

from sunny_workstation.common import atomic_json, read_json

from .studio_runtime import editor_home, runtime_status
from .support_prompts import support_prompt


def handle_local_editor(studio, handler, *, post=False) -> bool:
    path = urlsplit(handler.path).path
    if not path.startswith("/api/editor/local/"):
        return False
    if studio.mode != "editor-local":
        handler._send_json(
            409,
            {
                "ok": False,
                "code": "EDITOR_LOCAL_REQUIRED",
                "error": "Mở Editor Local trên PC đang sử dụng.",
            },
        )
        return True
    handler._check_editor_origin(navigation=not post)
    from .workstation_hub import workstation_hub

    hub = workstation_hub(studio)
    action = path.removeprefix("/api/editor/local/")
    data = {}
    if post:
        length = int(handler.headers.get("Content-Length", "0"))
        if (
            not 0 < length <= 8192
            or handler.headers.get("Content-Type", "").split(";")[0]
            != "application/json"
            or handler.headers.get("Transfer-Encoding")
        ):
            raise ValueError("Thao tác cần JSON tối đa 8 KB.")
        data = json.loads(handler.rfile.read(length))
        if not isinstance(data, dict):
            raise ValueError("Nội dung yêu cầu chưa hợp lệ.")
    if not post and action == "status":
        result = runtime_status(studio) | {
            "update": hub.updates.status(),
            "editor_url": studio.local_url + "/editor",
            "preferences": {
                "project_root": studio.default_project_root,
                "content_url": os.environ.get("SUNNY_CONTENT_URL", ""),
            },
        }
    elif post and action == "check":
        from .capcut_env import check_capcut_environment

        result = {
            "ok": True,
            "environment": check_capcut_environment(),
            "dependencies": {
                name: bool(shutil.which(name)) for name in ("ffmpeg", "ffprobe")
            },
            "runtime": runtime_status(studio),
        }
    elif post and action in {"update/prepare", "update/apply"}:
        result = (
            hub.updates.prepare() if action.endswith("prepare") else hub.updates.apply()
        )
    elif post and action == "prompt":
        result = support_prompt(
            str(data.get("kind", "repair")),
            {"mode": studio.mode, "version": runtime_status(studio)["version"]},
        )
    elif post and action == "retry-publish":
        from pathlib import Path

        from .capcut_env import default_capcut_drafts_dir
        from .editor_operations import workflow_lock
        from .handoff_service import READY_STATES
        from .project import ProjectT

        job = studio.jobs.get(str(data.get("job_id", "")))
        project = ProjectT(studio.jobs.request(job.batch_id).project_root)
        with studio.lock, workflow_lock(project.root):
            job = studio.jobs.get(job.job_id)
            verification = job.verification
            local = Path(verification.get("local_draft_path") or ".").resolve()
            nas = Path(verification.get("nas_draft_path") or ".").resolve()
            if (
                job.revision != data.get("expected_revision")
                or job.state not in READY_STATES
                or verification.get("nas_sync_status") != "pending"
            ):
                raise ValueError(
                    "Lượt dựng đã đổi hoặc không còn chờ NAS. Tải lại kết quả."
                )
            if (
                not local.is_relative_to(default_capcut_drafts_dir().resolve())
                or not local.is_dir()
                or not nas.is_relative_to(project.delivery.resolve())
                or nas.exists()
            ):
                raise ValueError(
                    "Kiểm tra lại thư mục PC/NAS. Giữ nguyên bản đã có, chưa ghi đè."
                )
            result = {
                "ok": True,
                "result": studio.jobs.sync_pc_to_nas(job.job_id, expected_revision=""),
                "message": "Đã gửi bản draft cục bộ lên NAS.",
            }
            wb = getattr(studio, "capcut_workbench", None) or getattr(
                studio, "workbench", None
            )
            if wb is not None and hasattr(wb, "invalidate_discovery_cache"):
                wb.invalidate_discovery_cache(str(project.root))
    elif post and action == "preferences":
        settings_path = editor_home() / "settings.json"
        settings = read_json(settings_path, {})
        if "content_url" in data:
            value = str(data["content_url"]).strip()
            parsed = urlsplit(value)
            if value and (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError(
                    "Nhập địa chỉ Content HTTP/HTTPS, không chứa mật khẩu hoặc query."
                )
            settings["content_url"] = value
            os.environ["SUNNY_CONTENT_URL"] = value
        if "project_root" in data:
            project = studio.project(str(data["project_root"]))
            settings["project_root"] = str(project.root)
            studio.default_project_root = str(project.root)
            os.environ["SUNNY_PROJECT_ROOT"] = str(project.root)
        atomic_json(settings_path, settings)
        result = {"ok": True, "message": "Đã lưu kết nối trên PC này."}
    else:
        handler._send_json(
            404, {"ok": False, "error": "Thao tác Editor Local chưa được hỗ trợ."}
        )
        return True
    handler._send_json(200, result)
    return True
