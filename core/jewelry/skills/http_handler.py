"""HTTP router for Sunny Editor Studio Open Skill Registry (/api/editor/skills*)."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlsplit

from pydantic import ValidationError

from ..ai_providers.redact import redact_object, redact_secrets
from .models import (
    SkillRegisterRequest,
    SkillRunRequest,
    SkillToggleRequest,
    SkillUnregisterRequest,
)
from .registry import SkillRegistryError


def handle_skills(studio, handler, *, post: bool = False) -> bool:
    path = urlsplit(handler.path).path
    if path != "/api/editor/skills" and not path.startswith("/api/editor/skills/"):
        return False

    try:
        if (
            len(handler.headers.get_all("Host", [])) != 1
            or len(handler.headers.get_all("Origin", [])) > 1
        ):
            raise ValueError("Yêu cầu kỹ năng cần đúng một địa chỉ máy trạm.")
        handler._check_editor_origin(navigation=not post, local_only=True)
    except ValueError:
        handler._send_json(
            403,
            {
                "ok": False,
                "error": "Mở Editor localhost trên PC này để quản lý kỹ năng mở rộng.",
            },
        )
        return True

    registry = studio.skills
    if not post:
        if path != "/api/editor/skills":
            handler._send_json(404, {"ok": False, "error": "Không có thao tác kỹ năng này."})
            return True
        handler._send_json(200, {"ok": True, "skills": registry.list_skills()})
        return True

    try:
        from ..workstation_http import _parse_content_length

        length = _parse_content_length(handler.headers)
        if (
            len(handler.headers.get_all("Content-Length", [])) != 1
            or handler.headers.get("Transfer-Encoding")
            or handler.headers.get_content_type() != "application/json"
            or not 0 < length <= 2 * 1024 * 1024
        ):
            raise ValueError("Yêu cầu kỹ năng cần JSON hợp lệ, tối đa 2 MB.")
        handler.connection.settimeout(35)
        data = json.loads(handler.rfile.read(length).decode("utf-8"))
        action = path.removeprefix("/api/editor/skills").strip("/")

        if action == "register":
            req = SkillRegisterRequest.model_validate(data)
            res = registry.register(req.path, enable=req.enable)
        elif action == "unregister":
            req = SkillUnregisterRequest.model_validate(data)
            res = registry.unregister(req.skill_id)
        elif action == "toggle":
            req = SkillToggleRequest.model_validate(data)
            res = registry.toggle(req.skill_id, req.enabled)
        elif action == "run":
            req = SkillRunRequest.model_validate(data)
            ctx: dict[str, Any] = dict(req.context or {})
            if req.plan is not None:
                ctx["plan"] = dict(req.plan)
            if req.draft is not None:
                ctx["draft"] = dict(req.draft)
            elif (req.draft_key or req.draft_id).strip():
                dk = (req.draft_key or req.draft_id).strip()
                ctx["draft_key"] = dk
                try:
                    from ..capcut_workbench_http import _get_service

                    wb_svc = _get_service(studio)
                    loaded = wb_svc.get_draft(draft_key=dk)
                    if isinstance(loaded, dict) and isinstance(loaded.get("draft"), dict):
                        ctx["draft"] = loaded["draft"]
                except Exception as exc:  # noqa: BLE001
                    if req.hook in {"apply_draft", "workbench_action"}:
                        status = getattr(exc, "status", 404)
                        if not isinstance(status, int) or status < 400:
                            status = 404
                        handler._send_json(
                            status,
                            {
                                "ok": False,
                                "error": redact_secrets(str(exc)) or f"Không tìm thấy bản nháp {dk!r}.",
                            },
                        )
                        return True
                if req.hook in {"apply_draft", "workbench_action"} and "draft" not in ctx:
                    handler._send_json(
                        404,
                        {
                            "ok": False,
                            "error": f"Không tìm thấy bản nháp {dk!r}.",
                        },
                    )
                    return True
            res = registry.run(
                req.skill_id,
                req.hook,
                context=ctx,
                params=req.params,
            )
            res = {**res, "result": dict(res)}
        else:
            handler._send_json(404, {"ok": False, "error": "Chưa hỗ trợ thao tác kỹ năng này."})
            return True

        handler._send_json(200, redact_object(res))
    except SkillRegistryError as exc:
        handler._send_json(exc.status, {"ok": False, "error": redact_secrets(str(exc))})
    except ValidationError:
        handler._send_json(
            400, {"ok": False, "error": "Tham số kỹ năng chưa hợp lệ."}
        )
    except (UnicodeDecodeError, json.JSONDecodeError):
        handler._send_json(
            400, {"ok": False, "error": "Yêu cầu kỹ năng cần JSON hợp lệ."}
        )
    except (ValueError, OSError) as exc:
        handler._send_json(400, {"ok": False, "error": redact_secrets(str(exc))})
    return True
