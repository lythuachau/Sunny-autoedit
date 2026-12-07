from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .settings import StudioConfiguration
from .sheets import parse_google_sheet_url

Microseconds = Annotated[int, Field(ge=0, strict=True)]
PositiveTime = Annotated[int, Field(gt=0, strict=True)]
ContentHash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class TimeRange(Model):
    start_us: Microseconds
    end_us: PositiveTime

    @model_validator(mode="after")
    def validate_order(self):
        if self.end_us <= self.start_us:
            raise ValueError("Khoảng thời gian phải có độ dài dương")
        return self

    @property
    def duration_us(self) -> int:
        return self.end_us - self.start_us


class Word(TimeRange):
    text: str = Field(min_length=1)


class Transcript(Model):
    provider: Literal["groq"] = "groq"
    model: Literal["whisper-large-v3"] = "whisper-large-v3"
    source_hash: ContentHash
    duration_us: PositiveTime
    text: str = Field(min_length=1)
    words: list[Word] = Field(min_length=1)
    timing_warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_words(self):
        if any(word.end_us > self.duration_us for word in self.words):
            raise ValueError("Mốc từ nằm ngoài audio")
        if any(b.start_us < a.start_us for a, b in zip(self.words, self.words[1:])):
            message = "Groq có word timestamp lùi; giữ nguyên thứ tự lời và mốc gốc, cần chú ý khi ghép hình"
            if message not in self.timing_warnings:
                self.timing_warnings.append(message)
        return self


class SpeechAnalysis(Model):
    provider: Literal["audiolab"] = "audiolab"
    source_hash: ContentHash
    duration_us: PositiveTime
    regions: list[TimeRange]

    @model_validator(mode="after")
    def validate_regions(self):
        if any(region.end_us > self.duration_us for region in self.regions):
            raise ValueError("Vùng nói nằm ngoài audio")
        return self


class SourceSpan(Model):
    source_start_us: Microseconds
    target_start_us: Microseconds
    duration_us: PositiveTime

    @property
    def source_end_us(self) -> int:
        return self.source_start_us + self.duration_us

    @property
    def target_end_us(self) -> int:
        return self.target_start_us + self.duration_us


class AudioEditPlan(Model):
    source_path: str = Field(min_length=1)
    source_name: str = Field(min_length=1)
    source_hash: ContentHash
    original_duration_us: PositiveTime
    target_pause_us: Literal[100000] = 100000
    spans: list[SourceSpan] = Field(min_length=1)
    removed: list[TimeRange]
    mapped_words: list[Word]
    sheet_status: Literal[
        "matched", "reviewed", "needs_review", "pilot_exception", "not_provided"
    ]
    sheet_exception: str = ""
    warnings: list[str] = Field(default_factory=list)
    boundary_adjustments: list[dict] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_mapping(self):
        if Path(self.source_path).name != self.source_name:
            raise ValueError("Tên voice-over phải giữ nguyên")
        cursor = 0
        source_end = 0
        for span in self.spans:
            if span.target_start_us != cursor or span.source_start_us < source_end:
                raise ValueError("Ánh xạ audio hở, chồng hoặc đảo thứ tự")
            if span.source_end_us > self.original_duration_us:
                raise ValueError("Đoạn audio vượt nguồn")
            cursor, source_end = span.target_end_us, span.source_end_us
        partition = sorted(
            [(s.source_start_us, s.source_end_us) for s in self.spans]
            + [(r.start_us, r.end_us) for r in self.removed]
        )
        end = 0
        for start, stop in partition:
            if start != end:
                raise ValueError("Phần giữ và phần bỏ không phủ đúng audio gốc")
            end = stop
        if end != self.original_duration_us:
            raise ValueError("Thiếu phần cuối audio gốc")
        if any(w.end_us > cursor for w in self.mapped_words):
            raise ValueError("Mốc từ sau cắt vượt timeline")
        if (
            self.sheet_status in {"pilot_exception", "not_provided"}
            and not self.sheet_exception.strip()
        ):
            raise ValueError("Ngoại lệ thiếu sheet cần phê duyệt cụ thể")
        return self

    @property
    def duration_us(self) -> int:
        return self.spans[-1].target_end_us


class JewelryRequest(Model):
    voice_dir: str = Field(min_length=1)
    broll_dir: str = Field(min_length=1)
    output_dir: str = Field(min_length=1)
    script_path: str = ""
    script_mode: Literal["legacy", "google", "none", "package"] = "legacy"
    project_root: str = ""
    production_date: str = ""
    content_ids: list[str] = Field(default_factory=list)
    source_policy: Literal["same_day", "prefer_same_day", "library"] = "same_day"
    google_sheet_url: str = ""
    configuration: StudioConfiguration | None = None
    sheet_tab: str = ""
    audio_column: str = "audio"
    script_column: str = "script"
    selected_audio: list[str] = Field(default_factory=list)
    excluded_audio: list[str] = Field(default_factory=list)
    music_path: str = ""
    music_mode: Literal["auto", "file", "none"] = "auto"
    external_audio_approved: bool = False
    pilot_without_sheet_approval: str = ""
    width: Literal[1080] = 1080
    height: Literal[1920] = 1920
    fps: Literal[30] = 30

    @model_validator(mode="after")
    def validate_request(self):
        if self.script_mode == "package":
            if (
                not self.project_root
                or not self.production_date
                or not self.content_ids
            ):
                raise ValueError(
                    "Luồng Project T cần thư mục gốc, ngày sản xuất và hồ sơ nội dung đã chọn"
                )
            date.fromisoformat(self.production_date)
            if len(set(self.content_ids)) != len(self.content_ids):
                raise ValueError("Hồ sơ nội dung bị chọn trùng")
            if self.selected_audio or self.excluded_audio or self.google_sheet_url:
                raise ValueError(
                    "Project T ghép theo content_id, không ghép theo tên audio hoặc sheet"
                )
        if self.music_mode == "file" and not self.music_path.strip():
            raise ValueError("Chế độ nhạc chỉ định cần đường dẫn file")
        if self.script_mode == "google":
            parse_google_sheet_url(self.google_sheet_url)
            if not self.audio_column.strip() or not self.script_column.strip():
                raise ValueError(
                    "Điền tên cột audio và cột kịch bản trên Google Sheets"
                )
        if self.script_mode != "legacy":
            if self.script_path or self.pilot_without_sheet_approval:
                raise ValueError(
                    "Chế độ mới không dùng file sheet local hoặc ngoại lệ pilot"
                )
            return self
        if (
            not self.script_path.strip()
            and not self.pilot_without_sheet_approval.strip()
        ):
            raise ValueError("Cần sheet kịch bản hoặc ngoại lệ cho đúng một video thử")
        if self.pilot_without_sheet_approval and len(self.selected_audio) != 1:
            raise ValueError("Ngoại lệ thiếu sheet chỉ áp dụng một audio được chọn rõ")
        return self


class MediaAsset(Model):
    path: str
    file_name: str
    sha256: ContentHash
    duration_us: PositiveTime
    width: int = 0
    height: int = 0
    display_width: int = 0
    display_height: int = 0
    rotation: int = 0
    has_audio: bool = False


class ScriptDecision(Model):
    difference_index: int = Field(ge=0)
    resolution: Literal["correct_asr", "keep_spoken"]
    reason: str = Field(min_length=1)
    observation_reference: str = Field(min_length=1)
    user_approval: str = ""


class ScriptReview(Model):
    expected_revision: int = Field(ge=0)
    transcript_hash: ContentHash
    script_hash: ContentHash
    decisions: list[ScriptDecision] = Field(min_length=1)


class Shot(Model):
    asset: MediaAsset
    source_start_us: Microseconds
    target_start_us: Microseconds
    duration_us: PositiveTime
    product_id: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    transition_name: str = ""
    transition_duration_us: Microseconds = 0
    source_evidence: dict | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def validate_source(self):
        if self.source_start_us + self.duration_us > self.asset.duration_us:
            raise ValueError("B-roll vượt thời lượng nguồn")
        if bool(self.transition_name) != bool(self.transition_duration_us):
            raise ValueError("Chuyển cảnh cần cả tên và thời lượng")
        return self


class MixSettings(Model):
    voice_gain_db: float = Field(ge=-60, le=20)
    music_gain_db: float = Field(ge=-60, le=20)
    reference: str = Field(min_length=1)


class JewelryPlan(Model):
    job_id: str = Field(min_length=1)
    batch_id: str = Field(min_length=1)
    repo_root: str = Field(min_length=1)
    audio: AudioEditPlan
    caption_script: str = ""
    caption_products: list[str] | None = Field(
        default=None, max_length=500, exclude_if=lambda v: v is None
    )
    caption_timing_source: Literal[
        "recognized_words", "estimated_script", "unknown"
    ] = "unknown"
    shots: list[Shot] = Field(min_length=1)
    music_path: str = ""
    music_mode: Literal["auto", "file", "none"] = "auto"
    music_trend_verified: bool = False
    music_hash: ContentHash | None = None
    music_rationale: str = ""
    mix: MixSettings | None = None
    configuration_fingerprint: str = ""
    source_scope_fingerprint: str = ""
    product_scope: dict | None = Field(default=None, exclude_if=lambda v: v is None)
    revision: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def validate_timeline(self):
        cursor = 0
        for index, shot in enumerate(self.shots):
            if shot.target_start_us != cursor:
                raise ValueError("B-roll phải liền nhau trên một track chính")
            cursor += shot.duration_us
            if index < len(self.shots) - 1 and not shot.transition_name:
                raise ValueError("Thiếu chuyển cảnh ở mối nối")
            if index == len(self.shots) - 1 and shot.transition_name:
                raise ValueError("Không đặt chuyển cảnh ở cuối video")
        if abs(cursor - self.audio.duration_us) > 33334:
            raise ValueError("Thời lượng B-roll lệch voice-over quá một frame")
        if self.music_mode != "none" and (not self.music_path or not self.music_hash):
            raise ValueError("Chưa chọn và xác minh xong file nhạc nền")
        return self


class PCReview(Model):
    draft_fingerprint: ContentHash
    selected_video_count: int = Field(gt=0)
    opened_on_pc: bool
    media_linked: bool
    timeline_editable: bool
    full_preview_checked: bool
    voice_picture_checked: bool
    mix_checked: bool
    all_video_multiselected: bool
    skin_panel_scrolled: bool
    skin_values: dict[str, float]
    basic_values: dict[str, float]
    red_hsl_values: dict[str, float]
    additional_values: dict[str, float] = Field(default_factory=dict)
    configuration_fingerprint: str = ""
    observation_references: list[str] = Field(min_length=1)
    exceptions: dict[str, str] = Field(default_factory=dict)


class JewelryJob(Model):
    job_id: str
    batch_id: str
    source_path: str
    content_id: str = ""
    state: Literal[
        "created",
        "needs_script",
        "audio_running",
        "audio_ready",
        "needs_review",
        "needs_sources",
        "planning",
        "plan_ready",
        "building",
        "pc_review",
        "ready_wait_export",
        "export_requested",
        "exported",
        "excluded",
        "failed",
    ] = "created"
    revision: int = 0
    script_text: str = ""
    audio_plan_path: str = ""
    plan_path: str = ""
    project_path: str = ""
    working_project_path: str = ""
    message: str = ""
    verification: dict = Field(default_factory=dict)
