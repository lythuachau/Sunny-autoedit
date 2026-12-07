from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator

from .ai_connections import AIConnectionSettings
from .ai_providers import redact_object, redact_secrets
from .credentials import CredentialError


class EmptyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class DeleteKeyRequest(EmptyRequest):
    key_name: str = Field(default="OPENAI_API_KEY", max_length=64)


class LoginRequest(EmptyRequest):
    confirmed: bool


class CancelRequest(EmptyRequest):
    login_id: str = Field(pattern=r"^[a-f0-9]{32}$")


class APIKeyRequest(EmptyRequest):
    value: SecretStr = Field(min_length=16, max_length=2048)
    key_name: str = Field(default="OPENAI_API_KEY", max_length=64)


class ProbeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(default="", max_length=32)
    model: str = Field(default="", max_length=160)
    codex_model: str = Field(default="", max_length=160)
    reasoning_effort: str = Field(default="", max_length=32)
    codex_reasoning_effort: str = Field(default="", max_length=32)


class CommandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    command: str = Field(min_length=1, max_length=8000)
    context: dict[str, Any] = Field(default_factory=dict)
    draft_key: str = Field(default="", max_length=200)
    offline: bool = False
    provider: str = Field(default="", max_length=32)
    model: str = Field(default="", max_length=160)

    @field_validator("command")
    @classmethod
    def _non_empty_command(cls, value: str) -> str:
        if not str(value or "").strip():
            raise ValueError("Lệnh AI không được để trống.")
        return value.strip()


def handle_ai_connection(studio, handler, *, post: bool = False) -> bool:
    path = urlsplit(handler.path).path
    prefix = "/api/editor/ai-connection/"
    if not path.startswith(prefix):
        return False
    try:
        if (
            len(handler.headers.get_all("Host", [])) != 1
            or len(handler.headers.get_all("Origin", [])) > 1
        ):
            raise ValueError("Yêu cầu kết nối AI cần đúng một địa chỉ máy trạm.")
        handler._check_editor_origin(navigation=not post, local_only=True)
    except ValueError:
        handler._send_json(
            403,
            {
                "ok": False,
                "error": "Mở Thiết lập → Hệ thống trong Editor localhost trên chính PC này để quản lý kết nối AI.",
            },
        )
        return True
    action = path.removeprefix(prefix)
    if not post:
        if action != "status":
            handler._send_json(
                404, {"ok": False, "error": "Chưa có thao tác kết nối AI này."}
            )
            return True
        try:
            handler._send_json(200, studio.ai_connections.status())
        except (ValueError, OSError):
            handler._send_json(
                400, {"ok": False, "error": "Chưa đọc được thiết lập AI trên PC này."}
            )
        return True
    try:
        from .workstation_http import _parse_content_length

        length = _parse_content_length(handler.headers)
        if (
            len(handler.headers.get_all("Content-Length", [])) != 1
            or handler.headers.get("Transfer-Encoding")
            or handler.headers.get_content_type() != "application/json"
            or not 0 < length <= 16384
        ):
            raise ValueError("Yêu cầu kết nối AI cần JSON hợp lệ, tối đa 16 KB.")
        handler.connection.settimeout(60 if action in {"probe-model", "command"} else 10)
        data = json.loads(handler.rfile.read(length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Yêu cầu kết nối AI cần JSON object.")
        manager = studio.ai_connections
        if action == "settings":
            unknown = set(data) - set(AIConnectionSettings.model_fields)
            if unknown:
                raise ValueError(f"Tham số thiết lập AI không hợp lệ: {', '.join(sorted(unknown))}")
            merged = manager.settings().model_dump()
            prev_provider = str(merged.get("provider") or "codex").strip().lower()
            merged.update(data)
            if "reasoning_effort" in data and "codex_reasoning_effort" not in data:
                merged["codex_reasoning_effort"] = data["reasoning_effort"]
            elif "codex_reasoning_effort" in data and "reasoning_effort" not in data:
                merged["reasoning_effort"] = data["codex_reasoning_effort"]
            target_prov = str(merged.get("provider") or "codex").strip().lower()
            provider_model_key = {
                "codex": "codex_model",
                "claude": "claude_model",
                "gemini": "gemini_model",
                "openai": "api_model",
            }.get(target_prov, "")
            if "model" in data and str(data["model"] or "").strip():
                if provider_model_key and provider_model_key not in data:
                    merged[provider_model_key] = data["model"]
            elif ("provider" in data and "model" not in data) or (
                target_prov != prev_provider and "model" not in data
            ):
                merged["model"] = (
                    str(merged.get(provider_model_key) or "").strip()
                    if provider_model_key
                    else ""
                )
            elif provider_model_key and provider_model_key in data and "model" not in data:
                merged["model"] = str(merged.get(provider_model_key) or "").strip()
            result = manager.save_settings(AIConnectionSettings.model_validate(merged))
        elif action == "probe-model":
            probe_req = ProbeRequest.model_validate(data)
            result = manager.probe_model(
                provider=probe_req.provider,
                model=probe_req.model or probe_req.codex_model,
                reasoning_effort=probe_req.reasoning_effort or probe_req.codex_reasoning_effort,
            )
        elif action == "command":
            cmd_req = CommandRequest.model_validate(data)
            result = manager.run_command(
                cmd_req.command,
                context=cmd_req.context,
                draft_key=cmd_req.draft_key,
                offline=cmd_req.offline,
                provider=cmd_req.provider,
                model=cmd_req.model,
            )
        elif action == "login":
            command = LoginRequest.model_validate(data)
            if not command.confirmed:
                raise ValueError("Chọn Đăng nhập Codex để bắt đầu trên PC này.")
            result = manager.start_login()
        elif action == "cancel":
            result = manager.cancel_login(CancelRequest.model_validate(data).login_id)
        elif action == "save-key":
            key_req = APIKeyRequest.model_validate(data)
            result = manager.save_api_key(
                key_req.value.get_secret_value(), key_name=key_req.key_name
            )
        elif action == "delete-key":
            del_req = DeleteKeyRequest.model_validate(data)
            result = manager.delete_api_key(key_name=del_req.key_name)
        else:
            EmptyRequest.model_validate(data)
            if action == "check-codex":
                result = manager.check_codex()
            elif action == "check-api":
                result = manager.check_api()
            else:
                handler._send_json(
                    404, {"ok": False, "error": "Chưa có thao tác kết nối AI này."}
                )
                return True
        handler._send_json(200, redact_object(result))
    except ValidationError:
        handler._send_json(
            400,
            {
                "ok": False,
                "error": "Thông số kết nối AI chưa hợp lệ; không lưu thay đổi.",
            },
        )
    except (UnicodeDecodeError, json.JSONDecodeError):
        handler._send_json(
            400, {"ok": False, "error": "Yêu cầu kết nối AI cần JSON hợp lệ."}
        )
    except (CredentialError, ValueError) as error:
        handler._send_json(400, {"ok": False, "error": redact_secrets(str(error))})
    except (AttributeError, TypeError):
        handler._send_json(
            400,
            {
                "ok": False,
                "error": "Phản hồi hoặc tham số kết nối AI không đúng định dạng.",
            },
        )
    except OSError:
        handler._send_json(
            400,
            {
                "ok": False,
                "error": "Lỗi lưu trữ hoặc mạng trên PC này. Khóa và log xác thực không được trả về giao diện.",
            },
        )
    return True
