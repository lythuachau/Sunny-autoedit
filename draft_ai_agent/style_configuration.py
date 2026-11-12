from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .schemas import StyleId
from .utils import json_fingerprint
from .subtitle_models import SubtitleSettings


class SettingsModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Typography(SettingsModel):
    mode: Literal["preserve", "custom"] = "preserve"
    font_name: str = ""
    font_path: str = ""
    size: float = Field(default=12, gt=0, le=300)
    color: str = Field(default="#ffffff", pattern=r"^#[0-9a-fA-F]{6}$")
    border_color: str = Field(default="#000000", pattern=r"^#[0-9a-fA-F]{6}$")
    border_width: float = Field(default=0.05, ge=0, le=1)
    shadow_alpha: float = Field(default=0.9, ge=0, le=1)
    shadow_blur: float = Field(default=0, ge=0, le=100)
    shadow_distance: float = Field(default=5, ge=0, le=100)
    x: float = Field(default=0, ge=-1, le=1)
    y: float = Field(default=-0.56, ge=-1, le=1)
    alignment: int = Field(default=1, ge=0, le=2)
    letter_spacing: float = Field(default=0, ge=-100, le=100)
    line_spacing: float = Field(default=0, ge=-100, le=100)

    @model_validator(mode="after")
    def require_font(self):
        if self.mode == "custom" and (not self.font_name.strip() or not self.font_path.strip()):
            raise ValueError("Typography custom cần tên font/biến thể và đường dẫn font chính xác")
        return self


class TextRules(SettingsModel):
    capitalization: Literal["preserve", "sentence"] = "sentence"
    highlight: Literal["preserve", "semantic", "off"] = "semantic"
    highlight_color: str = Field(default="#ffec17", pattern=r"^#[0-9a-fA-F]{6}$")
    highlight_targets: list[str] = Field(default_factory=lambda: ["cụm có nghĩa", "sản phẩm", "lợi ích", "con số"])
    repeat_highlight: bool = True
    max_highlight_fraction: float = Field(default=0.65, ge=0, le=1)


class TextMotion(SettingsModel):
    mode: Literal["preserve", "replace", "off"] = "replace"
    phases: list[Literal["in", "out", "loop"]] = Field(default_factory=lambda: ["in"])
    allowed_names: list[str] = Field(default_factory=list)
    duration_ms: int = Field(default=400, ge=50, le=5000)
    intensity: float = Field(default=0.5, ge=0, le=1)
    pair_popup_sfx: bool = True


class SoundSettings(SettingsModel):
    enabled: bool = True
    categories: list[str] = Field(default_factory=list)
    maximum_per_minute: int = Field(default=20, ge=0, le=120)
    minimum_gap_ms: int = Field(default=1200, ge=0, le=60000)
    maximum_same_asset: int = Field(default=3, ge=1, le=100)
    volume: float = Field(default=0.2, ge=0, le=2)
    align_audible_onset: bool = True
    replace_existing: bool = False


class VisualSettings(SettingsModel):
    enabled: bool = False
    themes: list[str] = Field(default_factory=list)
    emotions: list[str] = Field(default_factory=list)
    allowed_names: list[str] = Field(default_factory=list)
    maximum_per_minute: int = Field(default=8, ge=0, le=120)
    intensity: float = Field(default=0.4, ge=0, le=1)
    duration_ms: int = Field(default=1000, ge=50, le=60000)
    scale: float = Field(default=0.3, gt=0, le=3)
    x: float = Field(default=0.65, ge=-1, le=1)
    y: float = Field(default=0.3, ge=-1, le=1)
    avoid_subject: bool = True
    target: str = "context_selected"
    mask: str = "none"


class VoiceSettings(SettingsModel):
    mode: Literal["preserve", "user_chain"] = "preserve"
    inner_effects: list[str] = Field(default_factory=list)
    group_speech: bool = False
    outer_effects: list[str] = Field(default_factory=list)


class MusicSettings(SettingsModel):
    mode: Literal["auto", "specified", "preserve", "off"] = "auto"
    selection: str = ""
    mood: str = "phù hợp câu chuyện, không lấn lời thoại"
    volume: float = Field(default=0.09, ge=0, le=2)
    replace_segment_ids: list[str] = Field(default_factory=list)
    fade_in_ms: int = Field(default=0, ge=0, le=30000)
    fade_out_ms: int = Field(default=0, ge=0, le=30000)

    @model_validator(mode="after")
    def require_selection(self):
        if self.mode == "specified" and not self.selection.strip():
            raise ValueError("Nhạc chỉ định cần tên/mã bài cụ thể")
        return self


class ClipConfiguration(SettingsModel):
    schema_version: Literal[1] = 1
    subtitles: SubtitleSettings = Field(default_factory=SubtitleSettings)
    typography: Typography = Field(default_factory=Typography)
    text: TextRules = Field(default_factory=TextRules)
    text_fx: TextMotion = Field(default_factory=TextMotion)
    sfx: SoundSettings = Field(default_factory=SoundSettings)
    stickers: VisualSettings = Field(default_factory=VisualSettings)
    video_effects: VisualSettings = Field(default_factory=VisualSettings)
    transitions: VisualSettings = Field(default_factory=VisualSettings)
    voice: VoiceSettings = Field(default_factory=VoiceSettings)
    music: MusicSettings = Field(default_factory=MusicSettings)
    preserve_video: Literal[True] = True
    preserve_text_content_timing: Literal[True] = True
    preserve_color: Literal[True] = True
    direction: str = Field(default="", max_length=16000)


class ConfigureRequest(SettingsModel):
    configuration: ClipConfiguration
    expected_revision: int = Field(ge=0)


class ConfirmationRequest(SettingsModel):
    fingerprint: str = Field(min_length=64, max_length=64)


class SaveProfileRequest(SettingsModel):
    configuration: ClipConfiguration
    expected_revision: int = Field(ge=0)
    explicit_save: Literal[True]


class ProfileStore:
    def __init__(self, root: Path):
        self.path = root / "channel_profiles.sqlite3"

    @contextmanager
    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.path, timeout=10)
        con.execute("CREATE TABLE IF NOT EXISTS profiles (style TEXT, revision INTEGER, data TEXT, PRIMARY KEY(style, revision))")
        try:
            with con:
                yield con
        finally:
            con.close()

    def get(self, style: StyleId) -> dict:
        with self._connect() as con:
            row = con.execute("SELECT revision,data FROM profiles WHERE style=? ORDER BY revision DESC LIMIT 1", (style.value,)).fetchone()
        configuration = ClipConfiguration().model_dump(mode="json") if row is None else json.loads(row[1])
        return {"style_id": style.value, "revision": row[0] if row else 0, "configuration": configuration,
                "fingerprint": json_fingerprint(configuration), "status": "saved_by_user" if row else "proposal_requires_review",
                "units": "ms; volume linear 0..2; vị trí -1..1; size/viền/bóng là đơn vị draft, không phải thang UI CapCut"}

    def save(self, style: StyleId, request: SaveProfileRequest) -> dict:
        data = request.configuration.model_dump(mode="json")
        data["subtitles"] = request.configuration.subtitles.without_source_binding().model_dump(mode="json")
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current = con.execute("SELECT MAX(revision) FROM profiles WHERE style=?", (style.value,)).fetchone()[0] or 0
            if current != request.expected_revision:
                raise ValueError("Thông số gốc đã thay đổi; đọc lại trước khi lưu")
            con.execute("INSERT INTO profiles VALUES (?,?,?)", (style.value, current + 1, json.dumps(data, ensure_ascii=False)))
        return self.get(style)

    def history(self, style: StyleId) -> list[dict]:
        with self._connect() as con:
            rows = con.execute("SELECT revision,data FROM profiles WHERE style=? ORDER BY revision", (style.value,)).fetchall()
        return [{"revision": revision, "configuration": json.loads(data)} for revision, data in rows]
