from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator
from .subtitle_models import SubtitlePlan


class StyleId(StrEnum):
    channel_a_vanitosa = "channel_a_vanitosa"
    channel_a_tiso_montserrat = "channel_a_tiso_montserrat"
    channel_b_little_things = "channel_b_little_things"
    channel_c_tiso_linotte = "channel_c_tiso_linotte"


class FontFamily(StrEnum):
    montserrat = "montserrat"
    linotte = "linotte"
    other = "other"


class StyleLabel(BaseModel):
    style_id: StyleId
    public_channel: Literal["A", "B", "C"]
    confidence: float = Field(ge=0, le=1)
    evidence: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class DraftSummary(BaseModel):
    draft_path: str
    duration_us: int
    track_counts: dict[str, int] = Field(default_factory=dict)
    segment_counts: dict[str, int] = Field(default_factory=dict)
    music: list[str] = Field(default_factory=list)
    font_counts: dict[str, int] = Field(default_factory=dict)
    sfx_count: int = 0
    text_animation_count: int = 0
    video_animation_count: int = 0
    transition_count: int = 0
    video_effect_count: int = 0
    audio_effect_count: int = 0
    active_color_adjustment_count: int = 0
    detected_style: StyleLabel | None = None


class TextStyleAction(BaseModel):
    segment_id: str
    material_id: str
    font_family: FontFamily
    template_key: str
    position_x: float = 0
    position_y: float = 0
    scale_x: float = Field(default=1, gt=0)
    scale_y: float = Field(default=1, gt=0)


class TextHighlightRange(BaseModel):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    color: str = "#ffec17"


class TextRewriteAction(BaseModel):
    segment_id: str
    material_id: str
    text: str = Field(min_length=1)
    highlights: list[TextHighlightRange] = Field(default_factory=list)


class TextAnimationAction(BaseModel):
    segment_id: str
    animation_key: str
    phase: Literal["in", "loop", "out"]
    duration_us: int = Field(gt=0)


class SfxAction(BaseModel):
    start_us: int = Field(ge=0)
    duration_us: int = Field(gt=0)
    source_offset_us: int = Field(default=0, ge=0)
    template_key: str
    category: str
    volume: float = Field(ge=0, le=2)
    reason: str
    text_segment_id: str | None = None


class ColorAction(BaseModel):
    segment_id: str
    template_keys: list[str] = Field(default_factory=list)


class MusicAction(BaseModel):
    template_key: str
    start_us: int = Field(default=0, ge=0)
    volume: float = Field(default=0.2, ge=0, le=2)
    replace_existing: bool = False


class AudioEffectAction(BaseModel):
    segment_id: str
    template_key: str


class EditPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_version: int = 1
    blueprint_id: str = ""
    structure_mode: Literal["legacy", "deterministic_blueprint"] = "legacy"
    source_draft_path: str
    source_fingerprint: str = ""
    blueprint_fingerprint: str = ""
    style_id: StyleId
    instruction: str = ""
    model_fingerprint: str
    text_rewrites: list[TextRewriteAction] = Field(default_factory=list)
    text_styles: list[TextStyleAction] = Field(default_factory=list)
    text_animations: list[TextAnimationAction] = Field(default_factory=list)
    sfx: list[SfxAction] = Field(default_factory=list)
    remove_existing_sfx: bool = False
    colors: list[ColorAction] = Field(default_factory=list)
    music: MusicAction | None = None
    audio_effects: list[AudioEffectAction] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    configuration: dict[str, Any] | None = None
    subtitle_plan: SubtitlePlan | None = None


class DatasetBuildRequest(BaseModel):
    draft_root: str | None = None
    output_path: str | None = None


class DatasetBuildResponse(BaseModel):
    output_path: str
    parsed_drafts: int
    labeled_drafts: int
    skipped_drafts: int
    style_counts: dict[str, int]
    warnings: list[str] = Field(default_factory=list)


class TrainRequest(BaseModel):
    draft_root: str | None = None
    dataset_path: str | None = None
    model_path: str | None = None
    rebuild_dataset: bool = True


class TrainResponse(BaseModel):
    model_path: str
    model_fingerprint: str
    trained_drafts: int
    style_counts: dict[str, int]
    warnings: list[str] = Field(default_factory=list)
    sfx_catalog_assets: int = 0
    custom_sfx_assets: int = 0


class CapCutSfxCatalogScanRequest(BaseModel):
    cache_root: str | None = None
    dataset_path: str | None = None
    output_path: str | None = None


class CapCutSfxCatalogScanResponse(BaseModel):
    output_path: str
    discovered_assets: int
    local_assets: int
    category_counts: dict[str, int] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class CustomSfxLibraryScanRequest(BaseModel):
    library_root: str | None = None
    output_path: str | None = None


class CustomSfxLibraryScanResponse(BaseModel):
    output_path: str
    library_root: str
    local_assets: int
    category_counts: dict[str, int] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class AnalyzeDraftRequest(BaseModel):
    draft_path: str


class PlanRequest(BaseModel):
    draft_path: str
    style_id: StyleId | None = None
    instruction: str = ""
    configuration: dict[str, Any] | None = None


class ApplyPlanRequest(BaseModel):
    plan: EditPlan
    output_path: str | None = None


class ApplyPlanResponse(BaseModel):
    source_draft_path: str
    output_draft_path: str
    applied: dict[str, int]
    warnings: list[str] = Field(default_factory=list)


class AgentEditRequest(BaseModel):
    draft_path: str
    style_id: StyleId | None = None
    instruction: str = ""
    output_path: str | None = None
    dry_run: bool = False


class AgentEditResponse(BaseModel):
    analysis: DraftSummary
    plan: EditPlan
    application: ApplyPlanResponse | None = None


class TextSfxDecision(BaseModel):
    text_segment_id: str
    text: str
    text_start_us: int = Field(ge=0)
    sfx_start_us: int = Field(ge=0)
    sfx_index: int = Field(default=0, ge=0)
    sfx_count: int = Field(default=1, ge=1, le=3)
    category: str
    template_key: str
    animation_key: str | None = None
    animation_phase: Literal["in", "loop", "out"] | None = None
    confidence: float = Field(ge=0, le=1)
    starts_new_sentence: bool = False
    sentence_confidence: float = Field(default=0, ge=0, le=1)
    is_funny: bool = False
    repeat_phrase: str | None = None
    repeat_count: int = Field(default=0, ge=0)
    matched_terms: list[str] = Field(default_factory=list)
    reason: str


class TextContextDecision(BaseModel):
    text_segment_id: str
    text: str
    starts_new_sentence: bool
    sentence_confidence: float = Field(ge=0, le=1)
    is_funny: bool = False
    story_role: str = ""
    deliberate_repetition: bool = False
    repeat_phrase: str | None = None
    repeat_count: int = Field(default=0, ge=0)
    planned_sfx_count: int = Field(default=0, ge=0, le=3)
    highlight_phrases: list[str] = Field(default_factory=list)
    effect_intensity: float = Field(default=0, ge=0, le=1)
    reason: str = ""


class AgentTextDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    segment_id: str = Field(min_length=1)
    use_sfx: StrictBool
    category: str | None = None
    sfx_count: int = Field(default=0, ge=0, le=3)
    sfx_sequence: list[str] = Field(default_factory=list, max_length=3)
    sfx_template_keys: list[str] = Field(default_factory=list, max_length=3)
    confidence: float = Field(ge=0, le=1)
    starts_new_sentence: StrictBool
    sentence_confidence: float = Field(default=1, ge=0, le=1)
    highlight_phrases: list[str] = Field(default_factory=list, max_length=10)
    is_funny: StrictBool = False
    story_role: str = ""
    deliberate_repetition: StrictBool = False
    effect_intensity: float = Field(default=0, ge=0, le=1)
    text_animation_keys: list[str] = Field(default_factory=list, max_length=1)
    reason: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_sfx(self) -> AgentTextDecision:
        if self.use_sfx and (not self.category or self.sfx_count == 0):
            raise ValueError("use_sfx=true cần category và sfx_count từ 1 đến 3")
        if not self.use_sfx and (self.sfx_count or self.sfx_sequence or self.sfx_template_keys or self.category):
            raise ValueError("use_sfx=false cần category=null, sfx_count=0, sfx_sequence=[]")
        if self.sfx_sequence and len(self.sfx_sequence) != self.sfx_count:
            raise ValueError("sfx_sequence phải có đúng sfx_count phần tử")
        if self.sfx_template_keys and len(self.sfx_template_keys) != self.sfx_count:
            raise ValueError("sfx_template_keys phải có đúng sfx_count phần tử")
        return self


class AgentDecisionBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    source_draft_path: str
    source_fingerprint: str = Field(min_length=64, max_length=64)
    model_fingerprint: str
    blueprint_fingerprint: str = Field(min_length=64, max_length=64)
    style_id: StyleId
    instruction: str = ""
    decisions: list[AgentTextDecision]
    configuration_fingerprint: str = ""
    music_template_key: str = ""
    music_reason: str = ""


class AgentContext(BaseModel):
    schema_version: Literal[1] = 1
    source_draft_path: str
    source_fingerprint: str
    model_fingerprint: str
    blueprint_fingerprint: str
    style_id: StyleId
    instruction: str
    duration_us: int
    texts: list[dict[str, Any]]
    available_sfx_categories: dict[str, str]
    sfx_candidates: list[dict[str, Any]] = Field(default_factory=list)
    material_catalog: dict[str, Any] = Field(default_factory=dict)
    style_rules: dict[str, Any]
    rules: list[str]
    decision_schema: dict[str, Any]
    configuration_fingerprint: str = ""
    effective_configuration: dict[str, Any] = Field(default_factory=dict)
    music_candidates: list[dict[str, Any]] = Field(default_factory=list)
    existing_audio: list[dict[str, Any]] = Field(default_factory=list)
    text_animation_candidates: list[dict[str, Any]] = Field(default_factory=list)
    experience_library: list[dict[str, Any]] = Field(default_factory=list)


class TextSfxAgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_path: str
    style_id: StyleId | None = None
    instruction: str = ""
    minimum_confidence: float = Field(default=0.05, ge=0, le=1)
    maximum_sfx: int | None = Field(default=None, ge=0, le=500)
    apply: bool = False
    output_path: str | None = None
    execution_mode: Literal["agent", "local"] = "agent"
    agent_decisions: AgentDecisionBundle | None = None
    configuration: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_execution_mode(self) -> TextSfxAgentRequest:
        if self.execution_mode == "agent" and self.agent_decisions is None:
            raise ValueError("Chế độ agent cần file quyết định ChatGPT/Codex. Dùng execution_mode=local để chọn luật local.")
        if self.execution_mode == "local" and self.agent_decisions is not None:
            raise ValueError("Quyết định ChatGPT/Codex phải chạy với execution_mode=agent")
        if self.configuration is not None and self.execution_mode != "agent":
            raise ValueError("Cấu hình lần dựng mới cần quyết định ChatGPT qua tác vụ agent")
        return self


class TextSfxAgentResponse(BaseModel):
    analysis: DraftSummary
    decisions: list[TextSfxDecision] = Field(default_factory=list)
    context_decisions: list[TextContextDecision] = Field(default_factory=list)
    plan: EditPlan
    application: ApplyPlanResponse | None = None


class ModelStatus(BaseModel):
    ready: bool
    model_path: str
    model_fingerprint: str | None = None
    trained_drafts: int = 0
    style_counts: dict[str, int] = Field(default_factory=dict)
    created_at: str | None = None
    sfx_catalog_assets: int = 0
    custom_sfx_assets: int = 0
    warnings: list[str] = Field(default_factory=list)


JsonObject = dict[str, Any]


def resolve_path(value: str | None, default: Path) -> Path:
    return Path(value).expanduser().resolve() if value else default.resolve()
