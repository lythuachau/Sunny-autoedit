"""CapCut International (app_id=359289) Draft & Headless Engine SDK."""

import sys
import warnings

from .local_materials import CropSettings, VideoMaterial, AudioMaterial
from .keyframe import KeyframeProperty

from .time_util import Timerange, SEC, tim, trange
from .audio_segment import AudioSegment
from .video_segment import VideoSegment, StickerSegment, ClipSettings
from .effect_segment import EffectSegment, FilterSegment
from .text_segment import (
    TextSegment,
    TextStyle,
    TextBorder,
    TextBackground,
    TextShadow,
    TextTemplateRef,
    TextBubble,
    TextGlow,
)

from .metadata import (
    FontType,
    MaskType,
    MixModeType,
    TransitionType,
    FilterType,
    IntroType,
    OutroType,
    GroupAnimationType,
    TextIntro,
    TextOutro,
    TextLoopAnim,
    AudioSceneEffectType,
    ToneEffectType,
    SpeechToSongType,
    VideoSceneEffectType,
    VideoCharacterEffectType,
)

from .track import TrackType
from .template_mode import ShrinkMode, ExtendMode
from .script_file import ScriptFile
from .draft_folder import DraftFolder

ISWIN = (sys.platform == "win32")


def __getattr__(name: str):
    import importlib

    modules = {
        "CapCutApiClient": "capcut_api_client",
        "generate_capcut_sign": "capcut_api_client",
        "FFmpegDirectDraftRenderer": "headless_renderer",
        "LyraCliBridge": "headless_renderer",
    }
    if name not in modules:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(importlib.import_module(f"{__name__}.{modules[name]}"), name)


def _deprecated_class_warning(old_name: str, new_name: str):
    warnings.warn(
        f"{old_name} is deprecated and will be removed in a future version. "
        f"Use {new_name} instead.",
        DeprecationWarning,
        stacklevel=3,
    )


class Script_file:
    """Deprecated: Use ScriptFile instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Script_file", "ScriptFile")
        return ScriptFile(*args, **kwargs)


class Draft_folder:
    """Deprecated: Use DraftFolder instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Draft_folder", "DraftFolder")
        return DraftFolder(*args, **kwargs)


class Shrink_mode:
    """Deprecated: Use ShrinkMode instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Shrink_mode", "ShrinkMode")
        return ShrinkMode(*args, **kwargs)


class Extend_mode:
    """Deprecated: Use ExtendMode instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Extend_mode", "ExtendMode")
        return ExtendMode(*args, **kwargs)


class Clip_settings:
    """Deprecated: Use ClipSettings instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Clip_settings", "ClipSettings")
        return ClipSettings(*args, **kwargs)


class Text_style:
    """Deprecated: Use TextStyle instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Text_style", "TextStyle")
        return TextStyle(*args, **kwargs)


class Text_border:
    """Deprecated: Use TextBorder instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Text_border", "TextBorder")
        return TextBorder(*args, **kwargs)


class Text_background:
    """Deprecated: Use TextBackground instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Text_background", "TextBackground")
        return TextBackground(*args, **kwargs)


class Text_segment:
    """Deprecated: Use TextSegment instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Text_segment", "TextSegment")
        return TextSegment(*args, **kwargs)


class Audio_segment:
    """Deprecated: Use AudioSegment instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Audio_segment", "AudioSegment")
        return AudioSegment(*args, **kwargs)


class Video_segment:
    """Deprecated: Use VideoSegment instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Video_segment", "VideoSegment")
        return VideoSegment(*args, **kwargs)


class Sticker_segment:
    """Deprecated: Use StickerSegment instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Sticker_segment", "StickerSegment")
        return StickerSegment(*args, **kwargs)


class Effect_segment:
    """Deprecated: Use EffectSegment instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Effect_segment", "EffectSegment")
        return EffectSegment(*args, **kwargs)


class Filter_segment:
    """Deprecated: Use FilterSegment instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Filter_segment", "FilterSegment")
        return FilterSegment(*args, **kwargs)


class Track_type:
    """Deprecated: Use TrackType instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Track_type", "TrackType")
        return TrackType(*args, **kwargs)


class Font_type:
    """Deprecated: Use FontType instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Font_type", "FontType")
        return FontType(*args, **kwargs)


class Mask_type:
    """Deprecated: Use MaskType instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Mask_type", "MaskType")
        return MaskType(*args, **kwargs)


class Transition_type:
    """Deprecated: Use TransitionType instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Transition_type", "TransitionType")
        return TransitionType(*args, **kwargs)


class Filter_type:
    """Deprecated: Use FilterType instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Filter_type", "FilterType")
        return FilterType(*args, **kwargs)


class Intro_type:
    """Deprecated: Use IntroType instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Intro_type", "IntroType")
        return IntroType(*args, **kwargs)


class Outro_type:
    """Deprecated: Use OutroType instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Outro_type", "OutroType")
        return OutroType(*args, **kwargs)


class Group_animation_type:
    """Deprecated: Use GroupAnimationType instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Group_animation_type", "GroupAnimationType")
        return GroupAnimationType(*args, **kwargs)


class Text_intro:
    """Deprecated: Use TextIntro instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Text_intro", "TextIntro")
        return TextIntro(*args, **kwargs)


class Text_outro:
    """Deprecated: Use TextOutro instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Text_outro", "TextOutro")
        return TextOutro(*args, **kwargs)


class Text_loop_anim:
    """Deprecated: Use TextLoopAnim instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Text_loop_anim", "TextLoopAnim")
        return TextLoopAnim(*args, **kwargs)


class Audio_scene_effect_type:
    """Deprecated: Use AudioSceneEffectType instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Audio_scene_effect_type", "AudioSceneEffectType")
        return AudioSceneEffectType(*args, **kwargs)


class Tone_effect_type:
    """Deprecated: Use ToneEffectType instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Tone_effect_type", "ToneEffectType")
        return ToneEffectType(*args, **kwargs)


class Speech_to_song_type:
    """Deprecated: Use SpeechToSongType instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Speech_to_song_type", "SpeechToSongType")
        return SpeechToSongType(*args, **kwargs)


class Video_scene_effect_type:
    """Deprecated: Use VideoSceneEffectType instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Video_scene_effect_type", "VideoSceneEffectType")
        return VideoSceneEffectType(*args, **kwargs)


class Video_character_effect_type:
    """Deprecated: Use VideoCharacterEffectType instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Video_character_effect_type", "VideoCharacterEffectType")
        return VideoCharacterEffectType(*args, **kwargs)


class Crop_settings:
    """Deprecated: Use CropSettings instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Crop_settings", "CropSettings")
        return CropSettings(*args, **kwargs)


class Video_material:
    """Deprecated: Use VideoMaterial instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Video_material", "VideoMaterial")
        return VideoMaterial(*args, **kwargs)


class Audio_material:
    """Deprecated: Use AudioMaterial instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Audio_material", "AudioMaterial")
        return AudioMaterial(*args, **kwargs)


class Keyframe_property:
    """Deprecated: Use KeyframeProperty instead."""
    def __new__(cls, *args, **kwargs):
        _deprecated_class_warning("Keyframe_property", "KeyframeProperty")
        return KeyframeProperty(*args, **kwargs)


__all__ = [
    "FontType",
    "MaskType",
    "MixModeType",
    "FilterType",
    "TransitionType",
    "IntroType",
    "OutroType",
    "GroupAnimationType",
    "TextIntro",
    "TextOutro",
    "TextLoopAnim",
    "AudioSceneEffectType",
    "ToneEffectType",
    "SpeechToSongType",
    "VideoSceneEffectType",
    "VideoCharacterEffectType",
    "CropSettings",
    "VideoMaterial",
    "AudioMaterial",
    "KeyframeProperty",
    "Timerange",
    "AudioSegment",
    "VideoSegment",
    "StickerSegment",
    "ClipSettings",
    "EffectSegment",
    "FilterSegment",
    "TextSegment",
    "TextStyle",
    "TextBorder",
    "TextBackground",
    "TextShadow",
    "TextTemplateRef",
    "TextBubble",
    "TextGlow",
    "TrackType",
    "ShrinkMode",
    "ExtendMode",
    "DraftFolder",
    "ScriptFile",
    "SEC",
    "tim",
    "trange",
    "CapCutApiClient",
    "generate_capcut_sign",
    "FFmpegDirectDraftRenderer",
    "LyraCliBridge",
    "ISWIN",
]
