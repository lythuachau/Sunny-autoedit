from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

import requests

from .credentials import CredentialError
from .providers import environment_key

SERVICE_CHECKS = {
    "GROQ_API_KEY": ("Groq", "https://api.groq.com/openai/v1/models"),
    "AUDIOLAB_KEY": ("AudioLab", "https://audiolab.tools/v1/usage"),
    "VIBI_API_KEY": ("Vibi", "https://api.vibi.pro/v1/auth/me"),
    "OPENAI_API_KEY": ("OpenAI", "https://api.openai.com/v1/models"),
}

VISION_MODEL_FAMILIES = {
    "gpt-6-astra",
    "gpt-6.1-sol",
    "gpt-6.1-terra",
    "gpt-6-luna",
    "gpt-5.6-sol",
    "gpt-5.6-terra",
    "gpt-5.6-luna",
    "gpt-5.5",
    "gpt-5.4",
    "gpt-5.4-mini",
    "gpt-5.4-nano",
    "gpt-5.2",
    "gpt-5.1",
    "gpt-5",
    "gpt-5-mini",
    "gpt-5-nano",
    "gpt-4.1",
    "gpt-4.1-mini",
    "gpt-4.1-nano",
    "gpt-4o",
    "gpt-4o-mini",
    "o1",
    "o1-pro",
    "o3",
    "o4-mini",
}
VISION_CATALOG_URL = "https://developers.openai.com/api/docs/guides/images-vision"


def available_vision_models(models: list[dict]) -> list[str]:
    today = datetime.now(UTC).date().isoformat()
    return sorted(
        {
            model["id"]
            for model in models
            if re.sub(r"-\d{4}-\d{2}-\d{2}$", "", model["id"]) in VISION_MODEL_FAMILIES
            and (
                model.get("shutdown_date") is None
                or isinstance(model["shutdown_date"], str)
                and re.fullmatch(r"\d{4}-\d{2}-\d{2}", model["shutdown_date"])
                and model["shutdown_date"] > today
            )
        }
    )


@dataclass(frozen=True)
class ConnectionResult:
    provider: str
    state: str
    message: str
    checked_at: str
    credential_accepted: bool = False
    quota_checked: bool = False
    details: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


def _counter(value):
    return type(value) is int and 0 <= value <= 10**18


def _usage(body: dict) -> dict | None:
    calls = body.get("calls")
    if not isinstance(calls, dict) or not _counter(calls.get("used")):
        return None
    if "limit" not in calls or "remaining" not in calls:
        return None
    limit, remaining = calls["limit"], calls["remaining"]
    if limit is None:
        if remaining is not None:
            return None
    elif (
        not _counter(limit)
        or not _counter(remaining)
        or remaining != max(0, limit - calls["used"])
    ):
        return None
    details = {
        "calls_used": calls["used"],
        "calls_limit": limit,
        "calls_remaining": remaining,
    }
    per_minute = body.get("requestsPerMinute")
    if _counter(per_minute):
        details["requests_per_minute"] = per_minute
    data = body.get("data")
    if isinstance(data, dict) and _counter(data.get("remainingBytes")):
        details["data_remaining_bytes"] = data["remainingBytes"]
    return details


def check_connection(name: str) -> ConnectionResult:
    if name not in SERVICE_CHECKS:
        raise ValueError("Dịch vụ kiểm tra chưa được đăng ký")
    provider, url = SERVICE_CHECKS[name]
    checked_at = datetime.now(UTC).isoformat(timespec="seconds")

    def result(state, message, **fields):
        return ConnectionResult(provider, state, message, checked_at, **fields)

    try:
        key = environment_key(name)
    except (CredentialError, OSError):
        return result(
            "credential_store_error",
            "Chưa đọc được kho khóa Windows; kiểm tra quyền của tool.",
        )
    if not key:
        return result(
            "missing_key", "Chưa có API key trong kho Windows hoặc môi trường."
        )
    if not key.isascii() or any(not 33 <= ord(character) <= 126 for character in key):
        return result(
            "invalid_key_format", "Khóa có ký tự không hợp lệ; nhập lại khóa."
        )
    try:
        with requests.Session() as session:
            session.auth = lambda request: request
            with session.get(
                url,
                headers={
                    ("xi-api-key" if name == "VIBI_API_KEY" else "Authorization"): key
                    if name == "VIBI_API_KEY"
                    else f"Bearer {key}",
                    "Accept": "application/json",
                },
                allow_redirects=False,
                timeout=(5, 15),
                stream=True,
            ) as response:
                code = response.status_code
                if code in (401, 403):
                    return result(
                        "auth_rejected",
                        "Dịch vụ từ chối xác thực hoặc quyền truy cập; kiểm tra khóa/tài khoản.",
                    )
                if code == 429:
                    return result(
                        "rate_limited",
                        "Đang bị giới hạn lượt kiểm tra; thử lại sau. Chưa kết luận khóa sai.",
                    )
                if 300 <= code < 400:
                    return result(
                        "redirect_blocked",
                        "Dịch vụ yêu cầu chuyển địa chỉ; giữ khóa ở đúng dịch vụ, chưa xác minh kết nối.",
                    )
                if code != 200:
                    return result(
                        "service_error",
                        f"Dịch vụ trả HTTP {code}; chưa xác minh kết nối.",
                    )
                data = bytearray()
                for chunk in response.iter_content(8192):
                    data.extend(chunk)
                    if len(data) > 512_000:
                        return result(
                            "invalid_response",
                            "Phản hồi kiểm tra vượt giới hạn; chưa xác minh kết nối.",
                        )
                try:
                    body = json.loads(data)
                except (ValueError, UnicodeDecodeError):
                    return result(
                        "invalid_response",
                        "Phản hồi chưa đúng JSON; chưa xác minh kết nối.",
                    )
    except requests.Timeout:
        return result(
            "timeout", "Hết thời gian chờ; chưa xác định kết nối. Không tự thử lại."
        )
    except requests.RequestException:
        return result(
            "network_error",
            "Lỗi kết nối/TLS/proxy; kiểm tra mạng. Không hiển thị header hoặc khóa.",
        )
    if not isinstance(body, dict):
        return result(
            "invalid_response",
            "Phản hồi thiếu cấu trúc dữ liệu dự kiến; chưa xác minh kết nối.",
        )
    if name == "OPENAI_API_KEY":
        models = body.get("data")
        if (
            not isinstance(models, list)
            or len(models) > 2000
            or any(
                not isinstance(model, dict)
                or not isinstance(model.get("id"), str)
                or not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,160}", model["id"])
                for model in models
            )
        ):
            return result("invalid_response", "OpenAI chưa trả danh sách model hợp lệ.")
        return result(
            "connected",
            "OpenAI chấp nhận khóa. Đã tải các model tài khoản được liệt kê và lọc theo danh mục đọc ảnh của SunnyTool. Chưa gửi ảnh hoặc kiểm tra hạn mức phân tích.",
            credential_accepted=True,
            details={
                "models": available_vision_models(models),
                "visible_model_count": len(models),
                "catalog_reference": VISION_CATALOG_URL,
            },
        )
    if name == "GROQ_API_KEY":
        models = body.get("data")
        if not isinstance(models, list) or any(
            not isinstance(model, dict) or not isinstance(model.get("id"), str)
            for model in models
        ):
            return result(
                "invalid_response",
                "Groq chưa trả danh sách model hợp lệ; chưa xác minh kết nối.",
            )
        available = any(
            isinstance(model, dict)
            and model.get("id") == "whisper-large-v3"
            and model.get("active", True) is True
            for model in models
        )
        return result(
            "connected" if available else "model_unavailable",
            "Kết nối Groq thành công; có whisper-large-v3. Chưa kiểm tra hạn mức nhận dạng hoặc gửi audio."
            if available
            else "Groq chấp nhận khóa nhưng chưa có whisper-large-v3 trong danh sách; không tự đổi model.",
            credential_accepted=True,
            details={"whisper_large_v3_available": available},
        )
    if name == "VIBI_API_KEY":
        balance = body.get("credit_balance")
        if (
            isinstance(balance, bool)
            or not isinstance(balance, (int, float))
            or not math.isfinite(balance)
            or balance < 0
        ):
            return result("invalid_response", "Vibi chưa trả số dư credit hợp lệ.")
        return result(
            "connected",
            f"Vibi chấp nhận khóa; còn {balance:g} credit. Chưa tạo audio.",
            credential_accepted=True,
            quota_checked=True,
            details={"credit_balance": balance},
        )
    usage = _usage(body)
    if usage is None:
        return result(
            "invalid_response",
            "AudioLab chưa trả số liệu hạn mức hợp lệ; chưa xác minh tài khoản.",
        )
    exhausted = usage["calls_remaining"] == 0 or usage.get("data_remaining_bytes") == 0
    allowance = (
        "không giới hạn lượt tháng"
        if usage["calls_limit"] is None
        else f"còn {usage['calls_remaining']}/{usage['calls_limit']} lượt tháng"
    )
    return result(
        "quota_exhausted" if exhausted else "connected",
        f"AudioLab chấp nhận khóa; {allowance}. "
        + (
            "Hạn mức lượt/dữ liệu đã hết."
            if exhausted
            else "Chưa gửi audio hoặc kiểm tra xử lý thực tế."
        ),
        credential_accepted=True,
        quota_checked=True,
        details=usage,
    )
