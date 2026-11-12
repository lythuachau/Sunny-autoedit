from typing import List
from pydantic import BaseModel, Field


class StickerItem(BaseModel):
    """CapCut International (app_id=359289) sticker item."""
    title: str = Field(..., description="CapCut sticker title")
    sticker_id: str = Field(..., description="CapCut sticker resource_id")
    image_url: str = Field(default="", description="CapCut sticker cover preview image URL")
    app_id: int = Field(default=359289, description="Target app_id (359289 = CapCut International)")
    app_target: str = Field(default="capcut", description="Target application")
    is_vip: bool = Field(default=False, description="Whether Pro subscription is required")
    commercial_status: str = Field(default="free", description="Commercial status ('free' or 'pro')")


class SearchStickerRequest(BaseModel):
    """CapCut International sticker search request."""
    keyword: str = Field(..., description="Sticker search keyword")


class SearchStickerResponse(BaseModel):
    """CapCut International sticker search response."""
    data: List[StickerItem] = Field(..., description="Matched CapCut stickers (empty list if none match)")
