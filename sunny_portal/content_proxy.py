from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
import re
import time
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

WEB_ORIGIN = "https://barotool.indevs.in"
CONTENT_HOST = (os.environ.get("SUNNY_CONTENT_CONNECT_HOST", "127.0.0.1"), 8781)
if CONTENT_HOST[0] not in {"127.0.0.1", "host.docker.internal"}:
    raise ValueError("Content upstream must be localhost or the Docker Desktop host.")
CLIENT_BODY_TIMEOUT = 600
CLIENT_BODY_IDLE_TIMEOUT = 30
CONTENT_ASSETS = frozenset(
    {
        "/content_studio.js",
        "/content_tts.js",
        "/ui/content_studio.js",
        "/ui/content_tts.js",
        "/sunny_gems_logo.png",
        "/ui/sunny_gems_logo.png",
        "/favicon.ico",
        "/ui/studio_brand_shine.js",
        "/ui/studio_brand_shine.css",
        "/ui/studio_cursor.js",
        "/ui/studio_cursor.css",
        "/ui/content_cursor.json",
        "/ui/editor_cursor.json",
        "/ui/studio_product_scope.js",
        "/ui/studio_product_scope.css",
    }
)
CONTENT_READS = frozenset(
    {
        "/api/state",
        "/api/content/tts/status",
        "/api/content/tts/catalog",
        "/api/content/tts/voices",
        "/api/content/tts/tasks",
    }
)
CONTENT_WRITES = frozenset(
    {
        "/api/content/submit-single",
        "/api/content/update-script",
        "/api/content/attach-audio",
        "/api/content/submit-batch",
        "/api/content/run-daily-scan",
        "/api/content/check-tiktok-draft",
        "/api/content/tts/check-script",
        "/api/content/tts/quote",
        "/api/content/tts/create",
        "/api/content/tts/connect",
        "/api/editor/product-scope/intent",
        "/api/upload-file",
    }
)
CONTENT_STATE_KEYS = frozenset(
    {
        "ok",
        "project_root",
        "production_date",
        "available_dates",
        "contents",
        "all_contents_count",
        "skus",
        "taxonomy",
        "daily_scan",
        "tiktok_policy_reference",
    }
)


def content_route(method: str, path: str) -> bool:
    if method == "POST":
        return path in CONTENT_WRITES
    return method == "GET" and (
        path in {"/", "/content", "/index.html"}
        or path in CONTENT_ASSETS
        or path in CONTENT_READS
        or re.fullmatch(
            r"/api/content/tts/(?:(?:tasks|audio)/[a-f0-9]{32}|preview/[a-f0-9]{64})",
            path,
        )
        is not None
    )


def send_error(handler, status: int, message: str) -> None:
    body = json.dumps({"ok": False, "error": message}, ensure_ascii=False).encode()
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header(
        "Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'"
    )
    handler.end_headers()
    handler.wfile.write(body)


def digest(value: str) -> str:
    encoded = base64.b64encode(hashlib.sha256(value.encode()).digest()).decode()
    return f"'sha256-{encoded}'"


class InlineSources(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.active = ""
        self.parts = []
        self.scripts = set()
        self.styles = set()
        self.attributes = {digest(f"margin-top:{value}px") for value in (6, 8, 10, 12)}

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "style" in attributes:
            self.attributes.add(digest(attributes["style"]))
        if tag in {"script", "style"} and "src" not in attributes:
            self.active = tag
            self.parts = []

    def handle_data(self, data):
        if self.active:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == self.active:
            target = self.scripts if tag == "script" else self.styles
            target.add(digest("".join(self.parts)))
            self.active = ""


def content_policy(html: str) -> str:
    sources = InlineSources()
    sources.feed(html)
    return (
        "default-src 'none'; script-src 'self' "
        + " ".join(sorted(sources.scripts))
        + "; script-src-attr 'none'; style-src 'self' "
        + " ".join(sorted(sources.styles))
        + "; style-src-attr 'unsafe-hashes' "
        + " ".join(sorted(sources.attributes))
        + "; img-src 'self' data: blob:; font-src 'self' data:; media-src 'self' blob:; "
        "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; "
        "form-action 'self'; object-src 'none'"
    )


def public_json(path: str, payload: dict) -> dict:
    if path == "/api/state":
        raw_scope = payload.get("product_scope")
        scope = raw_scope if isinstance(raw_scope, dict) else {}
        raw_inventory = scope.get("inventory")
        inventory = raw_inventory if isinstance(raw_inventory, dict) else {}
        raw_intents = scope.get("intents")
        intents = raw_intents if isinstance(raw_intents, dict) else {}
        raw_items = inventory.get("items")
        items_list = raw_items if isinstance(raw_items, list) else []
        payload = {
            key: value for key, value in payload.items() if key in CONTENT_STATE_KEYS
        }
        payload["product_scope"] = {
            "intents": intents,
            "inventory": {
                "items": [
                    {
                        "sha256": item.get("sha256", ""),
                        "file_name": item.get("file_name", ""),
                        "catalog_sku_ids": item.get("catalog_sku_ids", []),
                    }
                    for item in items_list
                    if isinstance(item, dict)
                ]
            },
        }
        payload.update(
            role="content",
            local_url=WEB_ORIGIN + "/content",
            lan_url=WEB_ORIGIN + "/content",
            client_on_server=False,
        )
    if path == "/api/content/tts/status":
        payload["can_manage_key"] = False
    return payload


class ClientBodyTimeout(TimeoutError):
    pass


def read_body(handler, length: int):
    deadline = time.monotonic() + CLIENT_BODY_TIMEOUT
    original_timeout = handler.connection.gettimeout()
    try:
        while length:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ClientBodyTimeout("Content upload deadline exceeded")
            handler.connection.settimeout(min(CLIENT_BODY_IDLE_TIMEOUT, remaining))
            try:
                chunk = handler.rfile.read1(min(1024**2, length))
            except TimeoutError as error:
                raise ClientBodyTimeout("Content upload stalled") from error
            if not chunk:
                raise OSError("Incomplete Content upload")
            length -= len(chunk)
            yield chunk
    finally:
        handler.connection.settimeout(original_timeout)


def proxy_content(handler) -> None:
    path = urlsplit(handler.path).path
    upstream_path = "/content" if path in {"/", "/index.html"} else handler.path
    headers = {
        "Host": f"127.0.0.1:{CONTENT_HOST[1]}",
        "Accept-Encoding": "identity",
    }
    length = 0
    if handler.command == "POST":
        if handler.headers.get_all("Origin", []) != [WEB_ORIGIN] or handler.headers.get(
            "Sec-Fetch-Site"
        ) not in (None, "same-origin"):
            send_error(
                handler, 403, "Mở Content từ đúng trang SunnyTool để gửi thay đổi."
            )
            return
        lengths = handler.headers.get_all("Content-Length", [])
        if (
            len(lengths) != 1
            or not lengths[0].isdigit()
            or handler.headers.get_all("Transfer-Encoding")
        ):
            send_error(handler, 400, "Yêu cầu cần độ dài dữ liệu rõ ràng.")
            return
        length = int(lengths[0])
        media_type = handler.headers.get("Content-Type", "application/octet-stream")
        if path == "/api/upload-file":
            filename = handler.headers.get("X-File-Name", "")
            decoded = unquote(filename)
            extension = decoded.rsplit(".", 1)[-1].lower()
            if (
                not decoded
                or any(char in decoded for char in "/\\:\x00\r\n")
                or extension
                not in {
                    "wav",
                    "mp3",
                    "m4a",
                    "aac",
                    "flac",
                    "ogg",
                    "mp4",
                    "mov",
                    "mkv",
                    "webm",
                }
                or not 0 < length <= 2 * 1024**3
            ):
                send_error(handler, 400, "Chọn tệp audio hợp lệ, tối đa 2 GB.")
                return
            headers["X-File-Name"] = filename
        elif (
            media_type.split(";", 1)[0] != "application/json"
            or not 0 < length <= 2 * 1024**2
        ):
            send_error(handler, 400, "Yêu cầu Content cần JSON hợp lệ, tối đa 2 MB.")
            return
        headers.update(
            {
                "Content-Type": media_type,
                "Content-Length": str(length),
                "Origin": "http://" + headers["Host"],
                "Sec-Fetch-Site": "same-origin",
            }
        )
    connection = http.client.HTTPConnection(*CONTENT_HOST, timeout=300)
    body_chunks = read_body(handler, length)
    started = False
    try:
        chunks = body_chunks
        if path == "/api/content/tts/connect":
            try:
                refresh = json.loads(b"".join(body_chunks))
            except ValueError:
                send_error(handler, 400, "Yêu cầu làm mới kết nối cần JSON hợp lệ.")
                return
            if refresh != {"api_key": ""}:
                send_error(
                    handler,
                    403,
                    "Chỉ quản lý khóa Vibi tại localhost trên máy Content.",
                )
                return
            refresh_body = b'{"api_key":""}'
            headers["Content-Length"] = str(len(refresh_body))
            chunks = (refresh_body,)
        connection.putrequest(
            handler.command, upstream_path, skip_host=True, skip_accept_encoding=True
        )
        for name, value in headers.items():
            connection.putheader(name, value)
        connection.endheaders()
        for chunk in chunks:
            connection.send(chunk)
        response = connection.getresponse()
        media_type = response.getheader("Content-Type", "application/octet-stream")
        transformed = None
        policy = "default-src 'none'; frame-ancestors 'none'"
        if 300 <= response.status < 400:
            raise OSError("Unexpected Content redirect")
        if media_type.startswith(("application/json", "text/html")):
            transformed = response.read(32 * 1024**2 + 1)
            if len(transformed) > 32 * 1024**2:
                raise OSError("Content response exceeds limit")
            if (
                response.status == 200
                and media_type.startswith("application/json")
                and path in {"/api/state", "/api/content/tts/status"}
            ):
                transformed = json.dumps(
                    public_json(path, json.loads(transformed)), ensure_ascii=False
                ).encode()
            if media_type.startswith("text/html"):
                html = (
                    transformed.decode("utf-8")
                    .replace("\r\n", "\n")
                    .replace("\r", "\n")
                    .replace('<script src="/ui/studio_runtime.js"></script>', "")
                )
                if response.status == 200 and path in {"/", "/content", "/index.html"}:
                    html = html.replace(
                        "</head>",
                        '<link rel="stylesheet" href="/sunnytool/studio_neko.css"><script src="/sunnytool/neko.js" defer></script><script src="/sunnytool/studio_neko.js" defer></script>'
                        + "</head>",
                        1,
                    )
                transformed = html.encode()
                policy = content_policy(html)
        handler.send_response(response.status)
        handler.send_header("Content-Type", media_type)
        size = (
            str(len(transformed))
            if transformed is not None
            else response.getheader("Content-Length")
        )
        if size:
            handler.send_header("Content-Length", size)
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("Content-Security-Policy", policy)
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.send_header("Referrer-Policy", "same-origin")
        handler.end_headers()
        started = True
        if transformed is not None:
            handler.wfile.write(transformed)
        else:
            while chunk := response.read(64 * 1024):
                handler.wfile.write(chunk)
    except ClientBodyTimeout:
        handler.close_connection = True
        if not started:
            send_error(handler, 408, "Gửi dữ liệu quá lâu. Chọn lại tệp rồi thử lại.")
    except (OSError, ValueError, http.client.HTTPException):
        if not started:
            send_error(
                handler,
                502,
                "Máy Content đang tạm mất kết nối. Nội dung trên trình duyệt vẫn được giữ lại; kiểm tra máy host rồi thử lại.",
            )
    finally:
        connection.close()
        body_chunks.close()
