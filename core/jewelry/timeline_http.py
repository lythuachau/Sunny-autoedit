from __future__ import annotations

import json
import re
from ipaddress import ip_address
from urllib.parse import parse_qs, urlsplit

from .source_previews import stream_preview_file
from .timeline import TimelineError

PREFIX = "/api/editor/timeline/"


def authorize(studio, handler) -> None:
    host = handler.headers.get("Host", "").lower()
    allowed = {f"127.0.0.1:{studio.actual_port}", f"localhost:{studio.actual_port}"}
    if (
        len(handler.headers.get_all("Host", [])) != 1
        or host not in allowed
        or not ip_address(handler.client_address[0]).is_loopback
        or not ip_address(handler.connection.getsockname()[0]).is_loopback
        or len(handler.headers.get_all("Origin", [])) > 1
        or len(handler.headers.get_all("Sec-Fetch-Site", [])) > 1
        or handler.headers.get("Origin", "http://" + host).lower() != "http://" + host
        or handler.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none")
    ):
        raise TimelineError(
            "TIMELINE_ORIGIN", "Mở timeline từ Editor trên PC này.", 403
        )


def respond(handler, status: int, payload: dict) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "private, no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Cross-Origin-Resource-Policy", "same-origin")
    handler.send_header("Referrer-Policy", "no-referrer")
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(body)


def handle_timeline(studio, handler) -> bool:
    parsed = urlsplit(handler.path)
    if not parsed.path.startswith(PREFIX):
        return False
    try:
        authorize(studio, handler)
        if handler.command not in {"GET", "HEAD"}:
            raise TimelineError(
                "TIMELINE_READ_ONLY", "Timeline này chỉ dùng để xem.", 405
            )
        service = getattr(studio, "timelines", None)
        available = (
            studio.mode == "editor-local"
            and service is not None
            and service.device_id
            == getattr(studio, "runtime_identity", {}).get("device_id")
            and service.instance == getattr(studio, "instance", None)
        )
        action = parsed.path.removeprefix(PREFIX)
        if action == "status" and not parsed.query:
            respond(
                handler,
                200,
                {"ok": True, "available": available, "schema": 1 if available else 0},
            )
            return True
        if not available:
            raise TimelineError(
                "TIMELINE_UNAVAILABLE",
                "Bản Editor này chưa bật timeline thử; dữ liệu được giữ nguyên.",
                503,
            )
        parts = action.split("/")
        if (
            len(parts) == 2
            and parts[0] == "jobs"
            and re.fullmatch(r"[a-f0-9]{32}", parts[1])
        ):
            try:
                query = parse_qs(
                    parsed.query,
                    keep_blank_values=True,
                    strict_parsing=True,
                    max_num_fields=1,
                )
            except ValueError as error:
                raise TimelineError(
                    "TIMELINE_QUERY", "Yêu cầu timeline chưa hợp lệ.", 400
                ) from error
            if query and (
                set(query) != {"expected_manifest"}
                or not re.fullmatch(r"[a-f0-9]{64}", query["expected_manifest"][0])
            ):
                raise TimelineError(
                    "TIMELINE_QUERY", "Yêu cầu timeline chưa hợp lệ.", 400
                )
            result = service.capture(
                parts[1], expected_manifest=query.get("expected_manifest", [""])[0]
            )
            result["preview_scope"] = (
                "native timing and registered source media; effects are not rendered"
            )
            respond(handler, 200, result)
        elif (
            len(parts) == 2
            and parts[1] == "status"
            and re.fullmatch(r"[a-f0-9]{32}", parts[0])
            and not parsed.query
        ):
            respond(handler, 200, service.validate_snapshot(parts[0]))
        elif len(parts) == 3 and parts[1] == "media" and not parsed.query:
            if len(handler.headers.get_all("Range", [])) > 1:
                raise TimelineError(
                    "TIMELINE_RANGE", "Chỉ đọc một khoảng media mỗi yêu cầu.", 400
                )
            stream, content_type = service.open_media(parts[0], parts[2])
            with stream:
                try:
                    stream_preview_file(handler, stream, content_type=content_type)
                except OSError:
                    handler.close_connection = True
        else:
            raise TimelineError(
                "TIMELINE_NOT_FOUND", "Không có tài nguyên timeline này.", 404
            )
    except TimelineError as error:
        respond(
            handler,
            error.status,
            {"ok": False, "code": error.code, "error": str(error)},
        )
    except FileNotFoundError:
        respond(
            handler,
            404,
            {
                "ok": False,
                "code": "TIMELINE_NOT_FOUND",
                "error": "Bài hoặc media chưa sẵn sàng; tải lại timeline.",
            },
        )
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        respond(
            handler,
            409,
            {
                "ok": False,
                "code": "TIMELINE_STALE",
                "error": "Dữ liệu bài hoặc quyền nguồn đã thay đổi; tải lại timeline.",
            },
        )
    return True
