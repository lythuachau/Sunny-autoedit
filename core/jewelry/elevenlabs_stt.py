"""ElevenLabs Speech-to-Text (Draft Audio Export -> ElevenLabs Scribe -> SRT -> CapCut Draft)."""

from __future__ import annotations

import array
import base64
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unicodedata
import wave
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import requests
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from draft_ai_agent.draft_store import DraftStore

from .capcut_env import default_capcut_drafts_dir
from .connections import check_connection
from .credentials import CredentialStore
from .draft import mate_library
from .folder_intake import _parse_glossary, apply_stt_glossary
from .media import file_hash
from .presentation import (
    apply_local_font_to_text_material,
    build_deduplicated_font_catalog,
    clean_placeholder_font_paths,
    font_options,
    is_local_windows_font_id,
    resolve_local_windows_font,
    rgb,
)
from .providers import environment_key
from .workflow import write_json

ELEVENLABS_STT_URL = "https://api.elevenlabs.io/v1/speech-to-text"
ELEVENLABS_TRACK_PREFIX = "ElevenLabs SRT"

# TikTok 9:16 (1080x1920) Safe Zone presets & CapCut layout constants
# Calibrated 1:1 against CapCut Desktop PC built-in TikTok Safe Zone overlay & rendered text (482x856 -> 1080x1920):
# - Top UI (9:41 + Explore/Following/For You/Search): 13.79% -> 14.0%
# - Bottom UI (Your name + description + See original): 12.85% -> 14.0% (CapCut) / 20.0% (+TikTok Shop anchor bar)
# - Right action rail (Avatar/Heart/Comment/Bookmark/Share/Disc): 13.90% -> 14.0%, ONLY from y=42.0% down to bottom
# - Left padding: 2.70% -> 3.0%
# - Font unit scale (measured from CapCut font_size=8.0 text width 28.42% / height 2.45%): 5.35 px per CapCut unit
TIKTOK_CANVAS_W = 1080.0
TIKTOK_CANVAS_H = 1920.0
CAPCUT_FONT_UNIT_PX = 5.35
CAPCUT_TEXT_LAYOUT_WIDTH_PX = 1024.0
SAFE_LINE_MAX_WIDTH = 0.72
DEFAULT_LINE_MAX_WIDTH = 0.82
TIKTOK_SERVER_SRT_MAX_DURATION_S = 3.5

TIKTOK_SAFE_ZONE_PRESETS: dict[str, dict[str, Any]] = {
    "tiktok_standard": {
        "mode": "tiktok_standard",
        "label": "TikTok chuẩn CapCut (đáy 14%)",
        "top_pct": 14.0,
        "bottom_pct": 14.0,
        "right_pct": 14.0,
        "right_top_pct": 42.0,
        "left_pct": 3.0,
        "safe_line_max_width": SAFE_LINE_MAX_WIDTH,
    },
    "tiktok_shop": {
        "mode": "tiktok_shop",
        "label": "TikTok Shop (+Giỏ hàng · đáy 20%)",
        "top_pct": 14.0,
        "bottom_pct": 20.0,
        "right_pct": 14.0,
        "right_top_pct": 42.0,
        "left_pct": 3.0,
        "safe_line_max_width": SAFE_LINE_MAX_WIDTH,
    },
}

# Hard safety boundary: never write into protected production/NAS paths.
FORBIDDEN_WRITE_ROOTS = (
    r"d:\bao\111926",
    r"e:\capcut rv",
    r"\\mycloudpr4100",
)

_PLACEHOLDER_RE = re.compile(r"##_draftpath_placeholder_[^#]+_##[\\/]*", re.IGNORECASE)
_SRT_TIME_RE = re.compile(
    r"^\s*(\d{1,3}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,3}):(\d{2}):(\d{2})[,.](\d{1,3})"
)
_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_PREVIEW_TOKEN_RE = re.compile(r"^[a-f0-9]{16,32}$")

_VOICE_HINTS = (
    "voice",
    "thoai",
    "thoại",
    "vocal",
    "speech",
    "narration",
    "narrator",
    "tts",
    "vibi",
    "mic",
    "record",
    "giong",
    "giọng",
    "long tieng",
    "lồng tiếng",
    "dialogue",
    "dialog",
    "speaker",
)
_BGM_HINTS = (
    "music",
    "bgm",
    "nhac",
    "nhạc",
    "background",
    "song",
    "beat",
    "melody",
    "instrumental",
    "ost",
    "soundtrack",
    "track_music",
)
_SFX_HINTS = (
    "sfx",
    "sound_effect",
    "sound effect",
    "hieu ung",
    "hiệu ứng",
    "whoosh",
    "chime",
    "sparkle",
    "ding",
    "pop",
    "swoosh",
    "riser",
    "impact",
    "foley",
    "effect",
)


class ElevenLabsSttError(RuntimeError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


def _normalize_path_key(path: Path) -> str:
    raw = str(path.expanduser().resolve()).replace("/", "\\").rstrip("\\").casefold()
    return raw


def assert_writable_draft_path(draft_dir: Path) -> Path:
    resolved = draft_dir.expanduser().resolve()
    norm = _normalize_path_key(resolved)
    for forbidden in FORBIDDEN_WRITE_ROOTS:
        f_norm = forbidden.replace("/", "\\").rstrip("\\").casefold()
        if norm == f_norm or norm.startswith(f_norm + "\\"):
            raise ElevenLabsSttError(
                "FORBIDDEN_PATH",
                f"Đường dẫn nằm trong vùng bảo vệ, không cho phép ghi: {resolved}",
                403,
            )
    return resolved


# ---------------------------------------------------------------------------
# Pydantic Configuration & Profile Models
# ---------------------------------------------------------------------------


def _sanitize_elevenlabs_keyterm(raw: str) -> str:
    """Enforce ElevenLabs Scribe v2 limits: <= 5 words (max 4 spaces) and <= 50 chars."""
    text = " ".join(str(raw or "").strip().split())
    if not text:
        return ""
    words = text.split(" ")
    if len(words) > 5:
        text = " ".join(words[:5])
    if len(text) > 50:
        # Trim cleanly on word boundary if possible
        cut = text[:50].rstrip()
        if " " in cut and len(text) > 50 and text[50] != " ":
            candidate = cut.rsplit(" ", 1)[0].rstrip()
            if candidate:
                cut = candidate
        text = cut[:50].rstrip()
    return text


class ElevenLabsSttParams(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)

    model_id: str = Field(default="scribe_v3", min_length=1, max_length=64)
    language_code: str = Field(default="vi", max_length=16)
    secondary_language_codes: list[str] = Field(default_factory=list)
    numbers_format: Literal["", "digits", "words"] = ""
    keyterms: list[str] = Field(default_factory=list)
    # Subtitle layout preference: strictly 1 line or 2 lines inside TikTok Safe Zone
    max_lines: Literal[1, 2] = 2
    # Optional legacy/programmatic SRT export overrides (None = auto-computed from TikTok Safe Zone)
    max_characters_per_line: int | None = Field(default=None, ge=8, le=200)
    max_segment_chars: int | None = Field(default=None, ge=10, le=500)
    max_segment_duration_s: float | None = Field(default=None, ge=0.5, le=60.0)
    include_speakers: bool = False
    segment_on_silence_longer_than_s: float | None = Field(default=None, ge=0.1, le=30.0)
    # Core ElevenLabs STT parameters
    tag_audio_events: bool = False
    diarize: bool = True
    num_speakers: int | None = Field(default=None, ge=1, le=32)
    diarization_threshold: float | None = Field(default=None, ge=0.1, le=0.4)
    timestamps_granularity: Literal["word", "character", "none"] = "character"
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    seed: int | None = Field(default=None, ge=0, le=2_147_483_647)
    use_multi_channel: bool = False
    entity_detection: str = Field(default="", max_length=256)

    @field_validator("model_id", mode="before")
    @classmethod
    def _clean_model_id(cls, value: Any) -> str:
        s = str(value or "scribe_v3").strip()
        return s or "scribe_v3"

    @field_validator("language_code", mode="before")
    @classmethod
    def _clean_lang(cls, value: Any) -> str:
        return str(value or "").strip().lower()

    @field_validator("numbers_format", mode="before")
    @classmethod
    def _clean_numbers_format(cls, value: Any) -> str:
        s = str(value or "").strip().lower()
        if s in {"", "auto", "default", "none"}:
            return ""
        return s

    @field_validator("secondary_language_codes", mode="before")
    @classmethod
    def _clean_secondary_langs(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            raw_items = re.split(r"[\r\n,;\s]+", value)
        elif isinstance(value, list):
            raw_items = [str(x) for x in value]
        else:
            raw_items = []
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in raw_items:
            code = str(item or "").strip().lower()
            if not code or code in seen:
                continue
            seen.add(code)
            cleaned.append(code[:16])
            if len(cleaned) >= 10:
                break
        return cleaned

    @field_validator("keyterms", mode="before")
    @classmethod
    def _clean_keyterms(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            raw_items = re.split(r"[\r\n,;，；]+", value)
        elif isinstance(value, (list, tuple)):
            raw_items = [
                part
                for x in value
                for part in re.split(r"[\r\n,;，；]+", str(x))
            ]
        else:
            raw_items = []
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in raw_items:
            t = _sanitize_elevenlabs_keyterm(item)
            if not t:
                continue
            k = t.casefold()
            if k in seen:
                continue
            seen.add(k)
            cleaned.append(t)
            if len(cleaned) >= 1000:
                break
        return cleaned

    @field_validator("entity_detection", mode="before")
    @classmethod
    def _clean_entity_detection(cls, value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, list):
            return ",".join(str(x).strip() for x in value if str(x).strip())
        return str(value).strip()

    @field_validator("max_lines", mode="before")
    @classmethod
    def _clean_max_lines(cls, value: Any) -> int:
        if value is None or value == "":
            return 2
        if isinstance(value, bool):
            raise TypeError("max_lines phải là số nguyên 1 hoặc 2, không phải boolean.")
        ival = int(value)
        if ival not in (1, 2):
            raise ValueError("Số dòng phụ đề tối đa chỉ hỗ trợ 1 hoặc 2 dòng.")
        return ival

    @field_validator(
        "max_characters_per_line",
        "max_segment_chars",
        "num_speakers",
        "seed",
        mode="before",
    )
    @classmethod
    def _empty_int_to_none(cls, value: Any) -> Any:
        if value is None or value == "":
            return None
        if isinstance(value, bool):
            raise TypeError("Giá trị phải là số nguyên, không phải boolean.")
        return int(value)

    @field_validator(
        "max_segment_duration_s",
        "segment_on_silence_longer_than_s",
        "diarization_threshold",
        "temperature",
        mode="before",
    )
    @classmethod
    def _empty_float_to_none(cls, value: Any) -> Any:
        if value is None or value == "":
            return None
        if isinstance(value, bool):
            raise TypeError("Giá trị phải là số thực, không phải boolean.")
        fval = float(value)
        if not math.isfinite(fval):
            raise ValueError("Giá trị số thực phải hữu hạn.")
        return fval

    @model_validator(mode="after")
    def _check_elevenlabs_constraints(self) -> ElevenLabsSttParams:
        if self.use_multi_channel and self.diarize:
            self.diarize = False
        if not self.diarize:
            self.diarization_threshold = None
        elif self.num_speakers is not None:
            # ElevenLabs forbids setting both num_speakers and diarization_threshold
            self.diarization_threshold = None
        return self


class SubtitleShadowSettings(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)

    color: str = Field(default="#000000")
    opacity_percent: float = Field(default=100.0, ge=0.0, le=100.0)
    blur: float = Field(default=15.0, ge=0.0, le=100.0)
    distance: float = Field(default=5.0, ge=0.0, le=100.0)
    angle: float = Field(default=-45.0, ge=-180.0, le=180.0)

    @field_validator("color", mode="before")
    @classmethod
    def _clean_shadow_hex(cls, value: Any) -> str:
        s = str(value or "").strip()
        if not s:
            return "#000000"
        if not s.startswith("#"):
            s = "#" + s
        if not _HEX_COLOR_RE.fullmatch(s):
            raise ValueError(f"Màu bóng hex không hợp lệ: {value!r} (cần dạng #RRGGBB)")
        return s.upper()


class SubtitleStyleConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)

    font_resource_id: str = Field(default="", max_length=120)
    size: float = Field(default=8.0, ge=2.0, le=40.0)
    color: str = Field(default="#FFFFFF")
    bold: bool = True
    border_width: float = Field(default=12.0, ge=0.0, le=100.0)
    border_color: str = Field(default="#000000")
    x_percent: float = Field(default=0.0, ge=-50.0, le=50.0)
    y_percent: float = Field(default=-35.0, ge=-50.0, le=50.0)
    opacity_percent: float = Field(default=100.0, ge=5.0, le=100.0)
    shadow: bool = True
    shadow_settings: SubtitleShadowSettings = Field(default_factory=SubtitleShadowSettings)
    # Layer 1 & Layer 2: TikTok Safe Zone visual guide + horizontal width protection
    tiktok_safe_zone: bool = True
    tiktok_safe_mode: Literal["tiktok_standard", "tiktok_shop"] = "tiktok_standard"
    safe_width_protect: bool = True
    line_max_width: float | None = Field(default=None, ge=0.35, le=0.95)

    @field_validator("shadow_settings", mode="before")
    @classmethod
    def _clean_shadow_settings(cls, value: Any) -> Any:
        if value is None or value == "":
            return SubtitleShadowSettings()
        return value

    @field_validator("color", "border_color", mode="before")
    @classmethod
    def _clean_hex(cls, value: Any) -> str:
        s = str(value or "").strip()
        if not s.startswith("#"):
            s = "#" + s
        if not _HEX_COLOR_RE.fullmatch(s):
            raise ValueError(f"Màu hex không hợp lệ: {value!r} (cần dạng #RRGGBB)")
        return s.upper()

    @field_validator("tiktok_safe_mode", mode="before")
    @classmethod
    def _clean_safe_mode(cls, value: Any) -> str:
        s = str(value or "tiktok_standard").strip().lower()
        return s if s in TIKTOK_SAFE_ZONE_PRESETS else "tiktok_standard"

    @field_validator("line_max_width", mode="before")
    @classmethod
    def _clean_line_max_width(cls, value: Any) -> Any:
        if value is None or value == "":
            return None
        if isinstance(value, bool):
            raise TypeError("line_max_width phải là số thực, không phải boolean.")
        fval = float(value)
        if not math.isfinite(fval):
            raise ValueError("line_max_width phải là số hữu hạn.")
        return fval


class PostProcessConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)

    apply_sunny_glossary: bool = True
    strip_trailing_punctuation: bool = True
    auto_include_glossary_keyterms: bool = False
    # Layer 3: Smart Vietnamese Splitter + Balanced 2-Line Wrapper
    smart_vi_split: bool = True
    balanced_two_line_wrap: bool = True
    snap_short_gaps: bool = True
    max_snap_gap_s: float = Field(default=0.20, ge=0.0, le=1.0)
    clean_inner_punctuation: bool = False
    collapse_colloquial_repeats: bool = True

    @field_validator("max_snap_gap_s", mode="before")
    @classmethod
    def _clean_snap_gap(cls, value: Any) -> float:
        if value is None or value == "":
            return 0.20
        fval = float(value)
        if not math.isfinite(fval):
            raise ValueError("max_snap_gap_s phải là số hữu hạn.")
        return max(0.0, min(1.0, fval))


class AudioExportConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)

    mode: Literal[
        "audio_tracks",
        "video_tracks",
        "voice_only",
        "all_audio",
        "custom_tracks",
    ] = "voice_only"
    selected_track_ids: list[str] = Field(default_factory=list)
    selected_track_ids_by_draft: dict[str, list[str]] = Field(default_factory=dict)
    conflict_choice_by_draft: dict[str, Literal["audio_only", "video_only", "both"]] = Field(
        default_factory=dict
    )
    trim_tail_cutoff_s_by_draft: dict[str, float] = Field(default_factory=dict)


class ElevenLabsProfile(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)

    profile_id: str = Field(default="", max_length=80)
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=400)
    stt: ElevenLabsSttParams = Field(default_factory=ElevenLabsSttParams)
    post_process: PostProcessConfig = Field(default_factory=PostProcessConfig)
    style: SubtitleStyleConfig = Field(default_factory=SubtitleStyleConfig)
    audio_export: AudioExportConfig = Field(default_factory=AudioExportConfig)
    updated_at: str = Field(default="")


def default_starter_profiles() -> list[ElevenLabsProfile]:
    now = datetime.now(UTC).isoformat(timespec="seconds")
    return [
        ElevenLabsProfile(
            profile_id="tiktok_vi_short",
            name="TikTok / Reels Tiếng Việt (Scribe v3)",
            description="Tối ưu khung dọc 9:16: tự tính ký tự trong vùng an toàn TikTok (1–2 dòng), lọc giọng nói, đối chiếu Keyterms & Từ điển Sunny.",
            stt=ElevenLabsSttParams(
                model_id="scribe_v3",
                language_code="vi",
                secondary_language_codes=["en"],
                numbers_format="digits",
                max_lines=2,
                max_characters_per_line=None,
                max_segment_chars=None,
                max_segment_duration_s=None,
                include_speakers=False,
                tag_audio_events=False,
                diarize=True,
                timestamps_granularity="character",
            ),
            post_process=PostProcessConfig(
                apply_sunny_glossary=True,
                strip_trailing_punctuation=True,
                auto_include_glossary_keyterms=True,
                smart_vi_split=True,
                balanced_two_line_wrap=True,
                snap_short_gaps=True,
                max_snap_gap_s=0.20,
                clean_inner_punctuation=True,
                collapse_colloquial_repeats=True,
            ),
            style=SubtitleStyleConfig(
                font_resource_id="",
                size=8.0,
                color="#FFFFFF",
                bold=False,
                border_width=14.0,
                border_color="#000000",
                x_percent=0.0,
                y_percent=-26.0,
                shadow=True,
                shadow_settings=SubtitleShadowSettings(),
                tiktok_safe_zone=True,
                tiktok_safe_mode="tiktok_standard",
                safe_width_protect=True,
            ),
            audio_export=AudioExportConfig(mode="voice_only"),
            updated_at=now,
        ),
        ElevenLabsProfile(
            profile_id="review_vi_standard",
            name="Review / Chia sẻ chi tiết (Scribe v3)",
            description="Phụ đề nhịp TikTok tự tính vùng an toàn cho video review, kể chuyện, giải thích sản phẩm.",
            stt=ElevenLabsSttParams(
                model_id="scribe_v3",
                language_code="vi",
                secondary_language_codes=["en"],
                numbers_format="digits",
                max_lines=2,
                max_characters_per_line=None,
                max_segment_chars=None,
                max_segment_duration_s=None,
                include_speakers=False,
                tag_audio_events=False,
                diarize=True,
                timestamps_granularity="character",
            ),
            post_process=PostProcessConfig(
                apply_sunny_glossary=True,
                strip_trailing_punctuation=True,
                auto_include_glossary_keyterms=False,
                smart_vi_split=True,
                balanced_two_line_wrap=True,
                snap_short_gaps=True,
                max_snap_gap_s=0.20,
                clean_inner_punctuation=False,
                collapse_colloquial_repeats=True,
            ),
            style=SubtitleStyleConfig(
                font_resource_id="",
                size=7.5,
                color="#FFFFFF",
                bold=False,
                border_width=10.0,
                border_color="#000000",
                x_percent=0.0,
                y_percent=-28.0,
                shadow=True,
                shadow_settings=SubtitleShadowSettings(),
                tiktok_safe_zone=True,
                tiktok_safe_mode="tiktok_standard",
                safe_width_protect=True,
            ),
            audio_export=AudioExportConfig(mode="voice_only"),
            updated_at=now,
        ),
        ElevenLabsProfile(
            profile_id="multi_speaker_diarize",
            name="Phỏng vấn / 2+ Người nói (Diarize)",
            description="Bật tách người nói (diarize) trong vùng an toàn TikTok.",
            stt=ElevenLabsSttParams(
                model_id="scribe_v3",
                language_code="vi",
                numbers_format="digits",
                max_lines=2,
                max_characters_per_line=None,
                max_segment_chars=None,
                max_segment_duration_s=None,
                include_speakers=False,
                tag_audio_events=False,
                diarize=True,
                timestamps_granularity="character",
            ),
            post_process=PostProcessConfig(
                apply_sunny_glossary=True,
                strip_trailing_punctuation=False,
                auto_include_glossary_keyterms=False,
            ),
            style=SubtitleStyleConfig(
                font_resource_id="",
                size=7.5,
                color="#FFF8DC",
                bold=False,
                border_width=12.0,
                border_color="#000000",
                x_percent=0.0,
                y_percent=-38.0,
                shadow=True,
                shadow_settings=SubtitleShadowSettings(),
            ),
            audio_export=AudioExportConfig(mode="voice_only"),
            updated_at=now,
        ),
    ]


class ElevenLabsProfileStore:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.path = self.root / "profiles.json"
        self._lock = threading.RLock()

    def _load_state(self) -> dict[str, Any]:
        if self.path.is_file():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("profiles"), list):
                    migrated_any = False
                    profiles: list[ElevenLabsProfile] = []
                    for item in raw["profiles"]:
                        if not isinstance(item, dict):
                            continue
                        norm_item = item
                        raw_stt = item.get("stt")
                        if isinstance(raw_stt, dict) and "max_lines" not in raw_stt:
                            # Migrate pre-upgrade profiles so removed manual char/duration fields never conflict
                            clean_stt = dict(raw_stt)
                            clean_stt["max_lines"] = 2
                            clean_stt["max_characters_per_line"] = None
                            clean_stt["max_segment_chars"] = None
                            clean_stt["max_segment_duration_s"] = None
                            norm_item = {**item, "stt": clean_stt}
                            migrated_any = True
                        profiles.append(ElevenLabsProfile.model_validate(norm_item))
                    if profiles:
                        active_id = str(raw.get("active_profile_id") or "")
                        if not any(p.profile_id == active_id for p in profiles):
                            active_id = profiles[0].profile_id
                        state = {
                            "active_profile_id": active_id,
                            "profiles": profiles,
                        }
                        if migrated_any:
                            self._save_state(state)
                        return state
            except (OSError, ValueError):
                pass
        starters = default_starter_profiles()
        state = {
            "active_profile_id": starters[0].profile_id,
            "profiles": starters,
        }
        self._save_state(state)
        return state

    def _save_state(self, state: dict[str, Any]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        write_json(
            self.path,
            {
                "active_profile_id": state["active_profile_id"],
                "profiles": [p.model_dump() for p in state["profiles"]],
            },
        )

    def list_profiles(self) -> dict[str, Any]:
        with self._lock:
            state = self._load_state()
            return {
                "active_profile_id": state["active_profile_id"],
                "profiles": [p.model_dump() for p in state["profiles"]],
            }

    def get_profile(self, profile_id: str) -> ElevenLabsProfile:
        with self._lock:
            state = self._load_state()
            for profile in state["profiles"]:
                if profile.profile_id == profile_id:
                    return profile
            raise ElevenLabsSttError(
                "PROFILE_NOT_FOUND",
                f"Không tìm thấy Profile ElevenLabs: {profile_id}",
                404,
            )

    def save_profile(self, payload: dict[str, Any], *, set_active: bool = True) -> dict[str, Any]:
        with self._lock:
            state = self._load_state()
            data = dict(payload or {})
            pid = str(data.get("profile_id") or "").strip()
            if not pid:
                slug = re.sub(r"[^a-z0-9]+", "_", str(data.get("name") or "profile").casefold()).strip("_")[:28]
                pid = f"{slug or 'profile'}_{uuid4().hex[:6]}"
            data["profile_id"] = pid
            data["updated_at"] = datetime.now(UTC).isoformat(timespec="seconds")
            profile = ElevenLabsProfile.model_validate(data)
            updated = False
            for idx, existing in enumerate(state["profiles"]):
                if existing.profile_id == pid:
                    state["profiles"][idx] = profile
                    updated = True
                    break
            if not updated:
                state["profiles"].append(profile)
            if set_active:
                state["active_profile_id"] = pid
            self._save_state(state)
            return {
                "profile": profile.model_dump(),
                "active_profile_id": state["active_profile_id"],
                "profiles": [p.model_dump() for p in state["profiles"]],
            }

    def select_profile(self, profile_id: str) -> dict[str, Any]:
        with self._lock:
            state = self._load_state()
            if not any(p.profile_id == profile_id for p in state["profiles"]):
                raise ElevenLabsSttError(
                    "PROFILE_NOT_FOUND",
                    f"Không tìm thấy Profile: {profile_id}",
                    404,
                )
            state["active_profile_id"] = profile_id
            self._save_state(state)
            return {
                "active_profile_id": state["active_profile_id"],
                "profiles": [p.model_dump() for p in state["profiles"]],
            }

    def delete_profile(self, profile_id: str) -> dict[str, Any]:
        with self._lock:
            state = self._load_state()
            remaining = [p for p in state["profiles"] if p.profile_id != profile_id]
            if len(remaining) == len(state["profiles"]):
                raise ElevenLabsSttError(
                    "PROFILE_NOT_FOUND",
                    f"Không tìm thấy Profile để xóa: {profile_id}",
                    404,
                )
            if not remaining:
                raise ElevenLabsSttError(
                    "LAST_PROFILE",
                    "Cần giữ lại ít nhất 1 Profile cấu hình ElevenLabs.",
                    400,
                )
            state["profiles"] = remaining
            if state["active_profile_id"] == profile_id:
                state["active_profile_id"] = remaining[0].profile_id
            self._save_state(state)
            return {
                "active_profile_id": state["active_profile_id"],
                "profiles": [p.model_dump() for p in state["profiles"]],
            }


# ---------------------------------------------------------------------------
# SRT Parsing, Formatting, Fallback Generation & Post-Processing
# ---------------------------------------------------------------------------


@dataclass
class SrtCue:
    index: int
    start_us: int
    end_us: int
    text: str

    @property
    def duration_us(self) -> int:
        return max(1_000, self.end_us - self.start_us)


def _hms_ms_to_us(h: int, m: int, s: int, ms_str: str) -> int:
    ms_padded = int(ms_str.ljust(3, "0")[:3])
    return ((h * 3600 + m * 60 + s) * 1000 + ms_padded) * 1000


def format_srt_timestamp(us: int) -> str:
    total_ms = max(0, round(us / 1000.0))
    ms = total_ms % 1000
    total_s = total_ms // 1000
    s = total_s % 60
    total_m = total_s // 60
    m = total_m % 60
    h = total_m // 60
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def parse_srt(srt_text: str) -> list[SrtCue]:
    raw = str(srt_text or "").lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\s*\n", raw.strip())
    cues: list[SrtCue] = []
    for block in blocks:
        lines = [line.rstrip() for line in block.split("\n") if line.strip() != ""]
        if not lines:
            continue
        time_idx = -1
        match = None
        for idx, line in enumerate(lines[:2]):
            m = _SRT_TIME_RE.match(line)
            if m:
                time_idx = idx
                match = m
                break
        if match is None or time_idx < 0:
            continue
        start_us = _hms_ms_to_us(
            int(match.group(1)),
            int(match.group(2)),
            int(match.group(3)),
            match.group(4),
        )
        end_us = _hms_ms_to_us(
            int(match.group(5)),
            int(match.group(6)),
            int(match.group(7)),
            match.group(8),
        )
        if end_us <= start_us:
            end_us = start_us + 200_000
        text = "\n".join(line.strip() for line in lines[time_idx + 1 :] if line.strip())
        if not text:
            continue
        cues.append(
            SrtCue(
                index=len(cues) + 1,
                start_us=start_us,
                end_us=end_us,
                text=text,
            )
        )
    return cues


def normalize_srt_cues(
    cues: list[SrtCue],
    *,
    min_duration_us: int = 50_000,
) -> list[SrtCue]:
    """Sort cues chronologically and resolve overlaps so CapCut single-track insertion never fails."""
    min_dur = max(10_000, int(min_duration_us))
    cleaned: list[SrtCue] = []
    for cue in cues:
        clean_text = "\n".join(line.strip() for line in str(cue.text or "").splitlines() if line.strip())
        if not clean_text:
            continue
        start_us = max(0, int(cue.start_us))
        end_us = max(start_us + min_dur, int(cue.end_us))
        cleaned.append(SrtCue(index=0, start_us=start_us, end_us=end_us, text=clean_text))

    cleaned.sort(key=lambda c: (c.start_us, c.end_us))
    resolved: list[SrtCue] = []
    for cue in cleaned:
        start_us = cue.start_us
        end_us = cue.end_us
        if resolved:
            prev = resolved[-1]
            if start_us < prev.end_us:
                if start_us >= prev.start_us + min_dur:
                    prev.end_us = start_us
                else:
                    start_us = prev.end_us
                    end_us = max(end_us, start_us + min_dur)
        resolved.append(
            SrtCue(
                index=len(resolved) + 1,
                start_us=start_us,
                end_us=max(start_us + min_dur, end_us),
                text=cue.text,
            )
        )
    return resolved


def format_srt(cues: list[SrtCue]) -> str:
    parts: list[str] = []
    for idx, cue in enumerate(cues, start=1):
        clean_text = "\n".join(line.strip() for line in cue.text.splitlines() if line.strip())
        if not clean_text:
            continue
        parts.append(
            f"{idx}\n"
            f"{format_srt_timestamp(cue.start_us)} --> {format_srt_timestamp(cue.end_us)}\n"
            f"{clean_text}"
        )
    return ("\n\n".join(parts) + "\n") if parts else ""


_SPEAKER_TAG_ONLY_RE = re.compile(
    r"^(\[(?:speaker|spk|s|channel|ch)[_\-\s]*\d+\])\s*",
    re.IGNORECASE,
)


def _strip_symbols_keep_text(line: str, *, allow_speaker_prefix: bool = True) -> str:
    """Keep only text (Unicode letters, marks, digits, decimal 1,5/1.5) and strip all symbols/punctuation."""
    raw = unicodedata.normalize("NFC", str(line or "")).strip()
    if not raw:
        return ""
    spk_prefix = ""
    body = raw
    if allow_speaker_prefix:
        m = _SPEAKER_TAG_ONLY_RE.match(raw)
        if m:
            spk_prefix = f"{m.group(1)} "
            body = raw[m.end() :]
    if not body:
        return spk_prefix.rstrip()
    out_chars: list[str] = []
    n = len(body)
    for idx, ch in enumerate(body):
        cat0 = unicodedata.category(ch)[0]
        if (
            cat0 in {"L", "M", "N"}
            or ch.isspace()
            or (
                ch in {",", "."}
                and 0 < idx < n - 1
                and body[idx - 1].isdigit()
                and body[idx + 1].isdigit()
            )
        ):
            out_chars.append(ch)
        else:
            out_chars.append(" ")
    cleaned_body = " ".join("".join(out_chars).split())
    if not cleaned_body:
        return ""
    return f"{spk_prefix}{cleaned_body}"


def _strip_trailing_dot_comma(line: str) -> str:
    """Strip all punctuation and symbols on a subtitle line, keeping only text and numbers."""
    return _strip_symbols_keep_text(line, allow_speaker_prefix=True)


# ---------------------------------------------------------------------------
# Layer 1 & Layer 2: TikTok Safe Zone Geometry & Width Protection
# ---------------------------------------------------------------------------

_NARROW_CHARS = set("ilíìỉĩịjftr1.,:;!'\"`|()[]{}- ")
_WIDE_CHARS = set("mwMWĐÔƠƯĂÂÊ@%#&")


def get_tiktok_safe_zone_spec(mode: str = "tiktok_standard") -> dict[str, Any]:
    key = str(mode or "tiktok_standard").strip().lower()
    return dict(TIKTOK_SAFE_ZONE_PRESETS.get(key, TIKTOK_SAFE_ZONE_PRESETS["tiktok_standard"]))


def effective_line_max_width(style: SubtitleStyleConfig) -> float:
    """Resolve CapCut line_max_width (0.72 when TikTok width protection is ON, else 0.82)."""
    if style.line_max_width is not None:
        return round(max(0.35, min(0.95, float(style.line_max_width))), 3)
    return SAFE_LINE_MAX_WIDTH if style.safe_width_protect else DEFAULT_LINE_MAX_WIDTH


def estimate_line_visual_chars(line: str) -> float:
    """Approximate visual glyph width in average-character units (accounts for narrow/wide glyphs)."""
    total = 0.0
    for ch in str(line or ""):
        if ch in _NARROW_CHARS:
            total += 0.62
        elif ch in _WIDE_CHARS or (ch.isupper() and ch.isalpha()):
            total += 1.22
        else:
            total += 1.0
    return total


def _avg_char_width_px(style: SubtitleStyleConfig) -> float:
    font_px = max(2.0, min(40.0, float(style.size))) * CAPCUT_FONT_UNIT_PX
    bold_factor = 1.07 if style.bold else 1.0
    stroke_factor = 1.0 + min(0.08, max(0.0, float(style.border_width)) * 0.0015)
    return font_px * 0.505 * bold_factor * stroke_factor


def compute_safe_max_chars_per_line(style: SubtitleStyleConfig) -> int:
    """Compute safe max characters/line for CapCut 1080x1920 based on font_size, bold, border, and line_max_width."""
    width_ratio = effective_line_max_width(style)
    usable_px = CAPCUT_TEXT_LAYOUT_WIDTH_PX * width_ratio
    avg_char_px = max(4.0, _avg_char_width_px(style))
    raw_chars = math.floor(usable_px / avg_char_px)
    return max(8, min(48, int(raw_chars)))


def compute_position_aware_safe_chars(
    style: SubtitleStyleConfig,
    *,
    max_lines: int = 2,
) -> int:
    """
    Compute max characters/line that also stays inside TikTok left/right danger edges
    given the user's chosen offset (x_percent, y_percent), respecting CapCut's L-shaped
    right icon rail (only active below right_top_pct=42%). Never moves X/Y.
    """
    base = compute_safe_max_chars_per_line(style)
    spec = get_tiktok_safe_zone_spec(style.tiktok_safe_mode)
    center_x = 50.0 + float(style.x_percent)
    center_y = 50.0 - float(style.y_percent)
    lines = 1 if int(max_lines or 2) <= 1 else 2
    font_px = max(2.0, min(40.0, float(style.size))) * CAPCUT_FONT_UNIT_PX
    half_h_pct = ((float(lines) * font_px * 1.24) / TIKTOK_CANVAS_H) * 50.0
    right_rail_active = (center_y + half_h_pct) > float(spec.get("right_top_pct", 42.0))
    eff_right_pct = float(spec["right_pct"]) if right_rail_active else float(spec["left_pct"])
    half_clearance_pct = min(center_x - float(spec["left_pct"]), (100.0 - eff_right_pct) - center_x)
    if half_clearance_pct <= 3.0:
        return base
    max_pos_px = (half_clearance_pct * 2.0 / 100.0) * TIKTOK_CANVAS_W
    avg_char_px = max(4.0, _avg_char_width_px(style))
    # Reserve 0.8 visual-char margin to stay strictly inside left/right danger edges
    pos_chars = math.floor((max_pos_px / avg_char_px) - 0.8)
    return max(8, min(base, int(pos_chars)))


def compute_tiktok_max_segment_duration_s(
    *,
    max_lines: int = 2,
    max_line_chars: int = 28,
) -> float:
    """Compute TikTok-optimal max cue duration (seconds) automatically from line count & safe char budget."""
    lines = 1 if int(max_lines or 2) <= 1 else 2
    chars = max(8, min(48, int(max_line_chars or 28)))
    if lines == 1:
        # Punchy 1-line TikTok rhythm: 2.0s..2.8s (e.g. 20kt -> 2.0s, 31kt -> 2.6s)
        return round(max(2.0, min(2.8, chars / 12.0)), 1)
    # Balanced 2-line TikTok rhythm: 2.8s..3.5s (e.g. 20kt -> 2.9s, 31kt -> 3.5s)
    return round(max(2.8, min(3.5, (chars * 2.0) / 14.0)), 1)


def resolve_subtitle_split_budget(
    params: ElevenLabsSttParams,
    style: SubtitleStyleConfig | None = None,
) -> dict[str, Any]:
    """
    Single source of truth for auto-computing TikTok Safe Zone line width, derived segment
    budget (max_line_chars * max_lines — zero conflict!), and TikTok-optimal max duration.
    """
    eff_style = style or SubtitleStyleConfig()
    max_lines = 1 if int(getattr(params, "max_lines", 2) or 2) <= 1 else 2
    safe_line_chars = (
        compute_position_aware_safe_chars(eff_style, max_lines=max_lines)
        if eff_style.safe_width_protect
        else compute_safe_max_chars_per_line(eff_style)
    )
    if params.max_characters_per_line is not None:
        eff_line_chars = (
            min(int(params.max_characters_per_line), safe_line_chars)
            if eff_style.safe_width_protect
            else int(params.max_characters_per_line)
        )
    else:
        eff_line_chars = safe_line_chars
    eff_line_chars = max(8, int(eff_line_chars))

    # Segment char budget is strictly derived from max_line_chars * max_lines (eliminates conflicting setup)
    derived_seg_chars = eff_line_chars * max_lines
    if params.max_segment_chars is not None:
        eff_seg_chars = max(eff_line_chars, min(int(params.max_segment_chars), derived_seg_chars))
    else:
        eff_seg_chars = derived_seg_chars

    eff_dur_s = (
        float(params.max_segment_duration_s)
        if params.max_segment_duration_s is not None
        else compute_tiktok_max_segment_duration_s(
            max_lines=max_lines,
            max_line_chars=eff_line_chars,
        )
    )
    return {
        "max_lines": max_lines,
        "safe_line_chars": safe_line_chars,
        "max_line_chars": eff_line_chars,
        "max_segment_chars": eff_seg_chars,
        "max_segment_duration_s": eff_dur_s,
    }


def _line_fits_limit(line: str, limit: int) -> bool:
    """True when a line satisfies both character count and visual-glyph width limits."""
    if not limit:
        return True
    return len(line) <= limit and estimate_line_visual_chars(line) <= (limit + 0.8)


def compute_safe_y_bounds(
    style: SubtitleStyleConfig,
    *,
    line_count: int = 2,
) -> tuple[float, float]:
    """Return (min_safe_y_percent, max_safe_y_percent) for a caption of `line_count` lines."""
    spec = get_tiktok_safe_zone_spec(style.tiktok_safe_mode)
    font_px = max(2.0, min(40.0, float(style.size))) * CAPCUT_FONT_UNIT_PX
    line_h_px = font_px * 1.24
    half_h_pct = ((max(1, int(line_count)) * line_h_px) / TIKTOK_CANVAS_H) * 50.0
    # top_pct = 50 - y_percent -> center must keep [top_pct - half_h_pct, top_pct + half_h_pct] inside [top, 100-bottom]
    max_y = 50.0 - (spec["top_pct"] + half_h_pct)
    min_y = 50.0 - ((100.0 - spec["bottom_pct"]) - half_h_pct)
    return (round(max(-50.0, min(50.0, min_y)), 1), round(max(-50.0, min(50.0, max_y)), 1))


def analyze_cue_tiktok_safety(
    text: str,
    style: SubtitleStyleConfig,
    *,
    max_chars_override: int | None = None,
    max_lines: int = 2,
) -> dict[str, Any]:
    """Check one caption cue against TikTok 1080x1920 danger zones (top/bottom/left/right) and line limits."""
    spec = get_tiktok_safe_zone_spec(style.tiktok_safe_mode)
    max_lines_lim = 1 if int(max_lines or 2) <= 1 else 2
    safe_max_chars = (
        compute_position_aware_safe_chars(style, max_lines=max_lines_lim)
        if style.safe_width_protect
        else compute_safe_max_chars_per_line(style)
    )
    lines = [ln.strip() for ln in str(text or "").splitlines() if ln.strip()]
    if not lines:
        return {
            "safe": True,
            "width_safe": True,
            "position_safe": True,
            "x_position_danger": False,
            "y_position_danger": False,
            "line_count": 0,
            "max_lines": max_lines_lim,
            "longest_line_chars": 0,
            "safe_max_chars": safe_max_chars,
            "effective_char_limit": max(8, safe_max_chars),
            "reasons": [],
            "danger_edges": [],
        }

    char_limit = (
        min(safe_max_chars, int(max_chars_override))
        if (style.safe_width_protect and max_chars_override)
        else (safe_max_chars if style.safe_width_protect else int(max_chars_override or safe_max_chars))
    )
    char_limit = max(8, char_limit)

    avg_char_px = _avg_char_width_px(style)
    longest_chars = max(len(ln) for ln in lines)
    max_visual_chars = max(estimate_line_visual_chars(ln) for ln in lines)
    est_width_pct = min(100.0, ((max_visual_chars * avg_char_px) / TIKTOK_CANVAS_W) * 100.0)

    font_px = max(2.0, min(40.0, float(style.size))) * CAPCUT_FONT_UNIT_PX
    total_height_pct = ((len(lines) * font_px * 1.24) / TIKTOK_CANVAS_H) * 100.0

    center_x = 50.0 + float(style.x_percent)
    center_y = 50.0 - float(style.y_percent)
    left_edge = center_x - (est_width_pct / 2.0)
    right_edge = center_x + (est_width_pct / 2.0)
    top_edge = center_y - (total_height_pct / 2.0)
    bottom_edge = center_y + (total_height_pct / 2.0)
    right_rail_active = bottom_edge > float(spec.get("right_top_pct", 42.0))
    eff_right_pct = float(spec["right_pct"]) if right_rail_active else float(spec["left_pct"])

    reasons: list[str] = []
    danger_edges: list[str] = []

    char_overflow = longest_chars > char_limit
    visual_overflow = max_visual_chars > (char_limit + 0.8)
    width_overflow = char_overflow or visual_overflow
    too_many_lines = len(lines) > max_lines_lim

    if char_overflow:
        reasons.append(f"Dòng dài {longest_chars}/{char_limit} ký tự")
    elif visual_overflow:
        reasons.append(f"Chữ rộng/in hoa ({max_visual_chars:.0f}/{char_limit} đơn vị)")
    if too_many_lines:
        reasons.append(f"{len(lines)} dòng (> {max_lines_lim} dòng)")
    if left_edge < spec["left_pct"]:
        danger_edges.append("left")
        reasons.append(f"Chạm lề trái ({spec['left_pct']:.0f}%)")
    if right_edge > (100.0 - eff_right_pct):
        danger_edges.append("right")
        if right_rail_active:
            reasons.append(f"Đè vùng nút phải ({spec['right_pct']:.0f}%)")
        else:
            reasons.append(f"Chạm lề phải ({eff_right_pct:.0f}%)")
    if top_edge < spec["top_pct"]:
        danger_edges.append("top")
        reasons.append(f"Đè vùng trên ({spec['top_pct']:.0f}%)")
    if bottom_edge > (100.0 - spec["bottom_pct"]):
        danger_edges.append("bottom")
        reasons.append(f"Đè vùng đáy ({spec['bottom_pct']:.0f}%)")

    x_position_danger = (
        center_x < (spec["left_pct"] + 3.0)
        or center_x > (100.0 - eff_right_pct - 3.0)
    )
    y_position_danger = any(e in {"top", "bottom"} for e in danger_edges)
    position_safe = not (y_position_danger or x_position_danger)
    horiz_overflow = (not x_position_danger) and any(e in {"left", "right"} for e in danger_edges)
    width_safe = not (width_overflow or too_many_lines or horiz_overflow)

    return {
        "safe": bool(width_safe and position_safe),
        "width_safe": width_safe,
        "position_safe": position_safe,
        "x_position_danger": x_position_danger,
        "y_position_danger": y_position_danger,
        "line_count": len(lines),
        "max_lines": max_lines_lim,
        "longest_line_chars": longest_chars,
        "safe_max_chars": safe_max_chars,
        "effective_char_limit": char_limit,
        "est_width_pct": round(est_width_pct, 1),
        "est_height_pct": round(total_height_pct, 1),
        "reasons": reasons,
        "danger_edges": danger_edges,
    }


def analyze_srt_tiktok_safety(
    srt_text: str,
    style: SubtitleStyleConfig,
    *,
    max_chars_override: int | None = None,
    max_lines: int = 2,
) -> dict[str, Any]:
    """Aggregate Layer 4 TikTok Safe Zone audit across every cue in an SRT."""
    cues = parse_srt(srt_text)
    spec = get_tiktok_safe_zone_spec(style.tiktok_safe_mode)
    max_lines_lim = 1 if int(max_lines or 2) <= 1 else 2
    safe_max_chars = (
        compute_position_aware_safe_chars(style, max_lines=max_lines_lim)
        if style.safe_width_protect
        else compute_safe_max_chars_per_line(style)
    )
    min_safe_y, max_safe_y = compute_safe_y_bounds(style, line_count=max_lines_lim)

    safe_count = 0
    width_issue_count = 0
    position_issue_count = 0
    multiline_issue_count = 0
    flagged_indices: list[int] = []
    cue_reports: list[dict[str, Any]] = []

    for cue in cues:
        rep = analyze_cue_tiktok_safety(
            cue.text,
            style,
            max_chars_override=max_chars_override,
            max_lines=max_lines_lim,
        )
        if rep["safe"]:
            safe_count += 1
        else:
            flagged_indices.append(cue.index)
        if not rep["width_safe"]:
            width_issue_count += 1
        if not rep["position_safe"]:
            position_issue_count += 1
        if rep["line_count"] > max_lines_lim:
            multiline_issue_count += 1
        cue_reports.append({"index": cue.index, **rep})

    total = len(cues)
    return {
        "mode": spec["mode"],
        "mode_label": spec["label"],
        "max_lines": max_lines_lim,
        "safe_zone_enabled": bool(style.tiktok_safe_zone),
        "safe_width_protect": bool(style.safe_width_protect),
        "line_max_width": effective_line_max_width(style),
        "safe_max_chars_per_line": safe_max_chars,
        "safe_y_min": min_safe_y,
        "safe_y_max": max_safe_y,
        "total_cues": total,
        "safe_cues": safe_count,
        "unsafe_cues": total - safe_count,
        "width_issue_cues": width_issue_count,
        "position_issue_cues": position_issue_count,
        "multiline_issue_cues": multiline_issue_count,
        "all_safe": total > 0 and safe_count == total,
        "flagged_indices": flagged_indices[:30],
        "cues": cue_reports,
    }


# ---------------------------------------------------------------------------
# Layer 3: Smart Vietnamese Splitter + Balanced 2-Line Wrapper
# ---------------------------------------------------------------------------

_VI_PUNCT_STRIP_RE = re.compile(r"^[\s.,!?;:…\"'()\[\]«»“”‘’\-—]+|[\s.,!?;:…\"'()\[\]«»“”‘’\-—]+$")
_SENTENCE_END_RE = re.compile(r"[.!?…]+[\"'”’)\]]*$")
_CLAUSE_PUNCT_RE = re.compile(r"[,;:]+[\"'”’)\]]*$")
_INNER_COMMA_RE = re.compile(r"(?<!\d)[,;]+(?!\d)")
_DANGLING_DASH_RE = re.compile(r"\s*[-–—]+$")

# Multi-word Vietnamese discourse / clause starters (break BEFORE these)
_VI_MULTI_STARTERS: tuple[tuple[str, ...], ...] = (
    ("nói", "chung", "là"),
    ("ngày", "hôm", "nay"),
    ("lý", "do", "tại"),
    ("nhưng", "mà"),
    ("bởi", "vậy"),
    ("nói", "chung"),
    ("cho", "nên"),
    ("thế", "nên"),
    ("trời", "ơi"),
    ("có", "gì"),
    ("để", "em"),
    ("để", "anh"),
    ("để", "chị"),
    ("tại", "vì"),
    ("vì", "vậy"),
    ("ở", "đây"),
    ("lý", "do"),
    ("còn", "cái"),
    ("còn", "bản"),
    ("còn", "tới"),
    ("còn", "mấy"),
    ("còn", "nếu"),
    ("xong", "rồi"),
    ("sau", "đó"),
    ("thật", "ra"),
    ("thực", "ra"),
    ("tức", "là"),
    ("nghĩa", "là"),
    ("vậy", "nên"),
    ("vậy", "thì"),
    ("nếu", "mà"),
    ("nếu", "như"),
    ("khi", "mà"),
    ("lúc", "mà"),
    ("nhiều", "khi"),
    ("đúng", "rồi"),
    ("hông", "biết"),
    ("không", "biết"),
    ("ý", "em"),
    ("ý", "anh"),
    ("ý", "chị"),
)

_VI_SINGLE_STARTERS: frozenset[str] = frozenset(
    {
        "nhưng",
        "còn",
        "chứ",
        "đó",
        "đây",
        "nè",
        "nếu",
        "khi",
        "vì",
        "nên",
        "xong",
        "tuy",
        "hoặc",
        "hay",
        "vừa",
    }
)

# Tier 1: Strict atomic Vietnamese 2-word compounds (must NOT be torn across line wraps or tiny-gap cue boundaries)
_VI_STRICT_COMPOUNDS: frozenset[tuple[str, str]] = frozenset(
    {
        ("mấy", "chị"),
        ("mấy", "bạn"),
        ("mấy", "anh"),
        ("mấy", "cô"),
        ("mấy", "em"),
        ("cẩm", "thạch"),
        ("trong", "lý"),
        ("lý", "tím"),
        ("lý", "do"),
        ("tại", "sao"),
        ("bản", "hẹ"),
        ("bản", "đũa"),
        ("chiếc", "hẹ"),
        ("chiếc", "đũa"),
        ("hôm", "nay"),
        ("bây", "giờ"),
        ("nhiều", "khi"),
        ("lúc", "nào"),
        ("như", "vậy"),
        ("y", "chang"),
        ("tự", "nhiên"),
        ("thiên", "nhiên"),
        ("nhân", "tạo"),
        ("thạch", "anh"),
        ("kim", "cương"),
        ("độ", "cứng"),
        ("nói", "chung"),
        ("công", "chuyện"),
        ("bà", "già"),
        ("bông", "nở"),
        ("lang", "ben"),
        ("màu", "táo"),
        ("màu", "tím"),
        ("màu", "xanh"),
        ("cảm", "giác"),
        ("cá", "tính"),
        ("đánh", "giá"),
        ("thướt", "tha"),
        ("hợp", "lý"),
        ("chí", "phèo"),
        ("người", "ta"),
        ("chữ", "thơ"),
        ("chế", "tác"),
        ("số", "lượng"),
        ("chất", "lượng"),
        ("tóc", "vàng"),
        ("phụ", "đề"),
        ("vòng", "tay"),
        ("trang", "sức"),
        ("vàng", "18k"),
        ("đá", "quý"),
        ("đặc", "biệt"),
        ("hoàn", "toàn"),
        ("chính", "hãng"),
        ("sản", "phẩm"),
        ("khách", "hàng"),
        ("thương", "hiệu"),
        ("giá", "trị"),
        ("kích", "thước"),
        ("thiết", "kế"),
        ("phong", "thủy"),
        ("mẫu", "mã"),
        ("bảo", "hành"),
        ("cam", "kết"),
        ("tinh", "tế"),
        ("sang", "trọng"),
        ("cao", "cấp"),
        ("xuất", "sắc"),
        ("tuyệt", "vời"),
        ("dễ", "thương"),
        ("thời", "trang"),
        ("đơn", "giản"),
        ("cẩn", "thận"),
        ("chắc", "chắn"),
        ("rõ", "ràng"),
        ("chính", "xác"),
        ("thực", "tế"),
        ("thật", "sự"),
        ("thiệt", "sự"),
        ("mọi", "người"),
        ("tất", "cả"),
        ("bao", "nhiêu"),
        ("nguyên", "chất"),
        ("kiểm", "định"),
        ("đặt", "hàng"),
        ("giao", "hàng"),
        ("mua", "hàng"),
        ("bán", "hàng"),
        ("nhắn", "tin"),
        ("liên", "hệ"),
        ("tư", "vấn"),
        ("hỗ", "trợ"),
        ("ưu", "đãi"),
        ("khuyến", "mãi"),
        ("miễn", "phí"),
        ("trực", "tiếp"),
        ("chi", "tiết"),
        ("cảm", "ơn"),
        ("xin", "chào"),
        ("trời", "ơi"),
        ("má", "ơi"),
    }
)

# Tier 2: Tight Vietnamese phrase/modifier bigrams (penalize splitting, but yield to Tier 1 atomic compounds)
_VI_SOFT_BIGRAMS: frozenset[tuple[str, str]] = frozenset(
    {
        ("mấy", "bà"),
        ("mấy", "chiếc"),
        ("mấy", "cái"),
        ("mấy", "điểm"),
        ("nhưng", "mà"),
        ("bởi", "vậy"),
        ("cho", "nên"),
        ("thế", "nên"),
        ("thiệt", "là"),
        ("quá", "là"),
        ("đẹp", "hơn"),
        ("đẹp", "bằng"),
        ("không", "có"),
        ("không", "bằng"),
        ("giống", "như"),
        ("ở", "đây"),
        ("mẹ", "em"),
        ("ý", "em"),
        ("của", "em"),
        ("của", "chị"),
        ("với", "lại"),
        ("có", "duyên"),
        ("mỗi", "người"),
        ("mỗi", "gu"),
        ("từ", "từ"),
        ("nhẹ", "nhẹ"),
        ("sao", "sao"),
        ("bông", "bông"),
        ("bong", "bong"),
        ("một", "vẻ"),
        ("một", "lô"),
        ("một", "chiếc"),
        ("một", "cái"),
        ("mỗi", "cái"),
        ("em", "thấy"),
        ("anh", "thấy"),
        ("chị", "thấy"),
        ("cái", "này"),
        ("cái", "lô"),
        ("chiếc", "này"),
        ("em", "đang"),
        ("lô", "này"),
    }
)

# Combined Vietnamese compound / tightly bound bigrams
_VI_KEEP_BIGRAMS: frozenset[tuple[str, str]] = _VI_STRICT_COMPOUNDS | _VI_SOFT_BIGRAMS

# Bound prefixes / classifiers / auxiliaries / transitive verbs that should not dangle at line/cue end
_VI_BOUND_PREFIXES: frozenset[str] = frozenset(
    {
        "mấy",
        "một",
        "hai",
        "ba",
        "bốn",
        "năm",
        "sáu",
        "bảy",
        "tám",
        "chín",
        "mười",
        "nhiều",
        "mỗi",
        "cả",
        "những",
        "các",
        "cái",
        "chiếc",
        "con",
        "bản",
        "lô",
        "màu",
        "viên",
        "hạt",
        "vòng",
        "nhẫn",
        "dây",
        "mặt",
        "bộ",
        "độ",
        "bên",
        "ở",
        "tại",
        "về",
        "cho",
        "của",
        "với",
        "từ",
        "đến",
        "tới",
        "bằng",
        "như",
        "rất",
        "quá",
        "hơi",
        "khá",
        "không",
        "chưa",
        "đang",
        "đã",
        "sẽ",
        "vừa",
        "mới",
        "cũng",
        "vẫn",
        "cứ",
        "thiệt",
        "cực",
        "siêu",
        "và",
        "hay",
        "hoặc",
        "là",
        "thì",
        "có",
        "để",
        "em",
        "nó",
    }
)

# Sentence-final Vietnamese particles that should never start a cue or stand alone on line 2
_VI_FINAL_PARTICLES: frozenset[str] = frozenset(
    {
        "á",
        "à",
        "ạ",
        "nha",
        "nhé",
        "nhỉ",
        "nè",
        "nà",
        "ơi",
        "luôn",
        "rồi",
        "đâu",
        "chứ",
        "hả",
        "vậy",
        "nữa",
        "thôi",
        "ha",
        "hen",
        "nghen",
        "nghe",
        "đi",
        "đấy",
        "ấy",
        "kìa",
        "giùm",
        "cái",
        "nhá",
    }
)

# Pure functional words where even 2x consecutive stutter ("nó, nó" / "cái cái") is collapsed to 1
_VI_STUTTER_SINGLE_WORDS: frozenset[str] = frozenset(
    {
        "nó",
        "là",
        "cái",
        "thì",
        "mà",
        "cũng",
        "vẫn",
        "cứ",
        "kiểu",
        "còn",
        "nhưng",
        "để",
        "của",
        "với",
        "cho",
        "ở",
        "tại",
        "khi",
        "nếu",
    }
)


_VI_SYLLABLE_RE = re.compile(
    r"^(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdđghklmnpqrstvx])?"
    r"[aàáảãạăằắẳẵặâầấẩẫậeèéẻẽẹêềếểễệiìíỉĩịoòóỏõọôồốổỗộơờớởỡợuùúủũụưừứửữựyỳýỷỹỵ]{1,3}"
    r"(?:ch|ng|nh|[cmnpt])?$"
)

# Prepositions / auxiliaries that cannot terminate a Vietnamese sentence right before
# a single-syllable proper noun (e.g. "của Mỹ", "từ Nhật", "bên Hàn", "ở Mỹ", "với Lan").
_VI_STRICT_NON_FINAL: frozenset[str] = frozenset(
    {
        "của",
        "tại",
        "từ",
        "về",
        "bên",
        "ở",
        "cho",
        "với",
        "đến",
        "tới",
        "bằng",
        "như",
        "và",
        "hoặc",
        "rất",
        "hơi",
        "khá",
        "đang",
        "đã",
        "sẽ",
        "vừa",
        "vẫn",
        "cứ",
        "siêu",
        "cực",
    }
)

# Unambiguous sentence-final particles (excludes active verbs/classifiers like 'đi', 'cái', 'nghe')
_VI_UNAMBIGUOUS_FINAL_PARTICLES: frozenset[str] = _VI_FINAL_PARTICLES - {"đi", "cái", "nghe"}

# Vietnamese kinship titles that often precede a personal name + vocative 'ơi' (e.g. 'chị\nLan ơi')
_VI_KINSHIP_TITLES: frozenset[str] = frozenset(
    {"anh", "chị", "em", "cô", "chú", "bác", "ông", "bà", "bạn", "bé", "con"}
)


def _strip_edge_punct(word: str) -> str:
    return _VI_PUNCT_STRIP_RE.sub("", str(word or ""))


def _starts_with_upper(word: str) -> bool:
    raw = _strip_edge_punct(word)
    return bool(raw and raw[0].isupper())


def _starts_with_lower(word: str) -> bool:
    raw = _strip_edge_punct(word)
    return bool(raw and raw[0].islower())


def _vi_norm_word(word: str) -> str:
    return _strip_edge_punct(word).casefold()


def _is_number_token(word: str) -> bool:
    norm = _vi_norm_word(word)
    return bool(norm) and bool(re.fullmatch(r"\d+(?:[.,]\d+)?%?", norm))


def _is_vi_strict_compound(
    w_left: str,
    w_right: str,
    *,
    extra_strict_pairs: frozenset[tuple[str, str]] | None = None,
) -> bool:
    if _SENTENCE_END_RE.search(w_left) or _CLAUSE_PUNCT_RE.search(w_left):
        return False
    nl = _vi_norm_word(w_left)
    nr = _vi_norm_word(w_right)
    if not nl or not nr:
        return False
    if (nl, nr) in _VI_STRICT_COMPOUNDS:
        return True
    if extra_strict_pairs and (nl, nr) in extra_strict_pairs:
        return True
    # Number + unit/classifier ("5 chiếc", "9 điểm", "18 karat", "15 Triệu")
    if _is_number_token(nl) and len(nr) <= 8:
        return True
    # Reduplicated Vietnamese pairs ("nhẹ nhẹ", "sao sao", "từ từ", "trong trong")
    return bool(nl == nr and len(nl) <= 7)


def _is_vi_indivisible_pair(
    w_left: str,
    w_right: str,
    *,
    extra_strict_pairs: frozenset[tuple[str, str]] | None = None,
) -> bool:
    if _SENTENCE_END_RE.search(w_left) or _CLAUSE_PUNCT_RE.search(w_left):
        return False
    if _is_vi_strict_compound(w_left, w_right, extra_strict_pairs=extra_strict_pairs):
        return True
    nl = _vi_norm_word(w_left)
    nr = _vi_norm_word(w_right)
    return bool(nl and nr and (nl, nr) in _VI_SOFT_BIGRAMS)


def _lines_tear_strict_compound(
    lines: list[str],
    *,
    extra_strict_pairs: frozenset[tuple[str, str]] | None = None,
) -> bool:
    """True when a 2-line caption splits a Tier-1 strict Vietnamese compound or multi-word keyterm across the line break."""
    if len(lines) != 2:
        return False
    w1 = lines[0].split()
    w2 = lines[1].split()
    if not w1 or not w2:
        return False
    return _is_vi_strict_compound(w1[-1], w2[0], extra_strict_pairs=extra_strict_pairs)


def _starts_vi_clause(words: list[str], idx: int) -> int:
    """Return starter strength (>0) if words[idx:] begins a Vietnamese discourse/clause starter."""
    if idx <= 0 or idx >= len(words):
        return 0
    norms = [_vi_norm_word(words[j]) for j in range(idx, min(len(words), idx + 3))]
    for phrase in _VI_MULTI_STARTERS:
        plen = len(phrase)
        if len(norms) >= plen and tuple(norms[:plen]) == phrase:
            return 2
    if norms and norms[0] in _VI_SINGLE_STARTERS:
        return 1
    return 0


def _begins_capitalized_vi_starter(words: list[str]) -> bool:
    """True when a cue starts with a capitalized Vietnamese discourse starter (e.g. 'Nhưng mà', 'Bởi vậy')."""
    if not words or not _starts_with_upper(words[0]):
        return False
    norms = [_vi_norm_word(words[j]) for j in range(min(len(words), 3))]
    return any(len(norms) >= len(p) and tuple(norms[: len(p)]) == p for p in _VI_MULTI_STARTERS)


def _is_vi_sentence_boundary_between(prev_w: str, next_words: list[str]) -> bool:
    """
    True when `prev_w` is followed across a newline or cue boundary by a capitalized Vietnamese
    sentence start (while protecting proper noun chains, ALL-CAPS captions/acronyms, CamelCase
    brands, number+unit pairs, strict compounds, and foreign proper nouns like Taipei/Mohs/Sunny).
    """
    if not prev_w or not next_words:
        return False
    w0 = next_words[0]
    raw_w0 = _strip_edge_punct(w0)
    if not raw_w0 or not raw_w0[0].isupper():
        return False

    # Explicit sentence-ending punctuation ALWAYS marks a boundary even after proper nouns ("Taipei. Nhìn...")
    if _SENTENCE_END_RE.search(prev_w):
        return True

    prev_raw = _strip_edge_punct(prev_w)
    prev_norm = prev_raw.casefold()
    n0 = raw_w0.casefold()
    if not prev_norm or not n0:
        return False

    # Never split an atomic compound or number+unit across a newline ("15\nTriệu đồng", "cẩm\nThạch")
    if _is_vi_strict_compound(prev_w, w0):
        return False

    # Protect ALL-CAPS captions/acronyms/codes ("MÀU ĐỎ\nĐẸP", "TISO", "VIP") and CamelCase brands ("CapCut", "TikTok")
    if n0 != "ok" and len(raw_w0) >= 2 and any(ch.isupper() for ch in raw_w0[1:]):
        return False

    # Handle capitalized prev_w carefully: protect proper-noun chains ("Nguyễn Văn\nAn", "Sunny\nGems")
    # and ALL-CAPS captions, while still splitting after "OK", ALL-CAPS acronyms ("TISO\nChứ em"),
    # or foreign proper nouns followed by a Vietnamese sentence ("Taipei\nNhưng mà đẹp").
    if prev_raw[0].isupper():
        prev_is_all_caps = len(prev_raw) >= 2 and prev_raw.isupper()
        if prev_is_all_caps and len(next_words) >= 2:
            raw_w1 = _strip_edge_punct(next_words[1])
            if raw_w1 and len(raw_w1) >= 2 and raw_w1.isupper():
                return False
        if prev_norm == "ok" or prev_is_all_caps:
            pass
        elif not _VI_SYLLABLE_RE.fullmatch(prev_norm):
            if _begins_capitalized_vi_starter(next_words) or n0 == "ok":
                return True
            return bool(
                _VI_SYLLABLE_RE.fullmatch(n0)
                and len(next_words) >= 2
                and _starts_with_lower(next_words[1])
            )
        else:
            return bool(n0 == "ok" or _begins_capitalized_vi_starter(next_words))

    if _begins_capitalized_vi_starter(next_words):
        return True

    if n0 == "ok":
        return True

    # Protect multi-word proper noun chains ("Việt Nam", "Sunny Gems", "Hà Nội", "Anh Tuấn")
    # unless prev_w is an unambiguous sentence-final particle (never active verbs/classifiers like 'đi', 'cái', 'nghe')
    if len(next_words) >= 2 and _starts_with_upper(next_words[1]):
        return prev_norm in _VI_UNAMBIGUOUS_FINAL_PARTICLES

    # Protect foreign / non-Vietnamese proper nouns ("Taipei", "Mohs", "Sunny", "Brazil", "Shopee", "Jadeite")
    if not _VI_SYLLABLE_RE.fullmatch(n0):
        return False

    # Protect kinship + personal name + vocative 'ơi' ("chị\nLan ơi", "anh\nTú ơi")
    if (
        prev_norm in _VI_KINSHIP_TITLES
        and len(next_words) >= 2
        and _vi_norm_word(next_words[1]) == "ơi"
        and n0 not in _VI_SINGLE_STARTERS
    ):
        return False

    # Protect single-syllable proper nouns after strict non-final prepositions ("của Mỹ", "từ Nhật", "ở Mỹ", "với Lan")
    return not (prev_norm in _VI_STRICT_NON_FINAL and n0 not in _VI_SINGLE_STARTERS)


def _clean_inner_punctuation_line(line: str) -> str:
    """Clean distracting mid-clause commas/semicolons & trailing cutoff dashes while keeping numbers like 1,5."""
    s = _INNER_COMMA_RE.sub("", str(line or ""))
    s = _DANGLING_DASH_RE.sub("", s)
    return " ".join(s.split())


_SPEAKER_PREFIX_RE = re.compile(r"^(\[[^\]]{1,40}\])\s*")


def _extract_speaker_prefix(text: str) -> tuple[str, str]:
    """Split a leading speaker/channel tag like '[speaker_0] ' from caption body."""
    s = str(text or "").lstrip()
    m = _SPEAKER_PREFIX_RE.match(s)
    if not m:
        return "", s
    return m.group(1), s[m.end() :]


# ---------------------------------------------------------------------------
# Keyterm Reconciliation & Canonical Capitalization Engine
# ---------------------------------------------------------------------------

_VI_NON_LEVEL_TONE_MARKS: frozenset[str] = frozenset(
    {"\u0300", "\u0301", "\u0303", "\u0309", "\u0323"}
)
_TOKEN_EDGE_PUNCT_RE = re.compile(
    r"^([\s.,!?;:…\"'()\[\]«»“”‘’\-—]*)(.*?)([\s.,!?;:…\"'()\[\]«»“”‘’\-—]*)$"
)
_SPEAKER_TOKEN_RE = re.compile(r"^\[[^\]]{1,40}\]$")
_KEYTERM_BOUNDARY_STOPWORDS: frozenset[str] = frozenset(
    {
        "là",
        "của",
        "với",
        "cho",
        "một",
        "hai",
        "ba",
        "bốn",
        "năm",
        "cái",
        "chiếc",
        "này",
        "kia",
        "đó",
        "đây",
        "rất",
        "quá",
        "hơi",
        "khá",
        "đẹp",
        "xinh",
        "nha",
        "nhé",
        "nhỉ",
        "ơi",
        "luôn",
        "ạ",
        "à",
        "á",
        "nè",
        "thì",
        "mà",
        "và",
        "hay",
        "hoặc",
        "nhưng",
        "không",
        "chưa",
        "đang",
        "đã",
        "sẽ",
        "vừa",
        "vẫn",
        "cũng",
        "có",
        "về",
        "ở",
        "tại",
        "từ",
        "đến",
        "tới",
        "bên",
        "trong",
        "ngoài",
        "trên",
        "dưới",
        "em",
        "anh",
        "chị",
        "bạn",
        "mấy",
        "người",
        "nó",
        "mình",
        "tôi",
        "mới",
        "mốt",
        "món",
        "mỗi",
        "nhiều",
        "được",
        "rồi",
        "nữa",
        "thôi",
        "vậy",
        "sao",
        "như",
        "khi",
        "nếu",
        "vì",
        "nên",
        "còn",
        "để",
        "bằng",
        "lắm",
        "giá",
        "màu",
        "bản",
        "bán",
        "mua",
        "đeo",
        "nhìn",
        "xem",
        "thấy",
    }
)


_VI_SYLLABLE_PARTS_RE = re.compile(
    r"^(ngh|ng|nh|ch|gh|gi(?=[aàáảãạăằắẳẵặâầấẩẫậeèéẻẽẹêềếểễệoòóỏõọôồốổỗộơờớởỡợuùúủũụưừứửữựyỳýỷỹỵ])|"
    r"kh|ph|qu(?=[aàáảãạăằắẳẵặâầấẩẫậeèéẻẽẹêềếểễệiìíỉĩịoòóỏõọôồốổỗộơờớởỡợyỳýỷỹỵ])|th|tr|[bcdđghklmnpqrstvx])?"
    r"([aàáảãạăằắẳẵặâầấẩẫậeèéẻẽẹêềếểễệiìíỉĩịoòóỏõọôồốổỗộơờớởỡợuùúủũụưừứửữựyỳýỷỹỵ]{1,3})"
    r"(ch|ng|nh|[cmnpt])?$"
)
_VI_CONFUSABLE_ONSETS: frozenset[frozenset[str]] = frozenset(
    {
        frozenset({"tr", "ch"}),
        frozenset({"d", "gi"}),
        frozenset({"d", "r"}),
        frozenset({"gi", "r"}),
        frozenset({"s", "x"}),
        frozenset({"l", "n"}),
        frozenset({"c", "k"}),
        frozenset({"g", "gh"}),
        frozenset({"ng", "ngh"}),
    }
)
_VI_CONFUSABLE_CODAS: frozenset[frozenset[str]] = frozenset(
    {
        frozenset({"n", "ng"}),
        frozenset({"t", "c"}),
        frozenset({"nh", "n"}),
        frozenset({"ch", "t"}),
        frozenset({"ch", "c"}),
    }
)
_VI_CONFUSABLE_VOWELS: frozenset[frozenset[str]] = frozenset(
    {
        frozenset({"â", "ơ"}),
        frozenset({"a", "ă"}),
        frozenset({"a", "â"}),
        frozenset({"ă", "â"}),
        frozenset({"o", "ô"}),
        frozenset({"o", "ơ"}),
        frozenset({"ô", "ơ"}),
        frozenset({"e", "ê"}),
        frozenset({"u", "ư"}),
        frozenset({"i", "y"}),
    }
)


def _strip_vi_diacritics(text: str) -> str:
    nfd = unicodedata.normalize("NFD", str(text or ""))
    stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d").replace("Đ", "D").casefold()


def _has_non_level_vi_tone(word: str) -> bool:
    nfd = unicodedata.normalize("NFD", str(word or ""))
    return any(ch in _VI_NON_LEVEL_TONE_MARKS for ch in nfd)


def _extract_vi_tone_and_notone(text: str) -> tuple[str, str]:
    nfd = unicodedata.normalize("NFD", str(text or "").casefold())
    tone = ""
    kept: list[str] = []
    for ch in nfd:
        if ch in _VI_NON_LEVEL_TONE_MARKS:
            tone = ch
        else:
            kept.append(ch)
    return tone, unicodedata.normalize("NFC", "".join(kept))


def _split_vi_syllable_parts(word: str) -> tuple[str, str, str, str, str, str] | None:
    """Return (onset, vowel_full, coda, vowel_notone, tone, rhyme_base) for a valid Vietnamese syllable."""
    cf = unicodedata.normalize("NFC", str(word or "")).casefold()
    m = _VI_SYLLABLE_PARTS_RE.fullmatch(cf)
    if not m:
        return None
    onset = m.group(1) or ""
    vowel_full = m.group(2) or ""
    coda = m.group(3) or ""
    tone, vowel_notone = _extract_vi_tone_and_notone(vowel_full)
    rhyme_base = _strip_vi_diacritics(vowel_full + coda)
    return onset, vowel_full, coda, vowel_notone, tone, rhyme_base


def _vi_diacritic_variant_compatible(w_raw: str, k_raw: str) -> bool:
    """True when two same-base Vietnamese syllables differ only in tone OR vowel-quality (or input is unaccented)."""
    w_cf = unicodedata.normalize("NFC", str(w_raw or "")).casefold()
    k_cf = unicodedata.normalize("NFC", str(k_raw or "")).casefold()
    if w_cf == k_cf:
        return True
    w_b = _strip_vi_diacritics(w_cf)
    if w_cf == w_b:
        return True
    p_w = _split_vi_syllable_parts(w_cf)
    p_k = _split_vi_syllable_parts(k_cf)
    if p_w is None or p_k is None:
        return True
    _o1, _vf1, _c1, vn1, t1, _rb1 = p_w
    _o2, _vf2, _c2, vn2, t2, _rb2 = p_k
    # Reject simultaneous different vowel quality AND different tone (e.g. "trắng" vs "tràng", "đỏ" vs "đồ")
    return vn1 == vn2 or t1 == t2


def _vi_syllables_phonetically_confusable(w_raw: str, k_raw: str, *, phrase_len: int) -> bool:
    """True when two distinct Vietnamese syllables are a plausible STT phonetic confusion inside a multi-word keyterm."""
    p_w = _split_vi_syllable_parts(w_raw)
    p_k = _split_vi_syllable_parts(k_raw)
    if p_w is None or p_k is None:
        return False
    o1, vf1, c1, vn1, t1, rb1 = p_w
    o2, vf2, c2, vn2, t2, rb2 = p_k
    # 1. Confusable Vietnamese onset pair (tr/ch, d/gi/r, s/x, l/n, c/k) with identical base rhyme ("chầm"/"trầm", "giây"/"dây")
    if rb1 == rb2 and frozenset({o1, o2}) in _VI_CONFUSABLE_ONSETS:
        return True
    # 2. Same onset + same base vowel + confusable VI coda (-t/-c, -n/-ng, -nh/-n, -ch/-t) ("bạt"/"bạc", "vàn"/"vàng")
    if o1 == o2 and _strip_vi_diacritics(vf1) == _strip_vi_diacritics(vf2) and frozenset({c1, c2}) in _VI_CONFUSABLE_CODAS:
        return True
    # 3. Same onset + same coda + same tone + close Vietnamese vowel pair ("sân"/"sơn", "tóc"/"tốc", "đũa"/"đưa")
    if o1 == o2 and c1 == c2 and t1 == t2 and frozenset({vn1, vn2}) in _VI_CONFUSABLE_VOWELS:
        return True
    # 4. Exact identical full rhyme (vowel + tone + coda, e.g. "bóc"/"tóc") on >= 3-word phrase with 1-char onset diff
    return bool(
        phrase_len >= 3
        and vf1 == vf2
        and c1 == c2
        and _damerau_levenshtein(o1, o2) <= 1
    )


def _phonetic_key_vi_en(text: str) -> str:
    """Compact VI/EN phonetic signature for catching STT look-alikes & loanword spellings."""
    s = re.sub(r"[^a-z0-9]", "", _strip_vi_diacritics(text))
    if not s:
        return ""
    s = s.replace("pph", "f").replace("ph", "f").replace("gh", "g").replace("kh", "k").replace("qu", "kw")
    s = s.replace("ck", "k").replace("sh", "s").replace("th", "t")
    s = s.replace("oh", "o").replace("ee", "i").replace("oo", "u").replace("ou", "u")
    s = s.replace("ei", "ai").replace("ey", "ai").replace("ay", "ai")
    s = re.sub(r"c(?=[eiy])", "s", s)
    s = s.replace("c", "k").replace("x", "s").replace("z", "s").replace("y", "i")
    s = re.sub(r"([a-z])\1+", r"\1", s)
    # Gemstone / mineral suffixes: '-ite' -> '/ait/' (Moissanite -> moisanait), '-ire' -> '/ia/' (Sapphire -> safia)
    if len(s) >= 6 and s.endswith("ite") and not s.endswith("aite"):
        s = s[:-3] + "ait"
    elif len(s) >= 6 and s.endswith("ire"):
        s = s[:-3] + "ia"
    elif len(s) >= 4 and s.endswith("e") and s[-2] not in "aeiou":
        s = s[:-1]
    return s


def _damerau_levenshtein(a: str, b: str) -> int:
    """Optimal string alignment (Damerau-Levenshtein) distance."""
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    prev2: list[int] | None = None
    prev1 = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        ai = a[i - 1]
        for j in range(1, lb + 1):
            cost = 0 if ai == b[j - 1] else 1
            best = min(
                prev1[j] + 1,
                cur[j - 1] + 1,
                prev1[j - 1] + cost,
            )
            if (
                prev2 is not None
                and i > 1
                and j > 1
                and ai == b[j - 2]
                and a[i - 2] == b[j - 1]
            ):
                best = min(best, prev2[j - 2] + cost)
            cur[j] = best
        prev2 = prev1
        prev1 = cur
    return prev1[lb]


def _split_token_punct(token: str) -> tuple[str, str, str]:
    s = unicodedata.normalize("NFC", str(token or ""))
    if not s or _SPEAKER_TOKEN_RE.fullmatch(s):
        return "", "", ""
    m = _TOKEN_EDGE_PUNCT_RE.match(s)
    if not m:
        return "", s, ""
    return m.group(1), m.group(2), m.group(3)


def _is_vi_syllable(word: str) -> bool:
    cf = unicodedata.normalize("NFC", str(word or "")).casefold()
    return bool(cf and _VI_SYLLABLE_RE.fullmatch(cf))


def _extract_keyterm_strict_pairs(
    keyterms: list[str] | tuple[str, ...] | None,
) -> frozenset[tuple[str, str]]:
    """Build atomic adjacent lowercase word pairs from multi-word keyterms so DP/wrap avoid tearing product names."""
    if not keyterms:
        return frozenset()
    pairs: set[tuple[str, str]] = set()
    for raw in keyterms:
        words = " ".join(unicodedata.normalize("NFC", str(raw or "")).strip().split()).split(" ")
        if len(words) < 2:
            continue
        norms = [_vi_norm_word(w) for w in words]
        for j in range(len(norms) - 1):
            if norms[j] and norms[j + 1]:
                pairs.add((norms[j], norms[j + 1]))
    return frozenset(pairs)


def _keyterm_candidate_lengths(kt: dict[str, Any]) -> list[int]:
    """Candidate token span lengths to test for a compiled keyterm (supports up to 4-syllable foreign phonetic splits)."""
    m = kt["word_count"]
    if kt["has_foreign"]:
        extra_cap = 3 if (m == 1 and len(kt["joined_base"]) >= 8) else 2
        max_l = min(5, m + extra_cap)
        min_l = max(1, m - 1)
        out = [m]
        for extra_l in range(max_l, min_l - 1, -1):
            if extra_l != m:
                out.append(extra_l)
        return out
    out = [m]
    if m > 1:
        if m + 1 <= 5:
            out.append(m + 1)
        out.append(m - 1)
    return out


def _compile_keyterms(
    keyterms: list[str] | tuple[str, ...] | None,
) -> list[dict[str, Any]]:
    """Precompile user keyterms sorted longest-first for fast, deterministic reconciliation."""
    if not keyterms:
        return []
    compiled: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(keyterms):
        clean = " ".join(unicodedata.normalize("NFC", str(raw or "")).strip().split())
        if not clean:
            continue
        cf_key = clean.casefold()
        if cf_key in seen:
            continue
        seen.add(cf_key)
        words = clean.split(" ")
        words_cf = [w.casefold() for w in words]
        words_base = [re.sub(r"[^a-z0-9]", "", _strip_vi_diacritics(w)) for w in words]
        words_phon = [_phonetic_key_vi_en(w) for w in words]
        joined_cf = re.sub(r"[\s\-_]+", "", clean).casefold()
        joined_base = "".join(words_base)
        joined_phon = _phonetic_key_vi_en(joined_base)
        if not joined_base:
            continue
        digits = re.findall(r"\d+", clean)
        vi_flags = [_is_vi_syllable(w) for w in words]
        compiled.append(
            {
                "index": idx,
                "canonical": clean,
                "words": words,
                "words_cf": words_cf,
                "words_base": words_base,
                "words_phon": words_phon,
                "word_count": len(words),
                "joined_cf": joined_cf,
                "joined_base": joined_base,
                "joined_phon": joined_phon,
                "digits": digits,
                "all_vi": all(vi_flags),
                "has_foreign": any(not f for f in vi_flags),
            }
        )
    compiled.sort(key=lambda item: (-item["word_count"], -len(item["joined_base"]), item["index"]))
    return compiled


def _match_span_to_keyterm_ranked(
    span_cores: list[str],
    kt: dict[str, Any],
) -> tuple[int, bool]:
    """
    Compare candidate token core strings against a compiled keyterm.
    Returns (match_tier, already_exact_casing) where match_tier is:
      0 = Exact case-insensitive (Tier A)
      1 = Exact joined space/hyphen tokenization match (Tier B)
      2 = Exact ASCII base / Vietnamese diacritic-only match (Tier C1)
      3 = Phonetic / fuzzy match (Tier C2 / C3 / D)
     -1 = No match
    Guards strictly against digit/alphanumeric spec corruption, unrelated Vietnamese words, and short-word collisions.
    """
    span_len = len(span_cores)
    kt_len = kt["word_count"]
    if span_len == 0 or kt_len == 0:
        return -1, False

    span_joined_raw = " ".join(span_cores)
    # Invariant 1: Never alter numeric specs/codes (e.g. 14K != 18K, S999 != S925, Mohs 8 != Mohs 9)
    if re.findall(r"\d+", span_joined_raw) != kt["digits"]:
        return -1, False

    span_cf = [w.casefold() for w in span_cores]

    # Tier 0 (A): Exact case-insensitive match (fixes lowercase / wrong capitalization safely for ALL lengths)
    if span_len == kt_len and span_cf == kt["words_cf"]:
        exact_case = span_cores == kt["words"]
        return 0, exact_case

    # Tier 1 (B): Space / hyphen tokenization mismatch with exact characters & diacritics
    # (e.g., "SunnyGems" <-> "Sunny Gems", "nhẫn bạc s 925" <-> "Nhẫn Bạc S925", "18 k" <-> "18K", "ti so" <-> "TISO")
    span_joined_cf = re.sub(r"[\s\-_]+", "", span_joined_raw).casefold()
    if span_joined_cf == kt["joined_cf"]:
        min_single_joined = 3 if kt["digits"] else 4
        if kt_len == 1 and span_len > 1 and len(kt["joined_base"]) < min_single_joined:
            return -1, False
        return 1, False

    span_base = [re.sub(r"[^a-z0-9]", "", _strip_vi_diacritics(w)) for w in span_cores]
    span_joined_base = "".join(span_base)
    if not span_joined_base:
        return -1, False

    # Tier C: Multi-word keyterm reconciliation (same word count >= 2)
    if kt_len >= 2 and span_len == kt_len:
        all_base_exact = True
        exact_base_words = 0
        exact_diacritic_words = 0
        span_has_no_diacritics = all(w_cf == w_b for w_cf, w_b in zip(span_cf, span_base, strict=True))
        for w_raw, w_cf, w_b, k_cf, k_b, k_p in zip(
            span_cores,
            span_cf,
            span_base,
            kt["words_cf"],
            kt["words_base"],
            kt["words_phon"],
            strict=True,
        ):
            if w_cf == k_cf:
                exact_base_words += 1
                exact_diacritic_words += 1
                continue
            # Alphanumeric spec integrity: never fuzzy-match plain "18" to "18K" or "925" to "S925"
            if (any(ch.isdigit() for ch in w_b) or any(ch.isdigit() for ch in k_b)) and w_b != k_b:
                return -1, False
            if w_b == k_b and w_b:
                if not span_has_no_diacritics and not _vi_diacritic_variant_compatible(w_raw, k_cf):
                    return -1, False
                exact_base_words += 1
                continue
            all_base_exact = False
            w_is_vi = _is_vi_syllable(w_raw)
            k_is_vi = _is_vi_syllable(k_cf)
            if w_is_vi and k_is_vi:
                # For Vietnamese syllable pairs inside multi-word keyterms, require true VI phonetic confusability
                if not _vi_syllables_phonetically_confusable(w_raw, k_cf, phrase_len=kt_len):
                    return -1, False
                continue

            max_w = max(len(w_b), len(k_b), 1)
            raw_d = _damerau_levenshtein(w_b, k_b)
            raw_sim = 1.0 - (raw_d / max_w)
            w_p = _phonetic_key_vi_en(w_raw)
            phon_max = max(len(w_p), len(k_p), 1)
            phon_d = _damerau_levenshtein(w_p, k_p)
            phon_sim = 1.0 - (phon_d / phon_max)
            word_sim = max(raw_sim, phon_sim * 0.95)

            # Reject any completely unrelated word inside the phrase (e.g. "đỏ" vs "vàng", "cổ" vs "tay")
            if max_w <= 3 and raw_d > 1:
                return -1, False
            if word_sim < 0.65:
                return -1, False

        if all_base_exact:
            # Tier 2 (C1): Diacritic/tone-only errors across multi-word phrase (e.g. "thạch anh tốc vàng", "ngọc cầm thạch")
            if exact_diacritic_words >= 1 or len(kt["joined_base"]) >= 6 or span_has_no_diacritics:
                return 2, False
            return -1, False

        # Tier 3 (C2): Fuzzy/phonetic multi-word match (e.g. "sani gems", "sanny gem", "vòng tay chầm hương", "thạch anh bóc vàng")
        if kt["all_vi"]:
            # For pure Vietnamese multi-word phrases, allow at most 1 phonetically confusable syllable
            if exact_base_words < kt_len - 1:
                return -1, False
            if kt_len == 2 and len(kt["joined_base"]) < 7:
                return -1, False
            return 3, False

        max_j = max(len(span_joined_base), len(kt["joined_base"]), 1)
        phrase_base_sim = 1.0 - (_damerau_levenshtein(span_joined_base, kt["joined_base"]) / max_j)
        span_j_phon = _phonetic_key_vi_en(span_joined_base)
        max_jp = max(len(span_j_phon), len(kt["joined_phon"]), 1)
        phrase_phon_sim = 1.0 - (_damerau_levenshtein(span_j_phon, kt["joined_phon"]) / max_jp)
        if phrase_base_sim >= 0.77 or (phrase_phon_sim >= 0.84 and phrase_base_sim >= 0.60):
            return 3, False
        return -1, False

    # Tier 3 (C3): Multi-token phonetic split/join for keyterms containing foreign/brand terms
    # (e.g. "Ti xô" -> "TISO", "Tai pây" -> "Taipei", "Săn ni gem" -> "Sunny Gems", "A qua ma rin" -> "Aquamarine")
    if span_len != kt_len and kt["has_foreign"]:
        # Never swallow a Vietnamese boundary stopword on either edge
        if span_cf[0] in _KEYTERM_BOUNDARY_STOPWORDS or span_cf[-1] in _KEYTERM_BOUNDARY_STOPWORDS:
            return -1, False
        # Never fuzzy-merge an unmatched numeric spec across tokens (exact joins already matched Tier 1 above)
        if kt["digits"]:
            return -1, False
        kb = kt["joined_base"]
        if len(kb) < 4:
            return -1, False
        len_diff = abs(len(span_joined_base) - len(kb))
        if len_diff > max(2, len(kb) // 4):
            return -1, False
        base_d = _damerau_levenshtein(span_joined_base, kb)
        span_j_phon = _phonetic_key_vi_en(span_joined_base)
        kp = kt["joined_phon"]
        phon_d = _damerau_levenshtein(span_j_phon, kp)
        max_b = max(len(span_joined_base), len(kb), 1)
        max_p = max(len(span_j_phon), len(kp), 1)
        base_sim = 1.0 - (base_d / max_b)
        phon_sim = 1.0 - (phon_d / max_p)

        # Allow dropped trailing English plural '-s' on multi-word foreign brands (e.g. "săn ni gem" / "sa ni gem" -> "Sunny Gems")
        if kt_len >= 2 and kp.endswith("s") and len(kp) >= 6 and not span_j_phon.endswith("s"):
            kp_sing = kp[:-1]
            kb_sing = re.sub(r"([a-z])\1+", r"\1", kb.removesuffix("s"))
            sb_dedup = re.sub(r"([a-z])\1+", r"\1", span_joined_base)
            phon_sim_sing = 1.0 - (_damerau_levenshtein(span_j_phon, kp_sing) / max(len(span_j_phon), len(kp_sing), 1))
            base_sim_sing = 1.0 - (_damerau_levenshtein(sb_dedup, kb_sing) / max(len(sb_dedup), len(kb_sing), 1))
            if phon_sim_sing > phon_sim:
                phon_sim = phon_sim_sing
                base_sim = max(base_sim, base_sim_sing)

        if len(kb) == 4:
            # Strict guard for 4-char loanwords (TISO, Mohs, Ruby): require exact phonetic match, base_d <= 1,
            # and reject Vietnamese phrases carrying >= 2 non-level tones (e.g. "tỉ số", "tử số", "từ số").
            non_level_tones = sum(1 for w in span_cores if _has_non_level_vi_tone(w))
            if span_j_phon == kp and base_d <= 1 and non_level_tones <= 1:
                return 3, False
            return -1, False

        if (phon_sim >= 0.87 and base_sim >= 0.58) or (phon_sim >= 0.84 and base_sim >= 0.66):
            return 3, False
        return -1, False

    # Tier 3 (D): Single-word fuzzy / phonetic reconciliation (M == 1, L == 1)
    if kt_len == 1 and span_len == 1:
        w_raw = span_cores[0]
        w_cf = span_cf[0]
        w_b = span_base[0]
        k_cf = kt["words_cf"][0]
        k_b = kt["words_base"][0]
        k_p = kt["words_phon"][0]

        if not w_b or w_cf in _KEYTERM_BOUNDARY_STOPWORDS:
            return -1, False
        # Never fuzzy-match digit-bearing codes (prevents plain "925" -> "S925" or "18" -> "18K")
        if any(ch.isdigit() for ch in w_b) or any(ch.isdigit() for ch in k_b):
            return -1, False
        # Never fuzzy-match single-syllable Vietnamese keyterms (prevents bạn->Bạc, ngọt->Ngọc, phương->Phượng, thường->Thương)
        if _is_vi_syllable(k_cf):
            return -1, False
        if len(k_b) < 4:
            return -1, False

        raw_d = _damerau_levenshtein(w_b, k_b)
        w_p = _phonetic_key_vi_en(w_raw)
        phon_d = _damerau_levenshtein(w_p, k_p)

        if len(k_b) == 4:
            # e.g. Mosh/Mose/Mos -> Mohs, Tixo/Tisso -> TISO, Rubi -> Ruby; never touch valid Vietnamese syllables
            if _is_vi_syllable(w_raw):
                return -1, False
            if raw_d <= 1 or (w_p == k_p and raw_d <= 2):
                return 3, False
            return -1, False

        if len(k_b) == 5:
            # e.g. Suny/Sanny/Suni -> Sunny
            if _is_vi_syllable(w_raw) and _has_non_level_vi_tone(w_raw):
                return -1, False
            if raw_d <= 1 or (w_p == k_p and raw_d <= 2):
                return 3, False
            return -1, False

        # Length >= 6 (e.g. Taipei, Jadeite, Pandora, Cartier, Sapphire, Moissanite, Swarovski)
        if len(w_b) < max(4, len(k_b) - 3):
            return -1, False
        max_b = max(len(w_b), len(k_b), 1)
        max_p = max(len(w_p), len(k_p), 1)
        base_sim = 1.0 - (raw_d / max_b)
        phon_sim = 1.0 - (phon_d / max_p)
        if base_sim >= 0.75 or (phon_sim >= 0.86 and base_sim >= 0.62):
            return 3, False

    return -1, False


def _match_span_to_keyterm(
    span_cores: list[str],
    kt: dict[str, Any],
) -> tuple[bool, bool]:
    tier, exact_case = _match_span_to_keyterm_ranked(span_cores, kt)
    return (tier >= 0), exact_case


def apply_keyterms_correction(
    text: str,
    keyterms: list[str] | tuple[str, ...] | None,
) -> tuple[str, int]:
    """
    Reconcile transcript/cue text against user's priority keyterms:
    - Fixes lowercase / inconsistent product & brand capitalization to match keyterms exactly.
    - Corrects near-miss STT spelling, diacritic, tokenization, and phonetic variants safely.
    - Ranks candidates by match tier (exact -> exact-joined -> diacritic -> phonetic) and span length
      so exact matches always beat fuzzy matches and multi-token joins never leave orphan suffixes.
    - Preserves surrounding punctuation, [speaker] tags, and newline layout.
    """
    src = unicodedata.normalize("NFC", str(text or ""))
    if not src.strip() or not keyterms:
        return src, 0
    compiled = _compile_keyterms(keyterms)
    if not compiled:
        return src, 0

    # Split into alternating (non-ws token, trailing ws separator) preserving exact newlines & spaces
    raw_parts = re.findall(r"\S+|\s+", src)
    tokens: list[dict[str, Any]] = []
    seps: list[str] = []
    leading_ws = ""
    idx_p = 0
    if raw_parts and raw_parts[0].isspace():
        leading_ws = raw_parts[0]
        idx_p = 1
    while idx_p < len(raw_parts):
        tok_raw = raw_parts[idx_p]
        sep = raw_parts[idx_p + 1] if (idx_p + 1 < len(raw_parts) and raw_parts[idx_p + 1].isspace()) else ""
        lead, core, trail = _split_token_punct(tok_raw)
        tokens.append({"raw": tok_raw, "lead": lead, "core": core, "trail": trail})
        seps.append(sep)
        idx_p += 2 if sep else 1

    n = len(tokens)
    if n == 0:
        return src, 0

    out_chunks: list[str] = [leading_ws] if leading_ws else []
    changes = 0
    i = 0
    while i < n:
        if not tokens[i]["core"]:
            out_chunks.append(tokens[i]["raw"])
            out_chunks.append(seps[i])
            i += 1
            continue

        # Rank all candidate matches at position i: better tier wins; ties break by longer span then longer keyterm
        best_choice: tuple[tuple[int, int, int, int], dict[str, Any], int, bool] | None = None

        for kt in compiled:
            if best_choice is not None and best_choice[0][0] == 0 and kt["word_count"] < best_choice[2]:
                # Already found an exact Tier 0 match longer than any remaining keyterm
                break
            for span_l in _keyterm_candidate_lengths(kt):
                if i + span_l > n:
                    continue
                span_slice = tokens[i : i + span_l]
                if any(not t["core"] for t in span_slice):
                    continue
                if any(_SENTENCE_END_RE.search(t["trail"]) or _CLAUSE_PUNCT_RE.search(t["trail"]) for t in span_slice[:-1]):
                    continue
                if any(t["lead"] for t in span_slice[1:]):
                    continue
                cores = [t["core"] for t in span_slice]
                tier, exact_case = _match_span_to_keyterm_ranked(cores, kt)
                if tier >= 0:
                    rank_key = (tier, -span_l, -len(kt["joined_base"]), kt["index"])
                    if best_choice is None or rank_key < best_choice[0]:
                        best_choice = (rank_key, kt, span_l, exact_case)

        if best_choice is None:
            out_chunks.append(tokens[i]["raw"])
            out_chunks.append(seps[i])
            i += 1
            continue

        _, matched_kt, matched_span, matched_exact_case = best_choice

        if matched_exact_case:
            for k in range(i, i + matched_span):
                out_chunks.append(tokens[k]["raw"])
                out_chunks.append(seps[k])
            i += matched_span
            continue

        lead_p = tokens[i]["lead"]
        trail_p = tokens[i + matched_span - 1]["trail"]
        repl_words = list(matched_kt["words"])
        # Preserve interior newline positions when word counts match (so non-rewrapped 2-line cues stay intact)
        if matched_span == len(repl_words) and matched_span > 1:
            rebuilt_parts: list[str] = []
            for offset, rw in enumerate(repl_words):
                lp = lead_p if offset == 0 else ""
                tp = trail_p if offset == len(repl_words) - 1 else ""
                rebuilt_parts.append(f"{lp}{rw}{tp}")
                if offset < len(repl_words) - 1:
                    orig_sep = seps[i + offset]
                    rebuilt_parts.append("\n" if "\n" in orig_sep else " ")
            out_chunks.append("".join(rebuilt_parts))
        else:
            out_chunks.append(f"{lead_p}{matched_kt['canonical']}{trail_p}")
        out_chunks.append(seps[i + matched_span - 1])
        changes += 1
        i += matched_span

    return "".join(out_chunks), changes


def _distribute_token_timestamps(
    repl_words: list[str],
    start_s: float,
    end_s: float,
    *,
    next_start_s: float | None = None,
) -> list[tuple[float, float]]:
    """Distribute timestamps proportionally across `repl_words` with guaranteed monotonic non-overlapping spans."""
    count = len(repl_words)
    if count <= 0:
        return []
    s0 = max(0.0, float(start_s))
    min_slice = 0.005
    e0 = max(s0 + min_slice * count, float(end_s))
    if next_start_s is not None and next_start_s > s0 + min_slice * count:
        e0 = min(e0, float(next_start_s))
    total_d = max(min_slice * count, e0 - s0)
    weights = [max(1.0, float(len(rw))) for rw in repl_words]
    w_sum = sum(weights) or 1.0
    spans: list[tuple[float, float]] = []
    cur = s0
    eff_min = min(0.02, total_d / count)
    for idx, wt in enumerate(weights):
        if idx == count - 1:
            seg_end = s0 + total_d
        else:
            rem = count - 1 - idx
            max_allowed = (s0 + total_d) - rem * eff_min
            seg_end = min(max_allowed, max(cur + eff_min, cur + total_d * (wt / w_sum)))
        spans.append((cur, seg_end))
        cur = seg_end
    return spans


def _apply_glossary_replacements_to_word_tokens(
    tokens: list[dict[str, Any]],
    glossary_text: str,
) -> list[dict[str, Any]]:
    """Apply explicit `wrong => correct` Sunny Glossary rules onto timed words[] before fuzzy keyterm matching."""
    if not tokens or not str(glossary_text or "").strip():
        return list(tokens)
    replacements, _ = _parse_glossary(glossary_text)
    if not replacements:
        return list(tokens)

    compiled_rules: list[tuple[list[str], list[str]]] = []
    for wrong, correct in replacements:
        w_parts = [p.casefold() for p in wrong.strip().split() if p.strip()]
        c_parts = [p for p in correct.strip().split() if p.strip()]
        if w_parts and c_parts:
            compiled_rules.append((w_parts, c_parts))
    if not compiled_rules:
        return list(tokens)
    compiled_rules.sort(key=lambda pair: (-len(pair[0]), -sum(len(x) for x in pair[0])))

    n = len(tokens)
    out: list[dict[str, Any]] = []
    i = 0
    while i < n:
        tok = tokens[i]
        if tok.get("type", "word") != "word":
            out.append(dict(tok))
            i += 1
            continue
        matched_rule: tuple[list[str], list[str]] | None = None
        for w_parts, c_parts in compiled_rules:
            span_l = len(w_parts)
            if i + span_l > n:
                continue
            span_toks = tokens[i : i + span_l]
            if any(t.get("type", "word") != "word" for t in span_toks):
                continue
            spk0 = span_toks[0].get("speaker", "")
            if any(t.get("speaker", "") != spk0 for t in span_toks[1:]):
                continue
            if any((span_toks[j]["start"] - span_toks[j - 1]["end"]) > 0.45 for j in range(1, span_l)):
                continue
            parsed = [_split_token_punct(t["text"]) for t in span_toks]
            if any(not p[1] for p in parsed):
                continue
            if any(_SENTENCE_END_RE.search(p[2]) or _CLAUSE_PUNCT_RE.search(p[2]) for p in parsed[:-1]):
                continue
            if any(p[0] for p in parsed[1:]):
                continue
            if [p[1].casefold() for p in parsed] == w_parts:
                matched_rule = (w_parts, c_parts)
                break
        if matched_rule is None:
            out.append(dict(tok))
            i += 1
            continue

        w_parts, c_parts = matched_rule
        span_l = len(w_parts)
        span_toks = tokens[i : i + span_l]
        lead0 = _split_token_punct(span_toks[0]["text"])[0]
        last_trail = _split_token_punct(span_toks[-1]["text"])[2]
        next_start = float(tokens[i + span_l]["start"]) if (i + span_l < n) else None
        if len(c_parts) == span_l:
            for offset, (orig_t, cw) in enumerate(zip(span_toks, c_parts, strict=True)):
                lp = lead0 if offset == 0 else ""
                tp = last_trail if offset == len(c_parts) - 1 else ""
                nt = dict(orig_t)
                nt["text"] = f"{lp}{cw}{tp}"
                nt["from_glossary"] = True
                out.append(nt)
        else:
            time_spans = _distribute_token_timestamps(
                c_parts,
                float(span_toks[0]["start"]),
                float(span_toks[-1]["end"]),
                next_start_s=next_start,
            )
            for offset, (cw, (s_t, e_t)) in enumerate(zip(c_parts, time_spans, strict=True)):
                lp = lead0 if offset == 0 else ""
                tp = last_trail if offset == len(c_parts) - 1 else ""
                out.append(
                    {
                        "text": f"{lp}{cw}{tp}",
                        "start": s_t,
                        "end": e_t,
                        "type": "word",
                        "speaker": span_toks[0].get("speaker", ""),
                        "from_glossary": True,
                    }
                )
        i += span_l
    return out


def _apply_keyterms_to_word_tokens(
    tokens: list[dict[str, Any]],
    keyterms: list[str] | tuple[str, ...] | None,
) -> tuple[list[dict[str, Any]], int]:
    """
    Apply priority keyterm reconciliation directly on timed ElevenLabs words[] before DP splitting.
    Tags matched spans with `is_keyterm` / `keyterm_group` so downstream utterance splitting & DP
    never misclassify capitalized product names as new sentences or tear multi-word keyterms apart.
    """
    if not tokens or not keyterms:
        return list(tokens), 0
    compiled = _compile_keyterms(keyterms)
    if not compiled:
        return list(tokens), 0

    n = len(tokens)
    out: list[dict[str, Any]] = []
    changes = 0
    kt_group_seq = 0
    i = 0
    while i < n:
        tok = tokens[i]
        if tok.get("type", "word") != "word":
            out.append(dict(tok))
            i += 1
            continue
        lead0, core0, _trail0 = _split_token_punct(tok["text"])
        if not core0:
            out.append(dict(tok))
            i += 1
            continue

        best_choice: tuple[tuple[int, int, int, int], dict[str, Any], int, bool] | None = None

        for kt in compiled:
            if best_choice is not None and best_choice[0][0] == 0 and kt["word_count"] < best_choice[2]:
                break
            for span_l in _keyterm_candidate_lengths(kt):
                if i + span_l > n:
                    continue
                span_toks = tokens[i : i + span_l]
                if any(t.get("type", "word") != "word" for t in span_toks):
                    continue
                spk0 = span_toks[0].get("speaker", "")
                if any(t.get("speaker", "") != spk0 for t in span_toks[1:]):
                    continue
                if any(
                    (span_toks[j]["start"] - span_toks[j - 1]["end"]) > 0.45
                    for j in range(1, span_l)
                ):
                    continue
                parsed = [_split_token_punct(t["text"]) for t in span_toks]
                if any(not p[1] for p in parsed):
                    continue
                if any(_SENTENCE_END_RE.search(p[2]) or _CLAUSE_PUNCT_RE.search(p[2]) for p in parsed[:-1]):
                    continue
                if any(p[0] for p in parsed[1:]):
                    continue
                cores = [p[1] for p in parsed]
                tier, exact_case = _match_span_to_keyterm_ranked(cores, kt)
                if tier >= 0:
                    # Do not let fuzzy Tier 3 overwrite a token explicitly rewritten by Sunny Glossary
                    if tier >= 3 and any(t.get("from_glossary") for t in span_toks):
                        continue
                    rank_key = (tier, -span_l, -len(kt["joined_base"]), kt["index"])
                    if best_choice is None or rank_key < best_choice[0]:
                        best_choice = (rank_key, kt, span_l, exact_case)

        if best_choice is None:
            out.append(dict(tokens[i]))
            i += 1
            continue

        _, matched_kt, matched_span, matched_exact_case = best_choice
        kt_group_seq += 1
        group_id = kt_group_seq if matched_kt["word_count"] >= 2 else 0

        if matched_exact_case:
            for k in range(i, i + matched_span):
                nt = dict(tokens[k])
                nt["is_keyterm"] = True
                if group_id:
                    nt["keyterm_group"] = group_id
                out.append(nt)
            i += matched_span
            continue

        span_toks = tokens[i : i + matched_span]
        last_trail = _split_token_punct(span_toks[-1]["text"])[2]
        repl_words = list(matched_kt["words"])
        next_start = float(tokens[i + matched_span]["start"]) if (i + matched_span < n) else None
        changes += 1

        if len(repl_words) == matched_span:
            for offset, (orig_t, rw) in enumerate(zip(span_toks, repl_words, strict=True)):
                lp = lead0 if offset == 0 else ""
                tp = last_trail if offset == len(repl_words) - 1 else ""
                nt = dict(orig_t)
                nt["text"] = f"{lp}{rw}{tp}"
                nt["is_keyterm"] = True
                if group_id:
                    nt["keyterm_group"] = group_id
                out.append(nt)
        else:
            time_spans = _distribute_token_timestamps(
                repl_words,
                float(span_toks[0]["start"]),
                float(span_toks[-1]["end"]),
                next_start_s=next_start,
            )
            for offset, (rw, (s_t, e_t)) in enumerate(zip(repl_words, time_spans, strict=True)):
                lp = lead0 if offset == 0 else ""
                tp = last_trail if offset == len(repl_words) - 1 else ""
                nt = {
                    "text": f"{lp}{rw}{tp}",
                    "start": s_t,
                    "end": e_t,
                    "type": "word",
                    "speaker": span_toks[0].get("speaker", ""),
                    "is_keyterm": True,
                }
                if group_id:
                    nt["keyterm_group"] = group_id
                out.append(nt)
        i += matched_span

    return out, changes


def _collapse_colloquial_repeats_in_text(text: str) -> str:
    """Collapse colloquial speech stutters across lines (never collapsing numbers; preserving terminal punctuation)."""
    lines = str(text or "").splitlines()
    # Flatten words with original line index so both 1-word and 2-word stutters work across wrapped lines
    items: list[tuple[int, str]] = []
    for li, line in enumerate(lines):
        for w in line.strip().split():
            items.append((li, w))
    if not items:
        return ""

    # Pass 1: single-word runs tracked continuously across wrapped caption lines (skip numeric tokens)
    step1: list[tuple[int, str]] = []
    run_norm = ""
    run_len = 0
    prev_ended = False
    for li, w in items:
        nw = _vi_norm_word(w)
        if nw and not _is_number_token(w) and nw == run_norm and not prev_ended:
            run_len += 1
            max_keep = 1 if nw in _VI_STUTTER_SINGLE_WORDS else 2
            if run_len <= max_keep:
                step1.append((li, w))
                prev_ended = bool(_SENTENCE_END_RE.search(w))
            elif _SENTENCE_END_RE.search(w):
                m = _SENTENCE_END_RE.search(w)
                if m and step1 and not _SENTENCE_END_RE.search(step1[-1][1]):
                    prev_li, prev_w = step1[-1]
                    step1[-1] = (prev_li, prev_w + m.group(0))
                prev_ended = True
        else:
            run_norm = nw
            run_len = 1
            step1.append((li, w))
            prev_ended = bool(_SENTENCE_END_RE.search(w))

    # Pass 2: 2-word consecutive stutter across lines ("nó cứ nó cứ" -> "nó cứ"), skipping numbers & preserving end punct
    step2: list[tuple[int, str]] = []
    i = 0
    while i < len(step1):
        if i + 3 < len(step1):
            w0, w1, w2, w3 = step1[i][1], step1[i + 1][1], step1[i + 2][1], step1[i + 3][1]
            n0, n1 = _vi_norm_word(w0), _vi_norm_word(w1)
            if (
                n0
                and n1
                and not _is_number_token(w0)
                and not _is_number_token(w1)
                and n0 == _vi_norm_word(w2)
                and n1 == _vi_norm_word(w3)
                and not _SENTENCE_END_RE.search(w1)
            ):
                kept_second = w1
                if _SENTENCE_END_RE.search(w3) and not _SENTENCE_END_RE.search(kept_second):
                    m = _SENTENCE_END_RE.search(w3)
                    if m:
                        kept_second = kept_second + m.group(0)
                step2.append((step1[i][0], w0))
                step2.append((step1[i + 1][0], kept_second))
                i += 4
                continue
        step2.append(step1[i])
        i += 1

    # Reconstruct lines preserving original line groupings
    grouped: dict[int, list[str]] = {}
    for li, w in step2:
        grouped.setdefault(li, []).append(w)
    return "\n".join(" ".join(grouped[li]) for li in sorted(grouped) if grouped[li])


def _collapse_colloquial_word_tokens(tokens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse colloquial word stutters on timed word tokens while preserving numbers, outer timestamps, and punctuation."""
    if len(tokens) < 2:
        return list(tokens)

    # Pass 1: collapse consecutive identical non-numeric word runs
    step1: list[dict[str, Any]] = []
    run_norm = ""
    run_len = 0
    for tok in tokens:
        t = dict(tok)
        nw = _vi_norm_word(t["text"])
        if (
            step1
            and nw
            and not _is_number_token(t["text"])
            and nw == run_norm
            and t.get("speaker", "") == step1[-1].get("speaker", "")
            and t.get("type", "word") == "word"
            and step1[-1].get("type", "word") == "word"
            and (t["start"] - step1[-1]["end"]) <= 0.45
            and not _SENTENCE_END_RE.search(step1[-1]["text"])
        ):
            run_len += 1
            max_keep = 1 if nw in _VI_STUTTER_SINGLE_WORDS else 2
            if run_len <= max_keep:
                step1.append(t)
            else:
                step1[-1]["end"] = max(step1[-1]["end"], t["end"])
                if _SENTENCE_END_RE.search(t["text"]) and not _SENTENCE_END_RE.search(step1[-1]["text"]):
                    m = _SENTENCE_END_RE.search(t["text"])
                    if m:
                        step1[-1]["text"] = step1[-1]["text"] + m.group(0)
        else:
            run_norm = nw
            run_len = 1
            step1.append(t)

    # Pass 2: collapse immediate 2-word stutters ("nó cứ nó cứ" -> "nó cứ"), skipping numbers & preserving terminal punct
    out: list[dict[str, Any]] = []
    i = 0
    while i < len(step1):
        if i + 3 < len(step1):
            t0, t1, t2, t3 = step1[i], step1[i + 1], step1[i + 2], step1[i + 3]
            spk0 = t0.get("speaker", "")
            n0 = _vi_norm_word(t0["text"])
            n1 = _vi_norm_word(t1["text"])
            if (
                t0.get("type", "word") == "word"
                and t1.get("type", "word") == "word"
                and t2.get("type", "word") == "word"
                and t3.get("type", "word") == "word"
                and spk0 == t1.get("speaker", "") == t2.get("speaker", "") == t3.get("speaker", "")
                and (t2["start"] - t1["end"]) <= 0.35
                and n0
                and n1
                and not _is_number_token(t0["text"])
                and not _is_number_token(t1["text"])
                and n0 == _vi_norm_word(t2["text"])
                and n1 == _vi_norm_word(t3["text"])
                and not _SENTENCE_END_RE.search(t1["text"])
            ):
                first = dict(t0)
                second = dict(t1)
                second["end"] = max(second["end"], t3["end"])
                if _SENTENCE_END_RE.search(t3["text"]) and not _SENTENCE_END_RE.search(second["text"]):
                    m = _SENTENCE_END_RE.search(t3["text"])
                    if m:
                        second["text"] = second["text"] + m.group(0)
                out.append(first)
                out.append(second)
                i += 4
                continue
        out.append(step1[i])
        i += 1
    return out


def wrap_caption_balanced(
    text: str,
    max_chars_per_line: int | None,
    *,
    lang: str = "vi",
    _allow_rebalance: bool = True,
    extra_strict_pairs: frozenset[tuple[str, str]] | None = None,
) -> str:
    """Balanced 2-Line Wrapper: prefer 1 line when fitting (chars & visual width); otherwise split into 2 balanced lines."""
    clean = " ".join(str(text or "").split())
    if not clean:
        return ""
    limit = max(8, int(max_chars_per_line)) if max_chars_per_line else 0
    if not limit or _line_fits_limit(clean, limit):
        return clean

    words = clean.split(" ")
    if len(words) < 2:
        return clean

    is_vi = not lang or lang.lower().startswith("vi")

    # Try all 2-line splits first (strictly respecting char limit AND visual glyph width)
    best_valid: tuple[float, str] | None = None

    for k in range(1, len(words)):
        left_words = words[:k]
        right_words = words[k:]
        l1 = " ".join(left_words)
        l2 = " ".join(right_words)
        if not (_line_fits_limit(l1, limit) and _line_fits_limit(l2, limit)):
            continue
        len1 = len(l1)
        len2 = len(l2)

        # Balance score: prefer close line lengths (gentle preference for l1 >= l2 on exact ties)
        score = abs(len1 - len2) * 1.6 + (0.4 if len2 > len1 else 0.0)

        # Forbid lonely short 1-word second line ("nha", "á", "luôn", "chị", "cái")
        if len(right_words) == 1:
            r_norm = _vi_norm_word(right_words[0])
            if len2 <= 5 or (is_vi and r_norm in _VI_FINAL_PARTICLES):
                score += 55.0
            else:
                score += 18.0
        if len(left_words) == 1 and len1 <= 4 and len(words) >= 4:
            score += 24.0

        w_prev = left_words[-1]
        w_next = right_words[0]
        if is_vi:
            if _is_vi_strict_compound(w_prev, w_next, extra_strict_pairs=extra_strict_pairs):
                score += 95.0
            elif _is_vi_indivisible_pair(w_prev, w_next, extra_strict_pairs=extra_strict_pairs):
                score += 58.0
            if _vi_norm_word(w_prev) in _VI_BOUND_PREFIXES:
                score += 32.0
            if _vi_norm_word(w_next) in _VI_FINAL_PARTICLES and len(right_words) <= 2:
                score += 36.0
            if _CLAUSE_PUNCT_RE.search(w_prev) or _SENTENCE_END_RE.search(w_prev):
                score -= 22.0
            starter_lvl = _starts_vi_clause(words, k)
            if starter_lvl == 2:
                score -= 20.0
            elif starter_lvl == 1:
                score -= 10.0
        elif extra_strict_pairs and (_vi_norm_word(w_prev), _vi_norm_word(w_next)) in extra_strict_pairs:
            score += 95.0

        candidate = f"{l1}\n{l2}"
        if best_valid is None or score < best_valid[0]:
            best_valid = (score, candidate)

    if best_valid is not None:
        return best_valid[1]

    # Text genuinely exceeds 2 safe lines: strict greedy multi-line wrap (signals DP/auto-fit to split cue)
    lines: list[str] = []
    cur_words: list[str] = []
    for w in words:
        trial = " ".join([*cur_words, w]) if cur_words else w
        if cur_words and not _line_fits_limit(trial, limit):
            lines.append(" ".join(cur_words))
            cur_words = [w]
        else:
            cur_words.append(w)
    if cur_words:
        lines.append(" ".join(cur_words))
    # Rebalance last two lines so final line isn't an ugly 1-word orphan
    if _allow_rebalance and len(lines) >= 2:
        tail_combined = f"{lines[-2]} {lines[-1]}"
        if tail_combined != clean and len(tail_combined) <= limit * 2:
            rebalanced = wrap_caption_balanced(
                tail_combined,
                limit,
                lang=lang,
                _allow_rebalance=False,
                extra_strict_pairs=extra_strict_pairs,
            )
            if rebalanced.count("\n") <= 1:
                lines = [*lines[:-2], *rebalanced.split("\n")]
    return "\n".join(lines)


def _snap_short_cue_gaps(cues: list[SrtCue], max_snap_gap_s: float = 0.20) -> tuple[list[SrtCue], int]:
    """Snap micro-gaps (0 < gap <= max_snap_gap_s) to 0.00s so consecutive captions flow seamlessly."""
    max_gap_us = max(0, round(float(max_snap_gap_s) * 1_000_000))
    if max_gap_us <= 0 or len(cues) < 2:
        return cues, 0
    snapped = [
        SrtCue(index=i, start_us=c.start_us, end_us=c.end_us, text=c.text)
        for i, c in enumerate(cues, start=1)
    ]
    count = 0
    for i in range(len(snapped) - 1):
        gap = snapped[i + 1].start_us - snapped[i].end_us
        if 0 < gap <= max_gap_us:
            snapped[i].end_us = snapped[i + 1].start_us
            count += 1
    return snapped, count


def _normalize_word_items(
    words: list[dict[str, Any]],
    *,
    tag_audio_events: bool = False,
) -> list[dict[str, Any]]:
    """Sanitize raw ElevenLabs word dicts into clean monotonic tokens (attaching lone punctuation)."""
    tokens: list[dict[str, Any]] = []
    for item in words:
        if not isinstance(item, dict):
            continue
        wtype = str(item.get("type") or "word")
        if wtype == "spacing":
            continue
        if wtype == "audio_event" and not tag_audio_events:
            continue
        txt = str(item.get("text") or "").strip()
        if not txt:
            continue
        start = item.get("start")
        end = item.get("end")
        if start is None or end is None:
            continue
        try:
            start_f = float(start)
            end_f = float(end)
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(start_f) and math.isfinite(end_f)):
            continue
        start_f = max(0.0, start_f)
        end_f = max(start_f + 0.04, end_f)
        speaker = str(item.get("speaker_id") or "").strip()

        # Attach standalone punctuation tokens to the preceding word (drop leading garbage punct / standalone dashes)
        if re.fullmatch(r"[,.;:!?…]+", txt) and wtype == "word":
            if tokens:
                tokens[-1]["text"] = tokens[-1]["text"] + txt
                tokens[-1]["end"] = max(tokens[-1]["end"], end_f)
            continue
        if re.fullmatch(r"[\-–—]+", txt) and wtype == "word":
            continue

        tokens.append(
            {
                "text": txt,
                "start": start_f,
                "end": end_f,
                "type": wtype,
                "speaker": speaker,
            }
        )
    return tokens


def _join_word_tokens(tokens: list[dict[str, Any]]) -> str:
    raw = " ".join(t["text"] for t in tokens)
    return re.sub(r"\s+([,.;:!?…])", r"\1", raw).strip()


def _segment_utterance_dp(
    utterance: list[dict[str, Any]],
    *,
    max_line_chars: int,
    max_seg_chars: int,
    max_seg_dur_s: float,
    speaker_prefix: str = "",
    is_vi: bool = True,
    max_lines: int = 2,
    extra_strict_pairs: frozenset[tuple[str, str]] | None = None,
) -> list[list[dict[str, Any]]]:
    """Minimum-cost dynamic programming split of a single utterance into natural Vietnamese caption cues."""
    n = len(utterance)
    if n == 0:
        return []

    max_lines_lim = 1 if int(max_lines or 2) <= 1 else 2
    eff_seg_chars = max(max_line_chars, min(max_seg_chars, max_line_chars * max_lines_lim))
    word_texts = [t["text"] for t in utterance]

    # Fast path: entire utterance already fits comfortably as 1 cue (<= max_lines within char & visual limits)
    full_text = f"{speaker_prefix}{_join_word_tokens(utterance)}"
    full_dur = utterance[-1]["end"] - utterance[0]["start"]
    if len(full_text) <= eff_seg_chars and full_dur <= max_seg_dur_s:
        wrapped_full = wrap_caption_balanced(
            full_text,
            max_line_chars,
            lang="vi" if is_vi else "en",
            extra_strict_pairs=extra_strict_pairs,
        )
        full_lines = wrapped_full.split("\n")
        tears_compound = (
            full_dur >= 0.85
            and n >= 4
            and _lines_tear_strict_compound(full_lines, extra_strict_pairs=extra_strict_pairs)
            and (is_vi or bool(extra_strict_pairs))
        )
        if (
            not tears_compound
            and len(full_lines) <= max_lines_lim
            and all(_line_fits_limit(ln, max_line_chars) for ln in full_lines)
        ):
            # Even if it fits in 2 lines, check if there is a crisp discourse boundary + pause inside
            has_strong_internal_break = False
            if is_vi and max_lines_lim >= 2 and len(full_text) > max_line_chars and n >= 6:
                for k in range(3, n - 2):
                    gap_k = utterance[k]["start"] - utterance[k - 1]["end"]
                    if (
                        _starts_vi_clause(word_texts, k) == 2
                        and (gap_k >= 0.10 or _CLAUSE_PUNCT_RE.search(word_texts[k - 1]))
                    ):
                        has_strong_internal_break = True
                        break
            if not has_strong_internal_break:
                return [utterance]

    inf = 1e12
    dp = [inf] * (n + 1)
    prev_idx = [-1] * (n + 1)
    dp[0] = 0.0

    # Precompute cumulative character lengths for fast window checks
    max_window = 28

    for a in range(n):
        if dp[a] >= inf:
            continue
        for b in range(a + 1, min(n, a + max_window) + 1):
            seg_toks = utterance[a:b]
            seg_text = f"{speaker_prefix}{_join_word_tokens(seg_toks)}" if speaker_prefix else _join_word_tokens(seg_toks)
            seg_len = len(seg_text)
            seg_dur = seg_toks[-1]["end"] - seg_toks[0]["start"]

            # Hard stop if way over budget (always allow b == a + 1 so DP never dead-ends)
            if b > a + 1 and (seg_len > eff_seg_chars + 8 or seg_dur > max_seg_dur_s + 1.0):
                break

            cost = 18.0  # Base per-cue cost (prevents over-fragmenting into 1-word cues)

            if seg_len > eff_seg_chars:
                cost += (seg_len - eff_seg_chars) * 28.0 + 120.0
            if seg_dur > max_seg_dur_s:
                cost += (seg_dur - max_seg_dur_s) * 45.0 + 100.0

            # Check line wrapping quality (strictly respect max_lines_lim within max_line_chars & visual width)
            wrapped = wrap_caption_balanced(
                seg_text,
                max_line_chars,
                lang="vi" if is_vi else "en",
                extra_strict_pairs=extra_strict_pairs,
            )
            w_lines = wrapped.split("\n")
            if len(w_lines) > max_lines_lim:
                line_pen = 800.0 if max_lines_lim == 1 else 420.0
                cost += line_pen * (len(w_lines) - max_lines_lim)
            max_w_line = max((len(ln) for ln in w_lines), default=0)
            if max_w_line > max_line_chars:
                cost += (max_w_line - max_line_chars) * 28.0
            max_w_vis = max((estimate_line_visual_chars(ln) for ln in w_lines), default=0.0)
            if max_w_vis > (max_line_chars + 0.8):
                cost += (max_w_vis - (max_line_chars + 0.8)) * 28.0
            # Penalize unbalanced 2-line wraps with tiny 1-word trailing line or torn strict compound / keyterm
            if len(w_lines) == 2 and max_lines_lim >= 2:
                l2_words = w_lines[1].split()
                if len(l2_words) == 1 and len(w_lines[1]) <= 5:
                    cost += 28.0
                if (is_vi or extra_strict_pairs) and _lines_tear_strict_compound(
                    w_lines, extra_strict_pairs=extra_strict_pairs
                ):
                    cost += 95.0
                cost += abs(len(w_lines[0]) - len(w_lines[1])) * 0.45

            # Penalize micro / orphan cues (unless entire utterance is tiny)
            if b - a == 1 and n > 2:
                cost += 68.0
            elif seg_dur < 0.38 and n > 2:
                cost += 42.0
            elif seg_len < max(8, max_line_chars // 3) and n > 3:
                cost += 18.0

            # Reward sweet-spot length (prefer ~45%..95% of eff_seg_chars or clean 1-liner <= max_line_chars)
            if len(w_lines) == 1 and seg_len >= max(10, int(max_line_chars * 0.45)):
                cost -= 8.0

            # Evaluate boundary quality right at cut `b` (if not end of utterance)
            if b < n:
                w_left = word_texts[b - 1]
                w_right = word_texts[b]
                gap_after = utterance[b]["start"] - utterance[b - 1]["end"]
                same_kt_grp = bool(
                    utterance[b - 1].get("keyterm_group")
                    and utterance[b - 1].get("keyterm_group") == utterance[b].get("keyterm_group")
                )

                if _CLAUSE_PUNCT_RE.search(w_left):
                    cost -= 24.0
                if gap_after >= 0.16:
                    cost -= min(38.0, (gap_after / 0.16) * 16.0)

                if same_kt_grp:
                    cost += 135.0
                elif is_vi:
                    starter_lvl = _starts_vi_clause(word_texts, b)
                    if starter_lvl == 2:
                        cost -= 32.0
                    elif starter_lvl == 1 and (b - a >= 3 or gap_after >= 0.10 or _CLAUSE_PUNCT_RE.search(w_left)):
                        cost -= 16.0

                    if _is_vi_strict_compound(w_left, w_right, extra_strict_pairs=extra_strict_pairs):
                        cost += 120.0
                    elif _is_vi_indivisible_pair(w_left, w_right, extra_strict_pairs=extra_strict_pairs):
                        cost += 80.0
                    if _vi_norm_word(w_left) in _VI_BOUND_PREFIXES:
                        cost += 55.0
                    if _vi_norm_word(w_right) in _VI_FINAL_PARTICLES:
                        cost += 68.0
                elif extra_strict_pairs and (_vi_norm_word(w_left), _vi_norm_word(w_right)) in extra_strict_pairs:
                    cost += 120.0

            # Avoid starting a cue with a Vietnamese final particle
            if a > 0 and is_vi and _vi_norm_word(word_texts[a]) in _VI_FINAL_PARTICLES:
                cost += 45.0

            total_cost = dp[a] + cost
            if total_cost < dp[b]:
                dp[b] = total_cost
                prev_idx[b] = a

    # Reconstruct optimal segmentation
    cuts: list[list[dict[str, Any]]] = []
    cur = n
    while cur > 0:
        a = prev_idx[cur]
        if a < 0:
            a = max(0, cur - 1)
        cuts.append(utterance[a:cur])
        cur = a
    cuts.reverse()
    return cuts


def _merge_orphan_token_groups(
    groups: list[list[dict[str, Any]]],
    *,
    max_line_chars: int,
    max_seg_chars: int,
    max_seg_dur_s: float,
    include_speakers: bool,
    is_vi: bool,
    max_lines: int = 2,
    extra_strict_pairs: frozenset[tuple[str, str]] | None = None,
) -> list[list[dict[str, Any]]]:
    """Merge ultra-short orphan cues (<0.38s or lone Vietnamese particle/1-word filler) into an adjacent cue safely."""
    if len(groups) < 2:
        return groups

    max_lines_lim = 1 if int(max_lines or 2) <= 1 else 2
    merged = [list(g) for g in groups if g]
    eff_seg_chars = max(max_line_chars, min(max_seg_chars, max_line_chars * max_lines_lim))

    idx = 0
    while idx < len(merged):
        g = merged[idx]
        if not g:
            merged.pop(idx)
            continue
        dur = g[-1]["end"] - g[0]["start"]
        txt = _join_word_tokens(g)
        norm_first = _vi_norm_word(g[0]["text"])
        first_is_upper = _starts_with_upper(g[0]["text"])
        g_ended = bool(g[-1].get("sentence_end") or _SENTENCE_END_RE.search(txt))
        if len(g) == 1:
            if first_is_upper and not g[0].get("is_keyterm"):
                # Never merge standalone capitalized 1-word cues ("OK", "Đây", "Trắng", "Mịn") when duration >= 0.38s
                is_orphan = dur < 0.38 and not g_ended
            else:
                is_orphan = (
                    dur < 0.45
                    or len(txt) <= 5
                    or (is_vi and norm_first in (_VI_FINAL_PARTICLES | _VI_BOUND_PREFIXES))
                )
        else:
            # Allow lowercase 2-word sentence tails ("nở nở.", "mấy chị.") to merge backward,
            # while protecting capitalized complete short sentences ("Kỳ vậy?", "Đúng rồi.")
            is_orphan = (
                dur < 0.38
                and len(g) <= 2
                and len(txt) <= 10
                and not (first_is_upper and g_ended)
            )
        if not is_orphan:
            idx += 1
            continue

        def _can_merge(left: list[dict[str, Any]], right: list[dict[str, Any]]) -> tuple[bool, float]:
            if left[-1].get("speaker", "") != right[0].get("speaker", "") and (
                left[-1].get("speaker", "") and right[0].get("speaker", "")
            ):
                return False, 9999.0
            gap = right[0]["start"] - left[-1]["end"]
            if gap > 0.35:
                return False, 9999.0
            if left[-1].get("sentence_end") or _SENTENCE_END_RE.search(left[-1]["text"]):
                return False, 9999.0
            if (
                is_vi
                and not right[0].get("is_keyterm")
                and _is_vi_sentence_boundary_between(left[-1]["text"], [t["text"] for t in right[:3]])
            ):
                return False, 9999.0
            if (
                is_vi
                and not right[0].get("is_keyterm")
                and len(left) == 1
                and _starts_with_upper(left[0]["text"])
                and len(right) >= 2
                and _starts_with_upper(right[0]["text"])
                and _starts_with_lower(right[1]["text"])
                and _VI_SYLLABLE_RE.fullmatch(_vi_norm_word(right[0]["text"]))
            ):
                return False, 9999.0
            comb = left + right
            comb_dur = comb[-1]["end"] - comb[0]["start"]
            if comb_dur > max_seg_dur_s * 1.18:
                return False, 9999.0
            pfx = f"[{comb[0]['speaker']}] " if (include_speakers and comb[0].get("speaker")) else ""
            comb_txt = f"{pfx}{_join_word_tokens(comb)}"
            seg_cap = eff_seg_chars if max_lines_lim == 1 else int(eff_seg_chars * 1.15)
            if len(comb_txt) > seg_cap:
                return False, 9999.0
            wrapped = wrap_caption_balanced(
                comb_txt,
                max_line_chars,
                lang="vi" if is_vi else "en",
                extra_strict_pairs=extra_strict_pairs,
            )
            w_lines = wrapped.split("\n")
            if len(w_lines) > max_lines_lim:
                return False, 9999.0
            if not all(_line_fits_limit(ln, max_line_chars) for ln in w_lines):
                return False, 9999.0
            return True, gap

        can_prev, gap_prev = _can_merge(merged[idx - 1], g) if idx > 0 else (False, 9999.0)
        can_next, gap_next = _can_merge(g, merged[idx + 1]) if idx + 1 < len(merged) else (False, 9999.0)

        if can_prev and can_next:
            joins_prev_cmp = _is_vi_strict_compound(
                merged[idx - 1][-1]["text"], g[0]["text"], extra_strict_pairs=extra_strict_pairs
            )
            joins_next_cmp = _is_vi_strict_compound(
                g[-1]["text"], merged[idx + 1][0]["text"], extra_strict_pairs=extra_strict_pairs
            )
            if joins_prev_cmp and not joins_next_cmp:
                merge_prev = True
            elif joins_next_cmp and not joins_prev_cmp:
                merge_prev = False
            elif is_vi and norm_first in _VI_FINAL_PARTICLES:
                merge_prev = True
            elif is_vi and (
                norm_first in _VI_BOUND_PREFIXES or _vi_norm_word(g[-1]["text"]) in _VI_BOUND_PREFIXES
            ):
                merge_prev = False
            else:
                merge_prev = gap_prev <= gap_next
        elif can_prev:
            merge_prev = True
        elif can_next:
            merge_prev = False
        else:
            idx += 1
            continue

        if merge_prev:
            merged[idx - 1].extend(g)
            merged.pop(idx)
        else:
            merged[idx + 1] = g + merged[idx + 1]
            merged.pop(idx)

    return merged


def _merge_reconciliation_keyterms(
    keyterms: list[str] | tuple[str, ...] | None,
    *,
    post_process: PostProcessConfig | None = None,
    glossary_text: str = "",
) -> list[str]:
    """Combine user priority keyterms with canonical Sunny Glossary terms when `auto_include_glossary_keyterms` is enabled."""
    merged: list[str] = []
    seen: set[str] = set()
    for term in keyterms or []:
        clean = " ".join(str(term or "").strip().split())
        if clean and clean.casefold() not in seen:
            seen.add(clean.casefold())
            merged.append(clean)
    if post_process and post_process.auto_include_glossary_keyterms and str(glossary_text or "").strip():
        _, canonical_terms = _parse_glossary(glossary_text)
        for term in canonical_terms[:200]:
            clean = " ".join(str(term or "").strip().split())
            if clean and clean.casefold() not in seen:
                seen.add(clean.casefold())
                merged.append(clean)
    return merged


def smart_words_to_srt(
    words: list[dict[str, Any]],
    params: ElevenLabsSttParams,
    *,
    post_process: PostProcessConfig | None = None,
    style: SubtitleStyleConfig | None = None,
    stats_out: dict[str, int] | None = None,
    glossary_text: str = "",
    extra_keyterms: list[str] | tuple[str, ...] | None = None,
) -> str:
    """Layer 3 Smart Vietnamese Splitter + Balanced 1/2-Line Wrapper built directly from word-level timestamps."""
    pp = post_process or PostProcessConfig()
    tokens = _normalize_word_items(words, tag_audio_events=bool(params.tag_audio_events))
    if not tokens:
        return ""

    is_vi = not params.language_code or params.language_code.lower().startswith("vi")
    if pp.collapse_colloquial_repeats:
        tokens = _collapse_colloquial_word_tokens(tokens)

    # Apply explicit Sunny Glossary wrong => right rules BEFORE fuzzy keyterms so explicit rules always win
    if pp.apply_sunny_glossary and str(glossary_text or "").strip():
        tokens = _apply_glossary_replacements_to_word_tokens(tokens, glossary_text)

    effective_kts = _merge_reconciliation_keyterms(
        [*params.keyterms, *(extra_keyterms or [])],
        post_process=pp,
        glossary_text=glossary_text,
    )
    kt_changes = 0
    if effective_kts:
        tokens, kt_changes = _apply_keyterms_to_word_tokens(tokens, effective_kts)
    if stats_out is not None:
        stats_out["keyterms_applied"] = kt_changes
    kt_strict_pairs = _extract_keyterm_strict_pairs(effective_kts)

    budget = resolve_subtitle_split_budget(params, style)
    max_lines_lim = budget["max_lines"]
    max_line_chars = budget["max_line_chars"]
    max_seg_chars = budget["max_segment_chars"]
    max_seg_dur_s = budget["max_segment_duration_s"]
    hard_silence_s = float(params.segment_on_silence_longer_than_s or 0.55)

    # Step 1: split into hard utterances at sentence-end punctuation, speaker switches, audio events,
    # silences, or unpunctuated capitalized Vietnamese sentence starts (never cutting right before a capitalized keyterm!)
    utterances: list[list[dict[str, Any]]] = []
    cur_utt: list[dict[str, Any]] = []
    for idx_tok, tok in enumerate(tokens):
        if not cur_utt:
            cur_utt.append(tok)
            continue
        prev = cur_utt[-1]
        gap = tok["start"] - prev["end"]
        speaker_changed = bool(
            tok["speaker"] and prev["speaker"] and tok["speaker"] != prev["speaker"]
        )
        event_boundary = tok["type"] != prev["type"]
        prev_ended_sentence = bool(_SENTENCE_END_RE.search(prev["text"]))
        vi_cap_boundary = False
        if is_vi and not prev_ended_sentence and not tok.get("is_keyterm"):
            next_slice = [tokens[j]["text"] for j in range(idx_tok, min(len(tokens), idx_tok + 3))]
            if _is_vi_sentence_boundary_between(prev["text"], next_slice):
                tok_norm = _vi_norm_word(tok["text"])
                prev_norm = _vi_norm_word(prev["text"])
                if (
                    gap >= 0.12
                    or tok_norm == "ok"
                    or prev_norm in _VI_FINAL_PARTICLES
                    or _begins_capitalized_vi_starter(next_slice)
                ):
                    vi_cap_boundary = True
        if (
            speaker_changed
            or event_boundary
            or prev_ended_sentence
            or vi_cap_boundary
            or gap >= hard_silence_s
        ):
            utterances.append(cur_utt)
            cur_utt = [tok]
        else:
            cur_utt.append(tok)
    if cur_utt:
        utterances.append(cur_utt)

    # Step 2: DP-segment each utterance into natural balanced cues
    # Preserve sentence-end metadata on utterance-final tokens, and strip trailing '.' / ',' before DP
    # when strip_trailing_punctuation=True so a 16-char line with '.' doesn't overflow 17 > 16 and tear compounds.
    groups: list[list[dict[str, Any]]] = []
    for utt in utterances:
        if not utt:
            continue
        utt_copy = [dict(t) for t in utt]
        if _SENTENCE_END_RE.search(utt_copy[-1]["text"]):
            utt_copy[-1]["sentence_end"] = True
        if pp.strip_trailing_punctuation or pp.clean_inner_punctuation:
            stripped_last = _strip_symbols_keep_text(
                utt_copy[-1]["text"], allow_speaker_prefix=False
            )
            if stripped_last:
                utt_copy[-1]["text"] = stripped_last
            elif not any(ch.isalnum() for ch in utt_copy[-1]["text"]):
                utt_copy.pop()
                if utt_copy:
                    utt_copy[-1]["sentence_end"] = True
        if not utt_copy:
            continue
        spk = utt_copy[0]["speaker"] if (params.include_speakers and utt_copy[0]["speaker"]) else ""
        spk_prefix = f"[{spk}] " if spk else ""
        segs = _segment_utterance_dp(
            utt_copy,
            max_line_chars=max_line_chars,
            max_seg_chars=max_seg_chars,
            max_seg_dur_s=max_seg_dur_s,
            speaker_prefix=spk_prefix,
            is_vi=is_vi,
            max_lines=max_lines_lim,
            extra_strict_pairs=kt_strict_pairs,
        )
        groups.extend(segs)

    # Step 3: Merge ultra-short orphan cues safely
    groups = _merge_orphan_token_groups(
        groups,
        max_line_chars=max_line_chars,
        max_seg_chars=max_seg_chars,
        max_seg_dur_s=max_seg_dur_s,
        include_speakers=bool(params.include_speakers),
        is_vi=is_vi,
        max_lines=max_lines_lim,
        extra_strict_pairs=kt_strict_pairs,
    )

    # Step 4: Format cues with strict 1-line mode or Balanced 2-Line Wrapper
    cues: list[SrtCue] = []
    for grp in groups:
        if not grp:
            continue
        raw_text = _join_word_tokens(grp)
        if not raw_text:
            continue
        if params.include_speakers and grp[0]["speaker"]:
            raw_text = f"[{grp[0]['speaker']}] {raw_text}"
        if max_lines_lim == 1:
            # Strict 1-line mode: never inject a line break inside a cue
            wrapped = raw_text
        elif pp.balanced_two_line_wrap:
            wrapped = wrap_caption_balanced(
                raw_text,
                max_line_chars,
                lang="vi" if is_vi else "en",
                extra_strict_pairs=kt_strict_pairs,
            )
        else:
            wrapped = _wrap_caption_text(raw_text, max_line_chars)
        if pp.strip_trailing_punctuation or pp.clean_inner_punctuation:
            cleaned_lines = [
                s_ln
                for ln in wrapped.splitlines()
                if (s_ln := _strip_symbols_keep_text(ln, allow_speaker_prefix=True))
            ]
            if not cleaned_lines:
                continue
            wrapped = "\n".join(cleaned_lines)
        cues.append(
            SrtCue(
                index=len(cues) + 1,
                start_us=round(grp[0]["start"] * 1_000_000),
                end_us=round(grp[-1]["end"] * 1_000_000),
                text=wrapped,
            )
        )

    cues = normalize_srt_cues(cues)
    if pp.snap_short_gaps:
        cues, _ = _snap_short_cue_gaps(cues, pp.max_snap_gap_s)
    return format_srt(cues)


def _words_start_with_keyterm(
    words: list[str],
    compiled_keyterms: list[dict[str, Any]],
) -> bool:
    """True when `words` starts with an exact compiled keyterm (prevents false sentence splits before product names)."""
    if not words or not compiled_keyterms:
        return False
    norms = [_split_token_punct(w)[1].casefold() for w in words[:5]]
    for kt in compiled_keyterms:
        m = kt["word_count"]
        if len(norms) >= m and norms[:m] == kt["words_cf"]:
            return True
    return False


def _split_long_cue_with_flags(
    cue: SrtCue,
    *,
    max_line_chars: int,
    max_seg_chars: int,
    lang: str = "vi",
    strip_trailing_punctuation: bool = False,
    max_lines: int = 2,
    keyterms: list[str] | tuple[str, ...] | None = None,
    max_segment_duration_s: float | None = None,
) -> tuple[list[tuple[SrtCue, bool]], int]:
    """
    Split a cue that exceeds max_lines (1 or 2) / safe visual width / TikTok duration OR mixes an embedded sentence boundary
    into balanced timed cues using proportional word timing while preserving any [speaker] prefix
    and tracking per-part sentence-end flags even when trailing '.' / ',' are stripped.
    """
    max_lines_lim = 1 if int(max_lines or 2) <= 1 else 2
    eff_seg_cap = max(max_line_chars, min(int(max_seg_chars or max_line_chars * max_lines_lim), max_line_chars * max_lines_lim))
    compiled_kts = _compile_keyterms(keyterms) if keyterms else []
    kt_strict_pairs = _extract_keyterm_strict_pairs(keyterms)
    raw_lines = [ln.strip() for ln in str(cue.text or "").splitlines() if ln.strip()]
    if not raw_lines:
        return [], 0
    spk_tag, first_body = _extract_speaker_prefix(raw_lines[0])
    spk_prefix = f"{spk_tag} " if spk_tag else ""
    body_lines = [first_body, *raw_lines[1:]] if first_body else raw_lines[1:]
    body_lines = [ln.strip() for ln in body_lines if ln.strip()]
    if not body_lines:
        if spk_tag:
            return [(SrtCue(index=cue.index, start_us=cue.start_us, end_us=cue.end_us, text=spk_tag), False)], 0
        return [], 0

    is_vi = not lang or lang.lower().startswith("vi")
    words: list[str] = []
    # Track word indices where a raw newline preceded a capitalized VI sentence start (e.g. "đậm nè\nĐây đây")
    hard_break_indices: set[int] = set()
    for ln in body_lines:
        raw_ln_words = ln.split()
        clean_ln_words: list[str] = []
        for tok in raw_ln_words:
            # Drop leading lone garbage punctuation (e.g. '.\nCòn đâu mà đánh') or standalone dashes; attach mid-cue [,.;:]
            if re.fullmatch(r"[\-–—]+", tok):
                continue
            if re.fullmatch(r"[,.;:]+", tok) and tok != "...":
                if clean_ln_words:
                    clean_ln_words[-1] = clean_ln_words[-1] + tok
                elif words:
                    words[-1] = words[-1] + tok
                continue
            clean_ln_words.append(tok)
        if not clean_ln_words:
            continue
        if (
            is_vi
            and words
            and not _words_start_with_keyterm(clean_ln_words, compiled_kts)
            and _is_vi_sentence_boundary_between(words[-1], clean_ln_words)
        ):
            hard_break_indices.add(len(words))
        words.extend(clean_ln_words)

    if not words:
        return [], 0

    # Also detect internal sentence-ending punctuation inside a multi-sentence cue (ignoring decimals like 1.5)
    for k in range(1, len(words)):
        if _SENTENCE_END_RE.search(words[k - 1]):
            hard_break_indices.add(k)

    stripped_count = 0
    cue_ended = bool(_SENTENCE_END_RE.search(words[-1]))
    fast_words = list(words)
    if strip_trailing_punctuation:
        s_last = _strip_trailing_dot_comma(fast_words[-1])
        if s_last != fast_words[-1]:
            stripped_count += 1
        if s_last:
            fast_words[-1] = s_last
        elif not any(ch.isalnum() for ch in fast_words[-1]):
            fast_words.pop()
        if not fast_words:
            return [], stripped_count

    flat = f"{spk_prefix}{' '.join(fast_words)}"
    wrapped = (
        flat
        if max_lines_lim == 1 and _line_fits_limit(flat, max_line_chars)
        else wrap_caption_balanced(flat, max_line_chars, lang=lang, extra_strict_pairs=kt_strict_pairs)
    )
    w_lines = wrapped.split("\n")
    tears_compound = (
        (is_vi or bool(kt_strict_pairs))
        and len(fast_words) >= 4
        and (cue.end_us - cue.start_us) >= 850_000
        and _lines_tear_strict_compound(w_lines, extra_strict_pairs=kt_strict_pairs)
    )
    total_dur_s = max(0.2, (cue.end_us - cue.start_us) / 1_000_000.0)
    over_tiktok_dur = bool(
        max_segment_duration_s
        and total_dur_s > float(max_segment_duration_s) * 1.15
        and len(fast_words) >= 6
        and len(flat) >= max(18, max_line_chars)
    )
    if (
        not hard_break_indices
        and not tears_compound
        and not over_tiktok_dur
        and len(w_lines) <= max_lines_lim
        and all(_line_fits_limit(ln, max_line_chars) for ln in w_lines)
        and len(flat) <= eff_seg_cap
    ):
        if strip_trailing_punctuation:
            c_lines = [
                s_ln
                for ln in w_lines
                if (s_ln := _strip_symbols_keep_text(ln, allow_speaker_prefix=True))
            ]
            if not c_lines:
                return [], stripped_count + 1
            new_wrapped = "\n".join(c_lines)
            if new_wrapped != wrapped:
                stripped_count += 1
            wrapped = new_wrapped
        return [(SrtCue(index=cue.index, start_us=cue.start_us, end_us=cue.end_us, text=wrapped), cue_ended)], stripped_count
    if len(words) < 2:
        single_txt = flat if max_lines_lim == 1 else wrapped
        if strip_trailing_punctuation:
            single_txt = "\n".join(
                s_ln
                for ln in single_txt.splitlines()
                if (s_ln := _strip_symbols_keep_text(ln, allow_speaker_prefix=True))
            )
            if not single_txt:
                return [], stripped_count + 1
        return [(SrtCue(index=cue.index, start_us=cue.start_us, end_us=cue.end_us, text=single_txt), cue_ended)], stripped_count

    # Build synthetic proportional word tokens across [cue.start_us, cue.end_us] so DP splits at natural VI boundaries
    weights = [max(1.0, float(len(_vi_norm_word(w)) or len(w))) for w in words]
    w_sum = sum(weights) or 1.0
    cursor_s = cue.start_us / 1_000_000.0
    syn_tokens: list[dict[str, Any]] = []
    for w, wt in zip(words, weights, strict=True):
        w_dur = total_dur_s * (wt / w_sum)
        syn_tokens.append(
            {
                "text": w,
                "start": cursor_s,
                "end": cursor_s + max(0.05, w_dur),
                "type": "word",
                "speaker": "",
            }
        )
        cursor_s += w_dur

    # Partition into hard sub-utterances first if embedded sentence boundaries exist
    cut_points = [0, *sorted(hard_break_indices), len(syn_tokens)]
    sub_utts = [
        syn_tokens[cut_points[j] : cut_points[j + 1]]
        for j in range(len(cut_points) - 1)
        if cut_points[j + 1] > cut_points[j]
    ]

    dp_dur_limit = (
        float(max_segment_duration_s)
        if over_tiktok_dur and max_segment_duration_s
        else max(total_dur_s, 4.0)
    )
    stripped_count = 0
    groups: list[list[dict[str, Any]]] = []
    for sub in sub_utts:
        sub_copy = [dict(t) for t in sub]
        if _SENTENCE_END_RE.search(sub_copy[-1]["text"]):
            sub_copy[-1]["sentence_end"] = True
        if strip_trailing_punctuation:
            s_last = _strip_trailing_dot_comma(sub_copy[-1]["text"])
            if s_last != sub_copy[-1]["text"]:
                stripped_count += 1
            if s_last:
                sub_copy[-1]["text"] = s_last
            elif not any(ch.isalnum() for ch in sub_copy[-1]["text"]):
                sub_copy.pop()
                if sub_copy:
                    sub_copy[-1]["sentence_end"] = True
        if not sub_copy:
            continue
        segs = _segment_utterance_dp(
            sub_copy,
            max_line_chars=max_line_chars,
            max_seg_chars=eff_seg_cap,
            max_seg_dur_s=dp_dur_limit,
            speaker_prefix=spk_prefix,
            is_vi=is_vi,
            max_lines=max_lines_lim,
            extra_strict_pairs=kt_strict_pairs,
        )
        groups.extend(segs)

    out: list[tuple[SrtCue, bool]] = []
    for grp in groups:
        if not grp:
            continue
        grp_ended = bool(grp[-1].get("sentence_end") or _SENTENCE_END_RE.search(grp[-1]["text"]))
        seg_raw = f"{spk_prefix}{_join_word_tokens(grp)}"
        if strip_trailing_punctuation:
            s_raw = _strip_trailing_dot_comma(seg_raw)
            if s_raw != seg_raw:
                stripped_count += 1
            seg_raw = s_raw
        if not seg_raw:
            continue
        seg_text = (
            seg_raw
            if max_lines_lim == 1
            else wrap_caption_balanced(seg_raw, max_line_chars, lang=lang, extra_strict_pairs=kt_strict_pairs)
        )
        if strip_trailing_punctuation:
            seg_lines = [
                s_ln
                for ln in seg_text.splitlines()
                if (s_ln := _strip_symbols_keep_text(ln, allow_speaker_prefix=True))
            ]
            if not seg_lines:
                continue
            seg_text = "\n".join(seg_lines)
        s_us = max(cue.start_us, round(grp[0]["start"] * 1_000_000))
        e_us = min(cue.end_us, round(grp[-1]["end"] * 1_000_000))
        if e_us <= s_us + 50_000:
            e_us = s_us + 100_000
        out.append((SrtCue(index=0, start_us=s_us, end_us=e_us, text=seg_text), grp_ended))
    if out:
        out[-1][0].end_us = max(out[-1][0].start_us + 50_000, cue.end_us)
    fallback_txt = flat if max_lines_lim == 1 else wrapped
    return out or [(SrtCue(index=cue.index, start_us=cue.start_us, end_us=cue.end_us, text=fallback_txt), cue_ended)], stripped_count


def _split_long_cue_proportionally(
    cue: SrtCue,
    *,
    max_line_chars: int,
    max_seg_chars: int,
    lang: str = "vi",
    strip_trailing_punctuation: bool = False,
    max_lines: int = 2,
    keyterms: list[str] | tuple[str, ...] | None = None,
    max_segment_duration_s: float | None = None,
) -> list[SrtCue]:
    """
    Split a cue that exceeds max_lines (1 or 2) / safe visual width OR mixes an embedded sentence boundary
    into balanced timed cues using proportional word timing while preserving any [speaker] prefix.
    """
    items, _ = _split_long_cue_with_flags(
        cue,
        max_line_chars=max_line_chars,
        max_seg_chars=max_seg_chars,
        lang=lang,
        strip_trailing_punctuation=strip_trailing_punctuation,
        max_lines=max_lines,
        keyterms=keyterms,
        max_segment_duration_s=max_segment_duration_s,
    )
    return [c for c, _ in items]


def _enforce_two_line_safe_cues(
    srt_text: str,
    *,
    max_line_chars: int,
    max_seg_chars: int,
    lang: str = "vi",
    snap_short_gaps: bool = True,
    max_snap_gap_s: float = 0.20,
    strip_trailing_punctuation: bool = False,
    max_lines: int = 2,
    keyterms: list[str] | tuple[str, ...] | None = None,
    max_segment_duration_s: float | None = None,
) -> str:
    """Split any cue that grew beyond max_lines (1 or 2) or safe visual width (e.g. after glossary/keyterm expansion)."""
    max_lines_lim = 1 if int(max_lines or 2) <= 1 else 2
    eff_seg_cap = max(max_line_chars, min(int(max_seg_chars or max_line_chars * max_lines_lim), max_line_chars * max_lines_lim))
    cues = parse_srt(srt_text)
    if not cues:
        return srt_text
    changed = False
    out: list[SrtCue] = []
    for cue in cues:
        lines = [ln.strip() for ln in cue.text.splitlines() if ln.strip()]
        if len(lines) > max_lines_lim or any(not _line_fits_limit(ln, max_line_chars) for ln in lines):
            parts = _split_long_cue_proportionally(
                cue,
                max_line_chars=max_line_chars,
                max_seg_chars=eff_seg_cap,
                lang=lang,
                strip_trailing_punctuation=strip_trailing_punctuation,
                max_lines=max_lines_lim,
                keyterms=keyterms,
                max_segment_duration_s=max_segment_duration_s,
            )
            if len(parts) != 1 or parts[0].text != cue.text:
                changed = True
            out.extend(parts)
        else:
            out.append(cue)
    if not changed:
        return srt_text
    norm = normalize_srt_cues(out)
    if snap_short_gaps:
        norm, _ = _snap_short_cue_gaps(norm, max_snap_gap_s)
    return format_srt(norm)


def post_process_srt(
    srt_text: str,
    post_process: PostProcessConfig,
    glossary_text: str = "",
    *,
    max_chars_per_line: int | None = None,
    lang: str = "vi",
    keyterms: list[str] | tuple[str, ...] | None = None,
    max_lines: int = 2,
) -> tuple[str, dict[str, Any]]:
    max_lines_lim = 1 if int(max_lines or 2) <= 1 else 2
    cues = parse_srt(srt_text)
    if not cues:
        return srt_text, {
            "cue_count": 0,
            "glossary_applied_cues": 0,
            "keyterms_applied_cues": 0,
            "punctuation_stripped_lines": 0,
            "inner_punctuation_cleaned_lines": 0,
            "repeats_collapsed_cues": 0,
            "gaps_snapped": 0,
        }
    effective_kts = _merge_reconciliation_keyterms(
        keyterms, post_process=post_process, glossary_text=glossary_text
    )
    kt_strict_pairs = _extract_keyterm_strict_pairs(effective_kts)
    glossary_applied = 0
    keyterms_applied = 0
    punct_stripped = 0
    inner_punct_cleaned = 0
    repeats_collapsed = 0
    processed: list[SrtCue] = []
    for cue in cues:
        raw_text = cue.text
        if post_process.collapse_colloquial_repeats:
            after_rep = _collapse_colloquial_repeats_in_text(raw_text)
            if after_rep != raw_text:
                repeats_collapsed += 1
            raw_text = after_rep

        # Apply Sunny Glossary first (explicit wrong => right rules)
        gloss_lines: list[str] = []
        cue_glossary_changed = False
        for line in raw_text.splitlines():
            cur = line.strip()
            if post_process.apply_sunny_glossary and glossary_text.strip():
                after_gloss = apply_stt_glossary(cur, glossary_text)
                if after_gloss != cur:
                    cue_glossary_changed = True
                cur = after_gloss
            if cur:
                gloss_lines.append(cur)
        if cue_glossary_changed:
            glossary_applied += 1
        cue_body = "\n".join(gloss_lines) if gloss_lines else raw_text

        # Apply priority Keyterms reconciliation & capitalization across full cue (handles multi-word terms across line breaks)
        if effective_kts and cue_body.strip():
            after_kt, kt_hits = apply_keyterms_correction(cue_body, effective_kts)
            if kt_hits > 0 and after_kt != cue_body:
                keyterms_applied += 1
                cue_body = after_kt

        new_lines: list[str] = []
        for line in cue_body.splitlines():
            cur = line.strip()
            if post_process.clean_inner_punctuation:
                after_inner = _clean_inner_punctuation_line(cur)
                if after_inner != cur:
                    inner_punct_cleaned += 1
                cur = after_inner
            if post_process.strip_trailing_punctuation or post_process.clean_inner_punctuation:
                after_punct = _strip_trailing_dot_comma(cur)
                if after_punct != cur:
                    punct_stripped += 1
                cur = after_punct
            if cur:
                new_lines.append(cur)
        if not new_lines:
            # Drop punctuation-only garbage cues (e.g. lone '.') when stripping emptied them
            if not any(ch.isalnum() for ch in cue.text):
                continue
            final_text = cue.text
        else:
            final_text = "\n".join(new_lines)
        if max_chars_per_line and max_lines_lim == 1:
            final_text = " ".join(final_text.split())
        elif max_chars_per_line and post_process.balanced_two_line_wrap:
            final_text = wrap_caption_balanced(
                final_text, max_chars_per_line, lang=lang, extra_strict_pairs=kt_strict_pairs
            )
        elif max_chars_per_line:
            final_text = _wrap_caption_text(final_text, max_chars_per_line)
        if max_chars_per_line and post_process.strip_trailing_punctuation:
            stripped_lines = [
                _strip_trailing_dot_comma(ln) for ln in final_text.splitlines() if ln.strip()
            ]
            final_text = "\n".join(ln for ln in stripped_lines if ln)
            if not final_text:
                continue
        processed.append(
            SrtCue(
                index=len(processed) + 1,
                start_us=cue.start_us,
                end_us=cue.end_us,
                text=final_text,
            )
        )

    gaps_snapped = 0
    if post_process.snap_short_gaps:
        processed, gaps_snapped = _snap_short_cue_gaps(processed, post_process.max_snap_gap_s)

    return format_srt(processed), {
        "cue_count": len(processed),
        "glossary_applied_cues": glossary_applied,
        "keyterms_applied_cues": keyterms_applied,
        "punctuation_stripped_lines": punct_stripped,
        "inner_punctuation_cleaned_lines": inner_punct_cleaned,
        "repeats_collapsed_cues": repeats_collapsed,
        "gaps_snapped": gaps_snapped,
    }


def _repair_torn_cross_cue_compounds(
    cues: list[SrtCue],
    *,
    max_line_chars: int,
    max_seg_chars: int,
    max_seg_dur_us: int = 3_500_000,
    lang: str = "vi",
    ended_flags: list[bool] | None = None,
    max_lines: int = 2,
    extra_strict_pairs: frozenset[tuple[str, str]] | None = None,
) -> tuple[list[SrtCue], int]:
    """
    Pull or push 1 boundary word across adjacent tiny-gap cues when server SRT tore a strict
    2-word Vietnamese compound or multi-word keyterm (e.g. 'cá | tính', 'Sunny | Gems', 'bản | đũa').
    """
    max_lines_lim = 1 if int(max_lines or 2) <= 1 else 2
    eff_seg_cap = max(max_line_chars, min(int(max_seg_chars or max_line_chars * max_lines_lim), max_line_chars * max_lines_lim))
    is_vi = not lang or lang.lower().startswith("vi")
    if (not is_vi and not extra_strict_pairs) or len(cues) < 2:
        return cues, 0

    out = [SrtCue(index=c.index, start_us=c.start_us, end_us=c.end_us, text=c.text) for c in cues]
    repaired = 0

    for i in range(len(out) - 1):
        a = out[i]
        b = out[i + 1]
        gap_us = b.start_us - a.end_us
        if gap_us < 0 or gap_us > 220_000:
            continue
        spk_a, body_a = _extract_speaker_prefix(" ".join(a.text.split()))
        spk_b, body_b = _extract_speaker_prefix(" ".join(b.text.split()))
        if spk_a != spk_b and (spk_a or spk_b):
            continue
        if (ended_flags and i < len(ended_flags) and ended_flags[i]) or _SENTENCE_END_RE.search(body_a):
            continue
        a_words = body_a.split()
        b_words = body_b.split()
        if not a_words or not b_words or (len(a_words) < 2 and len(b_words) < 2):
            continue
        is_kt_pair = bool(
            extra_strict_pairs and (_vi_norm_word(a_words[-1]), _vi_norm_word(b_words[0])) in extra_strict_pairs
        )
        if _starts_with_upper(b_words[0]) and not is_kt_pair:
            continue
        if not _is_vi_strict_compound(a_words[-1], b_words[0], extra_strict_pairs=extra_strict_pairs):
            continue

        pfx = f"{spk_a} " if spk_a else ""
        a_weights = [max(1.0, float(len(_vi_norm_word(w)) or len(w))) for w in a_words]
        b_weights = [max(1.0, float(len(_vi_norm_word(w)) or len(w))) for w in b_words]
        a_w_sum = sum(a_weights) or 1.0
        b_w_sum = sum(b_weights) or 1.0

        def _eval_candidate(
            new_a_words: list[str],
            new_b_words: list[str],
            new_a_end_us: int,
            new_b_start_us: int,
            *,
            pfx_str: str = pfx,
            cue_a: SrtCue = a,
            cue_b: SrtCue = b,
        ) -> tuple[float, SrtCue, SrtCue] | None:
            if not new_a_words or not new_b_words:
                return None
            # Never leave a pure vocative particle ('ơi') starting the second cue
            if _vi_norm_word(new_b_words[0]) == "ơi":
                return None
            new_a_dur = new_a_end_us - cue_a.start_us
            new_b_dur = cue_b.end_us - new_b_start_us
            if new_a_dur < 220_000 or new_b_dur < 220_000:
                return None
            dur_cap = max(int(max_seg_dur_us * 1.18), cue_a.duration_us, cue_b.duration_us)
            if new_a_dur > dur_cap or new_b_dur > dur_cap:
                return None
            if new_a_end_us > new_b_start_us:
                return None
            raw_a = f"{pfx_str}{' '.join(new_a_words)}".strip()
            raw_b = f"{pfx_str}{' '.join(new_b_words)}".strip()
            if len(raw_a) > eff_seg_cap or len(raw_b) > eff_seg_cap:
                return None
            wrap_a = (
                raw_a
                if max_lines_lim == 1
                else wrap_caption_balanced(raw_a, max_line_chars, lang=lang, extra_strict_pairs=extra_strict_pairs)
            )
            wrap_b = (
                raw_b
                if max_lines_lim == 1
                else wrap_caption_balanced(raw_b, max_line_chars, lang=lang, extra_strict_pairs=extra_strict_pairs)
            )
            la = wrap_a.split("\n")
            lb = wrap_b.split("\n")
            if len(la) > max_lines_lim or len(lb) > max_lines_lim:
                return None
            if not (all(_line_fits_limit(ln, max_line_chars) for ln in la) and all(_line_fits_limit(ln, max_line_chars) for ln in lb)):
                return None
            if _lines_tear_strict_compound(la, extra_strict_pairs=extra_strict_pairs) or _lines_tear_strict_compound(
                lb, extra_strict_pairs=extra_strict_pairs
            ):
                return None

            # Reject creating a new torn strict compound across the repaired boundary
            if _is_vi_strict_compound(new_a_words[-1], new_b_words[0], extra_strict_pairs=extra_strict_pairs):
                return None

            score = abs(len(raw_a) - len(raw_b)) * 0.5
            if len(new_a_words) == 1 or len(new_b_words) == 1:
                score += 45.0
            if _vi_norm_word(new_a_words[-1]) in _VI_BOUND_PREFIXES:
                score += 32.0
            if (
                len(new_a_words) >= 2
                and not _SENTENCE_END_RE.search(new_a_words[-1])
                and (_vi_norm_word(new_a_words[-2]), _vi_norm_word(new_a_words[-1]))
                in {("tại", "sao"), ("lý", "do"), ("nói", "chung"), ("nhiều", "khi")}
            ):
                score += 24.0
            if _vi_norm_word(new_b_words[0]) in _VI_FINAL_PARTICLES:
                score += 32.0
            if len(la) == 2 and len(la[1].split()) == 1 and len(la[1]) <= 5:
                score += 24.0
            if len(lb) == 2 and len(lb[1].split()) == 1 and len(lb[1]) <= 5:
                score += 24.0
            if len(la) == 2 and _is_vi_indivisible_pair(
                la[0].split()[-1], la[1].split()[0], extra_strict_pairs=extra_strict_pairs
            ):
                score += 38.0
            if len(lb) == 2 and _is_vi_indivisible_pair(
                lb[0].split()[-1], lb[1].split()[0], extra_strict_pairs=extra_strict_pairs
            ):
                score += 38.0
            return (
                score,
                SrtCue(index=cue_a.index, start_us=cue_a.start_us, end_us=new_a_end_us, text=wrap_a),
                SrtCue(index=cue_b.index, start_us=new_b_start_us, end_us=cue_b.end_us, text=wrap_b),
            )

        best: tuple[float, SrtCue, SrtCue] | None = None

        # Candidate 1: Push a_words[-1] forward to start of cue b
        if len(a_words) >= 2 and not _is_vi_strict_compound(
            a_words[-2], a_words[-1], extra_strict_pairs=extra_strict_pairs
        ):
            delta_us = round(a.duration_us * (a_weights[-1] / a_w_sum))
            cand_push = _eval_candidate(
                a_words[:-1],
                [a_words[-1], *b_words],
                a.end_us - delta_us,
                a.end_us - delta_us,
            )
            if cand_push is not None:
                best = cand_push

        # Candidate 2: Pull b_words[0] backward to end of cue a
        if len(b_words) >= 2 and not _is_vi_strict_compound(
            b_words[0], b_words[1], extra_strict_pairs=extra_strict_pairs
        ):
            delta_us = round(b.duration_us * (b_weights[0] / b_w_sum))
            cand_pull = _eval_candidate(
                [*a_words, b_words[0]],
                b_words[1:],
                b.start_us + delta_us,
                b.start_us + delta_us,
            )
            if cand_pull is not None and (best is None or cand_pull[0] < best[0]):
                best = cand_pull

        if best is not None:
            out[i] = best[1]
            out[i + 1] = best[2]
            repaired += 1

    return out, repaired


def resplit_srt_cues(
    srt_text: str,
    *,
    max_chars_per_line: int,
    max_segment_chars: int | None = None,
    max_segment_duration_s: float | None = None,
    post_process: PostProcessConfig,
    glossary_text: str = "",
    lang: str = "vi",
    max_lines: int = 2,
    keyterms: list[str] | tuple[str, ...] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Fallback local re-splitter when cached words[] are unavailable: splits long cues, merges tiny orphans, wraps cleanly."""
    cues = normalize_srt_cues(parse_srt(srt_text))
    if not cues:
        return srt_text, {
            "cue_count": 0,
            "split_cues": 0,
            "merged_orphans": 0,
            "repaired_compounds": 0,
            "keyterms_applied_cues": 0,
        }

    max_lines_lim = 1 if int(max_lines or 2) <= 1 else 2
    eff_line = max(8, int(max_chars_per_line))
    derived_seg = eff_line * max_lines_lim
    eff_seg = (
        max(eff_line, min(int(max_segment_chars), derived_seg))
        if max_segment_chars is not None
        else derived_seg
    )
    auto_dur_s = compute_tiktok_max_segment_duration_s(max_lines=max_lines_lim, max_line_chars=eff_line)
    eff_dur_s = float(max_segment_duration_s or auto_dur_s)
    eff_dur_us = max(500_000, round(eff_dur_s * 1_000_000))
    is_vi = not lang or lang.lower().startswith("vi")
    effective_kts = _merge_reconciliation_keyterms(
        keyterms, post_process=post_process, glossary_text=glossary_text
    )
    compiled_kts = _compile_keyterms(effective_kts) if effective_kts else []
    kt_strict_pairs = _extract_keyterm_strict_pairs(effective_kts)

    # 1. Clean text, apply glossary + keyterms & collapse repeats per cue first, deferring trailing period/comma stripping
    #    and gap snapping until Step 2 (where sentence-end flags are extracted before stripping) and Step 5 (gap snapping).
    pre_pp = post_process.model_copy(
        update={
            "strip_trailing_punctuation": False,
            "clean_inner_punctuation": False,
            "snap_short_gaps": False,
        }
    )
    cleaned_srt, pp_stats = post_process_srt(
        srt_text,
        pre_pp,
        glossary_text,
        lang=lang,
        keyterms=effective_kts,
        max_lines=max_lines_lim,
    )
    cues = normalize_srt_cues(parse_srt(cleaned_srt))

    # 2. Split any cue that exceeds max_lines / safe width / TikTok duration, mixes sentence boundaries, or tears a strict compound.
    #    Record per-part `ended_flags` before stripping trailing '.' / ',' so tight lines don't falsely overflow.
    split_list: list[SrtCue] = []
    ended_flags: list[bool] = []
    split_count = 0
    punct_stripped = int(pp_stats.get("punctuation_stripped_lines", 0))
    for cue in cues:
        part_items, local_stripped = _split_long_cue_with_flags(
            cue,
            max_line_chars=eff_line,
            max_seg_chars=eff_seg,
            lang=lang,
            strip_trailing_punctuation=(
                post_process.strip_trailing_punctuation or post_process.clean_inner_punctuation
            ),
            max_lines=max_lines_lim,
            keyterms=effective_kts,
            max_segment_duration_s=eff_dur_s,
        )
        punct_stripped += local_stripped
        if len(part_items) > 1:
            split_count += 1
        for part_cue, part_ended in part_items:
            split_list.append(part_cue)
            ended_flags.append(part_ended)

    # 3. Merge tiny orphan cues (<0.38s or lowercase 1-word tails/prefixes) if safe (never crossing speaker/sentence boundaries)
    merged_orphans = 0
    i = 0
    while i < len(split_list):
        c = split_list[i]
        c_ended = ended_flags[i] or bool(_SENTENCE_END_RE.search(c.text.strip()))
        _spk_c, body_c = _extract_speaker_prefix(" ".join(c.text.split()))
        words = body_c.split()
        dur_s = (c.end_us - c.start_us) / 1_000_000.0
        first_is_upper = bool(words and _starts_with_upper(words[0]))
        norm_w0 = _vi_norm_word(words[0]) if words else ""
        if len(words) == 1:
            if first_is_upper:
                # Never merge standalone capitalized 1-word cues ("OK", "Đây", "Trắng", "Mịn") when duration >= 0.38s
                is_orphan = dur_s < 0.38 and not c_ended
            else:
                is_orphan = (
                    dur_s < 0.45
                    or len(body_c) <= 5
                    or (is_vi and norm_w0 in (_VI_FINAL_PARTICLES | _VI_BOUND_PREFIXES))
                )
        else:
            # Allow lowercase 2-word sentence tails ("nở nở.", "hẹ đó.") to merge backward,
            # while protecting capitalized complete short sentences ("Kỳ vậy?", "Đúng rồi.")
            is_orphan = (
                bool(words)
                and dur_s < 0.38
                and len(words) <= 2
                and len(body_c) <= 10
                and not (first_is_upper and c_ended)
            )
        if not is_orphan or len(split_list) < 2:
            i += 1
            continue

        def _try_combine(a: SrtCue, a_ended: bool, b: SrtCue) -> tuple[str | None, float]:
            gap_s = (b.start_us - a.end_us) / 1_000_000.0
            if gap_s > 0.35 or (b.end_us - a.start_us) > int(eff_dur_us * 1.15):
                return None, 9999.0
            if a_ended or _SENTENCE_END_RE.search(a.text.strip()):
                return None, 9999.0
            spk_a, body_a = _extract_speaker_prefix(" ".join(a.text.split()))
            spk_b, body_b = _extract_speaker_prefix(" ".join(b.text.split()))
            # Never merge across different speakers/channels (or tagged vs untagged speaker)
            if spk_a != spk_b and (spk_a or spk_b):
                return None, 9999.0
            # Never glue a lowercase tail word forward onto a capitalized Vietnamese sentence start
            a_words = body_a.split()
            b_words = body_b.split()
            b_starts_kt = _words_start_with_keyterm(b_words, compiled_kts)
            if (
                is_vi
                and a_words
                and b_words
                and not b_starts_kt
                and _is_vi_sentence_boundary_between(a_words[-1], b_words)
            ):
                return None, 9999.0
            if (
                is_vi
                and not b_starts_kt
                and len(a_words) == 1
                and _starts_with_upper(a_words[0])
                and len(b_words) >= 2
                and _starts_with_upper(b_words[0])
                and _starts_with_lower(b_words[1])
                and _VI_SYLLABLE_RE.fullmatch(_vi_norm_word(b_words[0]))
            ):
                return None, 9999.0
            body_comb = f"{body_a} {body_b}".strip()
            if post_process.collapse_colloquial_repeats:
                body_comb = _collapse_colloquial_repeats_in_text(body_comb)
            pfx = f"{spk_a} " if spk_a else ""
            comb = f"{pfx}{body_comb}".strip()
            comb_cap = eff_seg if max_lines_lim == 1 else int(eff_seg * 1.12)
            if len(comb) > comb_cap:
                return None, 9999.0
            wrapped = (
                comb
                if max_lines_lim == 1
                else wrap_caption_balanced(comb, eff_line, lang=lang, extra_strict_pairs=kt_strict_pairs)
            )
            w_lines = wrapped.split("\n")
            if len(w_lines) > max_lines_lim or any(not _line_fits_limit(ln, eff_line) for ln in w_lines):
                return None, 9999.0
            return wrapped, gap_s

        prev_comb, prev_gap = (
            _try_combine(split_list[i - 1], ended_flags[i - 1], c) if i > 0 else (None, 9999.0)
        )
        next_comb, next_gap = (
            _try_combine(c, c_ended, split_list[i + 1]) if i + 1 < len(split_list) else (None, 9999.0)
        )
        if prev_comb is not None and next_comb is not None:
            _ps, p_body = _extract_speaker_prefix(" ".join(split_list[i - 1].text.split()))
            _ns, n_body = _extract_speaker_prefix(" ".join(split_list[i + 1].text.split()))
            p_words = p_body.split()
            n_words = n_body.split()
            joins_prev_cmp = bool(
                (is_vi or kt_strict_pairs)
                and p_words
                and _is_vi_strict_compound(p_words[-1], words[0], extra_strict_pairs=kt_strict_pairs)
            )
            joins_next_cmp = bool(
                (is_vi or kt_strict_pairs)
                and n_words
                and _is_vi_strict_compound(words[-1], n_words[0], extra_strict_pairs=kt_strict_pairs)
            )
            if joins_prev_cmp and not joins_next_cmp:
                merge_prev = True
            elif joins_next_cmp and not joins_prev_cmp:
                merge_prev = False
            elif is_vi and norm_w0 in _VI_FINAL_PARTICLES:
                merge_prev = True
            elif is_vi and (
                norm_w0 in _VI_BOUND_PREFIXES or _vi_norm_word(words[-1]) in _VI_BOUND_PREFIXES
            ):
                merge_prev = False
            else:
                merge_prev = prev_gap <= next_gap
        elif prev_comb is not None:
            merge_prev = True
        elif next_comb is not None:
            merge_prev = False
        else:
            i += 1
            continue

        if merge_prev and prev_comb is not None:
            split_list[i - 1] = SrtCue(
                index=0,
                start_us=split_list[i - 1].start_us,
                end_us=c.end_us,
                text=prev_comb,
            )
            ended_flags[i - 1] = c_ended
            split_list.pop(i)
            ended_flags.pop(i)
            merged_orphans += 1
        elif next_comb is not None:
            split_list[i + 1] = SrtCue(
                index=0,
                start_us=c.start_us,
                end_us=split_list[i + 1].end_us,
                text=next_comb,
            )
            split_list.pop(i)
            ended_flags.pop(i)
            merged_orphans += 1

    # 4. Repair strict 2-word Vietnamese compounds & multi-word keyterms torn across adjacent tiny-gap cue boundaries
    split_list, repaired_compounds = _repair_torn_cross_cue_compounds(
        split_list,
        max_line_chars=eff_line,
        max_seg_chars=eff_seg,
        max_seg_dur_us=eff_dur_us,
        lang=lang,
        ended_flags=ended_flags,
        max_lines=max_lines_lim,
        extra_strict_pairs=kt_strict_pairs,
    )

    # 5. Strip any remaining line-end '.' / ',' after merging/repair, drop empty punctuation-only cues,
    #    and re-wrap cleanly if stripping shortened a line.
    if post_process.strip_trailing_punctuation or post_process.clean_inner_punctuation:
        cleaned_cues: list[SrtCue] = []
        for cue in split_list:
            new_lines: list[str] = []
            cue_changed = False
            for ln in cue.text.splitlines():
                cur = ln.strip()
                after_p = _strip_trailing_dot_comma(cur)
                if after_p != cur:
                    punct_stripped += 1
                    cue_changed = True
                if after_p:
                    new_lines.append(after_p)
            if not new_lines:
                if not any(ch.isalnum() for ch in cue.text):
                    continue
                new_text = cue.text
            else:
                new_text = "\n".join(new_lines)
                if cue_changed and max_lines_lim >= 2 and post_process.balanced_two_line_wrap:
                    rewrapped = wrap_caption_balanced(
                        new_text, eff_line, lang=lang, extra_strict_pairs=kt_strict_pairs
                    )
                    if len(rewrapped.splitlines()) <= max_lines_lim:
                        new_text = rewrapped
            cleaned_cues.append(
                SrtCue(
                    index=cue.index,
                    start_us=cue.start_us,
                    end_us=cue.end_us,
                    text=new_text,
                )
            )
        split_list = cleaned_cues
        pp_stats = {**pp_stats, "punctuation_stripped_lines": punct_stripped}
    else:
        pp_stats = {**pp_stats, "punctuation_stripped_lines": punct_stripped}

    final_cues = normalize_srt_cues(split_list)
    gaps_snapped = 0
    if post_process.snap_short_gaps:
        final_cues, gaps_snapped = _snap_short_cue_gaps(final_cues, post_process.max_snap_gap_s)
    return format_srt(final_cues), {
        **pp_stats,
        "cue_count": len(final_cues),
        "split_cues": split_count,
        "merged_orphans": merged_orphans,
        "repaired_compounds": repaired_compounds,
        "gaps_snapped": gaps_snapped,
    }


def auto_fit_srt_for_tiktok(
    srt_text: str,
    style: SubtitleStyleConfig,
    *,
    params: ElevenLabsSttParams | None = None,
    post_process: PostProcessConfig | None = None,
    glossary_text: str = "",
    words: list[dict[str, Any]] | None = None,
    prefer_words: bool = False,
) -> dict[str, Any]:
    """
    Layer 4 1-tap auto-fit: tighten all cues to fit TikTok horizontal safe width & <= max_lines (1 or 2).
    Respects horizontal clearance at user's chosen `x_percent` and NEVER overrides user's y_percent / x_percent!
    """
    stt = params or ElevenLabsSttParams()
    pp = post_process or PostProcessConfig()
    # Force width protection during auto-fit calculation so cues fit inside the 72% TikTok safe width
    fit_style = style.model_copy(update={"safe_width_protect": True})
    budget = resolve_subtitle_split_budget(stt, fit_style)
    max_lines_lim = budget["max_lines"]
    target_line_chars = budget["max_line_chars"]
    target_seg_chars = budget["max_segment_chars"]
    target_dur_s = budget["max_segment_duration_s"]
    lang = stt.language_code or "vi"

    before_safety = analyze_srt_tiktok_safety(
        srt_text,
        fit_style,
        max_chars_override=target_line_chars,
        max_lines=max_lines_lim,
    )

    effective_kts = _merge_reconciliation_keyterms(
        stt.keyterms, post_process=pp, glossary_text=glossary_text
    )
    source = "srt_cues"
    if prefer_words and words:
        fit_params = stt.model_copy(
            update={
                "max_lines": max_lines_lim,
                "max_characters_per_line": target_line_chars,
                "max_segment_chars": target_seg_chars,
                "max_segment_duration_s": target_dur_s,
            }
        )
        fit_pp = pp.model_copy(update={"smart_vi_split": True, "balanced_two_line_wrap": True})
        smart_stats: dict[str, int] = {}
        rebuilt = smart_words_to_srt(
            words,
            fit_params,
            post_process=fit_pp,
            style=fit_style,
            stats_out=smart_stats,
            glossary_text=glossary_text,
            extra_keyterms=effective_kts,
        )
        fitted_srt, stats = post_process_srt(
            rebuilt,
            fit_pp,
            glossary_text,
            max_chars_per_line=target_line_chars,
            lang=lang,
            keyterms=effective_kts,
            max_lines=max_lines_lim,
        )
        if smart_stats.get("keyterms_applied"):
            stats["keyterms_applied_cues"] = int(stats.get("keyterms_applied_cues", 0)) + int(
                smart_stats["keyterms_applied"]
            )
        fitted_srt = _enforce_two_line_safe_cues(
            fitted_srt,
            max_line_chars=target_line_chars,
            max_seg_chars=target_seg_chars,
            lang=lang,
            snap_short_gaps=fit_pp.snap_short_gaps,
            max_snap_gap_s=fit_pp.max_snap_gap_s,
            strip_trailing_punctuation=fit_pp.strip_trailing_punctuation,
            max_lines=max_lines_lim,
            keyterms=effective_kts,
            max_segment_duration_s=target_dur_s,
        )
        source = "cached_words"
    else:
        fit_pp = pp.model_copy(update={"balanced_two_line_wrap": True})
        fitted_srt, stats = resplit_srt_cues(
            srt_text,
            max_chars_per_line=target_line_chars,
            max_segment_chars=target_seg_chars,
            max_segment_duration_s=target_dur_s,
            post_process=fit_pp,
            glossary_text=glossary_text,
            lang=lang,
            max_lines=max_lines_lim,
            keyterms=effective_kts,
        )

    after_safety = analyze_srt_tiktok_safety(
        fitted_srt,
        fit_style,
        max_chars_override=target_line_chars,
        max_lines=max_lines_lim,
    )
    return {
        "ok": True,
        "source": source,
        "srt_text": fitted_srt,
        "cue_count": after_safety["total_cues"],
        "max_lines": max_lines_lim,
        "target_max_chars_per_line": target_line_chars,
        "target_max_segment_duration_s": target_dur_s,
        "stats": stats,
        "before_safety": before_safety,
        "tiktok_safety": after_safety,
    }


def _wrap_caption_text(text: str, max_chars_per_line: int | None) -> str:
    text = " ".join(text.split())
    if not max_chars_per_line or len(text) <= max_chars_per_line:
        return text
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= max_chars_per_line:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def words_to_srt(
    words: list[dict[str, Any]],
    params: ElevenLabsSttParams,
    *,
    style: SubtitleStyleConfig | None = None,
) -> str:
    """Fallback SRT builder from ElevenLabs JSON words[] if additional_formats SRT is absent."""
    budget = resolve_subtitle_split_budget(params, style)
    max_lines_lim = budget["max_lines"]
    max_seg_chars = budget["max_segment_chars"]
    max_seg_dur_s = budget["max_segment_duration_s"]
    max_line_chars = budget["max_line_chars"]
    silence_gap_s = params.segment_on_silence_longer_than_s or 0.85
    lang = params.language_code or "vi"

    tokens = _normalize_word_items(words, tag_audio_events=bool(params.tag_audio_events))
    if not tokens:
        return ""

    if params.keyterms:
        tokens, _ = _apply_keyterms_to_word_tokens(tokens, params.keyterms)
    kt_strict_pairs = _extract_keyterm_strict_pairs(params.keyterms)

    cues: list[SrtCue] = []
    buf: list[dict[str, Any]] = []

    def _buf_prefix(items: list[dict[str, Any]]) -> str:
        return f"[{items[0]['speaker']}] " if (params.include_speakers and items and items[0].get("speaker")) else ""

    def flush() -> None:
        if not buf:
            return
        raw_text = _join_word_tokens(buf)
        if not raw_text:
            buf.clear()
            return
        raw_text = f"{_buf_prefix(buf)}{raw_text}"
        if max_lines_lim == 1:
            wrapped = raw_text
        else:
            wrapped = wrap_caption_balanced(
                raw_text, max_line_chars, lang=lang, extra_strict_pairs=kt_strict_pairs
            )
        cues.append(
            SrtCue(
                index=len(cues) + 1,
                start_us=round(buf[0]["start"] * 1_000_000),
                end_us=round(buf[-1]["end"] * 1_000_000),
                text=wrapped,
            )
        )
        buf.clear()

    def _items_fit_budget(items: list[dict[str, Any]]) -> bool:
        if not items:
            return True
        txt = f"{_buf_prefix(items)}{_join_word_tokens(items)}"
        if max_lines_lim == 1:
            return _line_fits_limit(txt, max_line_chars)
        wrapped_cand = wrap_caption_balanced(
            txt, max_line_chars, lang=lang, extra_strict_pairs=kt_strict_pairs
        )
        w_lines = wrapped_cand.split("\n")
        return (
            len(txt) <= max_seg_chars
            and len(w_lines) <= 2
            and all(_line_fits_limit(ln, max_line_chars) for ln in w_lines)
        )

    for tok in tokens:
        if not buf:
            buf.append(tok)
            continue
        pfx = _buf_prefix(buf)
        cur_text = f"{pfx}{_join_word_tokens(buf)}"
        next_dur = tok["end"] - buf[0]["start"]
        gap = tok["start"] - buf[-1]["end"]
        speaker_changed = (
            params.include_speakers
            and tok["speaker"]
            and buf[-1]["speaker"]
            and tok["speaker"] != buf[-1]["speaker"]
        )
        prev_sentence_end = bool(re.search(r"[.!?…]$", buf[-1]["text"]))
        exceeds_budget = not _items_fit_budget([*buf, tok])
        if (
            speaker_changed
            or exceeds_budget
            or next_dur > max_seg_dur_s
            or gap >= silence_gap_s
            or (prev_sentence_end and len(cur_text) >= max(12, max_seg_chars // 2))
        ):
            # Avoid tearing a multi-word keyterm across cues when moving its prefix to the next cue fits safely
            carry: list[dict[str, Any]] = []
            tok_kt_grp = tok.get("keyterm_group")
            if (
                not speaker_changed
                and tok_kt_grp
                and buf[-1].get("keyterm_group") == tok_kt_grp
            ):
                kt_start = len(buf) - 1
                while kt_start > 0 and buf[kt_start - 1].get("keyterm_group") == tok_kt_grp:
                    kt_start -= 1
                if kt_start > 0 and _items_fit_budget([*buf[kt_start:], tok]):
                    carry = buf[kt_start:]
                    del buf[kt_start:]
            flush()
            if carry:
                buf.extend(carry)
        buf.append(tok)
    flush()
    return format_srt(cues)


# ---------------------------------------------------------------------------
# CapCut Draft Discovery, Track Classification & FFmpeg Audio Export
# ---------------------------------------------------------------------------


def _resolve_material_path(raw_path: str, draft_dir: Path) -> Path | None:
    raw = str(raw_path or "").strip()
    if not raw:
        return None
    if _PLACEHOLDER_RE.search(raw):
        rel = _PLACEHOLDER_RE.sub("", raw).lstrip("\\/")
        candidate = (draft_dir / rel).resolve()
        if candidate.is_file():
            return candidate
    p = Path(raw)
    if p.is_file():
        return p.resolve()
    if not p.is_absolute():
        rel_cand = (draft_dir / p).resolve()
        if rel_cand.is_file():
            return rel_cand
    # Fallback search by filename inside draft_dir/assets or Resources
    name = p.name
    if name:
        for sub in ("assets", "Resources", "materials"):
            sub_dir = draft_dir / sub
            if sub_dir.is_dir():
                for found in sub_dir.rglob(name):
                    if found.is_file():
                        return found.resolve()
    return None


def _media_has_audio_stream(media_path: Path, probe_cache: dict[str, bool]) -> bool:
    key = str(media_path)
    if key in probe_cache:
        return probe_cache[key]
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        probe_cache[key] = True
        return True
    try:
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-select_streams",
                "a",
                "-show_entries",
                "stream=codec_type",
                "-of",
                "csv=p=0",
                str(media_path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        has_audio = "audio" in (proc.stdout or "").lower()
    except (OSError, subprocess.SubprocessError):
        has_audio = False
    probe_cache[key] = has_audio
    return has_audio


def _resolve_segment_speed(
    seg: dict[str, Any], speeds_by_id: dict[str, float]
) -> float:
    raw = seg.get("speed")
    try:
        if raw is not None and math.isfinite(float(raw)) and abs(float(raw) - 1.0) >= 0.01:
            return float(raw)
    except (TypeError, ValueError):
        pass
    for ref in seg.get("extra_material_refs") or []:
        ref_id = str(ref or "")
        if ref_id in speeds_by_id:
            spd = speeds_by_id[ref_id]
            if math.isfinite(spd) and spd > 0:
                return spd
    try:
        if raw is not None and math.isfinite(float(raw)) and float(raw) > 0:
            return float(raw)
    except (TypeError, ValueError):
        pass
    return 1.0


CAPCUT_MUTED_VOLUME_EPS = 0.005
STRAY_TAIL_MIN_GAP_S = 15.0
STRAY_TAIL_MIN_MAIN_END_S = 4.0


def _detect_stray_tail_segments(
    segments: list[dict[str, Any]],
    *,
    min_gap_s: float = STRAY_TAIL_MIN_GAP_S,
    min_main_end_s: float = STRAY_TAIL_MIN_MAIN_END_S,
) -> dict[str, Any] | None:
    """Detect an isolated stray/forgotten clip cluster at the end of the timeline after a long silent gap."""
    if len(segments) < 2:
        return None
    intervals = sorted(
        (
            max(0, int(s.get("target_start_us") or 0)),
            max(0, int(s.get("target_start_us") or 0)) + max(0, int(s.get("target_duration_us") or 0)),
        )
        for s in segments
        if int(s.get("target_duration_us") or 0) > 0
    )
    if len(intervals) < 2:
        return None
    min_gap_us = round(min_gap_s * 1_000_000)
    clusters: list[list[int]] = [[intervals[0][0], intervals[0][1]]]
    for st_us, en_us in intervals[1:]:
        if st_us - clusters[-1][1] >= min_gap_us:
            clusters.append([st_us, en_us])
        else:
            clusters[-1][1] = max(clusters[-1][1], en_us)
    if len(clusters) < 2:
        return None
    main_end_us = clusters[-2][1]
    tail_start_us, full_end_us = clusters[-1]
    gap_us = tail_start_us - main_end_us
    if main_end_us < round(min_main_end_s * 1_000_000) or gap_us < min_gap_us:
        return None
    return {
        "has_stray_tail": True,
        "main_end_s": round(main_end_us / 1_000_000.0, 2),
        "tail_start_s": round(tail_start_us / 1_000_000.0, 2),
        "full_end_s": round(full_end_us / 1_000_000.0, 2),
        "gap_s": round(gap_us / 1_000_000.0, 1),
    }


def _compact_timeline_spans(
    raw_spans: list[tuple[float, float]],
    *,
    max_spans: int = 48,
) -> list[list[float]]:
    if not raw_spans:
        return []
    ordered = sorted((max(0.0, s), max(s, e)) for s, e in raw_spans if e > s)
    if not ordered:
        return []
    merged: list[list[float]] = []
    for st_s, en_s in ordered:
        if merged and st_s - merged[-1][1] <= 0.08:
            merged[-1][1] = max(merged[-1][1], en_s)
        else:
            merged.append([st_s, en_s])
    while len(merged) > max_spans:
        # Merge the closest neighboring pair so visual density stays faithful
        best_idx = 0
        best_gap = float("inf")
        for i in range(len(merged) - 1):
            gap = merged[i + 1][0] - merged[i][1]
            if gap < best_gap:
                best_gap = gap
                best_idx = i
        merged[best_idx][1] = max(merged[best_idx][1], merged[best_idx + 1][1])
        merged.pop(best_idx + 1)
    return [[round(a, 2), round(b, 2)] for a, b in merged]


def _is_valid_unencrypted_media_header(header: bytes) -> bool:
    if len(header) < 4:
        return False
    if header.startswith((b"RIFF", b"ID3", b"OggS", b"fLaC", b"\x1a\x45\xdf\xa3", b"FORM")):
        return True
    if len(header) >= 8 and header[4:8] in {b"ftyp", b"moov", b"mdat", b"wide", b"free"}:
        return True
    # MP3 MPEG syncword or ADTS AAC syncword (0xFFFx with layer == 00 for ADTS or valid MPEG frame)
    if header[0] == 0xFF and (header[1] & 0xE0) == 0xE0:
        return True
    return False


def _is_encrypted_combination_cache_file(media_path: Path, raw_path: str = "") -> bool:
    """Detect CapCut PC encrypted Resources/combination/*_audio.aac cache files.

    CapCut encrypts pre-rendered compound-clip audio caches using crypto_key_store.dat;
    feeding raw ciphertext to ffmpeg produces random false-positive ADTS frames (white-noise static).
    """
    norm = f"{raw_path} {media_path}".replace("\\", "/").casefold()
    if "resources/combination/" not in norm and media_path.parent.name.casefold() != "combination":
        return False
    try:
        with media_path.open("rb") as fh:
            head = fh.read(16)
    except OSError:
        return True
    return not _is_valid_unencrypted_media_header(head)


def _index_draft_materials(
    materials: dict[str, Any],
) -> tuple[
    dict[str, dict[str, Any]],
    dict[str, float],
    dict[str, dict[str, Any]],
    dict[str, dict[str, Any]],
]:
    mat_index: dict[str, dict[str, Any]] = {}
    for bucket in ("audios", "videos"):
        for item in materials.get(bucket) or []:
            if isinstance(item, dict) and item.get("id"):
                mat_index[str(item["id"])] = item

    speeds_by_id: dict[str, float] = {}
    for sp in materials.get("speeds") or []:
        if isinstance(sp, dict) and sp.get("id") and sp.get("speed") is not None:
            try:
                val = float(sp["speed"])
                if math.isfinite(val) and val > 0:
                    speeds_by_id[str(sp["id"])] = val
            except (TypeError, ValueError):
                pass

    drafts_by_id: dict[str, dict[str, Any]] = {}
    drafts_by_comb_id: dict[str, dict[str, Any]] = {}
    for dm in materials.get("drafts") or []:
        if not isinstance(dm, dict):
            continue
        dm_id = str(dm.get("id") or "").strip()
        if dm_id:
            drafts_by_id[dm_id] = dm
        sub = dm.get("draft")
        if isinstance(sub, dict):
            sub_id = str(sub.get("id") or "").strip()
            if sub_id and sub_id not in drafts_by_id:
                drafts_by_id[sub_id] = dm
        comb_id = str(dm.get("combination_id") or "").strip().casefold()
        if comb_id:
            drafts_by_comb_id[comb_id] = dm

    return mat_index, speeds_by_id, drafts_by_id, drafts_by_comb_id


def _load_subdraft_from_disk(sub_id: str, comb_id: str, draft_dir: Path) -> dict[str, Any] | None:
    subdraft_root = draft_dir / "subdraft"
    if not subdraft_root.is_dir():
        return None
    candidates: list[Path] = []
    if sub_id:
        candidates.append(subdraft_root / sub_id / "draft_content.json")
        candidates.append(subdraft_root / sub_id / "draft_info.json")
    for cand in candidates:
        if cand.is_file():
            try:
                data = json.loads(cand.read_text(encoding="utf-8-sig"))
                if isinstance(data, dict) and isinstance(data.get("tracks"), list):
                    return data
            except (OSError, ValueError):
                pass
    if comb_id:
        comb_low = comb_id.casefold()
        for cfg_path in subdraft_root.glob("*/sub_draft_config.json"):
            try:
                cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                continue
            if not isinstance(cfg, dict):
                continue
            audio_ref = str(cfg.get("audio_path") or "").casefold()
            cfg_id = str(cfg.get("id") or "").casefold()
            if comb_low in audio_ref or comb_low == cfg_id:
                jf_name = str(cfg.get("draft_json_file") or "draft_content.json")
                jf_path = cfg_path.parent / jf_name
                if jf_path.is_file():
                    try:
                        data = json.loads(jf_path.read_text(encoding="utf-8-sig"))
                        if isinstance(data, dict) and isinstance(data.get("tracks"), list):
                            return data
                    except (OSError, ValueError):
                        pass
    return None


def _resolve_compound_subdraft_for_segment(
    seg: dict[str, Any],
    mat: dict[str, Any],
    drafts_by_id: dict[str, dict[str, Any]],
    drafts_by_comb_id: dict[str, dict[str, Any]],
    draft_dir: Path,
) -> tuple[dict[str, Any] | None, str, str]:
    """Return (sub_draft_content, unique_compound_key, display_name) if segment is a CapCut Compound Clip."""
    matched_dm: dict[str, Any] | None = None
    mid = str(seg.get("material_id") or "").strip()
    if mid and mid in drafts_by_id:
        matched_dm = drafts_by_id[mid]
    if matched_dm is None:
        for ref in seg.get("extra_material_refs") or []:
            ref_id = str(ref or "").strip()
            if ref_id and ref_id in drafts_by_id:
                matched_dm = drafts_by_id[ref_id]
                break

    raw_path = str(mat.get("path") or "").strip()
    comb_id_from_path = ""
    norm_path = raw_path.replace("\\", "/")
    if "resources/combination/" in norm_path.casefold():
        stem = Path(norm_path).stem
        if stem.lower().endswith("_audio"):
            stem = stem[:-6]
        comb_id_from_path = stem.strip().casefold()
        if matched_dm is None and comb_id_from_path in drafts_by_comb_id:
            matched_dm = drafts_by_comb_id[comb_id_from_path]

    if matched_dm is None and not comb_id_from_path:
        return None, "", ""

    inline_sub = matched_dm.get("draft") if isinstance(matched_dm, dict) else None
    sub_id = str((inline_sub or {}).get("id") or (matched_dm or {}).get("id") or "").strip()
    comb_id = str((matched_dm or {}).get("combination_id") or comb_id_from_path or "").strip()

    sub_content: dict[str, Any] | None = None
    if isinstance(inline_sub, dict) and isinstance(inline_sub.get("tracks"), list) and inline_sub.get("tracks"):
        sub_content = inline_sub
    else:
        sub_content = _load_subdraft_from_disk(sub_id, comb_id, draft_dir)

    if not isinstance(sub_content, dict) or not isinstance(sub_content.get("tracks"), list):
        return None, "", ""

    disp_name = str(
        sub_content.get("name")
        or (inline_sub or {}).get("name")
        or (matched_dm or {}).get("name")
        or mat.get("name")
        or mat.get("material_name")
        or ""
    ).strip()
    comp_key = f"{(matched_dm or {}).get('id') or ''}:{sub_content.get('id') or sub_id or comb_id}"
    return sub_content, comp_key, disp_name


MAX_COMPOUND_CLIP_DEPTH = 8


def _classify_track(
    track: dict[str, Any],
    materials_by_id: dict[str, dict[str, Any]],
    speeds_by_id: dict[str, float],
    draft_dir: Path,
    probe_cache: dict[str, bool],
    *,
    drafts_by_id: dict[str, dict[str, Any]] | None = None,
    drafts_by_comb_id: dict[str, dict[str, Any]] | None = None,
    probe_media: bool = True,
    is_main_video_track: bool = True,
) -> dict[str, Any]:
    t_type = str(track.get("type") or "").lower()
    t_id = str(track.get("id") or "")
    t_name = str(track.get("name") or "").strip()
    attr = int(track.get("attribute") or 0)
    track_muted = bool(attr & 1)
    segments = [s for s in (track.get("segments") or []) if isinstance(s, dict)]

    audible_segments: list[dict[str, Any]] = []
    audible_spans_raw: list[tuple[float, float]] = []
    muted_spans_raw: list[tuple[float, float]] = []
    missing_files = 0
    compound_clip_count = 0
    leaf_segment_total = 0
    volumes: list[float] = []
    durations_us: list[int] = []
    mat_names: list[str] = []
    compound_names: list[str] = []
    mat_types: list[str] = []
    mat_categories: list[str] = []
    mat_paths: list[str] = []

    root_drafts_by_id = drafts_by_id or {}
    root_drafts_by_comb = drafts_by_comb_id or {}

    def _visit_segment(
        seg: dict[str, Any],
        eff_track_type: str,
        eff_track_muted: bool,
        cur_mats_by_id: dict[str, dict[str, Any]],
        cur_speeds_by_id: dict[str, float],
        cur_drafts_by_id: dict[str, dict[str, Any]],
        cur_drafts_by_comb: dict[str, dict[str, Any]],
        visited_compounds: frozenset[str],
        depth: int,
    ) -> None:
        nonlocal missing_files, compound_clip_count, leaf_segment_total

        if seg.get("visible", True) is False:
            return
        vol = float(seg.get("volume", 1.0) if seg.get("volume") is not None else 1.0)
        tr = seg.get("target_timerange") or {}
        dur_us = int(tr.get("duration") or 0)
        if dur_us <= 0:
            return
        st_us = max(0, int(tr.get("start") or 0))
        seg_start_s = st_us / 1_000_000.0
        seg_end_s = (st_us + dur_us) / 1_000_000.0
        mid = str(seg.get("material_id") or "")
        mat = cur_mats_by_id.get(mid) or {}

        # Check if this segment is a CapCut Compound Clip ("Clip ghép" / combination sub-draft)
        if depth < MAX_COMPOUND_CLIP_DEPTH:
            sub_content, comp_key, comp_name = _resolve_compound_subdraft_for_segment(
                seg,
                mat,
                cur_drafts_by_id,
                cur_drafts_by_comb,
                draft_dir,
            )
            if sub_content is not None and comp_key not in visited_compounds:
                compound_clip_count += 1
                if comp_name:
                    compound_names.append(comp_name)
                if eff_track_muted or vol <= CAPCUT_MUTED_VOLUME_EPS:
                    leaf_segment_total += 1
                    muted_spans_raw.append((seg_start_s, seg_end_s))
                    return

                sub_mats, sub_speeds, sub_drafts_id, sub_drafts_comb = _index_draft_materials(
                    sub_content.get("materials") or {}
                )
                sub_video_mute = bool((sub_content.get("config") or {}).get("video_mute"))
                o_spd = _resolve_segment_speed(seg, cur_speeds_by_id)
                sr = seg.get("source_timerange") or {}
                o_src_start = max(0, int(sr.get("start") or 0))
                raw_o_src_dur = int(sr.get("duration") or 0)
                o_src_dur = raw_o_src_dur if raw_o_src_dur > 0 else max(1, round(dur_us * o_spd))
                o_src_end = o_src_start + o_src_dur
                r_out = o_src_dur / max(1, dur_us)
                o_rev = bool(seg.get("reverse", False))
                next_visited = visited_compounds | {comp_key}

                projected_any = False
                for sub_trk in sub_content.get("tracks") or []:
                    if not isinstance(sub_trk, dict):
                        continue
                    sub_t_type = str(sub_trk.get("type") or "").lower()
                    if sub_t_type not in {"audio", "video"}:
                        continue
                    sub_trk_muted = bool(int(sub_trk.get("attribute") or 0) & 1) or (
                        sub_t_type == "video" and sub_video_mute
                    )
                    for in_seg in sub_trk.get("segments") or []:
                        if not isinstance(in_seg, dict) or in_seg.get("visible", True) is False:
                            continue
                        in_tr = in_seg.get("target_timerange") or {}
                        i_tgt_dur = int(in_tr.get("duration") or 0)
                        if i_tgt_dur <= 0:
                            continue
                        i_tgt_start = max(0, int(in_tr.get("start") or 0))
                        i_tgt_end = i_tgt_start + i_tgt_dur

                        vis_start = max(i_tgt_start, o_src_start)
                        vis_end = min(i_tgt_end, o_src_end)
                        vis_dur = vis_end - vis_start
                        if vis_dur <= 0:
                            continue

                        delta_sub = (o_src_end - vis_end) if o_rev else (vis_start - o_src_start)
                        mapped_tgt_start = max(0, st_us + round(delta_sub / r_out))
                        mapped_tgt_dur = max(1, round(vis_dur / r_out))

                        i_spd = _resolve_segment_speed(in_seg, sub_speeds)
                        in_sr = in_seg.get("source_timerange") or {}
                        i_src_start = max(0, int(in_sr.get("start") or 0))
                        raw_i_src_dur = int(in_sr.get("duration") or 0)
                        i_src_dur = (
                            raw_i_src_dur
                            if raw_i_src_dur > 0
                            else max(1, round(i_tgt_dur * i_spd))
                        )
                        r_in = i_src_dur / max(1, i_tgt_dur)
                        i_rev = bool(in_seg.get("reverse", False))
                        src_offset = (
                            round((i_tgt_end - vis_end) * r_in)
                            if i_rev
                            else round((vis_start - i_tgt_start) * r_in)
                        )
                        mapped_src_start = max(0, i_src_start + src_offset)
                        mapped_src_dur = max(1, round(vis_dur * r_in))

                        in_vol = float(
                            in_seg.get("volume", 1.0)
                            if in_seg.get("volume") is not None
                            else 1.0
                        )
                        kept_refs = [
                            r
                            for r in (in_seg.get("extra_material_refs") or [])
                            if str(r or "") not in sub_speeds
                        ]
                        proj_seg = {
                            "id": f"{seg.get('id') or 'cmp'}__{in_seg.get('id') or ''}",
                            "material_id": in_seg.get("material_id"),
                            "extra_material_refs": kept_refs,
                            "target_timerange": {
                                "start": mapped_tgt_start,
                                "duration": mapped_tgt_dur,
                            },
                            "source_timerange": {
                                "start": mapped_src_start,
                                "duration": mapped_src_dur,
                            },
                            "volume": vol * in_vol,
                            "speed": o_spd * i_spd,
                            "reverse": bool(o_rev ^ i_rev),
                            "visible": True,
                        }
                        projected_any = True
                        _visit_segment(
                            proj_seg,
                            sub_t_type,
                            sub_trk_muted,
                            sub_mats,
                            {},
                            sub_drafts_id,
                            sub_drafts_comb,
                            next_visited,
                            depth + 1,
                        )
                if not projected_any:
                    leaf_segment_total += 1
                    muted_spans_raw.append((seg_start_s, seg_end_s))
                return

        leaf_segment_total += 1
        m_raw_path = str(mat.get("path") or "").strip()
        m_name = str(mat.get("name") or mat.get("material_name") or "").strip()
        if not m_name and m_raw_path:
            m_name = Path(m_raw_path.replace("\\", "/")).name
        m_type = str(mat.get("type") or "").strip().lower()
        m_cat = str(
            mat.get("category_name")
            or mat.get("type")
            or mat.get("music_id")
            or ""
        ).strip()
        if m_name:
            mat_names.append(m_name)
        if m_type:
            mat_types.append(m_type)
        if m_cat:
            mat_categories.append(m_cat)
        if m_raw_path:
            mat_paths.append(m_raw_path)

        if eff_track_muted or vol <= CAPCUT_MUTED_VOLUME_EPS:
            muted_spans_raw.append((seg_start_s, seg_end_s))
            return

        resolved = _resolve_material_path(m_raw_path, draft_dir)
        if resolved is None or _is_encrypted_combination_cache_file(resolved, m_raw_path):
            missing_files += 1
            muted_spans_raw.append((seg_start_s, seg_end_s))
            return

        if eff_track_type == "video":
            # Skip static images or videos flagged/probed without an audio stream
            if m_type == "photo" or mat.get("has_audio") is False:
                muted_spans_raw.append((seg_start_s, seg_end_s))
                return
            if probe_media and not _media_has_audio_stream(resolved, probe_cache):
                muted_spans_raw.append((seg_start_s, seg_end_s))
                return

        sr_leaf = seg.get("source_timerange") or {}
        spd_leaf = _resolve_segment_speed(seg, cur_speeds_by_id)
        raw_src_dur = int(sr_leaf.get("duration") or 0)
        src_dur_us = raw_src_dur if raw_src_dur > 0 else max(1, round(dur_us * spd_leaf))
        volumes.append(vol)
        durations_us.append(dur_us)
        audible_spans_raw.append((seg_start_s, seg_end_s))
        audible_segments.append(
            {
                "segment_id": str(seg.get("id") or ""),
                "material_id": mid,
                "path": str(resolved),
                "target_start_us": st_us,
                "target_duration_us": dur_us,
                "source_start_us": max(0, int(sr_leaf.get("start") or 0)),
                "source_duration_us": src_dur_us,
                "volume": vol,
                "speed": spd_leaf,
                "reverse": bool(seg.get("reverse", False)),
            }
        )

    for seg in segments:
        _visit_segment(
            seg,
            t_type,
            track_muted,
            materials_by_id,
            speeds_by_id,
            root_drafts_by_id,
            root_drafts_by_comb,
            frozenset(),
            0,
        )

    avg_vol = sum(volumes) / len(volumes) if volumes else 0.0
    total_dur_s = round(sum(durations_us) / 1_000_000.0, 2)
    avg_dur_s = (sum(durations_us) / len(durations_us) / 1_000_000.0) if durations_us else 0.0
    combined_hints = " ".join(
        [t_name, *mat_names[:8], *mat_categories[:8], *mat_paths[:8]]
    ).casefold()
    name_low = t_name.casefold()
    mat_type_set = set(mat_types)

    if not audible_segments:
        classification = "muted_video" if t_type == "video" else "muted_audio"
        role_label = (
            "Video lớp đè (đã tắt tiếng)"
            if (t_type == "video" and not is_main_video_track)
            else (
                "Video đã tắt tiếng / không có audio"
                if t_type == "video"
                else "Audio tắt tiếng / trống"
            )
        )
        default_voice_selected = False
    elif t_type == "video" and not is_main_video_track:
        classification = "overlay_video"
        role_label = "Video lớp đè / B-roll (tự bỏ qua)"
        default_voice_selected = False
    elif t_type == "video":
        classification = "video_speech"
        role_label = "Tiếng gốc Video chính (Track 0)"
        default_voice_selected = True
    else:
        is_explicit_voice = any(h in name_low for h in _VOICE_HINTS) or bool(
            mat_type_set & {"text_to_audio", "record"}
        )
        is_sfx = (
            any(h in name_low for h in _SFX_HINTS)
            or "sound_effect" in mat_type_set
            or any(
                h in combined_hints
                for h in ("sound_effect", "sfx", "whoosh", "chime", "hiệu ứng")
            )
        )
        is_bgm = any(h in name_low for h in _BGM_HINTS) or (
            not is_explicit_voice
            and (
                "music" in mat_type_set
                or any(
                    h in combined_hints
                    for h in (
                        "\\music\\",
                        "/music/",
                        "\\bgm\\",
                        "/bgm/",
                        "bgm",
                        "nhac_nen",
                        "nhạc nền",
                        "nhac nen",
                        "background music",
                        "soundtrack",
                        "instrumental",
                    )
                )
            )
        )
        if is_explicit_voice:
            classification = "voice"
            role_label = "Voice / Giọng nói"
            default_voice_selected = True
        elif is_sfx or (avg_dur_s > 0 and avg_dur_s < 1.8 and len(audible_segments) >= 2 and avg_vol <= 0.45):
            classification = "sfx"
            role_label = "Hiệu ứng SFX (tự loại bỏ)"
            default_voice_selected = False
        elif is_bgm or (avg_vol <= 0.22 and len(audible_segments) >= 1):
            classification = "bgm"
            role_label = "Nhạc nền BGM (tự loại bỏ)"
            default_voice_selected = False
        else:
            classification = "voice"
            role_label = "Audio thoại / Voice"
            default_voice_selected = True

    ref_spans = audible_spans_raw if audible_spans_raw else muted_spans_raw
    span_start_s = round(min((s for s, _ in ref_spans), default=0.0), 2)
    span_end_s = round(max((e for _, e in ref_spans), default=0.0), 2)
    eff_total_segs = max(len(segments), leaf_segment_total)
    compound_tag = " · Clip ghép" if compound_clip_count > 0 else ""
    if track_muted:
        status_label = f"Đang tắt tiếng track{compound_tag}"
    elif not audible_segments:
        status_label = f"Không có tiếng / -60dB{compound_tag}"
    elif len(audible_segments) < eff_total_segs:
        status_label = f"Có tiếng {len(audible_segments)}/{eff_total_segs} đoạn{compound_tag}"
    else:
        status_label = f"Có tiếng · {len(audible_segments)} đoạn{compound_tag}"

    sample_list = list(dict.fromkeys([*compound_names[:2], *mat_names]))[:4]

    return {
        "track_id": t_id,
        "raw_name": t_name,
        "name": t_name or (f"Track {t_type.title()}" if t_type else "Track"),
        "type": t_type,
        "is_main_video": bool(t_type == "video" and is_main_video_track),
        "muted": track_muted,
        "classification": classification,
        "role_label": role_label,
        "status_label": status_label,
        "default_voice_selected": default_voice_selected,
        "segment_count": eff_total_segs,
        "audible_segment_count": len(audible_segments),
        "compound_clip_count": compound_clip_count,
        "missing_files": missing_files,
        "avg_volume": round(avg_vol, 3),
        "total_duration_s": total_dur_s,
        "span_start_s": span_start_s,
        "span_end_s": span_end_s,
        "spans": _compact_timeline_spans(audible_spans_raw, max_spans=48),
        "muted_spans": _compact_timeline_spans(muted_spans_raw, max_spans=32),
        "sample_materials": sample_list,
        "_audible_segments": audible_segments,
    }


def inspect_draft_tracks(
    draft_path: str | Path,
    *,
    probe_media: bool = True,
) -> dict[str, Any]:
    store = DraftStore()
    content_path, content = store.load(draft_path)
    draft_dir = store.draft_dir_for_content(content_path)
    materials = content.get("materials") or {}
    mat_index, speeds_by_id, drafts_by_id, drafts_by_comb_id = _index_draft_materials(materials)

    probe_cache: dict[str, bool] = {}
    audio_tracks: list[dict[str, Any]] = []
    text_tracks: list[dict[str, Any]] = []
    raw_tracks = [t for t in (content.get("tracks") or []) if isinstance(t, dict)]

    # Identify the single primary base Video track (Track 0 / flag == 0); all upper video tracks are overlay B-roll
    main_video_idx: int | None = None
    for idx, track in enumerate(raw_tracks):
        if str(track.get("type") or "").lower() == "video" and int(track.get("flag") or 0) == 0:
            main_video_idx = idx
            break
    if main_video_idx is None:
        for idx, track in enumerate(raw_tracks):
            if str(track.get("type") or "").lower() == "video":
                main_video_idx = idx
                break

    audio_lane = 0
    video_lane = 0
    overlay_lane = 0
    for idx, track in enumerate(raw_tracks):
        t_type = str(track.get("type") or "").lower()
        t_id = str(track.get("id") or f"trk_{t_type}_{idx}")
        if t_type in {"audio", "video"}:
            info = _classify_track(
                {**track, "id": t_id},
                mat_index,
                speeds_by_id,
                draft_dir,
                probe_cache,
                drafts_by_id=drafts_by_id,
                drafts_by_comb_id=drafts_by_comb_id,
                probe_media=probe_media,
                is_main_video_track=(t_type == "video" and idx == main_video_idx),
            )
            info["track_index"] = idx
            raw_n = info.get("raw_name") or ""
            if t_type == "audio":
                audio_lane += 1
                info["lane_index"] = audio_lane
                info["lane_label"] = f"Audio {audio_lane}" + (f" · {raw_n}" if raw_n else "")
            else:
                video_lane += 1
                info["lane_index"] = video_lane
                if info["is_main_video"]:
                    info["lane_label"] = f"Video {video_lane} · Track chính" + (
                        f" ({raw_n})" if raw_n else ""
                    )
                else:
                    overlay_lane += 1
                    info["lane_label"] = f"Video {video_lane} · Lớp phủ {overlay_lane}" + (
                        f" ({raw_n})" if raw_n else ""
                    )
            audio_tracks.append(info)
        elif t_type == "text":
            segs = [s for s in (track.get("segments") or []) if isinstance(s, dict)]
            text_tracks.append(
                {
                    "track_id": t_id,
                    "name": str(track.get("name") or f"Text #{len(text_tracks) + 1}"),
                    "segment_count": len(segs),
                    "is_elevenlabs": str(track.get("name") or "").startswith(
                        ELEVENLABS_TRACK_PREFIX
                    ),
                }
            )

    existing_srts = sorted(
        [p.name for p in draft_dir.glob("*.srt") if p.is_file()],
        key=str.casefold,
    )
    duration_us = int(content.get("duration") or 0)
    public_tracks = [
        {k: v for k, v in trk.items() if not k.startswith("_")}
        for trk in audio_tracks
    ]

    voice_audio_tracks = [
        t for t in audio_tracks if t["default_voice_selected"] and t["type"] == "audio"
    ]
    main_video_voice_tracks = [
        t for t in audio_tracks if t["default_voice_selected"] and t["type"] == "video"
    ]
    has_audio_video_conflict = bool(voice_audio_tracks and main_video_voice_tracks)
    audio_segs = [s for t in voice_audio_tracks for s in t["_audible_segments"]]
    video_segs = [s for t in main_video_voice_tracks for s in t["_audible_segments"]]
    both_segs = [*audio_segs, *video_segs]
    stray_by_choice = {
        "audio_only": _detect_stray_tail_segments(audio_segs),
        "video_only": _detect_stray_tail_segments(video_segs),
        "both": _detect_stray_tail_segments(both_segs),
    }
    default_choice = "audio_only" if has_audio_video_conflict else "both"
    default_stray = stray_by_choice.get(default_choice) or (
        stray_by_choice["both"] if not has_audio_video_conflict else None
    )

    return {
        "draft_dir": str(draft_dir),
        "content_path": str(content_path),
        "draft_name": store.display_name(draft_dir),
        "duration_s": round(duration_us / 1_000_000.0, 2),
        "duration_us": duration_us,
        "tracks": public_tracks,
        "text_tracks": text_tracks,
        "text_track_count": len(text_tracks),
        "audio_track_count": sum(1 for t in audio_tracks if t["type"] == "audio"),
        "audible_audio_track_count": sum(
            1 for t in audio_tracks if t["type"] == "audio" and t["audible_segment_count"] > 0
        ),
        "video_track_count": sum(1 for t in audio_tracks if t["type"] == "video"),
        "audible_video_track_count": sum(
            1 for t in audio_tracks if t["type"] == "video" and t["audible_segment_count"] > 0
        ),
        "voice_track_count": sum(1 for t in audio_tracks if t["default_voice_selected"]),
        "bgm_sfx_track_count": sum(
            1 for t in audio_tracks if t["classification"] in {"bgm", "sfx"}
        ),
        "overlay_video_track_count": sum(
            1 for t in audio_tracks if t["classification"] == "overlay_video"
        ),
        "has_audio_video_conflict": has_audio_video_conflict,
        "voice_audio_duration_s": round(
            sum(t["total_duration_s"] for t in voice_audio_tracks), 2
        ),
        "main_video_duration_s": round(
            sum(t["total_duration_s"] for t in main_video_voice_tracks), 2
        ),
        "stray_tail": default_stray,
        "stray_tail_by_choice": stray_by_choice,
        "existing_srt_files": existing_srts,
        "_internal_tracks": audio_tracks,
    }


def discover_drafts_in_folder(folder_path: str | Path) -> list[dict[str, Any]]:
    raw = str(folder_path or "").strip().strip('"').strip("'")
    if not raw:
        raise ElevenLabsSttError(
            "EMPTY_PATH", "Vui lòng chọn hoặc nhập đường dẫn thư mục Draft CapCut.", 400
        )
    target = Path(raw).expanduser().resolve()
    if not target.exists():
        raise ElevenLabsSttError(
            "PATH_NOT_FOUND", f"Không tìm thấy đường dẫn: {target}", 404
        )
    store = DraftStore()
    draft_dirs: list[Path] = []
    # Check if target itself is a single draft
    try:
        content_path = store.resolve_content_path(target)
        draft_dirs.append(store.draft_dir_for_content(content_path))
    except (FileNotFoundError, ValueError):
        if target.is_dir():
            draft_dirs = [
                d
                for d in reversed(store.iter_drafts(target))
                if not d.name.startswith(".")
            ]
    if not draft_dirs:
        raise ElevenLabsSttError(
            "NO_DRAFTS_FOUND",
            f"Không tìm thấy thư mục Draft CapCut hợp lệ (chứa draft_content.json) tại: {target}",
            404,
        )
    results: list[dict[str, Any]] = []
    for d_dir in draft_dirs:
        try:
            # Fast metadata scan (no per-file ffprobe subprocesses) so 200+ draft folders scan in ~1s
            info = inspect_draft_tracks(d_dir, probe_media=False)
            info.pop("_internal_tracks", None)
            info["modified_ts"] = d_dir.stat().st_mtime
            results.append(info)
        except Exception as exc:  # noqa: BLE001
            results.append(
                {
                    "draft_dir": str(d_dir),
                    "draft_name": d_dir.name,
                    "error": str(exc),
                    "tracks": [],
                    "text_tracks": [],
                    "text_track_count": 0,
                    "audio_track_count": 0,
                    "audible_audio_track_count": 0,
                    "video_track_count": 0,
                    "audible_video_track_count": 0,
                    "voice_track_count": 0,
                    "bgm_sfx_track_count": 0,
                    "duration_s": 0.0,
                }
            )
    return results


def _atempo_filter_chain(speed: float) -> str:
    if not math.isfinite(speed) or abs(speed - 1.0) < 0.01:
        return ""
    clamped = max(0.25, min(8.0, speed))
    parts: list[str] = []
    rem = clamped
    while rem > 2.0:
        parts.append("atempo=2.0")
        rem /= 2.0
    while rem < 0.5:
        parts.append("atempo=0.5")
        rem /= 0.5
    if abs(rem - 1.0) >= 0.01:
        parts.append(f"atempo={rem:.4f}")
    return ",".join(parts)


def export_draft_audio(
    draft_path: str | Path,
    audio_config: AudioExportConfig,
    output_dir: Path,
    *,
    multi_channel: bool = False,
) -> dict[str, Any]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ElevenLabsSttError(
            "FFMPEG_MISSING",
            "Chưa tìm thấy ffmpeg trên máy; cần ffmpeg để xuất audio từ Draft CapCut.",
            500,
        )
    info = inspect_draft_tracks(draft_path, probe_media=True)
    internal_tracks: list[dict[str, Any]] = info["_internal_tracks"]
    draft_norm = _normalize_path_key(Path(info["draft_dir"]))

    choice_map = {
        _normalize_path_key(Path(k)): str(v)
        for k, v in (audio_config.conflict_choice_by_draft or {}).items()
        if k and str(v) in {"audio_only", "video_only", "both"}
    }
    cutoff_map = {
        _normalize_path_key(Path(k)): float(v)
        for k, v in (audio_config.trim_tail_cutoff_s_by_draft or {}).items()
        if k and v is not None and math.isfinite(float(v)) and float(v) > 0
    }

    selected_tracks: list[dict[str, Any]] = []
    if audio_config.mode == "voice_only":
        selected_tracks = [t for t in internal_tracks if t["default_voice_selected"]]
        choice = choice_map.get(draft_norm)
        if choice == "audio_only":
            only_aud = [t for t in selected_tracks if t["type"] == "audio"]
            if only_aud:
                selected_tracks = only_aud
        elif choice == "video_only":
            only_vid = [t for t in selected_tracks if t["type"] == "video"]
            if only_vid:
                selected_tracks = only_vid
        if not selected_tracks:
            # Smart fallback: if all audible tracks were labeled bgm/sfx/overlay, notify clearly
            any_audible = [t for t in internal_tracks if t["audible_segment_count"] > 0]
            if any_audible:
                raise ElevenLabsSttError(
                    "NO_VOICE_TRACKS",
                    (
                        "Draft không có track giọng nói chính (Track 0 / Audio thoại) nào được bật; "
                        "chỉ thấy B-roll lớp trên, nhạc nền hoặc SFX. Hãy chuyển sang 'Tự chọn track'."
                    ),
                    400,
                )
    elif audio_config.mode in {"audio_tracks", "video_tracks"}:
        target_type = "audio" if audio_config.mode == "audio_tracks" else "video"
        tab_title = "Track Audio" if target_type == "audio" else "Track Video"
        alt_title = "🎬 Chọn track Video" if target_type == "audio" else "🎵 Chọn track Audio"
        audible_type_tracks = [
            t
            for t in internal_tracks
            if t["type"] == target_type and t["audible_segment_count"] > 0
        ]
        per_draft_map = {
            _normalize_path_key(Path(k)): list(v)
            for k, v in (audio_config.selected_track_ids_by_draft or {}).items()
            if k
        }
        if draft_norm in per_draft_map:
            wanted = set(per_draft_map[draft_norm])
            selected_tracks = [t for t in audible_type_tracks if t["track_id"] in wanted]
            if not selected_tracks:
                if not audible_type_tracks:
                    raise ElevenLabsSttError(
                        "NO_AUDIBLE_TYPE_TRACKS",
                        (
                            f"Draft '{info['draft_name']}' không có dãy {tab_title} nào đang bật tiếng. "
                            f"Hãy chuyển sang tab '{alt_title}' hoặc bật tiếng track trong CapCut."
                        ),
                        400,
                    )
                raise ElevenLabsSttError(
                    "NO_TRACKS_SELECTED",
                    f"Hãy tick chọn ít nhất 1 dãy {tab_title} có tiếng cho Draft '{info['draft_name']}' để lấy SRT.",
                    400,
                )
        elif audio_config.selected_track_ids:
            wanted = set(audio_config.selected_track_ids)
            selected_tracks = [t for t in audible_type_tracks if t["track_id"] in wanted]
            # Batch sibling-draft fallback: if track UUIDs came from another draft, pick Lane 1 of the chosen tab
            if not selected_tracks and audible_type_tracks:
                selected_tracks = audible_type_tracks[:1]
        else:
            selected_tracks = audible_type_tracks[:1]

        if not selected_tracks:
            raise ElevenLabsSttError(
                "NO_AUDIBLE_TYPE_TRACKS",
                (
                    f"Draft '{info['draft_name']}' không có dãy {tab_title} nào đang bật tiếng. "
                    f"Hãy chuyển sang tab '{alt_title}' hoặc bật tiếng track trong CapCut."
                ),
                400,
            )
    elif audio_config.mode == "all_audio":
        selected_tracks = [t for t in internal_tracks if t["audible_segment_count"] > 0]
    else:
        per_draft_map = {
            _normalize_path_key(Path(k)): list(v)
            for k, v in (audio_config.selected_track_ids_by_draft or {}).items()
            if k
        }
        if draft_norm in per_draft_map:
            wanted = set(per_draft_map[draft_norm])
            selected_tracks = [
                t
                for t in internal_tracks
                if t["track_id"] in wanted and t["audible_segment_count"] > 0
            ]
        elif audio_config.selected_track_ids:
            wanted = set(audio_config.selected_track_ids)
            selected_tracks = [
                t
                for t in internal_tracks
                if t["track_id"] in wanted and t["audible_segment_count"] > 0
            ]
            # Batch safety: if none of the single-draft track IDs exist in this sibling draft,
            # fall back to voice_only selection instead of failing the batch item.
            if not selected_tracks and per_draft_map:
                selected_tracks = [t for t in internal_tracks if t["default_voice_selected"]]
        else:
            selected_tracks = []

    segments: list[dict[str, Any]] = []
    for trk in selected_tracks:
        segments.extend(deepcopy(trk["_audible_segments"]))
    cutoff_s = cutoff_map.get(draft_norm)
    if cutoff_s is not None and cutoff_s > 0:
        cutoff_us = round(cutoff_s * 1_000_000)
        trimmed_segs: list[dict[str, Any]] = []
        for s in segments:
            st_us = int(s["target_start_us"])
            if st_us >= cutoff_us:
                continue
            dur_us = int(s["target_duration_us"])
            if st_us + dur_us > cutoff_us:
                keep_ratio = max(0.05, (cutoff_us - st_us) / max(1, dur_us))
                s["target_duration_us"] = cutoff_us - st_us
                s["source_duration_us"] = max(20_000, round(int(s["source_duration_us"]) * keep_ratio))
            trimmed_segs.append(s)
        if trimmed_segs:
            segments = trimmed_segs
    segments.sort(key=lambda s: (s["target_start_us"], s["source_start_us"]))

    if not segments:
        raise ElevenLabsSttError(
            "NO_AUDIBLE_SEGMENTS",
            "Không có đoạn âm thanh hợp lệ nào để xuất từ Draft (kiểm tra file media hoặc bật lại track).",
            400,
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    # Use WAV 16kHz mono PCM for lossless STT accuracy and zero codec dependency issues,
    # or MP3 if file would be very long (>15 minutes) to keep upload fast.
    max_end_us = max(s["target_start_us"] + s["target_duration_us"] for s in segments)
    total_timeline_s = max_end_us / 1_000_000.0
    use_mp3 = total_timeline_s > 600.0
    ext = ".mp3" if use_mp3 else ".wav"
    out_file = output_dir / f"draft_voice_{uuid4().hex[:10]}{ext}"

    # Build deduplicated ffmpeg inputs
    unique_files: list[str] = []
    file_to_idx: dict[str, int] = {}
    for seg in segments:
        p = seg["path"]
        if p not in file_to_idx:
            file_to_idx[p] = len(unique_files)
            unique_files.append(p)

    target_layout = "stereo" if multi_channel else "mono"
    target_channels = "2" if multi_channel else "1"
    filter_lines: list[str] = []
    mix_labels: list[str] = []
    for idx, seg in enumerate(segments):
        in_idx = file_to_idx[seg["path"]]
        src_start_s = max(0.0, seg["source_start_us"] / 1_000_000.0)
        src_dur_s = max(0.02, seg["source_duration_us"] / 1_000_000.0)
        tgt_start_ms = max(0, round(seg["target_start_us"] / 1000.0))
        vol = max(0.01, min(4.0, float(seg["volume"])))
        chain = [
            f"atrim=start={src_start_s:.6f}:duration={src_dur_s:.6f}",
            "asetpts=PTS-STARTPTS",
        ]
        if seg.get("reverse"):
            chain.append("areverse")
        chain.append(f"aformat=sample_rates=16000:channel_layouts={target_layout}")
        tempo = _atempo_filter_chain(float(seg.get("speed") or 1.0))
        if tempo:
            chain.append(tempo)
        if abs(vol - 1.0) >= 0.01:
            chain.append(f"volume={vol:.4f}")
            if vol > 1.35:
                chain.append("alimiter=limit=0.98:level=0:attack=5:release=50")
        if tgt_start_ms > 0:
            chain.append(f"adelay={tgt_start_ms}:all=1")
        label = f"seg{idx}"
        filter_lines.append(f"[{in_idx}:a]{','.join(chain)}[{label}]")
        mix_labels.append(f"[{label}]")

    if len(mix_labels) == 1:
        filter_lines.append(f"{mix_labels[0]}anull[outa]")
    else:
        # Hierarchical amix in groups of 24 to stay lean and avoid ffmpeg filter graph limits
        current = list(mix_labels)
        stage = 0
        while len(current) > 1:
            next_level: list[str] = []
            for group_idx in range(0, len(current), 24):
                chunk = current[group_idx : group_idx + 24]
                if len(chunk) == 1:
                    next_level.append(chunk[0])
                    continue
                is_final = len(current) <= 24
                out_lbl = "[outa]" if is_final else f"[mix_{stage}_{group_idx}]"
                filter_lines.append(
                    f"{''.join(chunk)}amix=inputs={len(chunk)}:duration=longest:dropout_transition=0:normalize=0{out_lbl}"
                )
                next_level.append(out_lbl)
            current = next_level
            stage += 1
        if current[0] != "[outa]":
            filter_lines.append(f"{current[0]}anull[outa]")

    script_file = output_dir / f"filter_{uuid4().hex[:8]}.txt"
    try:
        script_file.write_text(";\n".join(filter_lines), encoding="utf-8")
        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
        for path_str in unique_files:
            cmd.extend(["-i", path_str])
        cmd.extend(["-filter_complex_script", str(script_file), "-map", "[outa]"])
        if use_mp3:
            cmd.extend(
                [
                    "-ar",
                    "16000",
                    "-ac",
                    target_channels,
                    "-c:a",
                    "libmp3lame",
                    "-b:a",
                    "96k" if multi_channel else "64k",
                ]
            )
        else:
            cmd.extend(["-ar", "16000", "-ac", target_channels, "-c:a", "pcm_s16le"])
        cmd.append(str(out_file))

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        if proc.returncode != 0 or not out_file.is_file() or out_file.stat().st_size == 0:
            err_msg = (proc.stderr or proc.stdout or "ffmpeg lỗi không rõ").strip()[:400]
            raise ElevenLabsSttError(
                "FFMPEG_EXPORT_FAILED",
                f"Xuất audio từ Draft thất bại: {err_msg}",
                500,
            )
    finally:
        script_file.unlink(missing_ok=True)

    digest = file_hash(out_file)
    return {
        "audio_path": str(out_file),
        "audio_sha256": digest,
        "duration_s": round(total_timeline_s, 2),
        "segment_count": len(segments),
        "selected_tracks": [
            {
                "track_id": t["track_id"],
                "name": t["name"],
                "classification": t["classification"],
                "audible_segment_count": t["audible_segment_count"],
            }
            for t in selected_tracks
        ],
        "mode": audio_config.mode,
        "size_bytes": out_file.stat().st_size,
    }


def _extract_text_material_plain(mat: dict[str, Any]) -> str:
    raw = mat.get("content")
    if isinstance(raw, str):
        s = raw.strip()
        if s.startswith("{"):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, dict) and isinstance(parsed.get("text"), str):
                    return parsed["text"].strip()
            except ValueError:
                pass
        return s
    if isinstance(raw, dict) and isinstance(raw.get("text"), str):
        return raw["text"].strip()
    return str(mat.get("text") or "").strip()


def extract_existing_srt_from_draft(draft_path: str | Path) -> tuple[str, str]:
    """Read-only extraction of existing SRT file or latest CapCut text track from a draft."""
    store = DraftStore()
    try:
        content_path, content = store.load(draft_path)
    except Exception:  # noqa: BLE001
        return "", ""
    draft_dir = store.draft_dir_for_content(content_path)

    # 1. Prefer existing .srt file inside draft_dir (*_elevenlabs.srt newest first)
    srt_files = [p for p in draft_dir.glob("*.srt") if p.is_file()]
    srt_files.sort(
        key=lambda p: (
            0 if p.name.casefold().endswith("_elevenlabs.srt") else 1,
            -p.stat().st_mtime,
            p.name.casefold(),
        )
    )
    for srt_file in srt_files:
        try:
            raw_text = srt_file.read_text(encoding="utf-8", errors="replace")
            cues = parse_srt(raw_text)
            if cues:
                return format_srt(cues), f"file:{srt_file.name}"
        except OSError:
            continue

    # 2. Fallback: extract cues from existing CapCut text tracks (prefer ElevenLabs track)
    texts_by_id: dict[str, dict[str, Any]] = {}
    for item in (content.get("materials") or {}).get("texts") or []:
        if isinstance(item, dict) and item.get("id"):
            texts_by_id[str(item["id"])] = item

    text_tracks = [
        t
        for t in (content.get("tracks") or [])
        if isinstance(t, dict)
        and str(t.get("type") or "").lower() == "text"
        and any(isinstance(s, dict) for s in (t.get("segments") or []))
    ]
    if not text_tracks:
        return "", ""

    el_tracks = [
        t for t in text_tracks if str(t.get("name") or "").startswith(ELEVENLABS_TRACK_PREFIX)
    ]
    if el_tracks:
        chosen_track = el_tracks[-1]
    else:
        # Prefer the text track with the most segments (avoids picking a 1-clip logo/watermark over subtitles)
        chosen_track = max(
            enumerate(text_tracks),
            key=lambda pair: (len(pair[1].get("segments") or []), pair[0]),
        )[1]
    raw_cues: list[tuple[int, int, str]] = []
    for seg in chosen_track.get("segments") or []:
        if not isinstance(seg, dict) or seg.get("visible") is False:
            continue
        tr = seg.get("target_timerange") or {}
        start_us = int(tr.get("start") or 0)
        dur_us = int(tr.get("duration") or 0)
        if dur_us <= 0:
            continue
        mat = texts_by_id.get(str(seg.get("material_id") or "")) or {}
        txt = _extract_text_material_plain(mat)
        if not txt:
            continue
        raw_cues.append((max(0, start_us), max(start_us + 50_000, start_us + dur_us), txt))

    if not raw_cues:
        return "", ""
    raw_cues.sort(key=lambda item: (item[0], item[1]))
    cues = [
        SrtCue(index=i, start_us=s, end_us=e, text=t)
        for i, (s, e, t) in enumerate(raw_cues, start=1)
    ]
    trk_name = str(chosen_track.get("name") or "Text Track").strip()
    return format_srt(cues), f"track:{trk_name}"


def _peaks_from_pcm16_bytes(raw_bytes: bytes, channels: int, buckets: int) -> list[float]:
    n_samples = len(raw_bytes) // 2
    if n_samples <= 0 or buckets <= 0:
        return [0.08] * max(16, buckets)
    samples = array.array("h")
    samples.frombytes(raw_bytes[: n_samples * 2])
    ch = max(1, int(channels))
    total_frames = len(samples) // ch
    if total_frames <= 0:
        return [0.08] * max(16, buckets)
    raw_peaks: list[float] = []
    for b in range(buckets):
        f_start = (b * total_frames) // buckets
        f_end = ((b + 1) * total_frames) // buckets
        if f_end <= f_start:
            f_start = min(total_frames - 1, f_start)
            f_end = f_start + 1
        i_start = f_start * ch
        i_end = min(len(samples), f_end * ch)
        stride = max(ch, ((i_end - i_start) // 240) * ch or ch)
        peak = 0
        for idx in range(i_start, i_end, stride):
            peak = max(peak, abs(samples[idx]))
        raw_peaks.append(peak / 32768.0)
    max_p = max(raw_peaks) if raw_peaks else 0.0
    scale = (1.0 / max_p) if max_p > 0.02 else 1.0
    return [round(max(0.04, min(1.0, p * scale)), 3) for p in raw_peaks]


def compute_audio_peaks(audio_path: Path, buckets: int = 180) -> list[float]:
    """Compute lightweight normalized waveform peaks [0.04..1.0] for timeline canvas."""
    buckets = max(24, min(360, int(buckets)))
    if not audio_path.is_file():
        return [0.08] * buckets
    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                nframes = wf.getnframes()
                if sampwidth == 2 and nframes > 0:
                    if nframes <= buckets * 4:
                        return _peaks_from_pcm16_bytes(wf.readframes(nframes), channels, buckets)
                    raw_peaks: list[float] = []
                    frames_read = 0
                    for b in range(buckets):
                        target_end = ((b + 1) * nframes) // buckets
                        to_read = max(1, target_end - frames_read)
                        chunk = wf.readframes(to_read)
                        frames_read += to_read
                        if not chunk:
                            raw_peaks.append(0.0)
                            continue
                        n_s = len(chunk) // 2
                        if n_s <= 0:
                            raw_peaks.append(0.0)
                            continue
                        arr = array.array("h")
                        arr.frombytes(chunk[: n_s * 2])
                        stride = max(channels, ((len(arr) // 240) * channels) or channels)
                        peak = 0
                        for idx in range(0, len(arr), stride):
                            peak = max(peak, abs(arr[idx]))
                        raw_peaks.append(peak / 32768.0)
                    max_p = max(raw_peaks) if raw_peaks else 0.0
                    scale = (1.0 / max_p) if max_p > 0.02 else 1.0
                    return [round(max(0.04, min(1.0, p * scale)), 3) for p in raw_peaks]
        except (OSError, wave.Error):
            pass

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        try:
            proc = subprocess.run(
                [
                    ffmpeg,
                    "-v",
                    "error",
                    "-i",
                    str(audio_path),
                    "-ac",
                    "1",
                    "-ar",
                    "4000",
                    "-f",
                    "s16le",
                    "-",
                ],
                capture_output=True,
                timeout=45,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout:
                return _peaks_from_pcm16_bytes(proc.stdout, 1, buckets)
        except (OSError, subprocess.SubprocessError):
            pass
    return [0.12] * buckets


# ---------------------------------------------------------------------------
# ElevenLabs Speech-to-Text API Client + Deterministic Cache
# ---------------------------------------------------------------------------


def build_elevenlabs_multipart_fields(
    params: ElevenLabsSttParams,
    *,
    extra_keyterms: list[str] | None = None,
) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    """Build exact multipart form-data fields and canonical cache signature dict."""
    fields: list[tuple[str, str]] = [("model_id", params.model_id)]
    if params.language_code:
        fields.append(("language_code", params.language_code))

    fields.append(("tag_audio_events", "true" if params.tag_audio_events else "false"))
    effective_diarize = bool(params.diarize and not params.use_multi_channel)
    fields.append(("diarize", "true" if effective_diarize else "false"))
    if effective_diarize and params.num_speakers is not None:
        fields.append(("num_speakers", str(params.num_speakers)))
    elif effective_diarize and params.diarization_threshold is not None:
        fields.append(("diarization_threshold", f"{params.diarization_threshold:.3f}"))

    fields.append(("timestamps_granularity", params.timestamps_granularity))
    if params.temperature is not None:
        fields.append(("temperature", f"{params.temperature:.3f}"))
    if params.seed is not None:
        fields.append(("seed", str(params.seed)))
    fields.append(("use_multi_channel", "true" if params.use_multi_channel else "false"))

    # Merge keyterms (scribe_v2 / scribe_v3 feature; enforce <= 5 words / <= 50 chars / <= 1000 items)
    supports_v2_plus = params.model_id in {"scribe_v2", "scribe_v2_medical", "scribe_v3"}
    is_v3 = params.model_id == "scribe_v3"

    merged_keyterms: list[str] = []
    seen_kt: set[str] = set()
    for term in [*params.keyterms, *(extra_keyterms or [])]:
        clean = _sanitize_elevenlabs_keyterm(term)
        if clean and clean.casefold() not in seen_kt:
            seen_kt.add(clean.casefold())
            merged_keyterms.append(clean)
            if len(merged_keyterms) >= 1000:
                break
    if supports_v2_plus and merged_keyterms:
        for term in merged_keyterms:
            fields.append(("keyterms", term))

    # Scribe v3 exclusive parameters (numbers_format & secondary_language_codes)
    effective_sec_langs: list[str] = []
    if is_v3:
        if params.numbers_format in {"digits", "words"}:
            fields.append(("numbers_format", params.numbers_format))
        effective_sec_langs = [
            code
            for code in params.secondary_language_codes
            if code and code != params.language_code
        ]
        for code in effective_sec_langs:
            fields.append(("secondary_language_codes", code))

    # Entity detection (scribe_v2 / scribe_v3 feature)
    ent_tokens: list[str] = []
    if supports_v2_plus and params.entity_detection:
        if params.entity_detection.casefold() == "all":
            fields.append(("entity_detection", "all"))
            ent_tokens = ["all"]
        else:
            ent_tokens = [
                tok.strip()
                for tok in re.split(r"[\r\n,]+", params.entity_detection)
                if tok.strip()
            ]
            for tok in ent_tokens:
                fields.append(("entity_detection", tok))

    srt_export_cfg: dict[str, Any] = {
        "format": "srt",
        "include_speakers": bool(params.include_speakers),
        "include_timestamps": True,
        "max_segment_duration_s": (
            float(params.max_segment_duration_s)
            if params.max_segment_duration_s is not None
            else TIKTOK_SERVER_SRT_MAX_DURATION_S
        ),
    }
    if params.max_characters_per_line is not None:
        srt_export_cfg["max_characters_per_line"] = int(params.max_characters_per_line)
    if params.max_segment_chars is not None:
        srt_export_cfg["max_segment_chars"] = int(params.max_segment_chars)
    if params.segment_on_silence_longer_than_s is not None:
        srt_export_cfg["segment_on_silence_longer_than_s"] = float(
            params.segment_on_silence_longer_than_s
        )
    # ElevenLabs strictly requires BOTH diarize=true AND timestamps_granularity != "none"
    # (and not multi-channel) when requesting server-side additional_formats.
    # Otherwise omit additional_formats and build SRT locally from words[] / transcripts[].
    can_request_server_srt = bool(
        effective_diarize
        and not params.use_multi_channel
        and params.timestamps_granularity != "none"
    )
    if can_request_server_srt:
        fields.append(
            ("additional_formats", json.dumps([srt_export_cfg], ensure_ascii=False))
        )

    canonical_params = {
        "model_id": params.model_id,
        "language_code": params.language_code,
        "secondary_language_codes": effective_sec_langs if is_v3 else [],
        "numbers_format": params.numbers_format if is_v3 else "",
        "tag_audio_events": params.tag_audio_events,
        "diarize": effective_diarize,
        "num_speakers": params.num_speakers if effective_diarize else None,
        "diarization_threshold": (
            params.diarization_threshold
            if effective_diarize and params.num_speakers is None
            else None
        ),
        "timestamps_granularity": params.timestamps_granularity,
        "temperature": params.temperature,
        "seed": params.seed,
        "use_multi_channel": params.use_multi_channel,
        "keyterms": merged_keyterms if supports_v2_plus else [],
        "entity_detection": ent_tokens if supports_v2_plus else [],
        "srt_format": srt_export_cfg,
        "request_server_srt": can_request_server_srt,
    }
    return fields, canonical_params


def compute_stt_cache_key(audio_sha256: str, canonical_params: dict[str, Any]) -> str:
    payload = json.dumps(
        {"audio_sha256": audio_sha256, "params": canonical_params},
        ensure_ascii=False,
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def extract_srt_from_response(
    response_body: dict[str, Any],
    params: ElevenLabsSttParams,
) -> tuple[str, str]:
    """Return (srt_text, source_kind) from ElevenLabs STT JSON response."""
    additional = response_body.get("additional_formats")
    if isinstance(additional, list):
        for item in additional:
            if not isinstance(item, dict):
                continue
            fmt = str(
                item.get("requested_format")
                or item.get("file_extension")
                or item.get("format")
                or ""
            ).lower()
            if fmt == "srt":
                raw_content = item.get("content")
                if isinstance(raw_content, str) and raw_content.strip():
                    if item.get("is_base64_encoded"):
                        decoded = base64.b64decode(raw_content).decode("utf-8", errors="replace")
                        if decoded.strip():
                            return decoded, "elevenlabs_additional_formats"
                    else:
                        return raw_content, "elevenlabs_additional_formats"
    # Fallback 1: construct SRT directly from top-level words[]
    words = response_body.get("words")
    if isinstance(words, list) and words:
        built = words_to_srt(words, params)
        if built.strip():
            return built, "words_fallback"
    # Fallback 2: multi-channel ElevenLabs response returns transcripts[] per channel
    transcripts = response_body.get("transcripts")
    if isinstance(transcripts, list) and transcripts:
        merged_words: list[dict[str, Any]] = []
        channel_texts: list[str] = []
        for idx, ch in enumerate(transcripts):
            if not isinstance(ch, dict):
                continue
            ch_idx = ch.get("channel_index", idx)
            ch_txt = str(ch.get("text") or "").strip()
            if ch_txt:
                channel_texts.append(ch_txt)
            for w in ch.get("words") or []:
                if not isinstance(w, dict):
                    continue
                item = dict(w)
                if not item.get("speaker_id"):
                    item["speaker_id"] = f"channel_{ch_idx}"
                merged_words.append(item)
        if merged_words:
            merged_words.sort(
                key=lambda w: (
                    float(w.get("start") or 0.0)
                    if isinstance(w.get("start"), (int, float))
                    else 0.0
                )
            )
            built = words_to_srt(merged_words, params)
            if built.strip():
                return built, "multichannel_words_fallback"
        if channel_texts:
            fallback = format_srt(
                [SrtCue(index=1, start_us=0, end_us=3_000_000, text="\n".join(channel_texts))]
            )
            return fallback, "multichannel_text_fallback"
    text = str(response_body.get("text") or "").strip()
    if text:
        fallback = format_srt(
            [SrtCue(index=1, start_us=0, end_us=3_000_000, text=text)]
        )
        return fallback, "text_fallback"
    return "", "empty"


def _compact_words_for_cache(words: list[Any]) -> list[dict[str, Any]]:
    """Persist word-level timestamps compactly (skip spacing noise) for 0-credit local re-splitting."""
    compact: list[dict[str, Any]] = []
    for item in words:
        if not isinstance(item, dict):
            continue
        wtype = str(item.get("type") or "word")
        if wtype == "spacing":
            continue
        txt = str(item.get("text") or "").strip()
        if not txt:
            continue
        start = item.get("start")
        end = item.get("end")
        if start is None or end is None:
            continue
        try:
            start_f = float(start)
            end_f = float(end)
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(start_f) and math.isfinite(end_f)):
            continue
        entry: dict[str, Any] = {
            "text": txt,
            "start": round(max(0.0, start_f), 4),
            "end": round(max(start_f + 0.04, end_f), 4),
            "type": wtype,
        }
        spk = str(item.get("speaker_id") or "").strip()
        if spk:
            entry["speaker_id"] = spk
        compact.append(entry)
    return compact


class ElevenLabsSttClient:
    def __init__(self, cache_dir: Path, *, endpoint: str = ELEVENLABS_STT_URL):
        self.cache_dir = cache_dir.resolve()
        self.endpoint = endpoint

    def _cache_path(self, cache_key: str) -> Path:
        return self.cache_dir / f"{cache_key}.json"

    def get_cached_record(self, cache_key: str) -> dict[str, Any] | None:
        clean = str(cache_key or "").strip().lower()
        if not re.fullmatch(r"[a-f0-9]{16,64}", clean):
            return None
        cache_file = self._cache_path(clean)
        if not cache_file.is_file():
            return None
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except (OSError, ValueError):
            return None

    def get_cached_words(self, cache_key: str) -> list[dict[str, Any]]:
        rec = self.get_cached_record(cache_key)
        if not rec:
            return []
        words = rec.get("words")
        return words if isinstance(words, list) else []

    def transcribe(
        self,
        audio_path: Path,
        audio_sha256: str,
        params: ElevenLabsSttParams,
        *,
        extra_keyterms: list[str] | None = None,
        bypass_cache: bool = False,
        api_key: str | None = None,
        timeout: tuple[int, int] = (15, 300),
    ) -> dict[str, Any]:
        fields, canonical_params = build_elevenlabs_multipart_fields(
            params, extra_keyterms=extra_keyterms
        )
        cache_key = compute_stt_cache_key(audio_sha256, canonical_params)
        cache_file = self._cache_path(cache_key)

        if not bypass_cache and cache_file.is_file():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if isinstance(cached, dict) and isinstance(cached.get("raw_srt"), str):
                    cached_words = cached.get("words") if isinstance(cached.get("words"), list) else []
                    return {
                        "cache_hit": True,
                        "cache_key": cache_key,
                        "raw_srt": cached["raw_srt"],
                        "srt_source": cached.get("srt_source", "cache"),
                        "language_code": cached.get("language_code", ""),
                        "language_probability": cached.get("language_probability"),
                        "text": cached.get("text", ""),
                        "word_count": int(cached.get("word_count", 0)),
                        "words": cached_words,
                        "has_words": bool(cached_words),
                        "entities": cached.get("entities") or [],
                        "cached_at": cached.get("cached_at", ""),
                    }
            except (OSError, ValueError):
                pass

        key = (api_key if api_key is not None else environment_key("ELEVENLABS_API_KEY")).strip()
        if not key:
            raise ElevenLabsSttError(
                "MISSING_ELEVENLABS_KEY",
                "Chưa có ELEVENLABS_API_KEY. Hãy dán API key vào ô Khóa API ở đầu tab rồi bấm Lưu.",
                400,
            )

        mime = "audio/mpeg" if audio_path.suffix.lower() == ".mp3" else "audio/wav"
        try:
            with audio_path.open("rb") as audio_stream, requests.Session() as session:
                session.auth = lambda req: req
                resp = session.post(
                    self.endpoint,
                    headers={
                        "xi-api-key": key,
                        "Accept": "application/json",
                    },
                    data=fields,
                    files={"file": (audio_path.name, audio_stream, mime)},
                    timeout=timeout,
                    allow_redirects=False,
                )
        except requests.Timeout as exc:
            raise ElevenLabsSttError(
                "ELEVENLABS_TIMEOUT",
                "Hết thời gian chờ ElevenLabs Speech-to-Text; thử lại hoặc kiểm tra kết nối mạng.",
                504,
            ) from exc
        except requests.RequestException as exc:
            raise ElevenLabsSttError(
                "ELEVENLABS_NETWORK_ERROR",
                f"Lỗi kết nối tới ElevenLabs API: {type(exc).__name__}",
                502,
            ) from exc

        if resp.status_code != 200:
            detail_msg = ""
            try:
                err_json = resp.json()
                detail = err_json.get("detail") if isinstance(err_json, dict) else err_json
                if isinstance(detail, dict):
                    detail_msg = str(detail.get("message") or detail.get("status") or "")
                elif isinstance(detail, list):
                    detail_msg = "; ".join(str(x.get("msg") or x) if isinstance(x, dict) else str(x) for x in detail[:3])
                elif detail:
                    detail_msg = str(detail)
            except ValueError:
                detail_msg = resp.text[:240]
            if resp.status_code in (401, 403):
                raise ElevenLabsSttError(
                    "ELEVENLABS_AUTH_ERROR",
                    f"ElevenLabs từ chối xác thực/quyền Speech-to-Text (HTTP {resp.status_code}): {detail_msg}",
                    resp.status_code,
                )
            if resp.status_code == 429:
                raise ElevenLabsSttError(
                    "ELEVENLABS_RATE_LIMIT",
                    f"ElevenLabs đang giới hạn lượt gọi (HTTP 429): {detail_msg}",
                    429,
                )
            raise ElevenLabsSttError(
                "ELEVENLABS_API_ERROR",
                f"ElevenLabs API trả HTTP {resp.status_code}: {detail_msg or 'Lỗi không rõ'}",
                502 if resp.status_code >= 500 else 400,
            )

        try:
            body = resp.json()
        except ValueError as exc:
            raise ElevenLabsSttError(
                "ELEVENLABS_BAD_JSON",
                "ElevenLabs trả về dữ liệu không phải JSON hợp lệ.",
                502,
            ) from exc

        raw_srt, srt_source = extract_srt_from_response(body, params)
        if not raw_srt.strip():
            raise ElevenLabsSttError(
                "ELEVENLABS_EMPTY_SRT",
                "ElevenLabs không nhận diện được lời thoại nào trong đoạn audio này.",
                422,
            )

        words = body.get("words") if isinstance(body.get("words"), list) else []
        text_val = str(body.get("text") or "")
        lang_code = str(body.get("language_code") or "")
        lang_prob = body.get("language_probability")
        if not words and isinstance(body.get("transcripts"), list):
            ch_texts: list[str] = []
            for ch_i, ch in enumerate(body["transcripts"]):
                if not isinstance(ch, dict):
                    continue
                ch_idx = ch.get("channel_index", ch_i)
                if isinstance(ch.get("words"), list):
                    for w in ch["words"]:
                        if not isinstance(w, dict):
                            continue
                        w_copy = dict(w)
                        if not w_copy.get("speaker_id"):
                            w_copy["speaker_id"] = f"channel_{ch_idx}"
                        words.append(w_copy)
                if str(ch.get("text") or "").strip():
                    ch_texts.append(str(ch["text"]).strip())
                if not lang_code and ch.get("language_code"):
                    lang_code = str(ch["language_code"])
                if lang_prob is None and ch.get("language_probability") is not None:
                    lang_prob = ch["language_probability"]
            if not text_val and ch_texts:
                text_val = " ".join(ch_texts)
            words.sort(
                key=lambda w: (
                    float(w.get("start") or 0.0)
                    if isinstance(w, dict) and isinstance(w.get("start"), (int, float))
                    else 0.0
                )
            )
        compact_words = _compact_words_for_cache(words)
        entities = body.get("entities") if isinstance(body.get("entities"), list) else []
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        cache_record = {
            "cache_key": cache_key,
            "audio_sha256": audio_sha256,
            "params": canonical_params,
            "raw_srt": raw_srt,
            "srt_source": srt_source,
            "language_code": lang_code,
            "language_probability": lang_prob,
            "text": text_val,
            "word_count": sum(
                1
                for w in compact_words
                if str(w.get("type") or "word") == "word"
            ),
            "words": compact_words,
            "entities": entities,
            "cached_at": now_iso,
        }
        write_json(cache_file, cache_record)
        return {
            "cache_hit": False,
            "cache_key": cache_key,
            "raw_srt": raw_srt,
            "srt_source": srt_source,
            "language_code": cache_record["language_code"],
            "language_probability": cache_record["language_probability"],
            "text": cache_record["text"],
            "word_count": cache_record["word_count"],
            "words": compact_words,
            "has_words": bool(compact_words),
            "entities": entities,
            "cached_at": now_iso,
        }


# ---------------------------------------------------------------------------
# Safe Direct CapCut Draft SRT Insertion + Backup + .srt Save
# ---------------------------------------------------------------------------


def _backup_draft_content(content_path: Path, draft_dir: Path) -> Path:
    backup_dir = draft_dir / "_sunny_backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    backup_path = backup_dir / f"draft_content.{stamp}.{uuid4().hex[:6]}.bak.json"
    shutil.copy2(content_path, backup_path)
    return backup_path


def _safe_srt_filename(draft_name: str) -> str:
    slug = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(draft_name or "draft")).strip(" ._")
    slug = slug[:64] or "draft"
    return f"{slug}_elevenlabs.srt"


def _register_srt_in_draft_meta(draft_dir: Path, srt_path: Path, store: DraftStore) -> bool:
    """Register the saved .srt file in CapCut draft_meta_info.json (draft_materials type=2) like native Import SRT."""
    meta_path = draft_dir / "draft_meta_info.json"
    if not meta_path.is_file():
        return False
    try:
        meta = store.read_json(meta_path)
    except (OSError, json.JSONDecodeError, ValueError):
        return False

    draft_materials = meta.get("draft_materials")
    if not isinstance(draft_materials, list):
        draft_materials = []
        meta["draft_materials"] = draft_materials

    srt_bucket: dict[str, Any] | None = None
    for bucket in draft_materials:
        if isinstance(bucket, dict) and bucket.get("type") == 2:
            srt_bucket = bucket
            break
    if srt_bucket is None:
        srt_bucket = {"type": 2, "value": []}
        draft_materials.append(srt_bucket)
    values = srt_bucket.get("value")
    if not isinstance(values, list):
        values = []
        srt_bucket["value"] = values

    srt_posix = srt_path.resolve().as_posix()
    now_sec = int(time.time())
    existing_entry: dict[str, Any] | None = None
    for entry in values:
        if not isinstance(entry, dict):
            continue
        if (
            str(entry.get("file_Path") or "").replace("\\", "/").casefold() == srt_posix.casefold()
            or str(entry.get("extra_info") or "").casefold() == srt_path.name.casefold()
        ):
            existing_entry = entry
            break

    if existing_entry is not None:
        existing_entry["extra_info"] = srt_path.name
        existing_entry["file_Path"] = srt_posix
        existing_entry["import_time"] = now_sec
    else:
        values.append(
            {
                "ai_group_type": "",
                "create_time": 0,
                "duration": 0,
                "enter_from": 0,
                "extra_info": srt_path.name,
                "file_Path": srt_posix,
                "height": 0,
                "id": str(uuid4()).upper(),
                "import_time": now_sec,
                "import_time_ms": -1,
                "item_source": 1,
                "material_color_tag": "",
                "md5": "",
                "metetype": "none",
                "roughcut_time_range": {"duration": -1, "start": -1},
                "sub_time_range": {"duration": -1, "start": -1},
                "type": 2,
                "width": 0,
            }
        )

    try:
        store.write_json_atomic(meta_path, meta)
        return True
    except OSError:
        return False


def insert_srt_into_draft(
    draft_path: str | Path,
    srt_text: str,
    style: SubtitleStyleConfig,
    *,
    track_name: str = "",
    replace_track_id: str = "",
    always_new_track: bool = True,
    max_lines: int = 2,
) -> dict[str, Any]:
    """
    Backup draft_content.json, save .srt into draft_dir, and add a NEW CapCut text track
    (preserving ALL existing text/subtitle tracks untouched).
    If always_new_track=False and replace_track_id refers to an ElevenLabs-created track,
    updates that ElevenLabs track in place while still backing up draft_content.json and
    leaving all pre-existing user tracks 100% untouched.
    """
    store = DraftStore()
    content_path, content = store.load(draft_path)
    draft_dir = assert_writable_draft_path(store.draft_dir_for_content(content_path))

    cues = normalize_srt_cues(parse_srt(srt_text))
    if not cues:
        raise ElevenLabsSttError(
            "INVALID_SRT",
            "Nội dung SRT trống hoặc sai định dạng mốc thời gian (00:00:00,000 --> 00:00:02,000).",
            400,
        )

    normalized_srt = format_srt(cues)

    # 1. Always backup draft_content.json before modifying
    backup_path = _backup_draft_content(content_path, draft_dir)

    # 2. Save .srt file inside the draft folder
    draft_name = store.display_name(draft_dir)
    srt_path = draft_dir / _safe_srt_filename(draft_name)
    tmp_srt = srt_path.with_name(f".{srt_path.name}.{uuid4().hex[:6]}.tmp")
    try:
        tmp_srt.write_text(normalized_srt, encoding="utf-8", newline="\n")
        tmp_srt.replace(srt_path)
    finally:
        tmp_srt.unlink(missing_ok=True)

    # 3. Build native CapCut text track via pyJianYingDraft
    library = mate_library()
    canvas = content.get("canvas_config") or {}
    width = int(canvas.get("width") or 1080)
    height = int(canvas.get("height") or 1920)
    fps = int(content.get("fps") or 30)

    fonts_map = font_options(library)
    local_win_font = (
        resolve_local_windows_font(style.font_resource_id)
        if is_local_windows_font_id(style.font_resource_id)
        else None
    )
    font_meta = (
        None
        if local_win_font is not None
        else (fonts_map.get(style.font_resource_id) if style.font_resource_id else None)
    )

    existing_tracks = content.setdefault("tracks", [])
    existing_text_tracks = [
        t for t in existing_tracks if isinstance(t, dict) and t.get("type") == "text"
    ]
    existing_text_track_count = len(existing_text_tracks)

    # Compute render_index higher than existing text tracks so new track is visible on top
    max_text_render_idx = 14000
    for trk in existing_text_tracks:
        for seg in trk.get("segments") or []:
            if isinstance(seg, dict):
                r_idx = int(seg.get("render_index") or 0)
                if r_idx >= max_text_render_idx:
                    max_text_render_idx = r_idx + 100

    stamp_short = datetime.now().astimezone().strftime("%H:%M:%S")
    final_track_name = (
        track_name.strip()
        if track_name.strip()
        else f"{ELEVENLABS_TRACK_PREFIX} ({stamp_short})"
    )

    eff_line_max_w = effective_line_max_width(style)
    script = library.ScriptFile(width, height, fps, False)
    script.add_track(library.TrackType.text, final_track_name, absolute_index=max_text_render_idx)

    ss = style.shadow_settings or SubtitleShadowSettings()
    for cue in cues:
        seg = library.TextSegment(
            cue.text,
            library.Timerange(cue.start_us, cue.duration_us),
            font=font_meta,
            style=library.TextStyle(
                size=style.size,
                bold=style.bold,
                color=rgb(style.color),
                alpha=style.opacity_percent / 100.0,
                align=1,
                auto_wrapping=True,
                max_line_width=eff_line_max_w,
            ),
            clip_settings=library.ClipSettings(
                transform_x=style.x_percent / 50.0,
                transform_y=style.y_percent / 50.0,
            ),
            border=library.TextBorder(
                color=rgb(style.border_color),
                width=style.border_width,
            )
            if style.border_width > 0
            else None,
            shadow=library.TextShadow(
                alpha=ss.opacity_percent / 100.0,
                color=rgb(ss.color or "#000000"),
                diffuse=ss.blur,
                distance=ss.distance,
                angle=ss.angle,
            )
            if style.shadow
            else None,
        )
        script.add_segment(seg, final_track_name)

    generated = json.loads(script.dumps())
    clean_placeholder_font_paths(generated)

    gen_tracks = [
        t for t in (generated.get("tracks") or []) if isinstance(t, dict) and t.get("type") == "text"
    ]
    if not gen_tracks:
        raise ElevenLabsSttError(
            "TEXT_TRACK_BUILD_FAILED",
            "Không thể tạo track phụ đề CapCut từ nội dung SRT.",
            500,
        )
    new_track = deepcopy(gen_tracks[0])
    new_track["name"] = final_track_name
    new_track["is_default_name"] = False
    # Native CapCut SRT/Captions track marker (flag=1 matches native CapCut "Chú thích / Captions" tracks)
    new_track["flag"] = 1
    new_track["attribute"] = 0
    for seg in new_track.get("segments") or []:
        if isinstance(seg, dict):
            seg["render_index"] = max_text_render_idx

    # Convert generated text materials into native CapCut Imported SRT Captions ("subtitle")
    # matching CapCut Desktop's exact local-SRT schema so the "Chú thích / Captions" panel,
    # Caption Templates, Batch Caption Editing, and Apply-to-All work natively.
    caption_group_id = f"import_{int(time.time() * 1000)}"
    gen_materials = generated.get("materials") or {}
    for mat in gen_materials.get("texts") or []:
        if not isinstance(mat, dict):
            continue
        if local_win_font is not None:
            apply_local_font_to_text_material(mat, local_win_font)
        mat["type"] = "subtitle"
        mat["add_type"] = 2
        mat["operation_type"] = 2
        mat["recognize_type"] = 0
        mat["recognize_task_id"] = ""
        mat["recognize_text"] = ""
        mat["group_id"] = caption_group_id
        mat["base_content"] = str(mat.get("content") or "")
        if not isinstance(mat.get("words"), dict):
            mat["words"] = {"start_time": [], "end_time": [], "text": []}
        if not isinstance(mat.get("current_words"), dict):
            mat["current_words"] = {"start_time": [], "end_time": [], "text": []}

    # Merge generated materials safely into existing materials (additive only, never delete existing materials)
    target_materials = content.setdefault("materials", {})
    for bucket in (
        "texts",
        "speeds",
        "material_animations",
        "effects",
        "canvases",
        "sound_channel_mappings",
        "vocal_beautifys",
        "vocal_separations",
    ):
        gen_items = gen_materials.get(bucket)
        if not isinstance(gen_items, list) or not gen_items:
            continue
        dest_list = target_materials.setdefault(bucket, [])
        existing_ids = {
            str(item.get("id")) for item in dest_list if isinstance(item, dict) and item.get("id")
        }
        for item in gen_items:
            if isinstance(item, dict):
                item_id = str(item.get("id") or "")
                if not item_id or item_id not in existing_ids:
                    dest_list.append(deepcopy(item))
                    if item_id:
                        existing_ids.add(item_id)

    # Decide whether to append a brand-new track (default) or update an ElevenLabs-owned track
    replaced_existing_el_track = False
    if not always_new_track and replace_track_id:
        for idx, trk in enumerate(existing_tracks):
            if (
                isinstance(trk, dict)
                and trk.get("type") == "text"
                and str(trk.get("id") or "") == replace_track_id
                and str(trk.get("name") or "").startswith(ELEVENLABS_TRACK_PREFIX)
            ):
                new_track["id"] = replace_track_id
                existing_tracks[idx] = new_track
                replaced_existing_el_track = True
                break

    if not replaced_existing_el_track:
        existing_tracks.append(new_track)

    # Extend draft duration only if subtitles go past current timeline end
    last_cue_end_us = max(c.end_us for c in cues)
    cur_duration_us = int(content.get("duration") or 0)
    if last_cue_end_us > cur_duration_us:
        content["duration"] = last_cue_end_us

    saved_paths = store.save_content(content_path, content, draft_dir)
    store.synchronize_after_edit(draft_dir, content)
    srt_meta_registered = _register_srt_in_draft_meta(draft_dir, srt_path, store)

    total_text_tracks_after = sum(
        1 for t in content.get("tracks") or [] if isinstance(t, dict) and t.get("type") == "text"
    )
    tiktok_safety = analyze_srt_tiktok_safety(normalized_srt, style, max_lines=max_lines)
    return {
        "ok": True,
        "draft_dir": str(draft_dir),
        "draft_name": draft_name,
        "srt_path": str(srt_path),
        "backup_path": str(backup_path),
        "inserted_track_id": str(new_track.get("id") or ""),
        "inserted_track_name": str(new_track.get("name") or ""),
        "caption_type": "subtitle",
        "caption_group_id": caption_group_id,
        "srt_meta_registered": srt_meta_registered,
        "replaced_elevenlabs_track": replaced_existing_el_track,
        "cue_count": len(cues),
        "existing_text_tracks_preserved": existing_text_track_count,
        "total_text_tracks": total_text_tracks_after,
        "saved_content_paths": [str(p) for p in saved_paths],
        "srt_text": normalized_srt,
        "line_max_width": eff_line_max_w,
        "safe_max_chars_per_line": tiktok_safety["safe_max_chars_per_line"],
        "tiktok_safety": tiktok_safety,
    }


# ---------------------------------------------------------------------------
# High-Level Service Orchestrator (Single & Batch Jobs + Live Status)
# ---------------------------------------------------------------------------


class ElevenLabsSttService:
    def __init__(self, studio):
        self.studio = studio
        self.root = (studio.store_root / "elevenlabs_stt").resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.profiles = ElevenLabsProfileStore(self.root)
        self.client = ElevenLabsSttClient(self.root / "cache")
        self.preview_dir = (self.root / "preview_audio").resolve()
        self.preview_dir.mkdir(parents=True, exist_ok=True)
        self.words_index_path = self.root / "draft_words_index.json"
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._quota_cache: dict[str, Any] | None = None
        self._quota_cache_ts: float = 0.0
        self._quota_cache_fp: str = ""

    def _load_words_index(self) -> dict[str, Any]:
        if self.words_index_path.is_file():
            try:
                raw = json.loads(self.words_index_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return raw
            except (OSError, ValueError):
                pass
        return {}

    def _remember_draft_words_key(self, draft_dir: Path, cache_key: str) -> None:
        if not cache_key:
            return
        with self._lock:
            idx = self._load_words_index()
            idx[_normalize_path_key(draft_dir)] = {
                "cache_key": cache_key,
                "updated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            }
            # Keep index lean (latest 200 drafts)
            if len(idx) > 200:
                ordered = sorted(
                    idx.items(),
                    key=lambda kv: str((kv[1] or {}).get("updated_at") or ""),
                    reverse=True,
                )[:200]
                idx = dict(ordered)
            write_json(self.words_index_path, idx)

    def get_cached_words_for_draft(
        self,
        draft_path: str | Path,
        *,
        cache_key: str = "",
    ) -> tuple[list[dict[str, Any]], str]:
        if cache_key:
            words = self.client.get_cached_words(cache_key)
            if words:
                return words, cache_key
        raw = str(draft_path or "").strip()
        if not raw:
            return [], ""
        try:
            key_norm = _normalize_path_key(Path(raw))
        except OSError:
            return [], ""
        with self._lock:
            idx = self._load_words_index()
        entry = idx.get(key_norm)
        if isinstance(entry, dict) and entry.get("cache_key"):
            ck = str(entry["cache_key"])
            words = self.client.get_cached_words(ck)
            if words:
                return words, ck
        return [], ""

    def has_cached_words_for_draft(self, draft_path: str | Path) -> tuple[bool, str]:
        words, ck = self.get_cached_words_for_draft(draft_path)
        return bool(words), ck

    def _prune_preview_cache(self, keep: int = 20) -> None:
        try:
            metas = sorted(
                self.preview_dir.glob("*.meta.json"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            for old_meta in metas[keep:]:
                tok = old_meta.name.removesuffix(".meta.json")
                old_meta.unlink(missing_ok=True)
                for ext in (".wav", ".mp3"):
                    (self.preview_dir / f"{tok}{ext}").unlink(missing_ok=True)
        except OSError:
            pass

    def _compute_preview_token(
        self,
        draft_dir: Path,
        content_path: Path,
        audio_export: AudioExportConfig,
    ) -> str:
        st = content_path.stat()
        draft_norm = _normalize_path_key(draft_dir)
        per_draft = {
            _normalize_path_key(Path(k)): sorted(set(v))
            for k, v in (audio_export.selected_track_ids_by_draft or {}).items()
            if k
        }
        track_pick_modes = {"audio_tracks", "video_tracks", "custom_tracks"}
        chosen_ids = (
            per_draft.get(draft_norm)
            if audio_export.mode in track_pick_modes and draft_norm in per_draft
            else (
                sorted(set(audio_export.selected_track_ids))
                if audio_export.mode in track_pick_modes
                else []
            )
        )
        choice_map = {
            _normalize_path_key(Path(k)): str(v)
            for k, v in (audio_export.conflict_choice_by_draft or {}).items()
            if k
        }
        cutoff_map = {
            _normalize_path_key(Path(k)): round(float(v), 2)
            for k, v in (audio_export.trim_tail_cutoff_s_by_draft or {}).items()
            if k and v is not None
        }
        sig = json.dumps(
            {
                "v": 2,
                "draft": draft_norm,
                "mtime_ns": st.st_mtime_ns,
                "size": st.st_size,
                "mode": audio_export.mode,
                "tracks": chosen_ids,
                "choice": choice_map.get(draft_norm, ""),
                "cutoff": cutoff_map.get(draft_norm, 0.0),
            },
            sort_keys=True,
        ).encode("utf-8")
        return hashlib.sha256(sig).hexdigest()[:24]

    def _store_preview_audio(
        self,
        token: str,
        src_audio_path: Path,
        *,
        draft_dir: Path,
        draft_name: str,
        export_info: dict[str, Any],
    ) -> dict[str, Any]:
        ext = ".mp3" if src_audio_path.suffix.lower() == ".mp3" else ".wav"
        dest_audio = self.preview_dir / f"{token}{ext}"
        tmp_dest = self.preview_dir / f".{token}.{uuid4().hex[:6]}{ext}.tmp"
        try:
            shutil.copy2(src_audio_path, tmp_dest)
            tmp_dest.replace(dest_audio)
        finally:
            tmp_dest.unlink(missing_ok=True)
        # Remove alternate extension if any
        alt_ext = ".wav" if ext == ".mp3" else ".mp3"
        (self.preview_dir / f"{token}{alt_ext}").unlink(missing_ok=True)

        peaks = compute_audio_peaks(dest_audio, buckets=180)
        meta = {
            "token": token,
            "ext": ext,
            "draft_dir": str(draft_dir),
            "draft_name": draft_name,
            "duration_s": float(export_info.get("duration_s") or 0.0),
            "mode": str(export_info.get("mode") or "voice_only"),
            "selected_tracks": export_info.get("selected_tracks") or [],
            "size_bytes": dest_audio.stat().st_size,
            "peaks": peaks,
        }
        write_json(self.preview_dir / f"{token}.meta.json", meta)
        self._prune_preview_cache()
        return {
            **meta,
            "audio_url": f"/api/editor/elevenlabs/preview-audio?token={token}",
            "cache_hit": False,
        }

    def prepare_preview_audio(
        self,
        draft_path: str | Path,
        audio_export_data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        raw = str(draft_path or "").strip()
        if not raw:
            raise ElevenLabsSttError("EMPTY_PATH", "Thiếu đường dẫn Draft CapCut.", 400)
        store = DraftStore()
        content_path, _ = store.load(raw)
        draft_dir = store.draft_dir_for_content(content_path)
        draft_name = store.display_name(draft_dir)
        audio_cfg = AudioExportConfig.model_validate(audio_export_data or {})
        token = self._compute_preview_token(draft_dir, content_path, audio_cfg)

        existing_srt, existing_src = extract_existing_srt_from_draft(draft_dir)
        meta_path = self.preview_dir / f"{token}.meta.json"
        if meta_path.is_file():
            try:
                cached_meta = json.loads(meta_path.read_text(encoding="utf-8"))
                ext = str(cached_meta.get("ext") or ".wav")
                audio_file = self.preview_dir / f"{token}{ext}"
                if audio_file.is_file() and audio_file.stat().st_size > 0:
                    os.utime(meta_path, None)
                    return {
                        "ok": True,
                        **cached_meta,
                        "audio_url": f"/api/editor/elevenlabs/preview-audio?token={token}",
                        "cache_hit": True,
                        "existing_srt_text": existing_srt,
                        "existing_srt_source": existing_src,
                    }
            except (OSError, ValueError):
                pass

        with tempfile.TemporaryDirectory(prefix="sunny_el_prev_") as tmp_str:
            export_info = export_draft_audio(
                draft_dir,
                audio_cfg,
                Path(tmp_str),
                multi_channel=False,
            )
            stored = self._store_preview_audio(
                token,
                Path(export_info["audio_path"]),
                draft_dir=draft_dir,
                draft_name=draft_name,
                export_info=export_info,
            )
        return {
            "ok": True,
            **stored,
            "existing_srt_text": existing_srt,
            "existing_srt_source": existing_src,
        }

    def resolve_preview_audio(self, token: str) -> tuple[Path, str]:
        clean = str(token or "").strip().lower()
        if not _PREVIEW_TOKEN_RE.fullmatch(clean):
            raise ElevenLabsSttError(
                "INVALID_PREVIEW_TOKEN", "Mã audio preview không hợp lệ.", 400
            )
        for ext, ctype in ((".wav", "audio/wav"), (".mp3", "audio/mpeg")):
            cand = (self.preview_dir / f"{clean}{ext}").resolve()
            if cand.parent == self.preview_dir and cand.is_file():
                return cand, ctype
        raise ElevenLabsSttError(
            "PREVIEW_NOT_FOUND",
            "Audio preview đã hết hạn hoặc chưa được tạo. Hãy bấm tải lại audio Draft.",
            404,
        )

    def _get_sunny_glossary(self) -> str:
        try:
            prefs = self.studio._load_form_preferences()
            return str(prefs.get("stt_glossary") or "")
        except Exception:  # noqa: BLE001
            return ""

    def key_status(self) -> dict[str, Any]:
        store = CredentialStore()
        has_win = False
        try:
            has_win = bool(store.read("ELEVENLABS_API_KEY"))
        except Exception:  # noqa: BLE001
            has_win = False
        has_any = False
        try:
            has_any = bool(environment_key("ELEVENLABS_API_KEY"))
        except Exception:  # noqa: BLE001
            has_any = False
        return {
            "provider": "ELEVENLABS_API_KEY",
            "configured_in_windows": has_win,
            "configured_anywhere": has_any,
            "prefix_hint": "sk_...",
        }

    def save_key(self, raw_key: str) -> dict[str, Any]:
        CredentialStore().write("ELEVENLABS_API_KEY", raw_key)
        with self._lock:
            self._quota_cache = None
            self._quota_cache_ts = 0.0
            self._quota_cache_fp = ""
        return {
            "ok": True,
            "key": self.key_status(),
            "message": "Đã lưu khóa ElevenLabs an toàn vào Windows Credential Manager!",
        }

    def delete_key(self) -> dict[str, Any]:
        CredentialStore().delete("ELEVENLABS_API_KEY")
        with self._lock:
            self._quota_cache = None
            self._quota_cache_ts = 0.0
            self._quota_cache_fp = ""
        return {
            "ok": True,
            "key": self.key_status(),
            "message": "Đã xóa khóa ElevenLabs khỏi Windows Credential Manager.",
        }

    def check_key_and_quota(
        self, *, raw_key: str = "", force: bool = True
    ) -> dict[str, Any]:
        clean_override = raw_key.strip()
        if clean_override:
            conn = check_connection(
                "ELEVENLABS_API_KEY", api_key_override=clean_override
            )
            return {
                "ok": True,
                "key": self.key_status(),
                "checked_unsaved_input": True,
                "result": conn.as_dict(),
            }

        cur_key = ""
        try:
            cur_key = environment_key("ELEVENLABS_API_KEY")
        except Exception:  # noqa: BLE001
            cur_key = ""
        fp = hashlib.sha256(cur_key.encode("utf-8")).hexdigest()[:16] if cur_key else "empty"

        if not force:
            with self._lock:
                if (
                    self._quota_cache is not None
                    and self._quota_cache_fp == fp
                    and (time.monotonic() - self._quota_cache_ts) < 25.0
                ):
                    return {
                        "ok": True,
                        "key": self.key_status(),
                        "cached": True,
                        "result": self._quota_cache,
                    }

        conn = check_connection("ELEVENLABS_API_KEY")
        res_dict = conn.as_dict()
        with self._lock:
            self._quota_cache = res_dict
            self._quota_cache_ts = time.monotonic()
            self._quota_cache_fp = fp
        return {
            "ok": True,
            "key": self.key_status(),
            "cached": False,
            "result": res_dict,
        }

    def available_fonts(self) -> list[dict[str, Any]]:
        try:
            from .capcut_workbench import _font_is_resolvable

            selected_ids = {
                str(p.get("style", {}).get("font_resource_id") or "")
                for p in self.profiles.list_profiles().get("profiles", [])
                if isinstance(p, dict)
            }
            selected_ids.discard("")
            if hasattr(self.studio, "_fonts_catalog_payload"):
                rows, _total = self.studio._fonts_catalog_payload(
                    selected_ids=selected_ids, limit=120
                )
                return [
                    {
                        **r,
                        "cached": bool(
                            r.get("cached")
                            or _font_is_resolvable(str(r.get("resource_id") or ""))
                        ),
                    }
                    for r in rows
                ]
            from .capcut_env import default_effect_cache

            library = mate_library()
            cache = default_effect_cache()
            rows, _total = build_deduplicated_font_catalog(
                library,
                selected_ids=selected_ids,
                limit=120,
                cache_dir=Path(cache) if cache else None,
                include_windows=True,
            )
            return [
                {
                    **r,
                    "cached": bool(
                        r.get("cached")
                        or _font_is_resolvable(str(r.get("resource_id") or ""))
                    ),
                }
                for r in rows
            ]
        except Exception:  # noqa: BLE001
            return []

    def bootstrap(self) -> dict[str, Any]:
        prof_data = self.profiles.list_profiles()
        glossary = self._get_sunny_glossary()
        _, canonical_terms = _parse_glossary(glossary)
        default_dir = ""
        try:
            default_dir = str(default_capcut_drafts_dir(create=False))
        except Exception:  # noqa: BLE001
            default_dir = ""
        with self._lock:
            recent_jobs = sorted(
                self._jobs.values(),
                key=lambda j: j.get("created_ts", 0),
                reverse=True,
            )[:8]
        return {
            "ok": True,
            "key": self.key_status(),
            "active_profile_id": prof_data["active_profile_id"],
            "profiles": prof_data["profiles"],
            "fonts": self.available_fonts(),
            "default_capcut_drafts_dir": default_dir,
            "sunny_glossary_line_count": len(
                [ln for ln in glossary.splitlines() if ln.strip() and not ln.strip().startswith("#")]
            ),
            "sunny_glossary_canonical_count": len(canonical_terms),
            "ffmpeg_ready": bool(shutil.which("ffmpeg")),
            "ffprobe_ready": bool(shutil.which("ffprobe")),
            "recent_jobs": [self._public_job(j) for j in recent_jobs],
        }

    def pick_draft_folder(self) -> dict[str, Any]:
        if os.name != "nt":
            raise ElevenLabsSttError(
                "PICKER_UNSUPPORTED",
                "Hộp thoại chọn thư mục trực tiếp chỉ hỗ trợ Windows.",
                400,
            )
        initial = str(default_capcut_drafts_dir(create=False))
        escaped = initial.replace("'", "''")
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
            "$d.Description = 'Chon thu muc Draft CapCut (don le hoac thu muc chua nhieu Draft)'; "
            f"$d.SelectedPath = '{escaped}'; "
            "$d.ShowNewFolderButton = $false; "
            "$top = New-Object System.Windows.Forms.Form; $top.TopMost = $true; "
            "if ($d.ShowDialog($top) -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.SelectedPath }"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        chosen = (proc.stdout or "").strip()
        if not chosen:
            return {"ok": True, "cancelled": True}
        drafts = discover_drafts_in_folder(chosen)
        return {
            "ok": True,
            "cancelled": False,
            "folder_path": chosen,
            "drafts": drafts,
        }

    def run_single_draft(
        self,
        draft_path: str | Path,
        *,
        stt_params: ElevenLabsSttParams,
        post_process: PostProcessConfig,
        style: SubtitleStyleConfig,
        audio_export: AudioExportConfig,
        bypass_cache: bool = False,
        on_step=None,
    ) -> dict[str, Any]:
        draft_dir = assert_writable_draft_path(Path(draft_path))
        glossary_text = self._get_sunny_glossary()
        extra_keyterms: list[str] = []
        if post_process.auto_include_glossary_keyterms and glossary_text.strip():
            _, canonical_terms = _parse_glossary(glossary_text)
            extra_keyterms = canonical_terms[:200]

        if on_step:
            on_step("exporting_audio", "Đang xuất audio giọng nói từ Draft CapCut…")
        preview_meta: dict[str, Any] | None = None
        with tempfile.TemporaryDirectory(prefix="sunny_el_stt_") as tmp_str:
            export_info = export_draft_audio(
                draft_dir,
                audio_export,
                Path(tmp_str),
                multi_channel=bool(stt_params.use_multi_channel),
            )

            if on_step:
                on_step("transcribing", "Đang gửi audio lên ElevenLabs Speech-to-Text…")
            stt_res = self.client.transcribe(
                Path(export_info["audio_path"]),
                export_info["audio_sha256"],
                stt_params,
                extra_keyterms=extra_keyterms,
                bypass_cache=bypass_cache,
            )
            if not stt_res.get("cache_hit"):
                with self._lock:
                    self._quota_cache = None
                    self._quota_cache_ts = 0.0

            raw_srt = stt_res["raw_srt"]
            cached_words = stt_res.get("words") if isinstance(stt_res.get("words"), list) else []
            if cached_words:
                self._remember_draft_words_key(draft_dir, stt_res["cache_key"])

            # Layer 2 + Layer 3: auto-compute safe line/segment/duration budget from TikTok Safe Zone + max_lines (1 or 2)
            budget = resolve_subtitle_split_budget(stt_params, style)
            max_lines_lim = budget["max_lines"]
            eff_line_chars = budget["max_line_chars"]
            eff_seg_chars = budget["max_segment_chars"]
            eff_dur_s = budget["max_segment_duration_s"]
            lang = stt_params.language_code or "vi"

            raw_word_total = sum(len(c.text.split()) for c in parse_srt(raw_srt))
            valid_words_count = sum(
                1
                for w in cached_words
                if isinstance(w, dict) and str(w.get("type") or "word") == "word"
            )
            use_smart_words = bool(
                post_process.smart_vi_split
                and cached_words
                and (
                    raw_word_total == 0
                    or valid_words_count >= max(2, int(raw_word_total * 0.75))
                )
            )
            effective_kts = _merge_reconciliation_keyterms(
                stt_params.keyterms, post_process=post_process, glossary_text=glossary_text
            )
            if use_smart_words:
                smart_stats: dict[str, int] = {}
                source_srt = smart_words_to_srt(
                    cached_words,
                    stt_params,
                    post_process=post_process,
                    style=style,
                    stats_out=smart_stats,
                    glossary_text=glossary_text,
                    extra_keyterms=extra_keyterms,
                )
                effective_srt_source = "smart_vi_words"
                processed_srt, pp_stats = post_process_srt(
                    source_srt,
                    post_process,
                    glossary_text,
                    max_chars_per_line=eff_line_chars if (post_process.balanced_two_line_wrap or max_lines_lim == 1) else None,
                    lang=lang,
                    keyterms=effective_kts,
                    max_lines=max_lines_lim,
                )
                if smart_stats.get("keyterms_applied"):
                    pp_stats["keyterms_applied_cues"] = int(pp_stats.get("keyterms_applied_cues", 0)) + int(
                        smart_stats["keyterms_applied"]
                    )
                if post_process.balanced_two_line_wrap or style.safe_width_protect or max_lines_lim == 1:
                    processed_srt = _enforce_two_line_safe_cues(
                        processed_srt,
                        max_line_chars=eff_line_chars,
                        max_seg_chars=eff_seg_chars,
                        lang=lang,
                        snap_short_gaps=post_process.snap_short_gaps,
                        max_snap_gap_s=post_process.max_snap_gap_s,
                        strip_trailing_punctuation=(
                post_process.strip_trailing_punctuation or post_process.clean_inner_punctuation
            ),
                        max_lines=max_lines_lim,
                        keyterms=effective_kts,
                        max_segment_duration_s=eff_dur_s,
                    )
            elif post_process.smart_vi_split:
                # Pre-upgrade cache without words[] or granularity=none: still run Layer 3 SRT smart re-splitter
                processed_srt, pp_stats = resplit_srt_cues(
                    raw_srt,
                    max_chars_per_line=eff_line_chars,
                    max_segment_chars=eff_seg_chars,
                    max_segment_duration_s=eff_dur_s,
                    post_process=post_process,
                    glossary_text=glossary_text,
                    lang=lang,
                    max_lines=max_lines_lim,
                    keyterms=effective_kts,
                )
                effective_srt_source = stt_res["srt_source"]
            else:
                effective_srt_source = stt_res["srt_source"]
                processed_srt, pp_stats = post_process_srt(
                    raw_srt,
                    post_process,
                    glossary_text,
                    max_chars_per_line=eff_line_chars if (post_process.balanced_two_line_wrap or max_lines_lim == 1) else None,
                    lang=lang,
                    keyterms=effective_kts,
                    max_lines=max_lines_lim,
                )
                if style.safe_width_protect or max_lines_lim == 1:
                    processed_srt = _enforce_two_line_safe_cues(
                        processed_srt,
                        max_line_chars=eff_line_chars,
                        max_seg_chars=eff_seg_chars,
                        lang=lang,
                        snap_short_gaps=post_process.snap_short_gaps,
                        max_snap_gap_s=post_process.max_snap_gap_s,
                        strip_trailing_punctuation=(
                post_process.strip_trailing_punctuation or post_process.clean_inner_punctuation
            ),
                        max_lines=max_lines_lim,
                        keyterms=effective_kts,
                        max_segment_duration_s=eff_dur_s,
                    )

            if on_step:
                on_step("inserting_srt", "Đang backup draft_content.json, lưu .srt & chèn track phụ đề mới…")
            insert_res = insert_srt_into_draft(
                draft_dir,
                processed_srt,
                style,
                always_new_track=True,
                max_lines=max_lines_lim,
            )

            # Store preview audio AFTER draft_content.json is updated so its token matches subsequent prepare_preview_audio calls
            try:
                store = DraftStore()
                c_path = store.resolve_content_path(draft_dir)
                p_tok = self._compute_preview_token(draft_dir, c_path, audio_export)
                preview_meta = self._store_preview_audio(
                    p_tok,
                    Path(export_info["audio_path"]),
                    draft_dir=draft_dir,
                    draft_name=store.display_name(draft_dir),
                    export_info=export_info,
                )
            except Exception:  # noqa: BLE001
                preview_meta = None

        return {
            "ok": True,
            "draft_dir": insert_res["draft_dir"],
            "draft_name": insert_res["draft_name"],
            "audio_export": {
                k: v for k, v in export_info.items() if k != "audio_path"
            },
            "preview_audio": preview_meta,
            "cache_hit": stt_res["cache_hit"],
            "cache_key": stt_res["cache_key"],
            "has_cached_words": bool(cached_words),
            "srt_source": effective_srt_source,
            "language_code": stt_res["language_code"],
            "word_count": stt_res["word_count"],
            "entities": stt_res.get("entities") or [],
            "post_process_stats": pp_stats,
            "raw_srt": raw_srt,
            "srt_text": insert_res["srt_text"],
            "srt_path": insert_res["srt_path"],
            "backup_path": insert_res["backup_path"],
            "inserted_track_id": insert_res["inserted_track_id"],
            "inserted_track_name": insert_res["inserted_track_name"],
            "cue_count": insert_res["cue_count"],
            "existing_text_tracks_preserved": insert_res["existing_text_tracks_preserved"],
            "total_text_tracks": insert_res["total_text_tracks"],
            "line_max_width": insert_res["line_max_width"],
            "safe_max_chars_per_line": insert_res["safe_max_chars_per_line"],
            "tiktok_safety": insert_res["tiktok_safety"],
        }

    def _public_job(self, job: dict[str, Any]) -> dict[str, Any]:
        return deepcopy(job)

    def start_job(self, data: dict[str, Any], *, sync: bool = False) -> dict[str, Any]:
        raw_paths = data.get("draft_paths")
        if isinstance(raw_paths, list) and raw_paths:
            draft_paths = [str(p).strip() for p in raw_paths if str(p).strip()]
        else:
            single = str(data.get("draft_path") or "").strip()
            draft_paths = [single] if single else []
        if not draft_paths:
            raise ElevenLabsSttError(
                "NO_DRAFTS_SELECTED",
                "Hãy chọn ít nhất 1 thư mục Draft CapCut để chạy ElevenLabs STT.",
                400,
            )

        # Resolve profile base + inline overrides
        profile_id = str(data.get("profile_id") or "").strip()
        if profile_id:
            base_profile = self.profiles.get_profile(profile_id)
        else:
            prof_list = self.profiles.list_profiles()
            base_profile = self.profiles.get_profile(prof_list["active_profile_id"])

        stt_params = ElevenLabsSttParams.model_validate(
            {**base_profile.stt.model_dump(), **(data.get("stt") or {})}
        )
        post_process = PostProcessConfig.model_validate(
            {**base_profile.post_process.model_dump(), **(data.get("post_process") or {})}
        )
        style = SubtitleStyleConfig.model_validate(
            {**base_profile.style.model_dump(), **(data.get("style") or {})}
        )
        audio_export = AudioExportConfig.model_validate(
            {**base_profile.audio_export.model_dump(), **(data.get("audio_export") or {})}
        )
        bypass_cache = bool(data.get("bypass_cache", False))

        # Validate paths upfront before starting background work
        resolved_paths = [str(assert_writable_draft_path(Path(p))) for p in draft_paths]

        job_id = f"elstt_{uuid4().hex[:10]}"
        job = {
            "job_id": job_id,
            "status": "running",
            "created_ts": time.time(),
            "finished_ts": None,
            "profile_id": base_profile.profile_id,
            "profile_name": base_profile.name,
            "bypass_cache": bypass_cache,
            "total": len(resolved_paths),
            "completed": 0,
            "succeeded": 0,
            "failed": 0,
            "progress_percent": 0,
            "current_message": "Đang khởi chạy quy trình ElevenLabs STT…",
            "items": [
                {
                    "draft_dir": p,
                    "draft_name": Path(p).name,
                    "status": "queued",
                    "step_message": "Đang chờ xử lý…",
                    "result": None,
                    "error": "",
                }
                for p in resolved_paths
            ],
        }
        with self._lock:
            self._jobs[job_id] = job
            # Keep last 24 jobs in memory
            if len(self._jobs) > 24:
                oldest = sorted(
                    self._jobs.items(), key=lambda kv: kv[1].get("created_ts", 0)
                )[:-24]
                for old_id, _ in oldest:
                    self._jobs.pop(old_id, None)

        def _worker() -> None:
            for idx, d_path in enumerate(resolved_paths):
                def _on_step(step_code: str, step_msg: str, i: int = idx) -> None:
                    with self._lock:
                        item = self._jobs[job_id]["items"][i]
                        item["status"] = step_code
                        item["step_message"] = step_msg
                        self._jobs[job_id]["current_message"] = f"[{i + 1}/{len(resolved_paths)}] {item['draft_name']}: {step_msg}"

                try:
                    res = self.run_single_draft(
                        d_path,
                        stt_params=stt_params,
                        post_process=post_process,
                        style=style,
                        audio_export=audio_export,
                        bypass_cache=bypass_cache,
                        on_step=_on_step,
                    )
                    with self._lock:
                        item = self._jobs[job_id]["items"][idx]
                        item["draft_name"] = res["draft_name"]
                        item["status"] = "done"
                        item["step_message"] = (
                            f"Xong ({res['cue_count']} dòng SRT · "
                            + ("Cache 0 credit" if res["cache_hit"] else "ElevenLabs API mới")
                            + ")"
                        )
                        item["result"] = res
                        self._jobs[job_id]["succeeded"] += 1
                except Exception as exc:  # noqa: BLE001
                    with self._lock:
                        item = self._jobs[job_id]["items"][idx]
                        item["status"] = "error"
                        item["error"] = str(exc)
                        item["step_message"] = f"Lỗi: {exc}"
                        self._jobs[job_id]["failed"] += 1
                finally:
                    with self._lock:
                        j = self._jobs[job_id]
                        j["completed"] = idx + 1
                        j["progress_percent"] = round(((idx + 1) / len(resolved_paths)) * 100)

            with self._lock:
                j = self._jobs[job_id]
                j["finished_ts"] = time.time()
                if j["failed"] == 0:
                    j["status"] = "done"
                    j["current_message"] = f"Hoàn tất {j['succeeded']}/{j['total']} Draft!"
                elif j["succeeded"] > 0:
                    j["status"] = "partial"
                    j["current_message"] = (
                        f"Hoàn tất {j['succeeded']}/{j['total']} Draft ({j['failed']} lỗi)."
                    )
                else:
                    j["status"] = "failed"
                    j["current_message"] = f"Thất bại {j['failed']}/{j['total']} Draft."

        if sync:
            _worker()
            return {"ok": True, "job": self.get_job(job_id)}

        thread = threading.Thread(
            target=_worker, name=f"sunny-elevenlabs-{job_id}", daemon=True
        )
        thread.start()
        return {"ok": True, "job": self.get_job(job_id)}

    def get_job(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                raise ElevenLabsSttError(
                    "JOB_NOT_FOUND", f"Không tìm thấy tác vụ ElevenLabs STT: {job_id}", 404
                )
            return self._public_job(job)

    def apply_edited_srt(self, data: dict[str, Any]) -> dict[str, Any]:
        draft_path = str(data.get("draft_path") or data.get("draft_dir") or "").strip()
        if not draft_path:
            raise ElevenLabsSttError("EMPTY_DRAFT", "Thiếu đường dẫn Draft CapCut.", 400)
        srt_text = str(data.get("srt_text") or "")
        style = SubtitleStyleConfig.model_validate(data.get("style") or {})
        replace_track_id = str(data.get("replace_track_id") or "").strip()
        always_new_track = bool(data.get("always_new_track", False))
        track_name = str(data.get("track_name") or "").strip()
        raw_ml = data.get("max_lines")
        if raw_ml is None and isinstance(data.get("stt"), dict):
            raw_ml = data["stt"].get("max_lines")
        max_lines_lim = 1 if str(raw_ml or "2").strip() == "1" else 2
        return insert_srt_into_draft(
            draft_path,
            srt_text,
            style,
            track_name=track_name,
            replace_track_id=replace_track_id,
            always_new_track=always_new_track,
            max_lines=max_lines_lim,
        )

    def resplit_draft_srt(self, data: dict[str, Any]) -> dict[str, Any]:
        """Layer 3 instant 0-credit local re-split from cached words[] (or fallback SRT cues)."""
        draft_path = str(data.get("draft_path") or data.get("draft_dir") or "").strip()
        cache_key = str(data.get("cache_key") or "").strip()
        srt_text = str(data.get("srt_text") or "")
        prefer_words = bool(data.get("prefer_words", True))

        stt_params = ElevenLabsSttParams.model_validate(data.get("stt") or {})
        post_process = PostProcessConfig.model_validate(data.get("post_process") or {})
        style = SubtitleStyleConfig.model_validate(data.get("style") or {})
        glossary_text = self._get_sunny_glossary()

        budget = resolve_subtitle_split_budget(stt_params, style)
        max_lines_lim = budget["max_lines"]
        safe_chars = budget["safe_line_chars"]
        eff_line_chars = budget["max_line_chars"]
        eff_seg_chars = budget["max_segment_chars"]
        eff_dur_s = budget["max_segment_duration_s"]
        lang = stt_params.language_code or "vi"

        cached_words: list[dict[str, Any]] = []
        used_cache_key = ""
        if prefer_words:
            cached_words, used_cache_key = self.get_cached_words_for_draft(
                draft_path, cache_key=cache_key
            )

        srt_word_total = sum(len(c.text.split()) for c in parse_srt(srt_text)) if srt_text.strip() else 0
        valid_cached_words = sum(
            1 for w in cached_words if isinstance(w, dict) and str(w.get("type") or "word") == "word"
        )
        words_cover_srt = bool(
            cached_words
            and (srt_word_total == 0 or valid_cached_words >= max(2, int(srt_word_total * 0.75)))
        )

        effective_kts = _merge_reconciliation_keyterms(
            stt_params.keyterms, post_process=post_process, glossary_text=glossary_text
        )
        if words_cover_srt and post_process.smart_vi_split:
            smart_stats: dict[str, int] = {}
            rebuilt = smart_words_to_srt(
                cached_words,
                stt_params,
                post_process=post_process,
                style=style,
                stats_out=smart_stats,
                glossary_text=glossary_text,
                extra_keyterms=effective_kts,
            )
            final_srt, stats = post_process_srt(
                rebuilt,
                post_process,
                glossary_text,
                max_chars_per_line=eff_line_chars if (post_process.balanced_two_line_wrap or max_lines_lim == 1) else None,
                lang=lang,
                keyterms=effective_kts,
                max_lines=max_lines_lim,
            )
            if smart_stats.get("keyterms_applied"):
                stats["keyterms_applied_cues"] = int(stats.get("keyterms_applied_cues", 0)) + int(
                    smart_stats["keyterms_applied"]
                )
            if post_process.balanced_two_line_wrap or style.safe_width_protect or max_lines_lim == 1:
                final_srt = _enforce_two_line_safe_cues(
                    final_srt,
                    max_line_chars=eff_line_chars,
                    max_seg_chars=eff_seg_chars,
                    lang=lang,
                    snap_short_gaps=post_process.snap_short_gaps,
                    max_snap_gap_s=post_process.max_snap_gap_s,
                    strip_trailing_punctuation=(
                post_process.strip_trailing_punctuation or post_process.clean_inner_punctuation
            ),
                    max_lines=max_lines_lim,
                    keyterms=effective_kts,
                    max_segment_duration_s=eff_dur_s,
                )
            source = "cached_words"
        elif words_cover_srt:
            basic_params = stt_params.model_copy(
                update={
                    "max_lines": max_lines_lim,
                    "max_characters_per_line": eff_line_chars,
                    "max_segment_chars": eff_seg_chars,
                    "max_segment_duration_s": eff_dur_s,
                    "keyterms": effective_kts,
                }
            )
            rebuilt = words_to_srt(cached_words, basic_params, style=style)
            final_srt, stats = post_process_srt(
                rebuilt,
                post_process,
                glossary_text,
                max_chars_per_line=eff_line_chars if (post_process.balanced_two_line_wrap or max_lines_lim == 1) else None,
                lang=lang,
                keyterms=effective_kts,
                max_lines=max_lines_lim,
            )
            if style.safe_width_protect or max_lines_lim == 1:
                final_srt = _enforce_two_line_safe_cues(
                    final_srt,
                    max_line_chars=eff_line_chars,
                    max_seg_chars=eff_seg_chars,
                    lang=lang,
                    snap_short_gaps=post_process.snap_short_gaps,
                    max_snap_gap_s=post_process.max_snap_gap_s,
                    strip_trailing_punctuation=(
                post_process.strip_trailing_punctuation or post_process.clean_inner_punctuation
            ),
                    max_lines=max_lines_lim,
                    keyterms=effective_kts,
                    max_segment_duration_s=eff_dur_s,
                )
            source = "cached_words_basic"
        else:
            if not srt_text.strip() and draft_path:
                srt_text, _ = extract_existing_srt_from_draft(draft_path)
            if not srt_text.strip():
                raise ElevenLabsSttError(
                    "NO_SRT_OR_WORDS",
                    "Chưa có dữ liệu words[] trong cache hoặc nội dung SRT để chia lại dòng.",
                    400,
                )
            final_srt, stats = resplit_srt_cues(
                srt_text,
                max_chars_per_line=eff_line_chars,
                max_segment_chars=eff_seg_chars,
                max_segment_duration_s=eff_dur_s,
                post_process=post_process,
                glossary_text=glossary_text,
                lang=lang,
                max_lines=max_lines_lim,
                keyterms=effective_kts,
            )
            source = "srt_cues"

        safety = analyze_srt_tiktok_safety(
            final_srt,
            style,
            max_chars_override=eff_line_chars,
            max_lines=max_lines_lim,
        )
        return {
            "ok": True,
            "source": source,
            "has_cached_words": bool(cached_words),
            "cache_key": used_cache_key or cache_key,
            "srt_text": final_srt,
            "cue_count": safety["total_cues"],
            "max_lines": max_lines_lim,
            "effective_max_chars_per_line": eff_line_chars,
            "effective_max_segment_duration_s": eff_dur_s,
            "safe_max_chars_per_line": safe_chars,
            "stats": stats,
            "tiktok_safety": safety,
        }

    def auto_fit_draft_srt(self, data: dict[str, Any]) -> dict[str, Any]:
        """Layer 4 1-tap auto-fit into TikTok safe width & <=2 balanced lines (preserves user's Y/X!)."""
        draft_path = str(data.get("draft_path") or data.get("draft_dir") or "").strip()
        cache_key = str(data.get("cache_key") or "").strip()
        srt_text = str(data.get("srt_text") or "")
        prefer_words = bool(data.get("prefer_words", False))

        stt_params = ElevenLabsSttParams.model_validate(data.get("stt") or {})
        post_process = PostProcessConfig.model_validate(data.get("post_process") or {})
        style = SubtitleStyleConfig.model_validate(data.get("style") or {})
        glossary_text = self._get_sunny_glossary()

        cached_words: list[dict[str, Any]] = []
        if prefer_words:
            cached_words, _ = self.get_cached_words_for_draft(draft_path, cache_key=cache_key)

        if not srt_text.strip() and not cached_words and draft_path:
            srt_text, _ = extract_existing_srt_from_draft(draft_path)
        if not srt_text.strip() and not cached_words:
            raise ElevenLabsSttError(
                "EMPTY_SRT",
                "Chưa có nội dung SRT nào để tự căn gọn vào vùng an toàn TikTok.",
                400,
            )

        res = auto_fit_srt_for_tiktok(
            srt_text,
            style,
            params=stt_params,
            post_process=post_process,
            glossary_text=glossary_text,
            words=cached_words or None,
            prefer_words=prefer_words and bool(cached_words),
        )
        return res
