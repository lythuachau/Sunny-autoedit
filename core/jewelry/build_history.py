from __future__ import annotations

import json
import os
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


def load_history(
    studio,
    project,
    *,
    decorate: bool = True,
    jobs_list=None,
    requests_by_batch: dict | None = None,
) -> list[dict]:
    if jobs_list is None or requests_by_batch is None:
        if hasattr(studio.jobs, "list_with_requests"):
            loaded_jobs, loaded_reqs = studio.jobs.list_with_requests()
        else:
            loaded_jobs = studio.jobs.list()
            loaded_reqs = {}
            for job in loaded_jobs:
                if job.batch_id not in loaded_reqs:
                    try:
                        loaded_reqs[job.batch_id] = studio.jobs.request(job.batch_id)
                    except (OSError, ValueError):
                        pass
        if jobs_list is None:
            jobs_list = loaded_jobs
        if requests_by_batch is None:
            requests_by_batch = loaded_reqs
    jobs = {job.job_id: job for job in jobs_list}
    batch_roots = {}
    for batch_id, request in requests_by_batch.items():
        try:
            batch_roots[batch_id] = (
                Path(request.project_root).resolve()
                if request and request.project_root
                else None
            )
        except (OSError, ValueError):
            batch_roots[batch_id] = None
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
    delivery_root_norm = os.path.normcase(os.path.normpath(str(project.delivery.resolve())))
    delivery_prefix = (
        delivery_root_norm
        if delivery_root_norm.endswith(os.sep)
        else delivery_root_norm + os.sep
    )
    dir_cache: dict[str, bool] = {}

    def _is_dir_cached(p: str) -> bool:
        if not p:
            return False
        hit = dir_cache.get(p)
        if hit is not None:
            return hit
        try:
            ok = Path(p).is_dir()
        except OSError:
            ok = False
        dir_cache[p] = ok
        return ok

    def _under_delivery(p: str) -> bool:
        if not p:
            return False
        norm = os.path.normcase(os.path.normpath(p))
        return norm == delivery_root_norm or norm.startswith(delivery_prefix)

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
                and _under_delivery(nas_path)
                and _is_dir_cached(nas_path)
            )
            local_path = str(
                verification.get("local_draft_path")
                or item.get("local_draft_path")
                or ""
            )
            if foreign:
                local_path = ""
                item["local_draft_path"] = ""
            local_ok = bool(local_path and _is_dir_cached(local_path))
            item.update(
                foreign_device=foreign,
                job_state=state,
                can_download=nas_exists and job is not None,
                can_handoff=nas_exists
                and not verification.get("handoff_pending_key")
                and state
                in {"pc_review", "ready_wait_export", "export_requested", "exported"},
                local_available=local_ok,
                local_sync_status="foreign_device"
                if foreign
                else verification.get("local_sync_status")
                or ("ready" if local_ok else "missing"),
                nas_sync_status="ready" if nas_exists else "missing",
                can_retry_nas=not foreign and job is not None and verification.get("nas_sync_status") == "pending" and local_ok,
                nas_sync_error=verification.get("nas_sync_error", "") if not foreign else "",
                last_handoff_at=verification.get("last_handoff_at", ""),
                handoff_source=verification.get("handoff_source", "server"),
                handoff_source_name=verification.get("handoff_source_name", ""),
                handoff_workspace_revision=verification.get("handoff_workspace_revision"),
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
