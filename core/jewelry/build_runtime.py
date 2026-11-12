from __future__ import annotations

import json
import re
import threading
import time
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from pydantic import Field, field_validator, model_validator

from .build_sources import matching_sources, source_requirements
from .editor_operations import file_lock, workflow_lock
from .jobs import JewelryJobs
from .project import LOCAL_ZONE, ProjectModel, ProjectT, atomic_json, fingerprint

TERMINAL_TASKS = {"success", "partial", "failed", "interrupted"}


class BuildCommand(ProjectModel):
    project_root: str = Field(default="", max_length=1000)
    production_date: date
    content_ids: list[str] = Field(min_length=1, max_length=100)
    strict_sku_match: bool = Field(default=True, strict=True)
    smart_audio_trim: bool = Field(default=False, strict=True)
    override_pacing: bool = False
    override_transitions: bool = False
    min_shot_sec: float = Field(default=2.8, ge=0.3, le=30)
    target_shot_sec: float = Field(default=3.8, ge=0.3, le=30)
    max_shot_sec: float = Field(default=5, ge=0.3, le=30)
    selected_transitions: list[str] = Field(default_factory=list, max_length=50)
    fallback_confirmed: bool = Field(default=False, strict=True)

    @field_validator("content_ids")
    @classmethod
    def unique_contents(cls, values):
        if any(not isinstance(v, str) or not v or len(v) > 80 for v in values):
            raise ValueError("Danh sách hồ sơ không hợp lệ.")
        return list(dict.fromkeys(values))

    @model_validator(mode="after")
    def valid_pacing(self):
        if (
            self.override_pacing
            and not self.min_shot_sec <= self.target_shot_sec <= self.max_shot_sec
        ):
            raise ValueError(
                "Nhịp cắt cần theo thứ tự: ngắn nhất ≤ mục tiêu ≤ dài nhất."
            )
        return self


class BuildStart(BuildCommand):
    request_id: str = Field(pattern=r"^[0-9a-f-]{32,36}$")
    confirmation_key: str = Field(pattern=r"^[0-9a-f]{32}$")


def build_preflight(studio, data: dict) -> dict:
    command = BuildCommand.model_validate(data)
    project = studio.project(command.project_root)
    day = command.production_date.isoformat()
    packets = {
        p["content_id"]: p
        for p in project.contents()
        if p.get("production_date") == day
    }
    scan = project.load_daily_scan(day)
    request = SimpleNamespace(production_date=day, source_policy="prefer_same_day")
    library = SimpleNamespace(project=project)
    rows = []
    for cid in command.content_ids:
        packet = packets.get(cid)
        row = {
            "content_id": cid,
            "state": "blocked",
            "count": 0,
            "title": (packet or {}).get("title")
            or (packet or {}).get("audio_name")
            or cid,
        }
        try:
            if packet is None:
                raise ValueError("Hồ sơ không thuộc ngày đang chọn hoặc đã bị gỡ.")
            if packet.get("has_audio") is False:
                raise ValueError("Hồ sơ đang chờ audio.")
            content = project.content(cid)
            sku_id, method, hint = JewelryJobs._resolve_target_sku_for_script(
                library,
                request,
                content["script"],
                cid,
                allow_empty_sku=command.strict_sku_match,
            )
            fallback = method.startswith("fallback_")
            row.update(sku_id=sku_id, fallback=fallback, script_product_hint=hint)
            if fallback and command.strict_sku_match:
                raise ValueError(
                    "Chưa xác định nguồn đúng SKU. Cần gán SKU và bổ sung nguồn trước."
                )
            daily = next(
                (
                    s
                    for s in (scan or {}).get("items", [])
                    if s.get("content_id") == cid
                ),
                None,
            )
            required = source_requirements(project, sku_id, content["script"], daily)
            row["required_attributes"] = required.values
            items = matching_sources(project, sku_id, required.values, day)
            if not items:
                names = {"color": "Màu", "quality": "Hạng", "condition": "Tình trạng"}
                labels = " · ".join(
                    f"{names.get(k, k)}: {v}" for k, v in required.values.items()
                )
                raise ValueError(
                    f"Chưa có clip đúng SKU/thuộc tính/ngày quay. {labels}"
                )
            row.update(
                state="warning" if fallback else "ready",
                sku_id=sku_id,
                required_attributes=required.values,
                count=len({p["sha256"] for p in items}),
                pool_seconds=round(
                    sum(int(p.get("duration_us", 0)) for p in items) / 1e6, 1
                ),
                fallback=fallback,
                script_product_hint=hint,
                detail=f"{len(items)} clip khớp; thời lượng và phân bổ được kiểm tra tiếp khi lập kế hoạch.",
                script_hash=content["script_hash"],
                audio_hash=content.get("audio_hash", ""),
            )
        except (OSError, ValueError) as error:
            reason = str(error)
            missing = re.match(r"^\[THIẾU_SKU:([^\]]+)\]\s*(.*)$", reason)
            row["detail"] = missing.group(2) if missing else reason
            if missing:
                row["missing_product_name"] = missing.group(1)
        rows.append(row)
    inventory = [
        (
            p.get("sha256"),
            p.get("sku_id"),
            p.get("attributes"),
            p.get("shoot_date"),
            p.get("duration_us"),
        )
        for p in project.broll_metadata_index().get("items", [])
    ]
    settings_fingerprint = studio.settings.load().fingerprint()
    version = fingerprint(
        {
            "rows": rows,
            "inventory": inventory,
            "skus": project.skus(),
            "settings": settings_fingerprint,
        }
    )
    return {
        "ok": True,
        "project_root": str(project.root),
        "production_date": day,
        "items": rows,
        "ready_count": sum(r["state"] != "blocked" for r in rows),
        "blocked_count": sum(r["state"] == "blocked" for r in rows),
        "fallback_count": sum(r["state"] == "warning" for r in rows),
        "revision": version,
        "settings_fingerprint": settings_fingerprint,
    }


class ConfirmationStore:
    def __init__(self):
        self.items: dict[str, dict] = {}
        self.lock = threading.RLock()

    def issue(self, scope: str, kind: str, binding: dict) -> str:
        with self.lock:
            now = time.monotonic()
            self.items = {k: v for k, v in self.items.items() if v["expires"] > now}
            if len(self.items) >= 256:
                self.items.pop(next(iter(self.items)))
            key = uuid4().hex
            self.items[key] = {
                "scope": scope,
                "kind": kind,
                "binding": binding,
                "expires": now + 300,
            }
            return key

    def read(self, key: str, scope: str, kind: str) -> dict:
        with self.lock:
            item = self.items.get(key)
            if (
                not item
                or item["scope"] != scope
                or item["kind"] != kind
                or item["expires"] <= time.monotonic()
            ):
                raise ValueError(
                    "Xác nhận hết hạn hoặc khác thao tác. Xem lại thông tin mới."
                )
            return dict(item["binding"])

    def consume(self, key: str) -> None:
        with self.lock:
            self.items.pop(key, None)


class BuildTasks:
    def __init__(self, studio):
        self.studio = studio
        self.folder = studio.store_root / "build_tasks"
        self.folder.mkdir(exist_ok=True)
        self.lock = threading.RLock()
        self.recover_interrupted()

    def recover_interrupted(self):
        for path in self.folder.glob("*.json"):
            task = json.loads(path.read_text(encoding="utf-8"))
            if task["status"] in TERMINAL_TASKS:
                continue
            try:
                with workflow_lock(Path(task["project_root"])):
                    projects = list((task.get("report") or {}).get("projects", []))
                    for row in task["items"]:
                        if not row.get("job_id"):
                            if row["state"] != "blocked":
                                row.update(
                                    state="failed",
                                    message="Dừng khi máy chủ khởi động lại.",
                                )
                            continue
                        try:
                            job = self.studio.jobs.get(row["job_id"])
                        except ValueError:
                            row.update(
                                state="failed",
                                message="Không còn bản ghi tác vụ để xác nhận; kiểm tra lịch sử trước khi dựng lại.",
                            )
                            continue
                        if job.state in {
                            "pc_review",
                            "ready_wait_export",
                            "export_requested",
                            "exported",
                        }:
                            row["state"] = "success"
                            if not any(p["job_id"] == job.job_id for p in projects):
                                ver = job.verification or {}
                                projects.append(
                                    {
                                        "job_id": job.job_id,
                                        "content_id": job.content_id,
                                        "draft_name": Path(job.project_path).name,
                                        "nas_draft_path": ver.get(
                                            "nas_draft_path", job.project_path
                                        ),
                                        "local_draft_path": ver.get(
                                            "local_draft_path", ""
                                        ),
                                        "summary": ver.get("auto_plan_summary", {}),
                                    }
                                )
                        elif job.state != "excluded":
                            self.studio.jobs.fail_build_job(
                                job.job_id,
                                "Lượt dựng bị gián đoạn khi máy chủ khởi động lại.",
                            )
                            row.update(
                                state="failed",
                                message="Dừng khi máy chủ khởi động lại.",
                            )
                    report = {
                        **(task.get("report") or {}),
                        "timestamp": task["created_at"],
                        "updated_at": datetime.now(LOCAL_ZONE).isoformat(),
                        "batch_id": task.get("batch_id", "-"),
                        "production_date": task["production_date"],
                        "status": "interrupted",
                        "projects": projects,
                        "built_count": len(projects),
                        "requested_count": len(task["items"]),
                        "step_logs": task.get("logs", []),
                    }
                    task.update(
                        status="interrupted",
                        report=report,
                        error="Máy chủ đã khởi động lại. Giữ các dự án đã tạo; kiểm tra rồi thử lại hồ sơ còn lại.",
                    )
                    if projects or task.get("batch_id"):
                        from .build_history import save_history

                        save_history(
                            self.studio, ProjectT(task["project_root"]), report
                        )
                    atomic_json(path, task)
            except ValueError:
                continue

    def list(self, root: str, *, limit: int | None = 20) -> list[dict]:
        root = str(ProjectT(root or self.studio.default_project_root).root)
        records = [
            json.loads(p.read_text(encoding="utf-8"))
            for p in self.folder.glob("*.json")
        ]
        ordered = sorted(
            (t for t in records if t["project_root"] == root),
            key=lambda t: t["created_at"],
            reverse=True,
        )
        return ordered[:limit] if limit else ordered

    def get(self, task_id: str) -> dict:
        if len(task_id) != 32 or any(c not in "0123456789abcdef" for c in task_id):
            raise ValueError("Mã lượt dựng không hợp lệ.")
        return json.loads((self.folder / f"{task_id}.json").read_text(encoding="utf-8"))

    def submit(self, command: BuildStart, scope: str) -> dict:
        data = command.model_dump(
            mode="json", exclude={"request_id", "confirmation_key"}
        )
        root = str(
            ProjectT(command.project_root or self.studio.default_project_root).root
        )
        data["project_root"] = root
        digest = fingerprint(data)
        with file_lock(self.folder / ".registry.lock"):
            tasks = self.list(root, limit=None)
            for task in tasks:
                if task["request_id"] == command.request_id:
                    if task["command_hash"] != digest:
                        raise ValueError("Mã yêu cầu đã dùng cho lựa chọn khác.")
                    return {"ok": True, "task": task, "reused": True}
            for task in tasks:
                if task["status"] not in TERMINAL_TASKS:
                    raise ValueError(
                        "Dự án đang có lượt dựng. Xem tiến độ hiện tại thay vì tạo lô trùng."
                    )
            binding = self.studio.workflow_confirmations.read(
                command.confirmation_key, scope, "build"
            )
            report = build_preflight(self.studio, data)
            quoted = dict(data)
            quoted.pop("fallback_confirmed", None)
            if binding != {
                "command": fingerprint(quoted),
                "revision": report["revision"],
            }:
                raise ValueError(
                    "Nguồn, cấu hình hoặc lựa chọn đã thay đổi; kiểm tra nguồn lại trước khi dựng."
                )
            if report["ready_count"] == 0:
                raise ValueError("Chưa có hồ sơ đủ nguồn để lập kế hoạch.")
            if report["fallback_count"] and not command.fallback_confirmed:
                raise ValueError(
                    "Cần xác nhận cụ thể các SKU dự phòng trong bảng kiểm tra nguồn."
                )
            task_id = uuid4().hex
            now = datetime.now(LOCAL_ZONE).isoformat()
            task = {
                "task_id": task_id,
                "request_id": command.request_id,
                "command_hash": digest,
                "project_root": root,
                "production_date": command.production_date.isoformat(),
                "created_at": now,
                "updated_at": now,
                "status": "running",
                "phase": "queued",
                "items": [
                    {**r, "state": "queued" if r["state"] != "blocked" else "blocked"}
                    for r in report["items"]
                ],
                "logs": [],
                "result": None,
            }
            atomic_json(self.folder / f"{task_id}.json", task)
            self.studio.workflow_confirmations.consume(command.confirmation_key)
            threading.Thread(
                target=self._run,
                args=(task_id, data | {"_preflight_revision": report["revision"]}),
                daemon=True,
            ).start()
        return {"ok": True, "task": task, "reused": False}

    def _run(self, task_id: str, data: dict):
        def progress(event: dict):
            with self.lock:
                task = self.get(task_id)
                task["updated_at"] = datetime.now(LOCAL_ZONE).isoformat()
                if event.get("message"):
                    task["logs"] = (task["logs"] + [event["message"]])[-300:]
                if event.get("phase"):
                    task["phase"] = event["phase"]
                if event.get("batch_id"):
                    task["batch_id"] = event["batch_id"]
                for assignment in event.get("jobs", []):
                    for row in task["items"]:
                        if row["content_id"] == assignment["content_id"]:
                            row["job_id"] = assignment["job_id"]
                if event.get("content_id"):
                    for row in task["items"]:
                        if row["content_id"] == event["content_id"]:
                            row.update(
                                {
                                    k: v
                                    for k, v in event.items()
                                    if k in {"state", "message", "job_id", "phase"}
                                }
                            )
                if event.get("report"):
                    task["report"] = event["report"]
                atomic_json(self.folder / f"{task_id}.json", task)

        try:
            result = self.studio.auto_build_capcut(data, progress=progress)
            task = self.get(task_id)
            task.update(
                status=result["build_report"]["status"],
                result={
                    k: v
                    for k, v in result.items()
                    if k in {"ok", "batch_id", "build_report", "nas_delivery_dir"}
                },
            )
        except (OSError, ValueError, RuntimeError) as error:
            task = self.get(task_id)
            task.update(status="failed", error=str(error))
        except Exception:  # noqa: BLE001
            task = self.get(task_id)
            task.update(
                status="failed",
                error="Lượt dựng gặp lỗi nội bộ; xem nhật ký và giữ nguyên các bản đã tạo.",
            )
        for row in task["items"]:
            if row["state"] not in {"success", "failed", "blocked"}:
                row.update(
                    state="failed",
                    message=task.get("error")
                    or "Lượt dựng đã dừng trước khi hoàn tất hồ sơ này.",
                )
        if task["status"] == "failed" and any(
            r["state"] == "success" for r in task["items"]
        ):
            task["status"] = "partial"
        task["updated_at"] = datetime.now(LOCAL_ZONE).isoformat()
        atomic_json(self.folder / f"{task_id}.json", task)
