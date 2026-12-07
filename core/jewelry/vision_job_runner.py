from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from pydantic import TypeAdapter

from .immutable_folders import (
    FolderConflict,
    FolderInvalid,
    FolderUnavailable,
    ImmutableFolders,
)
from .vision import (
    VisionApproval,
    VisionExecutionError,
    VisionProvider,
    VisionService,
    local_folder,
    remaining_seconds,
)
from .vision_jobs import (
    JobEvent,
    JobMode,
    JobSnapshot,
    JobUsageReceipt,
    TransportProof,
    VisionJobStore,
    failure_event,
)
from .visual_memory import (
    MAX_JSON_BYTES,
    VisionMemoryClient,
    bounded_bytes,
    checked_frame,
)
from .visual_models import (
    Identifier,
    VisionInput,
    VisionObservation,
    VisionReply,
    VisionTask,
    VisionUsage,
)


@dataclass(frozen=True)
class QueueResult:
    key: str
    task: VisionTask
    phase: str
    mode: str
    created: bool = False
    pending_sync: bool = False


class VisionJobRunner:
    def __init__(
        self,
        jobs: VisionJobStore,
        memory: VisionMemoryClient,
        local: Path,
        worker_id: str,
    ):
        self.jobs = jobs
        self.memory = memory
        self.local = ImmutableFolders(local_folder(local), "VISION_JOB_OUTBOX_V1")
        self.worker_id = TypeAdapter(Identifier).validate_python(worker_id)

    def enqueue(
        self, request: VisionInput, approval: VisionApproval | None, mode: JobMode
    ) -> QueueResult:
        request = VisionInput.model_validate(request)
        mode = TypeAdapter(JobMode).validate_python(mode)
        if (mode == "simulation") != request.recipe.model.startswith("t06_fixture_"):
            raise FolderInvalid("Không dùng lẫn nguồn trí nhớ giả lập với chế độ thật.")
        key = request.cache_key()
        current = self.jobs.get(key)
        if current is not None:
            if current.event.grant.mode != mode:
                raise FolderConflict("Khóa này đã thuộc chế độ thực thi khác.")
            return self.result(current)
        reused = self.memory.pull(request)
        if reused is not None:
            return QueueResult(key, reused.task, "terminal", mode)
        if approval is None:
            raise FolderInvalid("Đọc nguồn mới cần xác nhận đầu vào và giới hạn.")
        current, created = self.jobs.enqueue(request, approval, mode)
        return self.result(current, created=created)

    @staticmethod
    def result(
        current: JobSnapshot, *, created: bool = False, pending_sync: bool = False
    ) -> QueueResult:
        return QueueResult(
            current.event.key,
            current.task,
            current.event.phase,
            current.event.grant.mode,
            created,
            pending_sync,
        )

    def outbox(self, current: JobSnapshot) -> Path:
        if current.event.worker_token is None:
            raise FolderInvalid("Chưa có worker để lưu kết quả cục bộ.")
        return self.local.checked_path(
            self.local.root / current.event.key[:24] / current.event.worker_token[:24]
        )

    def _save_usage(self, current: JobSnapshot, usage: VisionUsage) -> None:
        receipt = JobUsageReceipt(
            key=current.event.key,
            worker_token=current.event.worker_token,
            task_id=current.task.task_id,
            mode=current.event.grant.mode,
            received_at=datetime.now(UTC),
            usage=usage,
        )
        self.local._publish_directory(
            self.outbox(current) / "receipt",
            [("usage.json", receipt.model_dump_json().encode())],
        )

    def _sync_usage(self, current: JobSnapshot) -> None:
        if current.event.worker_token is None:
            return
        path = self.local.checked_path(self.outbox(current) / "receipt" / "usage.json")
        try:
            receipt = JobUsageReceipt.model_validate_json(
                bounded_bytes(path, MAX_JSON_BYTES)
            )
        except FileNotFoundError:
            return
        if (
            receipt.key != current.event.key
            or receipt.worker_token != current.event.worker_token
            or receipt.task_id != current.task.task_id
            or receipt.mode != current.event.grant.mode
        ):
            raise FolderInvalid("Biên nhận cục bộ không thuộc worker hiện tại.")
        self.jobs.publish_usage(receipt)

    def _save_candidate(
        self, current: JobSnapshot, candidate: JobEvent, frames: tuple[Path, ...] = ()
    ) -> None:
        payload = [("event.json", candidate.model_dump_json().encode())]
        evidence = candidate.observation.input.frames if candidate.observation else []
        if len(evidence) != len(frames):
            raise FolderInvalid("Kết quả cục bộ chưa đủ ảnh bằng chứng.")
        payload.extend(
            (f"frame_{i:02d}.jpg", checked_frame(path, frame.media.sha256))
            for i, (path, frame) in enumerate(zip(frames, evidence, strict=True), 1)
        )
        self.local._publish_directory(self.outbox(current) / "candidate", payload)

    def _candidate(
        self, current: JobSnapshot
    ) -> tuple[JobEvent, tuple[Path, ...]] | None:
        if current.event.worker_token is None:
            return None
        folder = self.local.checked_path(self.outbox(current) / "candidate")
        try:
            data = bounded_bytes(folder / "event.json", MAX_JSON_BYTES)
        except FileNotFoundError:
            return None
        candidate = JobEvent.model_validate_json(data)
        if (
            candidate.key != current.event.key
            or candidate.grant != current.event.grant
            or candidate.worker_token != current.event.worker_token
            or candidate.worker_id != current.event.worker_id
            or candidate.deadline_at != current.event.deadline_at
            or candidate.task.task_id != current.task.task_id
            or candidate.task.input != current.task.input
            or candidate.task.started_at != current.task.started_at
            or candidate.phase not in {"publishing", "terminal"}
        ):
            raise FolderInvalid("Kết quả cục bộ không thuộc lượt đã nhận.")
        frames = (
            tuple(
                self.local.checked_path(folder / f"frame_{i:02d}.jpg")
                for i in range(1, len(candidate.observation.input.frames) + 1)
            )
            if candidate.observation
            else ()
        )
        evidence = candidate.observation.input.frames if candidate.observation else []
        for path, frame in zip(frames, evidence, strict=True):
            checked_frame(path, frame.media.sha256)
        if {p.name for p in folder.iterdir()} != {
            "event.json",
            *(p.name for p in frames),
        }:
            raise FolderInvalid("Outbox có nội dung chưa hỗ trợ.")
        return candidate, frames

    def run(
        self,
        key: str,
        service: VisionService,
        preparation_id: str,
        provider: VisionProvider,
    ) -> QueueResult:
        current = self.jobs.required(key)
        if current.event.phase != "queued":
            return self.result(self.reconcile(key))
        deadline = time.monotonic() + current.task.limits.timeout_seconds
        try:
            prepared = service.load(preparation_id, deadline)
            if prepared.input.cache_key() != key:
                raise VisionExecutionError("source_changed")
            if (
                prepared.input.recipe != provider.recipe()
                or getattr(provider, "execution_mode", "live")
                != current.event.grant.mode
            ):
                raise VisionExecutionError("unsupported_model")
            service.registry.verify(
                prepared.input.source.media.media_id,
                prepared.input.source.media.sha256,
                deadline,
            )
            expires = datetime.now(UTC) + timedelta(seconds=remaining_seconds(deadline))
            current, owned = self.jobs.claim(key, self.worker_id, expires)
            if not owned:
                return self.result(current)
        except (TimeoutError, subprocess.TimeoutExpired):
            return self.result(self.jobs.fail(current, "timeout"))
        except VisionExecutionError as error:
            return self.result(self.jobs.fail(current, error.failure.code))
        except (ValueError, FileNotFoundError):
            return self.result(self.jobs.fail(current, "source_changed"))

        usage = None
        try:
            self.local._publish_directory(
                self.outbox(current) / "dispatch",
                [("claim.json", current.event.model_dump_json().encode())],
            )
            latest = self.jobs.required(key)
            if latest.fingerprint != current.fingerprint:
                return self.result(self.reconcile(key))
            remaining_seconds(deadline)
            response = provider.read(prepared, deadline)
            if response.usage is not None:
                usage = VisionUsage.model_validate(response.usage)
                self._save_usage(current, usage)
            remaining_seconds(deadline)
            reply = VisionReply.model_validate(response.reply)
            proof = TransportProof.model_validate(response.proof)
            service.registry.verify(
                prepared.input.source.media.media_id,
                prepared.input.source.media.sha256,
                deadline,
            )
            if service.load(preparation_id, deadline).input != prepared.input:
                raise VisionExecutionError("source_changed")
            observation = VisionObservation(
                observation_id=f"obs_{uuid4().hex[:16]}",
                revision=1,
                task_id=current.task.task_id,
                created_at=datetime.now(UTC),
                input=prepared.input,
                reply=reply,
            )
            candidate = JobEvent.model_validate(
                current.event.model_dump()
                | {
                    "phase": "publishing",
                    "previous": current.fingerprint,
                    "task": VisionTask.model_validate(
                        current.task.model_dump()
                        | {
                            "revision": current.task.revision + 1,
                            "usage": usage,
                        }
                    ),
                    "observation": observation,
                    "proof": proof,
                }
            )
            self._save_candidate(current, candidate, tuple(prepared.frames))
        except (TimeoutError, subprocess.TimeoutExpired):
            self._save_candidate(current, failure_event(current, "timeout", usage))
        except VisionExecutionError as error:
            self._save_candidate(
                current, failure_event(current, error.failure.code, usage)
            )
        except (FolderConflict, FolderUnavailable):
            return self.result(current, pending_sync=True)
        except (ValueError, TypeError, AttributeError):
            self._save_candidate(
                current, failure_event(current, "invalid_response", usage)
            )
        except OSError:
            self._save_candidate(
                current, failure_event(current, "network_error", usage)
            )
        try:
            return self.result(self.reconcile(key))
        except FolderUnavailable:
            return self.result(current, pending_sync=True)

    def reconcile(self, key: str) -> JobSnapshot:
        current = self.jobs.required(key)
        self._sync_usage(current)
        if current.event.phase == "terminal":
            return current
        if current.event.phase == "publishing":
            return self._finish(current)
        local = self._candidate(current)
        if local is None:
            return self.jobs.recover_expired(key)
        candidate, frames = local
        if current.event.phase == "cancel_requested":
            try:
                return self.jobs.fail(current, "interrupted", candidate.task.usage)
            except FolderConflict:
                return self.jobs.required(key)
        try:
            current = self.jobs.append(candidate, current, frames)
        except FolderConflict:
            return self.jobs.required(key)
        if current.event.phase == "publishing":
            return self._finish(current)
        return current

    def _finish(self, current: JobSnapshot) -> JobSnapshot:
        publication = current.event
        try:
            self.memory.shared.publish(
                publication.ready_task(),
                publication.observation,
                current.frames(publication),
                self.worker_id,
            )
        except FolderConflict:
            saved = self.memory.shared.read(publication.observation.input)
            if (
                saved is None
                or saved.observation.fingerprint()
                != publication.observation.fingerprint()
            ):
                raise
            self.memory.shared.publish(
                publication.ready_task(),
                publication.observation,
                current.frames(publication),
                self.worker_id,
            )
        return self.jobs.finish_ready(current)
