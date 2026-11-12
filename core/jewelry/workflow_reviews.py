from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from pydantic import Field

from .editor_operations import workflow_lock
from .handoff_service import HandoffCommand
from .media import file_hash
from .models import AudioEditPlan, ScriptReview, Transcript
from .project import LOCAL_ZONE, fingerprint
from .scripts import apply_script_review
from .workflow import write_json


class ReviewCommand(HandoffCommand):
    expected_revision: int = Field(ge=0)
    evidence_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirmed: bool = Field(strict=True)
    decisions: list[dict] = Field(default_factory=list, max_length=500)
    note: str = Field(min_length=1, max_length=4000)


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
        required = comparison.get("status", evidence["audio"].sheet_status) not in {
            "matched",
            "reviewed",
        }
        reviewed = (
            job.verification.get("workflow_script_review", {}).get(
                "evidence_fingerprint"
            )
            == evidence["evidence_fingerprint"]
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
    status = script_status(job)
    return [status["label"]] if status["required"] else []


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
