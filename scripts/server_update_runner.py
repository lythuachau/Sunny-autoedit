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


def process_created(kernel, handle):
    values = [ctypes.c_ulonglong() for _ in range(4)]
    if not kernel.GetProcessTimes(handle, *(ctypes.byref(value) for value in values)):
        raise OSError("Chưa xác minh được thời điểm tạo tiến trình.")
    return values[0].value


def owned_service_handle(kernel, child, pid, candidate, identity, parent):
    if type(pid) is not int or child.poll() is not None:
        raise OSError("Tiến trình bản thử chưa được xác minh.")
    handle = kernel.OpenProcess(0x101001, False, pid)
    if not handle:
        raise OSError("Chưa giữ được tiến trình bản thử.")
    try:
        if pid != child.pid and parent(pid) != child.pid:
            raise OSError("Dịch vụ không thuộc tiến trình bản thử.")
        python = Path(candidate["python"]).resolve()
        images = {python}
        configuration = python.parent.parent / "pyvenv.cfg"
        if configuration.is_file():
            for line in configuration.read_text(encoding="utf-8-sig").splitlines():
                key, separator, value = line.partition("=")
                if separator and key.strip() == "home":
                    images.add((Path(value.strip()) / python.name).resolve())
        report = identity(pid)
        if Path(report["image"]).resolve() not in images or report[
            "process_created"
        ] != process_created(kernel, handle):
            raise OSError("Danh tính tiến trình bản thử không khớp.")
        return handle
    except Exception:
        kernel.CloseHandle(handle)
        raise


def transition(config):
    sys.path.insert(0, config["old"]["workspace"])
    from sunny_workstation.local_editor import (
        listener_pid,
        process_identity,
        process_parent,
    )

    state_file = Path(config["state_file"])
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel.GetProcessTimes.argtypes = [ctypes.c_void_p, *([ctypes.c_void_p] * 4)]
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    handle = kernel.OpenProcess(0x100001, False, int(config["pid"]))
    if not handle:
        raise OSError("Chưa xác nhận được tiến trình máy chủ; chưa chuyển bản.")
    try:
        time.sleep(4)
        if not kernel.TerminateProcess(handle, 0):
            raise OSError("Máy chủ chưa dừng; chưa chuyển phiên bản.")
        if kernel.WaitForSingleObject(handle, 20000) != 0:
            raise OSError("Máy chủ chưa dừng hẳn; chưa chuyển phiên bản.")
    finally:
        kernel.CloseHandle(handle)
    port = int(
        config["env"].get("SUNNY_HEALTH_PORT") or config["env"]["SUNNY_CONTENT_PORT"]
    )
    dispatch_env = dict(config["env"])
    if dispatch_env.get("SUNNY_STUDIO_MODE") == "editor-local":
        dispatch_env.pop("SUNNY_PROJECT_ROOT", None)
        dispatch_env.pop("SUNNY_CONTENT_URL", None)
    allow_wildcard = dispatch_env.get("SUNNY_STUDIO_MODE", "both") != "editor-local"
    failures = []
    for candidate, rollback in ((config["new"], False), (config["old"], True)):
        if listener_pid(port, allow_wildcard=allow_wildcard) is not None:
            raise OSError(
                "Cổng còn dịch vụ chưa xác minh; giữ nguyên tiến trình lạ, kiểm tra cổng trước khi mở lại bản cũ."
            )
        instance = uuid4().hex
        environment = (
            os.environ.copy()
            | dispatch_env
            | {"SUNNY_SERVER_DISPATCHED": "1", "SUNNY_SERVER_INSTANCE": instance}
        )
        child = None
        owned_handle = None
        healthy = False
        try:
            with (state_file.parent / "runtime.log").open("a", encoding="utf-8") as log:
                child = subprocess.Popen(
                    [candidate["python"], "-B", "-m", "core.jewelry.web_studio"],
                    cwd=candidate["workspace"],
                    env=environment,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            for _ in range(60):
                time.sleep(1)
                if child.poll() is not None:
                    break
                try:
                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{port}/api/editor/server-health", timeout=2
                    ) as response:
                        report = json.load(response)
                    healthy = (
                        report.get("application", "SunnyTool") == "SunnyTool"
                        and report.get("version") == candidate["version"]
                        and report.get("instance") == instance
                        and report.get(
                            "mode", dispatch_env.get("SUNNY_STUDIO_MODE", "both")
                        )
                        == dispatch_env.get("SUNNY_STUDIO_MODE", "both")
                        and listener_pid(port, allow_wildcard=allow_wildcard)
                        == report.get("pid")
                    )
                    if healthy:
                        owned_handle = owned_service_handle(
                            kernel,
                            child,
                            report.get("pid"),
                            candidate,
                            process_identity,
                            process_parent,
                        )
                        break
                except (OSError, ValueError):
                    healthy = False
            if healthy:
                if not rollback:
                    write(
                        Path(config["active_file"]), candidate | {"env": dispatch_env}
                    )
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
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            healthy = False
            failures.append(str(error))
        finally:
            try:
                if not healthy and child is not None:
                    pid = listener_pid(port, allow_wildcard=allow_wildcard)
                    if pid is not None and owned_handle is None:
                        owned_handle = owned_service_handle(
                            kernel,
                            child,
                            pid,
                            candidate,
                            process_identity,
                            process_parent,
                        )
                    if owned_handle is not None:
                        if not kernel.TerminateProcess(owned_handle, 0):
                            raise OSError(
                                "Tiến trình bản thử chưa dừng; chưa khôi phục."
                            )
                        if kernel.WaitForSingleObject(owned_handle, 20000) != 0:
                            raise OSError(
                                "Tiến trình bản thử còn chạy; chưa khôi phục."
                            )
                    if child.poll() is None:
                        child.terminate()
                        child.wait(timeout=20)
            finally:
                if owned_handle is not None:
                    kernel.CloseHandle(owned_handle)
        time.sleep(3)
    raise OSError(
        "Cần mở lại máy chủ bằng launcher cũ; mã nguồn và dữ liệu cũ vẫn được giữ. "
        + "; ".join(failures)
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
