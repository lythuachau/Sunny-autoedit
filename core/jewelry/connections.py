from __future__ import annotations

import json
import math
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

import requests

from .credentials import CredentialError
from .providers import environment_key

SERVICE_CHECKS = {
    "GROQ_API_KEY": ("Groq", "https://api.groq.com/openai/v1/models"),
    "AUDIOLAB_KEY": ("AudioLab", "https://audiolab.tools/v1/usage"),
    "VIBI_API_KEY": ("Vibi", "https://api.vibi.pro/v1/auth/me"),
    "ELEVENLABS_API_KEY": (
        "ElevenLabs",
        "https://api.elevenlabs.io/v1/user/subscription",
    ),
    "OPENAI_API_KEY": ("OpenAI", "https://api.openai.com/v1/models"),
}

VISION_MODEL_FAMILIES = {
    "gpt-6.2-astra",
    "gpt-6.2-sol",
    "gpt-6.1-sol",
    "gpt-6.1-terra",
    "gpt-6-astra",
    "gpt-6-sol",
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
_NON_CHAT_MODEL_RE = re.compile(
    r"(audio|realtime|transcribe|tts|whisper|dall-e|image|sora|embedding|moderation|search|codex-mini-latest|babbage|davinci)",
    re.IGNORECASE,
)
_FUTURE_GPT_FAMILY_RE = re.compile(r"^gpt-(?:[6-9]|[1-9]\d)(?:\.\d+)?(?:-[a-z0-9]+)?$", re.IGNORECASE)
VISION_CATALOG_URL = "https://developers.openai.com/api/docs/guides/images-vision"


def available_vision_models(models: list[dict]) -> list[str]:
    today = datetime.now(UTC).date().isoformat()
    out: set[str] = set()
    for model in models:
        mid = str(model.get("id") or "").strip()
        if not mid or _NON_CHAT_MODEL_RE.search(mid):
            continue
        base = re.sub(r"-\d{4}-\d{2}-\d{2}$", "", mid)
        if base not in VISION_MODEL_FAMILIES and not _FUTURE_GPT_FAMILY_RE.fullmatch(base):
            continue
        sd = model.get("shutdown_date")
        if sd is not None and not (
            isinstance(sd, str)
            and re.fullmatch(r"\d{4}-\d{2}-\d{2}", sd)
            and sd > today
        ):
            continue
        out.add(mid)
    return sorted(out)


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


def _fetch_elevenlabs_30d_credit_usage(
    session: requests.Session, key: str
) -> dict | None:
    now_ms = int(time.time() * 1000)
    start_ms = now_ms - 30 * 86_400 * 1000
    try:
        with session.get(
            "https://api.elevenlabs.io/v1/usage/character-stats",
            params={
                "start_unix": start_ms,
                "end_unix": now_ms,
                "metric": "credits",
                "breakdown_type": "product_type",
            },
            headers={
                "xi-api-key": key,
                "Accept": "application/json",
            },
            allow_redirects=False,
            timeout=(3, 6),
            stream=True,
        ) as resp:
            if resp.status_code != 200:
                return None
            buf = bytearray()
            for chunk in resp.iter_content(8192):
                buf.extend(chunk)
                if len(buf) > 256_000:
                    return None
            payload = json.loads(buf)
    except (requests.RequestException, ValueError, UnicodeDecodeError, OSError):
        return None
    if not isinstance(payload, dict):
        return None
    usage_map = payload.get("usage")
    if not isinstance(usage_map, dict):
        return None
    total_used = 0.0
    stt_used = 0.0
    tts_used = 0.0
    for cat, vals in usage_map.items():
        if not isinstance(vals, list):
            continue
        cat_sum = sum(
            float(v)
            for v in vals
            if not isinstance(v, bool)
            and isinstance(v, (int, float))
            and math.isfinite(v)
            and v >= 0
        )
        total_used += cat_sum
        cat_lower = str(cat or "").strip().lower()
        if "stt" in cat_lower or "scribe" in cat_lower or "speech_to_text" in cat_lower:
            stt_used += cat_sum
        elif "tts" in cat_lower or "text_to_speech" in cat_lower:
            tts_used += cat_sum
    return {
        "usage_stats_available": True,
        "window_days": 30,
        "credits_used_30d": round(total_used),
        "stt_credits_30d": round(stt_used),
        "tts_credits_30d": round(tts_used),
    }


def check_connection(
    name: str, *, api_key_override: str | None = None
) -> ConnectionResult:
    if name not in SERVICE_CHECKS:
        raise ValueError("Dịch vụ kiểm tra chưa được đăng ký")
    provider, url = SERVICE_CHECKS[name]
    checked_at = datetime.now(UTC).isoformat(timespec="seconds")

    def result(state, message, **fields):
        return ConnectionResult(provider, state, message, checked_at, **fields)

    if api_key_override is not None:
        key = api_key_override.strip()
    else:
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
    if (
        len(key) < 16
        or len(key.encode("utf-8")) > 2048
        or not key.isascii()
        or any(not 33 <= ord(character) <= 126 for character in key)
    ):
        return result(
            "invalid_key_format", "Khóa có ký tự không hợp lệ; nhập lại khóa."
        )
    try:
        with requests.Session() as session:
            session.auth = lambda request: request
            with session.get(
                url,
                headers={
                    (
                        "xi-api-key"
                        if name in {"VIBI_API_KEY", "ELEVENLABS_API_KEY"}
                        else "Authorization"
                    ): key
                    if name in {"VIBI_API_KEY", "ELEVENLABS_API_KEY"}
                    else f"Bearer {key}",
                    "Accept": "application/json",
                },
                allow_redirects=False,
                timeout=(5, 15),
                stream=True,
            ) as response:
                code = response.status_code
                if code in (401, 403):
                    if name == "ELEVENLABS_API_KEY":
                        err_buf = bytearray()
                        for chunk in response.iter_content(4096):
                            err_buf.extend(chunk)
                            if len(err_buf) >= 16_384:
                                break
                        try:
                            err_body = json.loads(err_buf)
                        except (ValueError, UnicodeDecodeError):
                            err_body = {}
                        detail = (
                            err_body.get("detail")
                            if isinstance(err_body, dict)
                            else None
                        )
                        detail_status = (
                            str(detail.get("status") or "").strip().lower()
                            if isinstance(detail, dict)
                            else ""
                        )
                        detail_msg = (
                            str(detail.get("message") or "").strip()
                            if isinstance(detail, dict)
                            else ""
                        )
                        if detail_status == "missing_permissions" or (
                            "missing the permission" in detail_msg.lower()
                        ):
                            scoped_details: dict = {
                                "limited_scope": True,
                                "missing_permission": "user_read",
                                "provider_detail": detail_msg[:240],
                            }
                            usage_30d = _fetch_elevenlabs_30d_credit_usage(session, key)
                            if usage_30d:
                                scoped_details.update(usage_30d)
                                used_30d = usage_30d["credits_used_30d"]
                                stt_30d = usage_30d["stt_credits_30d"]
                                tts_30d = usage_30d["tts_credits_30d"]
                                msg = (
                                    f"Khóa ElevenLabs hợp lệ — đã dùng {used_30d:,} điểm trong 30 ngày "
                                    f"(STT: {stt_30d:,} · TTS: {tts_30d:,}). "
                                    "Khóa chưa bật quyền User (Read) nên ElevenLabs ẩn tổng điểm còn lại; "
                                    "bật thêm User → Read cho API key trên ElevenLabs để xem số dư chính xác."
                                )
                            else:
                                msg = (
                                    "ElevenLabs chấp nhận khóa (khóa giới hạn quyền — chưa bật quyền user_read nên chưa đọc được số dư điểm/credit). "
                                    "Vẫn dùng được Speech-to-Text; muốn xem số điểm còn lại hãy bật thêm quyền User (Read) cho API key trên ElevenLabs."
                                )
                            return result(
                                "connected",
                                msg,
                                credential_accepted=True,
                                quota_checked=False,
                                details=scoped_details,
                            )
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
    if name == "ELEVENLABS_API_KEY":
        used = body.get("character_count")
        limit = body.get("character_limit")
        if not _counter(used) or not _counter(limit):
            return result(
                "invalid_response",
                "ElevenLabs chưa trả số liệu ký tự/credit hợp lệ; chưa xác minh hạn mức.",
            )
        remaining = max(0, limit - used)
        pct_remaining = round((remaining / limit) * 100) if limit > 0 else 0
        tier = str(body.get("tier") or "unknown").strip()
        status_str = str(body.get("status") or "").strip()
        reset_unix = body.get("next_character_count_reset_unix")
        reset_iso = ""
        if isinstance(reset_unix, int) and not isinstance(reset_unix, bool) and reset_unix > 0:
            try:
                reset_iso = datetime.fromtimestamp(reset_unix, tz=UTC).isoformat(
                    timespec="seconds"
                )
            except (OverflowError, OSError, ValueError):
                reset_iso = ""
        details = {
            "tier": tier,
            "status": status_str,
            "character_count": used,
            "character_limit": limit,
            "character_remaining": remaining,
            "percent_remaining": pct_remaining,
            "next_character_count_reset_unix": reset_unix
            if isinstance(reset_unix, int) and not isinstance(reset_unix, bool)
            else None,
            "next_character_count_reset_iso": reset_iso,
            "can_extend_character_limit": bool(
                body.get("can_extend_character_limit", False)
            ),
        }
        exhausted = limit > 0 and remaining == 0 and not details["can_extend_character_limit"]
        return result(
            "quota_exhausted" if exhausted else "connected",
            (
                f"ElevenLabs chấp nhận khóa (gói {tier}); còn {remaining:,}/{limit:,} điểm/credit ({pct_remaining}%)."
                + (f" Đã dùng {used:,}." if used else "")
                + (" Hạn mức hiện đã hết." if exhausted else "")
            ),
            credential_accepted=True,
            quota_checked=True,
            details=details,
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
