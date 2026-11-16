from __future__ import annotations

import os
from pathlib import Path

from .media import file_hash
from .models import JewelryPlan
from .project import fingerprint
from .validation import draft_fingerprint
from .workflow_reviews import visual_status

BUILT_STATES = {"pc_review", "ready_wait_export", "export_requested", "exported"}


def subtitle_status(job) -> dict:
    record = job.verification.get("subtitle_correction", {})
    try:
        plan = JewelryPlan.model_validate_json(
            Path(job.plan_path).read_text(encoding="utf-8")
        )
        if (
            not plan.caption_script
            or plan.caption_script != job.script_text
            or record.get("plan_file_hash") != file_hash(Path(job.plan_path))
            or record.get("report_hash") != file_hash(Path(record["report_path"]))
        ):
            raise ValueError("Chưa có bản phụ đề tự sửa gắn với kế hoạch hiện tại")
        enabled = record.get("captions_enabled") is True
        timing = job.verification.get("caption_timing") or record.get("timing") or {}
        manual_count = timing.get("manual_count", 0) if enabled else 0
        return {
            "state": "manual_review"
            if manual_count
            else record["status"]
            if enabled
            else "disabled",
            "ready": not enabled
            or (record["status"] == "corrected" and not manual_count),
            "label": f"Phụ đề: {manual_count} cụm cần sửa tay"
            if manual_count
            else "Phụ đề đã sửa theo kịch bản"
            if enabled and record["status"] == "corrected"
            else "Phụ đề có đoạn chưa căn được"
            if enabled
            else "Phụ đề đang tắt",
            "change_count": record.get("change_count", 0),
            "warning": " · ".join(record.get("warnings", [])) if enabled else "",
            "manual_count": manual_count,
            "merged_overlap_count": timing.get("merged_overlap_count", 0),
            "review_items": timing.get("review_items", []) if enabled else [],
        }
    except (OSError, ValueError, KeyError, TypeError):
        return {
            "state": "legacy",
            "ready": False,
            "label": "Tự sửa phụ đề ở lượt dựng mới",
            "warning": "Lượt dựng mới tự sửa chữ phụ đề theo kịch bản, không cần duyệt lời đọc. Draft hiện tại được giữ nguyên.",
        }


def workflow_status(job, *, nas_available: bool, local_available: bool) -> dict:
    verification = job.verification
    subtitles = subtitle_status(job)
    visual = visual_status(job)
    built = job.state in BUILT_STATES and verification.get("structural_passed") is True
    approved = False
    if built and verification.get("pc_review_verified") is True:
        from .jobs import JewelryJobs

        try:
            approved = not visual["required"] and draft_fingerprint(
                JewelryJobs._active_pc_draft_path(job)
            ) == verification.get("draft_fingerprint")
        except (OSError, ValueError):
            approved = False
    exported = (
        approved and job.state == "exported" and verification.get("exported") is True
    )
    stages = [
        {
            "key": "draft",
            "label": "Draft đã tạo" if built else "Draft chưa xác nhận",
            "ready": built,
        },
        {
            "key": "nas",
            "label": "NAS đã đồng bộ" if nas_available else "NAS chưa sẵn sàng",
            "ready": nas_available,
        },
        {
            "key": "local",
            "label": ("PC này có draft" if local_available else "PC này chưa có draft") if os.environ.get("SUNNY_STUDIO_MODE") == "editor-local" else ("Máy chủ có draft" if local_available else "Máy chủ chưa có draft"),
            "ready": local_available,
        },
        {
            "key": "review",
            "label": "Đã duyệt trong CapCut" if approved else "Chờ duyệt trong CapCut",
            "ready": approved,
        },
        {"key": "subtitles", "label": subtitles["label"], "ready": subtitles["ready"]},
        {"key": "visual", "label": visual["label"], "ready": not visual["required"]},
        {
            "key": "export",
            "label": "Đã xuất video"
            if exported
            else "Đã yêu cầu xuất"
            if job.state == "export_requested" and approved
            else "Chưa xuất video",
            "ready": exported,
        },
    ]
    return {
        "stages": stages,
        "draft_created": built,
        "nas_synced": nas_available,
        "pc_approved": approved,
        "exported": exported,
        "job_revision": job.revision,
        "subtitles": subtitles,
        "visual": visual,
    }


def describe_task(jobs, task: dict) -> dict:
    items = []
    for item in task.get("items", []):
        row = dict(item)
        if row.get("job_id"):
            try:
                job = jobs.get(row["job_id"])
                built = (
                    job.state in BUILT_STATES
                    and job.verification.get("structural_passed") is True
                )
                row["workflow"] = {
                    "snapshot_only": True,
                    "draft_created": built,
                    "nas_synced": None,
                    "job_revision": job.revision,
                    "stages": [
                        {
                            "key": "draft",
                            "label": "Đã ghi nhận tạo draft"
                            if built
                            else "Chưa ghi nhận draft hoàn tất",
                            "ready": built,
                        },
                        {
                            "key": "handoff",
                            "label": "NAS / PC: đối chiếu tại mục bàn giao",
                            "ready": False,
                        },
                    ],
                }
            except (OSError, ValueError):
                row["workflow"] = None
        items.append(row)
    return task | {
        "items": items,
        "lifecycle_revision": fingerprint([row.get("workflow") or {} for row in items]),
    }
