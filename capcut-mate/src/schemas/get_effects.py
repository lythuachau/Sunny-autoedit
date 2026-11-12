from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class GetEffectsRequest(BaseModel):
    """CapCut International video effects list request."""
    mode: Optional[int] = Field(default=0, ge=0, le=2, description="Filter mode: 0=all, 1=Pro, 2=Free")


class EffectItem(BaseModel):
    """CapCut International video effect item."""
    name: str = Field(..., description="CapCut effect title")
    is_vip: bool = Field(..., description="Whether Pro subscription is required")
    is_pro: bool = Field(default=False, description="Whether Pro subscription is required")
    is_free: bool = Field(default=True, description="Whether free to export")
    commercial_status: str = Field(default="free", description="Commercial status ('free' or 'pro')")
    resource_id: str = Field(..., description="CapCut resource_id")
    effect_id: str = Field(..., description="CapCut effect_id")
    effect_type: int = Field(default=7, description="CapCut effect_type (7=video_scene_effect)")
    app_id: int = Field(default=359289, description="Target app_id (359289 = CapCut International)")
    app_target: str = Field(default="capcut", description="Target application")
    app_version: str = Field(default="9.7.1", description="CapCut PC catalog version")
    icon_url: str = Field(default="", description="Cover image URL")
    cover_url: str = Field(default="", description="Cover image URL")
    video_preview_url: str = Field(default="", description="Dedicated video preview URL (never cover image)")
    has_params: bool = Field(..., description="Whether adjustable parameters exist")
    params: List[Dict[str, Any]] = Field(default_factory=list, description="Parameter definitions and limits")


class GetEffectsResponse(BaseModel):
    """CapCut International video effects list response."""
    effects: List[EffectItem] = Field(..., description="CapCut video effects array")
