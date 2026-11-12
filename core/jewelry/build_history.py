from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .editor_operations import file_lock
from .project import LOCAL_ZONE, atomic_json, fingerprint


def history_path(studio, project) -> Path:
    return (
        studio.store_root
        / "build_history"
        / f"{fingerprint(str(project.root))[:24]}.json"
    )


def load_history(studio, project, *, decorate: bool = True) -> list[dict]:
    jobs = {job.job_id: job for job in studio.jobs.list()}
    batch_roots = {}
    for job in jobs.values():
        if job.batch_id not in batch_roots:
            try:
                request = studio.jobs.request(job.batch_id)
                batch_roots[job.batch_id] = (
                    Path(request.project_root).resolve()
                    if request.project_root
                    else None
                )
            except (OSError, ValueError):
                batch_roots[job.batch_id] = None
    local = history_path(studio, project)
    nas = project.catalog / "LOGS" / "auto_build_history.json"
    paths = [local, nas]
    if not local.exists() and not nas.exists():
        paths.append(studio.store_root / "auto_build_history.json")
    entries = {}
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        for entry in data if isinstance(data, list) else []:
            if (
                entry.get("batch_id") in batch_roots
                and batch_roots[entry["batch_id"]] != project.root
            ):
                continue
            key = (entry.get("batch_id", "-"), entry.get("timestamp", ""))
            previous = entries.get(key)
            if not previous or entry.get(
                "updated_at", entry.get("timestamp", "")
            ) > previous.get("updated_at", previous.get("timestamp", "")):
                entries[key] = entry
    rows = sorted(entries.values(), key=lambda r: r.get("timestamp", ""), reverse=True)[
        :25
    ]
    if not decorate:
        return rows
    for row in rows:
        for item in row.get("projects", []):
            job = jobs.get(item.get("job_id"))
            state = job.state if job else "unavailable"
            verification = job.verification if job else {}
            nas_path = str(
                verification.get("nas_draft_path") or item.get("nas_draft_path") or ""
            )
            nas_exists = bool(
                job
                and batch_roots.get(job.batch_id) == project.root
                and nas_path
                and Path(nas_path).resolve().is_relative_to(project.delivery.resolve())
                and Path(nas_path).is_dir()
            )
            local_path = str(
                verification.get("local_draft_path")
                or item.get("local_draft_path")
                or ""
            )
            item.update(
                job_state=state,
                can_download=nas_exists,
                can_handoff=nas_exists
                and not verification.get("handoff_pending_key")
                and state
                in {"pc_review", "ready_wait_export", "export_requested", "exported"},
                local_available=bool(local_path and Path(local_path).is_dir()),
                local_sync_status=verification.get("local_sync_status")
                or ("ready" if local_path and Path(local_path).is_dir() else "missing"),
                nas_sync_status="ready" if nas_exists else "missing",
                last_handoff_at=verification.get("last_handoff_at", ""),
                handoff_source=verification.get("handoff_source", "server"),
                draft_summary=verification.get("draft_summary", {}),
                handoff_pending=bool(verification.get("handoff_pending_key")),
                can_server_handoff=bool(
                    local_path
                    and verification.get("local_base_nas_revision")
                    and verification.get("local_base_nas_revision")
                    == verification.get("nas_revision")
                ),
            )
            if job:
                from .workflow_status import workflow_status

                item["workflow"] = workflow_status(
                    job,
                    nas_available=nas_exists,
                    local_available=item["local_available"],
                )
    return rows


def save_history(studio, project, entry: dict) -> None:
    entry = entry | {"updated_at": datetime.now(LOCAL_ZONE).isoformat()}
    path = history_path(studio, project)
    with file_lock(path.with_suffix(".lock")):
        entries = load_history(studio, project, decorate=False)
        entries = [
            r
            for r in entries
            if (r.get("batch_id"), r.get("timestamp"))
            != (entry.get("batch_id"), entry.get("timestamp"))
        ]
        entries.insert(0, entry)
        entries = sorted(entries, key=lambda r: r.get("timestamp", ""), reverse=True)[
            :25
        ]
        atomic_json(path, entries)
        try:
            atomic_json(project.catalog / "LOGS" / "auto_build_history.json", entries)
        except OSError:
            pass
    if entry.get("status") != "running":
        with (studio.store_root / "auto_build.log").open(
            "a", encoding="utf-8"
        ) as stream:
            stream.write(f"\n=== {entry.get('batch_id')} {entry.get('status')} ===\n")
            stream.write("\n".join(entry.get("step_logs", [])) + "\n")
