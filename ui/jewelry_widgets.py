from __future__ import annotations

import customtkinter as ctk

THEMES_3D: dict[str, dict[str, str]] = {
    "clay-3d": {
        "name": "🌸 1. Clay Sakura & Matcha 3D",
        "short": "🌸 Clay Sakura 3D",
        "icon": "🌸",
        "mode": "light",
        "BG": "#FDF6F9",
        "SIDE": "#FCE7F3",
        "SURFACE": "#FFFFFF",
        "RAISED": "#FFF0F7",
        "LINE": "#E2B8CE",
        "TEXT": "#1E293B",
        "MUTED": "#64748B",
        "JADE": "#EC4899",
        "JADE_HOVER": "#DB2777",
        "JADE_TEXT": "#FFFFFF",
        "JADE_DARK": "#F472B6",
        "GOLD": "#059669",
        "WARNING": "#D97706",
        "DANGER": "#E11D48",
    },
    "crystal-3d": {
        "name": "💎 2. Crystal Gem & Lavender 3D",
        "short": "💎 Crystal Gem 3D",
        "icon": "💎",
        "mode": "light",
        "BG": "#EEF2FF",
        "SIDE": "#E0E7FF",
        "SURFACE": "#FFFFFF",
        "RAISED": "#F5F3FF",
        "LINE": "#A5B4FC",
        "TEXT": "#1E1B4B",
        "MUTED": "#4F46E5",
        "JADE": "#7C3AED",
        "JADE_HOVER": "#6D28D9",
        "JADE_TEXT": "#FFFFFF",
        "JADE_DARK": "#8B5CF6",
        "GOLD": "#0284C7",
        "WARNING": "#D97706",
        "DANGER": "#E11D48",
    },
    "arcade-dark-3d": {
        "name": "🌙 3. Cozy Arcade Neon Dark 3D",
        "short": "🌙 Arcade Dark 3D",
        "icon": "🌙",
        "mode": "dark",
        "BG": "#131122",
        "SIDE": "#1B1730",
        "SURFACE": "#221E38",
        "RAISED": "#2D274B",
        "LINE": "#4C4375",
        "TEXT": "#F8FAFC",
        "MUTED": "#A5B4FC",
        "JADE": "#34D399",
        "JADE_HOVER": "#10B981",
        "JADE_TEXT": "#06281E",
        "JADE_DARK": "#FB7185",
        "GOLD": "#FBBF24",
        "WARNING": "#F59E0B",
        "DANGER": "#FB7185",
    },
    "toyblock-3d": {
        "name": "🧁 4. Toy Block & Marshmallow 3D",
        "short": "🧁 Toy Block 3D",
        "icon": "🧁",
        "mode": "light",
        "BG": "#FFFBEB",
        "SIDE": "#FEF3C7",
        "SURFACE": "#FFFFFF",
        "RAISED": "#FFF7ED",
        "LINE": "#292524",
        "TEXT": "#292524",
        "MUTED": "#78716C",
        "JADE": "#F97316",
        "JADE_HOVER": "#EA580C",
        "JADE_TEXT": "#FFFFFF",
        "JADE_DARK": "#16A34A",
        "GOLD": "#15803D",
        "WARNING": "#B45309",
        "DANGER": "#DC2626",
    },
}

THEME_ORDER: tuple[str, ...] = (
    "clay-3d",
    "crystal-3d",
    "arcade-dark-3d",
    "toyblock-3d",
)

CURRENT_THEME: str = "arcade-dark-3d"

BG = THEMES_3D[CURRENT_THEME]["BG"]
SIDE = THEMES_3D[CURRENT_THEME]["SIDE"]
SURFACE = THEMES_3D[CURRENT_THEME]["SURFACE"]
RAISED = THEMES_3D[CURRENT_THEME]["RAISED"]
LINE = THEMES_3D[CURRENT_THEME]["LINE"]
TEXT = THEMES_3D[CURRENT_THEME]["TEXT"]
MUTED = THEMES_3D[CURRENT_THEME]["MUTED"]
JADE = THEMES_3D[CURRENT_THEME]["JADE"]
JADE_HOVER = THEMES_3D[CURRENT_THEME]["JADE_HOVER"]
JADE_TEXT = THEMES_3D[CURRENT_THEME]["JADE_TEXT"]
JADE_DARK = THEMES_3D[CURRENT_THEME]["JADE_DARK"]
GOLD = THEMES_3D[CURRENT_THEME]["GOLD"]
WARNING = THEMES_3D[CURRENT_THEME]["WARNING"]
DANGER = THEMES_3D[CURRENT_THEME]["DANGER"]


def set_theme_palette(theme_key: str) -> dict[str, str]:
    global CURRENT_THEME, BG, SIDE, SURFACE, RAISED, LINE, TEXT, MUTED
    global JADE, JADE_HOVER, JADE_TEXT, JADE_DARK, GOLD, WARNING, DANGER

    if theme_key not in THEMES_3D:
        theme_key = "clay-3d"
    CURRENT_THEME = theme_key
    palette = THEMES_3D[theme_key]
    BG = palette["BG"]
    SIDE = palette["SIDE"]
    SURFACE = palette["SURFACE"]
    RAISED = palette["RAISED"]
    LINE = palette["LINE"]
    TEXT = palette["TEXT"]
    MUTED = palette["MUTED"]
    JADE = palette["JADE"]
    JADE_HOVER = palette["JADE_HOVER"]
    JADE_TEXT = palette["JADE_TEXT"]
    JADE_DARK = palette["JADE_DARK"]
    GOLD = palette["GOLD"]
    WARNING = palette["WARNING"]
    DANGER = palette["DANGER"]
    try:
        ctk.set_appearance_mode(palette["mode"])
    except Exception:
        pass
    return palette


def next_theme_key(current: str | None = None) -> str:
    key = current or CURRENT_THEME
    if key not in THEME_ORDER:
        return THEME_ORDER[0]
    idx = (THEME_ORDER.index(key) + 1) % len(THEME_ORDER)
    return THEME_ORDER[idx]


def label(parent, text, *, size=13, color=None, bold=False, **kwargs):
    resolved_color = TEXT if color is None else color
    return ctk.CTkLabel(
        parent,
        text=text,
        text_color=resolved_color,
        font=ctk.CTkFont(
            family="Segoe UI", size=size, weight="bold" if bold else "normal"
        ),
        **kwargs,
    )


def button(parent, text, command, *, primary=False, width=120, **kwargs):
    return ctk.CTkButton(
        parent,
        text=text,
        command=command,
        height=40,
        width=width,
        corner_radius=14,
        fg_color=JADE if primary else RAISED,
        hover_color=JADE_HOVER if primary else LINE,
        text_color=JADE_TEXT if primary else TEXT,
        border_width=2,
        border_color=JADE_DARK if primary else LINE,
        font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        **kwargs,
    )


def card(parent, **kwargs):
    return ctk.CTkFrame(
        parent,
        fg_color=SURFACE,
        corner_radius=18,
        border_width=2,
        border_color=LINE,
        **kwargs,
    )


def note(parent, text, *, warning=False):
    return label(
        parent,
        text,
        color=WARNING if warning else MUTED,
        size=12,
        justify="left",
        anchor="w",
        wraplength=650,
    )


def entry(parent, variable, **kwargs):
    height = kwargs.pop("height", 38)
    return ctk.CTkEntry(
        parent,
        textvariable=variable,
        fg_color=SIDE,
        border_width=2,
        border_color=LINE,
        text_color=TEXT,
        height=height,
        corner_radius=12,
        font=ctk.CTkFont(family="Segoe UI", size=13),
        **kwargs,
    )


def heading(parent, title, subtitle):
    box = ctk.CTkFrame(parent, fg_color="transparent")
    label(box, title, size=26, bold=True).pack(anchor="w")
    label(box, subtitle, color=MUTED, justify="left", wraplength=850).pack(
        anchor="w", pady=(4, 0)
    )
    return box
