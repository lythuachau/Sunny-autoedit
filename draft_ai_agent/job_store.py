from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from .schemas import StyleId


JobState = Literal["created", "preparing", "awaiting_captions", "caption_processing", "awaiting_agent", "planning", "ready", "applying", "completed", "needs_review", "failed"]
ARTIFACT_NAMES = {"context.json", "decisions.json", "preview.json", "result.json", "caption_request.json", "caption_raw.json", "caption_plan.json", "caption_stage_baseline.json"}
ARTIFACT_NAMES |= {"repair_scan.json", "repair_request.json", "repair_binding.json", "repair_raw.json", "repair_preview.json", "repair_result.json"}
ARTIFACT_NAMES |= {"sentence_context.json", "sentence_decisions.json", "sentence_preview.json", "sentence_result.json"}


class JobCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft: str = Field(min_length=1)
    style_id: StyleId
    instruction: str = Field(default="", max_length=16000)
    output_path: str | None = None
    caption_only: bool = False


class AgentJob(BaseModel):
    job_id: str
    state: JobState
    source_draft_path: str
    style_id: StyleId
    instruction: str
    output_path: str
    created_at: str
    updated_at: str
    revision: int = 0
    message: str = ""
    context_path: str = ""
    plan_path: str = ""
    plan_fingerprint: str = ""
    result_path: str = ""
    apply_started: bool = False
    verification: dict[str, Any] = Field(default_factory=dict)
    configuration: dict[str, Any] = Field(default_factory=dict)
    profile_revision: int = 0
    confirmed_configuration: str = ""
    source_snapshot_id: str = ""
    baseline_snapshot_id: str = ""
    initial_ai_snapshot_id: str = ""
    review_status: str = "not_ready"
    subtitle_status: str = "not_checked"
    caption_request_fingerprint: str = ""
    subtitle_plan_fingerprint: str = ""
    caption_only: bool = False
    caption_workspace_path: str = ""
    caption_snapshot_id: str = ""
    caption_repair: bool = False
    caption_binding_fingerprint: str = ""
    sentence_subtitles: bool = False


class JobStore:
    def __init__(self, root: Path):
        self.root = root
        self.path = root / "jobs.sqlite3"

    @contextmanager
    def connect(self):
        self.root.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            connection.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, updated TEXT NOT NULL, data TEXT NOT NULL)")
            connection.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL, at TEXT NOT NULL, message TEXT NOT NULL)")
            connection.commit()
            yield connection
        finally:
            connection.close()

    @staticmethod
    def now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

    def folder(self, job_id: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{32}", job_id):
            raise ValueError("job_id không hợp lệ")
        return self.root / job_id

    def create(self, source: str, request: JobCreateRequest) -> AgentJob:
        job_id = uuid4().hex
        suffix = "SUBTITLE_SPLIT" if request.caption_only else "AI_" + request.style_id.value.removeprefix("channel_")
        output = Path(request.output_path).expanduser().resolve() if request.output_path else Path(source).with_name(
            f"{Path(source).name}_{suffix}_{job_id[:8]}"
        )
        if output == Path(source) or Path(source) in output.parents or output.exists():
            raise ValueError("Đường dẫn clone phải là thư mục mới, nằm ngoài draft nguồn")
        job = AgentJob(job_id=job_id, state="created", source_draft_path=source,
                       style_id=request.style_id, instruction=request.instruction, output_path=str(output),
                       caption_only=request.caption_only,
                       created_at=self.now(), updated_at=self.now(), message="Đã nhận mục tiêu từ chat")
        with self.connect() as connection, connection:
            connection.execute("INSERT INTO jobs VALUES (?, ?, ?)", (job_id, job.updated_at, job.model_dump_json()))
            self._event(connection, job_id, job.message)
        return job

    def get(self, job_id: str) -> AgentJob:
        self.folder(job_id)
        with self.connect() as connection:
            row = connection.execute("SELECT data FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise FileNotFoundError(f"Không tìm thấy tác vụ {job_id}")
        return AgentJob.model_validate_json(row[0])

    def list(self, limit: int = 30) -> list[AgentJob]:
        with self.connect() as connection:
            rows = connection.execute("SELECT data FROM jobs ORDER BY updated DESC, id DESC LIMIT ?", (max(1, min(limit, 100)),)).fetchall()
        return [AgentJob.model_validate_json(row[0]) for row in rows]

    def transition(self, job_id: str, allowed: set[str], state: JobState, message: str, expected_revision: int | None = None, **updates) -> AgentJob:
        self.folder(job_id)
        message = self._safe_message(message)
        with self.connect() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT data FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                raise FileNotFoundError(job_id)
            job = AgentJob.model_validate_json(row[0])
            if expected_revision is not None and job.revision != expected_revision:
                raise ValueError("Tác vụ đã thay đổi; tải lại trước khi cập nhật")
            if job.state not in allowed:
                raise ValueError(f"Tác vụ đang ở trạng thái {job.state}; thao tác bị chặn để tránh chạy trùng")
            if state in {"preparing", "planning", "applying", "caption_processing"} and job.apply_started:
                raise ValueError("Tác vụ đã bắt đầu ghi clone. Kiểm tra kết quả hiện có; không tự chạy lại thao tác ghi")
            job = AgentJob.model_validate({**job.model_dump(), **updates, "state": state, "message": message,
                                           "updated_at": self.now(), "revision": job.revision + 1})
            connection.execute("UPDATE jobs SET updated=?, data=? WHERE id=?", (job.updated_at, job.model_dump_json(), job_id))
            self._event(connection, job_id, message)
        return job

    def event(self, job_id: str, message: str) -> None:
        self.folder(job_id)
        with self.connect() as connection, connection:
            self._event(connection, job_id, message)

    def events(self, job_id: str, after: int = 0) -> list[dict]:
        self.folder(job_id)
        with self.connect() as connection:
            rows = connection.execute("SELECT id, at, message FROM events WHERE job_id=? AND id>? ORDER BY id LIMIT 500", (job_id, after)).fetchall()
        return [{"id": row[0], "at": row[1], "message": row[2]} for row in rows]

    def write_artifact(self, job_id: str, name: str, value) -> str:
        if name not in ARTIFACT_NAMES:
            raise ValueError("Tên artifact không hợp lệ")
        folder = self.folder(job_id)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / name
        temporary = target.with_suffix(".tmp")
        payload = value.model_dump(mode="json") if hasattr(value, "model_dump") else value
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(target)
        return str(target)

    def read_artifact(self, job_id: str, name: str) -> dict:
        if name not in ARTIFACT_NAMES - {"decisions.json"}:
            raise ValueError("Tên artifact không hợp lệ")
        return json.loads((self.folder(job_id) / name).read_text(encoding="utf-8"))

    def _event(self, connection, job_id: str, message: str) -> None:
        connection.execute("INSERT INTO events(job_id, at, message) VALUES (?, ?, ?)", (job_id, self.now(), self._safe_message(message)))

    @staticmethod
    def _safe_message(message: str) -> str:
        value = re.sub(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,;]+", r"\1[REDACTED]", str(message))
        return re.sub(r"(?i)(?:sk-[a-z0-9_+\-/=]{8,}|fe_[a-z0-9_+\-/=]{8,})", "[REDACTED]", value)[:6000]
