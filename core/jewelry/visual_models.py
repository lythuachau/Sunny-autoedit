from __future__ import annotations

from itertools import pairwise
from typing import Annotated, Final, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    model_validator,
)

from .models import ContentHash, Microseconds, PositiveTime
from .project import fingerprint

VISUAL_NAMESPACE: Final = "sunny_visual_editor"
VISUAL_STORAGE_NAMESPACE = "SOURCE_VISION_V1"
FRAME_TOLERANCE_US = 33_334
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")]
Description = Annotated[str, Field(min_length=1, max_length=4000, pattern=r"\S")]
Revision = Annotated[int, Field(ge=1, strict=True)]


def timeline_time_us(frame: int) -> int:
    return (frame * 1_000_000 + 15) // 30


class VisualModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        allow_inf_nan=False,
        validate_default=True,
        revalidate_instances="always",
    )


class VisualRecord(VisualModel):
    namespace: Literal["sunny_visual_editor"] = VISUAL_NAMESPACE
    schema_version: int = Field(default=1, ge=1, le=1, strict=True)

    def fingerprint(self) -> str:
        return fingerprint(self.model_dump(mode="json"))


class VisualRange(VisualModel):
    start_us: Microseconds
    end_us: PositiveTime

    @model_validator(mode="after")
    def validate_order(self) -> Self:
        if self.end_us <= self.start_us:
            raise ValueError("Khoảng thời gian cần có độ dài dương.")
        return self

    @property
    def duration_us(self) -> int:
        return self.end_us - self.start_us


class RegisteredMedia(VisualModel):
    media_id: Identifier
    sha256: ContentHash
    kind: Literal["video", "audio", "image"]
    duration_us: PositiveTime | None = None

    @model_validator(mode="after")
    def validate_duration(self) -> Self:
        if (self.kind == "image") != (self.duration_us is None):
            raise ValueError(
                "Video/audio cần thời lượng; ảnh không mang thời lượng nguồn."
            )
        return self


def validate_media_bindings(media: list[RegisteredMedia]) -> None:
    registered = {}
    for item in media:
        if item.media_id in registered and registered[item.media_id] != item:
            raise ValueError(
                "Cùng mã media không được trỏ sang hash hoặc loại nguồn khác."
            )
        registered[item.media_id] = item


class SourceWindow(VisualModel):
    media: RegisteredMedia
    range: VisualRange

    @model_validator(mode="after")
    def validate_source(self) -> Self:
        if (
            self.media.kind != "video"
            or self.media.duration_us is None
            or self.range.end_us > self.media.duration_us
        ):
            raise ValueError("Đoạn phân tích cần thuộc thời lượng video đã đăng ký.")
        return self


class VisionRecipe(VisualModel):
    provider: Literal["codex", "claude", "gemini", "openai"]
    model: str = Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9_.:/-]+$")
    recipe_revision: Revision
    sampling_revision: Revision
    prompt_hash: ContentHash
    response_schema_hash: ContentHash


class FrameEvidence(VisualModel):
    media: RegisteredMedia
    source_time_us: Microseconds

    @model_validator(mode="after")
    def validate_image(self) -> Self:
        if self.media.kind != "image":
            raise ValueError("Bằng chứng khung hình cần là ảnh đã đăng ký.")
        return self


class VisionInput(VisualModel):
    source: SourceWindow
    recipe: VisionRecipe
    frames: list[FrameEvidence] = Field(min_length=1, max_length=6)

    @model_validator(mode="after")
    def validate_frames(self) -> Self:
        validate_media_bindings(
            [self.source.media, *(frame.media for frame in self.frames)]
        )
        times = [frame.source_time_us for frame in self.frames]
        if any(
            not self.source.range.start_us <= time < self.source.range.end_us
            for time in times
        ):
            raise ValueError("Ảnh bằng chứng nằm ngoài đoạn nguồn đã chốt.")
        if times != sorted(set(times)):
            raise ValueError("Ảnh cần theo mốc nguồn tăng dần, không trùng mốc.")
        return self

    def cache_key(self) -> str:
        return fingerprint(
            {
                "namespace": VISUAL_NAMESPACE,
                "schema_version": 1,
                "source_hash": self.source.media.sha256,
                "range": self.source.range.model_dump(),
                "recipe": self.recipe.model_dump(),
                "frames": [
                    [frame.source_time_us, frame.media.sha256] for frame in self.frames
                ],
            }
        )


class FrameObservation(VisualModel):
    frame_index: int = Field(ge=1, le=6)
    description: Description


class FrameChange(VisualModel):
    from_frame: int = Field(ge=1, le=6)
    to_frame: int = Field(ge=1, le=6)
    description: Description

    @model_validator(mode="after")
    def validate_order(self) -> Self:
        if self.to_frame <= self.from_frame:
            raise ValueError("Thay đổi giữa ảnh cần theo chiều thời gian tăng.")
        return self


class VisionReply(VisualModel):
    status: Literal["observed", "insufficient_evidence"]
    summary: Description
    frames: list[FrameObservation] = Field(max_length=6)
    temporal_evidence: Literal[
        "visible_change", "no_visible_change", "insufficient_evidence"
    ]
    changes: list[FrameChange] = Field(default_factory=list, max_length=15)
    limitations: list[Description] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def validate_evidence(self) -> Self:
        indices = [frame.frame_index for frame in self.frames]
        if indices != sorted(set(indices)):
            raise ValueError("Quan sát ảnh cần đúng thứ tự và không trùng chỉ số.")
        if self.status == "observed" and not self.frames:
            raise ValueError("Chưa có quan sát ảnh thì không được báo đã đọc hình.")
        if self.status == "insufficient_evidence" and (
            not self.limitations or self.temporal_evidence != "insufficient_evidence"
        ):
            raise ValueError(
                "Thiếu bằng chứng cần nêu giới hạn, không kết luận chuyển động."
            )
        if (self.temporal_evidence == "visible_change") != bool(self.changes):
            raise ValueError("Kết luận có thay đổi cần bằng chứng từ cặp ảnh.")
        if self.temporal_evidence != "insufficient_evidence" and len(indices) < 2:
            raise ValueError("Một ảnh không đủ kết luận thay đổi theo thời gian.")
        pairs = [(change.from_frame, change.to_frame) for change in self.changes]
        if len(set(pairs)) != len(pairs) or any(
            a not in indices or b not in indices for a, b in pairs
        ):
            raise ValueError("Bằng chứng thay đổi cần tham chiếu các ảnh đã quan sát.")
        return self


class ObservationReference(VisualModel):
    observation_id: Identifier
    revision: Revision
    fingerprint: ContentHash

    def validate_observation(self, observation: VisionObservation) -> None:
        reference = type(self).model_validate(self)
        observation = VisionObservation.model_validate(observation)
        if (
            reference.observation_id != observation.observation_id
            or reference.revision != observation.revision
            or reference.fingerprint != observation.fingerprint()
        ):
            raise ValueError(
                "Quan sát đã đổi; cần đối chiếu đúng phiên bản và fingerprint."
            )


def validate_observation_references(references: list[ObservationReference]) -> None:
    if len({reference.observation_id for reference in references}) != len(references):
        raise ValueError(
            "Mỗi quan sát chỉ tham chiếu một phiên bản trong cùng lựa chọn."
        )


class VisionObservation(VisualRecord):
    record_type: Literal["vision_observation"] = "vision_observation"
    observation_id: Identifier
    revision: Revision
    task_id: Identifier
    created_at: AwareDatetime
    origin: Literal["ai"] = "ai"
    input: VisionInput
    reply: VisionReply

    @model_validator(mode="after")
    def validate_frame_binding(self) -> Self:
        indices = [frame.frame_index for frame in self.reply.frames]
        expected = list(range(1, len(self.input.frames) + 1))
        if any(index not in expected for index in indices) or (
            self.reply.status == "observed" and indices != expected
        ):
            raise ValueError(
                "Phản hồi phải gắn đúng tập ảnh đầu vào do ứng dụng xác minh."
            )
        return self


class HumanVisionReview(VisualRecord):
    record_type: Literal["human_vision_review"] = "human_vision_review"
    review_id: Identifier
    observation: ObservationReference
    reviewer_id: Identifier
    reviewed_at: AwareDatetime
    verdict: Literal["approved", "rejected", "corrected"]
    correction: Description | None = None
    notes: str = Field(default="", max_length=4000)

    @model_validator(mode="after")
    def validate_verdict(self) -> Self:
        if (self.verdict == "corrected") != (self.correction is not None):
            raise ValueError("Chỉ kết luận sửa quan sát mới mang nội dung sửa riêng.")
        if self.verdict == "rejected" and not self.notes.strip():
            raise ValueError("Không duyệt cần ghi lý do để giữ lịch sử đối chiếu.")
        return self


class VisionLimits(VisualModel):
    maximum_invocations: int = Field(default=1, ge=1, le=1)
    maximum_images: int = Field(default=6, ge=1, le=6)
    timeout_seconds: int = Field(default=90, ge=1, le=90)


class VisionFailure(VisualModel):
    code: Literal[
        "unsupported_model",
        "invalid_response",
        "authentication_required",
        "quota_exceeded",
        "source_changed",
        "timeout",
        "network_error",
        "interrupted",
    ]

    @property
    def message(self) -> str:
        return {
            "unsupported_model": "Model chưa được xác minh hỗ trợ đọc ảnh.",
            "invalid_response": "Phản hồi chưa đạt hợp đồng dữ liệu đọc ảnh.",
            "authentication_required": "Cần kiểm tra đăng nhập AI trên PC này.",
            "quota_exceeded": "Dịch vụ AI báo hết hạn mức; chưa chuyển dịch vụ.",
            "source_changed": "Nguồn đã đổi; kết quả cũ chưa được áp dụng.",
            "timeout": "Đã hết thời gian chờ; kết quả phía dịch vụ chưa được xác minh.",
            "network_error": "Kết nối bị gián đoạn; kết quả chưa được xác minh.",
            "interrupted": "Tiến trình bị ngắt; cần kiểm tra lại trạng thái tác vụ.",
        }[self.code]


class VisionUsage(VisualModel):
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    actual_credits: float | None = Field(default=None, ge=0)


class VisionTask(VisualRecord):
    record_type: Literal["vision_task"] = "vision_task"
    task_id: Identifier
    revision: Revision
    approval_id: Identifier
    input: VisionInput
    limits: VisionLimits
    state: Literal[
        "queued", "running", "ready", "reused", "failed", "cancelled", "unverified"
    ]
    invocations_used: int = Field(default=0, ge=0, le=1)
    created_at: AwareDatetime
    started_at: AwareDatetime | None = None
    finished_at: AwareDatetime | None = None
    result: ObservationReference | None = None
    failure: VisionFailure | None = None
    usage: VisionUsage | None = None

    @property
    def remaining_invocations(self) -> int:
        return self.limits.maximum_invocations - self.invocations_used

    @model_validator(mode="after")
    def validate_state(self) -> Self:
        if len(self.input.frames) > self.limits.maximum_images:
            raise ValueError("Số ảnh vượt giới hạn được chốt cho tác vụ.")
        if (self.started_at is not None) != bool(self.invocations_used):
            raise ValueError("Lượt đã nhận thực thi cần mốc bắt đầu và trừ hạn mức.")
        if self.state in {"queued", "reused"} and self.invocations_used:
            raise ValueError(
                "Hàng chờ hoặc dùng lại kết quả không được mang lượt gọi AI mới."
            )
        if (
            self.state in {"running", "ready", "unverified"}
            and not self.invocations_used
        ):
            raise ValueError("Trạng thái này cần bằng chứng đã nhận thực thi một lượt.")
        terminal = self.state not in {"queued", "running"}
        if terminal != (self.finished_at is not None):
            raise ValueError("Chỉ trạng thái kết thúc mới có mốc hoàn tất.")
        if self.started_at is not None and self.started_at < self.created_at:
            raise ValueError("Mốc bắt đầu không được trước mốc tạo tác vụ.")
        if self.finished_at is not None and self.finished_at < (
            self.started_at or self.created_at
        ):
            raise ValueError("Mốc hoàn tất không được trước khi tạo hoặc bắt đầu.")
        if (self.state in {"ready", "reused"}) != (self.result is not None):
            raise ValueError(
                "Chỉ tác vụ đã có kết quả hợp lệ mới mang tham chiếu kết quả."
            )
        if (self.state in {"failed", "unverified"}) != (self.failure is not None):
            raise ValueError("Trạng thái lỗi/chưa xác minh cần mã lỗi có cấu trúc.")
        uncertain = self.failure and self.failure.code in {
            "timeout",
            "network_error",
            "interrupted",
        }
        if self.state == "unverified" and not uncertain:
            raise ValueError("Chưa xác minh dành cho lượt có kết quả dịch vụ chưa rõ.")
        if self.invocations_used and uncertain and self.state != "unverified":
            raise ValueError(
                "Mất phản hồi sau khi gọi cần giữ trạng thái chưa xác minh."
            )
        if self.usage is not None and not self.invocations_used:
            raise ValueError("Chưa gọi dịch vụ thì không gán mức dùng của dịch vụ.")
        return self

    def validate_result(self, observation: VisionObservation) -> None:
        task = type(self).model_validate(self)
        observation = VisionObservation.model_validate(observation)
        if task.state not in {"ready", "reused"} or task.result is None:
            raise ValueError("Tác vụ chưa có kết quả hợp lệ để đối chiếu.")
        task.result.validate_observation(observation)
        if observation.input.cache_key() != task.input.cache_key() or (
            task.state == "ready" and observation.task_id != task.task_id
        ):
            raise ValueError(
                "Kết quả không thuộc đúng đầu vào hoặc lượt phân tích đã chốt."
            )


class VoiceCue(VisualModel):
    cue_id: Identifier
    audio_hash: ContentHash
    range: VisualRange
    text: Description


class ConstraintReference(VisualModel):
    scope_fingerprint: ContentHash
    inventory_fingerprint: ContentHash
    identity_revision: Revision


class SceneCandidate(VisualRecord):
    record_type: Literal["scene_candidate"] = "scene_candidate"
    candidate_id: Identifier
    source: SourceWindow
    frame_count: int = Field(gt=0)
    voice: VoiceCue
    constraints: ConstraintReference
    observations: list[ObservationReference] = Field(min_length=1, max_length=12)
    rationale: Description
    warnings: list[Description] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def validate_selection(self) -> Self:
        validate_observation_references(self.observations)
        if abs(self.source.range.duration_us - timeline_time_us(self.frame_count)) > 1:
            raise ValueError("Đoạn ứng viên phải khớp số frame cảnh trên lưới 30fps.")
        return self

    def selection_key(self) -> str:
        return fingerprint(
            {
                "namespace": VISUAL_NAMESPACE,
                "schema_version": 1,
                "source_hash": self.source.media.sha256,
                "range": self.source.range.model_dump(),
                "frame_count": self.frame_count,
                "voice": self.voice.model_dump(),
                "constraints": self.constraints.model_dump(),
                "observations": [
                    reference.model_dump() for reference in self.observations
                ],
            }
        )

    def validate_observations(self, observations: list[VisionObservation]) -> None:
        candidate = type(self).model_validate(self)
        records = {
            record.observation_id: VisionObservation.model_validate(record)
            for record in observations
        }
        if len(records) != len(observations) or set(records) != {
            reference.observation_id for reference in candidate.observations
        }:
            raise ValueError("Ứng viên cần đúng tập quan sát đã tham chiếu.")
        for reference in candidate.observations:
            observation = records[reference.observation_id]
            reference.validate_observation(observation)
            source = observation.input.source
            if (
                observation.reply.status != "observed"
                or source.media.sha256 != candidate.source.media.sha256
                or source.range.start_us > candidate.source.range.start_us
                or source.range.end_us < candidate.source.range.end_us
            ):
                raise ValueError(
                    "Quan sát chưa đọc được hoặc không phủ đúng đoạn ứng viên."
                )


class TimelineClip(VisualModel):
    clip_id: Identifier
    kind: Literal["video", "audio", "subtitle", "logo"]
    start_frame: int = Field(ge=0)
    frame_count: int = Field(gt=0)
    media: RegisteredMedia | None = None
    source_range: VisualRange | None = None
    scene_id: Identifier | None = None
    voice_cue_ids: list[Identifier] = Field(default_factory=list, max_length=100)
    text: str = Field(default="", max_length=4000)
    observations: list[ObservationReference] = Field(
        default_factory=list, max_length=12
    )
    review_state: Literal["unreviewed", "needs_review", "approved"] = "unreviewed"
    human_review_id: Identifier | None = None
    review_reasons: list[Description] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def validate_clip(self) -> Self:
        validate_observation_references(self.observations)
        if len(set(self.voice_cue_ids)) != len(self.voice_cue_ids):
            raise ValueError("Câu voice của clip không được tham chiếu trùng.")
        if self.kind in {"video", "audio"}:
            if not self.media or self.media.kind != self.kind or not self.source_range:
                raise ValueError(
                    "Clip video/audio cần đúng media và đoạn nguồn đã đăng ký."
                )
            tolerance = 1 if self.kind == "video" else FRAME_TOLERANCE_US
            if (
                self.media.duration_us is None
                or self.source_range.end_us > self.media.duration_us
                or abs(
                    self.source_range.duration_us - timeline_time_us(self.frame_count)
                )
                > tolerance
            ):
                raise ValueError("Đoạn clip vượt nguồn hoặc lệch thời lượng timeline.")
        elif self.source_range is not None:
            raise ValueError("Phụ đề/logo không nhận đoạn nguồn video hoặc audio.")
        if self.kind == "logo" and (not self.media or self.media.kind != "image"):
            raise ValueError("Logo cần ảnh đã được đăng ký.")
        if self.kind == "subtitle":
            if (
                self.media is not None
                or not self.text.strip()
                or not self.voice_cue_ids
            ):
                raise ValueError(
                    "Phụ đề cần nội dung và câu voice, không nhận tệp tùy ý."
                )
        elif self.text:
            raise ValueError("Chỉ clip phụ đề nhận nội dung chữ.")
        if self.kind == "video":
            if self.scene_id is None or not self.voice_cue_ids:
                raise ValueError("Cảnh video cần mã cảnh và ánh xạ câu voice.")
            if (self.review_state == "approved") != (self.human_review_id is not None):
                raise ValueError(
                    "Duyệt cảnh cần tham chiếu xác nhận riêng của người dùng."
                )
            if not self.observations and self.review_state != "needs_review":
                raise ValueError(
                    "Cảnh chưa có quan sát không được ngầm coi là đã hiểu."
                )
            if self.review_state == "needs_review" and not self.review_reasons:
                raise ValueError("Cảnh cần xem lại phải có lý do ngắn.")
        elif (
            self.scene_id is not None
            or self.observations
            or self.human_review_id
            or self.review_state != "unreviewed"
            or self.review_reasons
        ):
            raise ValueError("Trạng thái duyệt cảnh chỉ áp dụng cho lớp video.")
        return self

    @property
    def end_frame(self) -> int:
        return self.start_frame + self.frame_count


class TimelineTrack(VisualModel):
    kind: Literal["video", "voice", "music", "subtitle", "logo"]
    clips: list[TimelineClip] = Field(min_length=1, max_length=3000)

    @model_validator(mode="after")
    def validate_track(self) -> Self:
        expected = "audio" if self.kind in {"voice", "music"} else self.kind
        if any(clip.kind != expected for clip in self.clips):
            raise ValueError("Loại clip không khớp lớp timeline.")
        if any(b.start_frame < a.end_frame for a, b in pairwise(self.clips)):
            raise ValueError("Clip cùng lớp cần theo thứ tự, không chồng thời gian.")
        if self.kind in {"video", "voice"} and (
            self.clips[0].start_frame != 0
            or any(b.start_frame != a.end_frame for a, b in pairwise(self.clips))
        ):
            raise ValueError("Lớp video/voice chính cần liền mạch từ frame 0.")
        return self


class TimelineManifest(VisualRecord):
    record_type: Literal["timeline_manifest"] = "timeline_manifest"
    job_id: Identifier
    job_revision: Revision
    plan_fingerprint: ContentHash
    draft_fingerprint: ContentHash
    configuration_fingerprint: ContentHash
    source_scope_fingerprint: ContentHash
    inventory_fingerprint: ContentHash
    voice_hash: ContentHash
    voice_duration_us: PositiveTime
    fps: int = Field(default=30, ge=30, le=30)
    duration_frames: int = Field(gt=0)
    cues: list[VoiceCue] = Field(min_length=1, max_length=3000)
    tracks: list[TimelineTrack] = Field(min_length=2, max_length=5)

    @model_validator(mode="after")
    def validate_manifest(self) -> Self:
        kinds = [track.kind for track in self.tracks]
        if len(set(kinds)) != len(kinds) or not {"video", "voice"} <= set(kinds):
            raise ValueError(
                "Timeline cần một lớp video và voice, không trùng loại lớp."
            )
        if (
            abs(self.voice_duration_us - timeline_time_us(self.duration_frames))
            > FRAME_TOLERANCE_US
        ):
            raise ValueError("Timeline lệch voice quá một frame 30fps.")
        cues = {cue.cue_id: cue for cue in self.cues}
        if len(cues) != len(self.cues) or any(
            cue.audio_hash != self.voice_hash
            or cue.range.end_us > self.voice_duration_us
            for cue in self.cues
        ):
            raise ValueError(
                "Câu voice cần ID duy nhất, đúng hash và thời lượng voice."
            )
        if any(b.range.start_us < a.range.end_us for a, b in pairwise(self.cues)):
            raise ValueError("Câu voice cần theo thứ tự, không chồng mốc.")
        clips = [clip for track in self.tracks for clip in track.clips]
        validate_media_bindings(
            [clip.media for clip in clips if clip.media is not None]
        )
        scenes = [clip.scene_id for clip in clips if clip.kind == "video"]
        if len({clip.clip_id for clip in clips}) != len(clips) or len(
            set(scenes)
        ) != len(scenes):
            raise ValueError("ID clip và mã cảnh cần duy nhất trong timeline.")
        for track in self.tracks:
            if any(clip.end_frame > self.duration_frames for clip in track.clips):
                raise ValueError("Clip vượt thời lượng manifest.")
            if (
                track.kind in {"video", "voice"}
                and track.clips[-1].end_frame != self.duration_frames
            ):
                raise ValueError("Lớp video/voice chính cần phủ hết timeline.")
            for clip in track.clips:
                if track.kind == "voice" and (
                    clip.media is None or clip.media.sha256 != self.voice_hash
                ):
                    raise ValueError("Lớp voice phải dùng đúng hash audio đã chốt.")
                if any(cue_id not in cues for cue_id in clip.voice_cue_ids):
                    raise ValueError(
                        "Clip tham chiếu câu voice không có trong manifest."
                    )
                for cue_id in clip.voice_cue_ids:
                    cue = cues[cue_id]
                    if cue.range.end_us <= timeline_time_us(
                        clip.start_frame
                    ) or cue.range.start_us >= timeline_time_us(clip.end_frame):
                        raise ValueError("Câu voice không giao với mốc clip đã ánh xạ.")
        return self


class SceneEditCommand(VisualRecord):
    record_type: Literal["scene_edit_command"] = "scene_edit_command"
    operation_id: Identifier
    job_id: Identifier
    scene_id: Identifier
    expected_job_revision: Revision
    expected_plan_fingerprint: ContentHash
    expected_draft_fingerprint: ContentHash
    expected_manifest_fingerprint: ContentHash
    action: Literal["replace", "keep", "undo"]
    candidate_id: Identifier | None = None
    candidate_fingerprint: ContentHash | None = None
    undo_operation_id: Identifier | None = None

    @model_validator(mode="after")
    def validate_action(self) -> Self:
        replacement = (
            self.candidate_id is not None and self.candidate_fingerprint is not None
        )
        if (self.action == "replace") != replacement or (
            (self.candidate_id is None) != (self.candidate_fingerprint is None)
        ):
            raise ValueError("Chỉ đổi cảnh mới nhận ID và fingerprint ứng viên đầy đủ.")
        if (self.action == "undo") != (self.undo_operation_id is not None):
            raise ValueError(
                "Hoàn tác cần tham chiếu thao tác trước, không nhận ứng viên."
            )
        if self.undo_operation_id == self.operation_id:
            raise ValueError("Thao tác không tự hoàn tác chính nó.")
        return self

    def validate_context(
        self, manifest: TimelineManifest, candidate: SceneCandidate | None = None
    ) -> None:
        command = type(self).model_validate(self)
        manifest = TimelineManifest.model_validate(manifest)
        if (
            command.job_id != manifest.job_id
            or command.expected_job_revision != manifest.job_revision
            or command.expected_plan_fingerprint != manifest.plan_fingerprint
            or command.expected_draft_fingerprint != manifest.draft_fingerprint
            or command.expected_manifest_fingerprint != manifest.fingerprint()
        ):
            raise ValueError("Bài dựng đã đổi; cần tải lại trước khi sửa cảnh.")
        scene = next(
            (
                clip
                for track in manifest.tracks
                if track.kind == "video"
                for clip in track.clips
                if clip.scene_id == command.scene_id
            ),
            None,
        )
        if scene is None or scene.media is None:
            raise ValueError("Cảnh cần sửa không thuộc manifest đang mở.")
        if command.action != "replace":
            if candidate is not None:
                raise ValueError("Giữ/hoàn tác cảnh không nhận dữ liệu ứng viên.")
            return
        if candidate is None:
            raise ValueError("Cần đối chiếu ứng viên đã đăng ký trước khi đổi cảnh.")
        candidate = SceneCandidate.model_validate(candidate)
        if (
            candidate.candidate_id != command.candidate_id
            or candidate.fingerprint() != command.candidate_fingerprint
            or candidate.frame_count != scene.frame_count
            or candidate.voice.cue_id not in scene.voice_cue_ids
            or candidate.voice.audio_hash != manifest.voice_hash
            or candidate.voice not in manifest.cues
            or candidate.constraints.scope_fingerprint
            != manifest.source_scope_fingerprint
            or candidate.constraints.inventory_fingerprint
            != manifest.inventory_fingerprint
        ):
            raise ValueError(
                "Ứng viên không còn khớp cảnh, lời hoặc phạm vi nguồn đã chốt."
            )
        if (
            candidate.source.media.sha256 == scene.media.sha256
            and candidate.source.range == scene.source_range
        ):
            raise ValueError("Ứng viên thay thế phải khác đoạn cảnh hiện tại.")


VisualDocument = Annotated[
    VisionObservation
    | HumanVisionReview
    | VisionTask
    | SceneCandidate
    | TimelineManifest
    | SceneEditCommand,
    Field(discriminator="record_type"),
]
VISUAL_DOCUMENT = TypeAdapter(VisualDocument)
