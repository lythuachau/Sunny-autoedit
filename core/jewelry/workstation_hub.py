from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from uuid import uuid4

from sunny_workstation import PROTOCOL, VERSION

from .editor_operations import tree_revision, workflow_lock
from .handoff_service import HandoffCommand
from .project import LOCAL_ZONE, atomic_json, fingerprint

ACTIONS = {
    "check",
    "repair",
    "open_capcut",
    "open_drafts",
    "receive_draft",
    "send_draft",
    "update",
}
TERMINAL = {"success", "failed", "interrupted", "cancelled"}


def hashed(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def handoff_data(data: dict) -> dict:
    return {key: data[key] for key in HandoffCommand.model_fields if key in data}


class WorkstationHub:
    def __init__(self, studio):
        self.studio = studio
        self.root = studio.store_root / "workstations"
        self.root.mkdir(parents=True, exist_ok=True)
        self.database = self.root / "registry.sqlite3"
        self.lock = threading.RLock()
        self.server = None
        self.server_error = ""
        self.cert_path = self.root / "server.pem"
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, device_id TEXT NOT NULL DEFAULT '', expires REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS pairings (id TEXT PRIMARY KEY, secret TEXT NOT NULL, session_id TEXT NOT NULL, expires REAL NOT NULL, status TEXT NOT NULL, device_id TEXT NOT NULL DEFAULT '', name TEXT NOT NULL DEFAULT '');
                CREATE TABLE IF NOT EXISTS devices (id TEXT PRIMARY KEY, name TEXT NOT NULL, token TEXT NOT NULL UNIQUE, status TEXT NOT NULL, seen REAL NOT NULL DEFAULT 0, version TEXT NOT NULL DEFAULT '', protocol INTEGER NOT NULL DEFAULT 0, environment TEXT NOT NULL DEFAULT '{}', progress TEXT NOT NULL DEFAULT '{}');
                CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, device_id TEXT NOT NULL, session_id TEXT NOT NULL, request_id TEXT NOT NULL, action TEXT NOT NULL, payload TEXT NOT NULL, state TEXT NOT NULL, result TEXT NOT NULL DEFAULT '{}', created REAL NOT NULL, updated REAL NOT NULL, UNIQUE(session_id, request_id));
            """)
        from .workstation_releases import WorkstationReleases

        self.releases = WorkstationReleases(self)
        from .server_updates import ServerUpdates

        self.updates = ServerUpdates(self)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.database, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def session(self, raw: str) -> tuple[str, str]:
        now = time.time()
        with self.connect() as db:
            if re.fullmatch(r"[a-f0-9]{64}", raw or ""):
                row = db.execute(
                    "SELECT * FROM sessions WHERE id=? AND expires>?",
                    (hashed(raw), now),
                ).fetchone()
                if row:
                    db.execute(
                        "UPDATE sessions SET expires=? WHERE id=?",
                        (now + 90 * 86400, row["id"]),
                    )
                    return row["id"], ""
            raw = secrets.token_hex(32)
            sid = hashed(raw)
            db.execute(
                "INSERT INTO sessions(id,expires) VALUES (?,?)", (sid, now + 90 * 86400)
            )
        return sid, raw

    def start_pairing(self, sid: str) -> dict:
        pairing_id, secret = uuid4().hex, secrets.token_urlsafe(18)
        with self.connect() as db:
            db.execute(
                "UPDATE pairings SET status='expired' WHERE session_id=? AND status IN ('waiting','proposed')",
                (sid,),
            )
            db.execute(
                "INSERT INTO pairings(id,secret,session_id,expires,status) VALUES (?,?,?,?,?)",
                (pairing_id, hashed(secret), sid, time.time() + 600, "waiting"),
            )
        return {
            "ok": True,
            "pairing_id": pairing_id,
            "pairing_code": f"{pairing_id}.{secret}",
            "expires_in": 600,
        }

    def enroll(self, data: dict) -> dict:
        code = str(data.get("code", ""))
        parts = code.split(".", 1)
        if len(parts) != 2 or len(code) > 150:
            raise ValueError("Mã ghép đôi chưa hợp lệ.")
        name = str(data.get("name") or "PC Windows").strip()[:80]
        if any(ord(c) < 32 for c in name) or int(data.get("protocol", 0)) != PROTOCOL:
            raise ValueError("Tên máy hoặc phiên bản giao tiếp chưa hợp lệ.")
        with self.lock, self.connect() as db:
            row = db.execute(
                "SELECT * FROM pairings WHERE id=?", (parts[0],)
            ).fetchone()
            if (
                not row
                or row["status"] != "waiting"
                or row["expires"] < time.time()
                or not secrets.compare_digest(row["secret"], hashed(parts[1]))
            ):
                raise ValueError(
                    "Mã đã hết hạn hoặc đã sử dụng. Tạo mã mới trong Editor."
                )
            device_id, token = uuid4().hex, secrets.token_urlsafe(48)
            db.execute(
                "INSERT INTO devices(id,name,token,status,version,protocol) VALUES (?,?,?,?,?,?)",
                (
                    device_id,
                    name,
                    hashed(token),
                    "pending",
                    str(data.get("version", ""))[:50],
                    PROTOCOL,
                ),
            )
            db.execute(
                "UPDATE pairings SET status='proposed',device_id=?,name=? WHERE id=?",
                (device_id, name, row["id"]),
            )
        return {
            "ok": True,
            "device_id": device_id,
            "token": token,
            "status": "pending_approval",
        }

    def approve(self, sid: str, pairing_id: str):
        with self.lock, self.connect() as db:
            row = db.execute(
                "SELECT * FROM pairings WHERE id=? AND session_id=?", (pairing_id, sid)
            ).fetchone()
            if not row or row["expires"] < time.time() or row["status"] != "proposed":
                raise ValueError(
                    "Yêu cầu ghép đôi đã hết hạn. Kiểm tra đúng tên PC rồi tạo lại mã."
                )
            db.execute(
                "UPDATE devices SET status='active' WHERE id=?", (row["device_id"],)
            )
            db.execute(
                "UPDATE sessions SET device_id=? WHERE id=?", (row["device_id"], sid)
            )
            db.execute("UPDATE pairings SET status='approved' WHERE id=?", (row["id"],))
        return {"ok": True}

    def authenticate(self, token: str, *, pending=False) -> dict:
        if not 30 <= len(token) <= 150:
            raise PermissionError("Máy trạm cần ghép đôi lại.")
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM devices WHERE token=?", (hashed(token),)
            ).fetchone()
        if not row or row["status"] not in (
            {"active", "pending"} if pending else {"active"}
        ):
            raise PermissionError("Máy trạm đã ngắt liên kết hoặc chưa được xác nhận.")
        return dict(row)

    def bound_device(self, sid: str, *, online=False) -> dict:
        with self.connect() as db:
            row = db.execute(
                "SELECT d.* FROM devices d JOIN sessions s ON s.device_id=d.id WHERE s.id=? AND s.expires>? AND d.status='active'",
                (sid, time.time()),
            ).fetchone()
        if not row:
            raise ValueError("Ghép đôi PC này trước khi thao tác.")
        device = dict(row)
        if online and time.time() - device["seen"] > 40:
            raise ValueError(
                "PC đang ngoại tuyến. Mở Sunny Gems Máy trạm trên PC rồi thử lại."
            )
        return device

    @staticmethod
    def task_json(row) -> dict:
        result = dict(row)
        result["payload"] = json.loads(result["payload"])
        result["result"] = json.loads(result["result"])
        return result

    def status(self, sid: str, *, admin=False) -> dict:
        with self.connect() as db:
            db.execute(
                "UPDATE devices SET status='revoked' WHERE status='pending' AND id IN (SELECT device_id FROM pairings WHERE expires<?)",
                (time.time(),),
            )
            pair = db.execute(
                "SELECT id,expires,status,name,device_id FROM pairings WHERE session_id=? AND expires>? AND status IN ('waiting','proposed') ORDER BY expires DESC LIMIT 1",
                (sid, time.time()),
            ).fetchone()
            row = db.execute(
                "SELECT d.* FROM devices d JOIN sessions s ON s.device_id=d.id WHERE s.id=? AND d.status='active'",
                (sid,),
            ).fetchone()
            tasks = db.execute(
                "SELECT * FROM tasks WHERE session_id=? ORDER BY created DESC LIMIT 12",
                (sid,),
            ).fetchall()
            devices = (
                db.execute(
                    "SELECT id,name,status,seen,version FROM devices WHERE status='active' ORDER BY name"
                ).fetchall()
                if admin
                else []
            )
        device = None
        if row:
            device = {k: row[k] for k in ("id", "name", "seen", "version", "protocol")}
            device.update(
                online=time.time() - row["seen"] < 40,
                environment=json.loads(row["environment"]),
                progress=json.loads(row["progress"]),
            )
        public_tasks = []
        for task in tasks:
            value = self.task_json(task)
            public_tasks.append(
                {
                    k: value[k]
                    for k in ("id", "action", "state", "created", "updated", "result")
                }
            )
        return {
            "ok": True,
            "device": device,
            "pairing": dict(pair) if pair else None,
            "tasks": public_tasks,
            "devices": [dict(d) for d in devices],
            "admin": admin,
            "protocol": PROTOCOL,
            "server_version": VERSION,
            "transport_ready": self.server is not None,
            "transport_error": self.server_error,
            "release": self.releases.public_status(),
            "server_update": self.updates.status() if admin else None,
        }

    def revoke(self, sid: str, device_id: str, *, admin=False):
        if not admin and self.bound_device(sid)["id"] != device_id:
            raise ValueError("Chỉ ngắt liên kết PC của phiên này.")
        with self.connect() as db:
            db.execute("UPDATE devices SET status='revoked' WHERE id=?", (device_id,))
            db.execute(
                "UPDATE tasks SET state='cancelled',updated=? WHERE device_id=? AND state IN ('queued','running')",
                (time.time(), device_id),
            )
            db.execute(
                "UPDATE sessions SET device_id='' WHERE device_id=?", (device_id,)
            )
        return {"ok": True}

    def queue(self, sid: str, data: dict) -> dict:
        if self.updates.maintenance:
            raise ValueError(
                "Máy chủ đang chuyển phiên bản. Chờ kết nối lại trước khi gửi việc."
            )
        action = str(data.get("action", ""))
        request_id = str(data.get("request_id", ""))
        if action not in ACTIONS or not re.fullmatch(r"[a-f0-9]{32}", request_id):
            raise ValueError("Lệnh máy trạm chưa hợp lệ.")
        device = self.bound_device(sid, online=True)
        if device["protocol"] != PROTOCOL:
            raise ValueError("Cập nhật bộ chạy máy trạm trước khi thao tác.")
        staged_release = None
        if action == "update":
            with self.connect() as db:
                existing = db.execute(
                    "SELECT id FROM tasks WHERE session_id=? AND request_id=?",
                    (sid, request_id),
                ).fetchone()
            if not existing:
                release = self.releases.check()
                current = device["version"]
                if not re.fullmatch(r"\d+\.\d+\.\d+", current):
                    raise ValueError("Chờ PC báo phiên bản hợp lệ trước khi cập nhật.")
                if tuple(map(int, release["version"].split("."))) <= tuple(
                    map(int, current.split("."))
                ):
                    raise ValueError(
                        "PC đã ở bản phát hành này hoặc mới hơn; giữ nguyên bản đang chạy."
                    )
                staged_release = self.releases.stage(release)
        with self.lock, self.connect() as db:
            if self.updates.maintenance:
                raise ValueError(
                    "Máy chủ đang chuyển phiên bản. Thử lại sau khi kết nối lại."
                )
            if self.bound_device(sid, online=True)["id"] != device["id"]:
                raise ValueError(
                    "Phiên vừa đổi PC ghép đôi. Xác nhận lại trên đúng PC."
                )
            old = db.execute(
                "SELECT * FROM tasks WHERE session_id=? AND request_id=?",
                (sid, request_id),
            ).fetchone()
            if old:
                if (
                    old["action"] != action
                    or old["device_id"] != device["id"]
                    or json.loads(old["payload"]).get("job_id", "")
                    != str(data.get("job_id", ""))
                ):
                    raise ValueError("Mã thao tác đã được dùng cho yêu cầu khác.")
                return {"ok": True, "task_id": old["id"]}
            active = db.execute(
                "SELECT id FROM tasks WHERE device_id=? AND state IN ('queued','running')",
                (device["id"],),
            ).fetchone()
            if active:
                raise ValueError(
                    "PC đang có tác vụ. Chờ hoàn tất hoặc kiểm tra kết nối trước khi gửi tiếp."
                )
            payload = {
                "project_root": str(
                    data.get("project_root") or self.studio.default_project_root
                )[:1000]
            }
            if action in {"receive_draft", "send_draft"}:
                command = HandoffCommand.model_validate(handoff_data(data))
                _, _, path = self.studio.handoffs.resolve_job(
                    command, writable=action == "send_draft"
                )
                payload.update(job_id=command.job_id, draft_name=path.name)
            if action == "update":
                payload["release"] = staged_release
            task_id, now = uuid4().hex, time.time()
            db.execute(
                "INSERT INTO tasks(id,device_id,session_id,request_id,action,payload,state,created,updated) VALUES (?,?,?,?,?,?, 'queued',?,?)",
                (
                    task_id,
                    device["id"],
                    sid,
                    request_id,
                    action,
                    json.dumps(payload),
                    now,
                    now,
                ),
            )
        return {"ok": True, "task_id": task_id}

    def poll(self, device: dict, data: dict):
        if device["status"] == "pending":
            return {"ok": True, "status": "pending_approval", "task": None}
        environment = data.get("environment", {})
        progress = data.get("progress", {})
        if (
            not isinstance(environment, dict)
            or not isinstance(progress, dict)
            or len(json.dumps(environment)) > 40000
            or len(json.dumps(progress)) > 4000
        ):
            raise ValueError("Báo cáo máy trạm vượt giới hạn.")
        with self.lock, self.connect() as db:
            db.execute(
                "UPDATE devices SET seen=?,version=?,protocol=?,environment=?,progress=? WHERE id=? AND status='active'",
                (
                    time.time(),
                    str(data.get("version", ""))[:50],
                    int(data.get("protocol", 0)),
                    json.dumps(environment),
                    json.dumps(progress),
                    device["id"],
                ),
            )
            row = db.execute(
                "SELECT * FROM tasks WHERE device_id=? AND state IN ('queued','running') ORDER BY created LIMIT 1",
                (device["id"],),
            ).fetchone()
            if row and data.get("current_task") == row["id"]:
                db.execute(
                    "UPDATE tasks SET updated=? WHERE id=?", (time.time(), row["id"])
                )
                row = None
            elif row and not data.get("heartbeat_only"):
                db.execute(
                    "UPDATE tasks SET state='running',updated=? WHERE id=?",
                    (time.time(), row["id"]),
                )
            else:
                row = None
            receipt_rows = db.execute(
                "SELECT result FROM tasks WHERE device_id=? AND action='send_draft' ORDER BY updated DESC LIMIT 30",
                (device["id"],),
            ).fetchall()
        task = self.task_json(row) if row else None
        if task:
            task = {k: task[k] for k in ("id", "action", "payload")}
        receipts = [
            json.loads(r["result"])["receipt"]
            for r in receipt_rows
            if "receipt" in json.loads(r["result"])
        ]
        return {"ok": True, "status": "active", "task": task, "receipts": receipts}

    def task_for_device(self, device: dict, task_id: str, action="") -> dict:
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM tasks WHERE id=? AND device_id=?",
                (task_id, device["id"]),
            ).fetchone()
        if not row or row["state"] != "running" or (action and row["action"] != action):
            raise ValueError("Tác vụ không còn hiệu lực trên PC này.")
        return self.task_json(row)

    def report(self, device: dict, data: dict):
        task_id, state = str(data.get("task_id", "")), str(data.get("state", ""))
        if (
            state not in TERMINAL
            or not isinstance(data.get("result"), dict)
            or len(json.dumps(data["result"])) > 60000
        ):
            raise ValueError("Kết quả tác vụ chưa hợp lệ.")
        with self.lock, self.connect() as db:
            row = db.execute(
                "SELECT * FROM tasks WHERE id=? AND device_id=?",
                (task_id, device["id"]),
            ).fetchone()
            if not row:
                raise ValueError("Tác vụ không thuộc PC này.")
            if row["state"] not in TERMINAL:
                current = json.loads(row["result"])
                current.update(
                    {
                        k: data["result"][k]
                        for k in ("message", "path", "version", "checks")
                        if k in data["result"]
                    }
                )
                db.execute(
                    "UPDATE tasks SET state=?,result=?,updated=? WHERE id=?",
                    (state, json.dumps(current), time.time(), task_id),
                )
        return {"ok": True}

    def file_for_task(self, device: dict, task_id: str):
        task = self.task_for_device(device, task_id)
        if task["action"] == "receive_draft":
            return self.studio.handoffs.package(handoff_data(task["payload"]))
        if task["action"] == "update":
            return self.releases.asset_path(task["payload"]["release"]["sha256"])
        raise ValueError("Tác vụ này không có gói tải xuống.")

    def preview_upload(self, device: dict, task_id: str, upload_id: str):
        task = self.task_for_device(device, task_id, "send_draft")
        preview = self.studio.handoffs.preview(
            handoff_data(task["payload"]) | {"upload_id": upload_id},
            "workstation:" + task["session_id"],
        )
        with self.connect() as db:
            db.execute(
                "UPDATE tasks SET result=?,updated=? WHERE id=? AND state='running'",
                (
                    json.dumps(
                        {
                            "preview": preview,
                            "upload_id": upload_id,
                            "message": "Đã kiểm tra bản sửa; chờ xác nhận nhận lên NAS.",
                        }
                    ),
                    time.time(),
                    task_id,
                ),
            )
        return {
            "ok": True,
            "message": "Đã gửi để kiểm tra. Xác nhận bàn giao trong Editor.",
        }

    def refresh_preview(self, sid: str, task_id: str):
        device = self.bound_device(sid)
        with self.lock, self.connect() as db:
            row = db.execute(
                "SELECT * FROM tasks WHERE id=? AND session_id=? AND device_id=? AND action='send_draft'",
                (task_id, sid, device["id"]),
            ).fetchone()
            if not row or row["state"] not in {"running", "success"}:
                raise ValueError("Bản sửa chưa sẵn sàng để xác nhận.")
            task = self.task_json(row)
            if task["result"].get("applied"):
                raise ValueError("Bản sửa này đã nhận lên NAS.")
            previous = task["result"].get("preview", {})
            try:
                self.studio.workflow_confirmations.read(
                    previous.get("confirmation_key", ""),
                    "workstation:" + sid,
                    "handoff",
                )
            except ValueError:
                pass
            else:
                return {"ok": True, "preview": previous}
            preview = self.studio.handoffs.preview(
                handoff_data(task["payload"])
                | {"upload_id": task["result"].get("upload_id", "")},
                "workstation:" + sid,
            )
            task["result"]["preview"] = preview
            db.execute(
                "UPDATE tasks SET result=?,updated=? WHERE id=?",
                (json.dumps(task["result"]), time.time(), task_id),
            )
        return {"ok": True, "preview": preview}

    def apply_handoff(self, sid: str, task_id: str, confirmation_key: str):
        device = self.bound_device(sid)
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM tasks WHERE id=? AND session_id=? AND device_id=? AND action='send_draft'",
                (task_id, sid, device["id"]),
            ).fetchone()
        if not row:
            raise ValueError("Bản sửa không thuộc phiên máy trạm này.")
        task = self.task_json(row)
        preview = task["result"].get("preview", {})
        if confirmation_key != preview.get("confirmation_key") or task["state"] not in {
            "running",
            "success",
        }:
            raise ValueError("Xem trước và xác nhận đúng bản sửa trước khi bàn giao.")
        result = self.studio.handoffs.apply(
            handoff_data(task["payload"]) | {"confirmation_key": confirmation_key},
            "workstation:" + sid,
        )
        task["result"].update(
            applied=True,
            message=result.get("message", "Đã nhận bản sửa; giữ phiên bản trước."),
        )
        if not task["result"].get("receipt"):
            from draft_ai_agent.draft_store import DraftStore

            command = HandoffCommand.model_validate(handoff_data(task["payload"]))
            project, job, path = self.studio.handoffs.resolve_job(command)
            with workflow_lock(project.root):
                revision = tree_revision(path)
                if revision != result["result"]["revision"]:
                    task["result"]["message"] += (
                        " NAS vừa có bản mới khác; nhận draft mới trước lần chỉnh tiếp theo."
                    )
                    with self.connect() as db:
                        db.execute(
                            "UPDATE tasks SET result=?,updated=? WHERE id=?",
                            (json.dumps(task["result"]), time.time(), task_id),
                        )
                    return result
                old_marker = json.loads(
                    (path / "SUNNY_HANDOFF.json").read_text(encoding="utf-8")
                )
                _, content = DraftStore().load(path)
                manifest = {
                    "version": 1,
                    "download_id": uuid4().hex,
                    "job_id": job.job_id,
                    "project_tag": fingerprint(str(project.root)),
                    "base_revision": revision,
                    "draft_id": content.get("id"),
                    "created_at": datetime.now(LOCAL_ZONE).isoformat(),
                }
                atomic_json(
                    self.studio.handoffs.exports / f"{manifest['download_id']}.json",
                    manifest,
                )
                task["result"]["receipt"] = {
                    "previous_download_id": old_marker["download_id"],
                    "manifest": manifest,
                }
        with self.connect() as db:
            db.execute(
                "UPDATE tasks SET result=?,updated=? WHERE id=?",
                (json.dumps(task["result"]), time.time(), task_id),
            )
        return result


_HUBS = {}
_HUB_LOCK = threading.Lock()


def workstation_hub(studio):
    key = str(studio.store_root.resolve())
    with _HUB_LOCK:
        if key not in _HUBS:
            _HUBS[key] = WorkstationHub(studio)
        return _HUBS[key]
