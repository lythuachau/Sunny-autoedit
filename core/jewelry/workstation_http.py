from __future__ import annotations

import json
import os
import secrets
import shutil
import ssl
import threading
import time
from datetime import UTC, datetime, timedelta
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address, ip_network
from urllib.parse import urlsplit
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from sunny_workstation.common import atomic_json, digest, protect

NETWORKS = [ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]


def _parse_content_length(headers) -> int:
    lengths = headers.get_all("Content-Length", [])
    if len(lengths) > 1:
        raise ValueError("Tiêu đề Content-Length không hợp lệ.")
    raw = str(lengths[0] if lengths else "0").strip()
    try:
        size = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("Giá trị Content-Length không hợp lệ.") from exc
    if size < 0:
        raise ValueError("Giá trị Content-Length không được âm.")
    return size


def ensure_certificate(hub):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key_path, password_path = hub.root / "server-key.pem", hub.root / "server-key.dpapi"
    if not hub.cert_path.exists():
        if key_path.exists() or password_path.exists():
            raise ValueError(
                "Chứng chỉ máy chủ thiếu tệp. Khôi phục bộ chứng chỉ đã ghép đôi trước khi chạy lại."
            )
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name(
            [x509.NameAttribute(NameOID.COMMON_NAME, "Sunny Gems Workstation Hub")]
        )
        now = datetime.now(UTC)
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=1095))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .sign(key, hashes.SHA256())
        )
        password = secrets.token_urlsafe(40)
        password_path.write_text(protect(password), encoding="ascii")
        key_path.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.BestAvailableEncryption(password.encode()),
            )
        )
        hub.cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(
        hub.cert_path,
        key_path,
        password=protect(password_path.read_text(encoding="ascii"), decrypt=True),
    )
    return context


def start_transport(hub):
    if hub.studio.mode != "both":
        raise ValueError("Kênh máy trạm LAN chỉ dùng trong chế độ cũ; Editor local dùng Sunny Launcher trên PC này.")
    with hub.lock:
        if hub.server is not None:
            return
        try:
            context = ensure_certificate(hub)
            attempts = {}

            class Handler(BaseHTTPRequestHandler):
                def log_message(self, *_args):
                    return

                def send_json(self, code, data):
                    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(body)

                def peer(self):
                    peer = ip_address(self.client_address[0])
                    if not (
                        peer.is_loopback or any(peer in n for n in NETWORKS)
                    ) or self.headers.get("Origin"):
                        raise PermissionError(
                            "Kênh máy trạm chỉ nhận ứng dụng đã ghép đôi trong LAN."
                        )

                def device(self, *, pending=False):
                    self.peer()
                    raw = self.headers.get("Authorization", "")
                    if not raw.startswith("Bearer "):
                        raise PermissionError("Cần khóa máy trạm.")
                    return hub.authenticate(raw[7:], pending=pending)

                def do_GET(self):
                    try:
                        device = self.device()
                        if not self.path.startswith("/v1/files/"):
                            raise ValueError("Đường dẫn máy trạm chưa hợp lệ.")
                        path = hub.file_for_task(device, self.path.rsplit("/", 1)[-1])
                        with path.open("rb") as stream:
                            self.send_response(200)
                            self.send_header("Content-Length", str(path.stat().st_size))
                            self.send_header("Content-Type", "application/zip")
                            self.end_headers()
                            shutil.copyfileobj(stream, self.wfile, 1024**2)
                    except PermissionError as exc:
                        self.send_json(403, {"ok": False, "error": str(exc)})
                    except (OSError, ValueError, KeyError) as exc:
                        self.send_json(400, {"ok": False, "error": str(exc)})

                def do_POST(self):
                    try:
                        self.peer()
                        self.connection.settimeout(180)
                        size = _parse_content_length(self.headers)
                        if self.headers.get("Transfer-Encoding"):
                            raise ValueError("Cần Content-Length cố định.")
                        if self.path.startswith("/v1/uploads/"):
                            device = self.device()
                            task_id = self.path.rsplit("/", 1)[-1]
                            hub.task_for_device(device, task_id, "send_draft")
                            if (
                                not 0 < size <= 8 * 1024**3
                                or self.headers.get("Content-Type") != "application/zip"
                            ):
                                raise ValueError("Gói draft tối đa 8 GB.")
                            if (
                                shutil.disk_usage(hub.studio.upload_staging).free
                                < size * 2 + 512 * 1024**2
                            ):
                                raise ValueError(
                                    "Máy chủ cần thêm dung lượng để kiểm tra gói draft."
                                )
                            upload_id = uuid4().hex
                            folder = hub.studio.upload_staging / upload_id
                            folder.mkdir()
                            target = folder / "handoff.zip"
                            try:
                                with target.open("xb") as out:
                                    remaining = size
                                    while remaining:
                                        chunk = self.rfile.read(min(1024**2, remaining))
                                        if not chunk:
                                            raise ValueError(
                                                "Gói tải lên bị gián đoạn; NAS giữ nguyên."
                                            )
                                        out.write(chunk)
                                        remaining -= len(chunk)
                                result = hub.preview_upload(device, task_id, upload_id)
                            except Exception:
                                target.unlink(missing_ok=True)
                                raise
                            self.send_json(200, result)
                            return
                        if (
                            not 0 < size <= 128000
                            or self.headers.get("Content-Type", "").split(";")[0]
                            != "application/json"
                        ):
                            raise ValueError("Yêu cầu JSON chưa hợp lệ.")
                        data = json.loads(self.rfile.read(size))
                        if not isinstance(data, dict):
                            raise TypeError("Yêu cầu cần một đối tượng JSON.")
                        if self.path == "/v1/enroll":
                            now = time.monotonic()
                            peer = self.client_address[0]
                            with hub.lock:
                                recent = [
                                    stamp
                                    for stamp in attempts.get(peer, [])
                                    if now - stamp < 60
                                ]
                                if len(recent) >= 10:
                                    raise ValueError(
                                        "Chờ một phút trước khi thử lại mã ghép đôi."
                                    )
                                attempts[peer] = recent + [now]
                            result = hub.enroll(data)
                        elif self.path == "/v1/poll":
                            result = hub.poll(self.device(pending=True), data)
                        elif self.path == "/v1/report":
                            result = hub.report(self.device(), data)
                        else:
                            raise ValueError("Thao tác máy trạm chưa được hỗ trợ.")
                        self.send_json(200, result)
                    except PermissionError as exc:
                        self.send_json(403, {"ok": False, "error": str(exc)})
                    except Exception as exc:  # noqa: BLE001
                        self.send_json(400, {"ok": False, "error": str(exc)})

            server = ThreadingHTTPServer(
                ("0.0.0.0", int(os.environ.get("SUNNY_WORKSTATION_PORT", "8783"))),
                Handler,
            )
            server.daemon_threads = True
            server.socket = context.wrap_socket(server.socket, server_side=True)
            hub.server = server
            hub.server_error = ""
            threading.Thread(target=server.serve_forever, daemon=True).start()
        except Exception as exc:  # noqa: BLE001
            hub.server_error = "Kênh HTTPS máy trạm chưa khởi động: " + str(exc)


def installer_bundle(hub, sid, pairing, hostname):
    from scripts.package_release import package_workstation

    start_transport(hub)
    if hub.server is None:
        raise ValueError(hub.server_error)
    folder = hub.root / "installers" / pairing["pairing_id"]
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / "sunny-workstation.zip"
    package_workstation(hub.studio.workspace, archive)
    configuration = {
        "server_url": f"https://{hostname}:{hub.server.server_port}",
        "server_certificate": hub.cert_path.read_text(encoding="ascii"),
        "pairing_code": pairing["pairing_code"],
        "package_sha256": digest(archive),
    }
    bundle = folder / "SunnyGems-Setup.zip"
    with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as output:
        output.write(archive, "sunny-workstation.zip")
        for name in ("Install-Sunny.ps1", "Install-Sunny.cmd"):
            output.write(hub.studio.workspace / "scripts" / "workstation" / name, name)
        output.writestr(
            "connection.json", json.dumps(configuration, ensure_ascii=False)
        )
    atomic_json(
        folder / "owner.json", {"session_id": sid, "expires": time.time() + 600}
    )
    return "/api/editor/workstation/installer/" + pairing["pairing_id"]


def handle_browser(studio, handler, *, post=False):
    from .web_studio import _lan_ip
    from .workstation_hub import workstation_hub

    path = urlsplit(handler.path).path
    if not path.startswith("/api/editor/workstation/"):
        return False
    handler._check_editor_origin(navigation=not post)
    hub = workstation_hub(studio)
    cookies = SimpleCookie()
    cookies.load(handler.headers.get("Cookie", ""))
    sid, cookie = hub.session(
        cookies["sunny_workstation"].value if "sunny_workstation" in cookies else ""
    )
    handler.workstation_cookie = (
        f"sunny_workstation={cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age=7776000"
        if cookie
        else ""
    )
    admin = ip_address(handler.client_address[0]).is_loopback
    action = path.removeprefix("/api/editor/workstation/")
    if not post:
        if action == "status":
            start_transport(hub)
            handler._send_json(200, hub.status(sid, admin=admin))
        elif action.startswith("installer/"):
            name = action.split("/")[-1]
            if len(name) != 32 or any(c not in "0123456789abcdef" for c in name):
                raise ValueError("Mã bộ cài chưa hợp lệ.")
            folder = hub.root / "installers" / name
            owner = json.loads((folder / "owner.json").read_text(encoding="utf-8"))
            if owner["session_id"] != sid or owner["expires"] < time.time():
                raise ValueError("Bộ cài ghép đôi hết hạn; tạo lại trong Editor.")
            handler._send_download(
                folder / "SunnyGems-Setup.zip", name="SunnyGems-Setup.zip"
            )
        else:
            raise ValueError("Chưa có đường dẫn máy trạm này.")
        return True
    size = _parse_content_length(handler.headers)
    if (
        not 0 < size <= 65536
        or handler.headers.get("Transfer-Encoding")
        or handler.headers.get("Content-Type", "").split(";")[0] != "application/json"
    ):
        raise ValueError("Yêu cầu máy trạm cần JSON tối đa 64 KB.")
    data = json.loads(handler.rfile.read(size))
    if not isinstance(data, dict):
        raise TypeError("Yêu cầu chưa hợp lệ.")
    if action == "pair":
        result = hub.start_pairing(sid)
        local = handler.connection.getsockname()[0]
        hostname = _lan_ip() if ip_address(local).is_loopback else local
        result["download_url"] = installer_bundle(hub, sid, result, hostname)
    elif action == "approve":
        result = hub.approve(sid, str(data.get("pairing_id", "")))
    elif action == "revoke":
        result = hub.revoke(sid, str(data.get("device_id", "")), admin=admin)
    elif action == "action":
        result = hub.queue(sid, data)
    elif action == "apply-handoff":
        result = hub.apply_handoff(
            sid, str(data.get("task_id", "")), str(data.get("confirmation_key", ""))
        )
    elif action == "preview-handoff":
        result = hub.refresh_preview(sid, str(data.get("task_id", "")))
    elif action == "check-release":
        result = {"ok": True, "release": hub.releases.check()}
    elif action == "repository":
        if not admin:
            raise PermissionError(
                "Cấu hình nguồn phát hành tại localhost trên máy chủ."
            )
        result = {
            "ok": True,
            "release": hub.releases.configure(str(data.get("repository", ""))),
        }
    elif action in {"server-prepare", "server-apply"}:
        if not admin:
            raise PermissionError("Chỉ chuyển phiên bản máy chủ từ localhost.")
        result = (
            hub.updates.prepare() if action == "server-prepare" else hub.updates.apply()
        )
    else:
        raise ValueError("Thao tác máy trạm chưa được hỗ trợ.")
    handler._send_json(200, result)
    return True
