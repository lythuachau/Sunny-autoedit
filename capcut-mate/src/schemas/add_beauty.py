from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.pyJianYingDraft.metadata.beauty_meta import ALL_FACES


class BeautySkinGroup(BaseModel):
    """CapCut International Retouch -> Skin ('Làn da') parameters. 0 removes/disables an active slider."""

    model_config = ConfigDict(extra="forbid")

    smooth: Optional[float] = Field(default=None, ge=0, le=100, description="CapCut Làm mịn (Smooth, 7408393759580327174) intensity (0-100)")
    whitening: Optional[float] = Field(default=None, ge=0, le=100, description="CapCut Làm trắng (Brighten/Whitening, 7408430474407791877) intensity (0-100)")
    acne_removal: Optional[float] = Field(default=None, ge=0, le=100, description="CapCut Xóa vết thâm (Blemish/Acne removal, 7445181021638627841) intensity (0-100)")
    blemish: Optional[float] = Field(default=None, ge=0, le=100, description="Alias for acne_removal / Xóa vết thâm (7445181021638627841) intensity (0-100)")
    wrinkle_removal: Optional[float] = Field(default=None, ge=0, le=100, description="CapCut Xóa nhăn (Wrinkle removal, 7502287385028218129) intensity (0-100)")
    wrinkle: Optional[float] = Field(default=None, ge=0, le=100, description="Alias for wrinkle_removal / Xóa nhăn (7502287385028218129) intensity (0-100)")
    face_lift: Optional[float] = Field(default=None, ge=0, le=100, description="CapCut Căng da mặt (Face lift, 7517581737665285377) intensity (0-100)")
    even: Optional[float] = Field(default=None, ge=0, le=100, description="CapCut Làm đều màu da (Even skin, 7408430512072609029) intensity (0-100)")
    plump: Optional[float] = Field(default=None, ge=0, le=100, description="CapCut Đầy đặn (Plump, 7406275746551041286) intensity (0-100)")
    dewrinkle: Optional[float] = Field(default=None, ge=0, le=100, description="CapCut Xoá nếp nhăn khoé miệng (Smile lines, 7408430647095741702) intensity (0-100)")
    bright_eye: Optional[float] = Field(default=None, ge=0, le=100, description="CapCut Làm sáng vùng mắt (Brighten eyes, 7408429836730977542) intensity (0-100)")
    dark_circle: Optional[float] = Field(default=None, ge=0, le=100, description="CapCut Xóa quầng thâm mắt (Dark circles, 7408409931176512774) intensity (0-100)")
    white_teeth: Optional[float] = Field(default=None, ge=0, le=100, description="CapCut Làm trắng răng (White teeth, 7408409685415578885) intensity (0-100)")
    skin_tone: str = Field(default="", description="CapCut skin tone preset ('Màu da' / 'Cool' / 'Warm'); empty disables")
    temperature: float = Field(default=0, ge=0, le=99, description="Skin tone temperature (0-99), active when skin_tone is set")
    intensity: float = Field(default=60, ge=0, le=100, description="Skin tone intensity (0-100), active when skin_tone is set")


class BeautyShapeGroup(BaseModel):
    """CapCut International Retouch -> Face Shape ('Khuôn mặt') parameters."""

    model_config = ConfigDict(extra="forbid")

    small_face: Optional[float] = Field(default=None, ge=0, le=100, description="Làm thon gọn mặt (7406275643517848838) intensity (0-100)")
    slim: Optional[float] = Field(default=None, ge=0, le=100, description="Thon thả (7408429681466297606) intensity (0-100)")
    v_shape: Optional[float] = Field(default=None, ge=0, le=100, description="Mặt V-line (7406276308130483461) intensity (0-100)")
    jaw: Optional[float] = Field(default=None, ge=0, le=100, description="Hàm (7408430746836208901) intensity (0-100)")
    cheekbone: Optional[float] = Field(default=None, ge=0, le=100, description="Xương gò má (7408430163215666438) intensity (0-100)")
    shorten: Optional[float] = Field(default=None, ge=0, le=100, description="Rút ngắn (7406275083292970245) intensity (0-100)")
    contour_smooth: Optional[float] = Field(default=None, ge=0, le=100, description="Biểu cảm gương mặt (7406275869406252293) intensity (0-100)")
    lower: Optional[float] = Field(default=None, ge=0, le=100, description="Phần dưới (7406275727684848902) intensity (0-100)")
    middle: Optional[float] = Field(default=None, ge=0, le=100, description="Phần giữa (7406275891141086470) intensity (0-100)")
    upper: Optional[float] = Field(default=None, ge=0, le=100, description="Phần trên (7406276519720422661) intensity (0-100)")
    hairline: Optional[float] = Field(default=None, ge=0, le=100, description="Chân tóc (7406275486378134789) intensity (0-100)")
    width: Optional[float] = Field(default=None, ge=0, le=100, description="Chiều rộng (7406276078773308678) intensity (0-100)")
    chin_length: Optional[float] = Field(default=None, ge=0, le=100, description="Cằm (7408393763250277638) intensity (0-100)")


class BeautyMakeupGroup(BaseModel):
    """CapCut International Retouch -> One-Click Makeup ('Trang điểm') parameters."""

    model_config = ConfigDict(extra="forbid")

    look: str = Field(default="", description="CapCut one_click_beauty preset name (e.g. 'Tự nhiên', 'Tỏa sáng Hollywood', 'Soda blue')")
    intensity: float = Field(default=80, ge=0, le=100, description="Makeup look intensity (0-100)")
    face_id: str = Field(
        default=ALL_FACES,
        description='Target face index: "-1" applies to all faces, or "0" / "1" / "2" for specific detected faces.',
    )

    @field_validator("face_id")
    @classmethod
    def _validate_face_id(cls, value: str) -> str:
        normalized = str(value).strip()
        if normalized != ALL_FACES and not normalized.isdigit():
            raise ValueError(f"face_id must be {ALL_FACES} (all faces) or a non-negative face index, got {value!r}")
        return normalized


class BeautyBodyGroup(BaseModel):
    """CapCut International Retouch -> Body ('Cơ thể') parameters."""

    model_config = ConfigDict(extra="forbid")

    small_head: Optional[float] = Field(default=None, ge=0, le=100, description="Đầu (7408393562729106693) intensity (0-100)")
    swan_neck: Optional[float] = Field(default=None, ge=0, le=100, description="Cổ (7406275895620553989) intensity (0-100)")
    slim_arm: Optional[float] = Field(default=None, ge=0, le=100, description="Cánh tay (7406276220679130374) intensity (0-100)")
    straight_shoulder: Optional[float] = Field(default=None, ge=0, le=100, description="Vai thẳng (7406276610023886085) intensity (0-100)")
    slim_body: Optional[float] = Field(default=None, ge=0, le=100, description="Cơ thể (7408429771991813381) intensity (0-100)")
    slim_waist: Optional[float] = Field(default=None, ge=0, le=100, description="Eo (7408430556461141254) intensity (0-100)")
    long_leg: Optional[float] = Field(default=None, ge=0, le=100, description="Chân dài (7408393552394210565) intensity (0-100)")
    plump_breast: Optional[float] = Field(default=None, ge=0, le=100, description="Ngực (7406275195347946757) intensity (0-100)")
    slim_hip: Optional[float] = Field(default=None, ge=0, le=100, description="Hông (7406275636425231621) intensity (0-100)")
    smooth: Optional[float] = Field(default=None, ge=0, le=100, description="Body Làm mịn (7408393724490960133) intensity (0-100)")
    whitening: Optional[float] = Field(default=None, ge=0, le=100, description="Body Tăng độ sáng (7408430463921949958) intensity (0-100)")
    wide_shoulder: Optional[float] = Field(default=None, ge=0, le=100, description="Vai rộng (7406276079112981766) intensity (0-100)")


class AddBeautyRequest(BaseModel):
    """CapCut International Retouch (Skin / Face Shape / Makeup / Body) request."""

    draft_url: str = Field(default="", description="Draft URL")
    segment_ids: List[str] = Field(default=[], description="Target video segment IDs")
    skin: Optional[BeautySkinGroup] = Field(default=None, description="CapCut Làn da (Skin) parameters")
    shape: Optional[BeautyShapeGroup] = Field(default=None, description="CapCut Khuôn mặt (Face shape) parameters")
    makeup: Optional[BeautyMakeupGroup] = Field(default=None, description="CapCut Trang điểm (One-click makeup) parameters")
    body: Optional[BeautyBodyGroup] = Field(default=None, description="CapCut Cơ thể (Body) parameters")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "draft_url": "http://127.0.0.1:30000/openapi/capcut-mate/v1/get_draft?draft_id=2026xxxx",
                "segment_ids": ["segment-id-1"],
                "skin": {
                    "smooth": 45,
                    "whitening": 30,
                    "acne_removal": 25,
                    "wrinkle_removal": 20,
                    "skin_tone": "Màu da",
                    "temperature": 11,
                    "intensity": 60,
                },
                "shape": {"small_face": 19, "slim": 33},
                "makeup": {"look": "Tự nhiên", "intensity": 80},
                "body": {"small_head": 33, "slim_waist": 60, "smooth": 19, "whitening": 26},
            }
        }
    )


class AddBeautyResponse(BaseModel):
    """CapCut International add_beauty response."""

    draft_url: str = Field(default="", description="Draft URL")
    affected_segments: List[str] = Field(default=[], description="Updated video segment IDs")
    figure_ids: List[str] = Field(default=[], description="Applied figure material IDs (including makeup-root)")
