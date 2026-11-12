from __future__ import annotations

import hmac
import ipaddress
import json
import secrets
import socket
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import Field

from .project import (
    VIDEO_TYPES,
    VOICE_TYPES,
    BrollSubmission,
    ContentSubmission,
    ProjectModel,
    ProjectT,
    safe_name,
)

CHUNK_BYTES = 4 * 1024 * 1024
UPLOAD_TTL_SECONDS = 2 * 60 * 60
MAX_JSON_BYTES = 2 * 1024 * 1024


class UploadRequest(ProjectModel):
    kind: str = Field(pattern=r"^(content|broll)$")
    file_name: str = Field(min_length=1, max_length=180)
    size_bytes: int = Field(gt=0, le=20 * 1024**3, strict=True)
    content: ContentSubmission | None = None
    broll: BrollSubmission | None = None


class IntakePortal:
    def __init__(
        self, project: ProjectT, store: Path, *, allow_lan: bool = False, port: int = 0
    ):
        self.project = project
        self.token = secrets.token_urlsafe(32)
        self.accepting = True
        self.lock = threading.RLock()
        self.uploads: dict[str, dict] = {}
        self.upload_root = (store / "project_t_uploads" / uuid4().hex).resolve()
        self.upload_root.mkdir(parents=True, exist_ok=False)
        self.hosts = {"127.0.0.1", "localhost"}
        self.lan_host = ""
        if allow_lan:
            addresses = {
                info[4][0]
                for info in socket.getaddrinfo(
                    socket.gethostname(), None, socket.AF_INET
                )
            }
            addresses = sorted(
                address
                for address in addresses
                if ipaddress.ip_address(address).is_private
                and not ipaddress.ip_address(address).is_loopback
                and not ipaddress.ip_address(address).is_link_local
            )
            if not addresses:
                raise ValueError(
                    "Chưa tìm thấy địa chỉ LAN riêng; dùng cổng local hoặc kiểm tra mạng nội bộ"
                )
            self.hosts.update(addresses)
            self.lan_host = addresses[0]
        portal = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def _reply(self, status, payload, *, html=False):
                body = (
                    payload
                    if html
                    else json.dumps(payload, ensure_ascii=False).encode("utf-8")
                )
                self.send_response(status)
                self.send_header(
                    "Content-Type",
                    "text/html; charset=utf-8"
                    if html
                    else "application/json; charset=utf-8",
                )
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
                )
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def _trusted(self, *, authenticate=True):
                if not portal.accepting:
                    self._reply(
                        503,
                        {
                            "error": "Cổng tiếp nhận đang đóng; liên hệ editor để lấy link mới"
                        },
                    )
                    return False
                try:
                    parsed = urlsplit("http://" + self.headers.get("Host", ""))
                    valid = (
                        parsed.hostname in portal.hosts
                        and parsed.port == portal.server.server_port
                    )
                except ValueError:
                    valid = False
                if not valid:
                    self._reply(403, {"error": "Host không khớp cổng tiếp nhận"})
                    return False
                origin = self.headers.get("Origin")
                if origin and origin != "http://" + self.headers.get("Host", ""):
                    self._reply(403, {"error": "Nguồn yêu cầu không khớp"})
                    return False
                if authenticate and not hmac.compare_digest(
                    self.headers.get("Authorization", ""), "Bearer " + portal.token
                ):
                    self._reply(
                        401,
                        {
                            "error": "Mở bằng link tiếp nhận do editor chia sẻ; link hết hạn khi đóng cổng"
                        },
                    )
                    return False
                return True

            def _body(self, limit):
                if self.headers.get("Transfer-Encoding"):
                    raise ValueError("Cần Content-Length rõ ràng")
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= limit:
                    raise ValueError("Kích thước gói gửi chưa hợp lệ")
                self.connection.settimeout(90)
                data = self.rfile.read(length)
                if len(data) != length:
                    raise ValueError("Gói tải chưa đầy đủ; không chốt hồ sơ")
                return data

            def do_GET(self):
                if not self._trusted(authenticate=self.path != "/"):
                    return
                try:
                    if self.path == "/":
                        page = (
                            Path(__file__).resolve().parents[2]
                            / "ui"
                            / "assets"
                            / "jewelry_portal.html"
                        )
                        self._reply(200, page.read_bytes(), html=True)
                    elif self.path == "/api/info":
                        self._reply(
                            200,
                            {
                                "name": "Project T",
                                "skus": [
                                    {"sku_id": item["sku_id"], "name": item["name"]}
                                    for item in portal.project.skus()
                                ],
                                "chunk_bytes": CHUNK_BYTES,
                            },
                        )
                    else:
                        self._reply(404, {"error": "Không có trang này"})
                except (OSError, ValueError):
                    self._reply(
                        400, {"error": "Kiểm tra lại thư mục Project T trên máy editor"}
                    )

            def do_POST(self):
                if not self._trusted():
                    return
                try:
                    data = json.loads(self._body(MAX_JSON_BYTES))
                    if self.path == "/api/uploads":
                        result = portal.begin(UploadRequest.model_validate(data))
                    elif self.path == "/api/complete":
                        result = portal.complete(str(data.get("upload_id", "")))
                    elif self.path == "/api/cancel":
                        result = portal.cancel(str(data.get("upload_id", "")))
                    else:
                        self._reply(404, {"error": "Không có thao tác này"})
                        return
                    self._reply(200, result)
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    subprocess.SubprocessError,
                ) as error:
                    from .jobs import JewelryJobs

                    self._reply(400, {"error": JewelryJobs._safe_error(error)})

            def do_PUT(self):
                if not self._trusted():
                    return
                try:
                    parts = self.path.split("/")
                    if len(parts) != 5 or parts[1:3] != ["api", "uploads"]:
                        raise ValueError("Đường dẫn tải lên chưa hợp lệ")
                    result = portal.chunk(
                        parts[3], int(parts[4]), self._body(CHUNK_BYTES)
                    )
                    self._reply(200, result)
                except (OSError, ValueError, KeyError, TypeError) as error:
                    from .jobs import JewelryJobs

                    self._reply(400, {"error": JewelryJobs._safe_error(error)})

        self.server = ThreadingHTTPServer(
            ("0.0.0.0" if allow_lan else "127.0.0.1", port), Handler
        )
        self.server.daemon_threads = True
        self.origin = f"http://127.0.0.1:{self.server.server_port}"
        self.share_origin = (
            f"http://{self.lan_host}:{self.server.server_port}"
            if allow_lan
            else self.origin
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self) -> dict:
        self.thread.start()
        return {
            "origin": self.origin,
            "share_origin": self.share_origin,
            "lan": bool(self.lan_host),
            "export_automatic": False,
        }

    def link(self, *, local=False) -> str:
        return f"{self.origin if local else self.share_origin}/#token={self.token}"

    def begin(self, request: UploadRequest) -> dict:
        if not self.accepting:
            raise ValueError("Cổng tiếp nhận đang đóng")
        self.expire_uploads()
        safe_name(request.file_name)
        extension = Path(request.file_name).suffix.casefold()
        if request.kind == "content" and (
            request.content is None
            or request.broll is not None
            or extension not in VOICE_TYPES
        ):
            raise ValueError(
                "Audio cần đi cùng kịch bản; chọn đúng định dạng audio/video có lời"
            )
        if request.kind == "broll":
            if (
                request.broll is None
                or request.content is not None
                or extension not in VIDEO_TYPES
                or not request.broll.metadata_confirmed
            ):
                raise ValueError(
                    "B-roll cần nhãn SKU/thuộc tính đã được người quay xác nhận"
                )
            self.project.sku(request.broll.sku_id)
        with self.lock:
            pending = [item for item in self.uploads.values() if item["result"] is None]
            if (
                len(pending) >= 16
                or sum(item["request"].size_bytes for item in pending)
                + request.size_bytes
                > 64 * 1024**3
            ):
                raise ValueError(
                    "Cổng đang có nhiều lượt tải; hoàn tất hoặc hủy lượt cũ trước"
                )
            identity = uuid4().hex
            folder = self.upload_root / identity
            folder.mkdir()
            target = folder / request.file_name
            target.touch(exist_ok=False)
            self.uploads[identity] = {
                "request": request,
                "path": target,
                "offset": 0,
                "time": monotonic(),
                "lock": threading.Lock(),
                "result": None,
            }
            return {"upload_id": identity, "chunk_bytes": CHUNK_BYTES}

    def _upload(self, identity):
        with self.lock:
            if identity not in self.uploads:
                raise ValueError("Lượt tải không tồn tại hoặc cổng đã được mở lại")
            return self.uploads[identity]

    def chunk(self, identity: str, offset: int, data: bytes) -> dict:
        if not self.accepting:
            raise ValueError("Cổng tiếp nhận đang đóng")
        item = self._upload(identity)
        with item["lock"]:
            if (
                item["result"]
                or offset != item["offset"]
                or not data
                or len(data) > CHUNK_BYTES
                or offset + len(data) > item["request"].size_bytes
            ):
                raise ValueError("Mốc/kích thước tải không khớp; không ghép đè dữ liệu")
            with item["path"].open("ab") as stream:
                stream.write(data)
            item["offset"] += len(data)
            item["time"] = monotonic()
            return {"offset": item["offset"]}

    def complete(self, identity: str) -> dict:
        if not self.accepting:
            raise ValueError("Cổng tiếp nhận đang đóng")
        item = self._upload(identity)
        with item["lock"]:
            if item["result"] is not None:
                return item["result"]
            if (
                item["offset"] != item["request"].size_bytes
                or item["path"].stat().st_size != item["offset"]
            ):
                raise ValueError("File chưa tải xong; không đưa vào hàng đợi dựng")
            request = item["request"]
            item["time"] = monotonic()
            result = (
                self.project.submit_content(item["path"], request.content)
                if request.kind == "content"
                else self.project.submit_broll([item["path"]], request.broll)
            )
            item["result"] = {
                key: result[key]
                for key in (
                    "content_id",
                    "audio_name",
                    "production_date",
                    "source_batch_id",
                    "variant_id",
                    "count",
                )
                if key in result
            }
            item["path"].unlink()
            item["path"].parent.rmdir()
            return item["result"]

    def cancel(self, identity: str) -> dict:
        item = self._upload(identity)
        with item["lock"]:
            item["path"].unlink(missing_ok=True)
            if item["path"].parent.is_dir():
                item["path"].parent.rmdir()
            with self.lock:
                self.uploads.pop(identity, None)
        return {"cancelled": True}

    def expire_uploads(self) -> None:
        with self.lock:
            candidates = list(self.uploads.items())
        for identity, item in candidates:
            if monotonic() - item["time"] <= UPLOAD_TTL_SECONDS or not item[
                "lock"
            ].acquire(blocking=False):
                continue
            try:
                with self.lock:
                    if self.uploads.get(identity) is not item:
                        continue
                    self.uploads.pop(identity)
                item["path"].unlink(missing_ok=True)
                if item["path"].parent.is_dir():
                    item["path"].parent.rmdir()
            finally:
                item["lock"].release()

    def revoke(self) -> None:
        self.accepting = False

    def stop(self) -> None:
        self.revoke()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        for identity in list(self.uploads):
            self.cancel(identity)
        self.upload_root.rmdir()
