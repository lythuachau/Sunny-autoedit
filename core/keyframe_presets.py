from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

KeyframePoint = tuple[int, float]
KeyframeTracks = dict[str, list[KeyframePoint]]


@dataclass(frozen=True, slots=True)
class KeyframePreset:
    key: str
    label: str


KEYFRAME_PRESETS: tuple[KeyframePreset, ...] = (
    KeyframePreset("zoom_in", "Zoom In"),
    KeyframePreset("zoom_out", "Zoom Out"),
    KeyframePreset("pan_left", "Pan trái"),
    KeyframePreset("pan_right", "Pan phải"),
    KeyframePreset("pan_up", "Pan lên"),
    KeyframePreset("pan_down", "Pan xuống"),
    KeyframePreset("diagonal_tl_br", "Chéo trái trên → phải dưới"),
    KeyframePreset("diagonal_br_tl", "Chéo phải dưới → trái trên"),
    KeyframePreset("diagonal_tr_bl", "Chéo phải trên → trái dưới"),
    KeyframePreset("diagonal_bl_tr", "Chéo trái dưới → phải trên"),
    KeyframePreset("zoom_pan", "Zoom + Pan"),
    KeyframePreset("gentle_rotate", "Xoay nhẹ"),
    KeyframePreset("breathing_zoom", "Breathing Zoom"),
    KeyframePreset("color_reveal", "Color Reveal"),
    KeyframePreset("fade_reveal", "Fade Reveal"),
)
KEYFRAME_PRESET_KEYS = frozenset(preset.key for preset in KEYFRAME_PRESETS)


def select_keyframe_preset(
    preferred: Sequence[str] | None,
    previous: str = "",
    index: int = 0,
) -> str:
    selected = tuple(
        dict.fromkeys(key for key in (preferred or ()) if key in KEYFRAME_PRESET_KEYS)
    )
    pool = selected or tuple(preset.key for preset in KEYFRAME_PRESETS)
    available = tuple(key for key in pool if key != previous) or pool
    return available[index % len(available)]


def build_keyframe_tracks(
    preset_key: str,
    duration_us: int,
    *,
    base_scale: float,
    zoom_in_scale: float,
    zoom_out_scale: float,
    zoom_in_ratio: float,
    zoom_out_ratio: float,
) -> KeyframeTracks:
    if preset_key not in KEYFRAME_PRESET_KEYS:
        raise ValueError(f"Unknown keyframe preset: {preset_key}")
    if duration_us <= 0:
        return {}

    r_in = max(0.0, min(1.0, zoom_in_ratio))
    r_out = max(r_in, min(1.0, zoom_out_ratio))
    t0 = 0
    t1 = int(duration_us * r_in)
    t2 = int(duration_us * r_out)
    tm = duration_us // 2
    t3 = duration_us
    base = max(1.0, base_scale)
    zoom_low = max(base, zoom_out_scale)
    zoom_high = max(zoom_low, zoom_in_scale)
    pan_scale = max(1.15, zoom_high)
    tracks: KeyframeTracks = {}

    def set_scale(points: list[KeyframePoint]) -> None:
        tracks["KFTypeScaleX"] = points
        tracks["KFTypeScaleY"] = list(points)

    if preset_key == "zoom_in":
        set_scale([(t0, zoom_low), (t3, zoom_high)])
    elif preset_key == "zoom_out":
        set_scale([(t0, zoom_high), (t3, zoom_low)])
    elif preset_key in {"pan_left", "pan_right"}:
        set_scale([(t0, pan_scale), (t3, pan_scale)])
        start, end = (0.06, -0.06) if preset_key == "pan_left" else (-0.06, 0.06)
        tracks["KFTypePositionX"] = [(t0, start), (t3, end)]
    elif preset_key in {"pan_up", "pan_down"}:
        set_scale([(t0, pan_scale), (t3, pan_scale)])
        start, end = (-0.05, 0.05) if preset_key == "pan_up" else (0.05, -0.05)
        tracks["KFTypePositionY"] = [(t0, start), (t3, end)]
    elif preset_key.startswith("diagonal_"):
        directions = {
            "diagonal_tl_br": ((-0.05, 0.05), (0.04, -0.04)),
            "diagonal_br_tl": ((0.05, -0.05), (-0.04, 0.04)),
            "diagonal_tr_bl": ((0.05, -0.05), (0.04, -0.04)),
            "diagonal_bl_tr": ((-0.05, 0.05), (-0.04, 0.04)),
        }
        (start_x, end_x), (start_y, end_y) = directions[preset_key]
        set_scale([(t0, pan_scale), (t3, pan_scale)])
        tracks["KFTypePositionX"] = [(t0, start_x), (t3, end_x)]
        tracks["KFTypePositionY"] = [(t0, start_y), (t3, end_y)]
    elif preset_key == "zoom_pan":
        target_x = 0.05
        target_y = -0.04
        set_scale([(t0, zoom_low), (t3, pan_scale)])
        tracks["KFTypePositionX"] = [(t0, 0.0), (t3, target_x)]
        tracks["KFTypePositionY"] = [(t0, 0.0), (t3, target_y)]
    elif preset_key == "gentle_rotate":
        direction = 1.0
        set_scale([(t0, pan_scale), (t3, pan_scale)])
        tracks["KFTypeRotation"] = [
            (t0, -1.2 * direction),
            (tm, 1.2 * direction),
            (t3, 0.0),
        ]
    elif preset_key == "breathing_zoom":
        set_scale([(t0, zoom_low), (tm, zoom_high), (t3, zoom_low)])
    elif preset_key == "color_reveal":
        tracks["KFTypeSaturation"] = [(t0, -0.2), (t2, 0.0), (t3, 0.0)]
        tracks["KFTypeBrightness"] = [(t0, -0.05), (t2, 0.0), (t3, 0.0)]
    elif preset_key == "fade_reveal":
        tracks["KFTypeAlpha"] = [(t0, 0.82), (t1, 1.0), (t3, 1.0)]

    return tracks
