"""CapCut International (app_id=359289, v9.7.1.4203) Retouch / Beauty (Figure) Metadata.

All resource_ids, third_resource_ids, intensity_keys, and Vietnamese/English titles
are extracted directly from CapCut International 9.7.1.4203 `rp.db` (`skin_management`,
`auto-beauty2`, `face_shape`, `one_click_beauty`, and `body` panels) — zero Jianying IDs.
"""

from dataclasses import dataclass
from typing import Dict, Literal, Optional, Tuple

from .makeup_looks_generated import MAKEUP_LOOK_MAP

GROUP_SKIN = "skin"
GROUP_SHAPE = "shape"
GROUP_MAKEUP = "makeup"
GROUP_BODY = "body"
BEAUTY_GROUPS: Tuple[str, ...] = (GROUP_SKIN, GROUP_SHAPE, GROUP_MAKEUP, GROUP_BODY)

SKIN_COLD_WARM_KEY = "face_adjust_skin_ColdWarm"
SKIN_INTENSITY_KEY = "face_adjust_skin_Intensity"
SKIN_COLD_WARM_DIVISOR = 99.0

MAKEUP_WHOLE_KEY = "face_adjust_whole"
ALL_FACES = "-1"

MAKEUP_EXCLUSION_GROUP: Tuple[str, ...] = (
    "face_adjust_brow",
    "face_adjust_eyeshadow",
    "face_adjust_eyeline",
    "face_adjust_eyelash",
    "face_adjust_pupil",
    "face_adjust_eyelight",
    "face_adjust_stereo",
    "face_adjust_blusher",
    "face_adjust_lip",
    "face_adjust_mask",
    "face_adjust_highlight",
)


@dataclass(frozen=True)
class BeautyMeta:
    """CapCut International Retouch / Figure slider or preset definition."""

    name: str
    draft_name: str
    group: str
    resource_id: str
    intensity_mode: Literal["value", "adjust_param", "face_adjust"]
    sub_type: str
    category_id: str
    needs_algorithm_path: bool
    supported: bool = True
    intensity_key: str = ""
    adjust_param_name: str = "0"
    face_adjust_param_name: str = ""
    cold_warm_key: str = ""
    cold_warm_divisor: float = 100.0
    face_id: str = "-1"
    exclusion_group: Tuple[str, ...] = ()
    material_type: str = "figure"
    third_resource_id: str = ""
    capcut_resource_id: str = ""


def _skin(
    name: str,
    draft_name: str,
    resource_id: str,
    intensity_key: str = "",
    *,
    mode: str = "adjust_param",
    sub_type: str = "auto_beauty",
    needs_algorithm_path: bool = True,
    category_id: str = "skin_management",
    third_resource_id: str = "",
    capcut_resource_id: str = "",
) -> BeautyMeta:
    return BeautyMeta(
        name,
        draft_name,
        GROUP_SKIN,
        resource_id,
        mode,
        sub_type,
        category_id,
        needs_algorithm_path,
        intensity_key=intensity_key,
        third_resource_id=third_resource_id,
        capcut_resource_id=capcut_resource_id or resource_id,
    )


def _shape(
    name: str,
    draft_name: str,
    resource_id: str,
    intensity_key: str,
    *,
    third_resource_id: str = "",
    supported: bool = True,
) -> BeautyMeta:
    return BeautyMeta(
        name,
        draft_name,
        GROUP_SHAPE,
        resource_id,
        "adjust_param",
        "auto_beauty",
        "face_shape",
        True,
        supported=supported,
        intensity_key=intensity_key,
        third_resource_id=third_resource_id,
        capcut_resource_id=resource_id,
    )


def _body(
    name: str,
    draft_name: str,
    resource_id: str,
    intensity_key: str = "",
    *,
    third_resource_id: str = "",
    supported: bool = True,
) -> BeautyMeta:
    return BeautyMeta(
        name,
        draft_name,
        GROUP_BODY,
        resource_id,
        "value",
        "none",
        "auto-beauty3",
        False,
        supported=supported,
        intensity_key=intensity_key,
        third_resource_id=third_resource_id,
        capcut_resource_id=resource_id,
    )


def _makeup(name: str, draft_name: str, resource_id: str, face_id: str = ALL_FACES) -> BeautyMeta:
    return BeautyMeta(
        name,
        draft_name,
        GROUP_MAKEUP,
        resource_id,
        "face_adjust",
        "exclusion_face",
        "one_click_beauty",
        True,
        face_adjust_param_name=MAKEUP_WHOLE_KEY,
        face_id=face_id,
        exclusion_group=MAKEUP_EXCLUSION_GROUP,
        capcut_resource_id=resource_id,
    )


def _skin_tone(name: str, draft_name: str, resource_id: str) -> BeautyMeta:
    return BeautyMeta(
        name,
        draft_name,
        GROUP_SKIN,
        resource_id,
        "face_adjust",
        "exclusion",
        "skin_management",
        False,
        face_adjust_param_name=SKIN_INTENSITY_KEY,
        cold_warm_key=SKIN_COLD_WARM_KEY,
        cold_warm_divisor=SKIN_COLD_WARM_DIVISOR,
        face_id="-1",
        exclusion_group=("face_adjust_skin",),
        capcut_resource_id=resource_id,
    )


_SKIN_BLEMISH = _skin(
    "acne_removal",
    "Xóa vết thâm",
    "7445181021638627841",
    mode="value",
    sub_type="auto_beauty",
    category_id="skin_management",
    needs_algorithm_path=True,
    third_resource_id="7445181021638627841",
    capcut_resource_id="7445181021638627841",
)

_SKIN_WRINKLE = _skin(
    "wrinkle_removal",
    "Xóa nhăn",
    "7502287385028218129",
    mode="value",
    sub_type="auto_beauty",
    category_id="skin_management",
    needs_algorithm_path=True,
    third_resource_id="0",
    capcut_resource_id="7502287385028218129",
)


BEAUTY_CATALOG: Dict[str, Dict[str, BeautyMeta]] = {
    GROUP_SKIN: {
        # Primary 4 CapCut International "Làn da" (skin_management) controls
        "smooth": _skin(
            "smooth",
            "Làm mịn",
            "7408393759580327174",
            mode="value",
            sub_type="auto_beauty",
            category_id="skin_management",
            needs_algorithm_path=True,
            third_resource_id="6976822940608238093",
            capcut_resource_id="7408393759580327174",
        ),
        "whitening": _skin(
            "whitening",
            "Làm trắng",
            "7408430474407791877",
            mode="value",
            sub_type="none",
            category_id="skin_management",
            needs_algorithm_path=False,
            third_resource_id="7019182177380209153",
            capcut_resource_id="7408430474407791877",
        ),
        "acne_removal": _SKIN_BLEMISH,
        "wrinkle_removal": _SKIN_WRINKLE,
        # Additional CapCut International skin_management / auto-beauty2 sliders
        "face_lift": _skin(
            "face_lift",
            "Căng da mặt",
            "7517581737665285377",
            mode="value",
            sub_type="auto_beauty",
            category_id="skin_management",
            needs_algorithm_path=True,
        ),
        "even": _skin(
            "even",
            "Làm đều màu da",
            "7408430512072609029",
            "face_adjust_yunfu",
            category_id="auto-beauty2",
            third_resource_id="7148630807379186177",
        ),
        "plump": _skin(
            "plump",
            "Đầy đặn",
            "7406275746551041286",
            "face_adjust_fuling",
            category_id="auto-beauty2",
            third_resource_id="7233251247279575553",
        ),
        "dewrinkle": _skin(
            "dewrinkle",
            "Xoá nếp nhăn khoé miệng",
            "7408430647095741702",
            "face_adjust_NasolabialFolds",
            category_id="auto-beauty2",
            third_resource_id="7130176030764962305",
        ),
        "bright_eye": _skin(
            "bright_eye",
            "Làm sáng vùng mắt",
            "7408429836730977542",
            "face_adjust_BrightEye",
            category_id="auto-beauty2",
            third_resource_id="7338010297434640897",
        ),
        "dark_circle": _skin(
            "dark_circle",
            "Xóa quầng thâm mắt",
            "7408409931176512774",
            "face_adjust_Pouch",
            category_id="auto-beauty2",
            third_resource_id="7130176030802711041",
        ),
        "white_teeth": _skin(
            "white_teeth",
            "Làm trắng răng",
            "7408409685415578885",
            category_id="auto-beauty2",
            third_resource_id="7019182285542920706",
        ),
    },
    GROUP_SHAPE: {
        "small_face": _shape("small_face", "Làm thon gọn mặt", "7406275643517848838", "face_adjust_YouTaiFace", third_resource_id="7337959619676869122"),
        "slim": _shape("slim", "Thon thả", "7408429681466297606", "face_adjust_TotalFace", third_resource_id="7130178350013747714"),
        "v_shape": _shape("v_shape", "Mặt V-line", "7406276308130483461", "face_adjust_VFace", third_resource_id="7359142697367507472"),
        "jaw": _shape("jaw", "Hàm", "7408430746836208901", "face_adjust_ZoomJawbone", third_resource_id="7130176029557019137"),
        "cheekbone": _shape("cheekbone", "Xương gò má", "7408430163215666438", "face_adjust_ZoomCheekbone", third_resource_id="7130178350017942018"),
        "shorten": _shape("shorten", "Rút ngắn", "7406275083292970245", "face_adjust_SmallFace", third_resource_id="7130178350013764097"),
        "contour_smooth": _shape("contour_smooth", "Biểu cảm gương mặt", "7406275869406252293", "face_adjust_SmallFace", third_resource_id="7338007650912702978"),
        "lower": _shape("lower", "Phần dưới", "7406275727684848902", "face_adjust_lower_atrium", third_resource_id="7134558898962305538"),
        "middle": _shape("middle", "Phần giữa", "7406275891141086470", "face_adjust_mid_atrium", third_resource_id="7134558899079746049"),
        "upper": _shape("upper", "Phần trên", "7406276519720422661", "face_adjust_upper_atrium", third_resource_id="7134558898886808066"),
        "hairline": _shape("hairline", "Chân tóc", "7406275486378134789", "face_adjust_Forehead", third_resource_id="7130178350013780481"),
        "width": _shape("width", "Chiều rộng", "7406276078773308678", "face_adjust_CutFace", third_resource_id="7359142620951482897"),
        "chin_length": _shape("chin_length", "Cằm", "7408393763250277638", "face_adjust_Chin", third_resource_id="7130178350013796866"),
    },
    GROUP_MAKEUP: {
        name: _makeup(name, name, entry["resource_id"])
        for name, entry in MAKEUP_LOOK_MAP.items()
    },
    GROUP_BODY: {
        "small_head": _body("small_head", "Đầu", "7408393562729106693", "body_adjust_SmallHead", third_resource_id="6977639776321016322"),
        "swan_neck": _body("swan_neck", "Cổ", "7406275895620553989", "body_adjust_SwanNeck", third_resource_id="7201045783955640834"),
        "slim_arm": _body("slim_arm", "Cánh tay", "7406276220679130374", "body_adjust_SlimArm", third_resource_id="7229210947078853121"),
        "straight_shoulder": _body("straight_shoulder", "Vai thẳng", "7406276610023886085", "body_adjust_OrthoShoulder", third_resource_id="7279984255038394881"),
        "slim_body": _body("slim_body", "Cơ thể", "7408429771991813381", "body_adjust_SlimBody", third_resource_id="6977639534938821121"),
        "slim_waist": _body("slim_waist", "Eo", "7408430556461141254", "body_adjust_SlimWaist", third_resource_id="6977639665473950210"),
        "long_leg": _body("long_leg", "Chân dài", "7408393552394210565", "body_adjust_StretchLeg", third_resource_id="6956089104412971534"),
        "plump_breast": _body("plump_breast", "Ngực", "7406275195347946757", "body_adjust_SlimBreast", third_resource_id="7177342554751373826"),
        "slim_hip": _body("slim_hip", "Hông", "7406275636425231621", "body_adjust_SlimHip", third_resource_id="7177342631322587650"),
        "smooth": _body("smooth", "Làm mịn", "7408393724490960133", third_resource_id="6976822940608238093"),
        "whitening": _body("whitening", "Tăng độ sáng", "7408430463921949958", third_resource_id="7019182177380209153"),
        "wide_shoulder": _body("wide_shoulder", "Vai rộng", "7406276079112981766", "body_adjust_WidenShoulderTest", third_resource_id="7238440106577629697"),
    },
}

SKIN_TONE_PRESETS: Dict[str, BeautyMeta] = {
    "Màu da": _skin_tone("Màu da", "Màu da", "7408622694922554629"),
}

SKIN_TONE_ALIASES: Dict[str, str] = {
    "Cool": "Màu da",
    "Warm": "Màu da",
    "Skin tone": "Màu da",
    "mau_da": "Màu da",
}

MAKEUP_ROOT = BeautyMeta(
    name="makeup-root",
    draft_name="makeup-root",
    group="",
    resource_id="7406275420099824901",
    intensity_mode="value",
    sub_type="auto_beauty",
    category_id="",
    needs_algorithm_path=True,
    material_type="makeup_root",
    third_resource_id="7280056145232794113",
    capcut_resource_id="7406275420099824901",
)


BEAUTY_KEY_ALIASES: Dict[str, Dict[str, str]] = {
    GROUP_SKIN: {
        "blemish": "acne_removal",
        "acne_conceal": "acne_removal",
        "wrinkle": "wrinkle_removal",
        "wrinkle_smile": "wrinkle_removal",
        "whiten": "whitening",
    },
}


def normalize_beauty_key(group: str, name: str) -> str:
    """Resolve CapCut slider alias (e.g. blemish -> acne_removal, wrinkle -> wrinkle_removal)."""
    return BEAUTY_KEY_ALIASES.get(group, {}).get(name, name)


def find_beauty_type(group: str, name: str) -> Optional[BeautyMeta]:
    """Lookup CapCut International retouch slider or one-click makeup look by group & name."""
    canonical = normalize_beauty_key(group, name)
    return BEAUTY_CATALOG.get(group, {}).get(canonical)


def find_skin_tone(name: str) -> Optional[BeautyMeta]:
    """Lookup CapCut International skin tone preset (supports 'Màu da', 'Cool', 'Warm' aliases)."""
    canonical = SKIN_TONE_ALIASES.get(name, name)
    return SKIN_TONE_PRESETS.get(canonical)


def supported_sliders(group: str) -> Dict[str, BeautyMeta]:
    """Return all supported CapCut International sliders for a group."""
    return {name: meta for name, meta in BEAUTY_CATALOG.get(group, {}).items() if meta.supported}


def build_figure_algorithm_path(placeholder_id: str, video_material_id: str) -> str:
    """Build figure_algorithm artifact path placeholder for CapCut drafts."""
    return (
        f"##_draftpath_placeholder_{placeholder_id}_##"
        f"/video/figure_algorithm/{video_material_id}"
    )
