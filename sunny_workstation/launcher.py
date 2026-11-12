from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    temporary = path.with_suffix(".next")
    temporary.write_text(json.dumps(value), encoding="utf-8")
    temporary.replace(path)


def stop_child(child):
    if child.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill.exe", "/PID", str(child.pid), "/T", "/F"],
            check=False,
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    else:
        child.terminate()
    child.wait(timeout=20)


def launch(home: Path):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(home / "versions" / read(home / "active.json")["directory"]))
    from sunny_workstation.common import exclusive

    with exclusive(home / "launcher.lock"):
        while True:
            active = read(home / "active.json")
            source = (home / "versions" / active["directory"]).resolve()
            if not source.is_relative_to((home / "versions").resolve()):
                raise ValueError("Đường dẫn phiên bản chưa hợp lệ.")
            started = time.time()
            instance = uuid4().hex
            with (home / "runtime.log").open("a", encoding="utf-8") as log:
                child = subprocess.Popen(
                    [
                        active["python"],
                        "-B",
                        "-m",
                        "sunny_workstation.agent",
                        "--home",
                        str(home),
                    ],
                    cwd=source,
                    env=os.environ.copy() | {"SUNNY_AGENT_INSTANCE": instance},
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                healthy = False
                for _ in range(30):
                    time.sleep(1)
                    if child.poll() is not None:
                        break
                    try:
                        health = read(home / "health.json")
                        healthy = (
                            health.get("instance") == instance
                            and health["at"] >= started
                            and health["version"] == active["version"]
                        )
                    except (OSError, ValueError, KeyError):
                        healthy = False
                    if healthy:
                        break
                if not healthy:
                    if child.poll() is None:
                        stop_child(child)
                    previous = active.get("previous")
                    if active.get("pending_health") and previous:
                        write(home / "active.json", previous)
                        write(
                            home / "update-status.json",
                            {
                                "status": "rolled_back",
                                "message": "Bản mới chưa khởi động ổn định; đã quay lại bản trước.",
                                "at": time.time(),
                            },
                        )
                        continue
                    return 1
                if active.get("pending_health"):
                    active["pending_health"] = False
                    write(home / "active.json", active)
                    write(
                        home / "update-status.json",
                        {
                            "status": "success",
                            "version": active["version"],
                            "at": time.time(),
                        },
                    )
                result = child.wait()
            if result != 75:
                return result


if __name__ == "__main__":
    raise SystemExit(launch(Path(sys.argv[1]).resolve()))
