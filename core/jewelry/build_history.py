from __future__ import annotations

import json
import socket
from datetime import datetime
from pathlib import Path

from .editor_operations import file_lock
from .project import LOCAL_ZONE, fingerprint
from .source_catalog_sync import durable_json


def history_path(studio, project) -> Path:
    return (
        studio.store_root
        / "build_history"
        / f"{fingerprint(str(project.root))[:24]}.json"
    )


def device_identity(studio) -> dict[str, str]:
    name = socket.gethostname()
    return {
        "device_id": fingerprint(
            [name.casefold(), str(studio.store_root.resolve()).casefold()]
        )[:24],
        "device_name": name,
    }


def _read_entries(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return []
    if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
        raise ValueError(f"Lịch sử không hợp lệ; giữ nguyên để phục hồi: {path}")
    return data


def _entry_key(entry: dict) -> tuple[str, str, str]:
    return (
        entry.get("device_id", ""),
        entry.get("batch_id", "-"),
        entry.get("timestamp", ""),
    )


def _merge_entry(previous: dict, incoming: dict) -> dict:
    newer, older = sorted(
        [previous, incoming],
        key=lambda row: (
            row.get("history_revision", 0),
            row.get("updated_at", row.get("timestamp", "")),
        ),
        reverse=True,
    )
    projects = {}
    for row in (older, newer):
        for item in row.get("projects", []):
            key = item.get("job_id") or item.get("content_id")
            projects[key] = projects.get(key, {}) | item
    return older | newer | {"projects": list(projects.values())}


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
    identity = device_identity(studio)
    for path in paths:
        try:
            stored = _read_entries(path)
        except OSError:
            if getattr(studio, "mode", "both") != "editor-local" or path != nas:
                raise
            stored = []
        for entry in stored:
            if not entry.get("device_id") and entry.get("batch_id") in batch_roots:
                entry = entry | identity
            if (
                entry.get("device_id") == identity["device_id"]
                and entry.get("batch_id") in batch_roots
                and batch_roots[entry["batch_id"]] != project.root
            ):
                continue
            key = _entry_key(entry)
            entries[key] = (
                _merge_entry(entries[key], entry) if key in entries else entry
            )
    rows = sorted(entries.values(), key=lambda r: r.get("timestamp", ""), reverse=True)
    if not decorate:
        return rows
    for row in rows[:25]:
        foreign = row.get("device_id") != identity["device_id"]
        row["foreign_device"] = foreign
        row["device_name"] = row.get("device_name") or "Không rõ máy tạo"
        for item in row.get("projects", []):
            job = jobs.get(item.get("job_id")) if not foreign else None
            state = job.state if job else "foreign_device" if foreign else "unavailable"
            verification = job.verification if job else {}
            nas_path = str(
                verification.get("nas_draft_path") or item.get("nas_draft_path") or ""
            )
            nas_exists = bool(
                (foreign or (job and batch_roots.get(job.batch_id) == project.root))
                and nas_path
                and Path(nas_path).resolve().is_relative_to(project.delivery.resolve())
                and Path(nas_path).is_dir()
            )
            local_path = str(
                verification.get("local_draft_path")
                or item.get("local_draft_path")
                or ""
            )
            if foreign:
                local_path = ""
                item["local_draft_path"] = ""
            item.update(
                foreign_device=foreign,
                job_state=state,
                can_download=nas_exists and job is not None,
                can_handoff=nas_exists
                and not verification.get("handoff_pending_key")
                and state
                in {"pc_review", "ready_wait_export", "export_requested", "exported"},
                local_available=bool(local_path and Path(local_path).is_dir()),
                local_sync_status="foreign_device"
                if foreign
                else verification.get("local_sync_status")
                or ("ready" if local_path and Path(local_path).is_dir() else "missing"),
                nas_sync_status="ready" if nas_exists else "missing",
                can_retry_nas=not foreign and job is not None and verification.get("nas_sync_status") == "pending" and bool(local_path and Path(local_path).is_dir()),
                nas_sync_error=verification.get("nas_sync_error", "") if not foreign else "",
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
    return rows[:25]


def save_local_history(studio, project, entry: dict) -> None:
    path = history_path(studio, project)
    identity = device_identity(studio)
    if entry.get("device_id") and entry["device_id"] != identity["device_id"]:
        raise ValueError("Lịch sử thuộc máy khác; giữ nguyên bản ghi gốc.")
    entry.update(history_sync_status="pending")
    incoming = entry | identity | {"updated_at": datetime.now(LOCAL_ZONE).isoformat()}
    with file_lock(path.with_suffix(".lock"), timeout=30):
        entries = {_entry_key(row): row for row in _read_entries(path)}
        key = _entry_key(incoming)
        previous = entries.get(key, {})
        incoming["history_revision"] = previous.get("history_revision", 0) + 1
        entries[key] = _merge_entry(previous, incoming)
        durable_json(path, sorted(entries.values(), key=lambda row: row.get("timestamp", ""), reverse=True))


def save_history(studio, project, entry: dict) -> None:
    identity = device_identity(studio)
    if entry.get("device_id") and entry["device_id"] != identity["device_id"]:
        raise ValueError("Lịch sử thuộc máy khác; giữ nguyên bản ghi gốc.")
    entry = entry | identity | {"updated_at": datetime.now(LOCAL_ZONE).isoformat()}
    path = history_path(studio, project)
    nas = project.catalog / "LOGS" / "auto_build_history.json"
    with (
        file_lock(nas.with_suffix(".lock"), timeout=30),
        file_lock(path.with_suffix(".lock"), timeout=30),
    ):
        entries = {
            _entry_key(row): row
            for row in load_history(studio, project, decorate=False)
        }
        key = _entry_key(entry)
        previous = entries.get(key, {})
        if "history_revision" in entry and entry["history_revision"] != previous.get(
            "history_revision", 0
        ):
            raise ValueError("Lịch sử vừa đổi; tải lại trước khi lưu.")
        entry["history_revision"] = previous.get("history_revision", 0) + 1
        if (
            previous.get("status") not in {None, "running"}
            and entry.get("status") == "running"
        ):
            entry["status"] = previous["status"]
        entries[key] = _merge_entry(previous, entry)
        rows = sorted(
            entries.values(), key=lambda row: row.get("timestamp", ""), reverse=True
        )
        durable_json(nas, rows)
        durable_json(path, rows)
    if entry.get("status") != "running":
        with (studio.store_root / "auto_build.log").open(
            "a", encoding="utf-8"
        ) as stream:
            stream.write(f"\n=== {entry.get('batch_id')} {entry.get('status')} ===\n")
            stream.write("\n".join(entry.get("step_logs", [])) + "\n")
