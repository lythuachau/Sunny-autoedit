from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from uuid import uuid4


def write(path, value):
    temporary = path.with_suffix(".next")
    temporary.write_text(json.dumps(value), encoding="utf-8")
    temporary.replace(path)


def transition(config):
    state_file = Path(config["state_file"])
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x100001, False, int(config["pid"]))
    if not handle:
        raise OSError("Chưa xác nhận được tiến trình máy chủ; chưa chuyển bản.")
    time.sleep(4)
    try:
        if not kernel.TerminateProcess(handle, 0):
            raise OSError("Máy chủ chưa dừng; chưa chuyển phiên bản.")
    finally:
        kernel.CloseHandle(handle)
    time.sleep(3)
    for candidate, rollback in ((config["new"], False), (config["old"], True)):
        instance = uuid4().hex
        environment = (
            os.environ.copy()
            | config["env"]
            | {"SUNNY_SERVER_DISPATCHED": "1", "SUNNY_SERVER_INSTANCE": instance}
        )
        with (state_file.parent / "runtime.log").open("a", encoding="utf-8") as log:
            child = subprocess.Popen(
                [candidate["python"], "-B", "-m", "core.jewelry.web_studio"],
                cwd=candidate["workspace"],
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        healthy = False
        for _ in range(60):
            time.sleep(1)
            if child.poll() is not None:
                break
            try:
                with urllib.request.urlopen(
                    "http://127.0.0.1:"
                    + config["env"]["SUNNY_CONTENT_PORT"]
                    + "/api/editor/server-health",
                    timeout=2,
                ) as response:
                    report = json.load(response)
                healthy = (
                    report.get("version") == candidate["version"]
                    and report.get("instance") == instance
                )
                if healthy:
                    break
            except (OSError, ValueError):
                continue
        if healthy:
            if not rollback:
                write(Path(config["active_file"]), candidate | {"env": config["env"]})
            write(
                state_file,
                {
                    "state": "rolled_back" if rollback else "success",
                    "message": "Đã quay lại bản máy chủ trước."
                    if rollback
                    else "Máy chủ đã cập nhật và kết nối lại.",
                    "version": candidate["version"],
                    "at": time.time(),
                },
            )
            return
        if child.poll() is None:
            subprocess.run(
                ["taskkill.exe", "/PID", str(child.pid), "/T", "/F"],
                check=False,
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            child.wait(timeout=20)
        time.sleep(3)
    raise OSError(
        "Cần mở lại máy chủ bằng launcher cũ; mã nguồn và dữ liệu cũ vẫn được giữ."
    )


if __name__ == "__main__":
    configuration = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    try:
        transition(configuration)
    except Exception as error:  # noqa: BLE001
        write(
            Path(configuration["state_file"]),
            {"state": "failed", "message": str(error), "at": time.time()},
        )
