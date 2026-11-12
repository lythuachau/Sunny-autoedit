from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any


class HeadlessExportRequest(BaseModel):
    draft_url: str = Field(..., description="CapCut draft URL or draft_id")
    output_path: Optional[str] = Field(default=None, description="Optional target MP4 output path")
    resolution: Optional[str] = Field(default="1080P", description="Resolution: 480P, 720P, 1080P, 2K, 4K")
    framerate: Optional[str] = Field(default="30fps", description="Framerate: 24fps, 25fps, 30fps, 50fps, 60fps")
    allow_approximate_effects: bool = Field(default=False, description="Explicit preview-only consent; does not execute native CapCut templates")


class HeadlessExportResponse(BaseModel):
    status: str
    engine: str
    draft_id: str
    output_path: str
    file_size_bytes: int
    width: int
    height: int
    fps: int
    duration_sec: float
    native_equivalence_verified: bool = False
    native_templates_rendered: bool = False
    approximate_effects: bool = False


class CapCutSignRequest(BaseModel):
    url: str = Field(..., description="Full CapCut API URL to sign")
    pf: str = Field(default="7", description="Platform code (7 for Windows)")
    appvr: str = Field(default="9.7.1", description="CapCut application version")
    device_time: Optional[str] = Field(default=None, description="Optional unix timestamp")
    tdid: str = Field(default="7146415629203965442", description="Device ID (did)")


class CapCutSignResponse(BaseModel):
    headers: Dict[str, str]


class CapCutSearchEffectsRequest(BaseModel):
    query: str = Field(default="", description="Search keyword")
    panel: str = Field(default="effects2", description="Panel name (effects2, transitions, filter, fonts, voice-change, sticker)")
    effect_type: Optional[int] = Field(default=None, description="Optional numeric effect_type")
    count: int = Field(default=20, description="Max results")
    offset: int = Field(default=0, description="Pagination offset")


class CapCutSearchEffectsResponse(BaseModel):
    source: str
    query: str
    panel: str
    count: int
    items: List[Dict[str, Any]]


class CapCutDownloadEffectRequest(BaseModel):
    resource_id: str = Field(..., description="CapCut resource_id / effect_id")
    effect_type: int = Field(default=7, description="CapCut numeric effect_type")
    panel: str = Field(default="effects2", description="CapCut panel")


class CapCutDownloadEffectResponse(BaseModel):
    status: str
    resource_id: str
    local_path: str
    details: Dict[str, Any]


class CapCutAsrRequest(BaseModel):
    audio_path: str = Field(..., description="Local audio or video file path")
    language: str = Field(default="vi-VN", description="BCP-47 language tag")
    fallback_text: Optional[List[str]] = Field(default=None, description="Optional subtitle lines")


class CapCutAsrResponse(BaseModel):
    source: str
    duration_sec: float
    language: str
    utterances: List[Dict[str, Any]]
    srt: Optional[str] = None


class CapCutTtsRequest(BaseModel):
    text: str = Field(..., description="Text to synthesize into speech")
    speaker_id: str = Field(default="7657806066100571399", description="CapCut TTS speaker/tone resource ID")
    output_path: Optional[str] = Field(default=None, description="Optional output WAV/MP3 path")


class CapCutTtsResponse(BaseModel):
    source: str
    text: str
    speaker_id: str
    audio_path: str
    duration_sec: float


class CapCutReSummaryResponse(BaseModel):
    summary: Dict[str, Any]


class LyraExecuteRequest(BaseModel):
    command_line: Optional[str] = Field(default=None, description="Lyra CLI command line string (e.g. '--version' or 'lint draft \"...\"')")
    args: Optional[List[str]] = Field(default=None, description="Or explicit argument array for Lyra CLI")


class LyraExecuteResponse(BaseModel):
    result: Dict[str, Any]


class ColorAdjustmentRequest(BaseModel):
    draft_url: str = Field(..., description="CapCut draft URL or draft_id")
    segment_id: Optional[str] = Field(default=None, description="Optional target video segment ID (defaults to all video segments)")
    basic: Optional[Dict[str, Optional[float]]] = Field(default=None, description="Basic color sliders (brightness, contrast, saturation, sharpen, highlight, shadow, temperature, tone, fade, vignette, particle, etc.)")
    hsl: Optional[List[Dict[str, Any]]] = Field(default=None, description="8-channel HSL adjustments [{channel: 'red'|0..7, hue: -100..100, saturation: -100..100, lightness: -100..100}]")


class DraftEditResponse(BaseModel):
    backend: str = "draft_json"
    native_engine_verified: bool = False
    pc_review_required: bool = True


class ColorAdjustmentResponse(DraftEditResponse):
    draft_url: str
    updated_segments: List[str]
    readback: List[Dict[str, Any]]


class VoiceFilterRequest(BaseModel):
    draft_url: str = Field(..., description="CapCut draft URL or draft_id")
    segment_id: str = Field(..., description="Target audio or compound video segment ID")
    preset_or_resource_id: Optional[str] = Field(default=None, description="CapCut voice filter name or resource_id (None to disable/remove)")
    intensity: float = Field(default=1.0, description="Intensity 0.0..1.0 (0 removes the filter)")
    pitch: Optional[float] = Field(default=None, description="Optional pitch slider 0.0..1.0")
    timbre: Optional[float] = Field(default=None, description="Optional timbre slider 0.0..1.0")


class VoiceFilterResponse(DraftEditResponse):
    draft_url: str
    result: Dict[str, Any]


class CompoundAudioRequest(BaseModel):
    draft_url: str = Field(..., description="CapCut draft URL or draft_id")
    action: str = Field(default="create", description="'create' to compound voice segments or 'break_apart' to unbundle a compound clip")
    segment_ids: Optional[List[str]] = Field(default=None, description="Voice audio segment IDs to compound (when action='create')")
    compound_segment_id: Optional[str] = Field(default=None, description="Compound segment ID to break apart (when action='break_apart')")
    compound_name: str = Field(default="Compound Voice Over", description="Name for the created compound clip")
    render_combination_audio: bool = Field(default=True, description="Generate FFmpeg approximation of combination_audio.aac; not CapCut-native verified")


class CompoundAudioResponse(DraftEditResponse):
    draft_url: str
    result: Dict[str, Any]


class TwoLayerVoiceRequest(BaseModel):
    draft_url: str = Field(..., description="CapCut draft URL or draft_id")
    segment_ids: List[str] = Field(..., description="Voice-over audio segment IDs")
    filter_layer1: str = Field(default="Ngọt ngào", description="Layer 1 voice filter name or resource_id")
    filter_layer2: str = Field(default="Mic trầm", description="Layer 2 voice filter name or resource_id applied onto the compound clip")
    compound_name: str = Field(default="TwoLayerVoice_VO", description="Name for the intermediate compound clip")
    layer1_strength: float = Field(default=1.0, description="Layer 1 strength 0.0..1.0")
    layer2_strength: float = Field(default=1.0, description="Layer 2 strength 0.0..1.0")
    layer1_pitch: Optional[float] = Field(default=None, description="Optional Layer 1 pitch slider (-1.0..1.0 or -100..100)")
    layer1_timbre: Optional[float] = Field(default=None, description="Optional Layer 1 timbre slider (-1.0..1.0 or -100..100)")
    layer2_pitch: Optional[float] = Field(default=None, description="Optional Layer 2 pitch slider (-1.0..1.0 or -100..100)")
    layer2_timbre: Optional[float] = Field(default=None, description="Optional Layer 2 timbre slider (-1.0..1.0 or -100..100)")


class TwoLayerVoiceResponse(DraftEditResponse):
    draft_url: str
    result: Dict[str, Any]
    structure_readback: Dict[str, Any]


class MuteTrackRequest(BaseModel):
    draft_url: str = Field(..., description="CapCut draft URL or draft_id")
    muted: bool = Field(default=True, description="True to mute track, False to unmute")
    track_id: Optional[str] = Field(default=None, description="Target track ID")
    track_type: Optional[str] = Field(default=None, description="Target track type ('video', 'audio', 'text')")
    track_index: Optional[int] = Field(default=None, description="Optional 0-based index within track_type")


class MuteTrackResponse(DraftEditResponse):
    draft_url: str
    updated_tracks: List[Dict[str, Any]]
    all_tracks: List[Dict[str, Any]]


class InspectDraftNativeRequest(BaseModel):
    draft_url: str = Field(..., description="CapCut draft URL, draft_id, or path")
    run_lyra_lint: bool = Field(default=True, description="Whether to invoke native lyra_cli_client.dll lint draft")


class InspectDraftNativeResponse(BaseModel):
    report: Dict[str, Any]

