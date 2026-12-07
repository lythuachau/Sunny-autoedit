from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError


class PresentationModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class TextBackgroundSettings(PresentationModel):
    enabled: bool = False
    style: Literal[1, 2] = 1
    color: str = Field(default="#000000", pattern=r"^#[0-9a-fA-F]{6}$")
    opacity_percent: float = Field(default=70, ge=0, le=100)
    corner_percent: float = Field(default=10, ge=0, le=100)
    width_percent: float = Field(default=14, ge=0, le=100)
    height_percent: float = Field(default=14, ge=0, le=100)
    x_percent: float = Field(default=0, ge=-50, le=50)
    y_percent: float = Field(default=0, ge=-50, le=50)


class TextHighlightSettings(PresentationModel):
    enabled: bool = False
    terms: str = Field(default="", max_length=2000)
    color: str = Field(default="#F3CE73", pattern=r"^#[0-9a-fA-F]{6}$")
    bold: bool = True

    @model_validator(mode="after")
    def validate_terms(self):
        if self.enabled and not self.terms.strip():
            raise ValueError("Bật nhấn từ cần nhập từ/cụm từ, mỗi dòng một mục")
        if len(self.terms.splitlines()) > 100:
            raise ValueError("Nhập tối đa 100 từ/cụm từ cần nhấn")
        return self


class TextAnimationSettings(PresentationModel):
    enabled: bool = False
    intro_id: str = Field(default="", pattern=r"^[0-9]*$")
    outro_id: str = Field(default="", pattern=r"^[0-9]*$")
    loop_id: str = Field(default="", pattern=r"^[0-9]*$")
    duration_ms: int = Field(default=300, ge=100, le=2000)

    @model_validator(mode="after")
    def validate_selection(self):
        if self.enabled and not (self.intro_id or self.outro_id or self.loop_id):
            raise ValueError("Bật hoạt ảnh chữ cần chọn ít nhất một mục")
        return self


class TextShadowSettings(PresentationModel):
    color: str | None = Field(
        default=None, pattern=r"^#[0-9a-fA-F]{6}$", exclude_if=lambda v: v is None
    )
    opacity_percent: float = Field(default=100, ge=0, le=100)
    blur: float = Field(default=15, ge=0, le=100)
    distance: float = Field(default=5, ge=0, le=100)
    angle: float = Field(default=-45, ge=-180, le=180)


class TextAppearance(PresentationModel):
    font_resource_id: str = Field(default="", pattern=r"^(?:[0-9]+|winfont_[0-9a-f]{16})?$")
    size: float = Field(default=8, ge=1, le=100)
    color: str = Field(default="#FFFFFF", pattern=r"^#[0-9a-fA-F]{6}$")
    bold: bool = False
    opacity_percent: float = Field(default=100, ge=0, le=100)
    x_percent: float = Field(default=0, ge=-100, le=100)
    y_percent: float = Field(default=-35, ge=-100, le=100)
    border_width: float = Field(default=0, ge=0, le=100)
    border_color: str = Field(default="#000000", pattern=r"^#[0-9a-fA-F]{6}$")
    shadow: bool = False
    shadow_settings: TextShadowSettings | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    background: TextBackgroundSettings | None = None
    highlight: TextHighlightSettings | None = None
    animations: TextAnimationSettings | None = None
    text_effect_id: str = Field(default="", pattern=r"^[0-9]*$")
    glow_id: str = Field(default="", pattern=r"^[0-9]*$")
    bubble_id: str = Field(default="", pattern=r"^[0-9]*$")


class TitleAppearance(TextAppearance):
    y_percent: float = Field(default=35, ge=-100, le=100)


class TitleSettings(PresentationModel):
    enabled: bool = False
    text: str = Field(default="", max_length=500)
    start_seconds: float = Field(default=0, ge=0, le=36000)
    duration_seconds: float = Field(default=3, gt=0, le=36000)
    appearance: TitleAppearance = Field(default_factory=TitleAppearance)


class CaptionSettings(PresentationModel):
    enabled: bool = False
    max_words: int = Field(default=6, ge=1, le=20)
    max_characters: int = Field(default=45, ge=10, le=150)
    first_line_words: int | None = Field(
        default=None, ge=1, le=8, exclude_if=lambda v: v is None
    )
    appearance: TextAppearance = Field(default_factory=TextAppearance)


class LogoSettings(PresentationModel):
    enabled: bool = False
    path: str = ""
    sha256: str = Field(default="", pattern=r"^(?:[0-9a-f]{64})?$")
    scale_percent: float = Field(default=15, ge=1, le=200)
    x_percent: float = Field(default=35, ge=-100, le=100)
    y_percent: float = Field(default=35, ge=-100, le=100)
    opacity_percent: float = Field(default=100, ge=0, le=100)
    start_seconds: float = Field(default=0, ge=0, le=36000)
    duration_seconds: float | None = Field(default=None, gt=0, le=36000)


class StickerSettings(PresentationModel):
    item_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    enabled: bool = True
    resource_id: str = Field(pattern=r"^[0-9]+$")
    scale_percent: float = Field(default=25, ge=1, le=200)
    x_percent: float = Field(default=30, ge=-100, le=100)
    y_percent: float = Field(default=30, ge=-100, le=100)
    opacity_percent: float = Field(default=100, ge=0, le=100)
    rotation: float = Field(default=0, ge=-180, le=180)
    start_seconds: float = Field(default=0, ge=0, le=36000)
    duration_seconds: float = Field(default=3, gt=0, le=36000)


class PresentationSettings(PresentationModel):
    product_title_case: bool | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    title: TitleSettings = Field(default_factory=TitleSettings)
    captions: CaptionSettings = Field(default_factory=CaptionSettings)
    logo: LogoSettings = Field(default_factory=LogoSettings)
    stickers: list[StickerSettings] | None = Field(default=None, max_length=12)

    @model_validator(mode="after")
    def validate_choices(self):
        if self.stickers and len({item.item_id for item in self.stickers}) != len(
            self.stickers
        ):
            raise ValueError("Mỗi lớp sticker cần mã riêng, không trùng")
        if self.title.enabled and not self.title.text.strip():
            raise ValueError("Bật tiêu đề cần nhập nội dung chữ")
        if self.logo.enabled and not (self.logo.path.strip() and self.logo.sha256):
            raise PydanticCustomError(
                "logo_unverified",
                "Logo đang bật nhưng chưa có ảnh đã xác minh. Vào Nhãn dán → Logo để chọn ảnh và xác minh, hoặc tắt Logo nếu không dùng.",
            )
        return self
