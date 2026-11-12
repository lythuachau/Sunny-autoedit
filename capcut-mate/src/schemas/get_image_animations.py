from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class GetImageAnimationsRequest(BaseModel):
    """CapCut International video/image animations list request."""
    mode: Optional[int] = Field(default=0, description="Filter mode: 0=all, 1=Pro, 2=Free")
    type: Optional[Literal["in", "out", "loop"]] = Field(
        default=None, description="Animation slot: in, out, or loop"
    )


class ImageAnimationItem(BaseModel):
    """CapCut International video/image animation item."""
    resource_id: str = Field(..., description="CapCut resource_id")
    type: str = Field(..., description="Animation type (in/out/loop)")
    category_id: str = Field(..., description="Category identifier")
    category_name: str = Field(..., description="Category name")
    duration: int = Field(..., description="Default duration in microseconds")
    id: str = Field(..., description="CapCut effect_id")
    name: str = Field(..., description="CapCut animation title")
    request_id: str = Field(default="", description="Request ID")
    start: int = Field(default=0, description="Animation start offset")
    icon_url: str = Field(default="", description="Cover image URL")
    cover_url: str = Field(default="", description="Cover image URL")
    video_preview_url: str = Field(default="", description="Dedicated video preview URL (never cover image)")
    material_type: str = Field(default="video", description="Material type")
    panel: str = Field(default="video", description="CapCut panel")
    path: str = Field(default="", description="Local path")
    platform: str = Field(default="all", description="Platform")
    effect_type: int = Field(default=13, description="CapCut effect_type (13=video_animation)")
    is_vip: bool = Field(default=False, description="Whether Pro subscription is required")
    is_pro: bool = Field(default=False, description="Whether Pro subscription is required")
    is_free: bool = Field(default=True, description="Whether free to export")
    commercial_status: str = Field(default="free", description="Commercial status ('free' or 'pro')")
    app_id: int = Field(default=359289, description="Target app_id (359289 = CapCut International)")
    app_target: str = Field(default="capcut", description="Target application")
    app_version: str = Field(default="9.7.1", description="CapCut PC catalog version")


class GetImageAnimationsResponse(BaseModel):
    """CapCut International video/image animations list response."""
    effects: List[ImageAnimationItem] = Field(..., description="CapCut video/image animations array")
