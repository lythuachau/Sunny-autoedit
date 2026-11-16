from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from .common import exclusive, read_json

EDITOR_URL = "http://127.0.0.1:8782/editor"
LAUNCHER_URL = "http://127.0.0.1:8784"
OPEN_URI = "sunny-editor://open"
UPDATE_URI = "sunny-editor://update"
CONNECT_URI = "sunny-editor://connect"
LAUNCH_URLS = {
    OPEN_URI: EDITOR_URL,
    UPDATE_URI: EDITOR_URL + "#sunny-update",
    CONNECT_URI: None,
}
PORTAL_ORIGIN = "https://barotool.indevs.in"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class LocalEditorError(RuntimeError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def home_path(value: str | Path | None = None) -> Path:
    return Path(
        value
        or os.environ.get("SUNNY_EDITOR_HOME")
        or Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        / "SunnyTool"
    ).resolve()


def allowed_origin(value: str) -> bool:
    if value == PORTAL_ORIGIN:
        return True
    try:
        parsed = urlsplit(value)
        return (
            parsed.scheme == "http"
            and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
            and parsed.port is not None
            and 1 <= parsed.port <= 65535
            and not parsed.username
            and not parsed.password
            and not parsed.path
            and not parsed.query
            and not parsed.fragment
            and value == f"http://{parsed.netloc}"
        )
    except ValueError:
        return False


def validate_uri(value: str) -> str:
    if value not in LAUNCH_URLS:
        raise LocalEditorError("Only SunnyTool open, connect and update links are supported.")
    return value


def selected_install(home: Path) -> dict:
    active = read_json(home / "active.json", {})
    try:
        workspace = Path(active["workspace"]).resolve(strict=True)
        python = Path(active["python"]).resolve(strict=True)
        versions = (home / "versions").resolve(strict=True)
        if (
            workspace == versions
            or not workspace.is_relative_to(versions)
            or not python.is_relative_to(workspace / ".venv")
            or not python.is_file()
            or not (workspace / "sunny_workstation/local_editor.py").is_file()
            or not re.fullmatch(r"\d+\.\d+\.\d+", active["version"])
        ):
            raise ValueError("invalid installation")
    except (KeyError, OSError, TypeError, ValueError) as exc:
        raise LocalEditorError(
            "Run install_sunny_editor.ps1 with a verified Editor release first."
        ) from exc
    return {
        "workspace": str(workspace),
        "python": str(python),
        "version": active["version"],
    }


def local_json(port: int, path: str, *, post: bool = False) -> dict:
    url = f"http://127.0.0.1:{port}{path}"
    request = urllib.request.Request(
        url,
        data=b"{}" if post else None,
        headers={
            "Content-Type": "application/json",
            "Origin": f"http://127.0.0.1:{port}",
        },
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=2) as response:
        body = response.read(65537)
        if len(body) > 65536:
            raise LocalEditorError("Unexpected local service response.")
        result = json.loads(body)
        if not isinstance(result, dict):
            raise LocalEditorError("Unexpected local service response.")
        return result


def occupied(port: int) -> bool:
    with socket.socket() as connection:
        connection.settimeout(0.3)
        return connection.connect_ex(("127.0.0.1", port)) == 0


def process_identity(pid: int) -> dict:
    if os.name != "nt" or type(pid) is not int or pid <= 0:
        raise LocalEditorError("Windows process identity is required.")
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        *([ctypes.POINTER(wintypes.FILETIME)] * 4),
    ]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        raise OSError("Editor process is not available for identity verification.")
    try:
        image = ctypes.create_unicode_buffer(32768)
        length = wintypes.DWORD(len(image))
        if not kernel.QueryFullProcessImageNameW(
            handle, 0, image, ctypes.byref(length)
        ):
            raise OSError("Editor process image could not be verified.")
        created, exited, system, user = (wintypes.FILETIME() for _ in range(4))
        if not kernel.GetProcessTimes(
            handle,
            ctypes.byref(created),
            ctypes.byref(exited),
            ctypes.byref(system),
            ctypes.byref(user),
        ):
            raise OSError("Editor process creation time could not be verified.")
        return {
            "image": str(Path(image.value).resolve(strict=True)),
            "process_created": (created.dwHighDateTime << 32) | created.dwLowDateTime,
        }
    finally:
        kernel.CloseHandle(handle)


def listener_pid(port: int, *, allow_wildcard: bool = False) -> int | None:
    if os.name != "nt":
        raise LocalEditorError("Windows listener ownership is required.")
    from ctypes import wintypes

    api = ctypes.WinDLL("iphlpapi", use_last_error=True).GetExtendedTcpTable
    api.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.BOOL,
        wintypes.ULONG,
        ctypes.c_int,
        wintypes.ULONG,
    ]
    size = wintypes.DWORD()
    result = api(None, ctypes.byref(size), False, 2, 3, 0)
    if result not in {0, 122}:
        raise OSError("Editor listener ownership could not be verified.")
    for _ in range(3):
        buffer = ctypes.create_string_buffer(size.value)
        result = api(buffer, ctypes.byref(size), False, 2, 3, 0)
        if result == 122:
            continue
        if result != 0:
            raise OSError("Editor listener ownership could not be verified.")
        count = wintypes.DWORD.from_buffer(buffer).value
        rows = (wintypes.DWORD * (count * 6)).from_buffer(
            buffer, ctypes.sizeof(wintypes.DWORD)
        )
        for offset in range(0, len(rows), 6):
            state, address, local_port, _, _, owner = rows[offset : offset + 6]
            if (
                state == 2
                and socket.ntohs(local_port & 0xFFFF) == port
                and socket.inet_ntoa(address.to_bytes(4, "little"))
                in ({"127.0.0.1", "0.0.0.0"} if allow_wildcard else {"127.0.0.1"})
            ):
                return owner
        return None
    raise OSError("Editor listener ownership changed during verification.")


def process_parent(pid: int) -> int | None:
    if os.name != "nt":
        raise LocalEditorError("Windows process ancestry is required.")
    from ctypes import wintypes

    class ProcessEntry(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD),
            ("usage", wintypes.DWORD),
            ("pid", wintypes.DWORD),
            ("heap", ctypes.c_size_t),
            ("module", wintypes.DWORD),
            ("threads", wintypes.DWORD),
            ("parent", wintypes.DWORD),
            ("priority", wintypes.LONG),
            ("flags", wintypes.DWORD),
            ("exe", wintypes.WCHAR * 260),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
    kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateToolhelp32Snapshot(2, 0)
    if handle == ctypes.c_void_p(-1).value:
        raise OSError("Editor process ancestry could not be verified.")
    try:
        entry = ProcessEntry()
        entry.size = ctypes.sizeof(entry)
        exists = kernel.Process32FirstW(handle, ctypes.byref(entry))
        while exists:
            if entry.pid == pid:
                return entry.parent
            exists = kernel.Process32NextW(handle, ctypes.byref(entry))
        return None
    finally:
        kernel.CloseHandle(handle)


def owned_editor(home: Path, report: dict, *, require_listener: bool = True) -> bool:
    receipt = read_json(home / "data/agent_jobs/runtime/editor-instance.json", {})
    if (
        not isinstance(receipt, dict)
        or not receipt
        or not all(
            receipt.get(key) == report.get(key)
            for key in ("pid", "instance", "device_id")
        )
        or not receipt.get("instance")
    ):
        return False
    workspace = Path(receipt["workspace"]).resolve(strict=True)
    python = Path(receipt["python"]).resolve(strict=True)
    roots = [
        home / "versions",
        home / "data/agent_jobs/workstations/server_updates/versions",
    ]
    if not any(
        workspace != root.resolve() and workspace.is_relative_to(root.resolve())
        for root in roots
    ):
        return False
    if python.parent != workspace / ".venv/Scripts" or python.name.lower() not in {
        "python.exe",
        "pythonw.exe",
    }:
        return False
    configuration = {}
    for line in (
        (workspace / ".venv/pyvenv.cfg").read_text(encoding="utf-8-sig").splitlines()
    ):
        key, separator, value = line.partition("=")
        if separator:
            configuration[key.strip()] = value.strip()
    image = Path(receipt["image"]).resolve(strict=True)
    expected_images = {python}
    if configuration.get("home"):
        base = Path(configuration["home"]).resolve(strict=True)
        expected_images |= {base / "python.exe", base / "pythonw.exe"}
    identity = process_identity(report["pid"])
    return (
        image in expected_images
        and Path(identity["image"]).resolve() == image
        and type(receipt.get("process_created")) is int
        and identity["process_created"] == receipt["process_created"]
        and (not require_listener or listener_pid(8782) == report["pid"])
    )


def owned_child_receipt(home: Path, instance: str, parent: int) -> dict | None:
    receipt = read_json(home / "data/agent_jobs/runtime/editor-instance.json", {})
    if not isinstance(receipt, dict):
        return None
    if (
        receipt.get("instance") == instance
        and (
            receipt.get("pid") == parent or process_parent(receipt.get("pid")) == parent
        )
        and owned_editor(home, receipt, require_listener=False)
    ):
        return receipt
    return None


def stop_owned_child(home: Path, instance: str, child: subprocess.Popen) -> None:
    if child.poll() is not None:
        return
    receipt = owned_child_receipt(home, instance, child.pid)
    if receipt:
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x1001, False, receipt["pid"])
        if not handle:
            raise OSError("Installer-owned Editor process requires local inspection.")
        try:
            if (
                process_identity(receipt["pid"])["process_created"]
                != receipt["process_created"]
            ):
                raise LocalEditorError(
                    "Editor process identity changed before cleanup."
                )
            if not kernel.TerminateProcess(handle, 0):
                raise OSError("Owned Editor process did not stop.")
        finally:
            kernel.CloseHandle(handle)
        child.wait(timeout=15)
    else:
        raise LocalEditorError(
            "Editor startup failed before its ownership receipt; inspect the local process without stopping unrelated services."
        )


def probe_editor(home: Path, *, instance: str | None = None) -> dict | None:
    if not occupied(8782):
        return None
    try:
        report = local_json(8782, "/api/health")
        device = read_json(home / "data/agent_jobs/runtime/device.json", {})
        expected_device = device.get("device_id") if isinstance(device, dict) else None
        valid = (
            report.get("ok") is True
            and report.get("application") == "SunnyTool"
            and report.get("runtime_schema") == 1
            and report.get("mode") == "editor-local"
            and report.get("local_execution") is True
            and isinstance(report.get("pid"), int)
            and report["pid"] > 0
            and isinstance(report.get("version"), str)
            and re.fullmatch(r"\d+\.\d+\.\d+", report["version"]) is not None
            and isinstance(report.get("instance"), str)
            and bool(expected_device)
            and report.get("device_id") == expected_device
            and (instance is None or report.get("instance") == instance)
            and owned_editor(home, report)
        )
        if valid:
            return report
    except (OSError, ValueError, TypeError, KeyError, LocalEditorError):
        pass
    raise LocalEditorError(
        "Port 8782 is occupied by an unverified service; leave it running and resolve the port conflict."
    )


def launcher_status(home: Path) -> dict:
    editor = probe_editor(home)
    version = editor["version"] if editor else selected_install(home)["version"]
    return {
        "application": "SunnyTool",
        "launcher": True,
        "runtime_schema": 1,
        "mode": "editor-local",
        "version": version,
        "device_name": socket.gethostname(),
        "state": "running" if editor else "stopped",
        "editor_url": EDITOR_URL,
        "supported_uris": list(LAUNCH_URLS),
    }


def editor_environment(home: Path, instance: str) -> dict:
    environment = os.environ.copy()
    for key in tuple(environment):
        if key.startswith(("SUNNY_", "DRAFT_AI_", "PYTHON")):
            environment.pop(key)
    environment.update(
        {
            "SUNNY_EDITOR_HOME": str(home),
            "SUNNY_STUDIO_MODE": "editor-local",
            "SUNNY_STUDIO_STORE_ROOT": str(home / "data/agent_jobs"),
            "DRAFT_AI_ARTIFACT_DIR": str(home / "data"),
            "SUNNY_SOURCE_CATALOG_ROOT": str(home / "data/source_catalog"),
            "SUNNY_STUDIO_CONFIG_ROOT": str(home / "config"),
            "DRAFT_AI_CUSTOM_SFX_ROOT": str(home / "data/sfx_library"),
            "SUNNY_MIX_REFERENCE": str(home / "data/mix_reference.json"),
            "SUNNY_EDITOR_PORT": "8782",
            "SUNNY_SERVER_INSTANCE": instance,
        }
    )
    settings = read_json(home / "settings.json", {})
    for key, field in (
        ("SUNNY_PROJECT_ROOT", "project_root"),
        ("SUNNY_CONTENT_URL", "content_url"),
    ):
        if settings.get(field):
            environment[key] = str(settings[field])
    return environment


def start_editor(home: Path) -> dict:
    with exclusive(home / "editor-start.lock"):
        report = probe_editor(home)
        if report:
            return report
        active = selected_install(home)
        instance = uuid4().hex
        with (home / "editor.log").open("a", encoding="utf-8") as log:
            child = subprocess.Popen(
                [
                    active["python"],
                    "-E",
                    "-B",
                    "-m",
                    "core.jewelry.web_studio",
                    "--mode",
                    "editor-local",
                    "--port",
                    "8782",
                ],
                cwd=active["workspace"],
                env=editor_environment(home, instance),
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=HIDDEN,
            )
        for _ in range(90):
            if child.poll() is not None:
                raise LocalEditorError(
                    "Editor startup failed; inspect the local editor.log file."
                )
            try:
                report = probe_editor(home, instance=instance)
                if report:
                    return report
            except LocalEditorError:
                pass
            time.sleep(1)
        stop_owned_child(home, instance, child)
        raise LocalEditorError(
            "Editor startup health check timed out; the previous installation remains available."
        )


def launcher_report() -> dict | None:
    if not occupied(8784):
        return None
    try:
        report = local_json(8784, "/health")
        if (
            report.get("application") == "SunnyTool"
            and report.get("launcher") is True
            and report.get("runtime_schema") == 1
            and report.get("mode") == "editor-local"
            and report.get("editor_url") == EDITOR_URL
        ):
            return report
    except (OSError, ValueError, LocalEditorError):
        pass
    raise LocalEditorError(
        "Port 8784 is occupied by an unverified service; leave it running and resolve the port conflict."
    )


def ensure_launcher(home: Path) -> None:
    if launcher_report():
        try:
            with exclusive(home / "launcher.lock"):
                raise LocalEditorError(
                    "Another installation owns port 8784; use its home or close its Launcher normally."
                )
        except OSError:
            pass
        return
    active = selected_install(home)
    with (home / "launcher.log").open("a", encoding="utf-8") as log:
        child = subprocess.Popen(
            [
                active["python"],
                "-E",
                "-B",
                "-m",
                "sunny_workstation.local_editor",
                "serve",
                "--home",
                str(home),
            ],
            cwd=active["workspace"],
            env=editor_environment(home, ""),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=HIDDEN,
        )
    for _ in range(40):
        if launcher_report():
            return
        if child.poll() is not None:
            raise LocalEditorError(
                "Launcher startup failed; inspect the local launcher.log file."
            )
        time.sleep(0.25)
    child.terminate()
    child.wait(timeout=10)
    raise LocalEditorError("Launcher startup timed out.")


def handler_for(home: Path):
    from .web_bridge import BridgeBroker

    bridge = BridgeBroker(home, lambda: start_editor(home))

    class LauncherHandler(BaseHTTPRequestHandler):
        server_version = "SunnyLauncher"
        sys_version = ""

        def log_message(self, *args):
            pass

        def respond(self, status: int, value: dict):
            body = json.dumps(value).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            origin = self.headers.get("Origin", "")
            if allowed_origin(origin):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header(
                    "Access-Control-Allow-Methods",
                    "GET, POST, OPTIONS"
                    if origin == PORTAL_ORIGIN and self.path.startswith("/bridge/")
                    else "GET, OPTIONS",
                )
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Access-Control-Allow-Private-Network", "true")
            self.end_headers()
            self.wfile.write(body)

        def valid_request(self) -> bool:
            if len(self.headers.get_all("Host", [])) != 1 or self.headers.get(
                "Host"
            ) not in {"127.0.0.1:8784", "localhost:8784"}:
                self.respond(403, {"error": "Invalid host."})
                return False
            origin = self.headers.get("Origin")
            if len(self.headers.get_all("Origin", [])) > 1 or (
                origin is not None and not allowed_origin(origin)
            ):
                self.respond(403, {"error": "Invalid origin."})
                return False
            return True

        def do_GET(self):
            if not self.valid_request():
                return
            parsed = urlsplit(self.path)
            if parsed.path == "/bridge/session":
                if self.headers.get("Origin") != PORTAL_ORIGIN:
                    self.respond(403, {"error": "Invalid bridge origin."})
                    return
                try:
                    fields = parse_qs(
                        parsed.query, strict_parsing=True, max_num_fields=1
                    )
                    if set(fields) != {"nonce"} or len(fields["nonce"]) != 1:
                        raise ValueError("Invalid connection session.")
                    self.respond(200, bridge.session(fields["nonce"][0]))
                except ValueError:
                    self.respond(400, {"error": "Invalid connection session."})
                return
            if self.path != "/health":
                self.respond(404, {"error": "Not found."})
                return
            try:
                self.respond(
                    200, launcher_status(home) | {"web_bridge": bridge.status()}
                )
            except (OSError, ValueError, LocalEditorError):
                self.respond(
                    503,
                    {
                        "error": "Local Editor installation or port conflict requires attention."
                    },
                )

        def do_POST(self):
            if not self.valid_request():
                return
            if (
                self.path != "/bridge/authorize"
                or self.headers.get("Origin") != PORTAL_ORIGIN
            ):
                self.respond(403, {"error": "Invalid bridge request."})
                return
            try:
                if (
                    self.headers.get("Transfer-Encoding")
                    or len(self.headers.get_all("Content-Length", [])) != 1
                    or self.headers.get_content_type() != "application/json"
                ):
                    raise ValueError("Invalid request body.")
                length = int(self.headers["Content-Length"])
                if not 1 <= length <= 256:
                    raise ValueError("Invalid request size.")
                self.connection.settimeout(5)
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict) or set(data) != {"nonce"}:
                    raise ValueError("Invalid connection session.")
                self.respond(202, bridge.authorize(data["nonce"]))
            except (ValueError, OSError) as error:
                self.respond(400, {"error": str(error)})

        def do_OPTIONS(self):
            if self.valid_request():
                if (
                    self.path == "/health"
                    and self.headers.get("Access-Control-Request-Method") == "GET"
                ) or (
                    self.headers.get("Origin") == PORTAL_ORIGIN
                    and self.headers.get("Access-Control-Request-Method")
                    == (
                        {"/bridge/session": "GET", "/bridge/authorize": "POST"}.get(
                            urlsplit(self.path).path
                        )
                    )
                    and set(
                        self.headers.get("Access-Control-Request-Headers", "")
                        .lower()
                        .replace(" ", "")
                        .split(",")
                    )
                    <= {"", "content-type"}
                ):
                    self.respond(200, {})
                else:
                    self.respond(403, {"error": "Unsupported request."})

    return LauncherHandler


def serve(home: Path) -> None:
    selected_install(home)
    with (
        exclusive(home / "launcher.lock"),
        ThreadingHTTPServer(("127.0.0.1", 8784), handler_for(home)) as server,
    ):
        server.daemon_threads = True
        server.serve_forever()


def update(home: Path, *, apply: bool) -> dict:
    if not probe_editor(home):
        raise LocalEditorError("Open the local Editor before requesting an update.")
    if apply:
        status = local_json(8782, "/api/editor/local/status")
        if status.get("update", {}).get("state") != "ready":
            raise LocalEditorError(
                "Prepare the update and wait for state ready before applying it."
            )
    return local_json(
        8782, "/api/editor/local/update/" + ("apply" if apply else "prepare"), post=True
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        nargs="?",
        default="open",
        choices=("open", "serve", "autostart", "status", "update"),
    )
    parser.add_argument("--home", type=Path)
    parser.add_argument("--uri")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.uri is not None:
            validate_uri(args.uri)
            if args.command != "open":
                raise LocalEditorError(
                    "The open URI is valid only with the open command."
                )
        if args.apply and args.command != "update":
            raise LocalEditorError("--apply is valid only for update.")
        home = home_path(args.home)
        if args.command == "serve":
            serve(home)
        elif args.command == "autostart":
            home.mkdir(parents=True, exist_ok=True)
            ensure_launcher(home)
        elif args.command == "status":
            status = launcher_status(home)
            if status["state"] == "running":
                update_status = local_json(8782, "/api/editor/local/status").get(
                    "update", {}
                )
                status["update"] = {
                    key: update_status[key]
                    for key in ("state", "message", "version")
                    if key in update_status
                }
            print(json.dumps(status))
        elif args.command == "update":
            print(json.dumps(update(home, apply=args.apply)))
        else:
            home.mkdir(parents=True, exist_ok=True)
            ensure_launcher(home)
            start_editor(home)
            target_url = LAUNCH_URLS[args.uri or OPEN_URI]
            if target_url and not webbrowser.open(target_url):
                raise LocalEditorError(
                    "Editor is running. Open http://127.0.0.1:8782/editor in your browser."
                )
        return 0
    except (OSError, ValueError, LocalEditorError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
