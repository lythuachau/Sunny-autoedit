from __future__ import annotations

import argparse
import json
import logging
import msvcrt
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import NamedTuple

LOGGER = logging.getLogger(__name__)
HIDDEN = subprocess.CREATE_NO_WINDOW
DOCKER = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Docker/Docker"


class HostDeployment(NamedTuple):
    workspace: Path
    editor_home: Path
    runtime: Path

    @property
    def portal(self) -> Path:
        return self.workspace / "work/SunnyTool-portal"


def read_config(path: Path) -> HostDeployment:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if (
        not isinstance(value, dict)
        or set(value) != {"schema", "workspace", "editor_home"}
        or type(value["schema"]) is not int
        or value["schema"] != 1
    ):
        raise ValueError("Invalid Windows host deployment configuration.")
    paths = []
    for key in ("workspace", "editor_home"):
        text = value[key]
        if (
            not isinstance(text, str)
            or text.startswith("\\\\")
            or not Path(text).is_absolute()
        ):
            raise ValueError("Host installation paths must be absolute local paths.")
        paths.append(Path(text).resolve(strict=True))
    return HostDeployment(*paths, path.resolve().parent)


def local_json(port: int, path: str) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(f"http://127.0.0.1:{port}{path}", timeout=3) as response:
        return json.load(response)


def listening(host: str, port: int) -> bool:
    with socket.socket() as connection:
        connection.settimeout(1)
        return connection.connect_ex((host, port)) == 0


def launch(command: list[str], directory: Path, log: Path, environment=None):
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    with log.open("ab") as output:
        return subprocess.Popen(
            command,
            cwd=directory,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=HIDDEN,
            startupinfo=startup,
        )


def wait_for(check, seconds: int) -> dict:
    deadline = time.monotonic() + seconds
    while True:
        try:
            return check()
        except (OSError, ValueError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(1)


def ensure_content(deployment: HostDeployment) -> dict:
    def report():
        value = local_json(8781, "/api/health")
        if (
            value.get("application") != "SunnyTool"
            or value.get("mode") != "content-host"
        ):
            raise ValueError(
                "Port 8781 is not the expected Content host; existing service preserved."
            )
        return {key: value.get(key) for key in ("application", "mode", "version")}

    if listening("127.0.0.1", 8781):
        return report()
    script = deployment.workspace / "work/sunny-content-host/content_host.pyw"
    launch(
        [
            str(deployment.workspace / ".venv/Scripts/pythonw.exe"),
            "-E",
            "-B",
            str(script),
        ],
        script.parent,
        deployment.runtime / "content-startup.log",
    )
    return wait_for(report, 30)


def ensure_editor(deployment: HostDeployment) -> dict:
    active = json.loads(
        (deployment.editor_home / "active.json").read_text(encoding="utf-8-sig")
    )
    versions = (deployment.editor_home / "versions").resolve(strict=True)
    workspace = Path(active["workspace"]).resolve(strict=True)
    if workspace == versions or not workspace.is_relative_to(versions):
        raise ValueError("Editor active installation escaped its versions directory.")
    sys.path.insert(0, str(workspace))
    try:
        from sunny_workstation.local_editor import (
            ensure_launcher,
            selected_install,
            start_editor,
        )

        selected_install(deployment.editor_home)
        ensure_launcher(deployment.editor_home)
        value = start_editor(deployment.editor_home)
        return {key: value.get(key) for key in ("application", "mode", "version")}
    finally:
        sys.path.remove(str(workspace))


def docker_ready() -> bool:
    try:
        result = subprocess.run(
            [
                str(DOCKER / "resources/bin/docker.exe"),
                "--context",
                "desktop-linux",
                "info",
                "--format",
                "{{.OSType}}",
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=5,
            creationflags=HIDDEN,
        )
        return result.returncode == 0 and result.stdout.strip() == "linux"
    except (OSError, subprocess.TimeoutExpired):
        return False


def ensure_web(deployment: HostDeployment) -> dict:
    if not docker_ready():
        launch(
            [str(DOCKER / "Docker Desktop.exe")],
            DOCKER,
            deployment.runtime / "docker-startup.log",
        )
        deadline = time.monotonic() + 120
        while not docker_ready():
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    "Docker Desktop is not ready; native Content and Editor are preserved."
                )
            time.sleep(3)
    environment = os.environ.copy() | {"SUNNY_WEB_PORT": "8791"}
    with (deployment.runtime / "docker-startup.log").open("ab") as output:
        subprocess.run(
            [
                str(DOCKER / "resources/bin/docker.exe"),
                "--context",
                "desktop-linux",
                "compose",
                "--project-name",
                "sunnytool-web",
                "-f",
                str(deployment.portal / "compose.windows.yml"),
                "up",
                "-d",
                "--no-build",
            ],
            cwd=deployment.portal,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            timeout=60,
            check=True,
            creationflags=HIDDEN,
        )

    def report():
        value = local_json(8791, "/healthz")
        if (
            value.get("application") != "SunnyTool Portal"
            or value.get("ok") is not True
        ):
            raise ValueError("Docker web did not report the expected application.")
        return {"runtime": "docker", "port": 8791}

    return wait_for(report, 20)


def ensure_edge(deployment: HostDeployment) -> dict:
    root = deployment.workspace / "work/sunnytool-lan-host"
    if json.loads((root / "gateway.json").read_text(encoding="utf-8")) != {
        "mode": "docker"
    }:
        raise ValueError("Windows HTTPS edge must use the verified Docker gateway.")
    if not listening("192.168.1.61", 443):
        launch(
            [
                str(deployment.workspace / ".venv/Scripts/pythonw.exe"),
                "-E",
                "-B",
                str(deployment.portal / "lan_host.py"),
            ],
            deployment.portal,
            deployment.runtime / "edge-startup.log",
            os.environ.copy() | {"SUNNY_LAN_RUNTIME_ROOT": str(root)},
        )

    def report():
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open("https://barotool.indevs.in/healthz", timeout=3) as response:
            value = json.load(response)
        if (
            value.get("application") != "SunnyTool Portal"
            or value.get("ok") is not True
        ):
            raise ValueError("HTTPS edge is not the expected SunnyTool gateway.")
        return {"https": True, "url": "https://barotool.indevs.in"}

    return wait_for(report, 30)


def run(deployment: HostDeployment) -> dict:
    result = {"schema": 1, "started_at": time.time(), "components": {}}
    for name, ensure in (
        ("content", ensure_content),
        ("editor", ensure_editor),
        ("web", ensure_web),
        ("https", ensure_edge),
    ):
        try:
            result["components"][name] = {"ok": True, **ensure(deployment)}
            LOGGER.info("%s ready", name)
        except Exception as error:
            result["components"][name] = {"ok": False, "error": str(error)}
            LOGGER.exception("%s startup requires inspection", name)
    result["finished_at"] = time.time()
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args(argv)
    deployment = read_config(args.config)
    logging.basicConfig(filename=deployment.runtime / "startup.log", level=logging.INFO)
    with (deployment.runtime / "startup.lock").open("a+b") as lock:
        if not lock.tell():
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            LOGGER.info("Windows host startup is already in progress")
            return 0
        result = run(deployment)
        temporary = deployment.runtime / "startup-status.next"
        temporary.write_text(json.dumps(result, indent=2), encoding="utf-8")
        temporary.replace(deployment.runtime / "startup-status.json")
        return int(any(not item["ok"] for item in result["components"].values()))


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    raise SystemExit(main())
