"""OpenAI GPT AI Agent for SRT TikTok Violation Review & User-Logic Phrase Highlighting.

Combines BOTH tasks into a single structured-JSON OpenAI GPT request per batch:
1. Policy / TikTok Vietnam violation review:
   - `highlight_red`: colors exact violating words/phrases red inside CapCut captions & Preview.
   - `mask_stars`: masks exact violating words/phrases with `***` directly inside SRT & CapCut captions.
2. User-logic phrase highlighting:
   - Replaces static dictionary logic with GPT phrase selection guided by the user's custom prompt & color.
3. Native CapCut multi-color style partitioning:
   - Builds non-overlapping contiguous `styles[]` spans compatible with CapCut Desktop & `pyJianYingDraft`.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from copy import deepcopy
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .credentials import CredentialStore
from .providers import environment_key

OPENAI_CHAT_COMPLETIONS_URL = "https://api.openai.com/v1/chat/completions"
OPENAI_MODELS_URL = "https://api.openai.com/v1/models"
DEFAULT_GPT_SRT_MODEL = "gpt-6-luna"

DEFAULT_AI_HIGHLIGHT_PROMPT = (
    "Tô màu các từ khóa đắt giá, con số, giá tiền, tên sản phẩm, "
    "chất liệu nổi bật hoặc điểm nhấn cảm xúc quan trọng nhất trong từng câu."
)

DEFAULT_GPT_SRT_MODELS: list[dict[str, str]] = [
    {"id": "gpt-6-luna", "label": "gpt-6-luna · GPT-6 Nhanh & tiết kiệm (Khuyên dùng)"},
    {"id": "gpt-6.2-sol", "label": "gpt-6.2-sol · GPT-6.2 Mới nhất & cân bằng"},
    {"id": "gpt-6.1-terra", "label": "gpt-6.1-terra · GPT-6.1 Chuẩn xác cao"},
    {"id": "gpt-6.2-astra", "label": "gpt-6.2-astra · GPT-6.2 Cao cấp nhất"},
    {"id": "gpt-6.1-sol", "label": "gpt-6.1-sol · GPT-6.1 Nhanh & thông minh"},
    {"id": "gpt-6-sol", "label": "gpt-6-sol · GPT-6 Ổn định"},
    {"id": "gpt-6-astra", "label": "gpt-6-astra · GPT-6 Phân tích sâu"},
    {"id": "gpt-5.6-luna", "label": "gpt-5.6-luna · GPT-5.6 Tiết kiệm"},
    {"id": "gpt-4.1-mini", "label": "gpt-4.1-mini · Thế hệ cũ (Dự phòng)"},
]

_KNOWN_GPT_MODEL_LABELS: dict[str, str] = {
    item["id"]: item["label"] for item in DEFAULT_GPT_SRT_MODELS
}
_KNOWN_GPT_MODEL_LABELS.update(
    {
        "gpt-5.6-sol": "gpt-5.6-sol · GPT-5.6 Cân bằng",
        "gpt-5.6-terra": "gpt-5.6-terra · GPT-5.6 Chuẩn xác",
        "gpt-5.4": "gpt-5.4 · GPT-5.4 (Thế hệ trước)",
        "gpt-5.4-mini": "gpt-5.4-mini · GPT-5.4 Mini (Thế hệ trước)",
        "gpt-5-mini": "gpt-5-mini · GPT-5 Mini (Thế hệ trước)",
        "gpt-5": "gpt-5 · GPT-5 (Thế hệ trước)",
        "gpt-4.1": "gpt-4.1 · GPT-4.1 (Thế hệ cũ)",
        "gpt-4o-mini": "gpt-4o-mini · GPT-4o Mini (Thế hệ cũ)",
        "gpt-4o": "gpt-4o · GPT-4o (Thế hệ cũ)",
    }
)

_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_MODEL_SLUG_RE = re.compile(r"^[A-Za-z0-9_.:/-]{1,80}$")
_REASONING_MODEL_PREFIXES = ("gpt-6", "gpt-7", "gpt-8", "gpt-9", "gpt-5", "o1", "o3", "o4")
_NON_SRT_CHAT_MODEL_RE = re.compile(
    r"(audio|realtime|transcribe|tts|whisper|dall-e|image|sora|embedding|moderation|search|instruct|babbage|davinci|codex-mini-latest|^ft:)",
    re.IGNORECASE,
)
_DATED_SNAPSHOT_RE = re.compile(r"-\d{4}-\d{2}-\d{2}$")
_GPT_VERSION_RE = re.compile(r"^gpt-(\d+)(?:\.(\d+))?(?:-(.*))?$", re.IGNORECASE)


class SrtAiAgentError(RuntimeError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


def _normalize_hex(value: Any, default: str) -> str:
    s = str(value or "").strip()
    if not s:
        return default
    if not s.startswith("#"):
        s = "#" + s
    if not _HEX_COLOR_RE.fullmatch(s):
        return default
    return s.upper()


def hex_to_rgb01(hex_color: str, fallback: str = "#FFFFFF") -> tuple[float, float, float]:
    clean = _normalize_hex(hex_color, fallback)
    return (
        round(int(clean[1:3], 16) / 255.0, 4),
        round(int(clean[3:5], 16) / 255.0, 4),
        round(int(clean[5:7], 16) / 255.0, 4),
    )


class AiReviewConfig(BaseModel):
    """Per-profile / live-form OpenAI GPT SRT review & highlight configuration."""

    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)

    enabled: bool = True
    gpt_model: str = Field(default=DEFAULT_GPT_SRT_MODEL, max_length=80)
    violation_mode: Literal["off", "highlight_red", "mask_stars"] = "off"
    violation_color: str = Field(default="#FF3B30")
    violation_rules: str = Field(default="", max_length=1500)
    highlight_enabled: bool = False
    highlight_color: str = Field(default="#FFD84D")
    highlight_prompt: str = Field(default=DEFAULT_AI_HIGHLIGHT_PROMPT, max_length=1500)

    @field_validator("enabled", mode="before")
    @classmethod
    def _clean_enabled(cls, value: Any) -> bool:
        if value is None:
            return True
        if isinstance(value, str):
            return value.strip().lower() not in {"0", "false", "no", "off", ""}
        return bool(value)

    @field_validator("gpt_model", mode="before")
    @classmethod
    def _clean_gpt_model(cls, value: Any) -> str:
        s = str(value or DEFAULT_GPT_SRT_MODEL).strip()
        if not s or not _MODEL_SLUG_RE.fullmatch(s):
            return DEFAULT_GPT_SRT_MODEL
        return s

    @field_validator("violation_mode", mode="before")
    @classmethod
    def _clean_violation_mode(cls, value: Any) -> str:
        s = str(value or "off").strip().lower()
        if s in {"off", "highlight_red", "mask_stars"}:
            return s
        return "off"

    @field_validator("violation_color", mode="before")
    @classmethod
    def _clean_violation_color(cls, value: Any) -> str:
        return _normalize_hex(value, "#FF3B30")

    @field_validator("highlight_color", mode="before")
    @classmethod
    def _clean_highlight_color(cls, value: Any) -> str:
        return _normalize_hex(value, "#FFD84D")

    @field_validator("violation_rules", "highlight_prompt", mode="before")
    @classmethod
    def _clean_text_fields(cls, value: Any) -> str:
        return str(value or "").strip()[:1500]

    def is_active(self) -> bool:
        return bool(self.enabled) and (self.violation_mode != "off" or bool(self.highlight_enabled))


def resolve_openai_api_key(override: str = "") -> str:
    clean = str(override or "").strip()
    if clean:
        return clean
    try:
        stored = CredentialStore().read("OPENAI_API_KEY")
        if stored:
            return stored.strip()
    except Exception:  # noqa: BLE001
        pass
    try:
        env_key = environment_key("OPENAI_API_KEY")
        if env_key:
            return env_key.strip()
    except Exception:  # noqa: BLE001
        pass
    return ""


def openai_key_status() -> dict[str, Any]:
    has_win = False
    try:
        has_win = bool(CredentialStore().read("OPENAI_API_KEY"))
    except Exception:  # noqa: BLE001
        has_win = False
    has_any = bool(resolve_openai_api_key())
    return {
        "provider": "OPENAI_API_KEY",
        "configured_in_windows": has_win,
        "configured_anywhere": has_any,
        "prefix_hint": "sk-...",
    }


def _is_usable_srt_gpt_model(model_id: str) -> bool:
    mid = str(model_id or "").strip()
    if not mid or not _MODEL_SLUG_RE.fullmatch(mid):
        return False
    low = mid.lower()
    if _NON_SRT_CHAT_MODEL_RE.search(low):
        return False
    return low.startswith(("gpt-", "chatgpt-", "o1", "o3", "o4"))


def _model_sort_key(model_id: str) -> tuple[int, int, int, int, str]:
    """Sort GPT models newest-generation first, with recommended fast models promoted cleanly."""
    mid = str(model_id or "").strip()
    low = mid.lower()
    is_dated = 1 if _DATED_SNAPSHOT_RE.search(low) else 0
    # Promote default recommended fast model first among same-generation peers
    m = _GPT_VERSION_RE.match(low)
    if m:
        major = int(m.group(1))
        minor = int(m.group(2) or 0)
        variant = (m.group(3) or "").strip()
        # Variant preference within a generation: sol/luna/terra/astra/mini/base
        variant_rank = {
            "sol": 0,
            "luna": 1,
            "terra": 2,
            "astra": 3,
            "mini": 4,
            "": 5,
            "nano": 6,
            "pro": 7,
        }.get(variant.split("-")[0], 8)
        return (0, -major, -minor, is_dated * 20 + variant_rank, low)
    if low.startswith(("o4", "o3", "o1")):
        gen = int(low[1]) if len(low) > 1 and low[1].isdigit() else 0
        return (1, -gen, 0, is_dated * 20, low)
    return (2, 0, 0, is_dated * 20, low)


def _format_gpt_model_option(model_id: str, *, live: bool = False) -> dict[str, str]:
    mid = str(model_id or "").strip()
    label = _KNOWN_GPT_MODEL_LABELS.get(mid)
    if not label:
        label = f"{mid} · OpenAI API (Mới nhất)" if live else f"{mid} · GPT"
    return {"id": mid, "label": label}


def _discover_local_codex_gpt_models() -> list[str]:
    try:
        from .ai_providers.codex_cli import discover_codex_models

        discovered = discover_codex_models(include_hidden=False)
        return [m for m in discovered if _is_usable_srt_gpt_model(m)]
    except Exception:  # noqa: BLE001
        return []


def _default_openai_http_get(
    url: str,
    headers: dict[str, str],
    timeout_s: float = 15.0,
) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            text = resp.read().decode("utf-8", errors="replace")
            return json.loads(text)
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            err_body = str(exc)
        detail = err_body[:400]
        err_code = ""
        try:
            parsed = json.loads(err_body)
            if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
                detail = str(parsed["error"].get("message") or detail)
                err_code = str(parsed["error"].get("code") or "").strip().lower()
        except ValueError:
            pass
        if exc.code == 401:
            if err_code == "expired_secret_key" or "expired" in detail.lower():
                raise SrtAiAgentError(
                    "OPENAI_KEY_EXPIRED",
                    "Khóa OpenAI API đã hết hạn (expired_secret_key) — hãy tạo khóa mới tại platform.openai.com/api-keys và dán vào mục 🔑 Khóa API.",
                    401,
                ) from exc
            raise SrtAiAgentError(
                "OPENAI_UNAUTHORIZED",
                f"Khóa OpenAI API không hợp lệ ({detail}).",
                401,
            ) from exc
        if exc.code == 429:
            raise SrtAiAgentError(
                "OPENAI_RATE_LIMIT",
                f"OpenAI API đang giới hạn tốc độ hoặc hết số dư ({detail}).",
                429,
            ) from exc
        raise SrtAiAgentError(
            "OPENAI_HTTP_ERROR",
            f"OpenAI API báo lỗi HTTP {exc.code}: {detail}",
            502,
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SrtAiAgentError(
            "OPENAI_NETWORK_ERROR",
            f"Không thể kết nối OpenAI API: {exc}",
            502,
        ) from exc
    except ValueError as exc:
        raise SrtAiAgentError(
            "OPENAI_INVALID_JSON",
            f"OpenAI API trả về JSON không hợp lệ: {exc}",
            502,
        ) from exc


def list_available_gpt_srt_models(
    *,
    api_key: str = "",
    fetch_live: bool = False,
    http_get_fn: Callable[[str, dict[str, str], float], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return up-to-date GPT models for SRT AI Agent (live /v1/models + local cache + GPT-6.2/6 defaults)."""
    live_ok = False
    live_count = 0
    key_expired = False
    live_error = ""
    live_ids: list[str] = []

    if fetch_live:
        resolved_key = resolve_openai_api_key(api_key)
        if not resolved_key:
            live_error = "Chưa có khóa OpenAI API (sk-...) — đang dùng danh sách GPT-6.2 / GPT-6 mặc định."
        else:
            get_fn = http_get_fn or _default_openai_http_get
            headers = {
                "Authorization": f"Bearer {resolved_key}",
                "Accept": "application/json",
            }
            try:
                raw_resp = get_fn(OPENAI_MODELS_URL, headers, 15.0)
                raw_items = raw_resp.get("data") if isinstance(raw_resp, dict) else None
                if isinstance(raw_items, list):
                    raw_ids: list[str] = []
                    seen_raw: set[str] = set()
                    for item in raw_items:
                        mid = (
                            str(item.get("id") or "").strip()
                            if isinstance(item, dict)
                            else str(item or "").strip()
                        )
                        if not mid or mid in seen_raw or not _is_usable_srt_gpt_model(mid):
                            continue
                        seen_raw.add(mid)
                        raw_ids.append(mid)
                    canonical_set = set(raw_ids)
                    deduped = [
                        mid
                        for mid in raw_ids
                        if not (
                            _DATED_SNAPSHOT_RE.search(mid)
                            and _DATED_SNAPSHOT_RE.sub("", mid) in canonical_set
                        )
                    ]
                    deduped.sort(key=_model_sort_key)
                    # Promote DEFAULT_GPT_SRT_MODEL to first position if account supports it
                    if DEFAULT_GPT_SRT_MODEL in deduped:
                        deduped.remove(DEFAULT_GPT_SRT_MODEL)
                        deduped.insert(0, DEFAULT_GPT_SRT_MODEL)
                    live_ids = deduped
                    live_count = len(live_ids)
                    live_ok = True
            except SrtAiAgentError as exc:
                live_error = str(exc)
                if exc.code == "OPENAI_KEY_EXPIRED" or "expired" in live_error.lower():
                    key_expired = True
            except Exception as exc:  # noqa: BLE001
                live_error = str(exc)

    if live_ok and live_ids:
        options = [_format_gpt_model_option(mid, live=True) for mid in live_ids]
        return {
            "ok": True,
            "models": options,
            "default_model": options[0]["id"],
            "source": "openai_live",
            "live_ok": True,
            "live_count": live_count,
            "key_expired": False,
            "live_error": "",
            "message": f"Đã đồng bộ {live_count} model GPT mới nhất trực tiếp từ tài khoản OpenAI của bạn!",
        }

    # Merge curated GPT-6.2 / GPT-6 defaults + local ~/.codex/models_cache.json (zero-latency offline discovery)
    local_codex_ids = _discover_local_codex_gpt_models()
    curated_ids = [item["id"] for item in DEFAULT_GPT_SRT_MODELS]
    extra_local = [mid for mid in local_codex_ids if mid not in curated_ids]
    extra_local.sort(key=_model_sort_key)

    merged_ids: list[str] = []
    if curated_ids:
        merged_ids.append(curated_ids[0])  # gpt-6-luna recommended default first
        merged_ids.extend(extra_local)
        merged_ids.extend(curated_ids[1:])
    else:
        merged_ids.extend(extra_local)

    # Deduplicate preserving order
    unique_ids = list(dict.fromkeys(merged_ids))
    options = [_format_gpt_model_option(mid, live=False) for mid in unique_ids]
    source = "codex_cache" if local_codex_ids else "builtin_catalog"

    if key_expired:
        msg = f"⚠️ {live_error}"
    elif live_error:
        msg = f"Không tải được live từ OpenAI ({live_error}) — đang hiển thị {len(options)} model GPT-6.2 / GPT-6 mới nhất."
    else:
        msg = f"Đã cập nhật {len(options)} model GPT-6.2 / GPT-6 mới nhất."

    return {
        "ok": True,
        "models": options,
        "default_model": DEFAULT_GPT_SRT_MODEL,
        "source": source,
        "live_ok": False,
        "live_count": 0,
        "key_expired": key_expired,
        "live_error": live_error,
        "message": msg,
    }


def _default_openai_http_post(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout_s: float = 90.0,
) -> dict[str, Any]:
    raw_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=raw_body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            text = resp.read().decode("utf-8", errors="replace")
            return json.loads(text)
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            err_body = str(exc)
        detail = err_body[:400]
        try:
            parsed = json.loads(err_body)
            if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
                detail = str(parsed["error"].get("message") or detail)
        except ValueError:
            pass
        if exc.code == 401:
            raise SrtAiAgentError(
                "OPENAI_UNAUTHORIZED",
                f"Khóa OpenAI API không hợp lệ hoặc đã hết hạn ({detail}).",
                401,
            ) from exc
        if exc.code == 429:
            raise SrtAiAgentError(
                "OPENAI_RATE_LIMIT",
                f"OpenAI API đang giới hạn tốc độ hoặc hết số dư ({detail}).",
                429,
            ) from exc
        raise SrtAiAgentError(
            "OPENAI_HTTP_ERROR",
            f"OpenAI GPT API báo lỗi HTTP {exc.code}: {detail}",
            502,
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SrtAiAgentError(
            "OPENAI_NETWORK_ERROR",
            f"Không thể kết nối OpenAI API: {exc}",
            502,
        ) from exc
    except ValueError as exc:
        raise SrtAiAgentError(
            "OPENAI_INVALID_JSON",
            f"OpenAI API trả về dữ liệu không phải JSON hợp lệ: {exc}",
            502,
        ) from exc


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    txt = str(raw_text or "").strip()
    if not txt:
        return {}
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\s*```$", "", txt)
    try:
        parsed = json.loads(txt)
        return parsed if isinstance(parsed, dict) else {}
    except ValueError:
        m = re.search(r"\{.*\}", txt, flags=re.DOTALL)
        if m:
            try:
                parsed = json.loads(m.group(0))
                return parsed if isinstance(parsed, dict) else {}
            except ValueError:
                pass
    return {}


def _build_gpt_messages(
    batch_cues: list[dict[str, Any]],
    cfg: AiReviewConfig,
) -> list[dict[str, str]]:
    want_violation = cfg.violation_mode != "off"
    want_highlight = bool(cfg.highlight_enabled)

    rules_blocks: list[str] = [
        "Bạn là AI Agent chuyên biên tập phụ đề SRT TikTok/CapCut tiếng Việt siêu chính xác.",
        "Trả về DUY NHẤT 1 JSON object hợp lệ có dạng:",
        '{"cues": [{"i": 1, "violations": [{"phrase": "...", "reason": "..."}], "highlights": ["..."]}]}',
        "QUY TẮC CỨNG:",
        "- `i` là đúng chỉ số câu đầu vào (chỉ cần liệt kê những câu có ít nhất 1 violation hoặc highlight).",
        "- Mọi chuỗi trong `phrase` và `highlights` PHẢI COPY CHÍNH XÁC NGUYÊN VĂN 100% từ văn bản của câu đó (giữ nguyên dấu tiếng Việt, giữ nguyên chữ hoa/thường hoặc xuống dòng nếu có, KHÔNG tự bịa hay sửa chữ).",
        "- Không chọn trùng một cụm từ cho cả violation và highlight.",
    ]

    if want_violation:
        rules_blocks.append(
            "NHIỆM VỤ 1 — RÀ SOÁT TỪ VI PHẠM CHÍNH SÁCH TIKTOK / TIKTOK SHOP VIỆT NAM (`violations`):\n"
            "- Phát hiện các từ/cụm từ dễ bị bóp tương tác hoặc gắn gậy TikTok: cam kết tuyệt đối (cam kết 100%, chắc chắn, vĩnh viễn, tốt nhất, số 1 thế giới, duy nhất, trị dứt điểm, chữa khỏi bệnh, thần dược, chống ung thư...), công dụng y tế/mê tín phóng đại, điều hướng ra ngoài nền tảng (Zalo, Facebook, Shopee, SĐT, số tài khoản, link ngoài, inbox qua...), ngôn từ thô tục/công kích/bạo lực/cờ bạc/hàng giả nhái thương hiệu.\n"
            "- Chỉ trích đúng TỪ hoặc CỤM TỪ ngắn vi phạm (1–5 từ), KHÔNG trích cả câu dài.\n"
            "- `reason` giải thích cực ngắn (≤8 từ tiếng Việt)."
        )
        if cfg.violation_rules:
            rules_blocks.append(
                f"- QUY TẮC CẤM BỔ SUNG CỦA NGƯỜI DÙNG (ưu tiên tuyệt đối): {cfg.violation_rules}"
            )
    else:
        rules_blocks.append(
            "NHIỆM VỤ 1 (Rà vi phạm): ĐANG TẮT — luôn để `violations: []`."
        )

    if want_highlight:
        prompt_logic = cfg.highlight_prompt or DEFAULT_AI_HIGHLIGHT_PROMPT
        rules_blocks.append(
            "NHIỆM VỤ 2 — TÔ MÀU NHẤN MẠNH CÂU TỪ THEO LOGIC NGƯỜI DÙNG (`highlights`):\n"
            f"- Logic người dùng yêu cầu: {prompt_logic}\n"
            "- Chọn chính xác 1–2 cụm từ đắt giá nhất trong những câu thật sự có điểm nhấn (1–5 từ/cụm); câu bình thường/từ nối thì bỏ qua (`highlights: []`), tránh tô tràn lan cả câu."
        )
    else:
        rules_blocks.append(
            "NHIỆM VỤ 2 (Tô màu nhấn mạnh): ĐANG TẮT — luôn để `highlights: []`."
        )

    user_payload = json.dumps({"cues": batch_cues}, ensure_ascii=False)
    return [
        {"role": "system", "content": "\n\n".join(rules_blocks)},
        {
            "role": "user",
            "content": (
                "Hãy rà soát danh sách câu SRT sau và trả về JSON theo đúng định dạng yêu cầu:\n"
                + user_payload
            ),
        },
    ]


def _find_phrase_spans(text: str, phrase: str) -> list[tuple[int, int]]:
    """Find exact case-insensitive, word-boundary-safe character spans `[start, end)` in `text`."""
    raw_phrase = str(phrase or "").strip()
    if not raw_phrase or not text:
        return []
    # Allow phrase spaces to match whitespace/newlines in 2-line captions
    parts = [re.escape(tok) for tok in re.split(r"\s+", raw_phrase) if tok]
    if not parts:
        return []
    core = r"\s+".join(parts)
    first_alnum = raw_phrase[0].isalnum()
    last_alnum = raw_phrase[-1].isalnum()
    pat = (r"(?<!\w)" if first_alnum else "") + core + (r"(?!\w)" if last_alnum else "")
    matches: list[tuple[int, int]] = []
    for m in re.finditer(pat, text, flags=re.IGNORECASE):
        if m.end() > m.start():
            matches.append((m.start(), m.end()))
    return matches


def _overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def _merge_non_overlapping_ranges(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not ranges:
        return []
    ordered = sorted(ranges, key=lambda r: (r[0], -(r[1] - r[0])))
    merged: list[tuple[int, int]] = []
    for s, e in ordered:
        if s >= e:
            continue
        if not merged or s > merged[-1][1]:
            merged.append((s, e))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
    return merged


def apply_ai_annotations_to_cues(
    cues: list[dict[str, Any]],
    annotations_by_index: dict[int, dict[str, Any]],
    cfg: AiReviewConfig,
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Apply violation masking/red-spans and highlight spans deterministically onto SRT cues."""
    updated_cues: list[dict[str, Any]] = []
    cue_spans: dict[str, list[dict[str, Any]]] = {}
    report_items: list[dict[str, Any]] = []
    total_violations = 0
    total_highlights = 0

    for cue in cues:
        cue_idx = int(cue["index"])
        orig_text = str(cue["text"] or "")
        ann = annotations_by_index.get(cue_idx) or {}
        raw_viols = ann.get("violations") if isinstance(ann.get("violations"), list) else []
        raw_highs = ann.get("highlights") if isinstance(ann.get("highlights"), list) else []

        work_text = orig_text
        spans_for_cue: list[dict[str, Any]] = []
        blocked_ranges: list[tuple[int, int]] = []

        # 1. Process Violations (highest priority)
        if cfg.violation_mode != "off" and raw_viols:
            viol_hits: list[tuple[int, int, str, str]] = []
            for item in raw_viols:
                if isinstance(item, str):
                    phrase, reason = item.strip(), "Từ nhạy cảm / vi phạm TikTok"
                elif isinstance(item, dict):
                    phrase = str(item.get("phrase") or item.get("text") or "").strip()
                    reason = str(item.get("reason") or "Từ nhạy cảm / vi phạm TikTok").strip()
                else:
                    continue
                if not phrase:
                    continue
                for s, e in _find_phrase_spans(work_text, phrase):
                    viol_hits.append((s, e, work_text[s:e], reason))

            # Deduplicate overlapping violation ranges (prefer earlier, longer match)
            viol_hits.sort(key=lambda h: (h[0], -(h[1] - h[0])))
            selected_viols: list[tuple[int, int, str, str]] = []
            for hit in viol_hits:
                if not any(_overlaps((hit[0], hit[1]), (sv[0], sv[1])) for sv in selected_viols):
                    selected_viols.append(hit)

            if selected_viols:
                if cfg.violation_mode == "mask_stars":
                    # Replace violating spans right-to-left with `***`
                    parts: list[str] = []
                    cursor = 0
                    for s, e, matched, reason in selected_viols:
                        parts.append(work_text[cursor:s])
                        star_start = sum(len(p) for p in parts)
                        parts.append("***")
                        blocked_ranges.append((star_start, star_start + 3))
                        cursor = e
                        total_violations += 1
                        report_items.append(
                            {
                                "cue_index": cue_idx,
                                "kind": "violation",
                                "action": "mask_stars",
                                "phrase": matched,
                                "reason": reason,
                            }
                        )
                    parts.append(work_text[cursor:])
                    work_text = "".join(parts)
                elif cfg.violation_mode == "highlight_red":
                    for s, e, matched, reason in selected_viols:
                        spans_for_cue.append(
                            {
                                "start": s,
                                "end": e,
                                "color": cfg.violation_color,
                                "kind": "violation",
                                "phrase": matched,
                                "reason": reason,
                            }
                        )
                        blocked_ranges.append((s, e))
                        total_violations += 1
                        report_items.append(
                            {
                                "cue_index": cue_idx,
                                "kind": "violation",
                                "action": "highlight_red",
                                "phrase": matched,
                                "reason": reason,
                            }
                        )

        # 2. Process AI Custom Highlights (skip any overlap with violations or `***`)
        if cfg.highlight_enabled and raw_highs:
            high_hits: list[tuple[int, int, str]] = []
            for item in raw_highs:
                phrase = (
                    item.strip()
                    if isinstance(item, str)
                    else str(item.get("phrase") or item.get("text") or "").strip()
                    if isinstance(item, dict)
                    else ""
                )
                if not phrase or phrase == "***":
                    continue
                for s, e in _find_phrase_spans(work_text, phrase):
                    high_hits.append((s, e, work_text[s:e]))

            high_hits.sort(key=lambda h: (h[0], -(h[1] - h[0])))
            for s, e, matched in high_hits:
                if any(_overlaps((s, e), br) for br in blocked_ranges):
                    continue
                spans_for_cue.append(
                    {
                        "start": s,
                        "end": e,
                        "color": cfg.highlight_color,
                        "kind": "highlight",
                        "phrase": matched,
                        "reason": "",
                    }
                )
                blocked_ranges.append((s, e))
                total_highlights += 1
                report_items.append(
                    {
                        "cue_index": cue_idx,
                        "kind": "highlight",
                        "action": "highlight_color",
                        "phrase": matched,
                        "color": cfg.highlight_color,
                    }
                )

        spans_for_cue.sort(key=lambda sp: sp["start"])
        if spans_for_cue:
            cue_spans[str(cue_idx)] = spans_for_cue

        updated_cues.append(
            {
                "index": cue_idx,
                "start_us": int(cue["start_us"]),
                "end_us": int(cue["end_us"]),
                "text": work_text,
            }
        )

    report = {
        "ran": True,
        "model": cfg.gpt_model,
        "violation_mode": cfg.violation_mode,
        "violation_color": cfg.violation_color,
        "violation_count": total_violations,
        "highlight_enabled": bool(cfg.highlight_enabled),
        "highlight_color": cfg.highlight_color,
        "highlight_count": total_highlights,
        "items": report_items,
    }
    return updated_cues, cue_spans, report


def review_cues_with_gpt(
    cues: list[dict[str, Any]],
    ai_review: AiReviewConfig,
    *,
    api_key: str = "",
    batch_size: int = 75,
    http_post_fn: Callable[[str, dict[str, str], dict[str, Any], float], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run a single combined OpenAI GPT pass per batch over SRT cues for violation review + phrase highlighting."""
    if not ai_review.is_active() or not cues:
        return {
            "ok": True,
            "ran_ai": False,
            "cues": deepcopy(cues),
            "cue_spans": {},
            "report": {
                "ran": False,
                "model": ai_review.gpt_model,
                "violation_mode": ai_review.violation_mode,
                "violation_color": ai_review.violation_color,
                "violation_count": 0,
                "highlight_enabled": bool(ai_review.highlight_enabled),
                "highlight_color": ai_review.highlight_color,
                "highlight_count": 0,
                "items": [],
            },
        }

    resolved_key = resolve_openai_api_key(api_key)
    if not resolved_key:
        raise SrtAiAgentError(
            "MISSING_OPENAI_KEY",
            "Chưa có khóa OpenAI API (sk-...) để chạy AI GPT rà vi phạm / tô màu câu từ. "
            "Hãy nhập khóa OpenAI ngay trong mục AI Agent GPT hoặc tab Cài đặt.",
            400,
        )

    post_fn = http_post_fn or _default_openai_http_post
    headers = {
        "Authorization": f"Bearer {resolved_key}",
        "Content-Type": "application/json",
    }
    is_reasoning = ai_review.gpt_model.lower().startswith(_REASONING_MODEL_PREFIXES)
    annotations_by_index: dict[int, dict[str, Any]] = {}
    safe_batch = max(10, min(120, int(batch_size or 75)))
    batch_count = 0

    for start_i in range(0, len(cues), safe_batch):
        chunk = cues[start_i : start_i + safe_batch]
        batch_input = [{"i": int(c["index"]), "t": str(c["text"] or "")} for c in chunk]
        messages = _build_gpt_messages(batch_input, ai_review)
        payload: dict[str, Any] = {
            "model": ai_review.gpt_model,
            "messages": messages,
            "response_format": {"type": "json_object"},
        }
        if not is_reasoning:
            payload["temperature"] = 0.1

        resp = post_fn(OPENAI_CHAT_COMPLETIONS_URL, headers, payload, 90.0)
        batch_count += 1
        choices = resp.get("choices") if isinstance(resp, dict) else None
        content = ""
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            if isinstance(msg, dict):
                content = str(msg.get("content") or "")
        parsed = _extract_json_object(content)
        raw_cues = parsed.get("cues") if isinstance(parsed.get("cues"), list) else []
        for entry in raw_cues:
            if not isinstance(entry, dict):
                continue
            try:
                c_idx = int(entry.get("i") or entry.get("index") or 0)
            except (TypeError, ValueError):
                continue
            if c_idx > 0:
                annotations_by_index[c_idx] = entry

    updated_cues, cue_spans, report = apply_ai_annotations_to_cues(
        cues, annotations_by_index, ai_review
    )
    report["batch_count"] = batch_count
    return {
        "ok": True,
        "ran_ai": True,
        "cues": updated_cues,
        "cue_spans": cue_spans,
        "report": report,
    }


def sanitize_cue_spans_for_text(
    text: str,
    raw_spans: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Clamp, sort, and deduplicate character spans `[start, end)` against `text`."""
    n = len(text or "")
    if n <= 0 or not raw_spans:
        return []
    normalized: list[dict[str, Any]] = []
    for sp in raw_spans:
        if not isinstance(sp, dict):
            continue
        try:
            s = max(0, min(n, int(sp.get("start", 0))))
            e = max(0, min(n, int(sp.get("end", 0))))
        except (TypeError, ValueError):
            continue
        if e <= s:
            continue
        kind = str(sp.get("kind") or "highlight").strip().lower()
        default_col = "#FF3B30" if kind == "violation" else "#FFD84D"
        color = _normalize_hex(sp.get("color"), default_col)
        normalized.append(
            {
                "start": s,
                "end": e,
                "color": color,
                "kind": kind,
                "phrase": str(sp.get("phrase") or text[s:e]),
                "reason": str(sp.get("reason") or ""),
            }
        )
    # Violation spans take precedence over highlights on overlap
    normalized.sort(key=lambda sp: (0 if sp["kind"] == "violation" else 1, sp["start"], -(sp["end"] - sp["start"])))
    accepted: list[dict[str, Any]] = []
    for sp in normalized:
        if any(_overlaps((sp["start"], sp["end"]), (a["start"], a["end"])) for a in accepted):
            continue
        accepted.append(sp)
    accepted.sort(key=lambda sp: sp["start"])
    return accepted


def build_capcut_multicolor_styles(
    text: str,
    raw_spans: list[dict[str, Any]] | None,
    *,
    base_color_hex: str,
    size: float,
    bold: bool = False,
    border_json: dict[str, Any] | None = None,
    shadow_json: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Build contiguous non-overlapping CapCut `content.styles[]` runs with per-span colors."""
    n = len(text or "")
    spans = sanitize_cue_spans_for_text(text, raw_spans)
    if n <= 0 or not spans:
        return []

    base_rgb = list(hex_to_rgb01(base_color_hex, "#FFFFFF"))
    runs: list[tuple[int, int, list[float]]] = []
    cursor = 0
    for sp in spans:
        if sp["start"] > cursor:
            runs.append((cursor, sp["start"], base_rgb))
        runs.append((sp["start"], sp["end"], list(hex_to_rgb01(sp["color"], base_color_hex))))
        cursor = sp["end"]
    if cursor < n:
        runs.append((cursor, n, base_rgb))

    styles: list[dict[str, Any]] = []
    for idx, (s, e, rgb_color) in enumerate(runs):
        entry: dict[str, Any] = {
            "fill": {
                "content": {
                    "solid": {
                        "color": rgb_color,
                    }
                }
            },
            "range": [s, e],
            "size": float(size),
        }
        if bold:
            entry["bold"] = True
        if border_json is not None:
            entry["strokes"] = [deepcopy(border_json)]
        if shadow_json is not None:
            entry["shadows"] = [deepcopy(shadow_json)]
        styles.append(entry)
    return styles

