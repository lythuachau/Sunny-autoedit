from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CreativeModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class FilterScope(CreativeModel):
    mode: Literal["all", "opening", "middle", "ending"] = "all"
    edge_shots: int = Field(default=1, ge=1, le=20)


class FilterSettings(CreativeModel):
    enabled: bool = False
    resource_id: str = Field(default="", pattern=r"^[0-9]*$")
    intensity: float = Field(default=30, ge=0, le=100)
    scope: FilterScope | None = None


class EffectSettings(CreativeModel):
    enabled: bool = False
    resource_ids: list[str] = Field(default_factory=list, max_length=100)
    every_n_shots: int = Field(default=3, ge=1, le=30)
    parameter_overrides: dict[str, dict[str, float]] | None = Field(
        default=None, max_length=100
    )
    parameter_schema_bindings: dict[str, str] | None = Field(
        default=None, max_length=100
    )

    @model_validator(mode="after")
    def validate_pool(self):
        if any(
            not resource_id.isdecimal()
            or len(values) > 20
            or any(not name or len(name) > 100 for name in values)
            for resource_id, values in (self.parameter_overrides or {}).items()
        ):
            raise ValueError("Thông số hiệu ứng cần mã và tên tham số hợp lệ")
        if any(not value.isdecimal() for value in self.resource_ids) or len(
            set(self.resource_ids)
        ) != len(self.resource_ids):
            raise ValueError("Danh sách hiệu ứng cần mã hợp lệ, không trùng")
        return self


class FramingSettings(CreativeModel):
    enabled: bool = False
    mode: Literal["fit", "fill"] | None = None
    scale_percent: float = Field(default=100, ge=10, le=400)
    x_percent: float = Field(default=0, ge=-100, le=100)
    y_percent: float = Field(default=0, ge=-100, le=100)
    rotation: float = Field(default=0, ge=-180, le=180)
    opacity_percent: float = Field(default=100, ge=0, le=100)


class MotionSettings(CreativeModel):
    mode: Literal["none", "zoom_in", "zoom_out", "pan_left", "pan_right"] = "none"
    amount_percent: float = Field(default=5, ge=1, le=15)


class MaskSettings(CreativeModel):
    enabled: bool = False
    shape: Literal["circle", "rectangle", "horizontal", "heart", "star", "mirror"] = "circle"
    width_percent: float = Field(default=80, gt=0, le=200)
    height_percent: float = Field(default=80, gt=0, le=200)
    x_percent: float = Field(default=0, ge=-100, le=100)
    y_percent: float = Field(default=0, ge=-100, le=100)
    feather: float = Field(default=10, ge=0, le=100)
    rotation: float = Field(default=0, ge=-180, le=180)
    invert: bool = False


class VideoAnimationSettings(CreativeModel):
    enabled: bool = False
    intro_id: str = Field(default="", pattern=r"^[0-9]*$")
    outro_id: str = Field(default="", pattern=r"^[0-9]*$")
    duration_ms: int = Field(default=300, ge=100, le=2000)
    scope: Literal["edges", "all"] = "edges"

    @model_validator(mode="after")
    def validate_selection(self):
        if self.enabled and not (self.intro_id or self.outro_id):
            raise ValueError("Bật hoạt ảnh cần chọn ít nhất một hoạt ảnh vào hoặc ra")
        return self


class CreativeSettings(CreativeModel):
    color_filter: FilterSettings = Field(default_factory=FilterSettings)
    effects: EffectSettings = Field(default_factory=EffectSettings)
    framing: FramingSettings = Field(default_factory=FramingSettings)
    motion: MotionSettings = Field(default_factory=MotionSettings)
    mask: MaskSettings = Field(default_factory=MaskSettings)
    animations: VideoAnimationSettings | None = None

    @model_validator(mode="after")
    def validate_choices(self):
        if self.color_filter.enabled and not self.color_filter.resource_id:
            raise ValueError("Bật bộ lọc màu cần chọn một bộ lọc")
        if self.effects.enabled and not self.effects.resource_ids:
            raise ValueError("Bật hiệu ứng cần tick ít nhất một mục")
        return self
