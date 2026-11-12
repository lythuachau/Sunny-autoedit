from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CaptionModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class SubtitleSettings(CaptionModel):
    mode: Literal["auto_if_missing", "off"] = "auto_if_missing"
    language: Literal["vi-VN"] = "vi-VN"
    target_words_per_line: int = Field(default=4, ge=2, le=4)
    maximum_words_per_line: int = Field(default=5, ge=4, le=5)
    maximum_lines: Literal[2] = 2
    maximum_duration_ms: int = Field(default=2500, ge=500, le=5000)
    pause_split_ms: int = Field(default=350, ge=150, le=1000)
    tail_ms: int = Field(default=80, ge=0, le=150)
    protected_phrases: list[str] = Field(default_factory=lambda: ["âm thầm", "nuôi dưỡng", "mã não", "nhập môn", "tự nhiên", "thường xuyên"])
    caption_segment_ids: list[str] = Field(default_factory=list)
    decorative_text_segment_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def discard_retired_source_options(cls, value):
        if isinstance(value, dict):
            value = {k: v for k, v in value.items() if k not in {"speech_segment_ids", "allow_capcut_upload"}}
        return value

    @model_validator(mode="after")
    def valid_phrases(self):
        if any(not p.strip() or len(p.split()) > self.maximum_words_per_line for p in self.protected_phrases):
            raise ValueError("Cụm nghĩa cần có nội dung và vừa giới hạn từ một dòng")
        return self

    def without_source_binding(self):
        return self.model_copy(update={"caption_segment_ids": [], "decorative_text_segment_ids": []})


class CaptionWord(CaptionModel):
    text: str = Field(min_length=1)
    start_us: int = Field(ge=0)
    end_us: int = Field(gt=0)

    @model_validator(mode="after")
    def positive_interval(self):
        if self.end_us <= self.start_us or not self.text.strip():
            raise ValueError("Từ phụ đề cần nội dung và khoảng thời gian dương")
        return self


class CaptionCue(CaptionModel):
    cue_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    text: str = Field(min_length=1)
    start_us: int = Field(ge=0)
    end_us: int = Field(gt=0)
    words: list[CaptionWord] = Field(default_factory=list)
    source_segment_id: str
    native_material: dict[str, Any] = Field(default_factory=dict)
    native_segment: dict[str, Any] = Field(default_factory=dict)


class SubtitlePlan(CaptionModel):
    source_fingerprint: str
    request_fingerprint: str
    configuration_fingerprint: str
    unique_key: str
    draft_session_id: str = ""
    provenance: Literal["capcut_desktop_timeline", "legacy_source_api"] = "legacy_source_api"
    recognition_fingerprint: str = ""
    cues: list[CaptionCue] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class CaptionStageRequest(CaptionModel):
    expected_revision: int = Field(ge=0)


class CaptionImportRequest(CaptionModel):
    expected_revision: int = Field(ge=0)
    confirmed_in_capcut: Literal[True]
    semantic_phrases: list[str] = Field(default_factory=list, max_length=500)
