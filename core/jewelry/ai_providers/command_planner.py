"""AI-assisted command planner for SunnyCommandBus with deterministic offline fallback."""

from __future__ import annotations

import json
import re
from typing import Any

from .base import CompletionRequest
from .redact import redact_secrets
from .registry import get_provider

_COMMAND_PARAM_PROPS: dict[str, Any] = {
    "smart_audio_trim": {"type": ["boolean", "null"]},
    "threshold_db": {"type": ["number", "null"]},
    "highlight_color": {"type": ["string", "null"]},
    "text_effect": {"type": ["boolean", "null"]},
    "glow": {"type": ["boolean", "null"]},
    "duration_ms": {"type": ["integer", "null"]},
    "mode": {"type": ["string", "null"]},
    "max_offset_ms": {"type": ["integer", "null"]},
    "volume": {"type": ["number", "null"]},
    "speed": {"type": ["number", "null"]},
    "sync_enabled": {"type": ["boolean", "null"]},
    "min_shot_sec": {"type": ["number", "null"]},
    "target_shot_sec": {"type": ["number", "null"]},
    "max_shot_sec": {"type": ["number", "null"]},
    "duck_db": {"type": ["number", "null"]},
    "preset": {"type": ["string", "null"]},
    "draft_key": {"type": ["string", "null"]},
    "instruction": {"type": ["string", "null"]},
}

_COMMAND_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string"},
                    "label": {"type": "string"},
                    "params": {
                        "type": "object",
                        "properties": _COMMAND_PARAM_PROPS,
                        "required": list(_COMMAND_PARAM_PROPS.keys()),
                        "additionalProperties": False,
                    },
                },
                "required": ["type", "label", "params"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["summary", "actions"],
    "additionalProperties": False,
}


def _extract_json_dict(raw_text: str) -> dict[str, Any] | None:
    text = str(raw_text or "").strip()
    if not text:
        return None
    fence_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, flags=re.DOTALL | re.IGNORECASE)
    candidates = [fence_match.group(1).strip()] if fence_match else []
    candidates.append(text)
    for cand in candidates:
        if not cand:
            continue
        try:
            parsed = json.loads(cand)
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            pass
        start = cand.find("{")
        end = cand.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(cand[start : end + 1])
                if isinstance(parsed, dict):
                    return parsed
            except ValueError:
                pass
    return None


def _deterministic_plan(
    command_text: str,
    context: dict[str, Any] | None = None,
    draft_key: str = "",
) -> tuple[str, list[dict[str, Any]]]:
    low = command_text.casefold()
    actions: list[dict[str, Any]] = []

    if any(tok in low for tok in ("khoảng lặng", "silence", "cắt lặng", "cắt khoảng")):
        actions.append(
            {
                "type": "silence_cut",
                "label": "Cắt khoảng lặng voice-over tự động",
                "params": {"smart_audio_trim": True, "threshold_db": -38},
            }
        )

    if any(tok in low for tok in ("phụ đề", "subtitle", "caption", "từ khóa", "nhấn mạnh")):
        color = "#FFEC17" if any(c in low for c in ("vàng", "yellow", "gold")) else "#F3CE73"
        actions.append(
            {
                "type": "text_effect_pack",
                "label": "Bật phụ đề và nhấn mạnh từ khóa",
                "params": {"highlight_color": color, "text_effect": True, "glow": True},
            }
        )

    if any(tok in low for tok in ("chuyển cảnh", "transition", "hòa tan", "mờ")):
        actions.append(
            {
                "type": "transitions",
                "label": "Áp chuyển cảnh mượt giữa các B-roll",
                "params": {"duration_ms": 350, "mode": "semantic"},
            }
        )

    if any(tok in low for tok in ("sfx", "hiệu ứng âm thanh", "sound effect", "tiếng động")):
        actions.append(
            {
                "type": "auto_sfx",
                "label": "Chèn SFX khớp nhịp câu và chuyển cảnh",
                "params": {"max_offset_ms": 500, "volume": 0.55},
            }
        )

    speed_match = re.search(r"(\d+(?:[.,]\d+)?)\s*x\b", low)
    if speed_match or any(tok in low for tok in ("tăng tốc", "tăng nhẹ nhịp", "speed", "nhịp độ")):
        speed_val = 1.15
        if speed_match:
            try:
                speed_val = max(0.5, min(2.0, float(speed_match.group(1).replace(",", "."))))
            except ValueError:
                speed_val = 1.15
        actions.append(
            {
                "type": "speed_sync",
                "label": f"Đồng bộ tốc độ giọng nói {speed_val:.2f}x",
                "params": {"speed": round(speed_val, 2), "sync_enabled": True},
            }
        )

    pacing_match = re.search(r"(\d+(?:[.,]\d+)?)\s*s\b", low)
    if pacing_match or any(tok in low for tok in ("nhịp cắt", "b-roll", "broll", "pacing")):
        tgt_sec = 1.2
        if pacing_match:
            try:
                tgt_sec = max(0.5, min(6.0, float(pacing_match.group(1).replace(",", "."))))
            except ValueError:
                tgt_sec = 1.2
        actions.append(
            {
                "type": "broll_pacing",
                "label": f"Cấu hình nhịp cắt B-roll mục tiêu {tgt_sec:.2f}s",
                "params": {
                    "min_shot_sec": round(max(0.4, tgt_sec * 0.7), 2),
                    "target_shot_sec": round(tgt_sec, 2),
                    "max_shot_sec": round(max(tgt_sec + 0.4, tgt_sec * 1.4), 2),
                },
            }
        )

    if any(tok in low for tok in ("duck", "đồng bộ âm thanh", "âm lượng", "nhạc nền", "remix")):
        if "remix" in low:
            actions.append(
                {
                    "type": "auto_remix",
                    "label": "Tự động cân bằng độ dài nhạc nền",
                    "params": {},
                }
            )
        actions.append(
            {
                "type": "auto_ducking",
                "label": "Nén nhạc nền tự động theo lời thoại (Auto Ducking)",
                "params": {"duck_db": -12.0},
            }
        )

    if any(tok in low for tok in ("màu", "da", "skin", "color", "hsl", "làm đẹp")):
        actions.append(
            {
                "type": "adaptive_color_skin",
                "label": "Tự động cân màu & làm đẹp da cho B-roll",
                "params": {"preset": "jewelry_natural"},
            }
        )

    if any(tok in low for tok in ("kiểm tra", "lint", "lỗi")):
        actions.append(
            {
                "type": "lint",
                "label": "Kiểm tra tính toàn vẹn timeline",
                "params": {"draft_key": draft_key},
            }
        )

    if not actions:
        actions.append(
            {
                "type": "workbench_plan",
                "label": "Phân tích và lập kế hoạch dựng theo yêu cầu",
                "params": {
                    "instruction": command_text.strip()[:240],
                    "draft_key": draft_key,
                    "context": dict(context or {}),
                },
            }
        )

    summary = "; ".join(a["label"] for a in actions)
    return summary, actions


def resolve_command(
    command_text: str,
    *,
    settings: Any = None,
    context: dict[str, Any] | None = None,
    draft_key: str = "",
    offline: bool = False,
    provider_override: str = "",
    model_override: str = "",
) -> dict[str, Any]:
    cleaned = str(command_text or "").strip()
    if not cleaned:
        raise ValueError("Lệnh điều khiển AI không được để trống.")

    active_provider = (
        str(provider_override or "").strip().lower()
        or (
            str(settings.get("provider") if isinstance(settings, dict) else getattr(settings, "provider", "codex"))
            if settings is not None
            else "codex"
        )
    )
    provider = get_provider(active_provider, settings)
    active_model = str(model_override or "").strip() or provider.default_model()

    summary, actions = _deterministic_plan(cleaned, context, draft_key)
    fallback_used = True
    ai_note = ""
    latency_ms = 0.0

    if not offline:
        sys_prompt = (
            "You are Sunny Editor Studio's timeline command planner. "
            "Convert the user's editing instruction into concise JSON with keys "
            "`summary` (string) and `actions` (array of {type, label, params})."
        )
        user_prompt = json.dumps(
            {
                "command": cleaned,
                "draft_key": draft_key,
                "context": context or {},
            },
            ensure_ascii=False,
        )
        req = CompletionRequest(
            prompt=user_prompt,
            system_prompt=sys_prompt,
            model=active_model,
            response_schema=_COMMAND_SCHEMA if active_provider in {"codex", "openai"} else None,
            max_tokens=512,
            temperature=0.0,
            timeout_sec=15.0,
        )
        try:
            res = provider.complete(req)
            latency_ms = res.latency_ms
            parsed_payload = (
                res.parsed_json
                if isinstance(res.parsed_json, dict)
                else _extract_json_dict(res.text)
            )
            if res.ok and isinstance(parsed_payload, dict):
                ai_actions = parsed_payload.get("actions")
                if isinstance(ai_actions, list) and ai_actions:
                    normalized_actions = [
                        {
                            "type": str(a.get("type") or "workbench_action"),
                            "label": str(a.get("label") or a.get("type") or "Action"),
                            "params": (
                                {k: v for k, v in a["params"].items() if v is not None}
                                if isinstance(a.get("params"), dict)
                                else {}
                            ),
                        }
                        for a in ai_actions
                        if isinstance(a, dict)
                    ]
                    if normalized_actions:
                        actions = normalized_actions
                        summary = str(parsed_payload.get("summary") or summary)
                        fallback_used = False
            elif res.error:
                ai_note = redact_secrets(res.error)
        except Exception as exc:  # noqa: BLE001
            ai_note = redact_secrets(str(exc))

    plan_obj = {
        "command": cleaned,
        "draft_key": draft_key,
        "summary": summary,
        "actions": actions,
        "provider": active_provider,
        "model": active_model,
        "fallback_used": fallback_used,
    }
    return {
        "ok": True,
        "provider": active_provider,
        "model": active_model,
        "fallback_used": fallback_used,
        "latency_ms": latency_ms,
        "summary": summary,
        "actions": actions,
        "operations": actions,
        "plan": plan_obj,
        "command_plan": plan_obj,
        "result": plan_obj,
        "note": ai_note,
    }
