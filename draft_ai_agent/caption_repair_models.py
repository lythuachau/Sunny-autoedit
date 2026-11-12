from __future__ import annotations

from typing import Any, Literal

from pydantic import Field, model_validator

from .subtitle_models import CaptionCue, CaptionModel, SubtitleSettings


class RepairCreateRequest(CaptionModel):
    draft: str = Field(min_length=1)
    output_path: str | None = None
    settings: SubtitleSettings = Field(default_factory=SubtitleSettings)


class RepairWindow(CaptionModel):
    window_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    start_us: int = Field(ge=0)
    end_us: int = Field(gt=0)
    caption_segment_ids: list[str] = Field(min_length=1)
    speech_segment_ids: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def valid_interval(self):
        if not 0 < self.end_us - self.start_us <= 30_000_000:
            raise ValueError("Mỗi trích đoạn cần dài trên 0 và tối đa 30 giây")
        for values in (self.caption_segment_ids, self.speech_segment_ids):
            if len(values) != len(set(values)):
                raise ValueError("Danh sách segment bị trùng")
        return self


class RepairPrepareRequest(CaptionModel):
    expected_revision: int = Field(ge=0)
    windows: list[RepairWindow] = Field(min_length=1, max_length=20)


class RepairResource(CaptionModel):
    window_id: str
    vid: str = Field(min_length=1)


class RepairBindRequest(CaptionModel):
    expected_revision: int = Field(ge=0)
    request_fingerprint: str
    draft_session_id: str = Field(min_length=1)
    upload_confirmed: Literal[True]
    resources: list[RepairResource] = Field(min_length=1, max_length=20)


class RepairImportRequest(CaptionModel):
    expected_revision: int = Field(ge=0)
    request_fingerprint: str
    unique_key: str
    response: dict[str, Any]
    semantic_phrases: list[str] = Field(default_factory=list, max_length=500)


class RepairChange(CaptionModel):
    segment_id: str
    window_id: str
    original_text: str
    original_start_us: int
    original_end_us: int
    status: Literal["proposed", "needs_review"]
    reasons: list[str] = Field(default_factory=list)
    recognized_text: str = ""
    cues: list[CaptionCue] = Field(default_factory=list)


class RepairPreview(CaptionModel):
    source_fingerprint: str
    request_fingerprint: str
    response_fingerprint: str
    changes: list[RepairChange]
    preserved_segment_ids: list[str]
    warnings: list[str] = Field(default_factory=list)
    visual_audio_verified: Literal[False] = False


class RepairApplyRequest(CaptionModel):
    expected_revision: int = Field(ge=0)
    preview_fingerprint: str
    confirmed: Literal[True]
