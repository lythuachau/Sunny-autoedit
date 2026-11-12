from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .subtitle_models import CaptionModel, SubtitleSettings


class SentenceCreateRequest(CaptionModel):
    draft: str = Field(min_length=1)
    output_path: str | None = None
    settings: SubtitleSettings = Field(default_factory=SubtitleSettings)


class TokenCorrection(CaptionModel):
    token_index: int = Field(ge=0)
    original: str = Field(min_length=1)
    replacement: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    approved_by_user: bool = False

    @model_validator(mode="after")
    def single_token(self):
        if any(len(value.split()) != 1 or value != value.strip() for value in (self.original, self.replacement)):
            raise ValueError("Sửa nhận dạng hiện hỗ trợ thay từng từ; không tự thêm/xóa từ")
        return self


class ContinuousGap(CaptionModel):
    left_segment_id: str
    right_segment_id: str
    evidence: str = Field(min_length=1)
    confirmed_by_user: bool = False


class SentenceChunk(CaptionModel):
    text: str = Field(min_length=1)
    start_anchor: str = ""
    end_anchor: str = ""


class SentenceGroup(CaptionModel):
    sentence_id: str = Field(min_length=1)
    source_segment_ids: list[str] = Field(min_length=1)
    reason: str = Field(min_length=1)
    action: Literal["preserve", "resegment"] = "preserve"
    protected_phrases: list[str] = Field(default_factory=list)
    corrections: list[TokenCorrection] = Field(default_factory=list)
    continuous_gaps: list[ContinuousGap] = Field(default_factory=list)
    chunks: list[SentenceChunk] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_action(self):
        if self.action == "preserve" and (self.chunks or self.corrections or self.continuous_gaps):
            raise ValueError("Nhóm giữ nguyên không nhận thay đổi chữ/timing")
        if self.action == "resegment" and not self.chunks:
            raise ValueError("Nhóm chia lại cần danh sách cụm nghĩa")
        return self


class SentenceDecisionRequest(CaptionModel):
    expected_revision: int = Field(ge=0)
    source_fingerprint: str
    groups: list[SentenceGroup] = Field(min_length=1)


class SentenceApplyRequest(CaptionModel):
    expected_revision: int = Field(ge=0)
    preview_fingerprint: str
    confirmed: Literal[True]
