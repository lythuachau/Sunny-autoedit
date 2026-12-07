from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from typing import Literal, Self

from pydantic import Field, model_validator

from .product_scope import SourceSegment, evaluate_sources
from .project import fingerprint
from .vision import SourceRegistry, VisionExecutionError, remaining_seconds
from .visual_memory import MemoryReuse
from .visual_models import (
    ConstraintReference,
    ContentHash,
    Description,
    HumanVisionReview,
    Identifier,
    ObservationReference,
    SceneCandidate,
    SourceWindow,
    VisionObservation,
    VisionRecipe,
    VisualModel,
    VisualRange,
    VoiceCue,
    timeline_time_us,
)


class SceneContext(VisualModel):
    previous: SourceWindow | None = None
    following: SourceWindow | None = None
    used: list[SourceWindow] = Field(default_factory=list, max_length=3000)
    reserved_hashes: list[ContentHash] = Field(default_factory=list, max_length=500)

    def occupied(self) -> list[SourceWindow]:
        return self.used + [part for part in (self.previous, self.following) if part]


class CandidateRequest(VisualModel):
    voice: VoiceCue
    vision_recipe: VisionRecipe
    script: str = Field(min_length=1, max_length=32000)
    script_hash: ContentHash
    script_start: int = Field(ge=0)
    script_end: int = Field(gt=0)
    production_date: str
    source_policy: Literal["same_day", "prefer_same_day", "library"] = "prefer_same_day"
    frame_count: int = Field(ge=1, le=900)
    incoming_frames: int = Field(default=0, ge=0, le=60)
    outgoing_frames: int = Field(default=0, ge=0, le=60)
    maximum_candidates: int = Field(default=8, ge=1, le=12)
    context: SceneContext = Field(default_factory=SceneContext)

    @model_validator(mode="after")
    def validate_binding(self) -> Self:
        if (
            self.script_end > len(self.script)
            or self.script_end <= self.script_start
            or self.script[self.script_start : self.script_end] != self.voice.text
        ):
            raise ValueError("Câu voice cần đúng vị trí trong kịch bản đã chốt.")
        if (
            abs(self.voice.range.duration_us - timeline_time_us(self.frame_count))
            > 33_334
        ):
            raise ValueError("Thời lượng cảnh lệch quá một frame so với câu voice.")
        if date.fromisoformat(self.production_date).isoformat() != self.production_date:
            raise ValueError("Ngày dựng cần đúng định dạng ISO.")
        return self


class CandidateEvidence(VisualModel):
    observation: VisionObservation
    reviews: list[HumanVisionReview] = Field(max_length=1000)
    memory_fingerprint: ContentHash

    @model_validator(mode="after")
    def validate_reviews(self) -> Self:
        for review in self.reviews:
            review.observation.validate_observation(self.observation)
        if len({r.review_id for r in self.reviews}) != len(self.reviews):
            raise ValueError("Lịch sử xác nhận không được trùng mã.")
        return self


class CandidateRejection(VisualModel):
    source_hash: ContentHash
    reason: Description


class PreparedCandidates(VisualModel):
    request: CandidateRequest
    snapshot_fingerprint: ContentHash
    scope: dict
    candidates: list[SceneCandidate] = Field(max_length=12)
    evidence: list[CandidateEvidence] = Field(max_length=12)
    rejected: list[CandidateRejection]
    analysis_required: list[ContentHash]
    truncated: bool

    def fingerprint(self) -> str:
        return fingerprint(self.model_dump(mode="json"))


class SemanticEvidence(VisualModel):
    observation_id: Identifier
    frame_index: int = Field(ge=1, le=6)


class SemanticDecision(VisualModel):
    candidate_id: Identifier
    fit: Literal["direct", "supporting", "unrelated", "insufficient_evidence"]
    neighbor_fit: Literal["smooth", "neutral", "awkward", "unknown"]
    rationale: str = Field(min_length=1, max_length=1200, pattern=r"\S")
    evidence: list[SemanticEvidence] = Field(max_length=12)

    @model_validator(mode="after")
    def validate_evidence(self) -> Self:
        keys = [(part.observation_id, part.frame_index) for part in self.evidence]
        if len(keys) != len(set(keys)):
            raise ValueError("Bằng chứng xếp hạng không được trùng.")
        if self.fit in {"direct", "supporting"} and not keys:
            raise ValueError("Kết luận khớp lời cần bằng chứng khung hình.")
        return self


class SemanticReply(VisualModel):
    input_fingerprint: ContentHash
    decisions: list[SemanticDecision] = Field(min_length=1, max_length=12)


class RankedCandidate(VisualModel):
    candidate: SceneCandidate
    assessment: SemanticDecision
    review_state: Literal["unreviewed", "needs_review"]


class CandidateResult(VisualModel):
    input_fingerprint: ContentHash
    state: Literal["proposed", "needs_review", "missing_sources", "needs_analysis"]
    ranked: list[RankedCandidate]
    rejected: list[CandidateRejection]
    analysis_required: list[ContentHash]
    truncated: bool


@dataclass(frozen=True)
class ScopeSnapshot:
    stock: dict
    intent_status: dict
    script: str
    script_hash: str

    def fingerprint(self) -> str:
        return fingerprint(
            {
                "stock": self.stock,
                "intent": self.intent_status,
                "script": self.script,
                "script_hash": self.script_hash,
            }
        )


class StaleCandidates(ValueError):
    pass


class CandidateService:
    def __init__(
        self,
        registry: SourceRegistry,
        load_snapshot: Callable[[], ScopeSnapshot],
        load_memories: Callable[[str], list[MemoryReuse]],
        *,
        replacement_source_hash: str | None = None,
    ):
        self.registry = registry
        self.load_snapshot = load_snapshot
        self.load_memories = load_memories
        self.replacement_source_hash = replacement_source_hash

    def prepare(self, request: CandidateRequest, deadline: float) -> PreparedCandidates:
        request = CandidateRequest.model_validate(request).model_copy(deep=True)
        remaining_seconds(deadline)
        snapshot = deepcopy(self.load_snapshot())
        if (
            request.script != snapshot.script
            or request.script_hash != snapshot.script_hash
        ):
            raise StaleCandidates("Kịch bản đã đổi; cần tải lại câu voice.")
        status = snapshot.intent_status
        if status["state"] == "confirmed" and (
            status["record"]["script_hash"] != request.script_hash
            or status["revision"] != status["record"]["revision"]
        ):
            raise StaleCandidates(
                "Xác nhận sản phẩm không thuộc kịch bản/phiên bản này."
            )
        stock = snapshot.stock
        if self.replacement_source_hash is not None:
            stock = stock | {
                "items": [
                    item
                    for item in stock["items"]
                    if item["sha256"] == self.replacement_source_hash
                ]
            }
        evaluation = evaluate_sources(
            stock,
            status,
            script=request.script,
            day=request.production_date,
            source_policy=request.source_policy,
            script_start=request.script_start,
            script_end=request.script_end,
            source_use="replacement"
            if self.replacement_source_hash is not None
            else "automatic",
        )
        rejected = [
            CandidateRejection(source_hash=row["source_hash"], reason=row["reason"])
            for row in evaluation["rejected"]
        ]
        evidence_by_id, pools, analysis_required = {}, defaultdict(dict), set()
        occupied = request.context.occupied()
        reuse_sources = (
            status["record"]["intent"].get("reuse_sources", True)
            if status["state"] == "confirmed"
            else True
        )
        verified, memories = set(), {}
        for item in evaluation["candidates"]:
            remaining_seconds(deadline)
            digest = item["sha256"]
            reason = ""
            if digest in request.context.reserved_hashes:
                reason = "Nguồn đã dành riêng cho bài khác."
            elif not reuse_sources and any(
                part.media.sha256 == digest for part in occupied
            ):
                reason = "Phạm vi bài không cho phép dùng lại video này."
            elif (
                type(item["identity_revision"]) is not int
                or item["identity_revision"] < 1
            ):
                reason = "Nhãn nguồn chưa có phiên bản xác nhận để đối chiếu."
            if reason:
                rejected.append(CandidateRejection(source_hash=digest, reason=reason))
                continue
            registrations = [
                entry
                for entry in self.registry.sources.values()
                if entry.media.sha256 == digest
            ]
            if not registrations:
                rejected.append(
                    CandidateRejection(
                        source_hash=digest,
                        reason="Nguồn chưa được đăng ký trên PC này.",
                    )
                )
                continue
            registration = min(registrations, key=lambda entry: entry.media.media_id)
            media = registration.media
            if item["duration_us"] != media.duration_us:
                raise StaleCandidates("Thời lượng nguồn khác bản đã đăng ký.")
            if digest not in verified:
                try:
                    self.registry.verify(media.media_id, digest, deadline)
                except (OSError, VisionExecutionError):
                    rejected.append(
                        CandidateRejection(
                            source_hash=digest,
                            reason="Tệp nguồn đã đổi hoặc chưa sẵn sàng.",
                        )
                    )
                    continue
                verified.add(digest)
                memories[digest] = self.load_memories(digest)
            segment = SourceSegment.model_validate(item["segment"], strict=True)
            if segment.end_us > media.duration_us:
                raise StaleCandidates("Nhãn đoạn nguồn vượt thời lượng video.")
            matched = False
            for reused in memories[digest]:
                if not reused.synchronized:
                    continue
                memory = reused.memory
                observation = VisionObservation.model_validate(memory.observation)
                reused.task.validate_result(observation)
                if observation.input.recipe != request.vision_recipe:
                    continue
                proof = CandidateEvidence(
                    observation=observation,
                    reviews=list(memory.reviews),
                    memory_fingerprint=memory.fingerprint,
                )
                if observation.input.source.media.sha256 != digest:
                    raise ValueError("Trí nhớ không thuộc hash nguồn được yêu cầu.")
                if observation.input.source.media.duration_us != media.duration_us:
                    raise StaleCandidates("Trí nhớ mang thời lượng nguồn khác.")
                if observation.reply.status != "observed" or (
                    proof.reviews and proof.reviews[-1].verdict == "rejected"
                ):
                    continue
                observed = observation.input.source.range
                left, right = (
                    max(segment.start_us, observed.start_us),
                    min(segment.end_us, observed.end_us),
                )
                ranges = [(left, right)] if left < right else []
                for used in occupied:
                    if used.media.sha256 == digest:
                        ranges = subtract_interval(ranges, used.range)
                for left, right in ranges:
                    for start_frame in window_starts(left, right, request):
                        start_us = timeline_time_us(start_frame)
                        source = SourceWindow(
                            media=media,
                            range=VisualRange(
                                start_us=start_us,
                                end_us=start_us + timeline_time_us(request.frame_count),
                            ),
                        )
                        if (
                            start_us - timeline_time_us(request.incoming_frames) < left
                            or source.range.end_us
                            + timeline_time_us(request.outgoing_frames)
                            > right
                        ):
                            continue
                        indices = available_frames(observation, source.range)
                        if not indices:
                            continue
                        reference = ObservationReference(
                            observation_id=observation.observation_id,
                            revision=observation.revision,
                            fingerprint=observation.fingerprint(),
                        )
                        warnings = [
                            "Quan sát lấy mẫu, không phải xác minh toàn bộ chuyển động hoặc chất liệu."
                        ]
                        if not proof.reviews or proof.reviews[-1].verdict != "approved":
                            warnings.append(
                                "Quan sát chưa được người dùng duyệt hoặc có bản sửa riêng cần xem lại."
                            )
                        candidate = SceneCandidate(
                            candidate_id="pending",
                            source=source,
                            frame_count=request.frame_count,
                            voice=request.voice,
                            constraints=ConstraintReference(
                                scope_fingerprint=fingerprint(
                                    {
                                        "status": status,
                                        "scope": evaluation["scope"],
                                        "request": request.model_dump(mode="json"),
                                    }
                                ),
                                inventory_fingerprint=fingerprint(snapshot.stock),
                                identity_revision=item["identity_revision"],
                            ),
                            observations=[reference],
                            rationale="Đã qua ràng buộc nguồn; chờ xếp độ khớp lời.",
                            warnings=warnings,
                        )
                        candidate = candidate.model_copy(
                            update={
                                "candidate_id": "scene_"
                                + candidate.selection_key()[:32]
                            }
                        )
                        candidate.validate_observations([observation])
                        existing = evidence_by_id.get(observation.observation_id)
                        if existing is not None and existing != proof:
                            raise StaleCandidates(
                                "Trí nhớ đã đổi trong lúc lấy ứng viên."
                            )
                        evidence_by_id[observation.observation_id] = proof
                        pools[digest][candidate.candidate_id] = candidate
                        matched = True
            if not matched:
                if not memories[digest] or not any(
                    part.synchronized
                    and part.memory.observation.reply.status == "observed"
                    and part.memory.observation.input.recipe == request.vision_recipe
                    for part in memories[digest]
                ):
                    analysis_required.add(digest)
                    reason = "Chưa có quan sát đã đồng bộ; cần đọc nguồn trước khi chọn cảnh."
                else:
                    reason = "Quan sát bị từ chối, thiếu phạm vi/thời lượng/bằng chứng hoặc đoạn đã dùng."
                rejected.append(CandidateRejection(source_hash=digest, reason=reason))
        queues = [
            sorted(
                pool.values(),
                key=lambda part: (part.source.range.start_us, part.candidate_id),
            )
            for _, pool in sorted(pools.items())
        ]
        candidates = [
            queue[index]
            for index in range(max(map(len, queues), default=0))
            for queue in queues
            if index < len(queue)
        ]
        truncated = len(candidates) > request.maximum_candidates
        candidates = candidates[: request.maximum_candidates]
        selected_ids = {
            ref.observation_id for part in candidates for ref in part.observations
        }
        if self.load_snapshot().fingerprint() != snapshot.fingerprint():
            raise StaleCandidates("Nhãn hoặc kịch bản đã đổi trong lúc kiểm nguồn.")
        return PreparedCandidates(
            request=request,
            snapshot_fingerprint=snapshot.fingerprint(),
            scope=evaluation["scope"] | {"allow_nearest": True}
            if evaluation["allow_nearest"]
            else evaluation["scope"],
            candidates=candidates,
            evidence=[
                proof
                for key, proof in sorted(evidence_by_id.items())
                if key in selected_ids
            ],
            rejected=list({(r.source_hash, r.reason): r for r in rejected}.values()),
            analysis_required=sorted(analysis_required),
            truncated=truncated,
        )

    def complete(
        self, prepared: PreparedCandidates, reply: SemanticReply, deadline: float
    ) -> CandidateResult:
        prepared = PreparedCandidates.model_validate(prepared)
        reply = SemanticReply.model_validate(reply)
        expected = prepared.fingerprint()
        current = self.prepare(prepared.request, deadline)
        if current.fingerprint() != expected:
            raise StaleCandidates(
                "Nguồn, nhãn, lịch sử hoặc ngữ cảnh đã đổi; không dùng phản hồi cũ."
            )
        if reply.input_fingerprint != expected:
            raise ValueError("Phản hồi xếp hạng không thuộc đầu vào đã chốt.")
        candidates = {part.candidate_id: part for part in prepared.candidates}
        decisions = {part.candidate_id: part for part in reply.decisions}
        if len(decisions) != len(reply.decisions) or set(decisions) != set(candidates):
            raise ValueError(
                "Phản hồi phải đối chiếu đúng tập ứng viên, không thêm/bớt/trùng."
            )
        proofs = {part.observation.observation_id: part for part in prepared.evidence}
        ranked, rejected = [], list(prepared.rejected)
        for decision in reply.decisions:
            candidate = candidates[decision.candidate_id]
            allowed = {ref.observation_id for ref in candidate.observations}
            if (
                not any(
                    neighbor_observations(prepared, side)
                    for side in ("previous", "following")
                )
                and decision.neighbor_fit != "unknown"
            ):
                raise ValueError(
                    "Chưa có bằng chứng cảnh bên cạnh thì không kết luận nối cảnh."
                )
            for part in decision.evidence:
                if (
                    part.observation_id not in allowed
                    or part.frame_index
                    not in available_frames(
                        proofs[part.observation_id].observation, candidate.source.range
                    )
                ):
                    raise ValueError(
                        "Bằng chứng không thuộc đúng ứng viên và đoạn nguồn."
                    )
            nearest = decision.fit in {"insufficient_evidence", "unrelated"}
            if nearest and prepared.scope.get("allow_nearest") is not True:
                rejected.append(
                    CandidateRejection(
                        source_hash=candidate.source.media.sha256,
                        reason=decision.rationale,
                    )
                )
                continue
            reviewed = all(
                proofs[ref.observation_id].reviews
                and proofs[ref.observation_id].reviews[-1].verdict == "approved"
                for ref in candidate.observations
            )
            candidate = candidate.model_copy(
                update={
                    "rationale": "Minh họa chung từ giỏ của bài; hình không diễn tả trực tiếp câu voice."
                    if nearest
                    else decision.rationale,
                    "warnings": candidate.warnings
                    + [
                        "Cảnh gần nhất trong giỏ; dùng để minh họa, chưa xác nhận khớp lời."
                    ]
                    if nearest
                    else candidate.warnings,
                }
            )
            ranked.append(
                RankedCandidate(
                    candidate=candidate,
                    assessment=decision,
                    review_state="unreviewed"
                    if decision.fit == "direct" and reviewed
                    else "needs_review",
                )
            )
        context = prepared.request.context
        neighbors = {
            part.media.sha256 for part in (context.previous, context.following) if part
        }
        counts = Counter(part.media.sha256 for part in context.occupied())
        ranked.sort(
            key=lambda part: (
                {
                    "direct": 0,
                    "supporting": 1,
                    "insufficient_evidence": 2,
                    "unrelated": 3,
                }[part.assessment.fit],
                {"smooth": 0, "neutral": 1, "unknown": 1, "awkward": 2}[
                    part.assessment.neighbor_fit
                ],
                part.candidate.source.media.sha256 in neighbors,
                counts[part.candidate.source.media.sha256],
                part.candidate.candidate_id,
            )
        )
        state = (
            "proposed"
            if ranked and ranked[0].review_state == "unreviewed"
            else "needs_review"
            if ranked
            else "needs_analysis"
            if prepared.analysis_required
            else "missing_sources"
        )
        return CandidateResult(
            input_fingerprint=expected,
            state=state,
            ranked=ranked,
            rejected=rejected,
            analysis_required=prepared.analysis_required,
            truncated=prepared.truncated,
        )

    def empty_result(
        self, prepared: PreparedCandidates, deadline: float
    ) -> CandidateResult:
        prepared = PreparedCandidates.model_validate(prepared)
        if prepared.candidates:
            raise ValueError("Còn ứng viên cần xếp hạng; không bỏ qua bước ngữ nghĩa.")
        if (
            self.prepare(prepared.request, deadline).fingerprint()
            != prepared.fingerprint()
        ):
            raise StaleCandidates("Dữ liệu đã đổi; cần lấy lại ứng viên.")
        return CandidateResult(
            input_fingerprint=prepared.fingerprint(),
            state="needs_analysis" if prepared.analysis_required else "missing_sources",
            ranked=[],
            rejected=prepared.rejected,
            analysis_required=prepared.analysis_required,
            truncated=prepared.truncated,
        )


def subtract_interval(
    ranges: list[tuple[int, int]], occupied: VisualRange
) -> list[tuple[int, int]]:
    result = []
    for left, right in ranges:
        if occupied.end_us <= left or occupied.start_us >= right:
            result.append((left, right))
        else:
            if left < occupied.start_us:
                result.append((left, occupied.start_us))
            if occupied.end_us < right:
                result.append((occupied.end_us, right))
    return result


def window_starts(left: int, right: int, request: CandidateRequest) -> list[int]:
    earliest = left + timeline_time_us(request.incoming_frames)
    latest = (
        right
        - timeline_time_us(request.frame_count)
        - timeline_time_us(request.outgoing_frames)
    )
    first = (earliest * 30 - 15 + 999_999) // 1_000_000
    last = (latest * 30 + 14) // 1_000_000
    if first > last:
        return []
    return sorted({first, (first + last) // 2, last})


def available_frames(observation: VisionObservation, window: VisualRange) -> list[int]:
    return [
        index
        for index, frame in enumerate(observation.input.frames, 1)
        if window.start_us <= frame.source_time_us < window.end_us
    ]


def neighbor_observations(prepared: PreparedCandidates, side: str) -> list[str]:
    neighbor = getattr(prepared.request.context, side)
    if neighbor is None:
        return []
    return [
        proof.observation.observation_id
        for proof in prepared.evidence
        if proof.observation.input.source.media.sha256 == neighbor.media.sha256
        and proof.observation.input.source.range.start_us <= neighbor.range.start_us
        and proof.observation.input.source.range.end_us >= neighbor.range.end_us
        and (not proof.reviews or proof.reviews[-1].verdict != "rejected")
    ]


def semantic_payload(prepared: PreparedCandidates) -> dict:
    prepared = PreparedCandidates.model_validate(prepared)
    request = prepared.request
    if not prepared.candidates:
        raise ValueError("Không có ứng viên hợp lệ; không gửi yêu cầu AI.")
    observations = []
    for proof in prepared.evidence:
        observation = proof.observation
        observations.append(
            {
                "observation_id": observation.observation_id,
                "source_hash": observation.input.source.media.sha256,
                "observed_range": observation.input.source.range.model_dump(),
                "frames": [
                    frame.model_dump()
                    | {
                        "source_time_us": observation.input.frames[
                            frame.frame_index - 1
                        ].source_time_us
                    }
                    for frame in observation.reply.frames
                ],
                "changes": [
                    change.model_dump() for change in observation.reply.changes
                ],
                "limitations": observation.reply.limitations,
                "human_review": proof.reviews[-1].model_dump(mode="json")
                if proof.reviews
                else None,
            }
        )
    by_id = {
        proof.observation.observation_id: proof.observation
        for proof in prepared.evidence
    }
    return {
        "input_fingerprint": prepared.fingerprint(),
        "voice_text": request.voice.text,
        "text_before": request.script[
            max(0, request.script_start - 220) : request.script_start
        ],
        "text_after": request.script[request.script_end : request.script_end + 220],
        "scope_kind": prepared.scope["kind"],
        "source_identity": "Đã lọc SKU/thuộc tính bằng nhãn xác nhận; không suy lại từ hình hoặc lời.",
        "candidates": [
            {
                "candidate_id": candidate.candidate_id,
                "source_hash": candidate.source.media.sha256,
                "range": candidate.source.range.model_dump(),
                "allowed_evidence": [
                    {
                        "observation_id": ref.observation_id,
                        "frame_indices": available_frames(
                            by_id[ref.observation_id], candidate.source.range
                        ),
                    }
                    for ref in candidate.observations
                ],
            }
            for candidate in prepared.candidates
        ],
        "observations": observations,
        "neighbors": {
            side: {
                "source": neighbor.model_dump(),
                "observations": neighbor_observations(prepared, side),
            }
            if (neighbor := getattr(request.context, side))
            else None
            for side in ("previous", "following")
        },
    }
