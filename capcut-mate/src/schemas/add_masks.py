from pydantic import BaseModel, Field
from typing import List


class AddMasksRequest(BaseModel):
    """CapCut International add_masks request payload."""
    draft_url: str = Field(default="", description="Draft URL")
    segment_ids: List[str] = Field(default=[], description="Target video segment IDs")
    name: str = Field(default="Ngang", description="CapCut mask type (Horizontal/Ngang, Mirror/Phản chiếu, Circle/Hình tròn, Rectangle/Hình chữ nhật, Heart/Tim, Star/Ngôi sao)")
    X: int = Field(default=0, description="Mask center X offset in pixels")
    Y: int = Field(default=0, description="Mask center Y offset in pixels")
    width: int = Field(default=512, description="Mask width in pixels")
    height: int = Field(default=512, description="Mask height in pixels")
    feather: int = Field(default=0, description="Feather intensity (0-100)")
    rotation: int = Field(default=0, description="Rotation angle in degrees")
    invert: bool = Field(default=False, description="Invert mask")
    roundCorner: int = Field(default=0, description="Round corner radius (0-100, Rectangle only)")


class AddMasksResponse(BaseModel):
    """添加遮罩响应参数"""
    draft_url: str = Field(default="", description="草稿URL")
    masks_added: int = Field(default=0, description="成功添加的遮罩数量")
    affected_segments: List[str] = Field(default=[], description="受影响的片段ID列表")
    mask_ids: List[str] = Field(default=[], description="遮罩ID列表")