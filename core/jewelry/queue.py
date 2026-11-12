from __future__ import annotations

import json
import os
import sqlite3
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .jobs import JewelryJobs
from .models import JewelryJob


class QueueRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    expected_revision: int = Field(ge=0)
    action: Literal["analyze", "build", "install"]
    native_template: str = ""
    projects_dir: str = ""

    @model_validator(mode="after")
    def validate_paths(self):
        if self.action == "build" and not self.native_template:
            raise ValueError("Dựng qua hàng đợi cần container CapCut PC trống")
        if self.action == "install" and not self.projects_dir:
            raise ValueError("Cài dự án cần chọn thư mục Projects của CapCut")
        if self.action != "build" and self.native_template:
            raise ValueError("Container chỉ dùng cho bước dựng")
        if self.action != "install" and self.projects_dir:
            raise ValueError("Thư mục Projects chỉ dùng cho bước cài dự án")
        for field in ("native_template", "projects_dir"):
            value = getattr(self, field)
            if value:
                path = Path(value.strip().strip('"')).expanduser()
                if not path.is_absolute() or not path.is_dir():
                    raise ValueError(
                        "Đường dẫn hàng đợi phải là thư mục tuyệt đối đang tồn tại"
                    )
                setattr(self, field, str(path.resolve()))
        return self


@contextmanager
def runner_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError(
                "Hàng đợi đang được cửa sổ/tiến trình khác xử lý"
            ) from error
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


class JewelryQueue:
    def __init__(self, jobs: JewelryJobs):
        self.jobs = jobs
        self.base = jobs.base
        self.lock_path = self.base.root / "jewelry_queue.lock"
        with self.base.connect() as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS jewelry_queue ("
                "id TEXT PRIMARY KEY, job_id TEXT NOT NULL, state TEXT NOT NULL, "
                "request TEXT NOT NULL, owner TEXT NOT NULL DEFAULT '', "
                "message TEXT NOT NULL DEFAULT '', created TEXT NOT NULL, updated TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS jewelry_queue_active_job "
                "ON jewelry_queue(job_id) WHERE state IN ('queued','running')"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS jewelry_queue_control ("
                "id INTEGER PRIMARY KEY CHECK(id=1), concurrency INTEGER NOT NULL, paused INTEGER NOT NULL)"
            )
            connection.execute(
                "INSERT OR IGNORE INTO jewelry_queue_control VALUES (1,1,1)"
            )

    @staticmethod
    def validate_job(request: QueueRequest, job: JewelryJob):
        if request.expected_revision != job.revision:
            raise ValueError("Tác vụ đã đổi phiên bản; chọn lại trước khi xếp hàng")
        allowed = {
            "analyze": job.state == "created"
            or job.state == "failed"
            and not job.plan_path,
            "build": job.state == "plan_ready",
            "install": job.state == "pc_review",
        }
        if not allowed[request.action]:
            raise ValueError(
                "Bước đã chọn chưa sẵn sàng; giữ nguyên trạng thái để kiểm tra, không tự chạy lại"
            )

    def add(self, requests: list[QueueRequest]) -> list[str]:
        if not requests or len(requests) > 500:
            raise ValueError("Chọn từ 1 đến 500 tác vụ để xếp hàng")
        if len({item.job_id for item in requests}) != len(requests):
            raise ValueError("Một tác vụ chỉ xuất hiện một lần trong lượt xếp hàng")
        identities = []
        with self.base.connect() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            for request in requests:
                row = connection.execute(
                    "SELECT data FROM jewelry_jobs WHERE id=?", (request.job_id,)
                ).fetchone()
                if row is None:
                    raise ValueError("Tác vụ không thuộc kho hiện tại")
                self.validate_job(request, JewelryJob.model_validate_json(row[0]))
                identity, now = uuid.uuid4().hex, self.base.now()
                try:
                    connection.execute(
                        "INSERT INTO jewelry_queue(id,job_id,state,request,message,created,updated) VALUES (?,?,'queued',?,?,?,?)",
                        (
                            identity,
                            request.job_id,
                            request.model_dump_json(),
                            "Chờ thực hiện bước đã chọn",
                            now,
                            now,
                        ),
                    )
                except sqlite3.IntegrityError as error:
                    raise ValueError(
                        "Tác vụ này đã có trong hàng đợi; mở Hàng đợi để xem"
                    ) from error
                identities.append(identity)
        return identities

    def snapshot(self) -> dict:
        with self.base.connect() as connection:
            control = connection.execute(
                "SELECT concurrency,paused FROM jewelry_queue_control WHERE id=1"
            ).fetchone()
            rows = connection.execute(
                "SELECT id,job_id,state,request,message,created,updated FROM jewelry_queue ORDER BY rowid"
            ).fetchall()
        return {
            "concurrency": control[0],
            "paused": bool(control[1]),
            "items": [
                {
                    "id": row[0],
                    "job_id": row[1],
                    "state": row[2],
                    "request": json.loads(row[3]),
                    "message": row[4],
                    "created": row[5],
                    "updated": row[6],
                }
                for row in rows
            ],
        }

    def configure(self, concurrency: int) -> None:
        if type(concurrency) is not int or not 1 <= concurrency <= 3:
            raise ValueError("Số tác vụ đồng thời từ 1 đến 3")
        with self.base.connect() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute(
                "SELECT 1 FROM jewelry_queue WHERE state='running' LIMIT 1"
            ).fetchone():
                raise ValueError(
                    "Chờ bước đang chạy hoàn tất trước khi đổi mức song song"
                )
            connection.execute(
                "UPDATE jewelry_queue_control SET concurrency=? WHERE id=1",
                (concurrency,),
            )

    def pause(self) -> None:
        with self.base.connect() as connection, connection:
            connection.execute("UPDATE jewelry_queue_control SET paused=1 WHERE id=1")

    def cancel(self, identities: list[str]) -> int:
        count = 0
        with self.base.connect() as connection, connection:
            for identity in identities:
                count += connection.execute(
                    "UPDATE jewelry_queue SET state='cancelled',message=?,updated=? WHERE id=? AND state='queued'",
                    (
                        "Đã bỏ khỏi hàng đợi; giữ nguyên tác vụ và nguồn",
                        self.base.now(),
                        identity,
                    ),
                ).rowcount
        return count

    def _claim(self, owner: str) -> dict | None:
        with self.base.connect() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute(
                "SELECT paused FROM jewelry_queue_control WHERE id=1"
            ).fetchone()[0]:
                return None
            row = connection.execute(
                "SELECT id,request FROM jewelry_queue WHERE state='queued' ORDER BY rowid LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            try:
                request = QueueRequest.model_validate_json(row[1])
            except ValueError as error:
                connection.execute(
                    "UPDATE jewelry_queue SET state='attention',message=?,updated=? WHERE id=?",
                    (self.jobs._safe_error(error), self.base.now(), row[0]),
                )
                connection.execute(
                    "UPDATE jewelry_queue_control SET paused=1 WHERE id=1"
                )
                return None
            connection.execute(
                "UPDATE jewelry_queue SET state='running',owner=?,message=?,updated=? WHERE id=?",
                (owner, "Đang chạy bước đã chọn; chưa xuất", self.base.now(), row[0]),
            )
            return {"id": row[0], "request": request}

    def _finish(self, identity: str, owner: str, state: str, message: str):
        with self.base.connect() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "UPDATE jewelry_queue SET state=?,message=?,updated=? WHERE id=? AND state='running' AND owner=?",
                (
                    state,
                    self.jobs._safe_error(ValueError(message)),
                    self.base.now(),
                    identity,
                    owner,
                ),
            )
            if state == "attention":
                connection.execute(
                    "UPDATE jewelry_queue_control SET paused=1 WHERE id=1"
                )

    def _execute(self, request: QueueRequest):
        self.validate_job(request, self.jobs.get(request.job_id))
        if request.action == "analyze":
            return self.jobs.analyze(
                request.job_id, expected_revision=request.expected_revision
            )
        if request.action == "build":
            return self.jobs.build(
                request.job_id,
                Path(request.native_template),
                expected_revision=request.expected_revision,
            )
        return self.jobs.install(
            request.job_id,
            Path(request.projects_dir),
            expected_revision=request.expected_revision,
        )

    def _worker(self, owner: str):
        try:
            while item := self._claim(owner):
                try:
                    result = self._execute(item["request"])
                    self._finish(item["id"], owner, "succeeded", result.message)
                except Exception as error:  # noqa: BLE001
                    self._finish(
                        item["id"], owner, "attention", self.jobs._safe_error(error)
                    )
                    return
        except Exception:
            self.pause()
            raise

    def run(self) -> dict:
        with runner_lock(self.lock_path):
            with self.base.connect() as connection, connection:
                connection.execute("BEGIN IMMEDIATE")
                recovered = connection.execute(
                    "UPDATE jewelry_queue SET state='attention',message=?,updated=? WHERE state='running'",
                    (
                        "Lượt chạy trước đã gián đoạn. Đọc trạng thái tác vụ/cache/dự án trước khi thử lại; chưa gửi lại API.",
                        self.base.now(),
                    ),
                ).rowcount
                connection.execute(
                    "UPDATE jewelry_queue_control SET paused=? WHERE id=1",
                    (int(bool(recovered)),),
                )
                concurrency = connection.execute(
                    "SELECT concurrency FROM jewelry_queue_control WHERE id=1"
                ).fetchone()[0]
            if not recovered:
                owner = uuid.uuid4().hex
                try:
                    with ThreadPoolExecutor(
                        max_workers=concurrency, thread_name_prefix="jewelry-queue"
                    ) as executor:
                        workers = [
                            executor.submit(self._worker, owner)
                            for _ in range(concurrency)
                        ]
                        for worker in workers:
                            worker.result()
                finally:
                    self.pause()
        return self.snapshot()
