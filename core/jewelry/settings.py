from __future__ import annotations

import hashlib
import json
import unicodedata
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from draft_ai_agent.job_store import JobStore

from .automation import AutomationSettings

GROUP_LABELS = {
    "skin": "Làn da",
    "shape": "Khuôn mặt",
    "makeup": "Trang điểm (Looks)",
    "body": "Cơ thể",
    "basic": "Màu cơ bản",
    "hsl": "HSL",
}
MAPPED_BEAUTY_PARAMETERS = {
    "skin": {
        "smooth",
        "whitening",
        "blemish",
        "remove",
        "wrinkle",
        "acne_removal",
        "wrinkle_removal",
        "face_lift",
        "even",
        "plump",
        "dewrinkle",
        "bright_eye",
        "dark_circle",
        "white_teeth",
    },
    "shape": {
        "small_face",
        "slim",
        "v_shape",
        "jaw",
        "cheekbone",
        "shorten",
        "contour_smooth",
        "lower",
        "middle",
        "upper",
        "hairline",
        "width",
        "chin_length",
    },
    "body": {
        "small_head",
        "swan_neck",
        "slim_arm",
        "straight_shoulder",
        "slim_body",
        "slim_waist",
        "long_leg",
        "plump_breast",
        "slim_hip",
        "smooth",
        "whitening",
        "wide_shoulder",
    },
}
CHANNELS = {"red", "orange", "yellow", "green", "cyan", "blue", "purple", "magenta"}
DEFAULT_VALUES = (
    ("skin.smooth", "Làm mịn", 40),
    ("skin.whitening", "Làm trắng", 40),
    ("skin.blemish", "Xóa vết thâm", 40),
    ("skin.wrinkle", "Xóa nhăn", 40),
    ("skin.remove", "Xóa", 0),
    ("skin.face_lift", "Căng da mặt", 0),
    ("basic.temperature", "Nhiệt độ màu", 0),
    ("basic.tint", "Tông màu", 0),
    ("basic.saturation", "Độ bão hòa", 0),
    ("basic.exposure", "Phơi sáng", 5),
    ("basic.contrast", "Tương phản", 0),
    ("basic.highlights", "Vùng sáng", 0),
    ("basic.shadows", "Bóng", 0),
    ("basic.whites", "Vùng sáng nhất", 0),
    ("hsl.red.hue", "HSL đỏ · Tông màu", 0),
    ("hsl.red.saturation", "HSL đỏ · Độ bão hòa", 30),
    ("hsl.red.lightness", "HSL đỏ · Độ sáng", 0),
)
KNOWN_PARAMETERS = {item[0] for item in DEFAULT_VALUES}
BASIC_ALIASES = {
    "brightness": "exposure",
    "tone": "tint",
    "highlight": "highlights",
    "shadow": "shadows",
    "white": "whites",
    "black": "blacks",
}
MAPPED_BASIC_PARAMETERS = {
    "temperature",
    "tint",
    "saturation",
    "color_soften",
    "exposure",
    "contrast",
    "highlights",
    "shadows",
    "whites",
    "blacks",
    "light_sensation",
    "color_levels",
    "backlight_correction",
    "sharpen",
    "clear",
    "particle",
    "fade",
    "vignetting",
    "color_dehaze",
    "restore_detail",
    "smart_color_adjust",
    "bloom",
}


def normalized_label(value: str) -> str:
    text = unicodedata.normalize("NFKD", value.casefold().split("·")[-1])
    return " ".join(
        "".join(char for char in text if not unicodedata.combining(char))
        .replace("đ", "d")
        .split()
    )


def matching_parameter_labels(label: str) -> set[str]:
    aliases = {
        "skin.smooth": {"smooth", "smoothing", "磨皮"},
        "skin.whitening": {"whitening", "brighten", "美白"},
        "skin.blemish": {"blemish", "remove blemishes", "祛斑"},
        "skin.wrinkle": {"wrinkle", "remove wrinkles", "祛皱"},
        "skin.remove": {"remove"},
        "skin.face_lift": {"face lift"},
        "basic.temperature": {"temperature"},
        "basic.tint": {"tint"},
        "basic.saturation": {"saturation"},
        "basic.exposure": {"exposure", "曝光"},
        "basic.contrast": {"contrast", "对比度"},
        "basic.highlights": {"highlights"},
        "basic.shadows": {"shadows"},
        "basic.whites": {"whites"},
    }
    for key, title, _ in DEFAULT_VALUES:
        aliases.setdefault(key, set()).add(title)
    for key, titles in {
        "brightness": {"Độ sáng", "Brightness"},
        "color_soften": {"Làm dịu màu", "Color Soften"},
        "blacks": {"Đen", "Blacks"},
        "light_sensation": {"Cảm nhận ánh sáng", "Brilliance"},
        "color_levels": {"Mức màu", "Color Levels"},
        "backlight_correction": {"Hiệu chỉnh ngược sáng", "Backlight Correction"},
        "sharpen": {"Làm sắc nét", "Sharpen"},
        "clear": {"Độ rõ nét", "Clarity"},
        "particle": {"Hạt", "Grain", "Particle"},
        "fade": {"Phai màu", "Fade"},
        "vignetting": {"Làm mờ viền", "Vignette"},
        "color_dehaze": {"Khử sương mù", "Dehaze"},
        "restore_detail": {"Khôi phục chi tiết", "Restore Detail"},
        "smart_color_adjust": {"Chỉnh màu thông minh", "Smart Color Adjust"},
        "bloom": {"Phát sáng", "Glow", "Bloom"},
    }.items():
        aliases.setdefault(f"basic.{BASIC_ALIASES.get(key, key)}", set()).update(titles)
    for channel in CHANNELS:
        for key, titles in {
            "hue": {"Tông màu", "hue"},
            "saturation": {"Độ bão hòa", "saturation"},
            "lightness": {"Độ sáng", "lightness"},
        }.items():
            aliases.setdefault(f"hsl.{channel}.{key}", set()).update(titles)
    normalized = normalized_label(label)
    return {
        key
        for key, titles in aliases.items()
        if normalized in {normalized_label(title) for title in titles}
    }


class SettingsModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ParameterTarget(SettingsModel):
    key: str = Field(
        pattern=r"^(?:skin|shape|body|basic)\.[a-z][a-z0-9_]{0,63}$|^makeup\.[^\r\n.]{1,80}$|^hsl\.[a-z]+\.(?:hue|saturation|lightness)$"
    )
    label: str = Field(min_length=1, max_length=160)
    value: float = Field(strict=True, ge=-100000, le=100000)
    panel: str = Field(min_length=1, max_length=240)
    channel: str = ""
    minimum: float | None = None
    maximum: float | None = None
    step: float = Field(default=1, gt=0)
    control_reference: str = ""
    capcut_version: str = ""
    image_hash: str = ""
    import_id: str = ""
    observation_reference: str = ""

    @model_validator(mode="after")
    def validate_target(self):
        parts = self.key.split(".")
        if parts[0] == "hsl":
            if parts[1] not in CHANNELS or self.channel != parts[1]:
                raise ValueError("Kênh HSL chưa khớp định danh thông số")
        elif self.channel:
            raise ValueError("Chỉ thông số HSL có kênh màu")
        if (
            self.minimum is not None
            and self.maximum is not None
            and self.minimum > self.maximum
        ):
            raise ValueError("Giới hạn thông số bị đảo")
        if (
            self.minimum is not None
            and self.value < self.minimum
            or self.maximum is not None
            and self.value > self.maximum
        ):
            raise ValueError(f"{self.label}: giá trị ngoài giới hạn đã xác minh")
        mapped = (
            parts[0] == "hsl"
            or (
                parts[0] == "basic"
                and BASIC_ALIASES.get(parts[1], parts[1]) in MAPPED_BASIC_PARAMETERS
            )
            or (
                parts[0] in MAPPED_BEAUTY_PARAMETERS
                and parts[1] in MAPPED_BEAUTY_PARAMETERS[parts[0]]
            )
            or parts[0] == "makeup"
        )
        if (
            self.key not in KNOWN_PARAMETERS
            and not mapped
            and not (self.control_reference.strip() and self.capcut_version.strip())
        ):
            raise ValueError(
                "Thông số mới cần bằng chứng kiểm tra điều khiển và phiên bản CapCut"
            )
        return self

    def with_manual_value(self, value: float) -> ParameterTarget:
        changes = {"value": value}
        if value != self.value:
            changes.update(import_id="", image_hash="", observation_reference="")
        return ParameterTarget.model_validate(self.model_dump() | changes)


def default_targets() -> list[ParameterTarget]:
    result = []
    for key, label, value in DEFAULT_VALUES:
        group = key.split(".")[0]
        result.append(
            ParameterTarget(
                key=key,
                label=label,
                value=value,
                panel={
                    "skin": "Video → Làm mịn → Làn da",
                    "basic": "Điều chỉnh → Cơ bản",
                    "hsl": "Điều chỉnh → HSL",
                }[group],
                channel=key.split(".")[1] if group == "hsl" else "",
            )
        )
    return result


class MixReference(SettingsModel):
    voice_gain_db: float = Field(default=8.67051951048, ge=-60, le=20)
    music_gain_db: float = Field(default=-7.28323725275, ge=-60, le=20)
    reference: str = "Mức người dùng đã chỉnh; cân lại theo nguồn, không áp cứng"


class StudioConfiguration(SettingsModel):
    schema_version: Literal[1] = 1
    version: int = Field(default=0, ge=0)
    targets: list[ParameterTarget] = Field(
        default_factory=default_targets, min_length=1, max_length=240
    )
    mix_reference: MixReference = Field(default_factory=MixReference)
    automation: AutomationSettings | None = None

    @model_validator(mode="after")
    def validate_targets(self):
        keys = [item.key for item in self.targets]
        if len(keys) != len(set(keys)):
            raise ValueError("Preset có thông số trùng định danh")
        if not KNOWN_PARAMETERS.issubset(keys):
            raise ValueError("Preset cần giữ đủ các thông số cơ bản đã duyệt")
        canonical = [
            f"basic.{BASIC_ALIASES.get(key[6:], key[6:])}"
            if key.startswith("basic.")
            else key
            for key in keys
        ]
        if len(canonical) != len(set(canonical)):
            raise ValueError("Preset có hai tên khác nhau trỏ vào cùng thông số")
        return self

    def fingerprint(self) -> str:
        excluded = {"automation": True}
        if self.automation is not None:
            auto_excluded = {
                name: True
                for name in ("creative", "presentation")
                if getattr(self.automation, name) is None
            }
            if self.automation.creative is not None:
                creative_excluded = {}
                if self.automation.creative.effects.parameter_overrides is None:
                    creative_excluded["effects"] = {"parameter_overrides"}
                if self.automation.creative.effects.parameter_schema_bindings is None:
                    creative_excluded.setdefault("effects", set()).add(
                        "parameter_schema_bindings"
                    )
                if self.automation.creative.framing.mode is None:
                    creative_excluded["framing"] = {"mode"}
                if self.automation.creative.color_filter.scope is None:
                    creative_excluded["color_filter"] = {"scope"}
                if self.automation.creative.animations is None:
                    creative_excluded["animations"] = True
                auto_excluded["creative"] = creative_excluded
            if self.automation.presentation is not None:
                auto_excluded["presentation"] = {
                    name: {
                        "appearance": {
                            field
                            for field in ("background", "highlight", "animations")
                            if getattr(
                                getattr(self.automation.presentation, name).appearance,
                                field,
                            )
                            is None
                        }
                    }
                    for name in ("title", "captions")
                }
                if self.automation.presentation.stickers is None:
                    auto_excluded["presentation"]["stickers"] = True
            excluded = {"automation": auto_excluded}
        return hashlib.sha256(
            self.model_dump_json(exclude=excluded).encode()
        ).hexdigest()


class ConfigurationStore:
    def __init__(self, root: Path):
        self.base = JobStore(root.resolve())
        with self.base.connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS jewelry_configuration (id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL, data TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS jewelry_presets (name TEXT PRIMARY KEY, data TEXT NOT NULL)"
            )
            connection.commit()

    def load(self) -> StudioConfiguration:
        with self.base.connect() as connection:
            row = connection.execute(
                "SELECT data FROM jewelry_configuration WHERE id=1"
            ).fetchone()
        return (
            StudioConfiguration.model_validate_json(row[0])
            if row
            else StudioConfiguration()
        )

    def save(
        self, configuration: StudioConfiguration, *, expected_version: int
    ) -> StudioConfiguration:
        checked = StudioConfiguration.model_validate(configuration.model_dump())
        with self.base.connect() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT version FROM jewelry_configuration WHERE id=1"
            ).fetchone()
            if (row[0] if row else 0) != expected_version:
                raise ValueError("Cài đặt đã đổi ở cửa sổ khác; tải lại trước khi lưu")
            saved = checked.model_copy(
                update={"version": expected_version + 1}, deep=True
            )
            connection.execute(
                "INSERT INTO jewelry_configuration VALUES (1, ?, ?) ON CONFLICT(id) DO UPDATE SET version=excluded.version, data=excluded.data",
                (saved.version, saved.model_dump_json()),
            )
        return saved

    def list_presets(self) -> list[str]:
        with self.base.connect() as connection:
            return [
                row[0]
                for row in connection.execute(
                    "SELECT name FROM jewelry_presets ORDER BY name"
                )
            ]

    def save_preset(self, name: str, configuration: StudioConfiguration) -> None:
        name = name.strip()
        if not name or len(name) > 80:
            raise ValueError("Tên preset cần từ 1 đến 80 ký tự")
        checked = StudioConfiguration.model_validate(configuration.model_dump())
        with self.base.connect() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute(
                "SELECT 1 FROM jewelry_presets WHERE name=?", (name,)
            ).fetchone():
                raise ValueError("Tên preset đã có; đặt tên mới để giữ nguyên bản cũ")
            connection.execute(
                "INSERT INTO jewelry_presets VALUES (?, ?)",
                (name, checked.model_dump_json()),
            )

    def load_preset(self, name: str) -> StudioConfiguration:
        with self.base.connect() as connection:
            row = connection.execute(
                "SELECT data FROM jewelry_presets WHERE name=?", (name,)
            ).fetchone()
        if row is None:
            raise ValueError("Preset không còn tồn tại")
        return StudioConfiguration.model_validate_json(row[0])


def configuration_json(configuration: StudioConfiguration) -> str:
    return json.dumps(configuration.model_dump(), ensure_ascii=False, indent=2)
