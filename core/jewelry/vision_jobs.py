from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, Self
from uuid import uuid4

from pydantic import AwareDatetime, Field, TypeAdapter, model_validator

from .immutable_folders import (
    FolderConflict,
    FolderInvalid,
    FolderUnavailable,
    ImmutableFolders,
)
from .vision import VisionApproval
from .visual_memory import MAX_JSON_BYTES, bounded_bytes, checked_frame
from .visual_models import (
    ContentHash,
    Identifier,
    ObservationReference,
    VisionFailure,
    VisionInput,
    VisionObservation,
    VisionTask,
    VisionUsage,
    VisualModel,
    VisualRecord,
)

JobMode = Literal["simulation", "live"]
JobPhase = Literal["queued", "running", "cancel_requested", "publishing", "terminal"]


class TransportProof(VisualModel):
    image_hashes: list[ContentHash] = Field(min_length=1, max_length=6)
    completed_turns: int = Field(ge=1, le=1)
    tool_calls: int = Field(ge=0, le=0)


class JobGrant(VisualRecord):
    record_type: Literal["vision_job_grant"] = "vision_job_grant"
    approval: VisionApproval
    mode: JobMode


class JobUsageReceipt(VisualRecord):
    record_type: Literal["vision_job_usage"] = "vision_job_usage"
    key: ContentHash
    worker_token: Identifier
    task_id: Identifier
    mode: JobMode
    received_at: AwareDatetime
    usage: VisionUsage


class JobEvent(VisualRecord):
    record_type: Literal["vision_job_event"] = "vision_job_event"
    key: ContentHash
    grant: JobGrant
    phase: JobPhase
    task: VisionTask
    previous: ContentHash | None
    worker_id: Identifier | None = None
    worker_token: Identifier | None = None
    deadline_at: AwareDatetime | None = None
    observation: VisionObservation | None = None
    proof: TransportProof | None = None

    @model_validator(mode="after")
    def validate_event(self) -> Self:
        if (
            self.key != self.task.input.cache_key()
            or self.key != self.grant.approval.input_key
            or self.task.approval_id != self.grant.approval.approval_id
            or self.task.limits != self.grant.approval.limits
        ):
            raise ValueError("Yêu cầu/giới hạn chưa khớp tác vụ đã chốt.")
        if (self.grant.mode == "simulation") != self.task.input.recipe.model.startswith(
            "t06_fixture_"
        ):
            raise ValueError("Recipe giả lập và chế độ thật phải tách riêng.")
        if (self.task.revision == 1) != (self.previous is None):
            raise ValueError("Nhật ký cần fingerprint của đúng phiên bản trước.")
        if self.task.invocations_used:
            if (
                self.worker_id is None
                or self.worker_token is None
                or self.deadline_at is None
            ):
                raise ValueError("Lượt đã nhận cần worker và hạn thời gian.")
            if (
                not self.task.started_at
                < self.deadline_at
                <= self.task.started_at
                + timedelta(seconds=self.task.limits.timeout_seconds)
            ):
                raise ValueError("Hạn worker vượt phạm vi đã duyệt.")
        elif any(
            value is not None
            for value in [self.worker_id, self.worker_token, self.deadline_at]
        ):
            raise ValueError("Chưa nhận chạy thì không gắn worker.")
        if self.phase == "queued":
            if self.task.state != "queued" or self.task.revision != 1:
                raise ValueError("Chờ nhận việc cần trạng thái queued ban đầu.")
        elif self.phase == "terminal":
            if self.task.state in {"queued", "running", "reused"}:
                raise ValueError("Tác vụ chưa kết thúc.")
        elif self.task.state != "running":
            raise ValueError("Pha thực thi cần trạng thái running.")
        if self.phase == "publishing":
            if self.observation is None or self.proof is None:
                raise ValueError("Chốt kết quả cần quan sát và bằng chứng.")
            if (
                not self.task.started_at
                <= self.observation.created_at
                <= self.deadline_at
            ):
                raise ValueError("Phản hồi đã quá hạn phân tích.")
            if self.proof.image_hashes != [
                f.media.sha256 for f in self.observation.input.frames
            ]:
                raise ValueError("Gói kết quả không khớp ảnh đã kiểm chứng.")
            self.ready_task().validate_result(self.observation)
        elif self.observation is not None or self.proof is not None:
            raise ValueError("Quan sát chỉ lưu trong gói chốt kết quả.")
        return self

    def ready_task(self, finished_at: datetime | None = None) -> VisionTask:
        if self.observation is None:
            raise FolderInvalid("Chưa có gói kết quả để đối chiếu.")
        return VisionTask.model_validate(
            self.task.model_dump()
            | {
                "revision": self.task.revision + 1,
                "state": "ready",
                "finished_at": finished_at or datetime.now(UTC),
                "result": ObservationReference(
                    observation_id=self.observation.observation_id,
                    revision=self.observation.revision,
                    fingerprint=self.observation.fingerprint(),
                ),
            }
        )


@dataclass(frozen=True)
class JobSnapshot:
    folder: Path
    history: tuple[JobEvent, ...]

    @property
    def event(self) -> JobEvent:
        return self.history[-1]

    @property
    def task(self) -> VisionTask:
        return self.event.task

    @property
    def fingerprint(self) -> str:
        return self.event.fingerprint()

    @property
    def publication(self) -> JobEvent | None:
        return next(
            (event for event in self.history if event.phase == "publishing"), None
        )

    def frames(self, event: JobEvent) -> tuple[Path, ...]:
        if event.phase != "publishing":
            return ()
        return tuple(
            self.folder / f"r{event.task.revision:06d}" / f"frame_{i:02d}.jpg"
            for i in range(1, len(event.observation.input.frames) + 1)
        )


def validate_transition(previous: JobEvent, current: JobEvent) -> None:
    transitions = {
        "queued": {"running", "terminal"},
        "running": {"cancel_requested", "publishing", "terminal"},
        "cancel_requested": {"terminal"},
        "publishing": {"terminal"},
        "terminal": set(),
    }
    if (
        current.phase not in transitions[previous.phase]
        or current.task.revision != previous.task.revision + 1
        or current.previous != previous.fingerprint()
        or current.key != previous.key
        or current.grant != previous.grant
        or current.task.task_id != previous.task.task_id
        or current.task.created_at != previous.task.created_at
        or current.task.input != previous.task.input
    ):
        raise FolderInvalid("Nhật ký chuyển trạng thái chưa hợp lệ.")
    if previous.task.invocations_used and (
        current.worker_id != previous.worker_id
        or current.worker_token != previous.worker_token
        or current.deadline_at != previous.deadline_at
        or current.task.invocations_used != previous.task.invocations_used
        or current.task.started_at != previous.task.started_at
    ):
        raise FolderInvalid("Worker/hạn mức đã đổi giữa lượt thực thi.")
    if previous.task.usage is not None and current.task.usage != previous.task.usage:
        raise FolderInvalid("Mức dùng đã nhận không được ghi mất hoặc đổi.")
    if (
        previous.phase == "queued"
        and current.phase == "terminal"
        and current.task.invocations_used
    ):
        raise FolderInvalid("Tác vụ chưa chạy không được gán lượt dịch vụ.")
    if current.task.state == "cancelled" and previous.phase != "queued":
        raise FolderInvalid("Đã gửi yêu cầu cần giữ trạng thái chưa xác minh khi dừng.")
    if current.task.state == "ready":
        if previous.phase != "publishing":
            raise FolderInvalid("Ready cần có gói công bố trước đó.")
        current.task.validate_result(previous.observation)


def failure_event(
    current: JobSnapshot, code: str, usage: VisionUsage | None = None
) -> JobEvent:
    if current.event.phase == "cancel_requested":
        code = "interrupted"
    state = (
        "unverified"
        if current.task.invocations_used
        and code in {"timeout", "network_error", "interrupted"}
        else "failed"
    )
    task = VisionTask.model_validate(
        current.task.model_dump()
        | {
            "revision": current.task.revision + 1,
            "state": state,
            "finished_at": datetime.now(UTC),
            "failure": VisionFailure(code=code),
            "usage": usage if usage is not None else current.task.usage,
        }
    )
    return JobEvent.model_validate(
        current.event.model_dump()
        | {
            "phase": "terminal",
            "task": task,
            "previous": current.fingerprint,
            "observation": None,
            "proof": None,
        }
    )


class VisionJobStore(ImmutableFolders):
    def __init__(self, base: Path):
        super().__init__(base, "SOURCE_VISION_JOBS_V1")

    def folder(self, key: str) -> Path:
        TypeAdapter(ContentHash).validate_python(key)
        return self.checked_path(self.root / key[:2] / key)

    def get(self, key: str) -> JobSnapshot | None:
        try:
            self.base.stat()
            folder = self.folder(key)
            try:
                entries = sorted(folder.iterdir(), key=lambda item: item.name)
            except FileNotFoundError as error:
                if getattr(error, "winerror", None) not in {None, 2, 3}:
                    raise
                return None
            if not entries:
                return None
            if len(entries) > 16:
                raise FolderInvalid("Nhật ký tác vụ vượt phiên bản hỗ trợ.")
            events = []
            for revision, path in enumerate(entries, 1):
                if path.name != f"r{revision:06d}":
                    raise FolderInvalid("Nhật ký tác vụ thiếu hoặc lạ phiên bản.")
                event = JobEvent.model_validate_json(
                    bounded_bytes(
                        self.checked_path(path / "event.json"), MAX_JSON_BYTES
                    )
                )
                if event.key != key or event.task.revision != revision:
                    raise FolderInvalid("Nhật ký không thuộc đúng tác vụ.")
                if events:
                    validate_transition(events[-1], event)
                elif event.phase != "queued":
                    raise FolderInvalid("Nhật ký cần bắt đầu từ queued.")
                allowed = {"event.json"}
                if event.phase == "publishing":
                    for i, frame in enumerate(event.observation.input.frames, 1):
                        name = f"frame_{i:02d}.jpg"
                        allowed.add(name)
                        checked_frame(
                            self.checked_path(path / name), frame.media.sha256
                        )
                if {p.name for p in path.iterdir()} != allowed:
                    raise FolderInvalid("Phiên bản tác vụ chứa dữ liệu chưa hỗ trợ.")
                events.append(event)
            return JobSnapshot(folder, tuple(events))
        except FolderInvalid:
            raise
        except (ValueError, TypeError, KeyError):
            raise FolderInvalid("Nhật ký chưa đạt hợp đồng tác vụ V1.") from None
        except OSError:
            raise FolderUnavailable("Chưa đọc được NAS; không tạo lượt mới.") from None

    def append(
        self,
        event: JobEvent,
        expected: JobSnapshot | None,
        frames: tuple[Path, ...] = (),
    ) -> JobSnapshot:
        event = JobEvent.model_validate(event)
        current = self.get(event.key)
        if expected is None:
            if current is not None or event.task.revision != 1:
                raise FolderConflict("Tác vụ đã có; theo dõi yêu cầu hiện tại.")
        else:
            if current is None or current.fingerprint != expected.fingerprint:
                raise FolderConflict("Tác vụ đã đổi; cần đọc lại trạng thái.")
            validate_transition(expected.event, event)
        data = event.model_dump_json(indent=2).encode("utf-8")
        if len(data) > MAX_JSON_BYTES:
            raise FolderInvalid("Gói trạng thái vượt giới hạn.")
        evidence = event.observation.input.frames if event.phase == "publishing" else []
        if len(evidence) != len(frames):
            raise FolderInvalid("Gói công bố thiếu hoặc thừa ảnh.")
        payload = [("event.json", data)]
        payload.extend(
            (f"frame_{i:02d}.jpg", checked_frame(path, frame.media.sha256))
            for i, (path, frame) in enumerate(zip(frames, evidence, strict=True), 1)
        )
        self._publish_directory(
            self.folder(event.key) / f"r{event.task.revision:06d}", payload
        )
        result = self.get(event.key)
        if result is None:
            raise FolderUnavailable("Chưa xác minh được trạng thái vừa lưu.")
        return result

    def _grant(self, grant: JobGrant) -> None:
        digest = hashlib.sha256(grant.approval.approval_id.encode()).hexdigest()[:32]
        target = self.checked_path(self.root / "grants" / digest)
        try:
            self._publish_directory(
                target, [("grant.json", grant.model_dump_json().encode())]
            )
        except FolderConflict:
            saved = JobGrant.model_validate_json(
                bounded_bytes(self.checked_path(target / "grant.json"), MAX_JSON_BYTES)
            )
            if saved != grant:
                raise FolderConflict(
                    "Xác nhận đã gắn với đầu vào/giới hạn khác."
                ) from None

    def required(self, key: str) -> JobSnapshot:
        current = self.get(key)
        if current is None:
            raise FolderInvalid("Chưa có tác vụ đã nhận với mã này.")
        return current

    def usage_receipt(self, key: str) -> JobUsageReceipt | None:
        current = self.required(key)
        token = current.event.worker_token
        if token is None:
            return None
        folder = self.checked_path(self.root / "usage" / key[:24] / token[:24])
        try:
            receipt = JobUsageReceipt.model_validate_json(
                bounded_bytes(self.checked_path(folder / "usage.json"), MAX_JSON_BYTES)
            )
        except FileNotFoundError as error:
            if getattr(error, "winerror", None) not in {None, 2, 3}:
                raise FolderUnavailable("Chưa đọc được mức dùng đã báo.") from None
            return None
        if (
            receipt.key != key
            or receipt.worker_token != token
            or receipt.task_id != current.task.task_id
            or receipt.mode != current.event.grant.mode
            or (current.task.usage is not None and receipt.usage != current.task.usage)
        ):
            raise FolderInvalid("Mức dùng không thuộc đúng worker/tác vụ.")
        return receipt

    def publish_usage(self, receipt: JobUsageReceipt) -> None:
        receipt = JobUsageReceipt.model_validate(receipt)
        current = self.required(receipt.key)
        if (
            current.event.worker_token != receipt.worker_token
            or current.task.task_id != receipt.task_id
            or current.event.grant.mode != receipt.mode
            or (current.task.usage is not None and receipt.usage != current.task.usage)
        ):
            raise FolderInvalid("Worker chưa được nhận ghi mức dùng này.")
        target = self.checked_path(
            self.root / "usage" / receipt.key[:24] / receipt.worker_token[:24]
        )
        try:
            self._publish_directory(
                target, [("usage.json", receipt.model_dump_json().encode())]
            )
        except FolderConflict:
            saved = self.usage_receipt(receipt.key)
            if saved is None or saved.usage != receipt.usage:
                raise FolderConflict("Mức dùng đã báo có nội dung khác.") from None

    def enqueue(
        self, request: VisionInput, approval: VisionApproval, mode: JobMode
    ) -> tuple[JobSnapshot, bool]:
        request = VisionInput.model_validate(request)
        approval = VisionApproval.model_validate(approval)
        if (
            approval.input_key != request.cache_key()
            or len(request.frames) > approval.limits.maximum_images
        ):
            raise FolderInvalid("Xác nhận chưa khớp tập ảnh/giới hạn.")
        now = datetime.now(UTC)
        event = JobEvent(
            key=request.cache_key(),
            grant=JobGrant(approval=approval, mode=mode),
            phase="queued",
            previous=None,
            task=VisionTask(
                task_id=f"j_{request.cache_key()[:24]}",
                revision=1,
                approval_id=approval.approval_id,
                input=request,
                limits=approval.limits,
                state="queued",
                created_at=now,
            ),
        )
        current = self.get(event.key)
        if current is not None:
            return current, False
        self._grant(event.grant)
        try:
            return self.append(event, None), True
        except FolderConflict:
            return self.required(event.key), False

    def claim(
        self, key: str, worker_id: str, deadline_at: datetime
    ) -> tuple[JobSnapshot, bool]:
        current = self.required(key)
        if current.event.phase != "queued":
            return current, False
        now = datetime.now(UTC)
        task = VisionTask.model_validate(
            current.task.model_dump()
            | {
                "revision": 2,
                "state": "running",
                "invocations_used": 1,
                "started_at": now,
            }
        )
        event = JobEvent.model_validate(
            current.event.model_dump()
            | {
                "phase": "running",
                "task": task,
                "previous": current.fingerprint,
                "worker_id": worker_id,
                "worker_token": uuid4().hex,
                "deadline_at": deadline_at,
            }
        )
        try:
            return self.append(event, current), True
        except FolderConflict:
            return self.required(key), False

    def fail(
        self, current: JobSnapshot, code: str, usage: VisionUsage | None = None
    ) -> JobSnapshot:
        if current.event.phase == "terminal":
            return current
        return self.append(failure_event(current, code, usage), current)

    def cancel(self, key: str) -> JobSnapshot:
        current = self.required(key)
        if current.event.phase not in {"queued", "running"}:
            return current
        data = current.task.model_dump() | {"revision": current.task.revision + 1}
        if current.event.phase == "queued":
            data |= {"state": "cancelled", "finished_at": datetime.now(UTC)}
            phase = "terminal"
        else:
            phase = "cancel_requested"
        event = JobEvent.model_validate(
            current.event.model_dump()
            | {
                "phase": phase,
                "task": VisionTask.model_validate(data),
                "previous": current.fingerprint,
            }
        )
        try:
            return self.append(event, current)
        except FolderConflict:
            return self.required(key)

    def recover_expired(self, key: str) -> JobSnapshot:
        current = self.required(key)
        if (
            current.event.phase in {"running", "cancel_requested"}
            and datetime.now(UTC) >= current.event.deadline_at
        ):
            try:
                return self.fail(current, "timeout")
            except FolderConflict:
                return self.required(key)
        return current

    def finish_ready(self, current: JobSnapshot) -> JobSnapshot:
        if current.event.phase != "publishing":
            raise FolderInvalid("Chưa có gói kết quả đã chốt để hoàn tất.")
        event = JobEvent.model_validate(
            current.event.model_dump()
            | {
                "phase": "terminal",
                "task": current.event.ready_task(),
                "previous": current.fingerprint,
                "observation": None,
                "proof": None,
            }
        )
        try:
            return self.append(event, current)
        except FolderConflict:
            result = self.required(current.event.key)
            if result.task.state != "ready" or result.task.result != event.task.result:
                raise
            return result
