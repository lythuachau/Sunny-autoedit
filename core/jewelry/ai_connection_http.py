from __future__ import annotations

import json
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from .ai_connections import AIConnectionSettings
from .credentials import CredentialError


class EmptyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class LoginRequest(EmptyRequest):
    confirmed: bool


class CancelRequest(EmptyRequest):
    login_id: str = Field(pattern=r"^[a-f0-9]{32}$")


class APIKeyRequest(EmptyRequest):
    value: SecretStr = Field(min_length=16, max_length=2048)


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
        length = int(handler.headers.get("Content-Length", "0"))
        if (
            len(handler.headers.get_all("Content-Length", [])) != 1
            or handler.headers.get("Transfer-Encoding")
            or handler.headers.get_content_type() != "application/json"
            or not 0 < length <= 8192
        ):
            raise ValueError("Yêu cầu kết nối AI cần JSON hợp lệ, tối đa 8 KB.")
        handler.connection.settimeout(10)
        data = json.loads(handler.rfile.read(length).decode("utf-8"))
        manager = studio.ai_connections
        if action == "settings":
            result = manager.save_settings(AIConnectionSettings.model_validate(data))
        elif action == "login":
            command = LoginRequest.model_validate(data)
            if not command.confirmed:
                raise ValueError("Chọn Đăng nhập Codex để bắt đầu trên PC này.")
            result = manager.start_login()
        elif action == "cancel":
            result = manager.cancel_login(CancelRequest.model_validate(data).login_id)
        elif action == "save-key":
            result = manager.save_api_key(
                APIKeyRequest.model_validate(data).value.get_secret_value()
            )
        else:
            EmptyRequest.model_validate(data)
            if action == "check-codex":
                result = manager.check_codex()
            elif action == "check-api":
                result = manager.check_api()
            elif action == "delete-key":
                result = manager.delete_api_key()
            else:
                handler._send_json(
                    404, {"ok": False, "error": "Chưa có thao tác kết nối AI này."}
                )
                return True
        handler._send_json(200, result)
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
        handler._send_json(400, {"ok": False, "error": str(error)})
    except OSError:
        handler._send_json(
            400,
            {
                "ok": False,
                "error": "Lỗi lưu trữ hoặc mạng trên PC này. Khóa và log xác thực không được trả về giao diện.",
            },
        )
    return True
