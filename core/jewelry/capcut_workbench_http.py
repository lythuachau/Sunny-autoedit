# -*- coding: utf-8 -*-
"""HTTP router for CapCut Direct Workbench v5.0 (/api/editor/workbench/*)."""
from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit

from .capcut_workbench import CapCutWorkbenchService, WorkbenchError
from .source_previews import stream_preview_file
from .timeline_http import authorize, respond

PREFIX = "/api/editor/workbench/"
MAX_WORKBENCH_BODY = 4 * 1024 * 1024  # 4 MB JSON draft payload limit


def _get_service(studio) -> CapCutWorkbenchService:
    svc = getattr(studio, "capcut_workbench", None)
    if svc is None:
        svc = CapCutWorkbenchService(studio)
        studio.capcut_workbench = svc
    return svc


def handle_capcut_workbench(studio, handler, *, post: bool = False) -> bool:
    parsed = urlsplit(handler.path)
    if not parsed.path.startswith(PREFIX):
        return False
    try:
        authorize(studio, handler)
        if studio.mode != "editor-local":
            raise WorkbenchError(
                "WORKBENCH_LOCAL_ONLY",
                "Timeline Canvas trực tiếp chỉ hoạt động trên Editor Local của PC này.",
                403,
            )
        svc = _get_service(studio)
        action = parsed.path.removeprefix(PREFIX).strip("/")
        query = parse_qs(parsed.query, keep_blank_values=True)

        if not post:
            if action == "drafts":
                project_root = query.get("project_root", [studio.default_project_root])[0] or studio.default_project_root
                day_str = query.get("date", [""])[0] or query.get("production_date", [""])[0]
                full_flag = query.get("full", ["0"])[0] in {"1", "true", "yes"}
                respond(handler, 200, svc.list_drafts(project_root=project_root, day_str=day_str, full=full_flag))
                return True
            if action == "draft":
                draft_key = query.get("draft_key", [""])[0]
                if not draft_key:
                    raise WorkbenchError("DRAFT_QUERY", "Thiếu draft_key để nạp bản dựng.", 400)
                project_root = query.get("project_root", [studio.default_project_root])[0] or studio.default_project_root
                day_str = query.get("date", [""])[0] or query.get("production_date", [""])[0]
                respond(handler, 200, svc.get_draft(draft_key=draft_key, project_root=project_root, day_str=day_str))
                return True
            if action == "catalog":
                kind = query.get("kind", ["transitions"])[0]
                q_str = query.get("q", [""])[0] or query.get("query", [""])[0]
                raw_limit = (query.get("limit", ["120"])[0] or "120").strip()
                try:
                    limit = int(raw_limit)
                except ValueError as exc:
                    raise WorkbenchError(
                        "INVALID_LIMIT",
                        f"Tham số limit không hợp lệ: {raw_limit}",
                        400,
                    ) from exc
                if limit <= 0:
                    raise WorkbenchError(
                        "INVALID_LIMIT",
                        "Tham số limit phải lớn hơn 0.",
                        400,
                    )
                if kind == "transitions":
                    respond(handler, 200, svc.list_transition_catalog(query=q_str, limit=limit))
                    return True
                if kind in {"audio", "sfx"}:
                    respond(handler, 200, svc.list_audio_catalog(query=q_str, limit=limit))
                    return True
                if kind in {"text_effects", "effects", "stickers"}:
                    respond(handler, 200, svc.list_workbench_catalog(kind=kind, query=q_str, limit=limit))
                    return True
                raise WorkbenchError("CATALOG_KIND", f"Chưa hỗ trợ danh mục workbench: {kind}", 400)
            if action == "media":
                draft_key = query.get("draft_key", [""])[0]
                material_id = query.get("material_id", [""])[0]
                use_proxy = query.get("proxy", ["0"])[0] in {"1", "true", "yes"}
                if not draft_key or not material_id:
                    raise WorkbenchError("MEDIA_QUERY", "Thiếu draft_key hoặc material_id.", 400)
                media_path, content_type = svc.resolve_media_file(draft_key, material_id, use_proxy=use_proxy)
                with media_path.open("rb") as stream:
                    try:
                        stream_preview_file(
                            handler,
                            stream,
                            content_type=content_type,
                            cache_control="private, max-age=3600",
                        )
                    except OSError:
                        handler.close_connection = True
                return True
            raise WorkbenchError("WORKBENCH_NOT_FOUND", "Không có tài nguyên workbench này.", 404)

        # POST actions
        lengths = handler.headers.get_all("Content-Length", [])
        if (
            len(lengths) != 1
            or not lengths[0].isdigit()
            or not 0 < int(lengths[0]) <= MAX_WORKBENCH_BODY
            or handler.headers.get("Transfer-Encoding")
            or handler.headers.get_content_type() != "application/json"
        ):
            handler.close_connection = True
            raise WorkbenchError("WORKBENCH_BODY", "Yêu cầu JSON workbench không hợp lệ hoặc quá lớn.", 400)
        handler.connection.settimeout(20)
        raw = handler.rfile.read(int(lengths[0])).decode("utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise WorkbenchError("WORKBENCH_JSON", "Payload workbench phải là JSON object.", 400)

        if action == "save":
            draft_key = str(data.get("draft_key") or "").strip()
            wb_draft = data.get("draft")
            if not draft_key or not isinstance(wb_draft, dict):
                raise WorkbenchError("WORKBENCH_SAVE", "Thiếu draft_key hoặc dữ liệu draft.", 400)
            result = svc.save_draft(
                draft_key,
                wb_draft,
                reason=str(data.get("reason") or "Workbench save")[:200],
            )
            respond(handler, 200, result)
            return True

        if action == "action":
            result = svc.run_action(data)
            respond(handler, 200, result)
            return True

        if action == "open-external":
            result = svc.open_external_draft(str(data.get("path") or ""))
            respond(handler, 200, result)
            return True

        if action == "pick-external":
            result = svc.pick_external_draft_folder()
            respond(handler, 200, result)
            return True

        if action == "unpin-external":
            result = svc.unpin_external_draft(str(data.get("draft_key") or ""))
            respond(handler, 200, result)
            return True

        raise WorkbenchError("WORKBENCH_NOT_FOUND", "Thao tác workbench chưa được hỗ trợ.", 404)
    except WorkbenchError as exc:
        respond(handler, exc.status, {"ok": False, "code": exc.code, "error": str(exc)})
    except (UnicodeDecodeError, json.JSONDecodeError):
        respond(handler, 400, {"ok": False, "code": "WORKBENCH_JSON", "error": "JSON gửi lên không hợp lệ."})
    except FileNotFoundError:
        respond(handler, 404, {"ok": False, "code": "WORKBENCH_MISSING", "error": "Không tìm thấy tệp hoặc bản dựng."})
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        respond(handler, 409, {"ok": False, "code": "WORKBENCH_ERROR", "error": str(exc)})
    return True

