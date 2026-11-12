from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

from . import PROTOCOL, VERSION
from .common import atomic_json, exclusive, protect, read_json
from .drafts import DraftTransfers
from .environment import (
    capcut_executable,
    drafts_root,
    inspect_environment,
    repair_components,
)
from .transport import Transport
from .updater import activate, prepare_update


class Agent:
    def __init__(self, home: Path):
        self.home = home.resolve()
        self.config = read_json(home / "connection.json")
        self.transport = Transport(
            self.config, protect(self.config["credential"], decrypt=True)
        )
        self.environment = inspect_environment(home, self.config)
        self.current = ""
        self.progress = {}
        self.stop = threading.Event()
        self.journal_path = home / "tasks.json"
        self.journal = read_json(self.journal_path, {})
        for task in self.journal.values():
            if task["state"] == "running":
                task.update(
                    state="interrupted",
                    result={
                        "message": "Máy trạm đã khởi động lại giữa tác vụ. Kiểm tra bản PC/NAS trước khi thử lại."
                    },
                )
        atomic_json(self.journal_path, self.journal)
        self.transfers = DraftTransfers(
            home, self.config, self.transport, self.transfer_progress
        )

    def transfer_progress(self, done, total):
        self.progress = {
            "task_id": self.current,
            "percent": round(done * 100 / max(total, 1)),
            "bytes": done,
            "total": total,
        }

    def heartbeat(self):
        while not self.stop.wait(4):
            try:
                atomic_json(
                    self.home / "health.json",
                    {
                        "pid": os.getpid(),
                        "version": VERSION,
                        "at": time.time(),
                        "name": socket.gethostname(),
                        "instance": os.environ.get("SUNNY_AGENT_INSTANCE", ""),
                    },
                )
                if self.current:
                    self.poll(heartbeat_only=True)
            except (OSError, ValueError):
                continue

    def poll(self, *, heartbeat_only=False):
        result = self.transport.post(
            "/v1/poll",
            {
                "protocol": PROTOCOL,
                "version": VERSION,
                "environment": self.environment,
                "current_task": self.current,
                "progress": self.progress,
                "heartbeat_only": heartbeat_only,
            },
        )
        for receipt in result.get("receipts", []):
            self.transfers.accept_receipt(receipt)
        return result

    def execute(self, task):
        action = task["action"]
        payload = task.get("payload", {})
        if action == "check":
            self.environment = inspect_environment(
                self.home, self.config, payload.get("project_root", "")
            )
            return {
                "message": "Đã kiểm tra đúng PC đang ghép đôi.",
                "checks": self.environment["checks"],
            }
        if action == "repair":
            result = repair_components(self.home)
            self.environment = inspect_environment(
                self.home, self.config, payload.get("project_root", "")
            )
            return result
        if action == "open_capcut":
            path = capcut_executable(self.config)
            if not path:
                raise ValueError(
                    "Chưa tìm thấy CapCut. Mở ứng dụng Sunny Gems Máy trạm để chọn đường dẫn hoặc tải CapCut."
                )
            subprocess.Popen([str(path)], cwd=path.parent)
            return {"message": "Đã mở CapCut trên " + socket.gethostname()}
        if action == "open_drafts":
            root = drafts_root(self.config)
            root.mkdir(parents=True, exist_ok=True)
            os.startfile(str(root))
            return {"message": "Đã mở thư mục draft trên PC này.", "path": str(root)}
        if action == "receive_draft":
            return self.transfers.receive(task)
        if action == "send_draft":
            return self.transfers.send(task)
        if action == "update":
            archive = self.home / ("update-" + task["id"] + ".zip")
            archive.unlink(missing_ok=True)
            try:
                self.transport.download(
                    f"/v1/files/{task['id']}",
                    archive,
                    maximum=128 * 1024**2,
                    progress=self.transfer_progress,
                )
                candidate = prepare_update(self.home, archive, payload["release"])
                return {
                    "message": "Đã kiểm tra gói mới; đang chuyển phiên bản máy trạm.",
                    "version": candidate["version"],
                    "activate": candidate,
                }
            finally:
                archive.unlink(missing_ok=True)
        raise ValueError("Thao tác không nằm trong danh sách máy trạm hỗ trợ.")

    def flush_results(self):
        for task_id, entry in list(self.journal.items()):
            if entry.get("reported") or entry["state"] == "running":
                continue
            self.transport.post(
                "/v1/report",
                {
                    "task_id": task_id,
                    "state": entry["state"],
                    "result": entry["result"],
                },
            )
            entry["reported"] = True
            atomic_json(self.journal_path, self.journal)
            if entry["result"].get("activate"):
                activate(self.home, entry["result"]["activate"])
                return True
        return False

    def run(self):
        atomic_json(
            self.home / "health.json",
            {
                "pid": os.getpid(),
                "version": VERSION,
                "at": time.time(),
                "instance": os.environ.get("SUNNY_AGENT_INSTANCE", ""),
            },
        )
        heartbeat = threading.Thread(target=self.heartbeat, daemon=True)
        heartbeat.start()
        try:
            while not self.stop.is_set():
                try:
                    if read_json(self.home / "connection.json") != self.config:
                        return 75
                    if self.flush_results():
                        return 75
                    reply = self.poll()
                    atomic_json(
                        self.home / "status.json",
                        {
                            "status": reply["status"],
                            "at": time.time(),
                            "version": VERSION,
                            "environment": self.environment,
                        },
                    )
                    task = reply.get("task")
                    if task:
                        if task["id"] in self.journal:
                            self.journal[task["id"]]["reported"] = False
                            continue
                        self.current = task["id"]
                        self.journal[self.current] = {"state": "running", "result": {}}
                        atomic_json(self.journal_path, self.journal)
                        try:
                            result = self.execute(task)
                            entry = {"state": "success", "result": result}
                        except Exception as exc:  # noqa: BLE001
                            entry = {
                                "state": "failed",
                                "result": {"message": str(exc)[:1200]},
                            }
                        self.journal[self.current] = entry
                        atomic_json(self.journal_path, self.journal)
                        self.current, self.progress = "", {}
                except Exception as exc:  # noqa: BLE001
                    atomic_json(
                        self.home / "status.json",
                        {
                            "status": "offline",
                            "at": time.time(),
                            "error": str(exc)[:500],
                            "version": VERSION,
                        },
                    )
                self.stop.wait(3)
        finally:
            self.stop.set()
        return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--home", type=Path)
    parser.add_argument("--self-check", action="store_true")
    args = parser.parse_args()
    if args.self_check:
        import ssl

        assert ssl.OPENSSL_VERSION and PROTOCOL == 1
        print(json.dumps({"ok": True, "version": VERSION, "protocol": PROTOCOL}))
        return 0
    if not args.home:
        parser.error("--home is required")
    with exclusive(args.home / "agent.lock"):
        return Agent(args.home).run()


if __name__ == "__main__":
    raise SystemExit(main())
