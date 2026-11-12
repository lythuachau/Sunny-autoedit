from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DashboardTheme:
    background: str = "#0B0F14"
    sidebar: str = "#0F151D"
    surface: str = "#141B24"
    surface_alt: str = "#19222D"
    border: str = "#273244"
    text: str = "#F4F7FB"
    muted: str = "#94A3B8"
    primary: str = "#4F8CFF"
    primary_hover: str = "#3977E8"
    success: str = "#2DD4A7"
    warning: str = "#F6C760"
    danger: str = "#F87171"
    console: str = "#090C11"


THEME = DashboardTheme()
