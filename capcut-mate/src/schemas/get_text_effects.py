from typing import List, Optional
from pydantic import BaseModel, Field


class GetTextEffectsRequest(BaseModel):
    """CapCut International text effects list request."""
    mode: Optional[int] = Field(default=0, ge=0, le=2, description="Filter mode: 0=all, 1=Pro, 2=Free")


class TextEffectItem(BaseModel):
    """CapCut International text effect / subtitle template item."""
    id: str = Field(..., description="CapCut text effect resource_id")
    resource_id: str = Field(default="", description="CapCut resource_id")
    effect_id: str = Field(default="", description="CapCut effect_id")
    title: str = Field(..., description="CapCut text effect title")
    effect_type: int = Field(default=1, description="CapCut effect_type (1=word_art, 48=subtitle_template)")
    is_vip: bool = Field(..., description="Whether Pro subscription is required")
    is_pro: bool = Field(default=False, description="Whether Pro subscription is required")
    is_free: bool = Field(default=True, description="Whether free to export")
    commercial_status: str = Field(default="free", description="Commercial status ('free' or 'pro')")
    app_id: int = Field(default=359289, description="Target app_id (359289 = CapCut International)")
    app_target: str = Field(default="capcut", description="Target application")
    app_version: str = Field(default="9.7.1", description="CapCut PC catalog version")
    cover_url: str = Field(default="", description="Static/animated cover image URL")
    video_preview_url: str = Field(default="", description="Dedicated video preview URL (empty if none)")


class GetTextEffectsResponse(BaseModel):
    """CapCut International text effects list response."""
    text_effects: List[TextEffectItem] = Field(..., description="CapCut text effects array")
