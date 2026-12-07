from __future__ import annotations

import time
from collections.abc import Callable
from math import ceil
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import Field, model_validator

from .media import file_hash, probe_media
from .models import JewelryPlan
from .product_scope import evaluate_sources
from .project import atomic_json, fingerprint
from .scene_candidates import CandidateService, PreparedCandidates, SemanticReply
from .validation import plan_fingerprint
from .vision import VisionExecutionError
from .visual_models import ContentHash, VisualModel

POLICY = "observed_visual_draft_v1"


class VisualSelection(VisualModel):
    shot_index: int = Field(ge=0, le=2999, strict=True)
    prepared: PreparedCandidates
    reply: SemanticReply

    @model_validator(mode="after")
    def matching_input(self):
        if self.reply.input_fingerprint != self.prepared.fingerprint():
            raise ValueError("Đề xuất không thuộc câu voice đã chuẩn bị.")
        return self


class VisualDraftManifest(VisualModel):
    policy: Literal["observed_visual_draft_v1"] = POLICY
    job_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    batch_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    baseline_fingerprint: ContentHash
    plan_fingerprint: ContentHash
    clock_fingerprint: ContentHash
    configuration_fingerprint: ContentHash
    selections: list[VisualSelection] = Field(max_length=3000)
    carried: dict[str, ContentHash] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    automatic_correction_limit: Literal[0] = 0
    final_video_watched: Literal[False] = False

    @model_validator(mode="after")
    def unique_shots(self):
        indices = [part.shot_index for part in self.selections]
        if len(indices) != len(set(indices)):
            raise ValueError("Một cảnh chỉ nhận một lượt đề xuất đã chốt.")
        return self


def clock_fingerprint(plan: JewelryPlan) -> str:
    return fingerprint(
        {
            "audio": plan.audio.model_dump(),
            "caption_script": plan.caption_script,
            "caption_timing_source": plan.caption_timing_source,
            "caption_products": plan.caption_products,
            "configuration": plan.configuration_fingerprint,
            "shots": [
                [
                    shot.target_start_us,
                    shot.duration_us,
                    shot.transition_name,
                    shot.transition_duration_us,
                ]
                for shot in plan.shots
            ],
        }
    )


def unsealed_fingerprint(plan: JewelryPlan) -> str:
    unsealed = plan.model_copy(deep=True)
    unsealed.product_scope.pop("visual_draft", None)
    unsealed.source_scope_fingerprint = fingerprint(unsealed.product_scope)
    return plan_fingerprint(unsealed)


def selection_proof(selection: VisualSelection, ranked) -> dict:
    return {
        "policy": POLICY,
        "input_fingerprint": selection.prepared.fingerprint(),
        "candidate": ranked.candidate.model_dump(mode="json"),
        "assessment": ranked.assessment.model_dump(mode="json"),
        "review_state": ranked.review_state,
        "needs_review": True,
    }


class VisualDrafts:
    def __init__(self, jobs, service_for: Callable[[str], CandidateService]):
        self.jobs = jobs
        self.service_for = service_for

    def apply(self, baseline: JewelryPlan, selections: list[VisualSelection]):
        revision = self.jobs.get(baseline.job_id).revision
        plan = self.freeze(baseline, selections)
        ready = self.jobs.set_plan(plan.job_id, plan, expected_revision=revision)
        return self.publish_summary(ready, plan)

    def publish_summary(self, job, plan: JewelryPlan):
        from .product_planning import is_nearest_source

        self.validate(job, plan)
        actual = [
            shot for shot in plan.shots if not shot.source_evidence.get("placeholder")
        ]
        count = len(plan.shots) - len(actual)
        nearest_count = sum(is_nearest_source(shot) for shot in actual)
        details = [
            {
                "shot_index": index + 1,
                "file_name": shot.asset.file_name,
                "spoken_text": plan.caption_script[
                    shot.source_evidence["script_start"] : shot.source_evidence[
                        "script_end"
                    ]
                ],
                "target_start_us": shot.target_start_us,
                "duration_us": shot.duration_us,
                "source_start_us": shot.source_start_us,
                "placeholder": bool(shot.source_evidence.get("placeholder")),
                "source_fit": "nearest"
                if is_nearest_source(shot)
                else shot.source_evidence.get("source_fit"),
                "reason": shot.rationale,
                "visual": shot.source_evidence.get("visual"),
            }
            for index, shot in enumerate(plan.shots)
        ]
        path = (
            self.jobs.base.folder(job.job_id)
            / f"visual_source_decisions_r{job.revision}.json"
        )
        atomic_json(
            path,
            {
                "policy": POLICY,
                "scope": plan.product_scope,
                "shots": details,
                "placeholder_count": count,
                "nearest_count": nearest_count,
                "source_requirements_met": not (count or nearest_count),
                "pc_visual_review_required": True,
            },
        )
        summary = job.verification.get("auto_plan_summary", {}) | {
            "sku_match_method": POLICY,
            "placeholder_count": count,
            "nearest_count": nearest_count,
            "shots_detail": details,
            "source_coverage_pct": round(
                sum(shot.duration_us for shot in actual) / plan.audio.duration_us * 100,
                2,
            ),
            "unique_broll_files": len({shot.asset.sha256 for shot in actual}),
            "allocated_pool_sec": round(
                sum(
                    {
                        shot.asset.sha256: shot.asset.duration_us for shot in actual
                    }.values()
                )
                / 1e6,
                2,
            ),
            "overlapping_source_frames_sec": 0,
            "cross_job_reuse_count": len(
                {shot.asset.sha256 for shot in actual}
                & {
                    row["sha256"]
                    for row in self.jobs.ledger.list(job.batch_id)
                    if row["job_id"] != job.job_id
                }
            ),
            "sku_warning": f"{count} khung chờ · {nearest_count} cảnh gần nhất; xem lại trước khi bàn giao.",
            "visual_review_required": True,
            "source_decisions_path": str(path),
            "source_decisions_hash": file_hash(path),
        }
        return self.jobs._update(
            job,
            job.state,
            "Đã chốt nháp theo quan sát; chưa duyệt hình hoặc xuất video",
            verification=job.verification
            | {
                "auto_plan_summary": summary,
                "source_placeholder_count": count,
                "source_nearest_count": nearest_count,
                "product_scope": plan.product_scope,
            },
        )

    def freeze(
        self, baseline: JewelryPlan, selections: list[VisualSelection]
    ) -> JewelryPlan:
        from .product_planning import _inspect

        plan = baseline.model_copy(deep=True)
        current = self.jobs.get(plan.job_id)
        if (
            current.state != "plan_ready"
            or not current.plan_path
            or plan_fingerprint(
                JewelryPlan.model_validate_json(Path(current.plan_path).read_bytes())
            )
            != plan_fingerprint(baseline)
        ):
            raise ValueError("Kế hoạch gốc đã đổi hoặc đã dựng; không ghi đè bản mới.")
        if (
            not plan.product_scope
            or "visual_draft" in plan.product_scope
            or plan.caption_timing_source != "recognized_words"
        ):
            raise ValueError("Cần kế hoạch nguồn đã khóa và mốc lời nhận dạng thật.")
        choices = {
            part.shot_index: (part, *self.resolve(plan, part)) for part in selections
        }
        if len(choices) != len(selections):
            raise ValueError("Một cảnh không nhận hai lựa chọn.")
        folder = self.jobs.base.folder(plan.job_id) / (
            "product_scope_visual_" + uuid4().hex[:8]
        )
        carried = {}
        for index, shot in enumerate(plan.shots):
            incoming = (
                (plan.shots[index - 1].transition_duration_us + 1) // 2 if index else 0
            )
            outgoing = (shot.transition_duration_us + 1) // 2
            original = shot.source_evidence
            proof = {
                key: original[key]
                for key in ("script_start", "script_end", "scope", "rejected_counts")
            }
            if index in choices:
                selection, ranked, service = choices[index]
                source = ranked.candidate.source
                snapshot = service.load_snapshot()
                evaluation = evaluate_sources(
                    snapshot.stock,
                    snapshot.intent_status,
                    script=selection.prepared.request.script,
                    day=selection.prepared.request.production_date,
                    source_policy=selection.prepared.request.source_policy,
                    script_start=proof["script_start"],
                    script_end=proof["script_end"],
                )
                item = next(
                    (
                        item
                        for item in evaluation["candidates"]
                        if item["sha256"] == source.media.sha256
                        and item["segment"]["start_us"]
                        <= source.range.start_us - incoming
                        and item["segment"]["end_us"]
                        >= source.range.start_us + shot.duration_us + outgoing
                    ),
                    None,
                )
                if item is None:
                    raise ValueError("Cảnh đã chọn không còn đủ phạm vi và handle.")
                shot.asset = probe_media(
                    service.registry.get(source.media.media_id).path
                )
                shot.source_start_us = source.range.start_us
                shot.product_id = "+".join(item["effective_sku_ids"]) or "NEUTRAL"
                proof.update(
                    placeholder=False,
                    source_fit=item["source_fit"],
                    label_fingerprint=item["label_fingerprint"],
                    segment=item["segment"],
                    file_stamp=item["file_stamp"],
                    inspection=_inspect(
                        item,
                        shot.source_start_us - incoming,
                        shot.duration_us + incoming + outgoing,
                        folder / "inspection",
                        Path(plan.repo_root),
                    ),
                    visual=selection_proof(selection, ranked),
                )
                shot.rationale = ranked.candidate.rationale
            else:
                if original.get("placeholder"):
                    raise ValueError(
                        "Bản cũ còn khung chờ. Lập lại kế hoạch từ giỏ video trước khi dựng."
                    )
                proof = original | {"review_broll": True}
                shot.rationale = "Giữ đoạn đã chọn từ giỏ video; chưa xác nhận khớp lời. Xem lại B-roll."
                proof["reason"] = shot.rationale
                shot.source_evidence = proof
                carried[str(index)] = fingerprint(shot.model_dump(mode="json"))
            proof["reason"] = shot.rationale
            shot.source_evidence = proof
        plan.source_scope_fingerprint = fingerprint(plan.product_scope)
        if clock_fingerprint(plan) != clock_fingerprint(baseline):
            raise ValueError("Đổi cảnh đã làm thay đổi mốc lời, phụ đề hoặc cấu hình.")
        manifest = VisualDraftManifest(
            job_id=plan.job_id,
            batch_id=plan.batch_id,
            baseline_fingerprint=plan_fingerprint(baseline),
            plan_fingerprint=unsealed_fingerprint(plan),
            clock_fingerprint=clock_fingerprint(plan),
            configuration_fingerprint=plan.configuration_fingerprint,
            selections=selections,
            carried=carried,
        )
        path = folder / "visual_manifest.json"
        atomic_json(path, manifest.model_dump(mode="json"))
        plan.product_scope["visual_draft"] = {
            "policy": POLICY,
            "manifest_path": str(path),
            "manifest_hash": file_hash(path),
        }
        plan.source_scope_fingerprint = fingerprint(plan.product_scope)
        self.validate(self.jobs.get(plan.job_id), plan)
        return JewelryPlan.model_validate(plan.model_dump())

    def resolve(self, plan: JewelryPlan, selection: VisualSelection):
        if selection.shot_index >= len(plan.shots):
            raise ValueError("Đề xuất nằm ngoài kế hoạch dựng.")
        shot = plan.shots[selection.shot_index]
        request = selection.prepared.request
        incoming = (
            plan.shots[selection.shot_index - 1].transition_duration_us
            if selection.shot_index
            else 0
        )
        proof = shot.source_evidence
        if (
            request.voice.audio_hash != plan.audio.source_hash
            or request.voice.range.start_us != shot.target_start_us
            or request.voice.range.end_us != shot.target_start_us + shot.duration_us
            or request.voice.text
            != plan.caption_script[proof["script_start"] : proof["script_end"]]
            or (request.script_start, request.script_end)
            != (proof["script_start"], proof["script_end"])
            or request.script != plan.caption_script
            or request.script_hash != plan.product_scope["script_hash"]
            or request.source_policy != plan.product_scope["source_policy"]
            or request.production_date != plan.product_scope["production_date"]
            or request.frame_count != round(shot.duration_us * 30 / 1e6)
            or request.incoming_frames != ceil(incoming * 15 / 1e6)
            or request.outgoing_frames != ceil(shot.transition_duration_us * 15 / 1e6)
        ):
            raise ValueError(
                "Đề xuất đổi mốc lời, phạm vi nguồn hoặc chuyển cảnh đã chốt."
            )
        service = self.service_for(plan.job_id)
        result = service.complete(
            selection.prepared, selection.reply, time.monotonic() + 60
        )
        if not result.ranked:
            raise ValueError(
                "Chưa có đề xuất khớp lời; giữ đoạn từ giỏ video và đánh dấu Xem lại B-roll."
            )
        return result.ranked[0], service

    def validate(self, job, plan: JewelryPlan) -> dict:
        binding = (plan.product_scope or {}).get("visual_draft", {})
        folder = self.jobs.base.folder(job.job_id).resolve()
        path = Path(binding.get("manifest_path", "")).resolve(strict=True)
        if (
            binding.get("policy") != POLICY
            or not path.is_relative_to(folder)
            or path.suffix != ".json"
            or path.stat().st_size > 4_000_000
            or file_hash(path) != binding.get("manifest_hash")
        ):
            raise ValueError("Bằng chứng dựng nháp bị thiếu, đổi hoặc ngoài tác vụ.")
        manifest = VisualDraftManifest.model_validate_json(path.read_bytes())
        configuration = self.jobs.request(job.batch_id).configuration
        saved_audio = Path(job.audio_plan_path).read_text(encoding="utf-8")
        if (
            (manifest.job_id, manifest.batch_id) != (job.job_id, job.batch_id)
            or manifest.plan_fingerprint != unsealed_fingerprint(plan)
            or manifest.clock_fingerprint != clock_fingerprint(plan)
            or manifest.configuration_fingerprint != plan.configuration_fingerprint
            or configuration is None
            or configuration.fingerprint() != manifest.configuration_fingerprint
            or plan.audio != plan.audio.model_validate_json(saved_audio)
        ):
            raise ValueError("Kế hoạch không còn khớp bằng chứng và thời gian đã chốt.")
        selected = {part.shot_index: part for part in manifest.selections}
        carried = manifest.carried
        if set(carried) - {
            str(index) for index in range(len(plan.shots)) if index not in selected
        }:
            raise ValueError("Nguồn giữ lại không thuộc một cảnh riêng của kế hoạch.")
        previous_sources = []
        reserved = self.jobs.ledger.exclusive_sources(job.batch_id, job.job_id)
        if not plan.product_scope.get("reuse_sources", True):
            reserved |= {
                row["sha256"]
                for row in self.jobs.ledger.list(job.batch_id)
                if row["job_id"] != job.job_id
            }
        for index, shot in enumerate(plan.shots):
            if shot.source_evidence.get("placeholder"):
                if index in selected:
                    raise ValueError(
                        "Cảnh đã chọn bị đổi thành khung chờ ngoài manifest."
                    )
                continue
            if index not in selected:
                if (
                    carried.get(str(index)) == fingerprint(shot.model_dump(mode="json"))
                    and shot.source_evidence.get("review_broll") is True
                ):
                    continue
                raise ValueError("Cảnh thật chưa có lựa chọn theo quan sát đã chốt.")
            context = selected[index].prepared.request.context
            if (
                context.used != previous_sources
                or set(context.reserved_hashes) != reserved
                or context.previous is not None
                or context.following is not None
            ):
                raise ValueError(
                    "Ngữ cảnh hoặc nguồn dành riêng đã đổi; cần chọn lại cảnh."
                )
            ranked, service = self.resolve(plan, selected[index])
            candidate = ranked.candidate
            if (
                shot.asset.sha256 != candidate.source.media.sha256
                or Path(shot.asset.path).resolve()
                != service.registry.get(candidate.source.media.media_id).path
                or shot.source_start_us != candidate.source.range.start_us
                or shot.source_evidence.get("visual")
                != selection_proof(selected[index], ranked)
            ):
                raise ValueError("Cảnh dựng khác lựa chọn theo nội dung đã kiểm tra.")
            previous_sources.append(candidate.source)
        return binding | {
            "clock_fingerprint": manifest.clock_fingerprint,
            "automatic_correction_limit": 0,
        }


def post_build_audit(
    job,
    plan: JewelryPlan,
    destination: Path,
    revalidate: Callable,
    native_verification: dict,
) -> dict:
    from .validation import draft_fingerprint

    state, reason = "valid", ""
    try:
        revalidate(job, plan)
    except (OSError, ValueError, KeyError, TypeError, VisionExecutionError) as error:
        state, reason = "stale", type(error).__name__
    if not native_verification.get("structural_passed"):
        state, reason = "stale", "native_structure_unverified"
    scenes = [
        {
            "shot_index": index + 1,
            "start_us": shot.target_start_us,
            "duration_us": shot.duration_us,
            "state": "missing_sources"
            if shot.source_evidence.get("placeholder")
            else "needs_review",
            "rationale": shot.rationale,
            "candidate_id": shot.source_evidence.get("visual", {})
            .get("candidate", {})
            .get("candidate_id"),
        }
        for index, shot in enumerate(plan.shots)
    ]
    return {
        "policy": POLICY,
        "state": state,
        "stale_reason": reason,
        "plan_file_hash": file_hash(Path(job.plan_path)),
        "plan_fingerprint": plan_fingerprint(plan),
        "clock_fingerprint": clock_fingerprint(plan),
        "draft_fingerprint": draft_fingerprint(destination),
        "configuration_fingerprint": plan.configuration_fingerprint,
        "missing_sources_count": sum(
            scene["state"] == "missing_sources" for scene in scenes
        ),
        "observed_scene_count": sum(
            scene["candidate_id"] is not None for scene in scenes
        ),
        "requires_human_review": True,
        "native_structural_passed": native_verification.get("structural_passed")
        is True,
        "caption_review_count": native_verification.get("caption_timing", {}).get(
            "manual_count", 0
        ),
        "final_video_watched": False,
        "audit_scope": "native draft structure and bound source observations; not rendered output",
        "automatic_corrections_used": 0,
        "automatic_correction_limit": 0,
        "exported": False,
        "scenes": scenes,
    }
