from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from pydantic import Field, field_validator

from .editor_operations import workflow_lock
from .handoff_service import HandoffCommand
from .media import file_hash
from .models import AudioEditPlan, JewelryPlan, ScriptReview, Transcript
from .project import LOCAL_ZONE, ProjectModel, fingerprint
from .scripts import apply_script_review
from .validation import draft_fingerprint
from .workflow import write_json


class ReviewCommand(HandoffCommand):
    expected_revision: int = Field(ge=0, strict=True)
    evidence_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirmed: bool = Field(strict=True)
    decisions: list[dict] = Field(default_factory=list, max_length=500)
    note: str = Field(min_length=1, max_length=4000)

    @field_validator("note")
    @classmethod
    def validate_note(cls, value):
        if not value.strip():
            raise ValueError("Điền ghi nhận đối chiếu trước khi xác nhận.")
        return value.strip()


class VisualDecision(ProjectModel):
    shot_index: int = Field(ge=1, strict=True)
    matches_product: bool = Field(strict=True)


def script_evidence(job) -> dict:
    audio_path = Path(job.audio_plan_path)
    audio = AudioEditPlan.model_validate_json(audio_path.read_text(encoding="utf-8"))
    candidates = (
        audio_path.parent / "script_comparison.json",
        audio_path.parent / "audio" / audio.source_hash / "script_comparison.json",
    )
    comparison_path = next((path for path in candidates if path.is_file()), None)
    comparison = (
        json.loads(comparison_path.read_text(encoding="utf-8"))
        if comparison_path
        else {}
    )
    if (
        comparison
        and comparison.get("script_hash")
        != hashlib.sha256(job.script_text.encode()).hexdigest()
    ):
        raise ValueError("Báo cáo đối chiếu không thuộc kịch bản hiện tại.")
    binding = fingerprint(
        {
            "audio_plan": file_hash(audio_path),
            "script": hashlib.sha256(job.script_text.encode()).hexdigest(),
            "comparison": file_hash(comparison_path) if comparison_path else "",
            "source": audio.source_hash,
        }
    )
    return {
        "audio": audio,
        "comparison": comparison,
        "comparison_path": comparison_path,
        "evidence_fingerprint": binding,
    }


def script_status(job) -> dict:
    try:
        evidence = script_evidence(job)
        comparison = evidence["comparison"]
        required = not comparison or comparison.get("status") not in {
            "matched",
            "reviewed",
        }
        saved_review = job.verification.get("workflow_script_review", {})
        reviewed = saved_review.get("evidence_fingerprint") == evidence[
            "evidence_fingerprint"
        ] and saved_review.get("report_hash") == file_hash(
            Path(saved_review["report_path"])
        )
        previous = str(job.verification.get("script_review_path") or "")
        if previous and comparison:
            report = json.loads(Path(previous).read_text(encoding="utf-8"))
            reviewed = reviewed or (
                report.get("status") == "reviewed"
                and report.get("script_hash") == comparison.get("script_hash")
                and report.get("transcript_hash") == comparison.get("transcript_hash")
            )
        state = "reviewed" if reviewed else "pending" if required else "matched"
        return {
            "state": state,
            "required": required and not reviewed,
            "difference_count": len(comparison.get("differences", [])),
            "label": "Đã duyệt lời đọc"
            if reviewed
            else "Lời đọc cần đối chiếu"
            if required
            else "Lời đọc khớp kịch bản",
            "evidence_fingerprint": evidence["evidence_fingerprint"],
        }
    except (OSError, ValueError, KeyError):
        return {
            "state": "unknown",
            "required": True,
            "difference_count": 0,
            "label": "Chưa đủ bằng chứng đối chiếu lời",
        }


def review_issues(job) -> list[str]:
    return [
        status["label"]
        for status in (script_status(job), visual_status(job))
        if status["required"]
    ]


def visual_status(job) -> dict:
    record = job.verification.get("workflow_visual_review", {})
    try:
        from .jobs import JewelryJobs
        from .library import ProjectLibrary

        plan = JewelryPlan.model_validate_json(
            Path(job.plan_path).read_text(encoding="utf-8")
        )
        decisions = record.get("decisions", [])
        verified = (
            record.get("plan_file_hash") == file_hash(Path(job.plan_path))
            and record.get("draft_fingerprint")
            == draft_fingerprint(JewelryJobs._active_pc_draft_path(job))
            and record.get("metadata_index_hash")
            == file_hash(Path(record["metadata_index_path"]))
            and sorted(item["shot_index"] for item in decisions)
            == list(range(1, len(plan.shots) + 1))
            and all(item["matches_product"] is True for item in decisions)
            and len(record.get("evidence_items", [])) == len(plan.shots)
            and all(
                ProjectLibrary._evidence_current(item)
                for item in record["evidence_items"]
            )
        )
        return {
            "required": not verified,
            "state": "reviewed" if verified else "pending",
            "label": "Đã duyệt hình nguồn"
            if verified
            else "Hình nguồn chưa được duyệt",
            "scene_count": len(plan.shots),
        }
    except (OSError, ValueError, KeyError, TypeError):
        return {
            "required": True,
            "state": "pending",
            "label": "Hình nguồn chưa được duyệt",
            "scene_count": 0,
        }


class WorkflowReviews:
    def __init__(self, studio):
        self.studio = studio

    def context(self, data: dict) -> dict:
        project, job, _ = self.studio.handoffs.resolve_job(
            HandoffCommand.model_validate(data), writable=True
        )
        evidence = script_evidence(job)
        return {
            "ok": True,
            "job_id": job.job_id,
            "project_root": str(project.root),
            "revision": job.revision,
            "evidence_fingerprint": evidence["evidence_fingerprint"],
            "script_status": script_status(job),
            "comparison": evidence["comparison"],
            "script_text": job.script_text,
            "audio_url": f"/api/editor/review/audio?job_id={job.job_id}&project_root={quote(str(project.root), safe='')}",
        }

    def audio(self, data: dict) -> Path:
        _, job, _ = self.studio.handoffs.resolve_job(
            HandoffCommand.model_validate(data)
        )
        evidence = script_evidence(job)
        path = Path(job.source_path).resolve(strict=True)
        if file_hash(path) != evidence["audio"].source_hash:
            raise ValueError(
                "Audio đã thay đổi; tải lại bằng chứng trước khi nghe đối chiếu."
            )
        return path

    def _visual_items(
        self, project, job, *, selected_index: int | None = None
    ) -> tuple[JewelryPlan, list[dict]]:
        from .library import ProjectLibrary

        plan = JewelryPlan.model_validate_json(
            Path(job.plan_path).read_text(encoding="utf-8")
        )
        if selected_index is not None and not 1 <= selected_index <= len(plan.shots):
            raise ValueError("Cảnh không thuộc kế hoạch dựng này.")
        library = ProjectLibrary(project, self.studio.store_root)
        items = {
            str(Path(item["path"]).resolve()): item
            for item in library.snapshot()["assets"]
        }
        evidence = []
        for index, shot in enumerate(plan.shots, 1):
            if selected_index is not None and index != selected_index:
                continue
            item = items.get(str(Path(shot.asset.path).resolve()))
            if not item or item["sha256"] != shot.asset.sha256:
                raise ValueError(
                    "Nguồn chưa có trong catalog tương ứng; kiểm tra lại hồ sơ."
                )
            metadata = fingerprint(
                {
                    key: item[key]
                    for key in ("sku_id", "variant_id", "attributes", "shoot_date")
                }
            )
            incoming = (
                (plan.shots[index - 2].transition_duration_us + 1) // 2
                if index > 1
                else 0
            )
            outgoing = (shot.transition_duration_us + 1) // 2
            records = [
                json.loads(path.read_text(encoding="utf-8"))
                for path in (library.review_folder / shot.asset.sha256).glob("*.json")
            ]
            valid = [
                record
                for record in records
                if record.get("metadata_fingerprint") == metadata
                and record.get("source_hash") == shot.asset.sha256
                and record.get("start_us", -1) <= shot.source_start_us - incoming
                and record.get("start_us", 0) + record.get("duration_us", 0)
                >= shot.source_start_us + shot.duration_us + outgoing
                and library._evidence_current(record)
            ]
            if not valid:
                raise ValueError(
                    f"Cảnh {index}: thiếu bộ ảnh đúng phạm vi nguồn; cần trích ảnh lại, không duyệt bằng ảnh khác."
                )
            record = max(valid, key=lambda value: value.get("reviewed_at", ""))
            inspection_path = Path(record["inspection_path"]).resolve(strict=True)
            contact = inspection_path.with_name("contact.png")
            if (
                not contact.is_relative_to(self.studio.store_root.resolve())
                or not contact.is_file()
            ):
                raise ValueError("Ảnh bằng chứng không nằm trong kho kiểm tra hợp lệ.")
            record = record | {
                "contact_path": str(contact),
                "contact_hash": file_hash(contact),
            }
            evidence.append(
                {
                    "shot_index": index,
                    "file_name": shot.asset.file_name,
                    "source_path": shot.asset.path,
                    "source_hash": shot.asset.sha256,
                    "sku_id": shot.product_id,
                    "source_start_us": shot.source_start_us,
                    "duration_us": shot.duration_us,
                    "record": record,
                    "contact": str(contact),
                }
            )
        return plan, evidence

    def visual_context(self, data: dict) -> dict:
        from .jobs import JewelryJobs

        project, job, _ = self.studio.handoffs.resolve_job(
            HandoffCommand.model_validate(data), writable=True
        )
        _, items = self._visual_items(project, job)
        plan_hash = file_hash(Path(job.plan_path))
        draft_hash = draft_fingerprint(JewelryJobs._active_pc_draft_path(job))
        metadata_hash = file_hash(project.metadata_index_path)
        binding = fingerprint(
            {
                "plan": plan_hash,
                "draft": draft_hash,
                "metadata": metadata_hash,
                "evidence": items,
            }
        )
        return {
            "ok": True,
            "job_id": job.job_id,
            "revision": job.revision,
            "evidence_fingerprint": binding,
            "plan_file_hash": plan_hash,
            "draft_fingerprint": draft_hash,
            "metadata_index_hash": metadata_hash,
            "items": [
                {
                    key: item[key]
                    for key in (
                        "shot_index",
                        "file_name",
                        "sku_id",
                        "source_start_us",
                        "duration_us",
                    )
                }
                | {
                    "image_url": f"/api/editor/review/image?job_id={job.job_id}&project_root={quote(str(project.root), safe='')}&shot_index={item['shot_index']}",
                    "review_method": item["record"].get("review_method", "unverified"),
                }
                for item in items
            ],
        }

    def image(self, data: dict) -> Path:
        fields = {key: data[key] for key in HandoffCommand.model_fields if key in data}
        project, job, _ = self.studio.handoffs.resolve_job(
            HandoffCommand.model_validate(fields)
        )
        _, items = self._visual_items(
            project, job, selected_index=int(data.get("shot_index", "0"))
        )
        return Path(items[0]["contact"])

    def apply_visual(self, data: dict) -> dict:
        from .jobs import JewelryJobs
        from .library import ProjectLibrary, SourceVisualReview

        command = ReviewCommand.model_validate(data)
        fields = {key: data[key] for key in HandoffCommand.model_fields if key in data}
        project, _, _ = self.studio.handoffs.resolve_job(
            HandoffCommand.model_validate(fields), writable=True
        )
        with workflow_lock(project.root):
            job = self.studio.jobs.get(command.job_id)
            if job.state not in {
                "pc_review",
                "ready_wait_export",
                "export_requested",
                "exported",
            } or job.verification.get("handoff_pending_key"):
                raise ValueError(
                    "Hồ sơ đã đổi trạng thái hoặc đang đối chiếu bàn giao; mở lại trước khi duyệt."
                )
            context = self.visual_context(fields)
            plan, items = self._visual_items(project, job)
            original_plan_hash = context["plan_file_hash"]
            original_draft_hash = context["draft_fingerprint"]
            original_metadata_hash = context["metadata_index_hash"]
            decisions = [
                VisualDecision.model_validate(item).model_dump()
                for item in command.decisions
            ]
            if (
                not command.confirmed
                or command.expected_revision != job.revision
                or command.evidence_fingerprint != context["evidence_fingerprint"]
            ):
                raise ValueError(
                    "Draft hoặc ảnh bằng chứng đã đổi; tải lại trước khi duyệt hình."
                )
            if (
                fingerprint(
                    {
                        "plan": original_plan_hash,
                        "draft": original_draft_hash,
                        "metadata": original_metadata_hash,
                        "evidence": items,
                    }
                )
                != command.evidence_fingerprint
            ):
                raise ValueError("Bộ ảnh vừa thay đổi; mở lại để xem đúng phiên bản.")
            if sorted(item.get("shot_index", 0) for item in decisions) != list(
                range(1, len(plan.shots) + 1)
            ) or any(
                type(item.get("matches_product")) is not bool for item in decisions
            ):
                raise ValueError(
                    "Cần kết luận riêng đúng một lần cho từng cảnh trong kế hoạch."
                )
            library = ProjectLibrary(project, self.studio.store_root)
            by_index = {item["shot_index"]: item for item in decisions}
            for item in items:
                if file_hash(Path(item["source_path"])) != item["source_hash"]:
                    raise ValueError(
                        "Video nguồn đã đổi so với bộ ảnh; chưa ghi nhận duyệt."
                    )
            if (
                original_plan_hash != file_hash(Path(job.plan_path))
                or original_draft_hash
                != draft_fingerprint(JewelryJobs._active_pc_draft_path(job))
                or original_metadata_hash != file_hash(project.metadata_index_path)
                or not all(library._evidence_current(item["record"]) for item in items)
            ):
                raise ValueError(
                    "Dữ liệu vừa đổi trong lúc kiểm tra; mở lại bộ ảnh trước khi duyệt."
                )
            for item in items:
                record = item["record"]
                library.review_source(
                    SourceVisualReview(
                        source_path=item["source_path"],
                        source_hash=item["source_hash"],
                        inspection_path=record["inspection_path"],
                        frame_hashes=record["frame_hashes"],
                        sku_id=item["sku_id"],
                        matches_product=by_index[item["shot_index"]]["matches_product"],
                        review_method="human",
                        observation_reference="Người dùng xem bộ ảnh theo cảnh trong Editor Studio",
                        notes=command.note,
                    ),
                    self.studio.store_root,
                )
            record = {
                "plan_file_hash": original_plan_hash,
                "draft_fingerprint": original_draft_hash,
                "metadata_index_path": str(project.metadata_index_path),
                "metadata_index_hash": original_metadata_hash,
                "evidence_items": [item["record"] for item in items],
                "decisions": decisions,
                "note": command.note,
                "confirmed_at": datetime.now(LOCAL_ZONE).isoformat(),
            }
            rejected = [
                item["shot_index"] for item in decisions if not item["matches_product"]
            ]
            message = (
                f"Đã ghi nhận cảnh chưa khớp: {rejected}; giữ nguyên draft, chưa duyệt preview hoặc xuất."
                if rejected
                else "Đã ghi nhận duyệt hình nguồn từng cảnh; vẫn cần xem preview CapCut trước khi xuất."
            )
            changed = self.studio.jobs._update(
                job,
                "pc_review",
                message,
                verification=job.verification
                | {
                    "workflow_visual_review": record,
                    "pc_review_verified": False,
                    "export_request": "",
                },
            )
            return {"ok": True, "revision": changed.revision, "message": message}

    def apply_script(self, data: dict) -> dict:
        command = ReviewCommand.model_validate(data)
        project, _, _ = self.studio.handoffs.resolve_job(
            HandoffCommand.model_validate(
                {key: data[key] for key in HandoffCommand.model_fields if key in data}
            ),
            writable=True,
        )
        with workflow_lock(project.root):
            job = self.studio.jobs.get(command.job_id)
            if job.state not in {
                "pc_review",
                "ready_wait_export",
                "export_requested",
                "exported",
            } or job.verification.get("handoff_pending_key"):
                raise ValueError(
                    "Hồ sơ đã đổi trạng thái hoặc đang đối chiếu bàn giao; mở lại trước khi duyệt."
                )
            evidence = script_evidence(job)
            if (
                not command.confirmed
                or command.expected_revision != job.revision
                or command.evidence_fingerprint != evidence["evidence_fingerprint"]
            ):
                raise ValueError(
                    "Bằng chứng hoặc phiên bản đã đổi; mở lại đối chiếu trước khi xác nhận."
                )
            if file_hash(Path(job.source_path)) != evidence["audio"].source_hash:
                raise ValueError(
                    "Audio nguồn đã thay đổi; giữ nguyên kết quả duyệt cũ."
                )
            comparison = evidence["comparison"]
            if comparison.get("differences"):
                transcript = Transcript.model_validate_json(
                    evidence["comparison_path"]
                    .with_name("transcript.json")
                    .read_text(encoding="utf-8")
                )
                report = apply_script_review(
                    transcript,
                    job.script_text,
                    ScriptReview(
                        expected_revision=job.revision,
                        transcript_hash=comparison["transcript_hash"],
                        script_hash=comparison["script_hash"],
                        decisions=command.decisions,
                    ),
                )
            else:
                if command.decisions:
                    raise ValueError(
                        "Không có chênh lệch tương ứng với lựa chọn gửi lên."
                    )
                report = {
                    "status": "reviewed",
                    "note": command.note,
                    "review_scope": "manual_audio_script_check",
                }
            report.update(
                evidence_fingerprint=evidence["evidence_fingerprint"],
                confirmed_at=datetime.now(LOCAL_ZONE).isoformat(),
                note=command.note,
            )
            path = (
                self.studio.jobs.base.folder(job.job_id)
                / f"workflow_script_review_r{job.revision}.json"
            )
            write_json(path, report)
            changed = self.studio.jobs._update(
                job,
                "pc_review",
                "Đã ghi nhận người dùng đối chiếu lời đọc; chưa duyệt toàn bộ preview hoặc xuất video.",
                verification=job.verification
                | {
                    "workflow_script_review": {
                        "evidence_fingerprint": evidence["evidence_fingerprint"],
                        "report_path": str(path),
                        "report_hash": file_hash(path),
                        "confirmed_at": report["confirmed_at"],
                    },
                    "pc_review_verified": False,
                    "export_request": "",
                },
            )
            return {
                "ok": True,
                "revision": changed.revision,
                "message": changed.message,
            }
