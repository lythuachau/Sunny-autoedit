"""CapCut International (app_id=359289, v9.7.1.4203) Unified Metadata Package.

100% CapCut International resource IDs, effect parameters, animations, masks,
retouch/beauty sliders, transitions, filters, fonts, and voice effects.
"""

from .effect_meta import AnimationMeta, EffectMeta, EffectParamInstance
from .video_scene_effect import VideoSceneEffectType
from .video_character_effect import VideoCharacterEffectType
from .video_intro import IntroType
from .video_outro import OutroType
from .video_group_animation import GroupAnimationType
from .audio_scene_effect import AudioSceneEffectType
from .tone_effect import ToneEffectType
from .speech_to_song import SpeechToSongType
from .text_intro import TextIntro
from .text_outro import TextOutro
from .text_loop import TextLoopAnim
from .font_meta import FontType
from .mask_meta import MaskMeta, MaskType
from .filter_meta import FilterType
from .transition_meta import TransitionType
from .mix_mode_meta import MixModeType
from .beauty_meta import (
    BEAUTY_CATALOG,
    BEAUTY_GROUPS,
    BEAUTY_KEY_ALIASES,
    MAKEUP_EXCLUSION_GROUP,
    MAKEUP_ROOT,
    SKIN_TONE_PRESETS,
    BeautyMeta,
    build_figure_algorithm_path,
    find_beauty_type,
    find_skin_tone,
    normalize_beauty_key,
    supported_sliders,
)

__all__ = [
    "AnimationMeta",
    "EffectMeta",
    "EffectParamInstance",
    "MaskType",
    "MaskMeta",
    "FilterType",
    "FontType",
    "TransitionType",
    "MixModeType",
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
    "BeautyMeta",
    "BEAUTY_CATALOG",
    "BEAUTY_GROUPS",
    "BEAUTY_KEY_ALIASES",
    "SKIN_TONE_PRESETS",
    "MAKEUP_EXCLUSION_GROUP",
    "MAKEUP_ROOT",
    "build_figure_algorithm_path",
    "find_beauty_type",
    "find_skin_tone",
    "normalize_beauty_key",
    "supported_sliders",
]
