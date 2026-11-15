from __future__ import annotations

import json
import logging
import msvcrt
import os
import ssl
import subprocess
import threading
import time
from contextlib import nullcontext
from http.server import ThreadingHTTPServer
from pathlib import Path

if __package__:
    from .server import PortalHandler
else:
    from server import PortalHandler

DOMAIN = "barotool.indevs.in"
LAN_IP = "192.168.1.61"
LAN_NETWORK = "192.168.1.0/24"
ROOT = Path(
    os.environ.get("SUNNY_LAN_RUNTIME_ROOT")
    or Path(__file__).resolve().parent.parent / "sunnytool-lan-host"
).resolve()
CADDY = ROOT / "bin/caddy-v2.11.9/caddy.exe"
ACME = ROOT / "bin/simple-acme-v2.4.1/wacs.exe"
ACME_BASE_URI = "https://acme-v02.api.letsencrypt.org/directory"
CONFIG = ROOT / "Caddyfile"
PRIVATE = ROOT / "private"
CERTIFICATES = PRIVATE / "certificates"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LOGGER = logging.getLogger(__name__)


def gateway_mode() -> str:
    path = ROOT / "gateway.json"
    if not path.is_file():
        return "native"
    value = json.loads(path.read_text(encoding="utf-8"))
    if value not in ({"mode": "native"}, {"mode": "docker"}):
        raise ValueError(
            "Gateway mode requires explicit native or docker configuration."
        )
    return value["mode"]


def caddy_configuration(https: bool) -> str:
    upstream = "reverse_proxy 127.0.0.1:8791 {\nheader_up Host 127.0.0.1:8791\n}"
    http = f"redir https://{DOMAIN}{{uri}} 308" if https else upstream
    text = f"""{{
admin 127.0.0.1:18790
auto_https off
default_bind {LAN_IP}
}}
http://{DOMAIN} {{
@lan remote_ip {LAN_NETWORK}
handle @lan {{
{http}
}}
handle {{
respond 403
}}
}}
"""
    if https:
        chain = (CERTIFICATES / "barotool-chain.pem").as_posix()
        key = (CERTIFICATES / "barotool-key.pem").as_posix()
        text += f"""https://{DOMAIN} {{
tls "{chain}" "{key}"
@lan remote_ip {LAN_NETWORK}
handle @lan {{
{upstream}
}}
handle {{
respond 403
}}
}}
"""
    return text


def certificate_stamp() -> int:
    chain = CERTIFICATES / "barotool-chain.pem"
    key = CERTIFICATES / "barotool-key.pem"
    if not chain.is_file() or not key.is_file():
        if any(
            (PRIVATE / name).is_file()
            for name in ("https-ready.json", "https-required.json")
        ):
            raise OSError("HTTPS files are missing; no HTTP downgrade applied")
        return 0
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(chain, key)
    return max(chain.stat().st_mtime_ns, key.stat().st_mtime_ns)


def persist_https_commitment() -> None:
    target = PRIVATE / "https-required.json"
    if not target.is_file():
        temporary = target.with_suffix(".next")
        temporary.write_text(
            json.dumps({"domain": DOMAIN, "at": time.time()}), encoding="utf-8"
        )
        temporary.replace(target)


def save_state(**state) -> None:
    path = ROOT / "state.next"
    path.write_text(
        json.dumps({"domain": DOMAIN, "pid": os.getpid(), "at": time.time(), **state}),
        encoding="utf-8",
    )
    path.replace(ROOT / "state.json")


def renew_certificates() -> None:
    while True:
        if not (PRIVATE / "https-ready.json").is_file():
            time.sleep(21600)
            continue
        try:
            with (ROOT / "renew.log").open("ab") as log:
                subprocess.run(
                    [
                        str(ACME),
                        "--renew",
                        "--id",
                        "SunnyToolLanPortal",
                        "--baseuri",
                        ACME_BASE_URI,
                        "--notaskscheduler",
                    ],
                    cwd=ACME.parent,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=HIDDEN,
                    timeout=1800,
                    check=True,
                )
        except (OSError, subprocess.SubprocessError):
            LOGGER.exception("HTTPS renewal requires local inspection")
        time.sleep(21600)


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=ROOT / "supervisor.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    with (ROOT / "supervisor.lock").open("a+b") as lock:
        if not lock.tell():
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        mode = gateway_mode()
        backend = (
            ThreadingHTTPServer(("127.0.0.1", 8791), PortalHandler)
            if mode == "native"
            else nullcontext(None)
        )
        with backend as server:
            if server is not None:
                server.daemon_threads = True
                threading.Thread(target=server.serve_forever, daemon=True).start()
            threading.Thread(target=renew_certificates, daemon=True).start()
            child = None
            stamp = None
            try:
                while True:
                    try:
                        next_stamp = certificate_stamp()
                        if stamp and not next_stamp:
                            raise OSError(
                                "HTTPS files are missing; no HTTP downgrade applied"
                            )
                        if next_stamp != stamp:
                            temporary = CONFIG.with_suffix(".next")
                            temporary.write_text(
                                caddy_configuration(bool(next_stamp)), encoding="utf-8"
                            )
                            subprocess.run(
                                [
                                    str(CADDY),
                                    "validate",
                                    "--config",
                                    str(temporary),
                                    "--adapter",
                                    "caddyfile",
                                ],
                                check=True,
                                timeout=20,
                                capture_output=True,
                                creationflags=HIDDEN,
                            )
                            if next_stamp:
                                persist_https_commitment()
                            temporary.replace(CONFIG)
                            if child and child.poll() is None:
                                subprocess.run(
                                    [
                                        str(CADDY),
                                        "reload",
                                        "--config",
                                        str(CONFIG),
                                        "--adapter",
                                        "caddyfile",
                                        "--force",
                                    ],
                                    check=True,
                                    timeout=20,
                                    capture_output=True,
                                    creationflags=HIDDEN,
                                )
                            stamp = next_stamp
                        if child is None or child.poll() is not None:
                            with (ROOT / "caddy.log").open("ab") as log:
                                child = subprocess.Popen(
                                    [
                                        str(CADDY),
                                        "run",
                                        "--config",
                                        str(CONFIG),
                                        "--adapter",
                                        "caddyfile",
                                    ],
                                    cwd=ROOT,
                                    stdin=subprocess.DEVNULL,
                                    stdout=log,
                                    stderr=subprocess.STDOUT,
                                    creationflags=HIDDEN,
                                )
                        save_state(
                            gateway=mode,
                            https=bool(stamp),
                            caddy_pid=child.pid,
                            caddy_running=child.poll() is None,
                        )
                    except (
                        OSError,
                        ValueError,
                        ssl.SSLError,
                        subprocess.SubprocessError,
                    ) as error:
                        LOGGER.exception(
                            "SunnyTool LAN hosting requires local inspection"
                        )
                        save_state(https=bool(stamp), error=type(error).__name__)
                    time.sleep(10)
            finally:
                if server is not None:
                    server.shutdown()
                if child and child.poll() is None:
                    child.terminate()
                    child.wait(timeout=20)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError):
        LOGGER.exception(
            "SunnyTool LAN hosting could not start; existing services preserved"
        )
