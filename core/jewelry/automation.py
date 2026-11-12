from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .creative_models import CreativeSettings
from .presentation_models import PresentationSettings


class AutoModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class TransitionSettings(AutoModel):
    resource_ids: list[str] = Field(
        default_factory=lambda: ["6724845717472416269"], max_length=500
    )
    mode: Literal["semantic", "balanced"] = "semantic"
    duration_ms: int = Field(default=350, ge=100, le=2000)
    avoid_adjacent_repeat: bool = True

    @model_validator(mode="after")
    def validate_pool(self):
        if not self.resource_ids:
            raise ValueError("Chọn ít nhất một chuyển cảnh cho mọi mối nối")
        if len(set(self.resource_ids)) != len(self.resource_ids):
            raise ValueError("Danh sách chuyển cảnh bị trùng")
        if any(not value.isdecimal() for value in self.resource_ids):
            raise ValueError("Mã chuyển cảnh không hợp lệ")
        return self


class PacingSettings(AutoModel):
    minimum_seconds: float = Field(default=2.8, ge=0.3, le=10)
    target_seconds: float = Field(default=3.8, ge=0.3, le=10)
    maximum_seconds: float = Field(default=5.0, ge=0.3, le=10)

    @model_validator(mode="after")
    def validate_order(self):
        if not self.minimum_seconds <= self.target_seconds <= self.maximum_seconds:
            raise ValueError("Nhịp cảnh cần: ngắn nhất ≤ mục tiêu ≤ dài nhất")
        return self


class VoiceSettings(AutoModel):
    layers: list[str] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def validate_layers(self):
        if any(not value.isdecimal() for value in self.layers):
            raise ValueError("Mã bộ lọc giọng không hợp lệ")
        return self


class AutomationSettings(AutoModel):
    transitions: TransitionSettings = Field(default_factory=TransitionSettings)
    pacing: PacingSettings = Field(default_factory=PacingSettings)
    voice: VoiceSettings = Field(default_factory=VoiceSettings)
    music_fade_in_ms: int = Field(default=350, ge=0, le=10000)
    music_fade_out_ms: int = Field(default=800, ge=0, le=10000)
    backend_mode: Literal["prefer_request", "request_only"] = "prefer_request"
    creative: CreativeSettings | None = None
    presentation: PresentationSettings | None = None
