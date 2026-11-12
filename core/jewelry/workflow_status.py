from __future__ import annotations

from pathlib import Path

from .project import fingerprint
from .validation import draft_fingerprint
from .workflow_reviews import script_status, visual_status

BUILT_STATES = {"pc_review", "ready_wait_export", "export_requested", "exported"}


def workflow_status(job, *, nas_available: bool, local_available: bool) -> dict:
    verification = job.verification
    script = script_status(job)
    visual = visual_status(job)
    built = job.state in BUILT_STATES and verification.get("structural_passed") is True
    approved = False
    if built and verification.get("pc_review_verified") is True:
        from .jobs import JewelryJobs

        try:
            approved = (
                not script["required"]
                and not visual["required"]
                and draft_fingerprint(JewelryJobs._active_pc_draft_path(job))
                == verification.get("draft_fingerprint")
            )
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
            "label": "Máy chủ có draft" if local_available else "Máy chủ chưa có draft",
            "ready": local_available,
        },
        {
            "key": "review",
            "label": "Đã duyệt trong CapCut" if approved else "Chờ duyệt trong CapCut",
            "ready": approved,
        },
        {"key": "script", "label": script["label"], "ready": not script["required"]},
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
        "script": script,
        "visual": visual,
    }


def describe_task(jobs, task: dict) -> dict:
    items = []
    for item in task.get("items", []):
        row = dict(item)
        if row.get("job_id"):
            try:
                job = jobs.get(row["job_id"])
                verification = job.verification
                nas = str(verification.get("nas_draft_path") or job.project_path)
                local = str(verification.get("local_draft_path") or "")
                row["workflow"] = workflow_status(
                    job,
                    nas_available=bool(nas and Path(nas).is_dir()),
                    local_available=bool(local and Path(local).is_dir()),
                )
            except (OSError, ValueError):
                row["workflow"] = None
        items.append(row)
    return task | {
        "items": items,
        "lifecycle_revision": fingerprint([row.get("workflow") or {} for row in items]),
    }
