from __future__ import annotations

import hashlib
import io
import json
import re
import stat
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Self
from uuid import uuid4

from PIL import Image
from pydantic import AwareDatetime, Field, TypeAdapter, model_validator

from .immutable_folders import FolderConflict as MemoryConflict
from .immutable_folders import FolderInvalid as MemoryInvalid
from .immutable_folders import FolderUnavailable as MemoryUnavailable
from .immutable_folders import ImmutableFolders
from .project import fingerprint
from .vision import local_folder
from .visual_models import (
    VISUAL_NAMESPACE,
    VISUAL_STORAGE_NAMESPACE,
    ContentHash,
    HumanVisionReview,
    Identifier,
    ObservationReference,
    SourceWindow,
    VisionInput,
    VisionLimits,
    VisionObservation,
    VisionRecipe,
    VisionTask,
    VisualModel,
    VisualRecord,
)

MAX_JSON_BYTES = 2_000_000
MAX_FRAME_BYTES = 2_000_000


def bounded_bytes(path: Path, limit: int) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise MemoryInvalid("Dữ liệu trí nhớ vượt giới hạn đọc.")
    return data


def checked_frame(path: Path, expected: str) -> bytes:
    data = bounded_bytes(path, MAX_FRAME_BYTES)
    if hashlib.sha256(data).hexdigest() != expected:
        raise MemoryInvalid("Ảnh bằng chứng không khớp hash đã lưu.")
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format != "JPEG" or image.width * image.height > 4_000_000:
                raise MemoryInvalid("Ảnh bằng chứng cần là JPEG kích thước giới hạn.")
            image.verify()
    except (OSError, Image.DecompressionBombError):
        raise MemoryInvalid("Ảnh bằng chứng chưa hợp lệ.") from None
    return data


class MemoryQuery(VisualModel):
    source: SourceWindow
    recipe: VisionRecipe

    def cache_key(self) -> str:
        return fingerprint(
            {
                "namespace": VISUAL_NAMESPACE,
                "schema_version": 1,
                "source_hash": self.source.media.sha256,
                "range": self.source.range.model_dump(),
                "recipe": self.recipe.model_dump(),
            }
        )


class MemoryCommit(VisualRecord):
    record_type: Literal["vision_memory_commit"] = "vision_memory_commit"
    input_key: ContentHash
    revision: int = Field(ge=1, le=1000)
    previous: ContentHash | None
    client_id: Identifier
    created_at: AwareDatetime
    observation: VisionObservation | None
    review: HumanVisionReview | None

    @model_validator(mode="after")
    def validate_operation(self) -> Self:
        if self.revision == 1:
            if self.previous is not None or self.observation is None:
                raise ValueError("Bản đầu cần quan sát, không có phiên bản trước.")
            if self.observation.input.cache_key() != self.input_key:
                raise ValueError("Quan sát không khớp khóa trí nhớ.")
        elif (
            self.previous is None or self.observation is not None or self.review is None
        ):
            raise ValueError("Bản tiếp theo chỉ thêm xác nhận theo fingerprint trước.")
        if self.review is not None and self.observation is not None:
            self.review.observation.validate_observation(self.observation)
        return self


@dataclass(frozen=True)
class StoredMemory:
    folder: Path
    observation: VisionObservation
    history: tuple[MemoryCommit, ...]

    @property
    def revision(self) -> int:
        return self.history[-1].revision

    @property
    def fingerprint(self) -> str:
        return self.history[-1].fingerprint()

    @property
    def reviews(self) -> tuple[HumanVisionReview, ...]:
        return tuple(
            commit.review for commit in self.history if commit.review is not None
        )

    @property
    def frames(self) -> tuple[Path, ...]:
        return tuple(
            self.folder / "r000001" / f"frame_{i:02d}.jpg"
            for i in range(1, len(self.observation.input.frames) + 1)
        )


@dataclass(frozen=True)
class MemoryReuse:
    memory: StoredMemory
    task: VisionTask
    synchronized: bool
    checked_at: datetime


class VisionMemoryStore(ImmutableFolders):
    def __init__(self, base: Path):
        super().__init__(base, VISUAL_STORAGE_NAMESPACE)

    def key_folder(self, key: str) -> Path:
        TypeAdapter(ContentHash).validate_python(key)
        return self.checked_path(self.root / key[:2] / key)

    def read(self, request: VisionInput) -> StoredMemory | None:
        request = VisionInput.model_validate(request)
        try:
            if not stat.S_ISDIR(self.base.stat().st_mode):
                raise MemoryUnavailable("Vùng trí nhớ chưa sẵn sàng.")
            folder = self.key_folder(request.cache_key())
            try:
                entries = sorted(folder.iterdir(), key=lambda item: item.name)
            except FileNotFoundError as error:
                if getattr(error, "winerror", None) not in {None, 2, 3}:
                    raise
                return None
            if not entries:
                return None
            if len(entries) > 1000 or any(
                not re.fullmatch(r"r\d{6}", item.name) for item in entries
            ):
                raise MemoryInvalid("Lịch sử có phiên bản chưa được hỗ trợ.")
            history = []
            reviews = {}
            observation = None
            for revision, path in enumerate(entries, 1):
                if path.name != f"r{revision:06d}":
                    raise MemoryInvalid("Lịch sử trí nhớ bị thiếu phiên bản.")
                self.checked_path(path)
                commit = MemoryCommit.model_validate_json(
                    bounded_bytes(
                        self.checked_path(path / "commit.json"), MAX_JSON_BYTES
                    )
                )
                allowed = {"commit.json"}
                if commit.observation is not None:
                    allowed.update(
                        f"frame_{i:02d}.jpg"
                        for i in range(1, len(commit.observation.input.frames) + 1)
                    )
                if {item.name for item in path.iterdir()} != allowed:
                    raise MemoryInvalid("Phiên bản có dữ liệu chưa được hỗ trợ.")
                expected_parent = history[-1].fingerprint() if history else None
                if (
                    commit.input_key != request.cache_key()
                    or commit.revision != revision
                    or commit.previous != expected_parent
                ):
                    raise MemoryInvalid("Chuỗi revision/fingerprint không khớp.")
                if revision == 1:
                    observation = commit.observation
                if observation is None:
                    raise MemoryInvalid("Lịch sử thiếu quan sát đầu tiên.")
                if commit.review is not None:
                    commit.review.observation.validate_observation(observation)
                    if commit.review.review_id in reviews:
                        raise MemoryInvalid("Lịch sử trùng mã xác nhận.")
                    reviews[commit.review.review_id] = commit.review
                history.append(commit)
            if (
                observation.input.source.media.duration_us
                != request.source.media.duration_us
            ):
                raise MemoryInvalid("Thông số nguồn không khớp quan sát đã lưu.")
            memory = StoredMemory(folder, observation, tuple(history))
            for path, frame in zip(
                memory.frames, observation.input.frames, strict=True
            ):
                checked_frame(self.checked_path(path), frame.media.sha256)
            return memory
        except MemoryInvalid:
            raise
        except (ValueError, TypeError, KeyError, AttributeError):
            raise MemoryInvalid("Kho trí nhớ chưa đạt hợp đồng dữ liệu V1.") from None
        except OSError:
            raise MemoryUnavailable(
                "Chưa đọc được kho trí nhớ; chưa coi là không có dữ liệu."
            ) from None

    def _commit(self, commit: MemoryCommit, frames: tuple[Path, ...] = ()) -> None:
        commit = MemoryCommit.model_validate(commit)
        data = json.dumps(
            commit.model_dump(mode="json"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
        if len(data) > MAX_JSON_BYTES:
            raise MemoryInvalid("Bản ghi trí nhớ vượt giới hạn.")
        payload = [("commit.json", data)]
        expected = commit.observation.input.frames if commit.observation else []
        if len(frames) != len(expected):
            raise MemoryInvalid("Thiếu hoặc thừa ảnh bằng chứng khi công bố.")
        payload.extend(
            (f"frame_{i:02d}.jpg", checked_frame(path, evidence.media.sha256))
            for i, (path, evidence) in enumerate(zip(frames, expected, strict=True), 1)
        )
        self._publish_directory(
            self.key_folder(commit.input_key) / f"r{commit.revision:06d}", payload
        )

    def _index(self, request: VisionInput) -> None:
        query = MemoryQuery(source=request.source, recipe=request.recipe)
        target = self.checked_path(
            self.root / "lookups" / query.cache_key()[:32] / request.cache_key()[:32]
        )
        payload = [("input.json", request.model_dump_json().encode("utf-8"))]
        try:
            self._publish_directory(target, payload)
        except MemoryConflict:
            saved = VisionInput.model_validate_json(
                bounded_bytes(self.checked_path(target / "input.json"), MAX_JSON_BYTES)
            )
            if saved.cache_key() != request.cache_key() or saved != request:
                raise MemoryConflict(
                    "Chỉ mục trí nhớ khác nội dung; không ghi đè."
                ) from None

    def discover(self, query: MemoryQuery) -> StoredMemory | None:
        query = MemoryQuery.model_validate(query)
        try:
            self.base.stat()
            folder = self.checked_path(self.root / "lookups" / query.cache_key()[:32])
            try:
                entries = list(folder.iterdir())
            except FileNotFoundError as error:
                if getattr(error, "winerror", None) not in {None, 2, 3}:
                    raise
                return None
            if len(entries) > 1000:
                raise MemoryInvalid("Chỉ mục trí nhớ vượt giới hạn đọc.")
            matches = []
            for entry in entries:
                self.checked_path(entry)
                if not re.fullmatch(r"[0-9a-f]{32}", entry.name) or {
                    p.name for p in entry.iterdir()
                } != {"input.json"}:
                    raise MemoryInvalid("Chỉ mục có dữ liệu chưa được hỗ trợ.")
                data = VisionInput.model_validate_json(
                    bounded_bytes(
                        self.checked_path(entry / "input.json"), MAX_JSON_BYTES
                    )
                )
                if (
                    data.cache_key()[:32] != entry.name
                    or MemoryQuery(source=data.source, recipe=data.recipe).cache_key()
                    != query.cache_key()
                    or data.source.media.duration_us != query.source.media.duration_us
                ):
                    raise MemoryInvalid("Chỉ mục không khớp nguồn/recipe yêu cầu.")
                memory = self.read(data)
                if memory is None:
                    raise MemoryInvalid("Chỉ mục chưa có quan sát hợp lệ.")
                matches.append(memory)
            if len(matches) > 1:
                raise MemoryConflict(
                    "Có nhiều tập ảnh cùng recipe; cần chọn bằng chứng "
                    "trước khi dùng lại."
                )
            return matches[0] if matches else None
        except (MemoryInvalid, MemoryConflict):
            raise
        except (ValueError, TypeError, KeyError):
            raise MemoryInvalid("Chỉ mục trí nhớ chưa đạt hợp đồng V1.") from None
        except OSError:
            raise MemoryUnavailable(
                "Chưa tra cứu được trí nhớ NAS; không tự gọi AI."
            ) from None

    def publish(
        self,
        task: VisionTask,
        observation: VisionObservation,
        frames: tuple[Path, ...],
        client_id: str,
    ) -> StoredMemory:
        task = VisionTask.model_validate(task)
        observation = VisionObservation.model_validate(observation)
        if task.state != "ready":
            raise MemoryInvalid("Chỉ công bố quan sát từ lượt đã có kết quả hợp lệ.")
        task.validate_result(observation)
        current = self.read(observation.input)
        if current is not None:
            if current.observation.fingerprint() != observation.fingerprint():
                raise MemoryConflict("Khóa này đã có quan sát khác; không ghi đè.")
            self._index(current.observation.input)
            return current
        self._commit(
            MemoryCommit(
                input_key=observation.input.cache_key(),
                revision=1,
                previous=None,
                client_id=client_id,
                created_at=datetime.now(UTC),
                observation=observation,
                review=None,
            ),
            frames,
        )
        published = self.read(observation.input)
        if published is None:
            raise MemoryUnavailable("Chưa xác minh được phiên bản vừa công bố.")
        self._index(published.observation.input)
        return published

    def append_review(
        self,
        request: VisionInput,
        review: HumanVisionReview,
        client_id: str,
        expected_revision: int,
        expected_fingerprint: str,
    ) -> StoredMemory:
        request = VisionInput.model_validate(request)
        review = HumanVisionReview.model_validate(review)
        TypeAdapter(ContentHash).validate_python(expected_fingerprint)
        if type(expected_revision) is not int or expected_revision < 1:
            raise MemoryInvalid("Cần revision kỳ vọng hợp lệ khi thêm xác nhận.")
        current = self.read(request)
        if current is None:
            raise MemoryConflict("Chưa có quan sát để xác nhận.")
        review.observation.validate_observation(current.observation)
        for previous in current.reviews:
            if previous.review_id == review.review_id:
                if previous == review:
                    return current
                raise MemoryConflict("Mã xác nhận đã có nội dung khác.")
        if (
            current.revision != expected_revision
            or current.fingerprint != expected_fingerprint
        ):
            raise MemoryConflict("Trí nhớ đã đổi; cần xem phiên bản mới trước khi sửa.")
        self._commit(
            MemoryCommit(
                input_key=request.cache_key(),
                revision=current.revision + 1,
                previous=current.fingerprint,
                client_id=client_id,
                created_at=datetime.now(UTC),
                observation=None,
                review=review,
            )
        )
        published = self.read(request)
        if published is None:
            raise MemoryUnavailable("Chưa xác minh được xác nhận vừa công bố.")
        return published


class VisionMemoryClient:
    def __init__(self, shared: VisionMemoryStore, local: Path, client_id: str):
        self.shared = shared
        self.cache = VisionMemoryStore(local_folder(local))
        self.client_id = TypeAdapter(Identifier).validate_python(client_id)

    def _reuse(
        self, request: VisionInput, memory: StoredMemory, synchronized: bool
    ) -> MemoryReuse:
        now = datetime.now(UTC)
        observation = memory.observation
        task = VisionTask(
            task_id=f"reuse_{uuid4().hex[:16]}",
            revision=1,
            approval_id="reuse_no_ai",
            input=request,
            limits=VisionLimits(),
            state="reused",
            invocations_used=0,
            created_at=now,
            finished_at=now,
            result=ObservationReference(
                observation_id=observation.observation_id,
                revision=observation.revision,
                fingerprint=observation.fingerprint(),
            ),
        )
        task.validate_result(observation)
        return MemoryReuse(memory, task, synchronized, now)

    def pull(self, request: VisionInput) -> MemoryReuse | None:
        remote = self.shared.read(request)
        if remote is None:
            return None
        local = self.cache.read(request)
        if local is not None:
            if local.revision > remote.revision or any(
                a.fingerprint() != b.fingerprint()
                for a, b in zip(local.history, remote.history, strict=False)
            ):
                raise MemoryConflict(
                    "Cache và NAS khác nhánh; không tự ghi đè hoặc lùi lịch sử."
                )
        for commit in remote.history[local.revision if local else 0 :]:
            try:
                self.cache._commit(
                    commit, remote.frames if commit.revision == 1 else ()
                )
            except MemoryConflict:
                refreshed = self.cache.read(request)
                if (
                    refreshed is None
                    or len(refreshed.history) < commit.revision
                    or refreshed.history[commit.revision - 1] != commit
                ):
                    raise
        memory = self.cache.read(request)
        if memory is None or memory.fingerprint != remote.fingerprint:
            raise MemoryConflict("Cache đổi trong lúc đồng bộ; cần kiểm tra lại.")
        return self._reuse(request, memory, True)

    def find(self, query: MemoryQuery) -> MemoryReuse | None:
        query = MemoryQuery.model_validate(query)
        memory = self.shared.discover(query)
        if memory is None:
            return None
        request = VisionInput.model_validate(
            memory.observation.input.model_dump()
            | {"source": query.source.model_dump()}
        )
        return self.pull(request)

    def cached(self, request: VisionInput) -> MemoryReuse | None:
        memory = self.cache.read(request)
        return self._reuse(request, memory, False) if memory else None
