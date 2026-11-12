from __future__ import annotations

import glob
import json
import math
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tkinter import filedialog
from typing import Callable

import customtkinter as ctk

from config.settings import AUDIO_EXTENSIONS, IMAGE_EXTENSIONS, settings
from core.draft_installer import detect_capcut_projects_dir
from core.keyframe_presets import KEYFRAME_PRESETS
from core.pipeline import GenerateOptions, GenerateResult, VideoPipeline
from ui.theme import THEME

ctk.set_appearance_mode("dark")

RESOLUTIONS = {
    "9:16 · 1080 × 1920": (1080, 1920),
    "9:16 · 720 × 1280": (720, 1280),
    "1:1 · 1080 × 1080": (1080, 1080),
    "16:9 · 1920 × 1080": (1920, 1080),
}
LEGACY_RESOLUTIONS = {
    "9:16 (1080x1920)": "9:16 · 1080 × 1920",
    "9:16 (720x1280)": "9:16 · 720 × 1280",
    "1:1 (1080x1080)": "1:1 · 1080 × 1080",
    "16:9 (1920x1080)": "16:9 · 1920 × 1080",
}

NO_DRAFT_OPTION = "Chưa tìm thấy draft CapCut"
MODE_RANDOM = "random"
MODE_CUSTOM = "custom"
MODE_RANDOM_LABEL = "Ngẫu nhiên tất cả"
MODE_CUSTOM_LABEL = "Tự chọn"
STYLE_GROUP_LABELS = {
    "effect": "Hiệu ứng",
    "transition": "Chuyển cảnh",
    "keyframe": "Keyframe",
}
PAGE_META = {
    "generate": (
        "Tạo video",
        "Dựng video CapCut tự động từ audio và thư viện ảnh.",
    ),
    "draft": (
        "Draft có sẵn",
        "Giữ nguyên dự án nguồn và tạo một bản clone đã tối ưu.",
    ),
    "activity": (
        "Hoạt động",
        "Theo dõi tiến trình, cảnh báo và lịch sử xử lý.",
    ),
    "system": (
        "Hệ thống",
        "Kiểm tra kết nối, thư viện và thông tin ứng dụng.",
    ),
}


@dataclass(slots=True)
class WorkflowStatus:
    progress: float = 0.0
    label: str = "Sẵn sàng"


@dataclass(slots=True)
class WorkflowWidgets:
    progress_bar: ctk.CTkProgressBar
    progress_label: ctk.CTkLabel


@dataclass(slots=True)
class SystemStatusWidgets:
    indicator: ctk.CTkLabel
    detail: ctk.CTkLabel
    repair_button: ctk.CTkButton


class SectionCard(ctk.CTkFrame):
    def __init__(self, master, title: str, subtitle: str = "") -> None:
        super().__init__(
            master,
            fg_color=THEME.surface,
            corner_radius=14,
            border_width=1,
            border_color=THEME.border,
        )
        self.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, padx=20, pady=(17, 12), sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text=title,
            text_color=THEME.text,
            font=ctk.CTkFont(size=16, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew")
        if subtitle:
            ctk.CTkLabel(
                header,
                text=subtitle,
                text_color=THEME.muted,
                font=ctk.CTkFont(size=12),
                anchor="w",
            ).grid(row=1, column=0, pady=(3, 0), sticky="ew")

        self.actions = ctk.CTkFrame(
            header,
            width=1,
            height=1,
            fg_color="transparent",
        )
        self.actions.grid(row=0, column=1, rowspan=2, padx=(12, 0), sticky="e")

        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=1, column=0, padx=20, pady=(0, 18), sticky="nsew")


class StatusPill(ctk.CTkFrame):
    def __init__(self, master, text: str) -> None:
        super().__init__(master, fg_color=THEME.surface_alt, corner_radius=16)
        self._dot = ctk.CTkLabel(
            self,
            text="●",
            width=16,
            text_color=THEME.warning,
            font=ctk.CTkFont(size=11),
        )
        self._dot.pack(side="left", padx=(10, 2), pady=6)
        self._label = ctk.CTkLabel(
            self,
            text=text,
            text_color=THEME.muted,
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self._label.pack(side="left", padx=(2, 11), pady=6)

    def set_status(self, text: str, color: str) -> None:
        self._dot.configure(text_color=color)
        self._label.configure(text=text)


class MetricTile(ctk.CTkFrame):
    def __init__(self, master, caption: str, value: str = "—") -> None:
        super().__init__(master, fg_color=THEME.surface_alt, corner_radius=10)
        self.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            self,
            text=caption.upper(),
            text_color=THEME.muted,
            font=ctk.CTkFont(size=10, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=14, pady=(10, 2), sticky="ew")
        self.value_label = ctk.CTkLabel(
            self,
            text=value,
            text_color=THEME.text,
            font=ctk.CTkFont(size=14, weight="bold"),
            anchor="w",
        )
        self.value_label.grid(row=1, column=0, padx=14, pady=(0, 10), sticky="ew")

    def set_value(self, value: str, color: str | None = None) -> None:
        self.value_label.configure(text=value, text_color=color or THEME.text)


class StylePickerDialog(ctk.CTkToplevel):
    def __init__(self, owner: "MainWindow", initial_group: str) -> None:
        super().__init__(owner)
        self.owner = owner
        self.group = initial_group
        self.page = 0
        self.page_size = 24

        self.title("Bộ chọn phong cách · AutoCapSync Pro")
        self.geometry("1040x720")
        self.minsize(900, 620)
        self.configure(fg_color=THEME.background)
        self.transient(owner)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._close)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        self._build_header()
        self._build_controls()
        self._build_summary()

        self.items_frame = ctk.CTkFrame(
            self,
            fg_color=THEME.surface,
            corner_radius=14,
            border_width=1,
            border_color=THEME.border,
        )
        self.items_frame.grid(row=3, column=0, padx=24, pady=(0, 12), sticky="nsew")

        self._build_pagination()
        self._render()
        self.after(50, self.focus_force)

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, padx=24, pady=(22, 14), sticky="ew")
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header,
            text="Bộ chọn phong cách",
            text_color=THEME.text,
            font=ctk.CTkFont(size=23, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(
            header,
            text="Cấu hình này được dùng chung cho cả Tạo video và Draft có sẵn.",
            text_color=THEME.muted,
            font=ctk.CTkFont(size=12),
            anchor="w",
        ).grid(row=1, column=0, pady=(4, 0), sticky="ew")
        ctk.CTkButton(
            header,
            text="Hoàn tất",
            width=110,
            fg_color=THEME.primary,
            hover_color=THEME.primary_hover,
            command=self._close,
        ).grid(row=0, column=1, rowspan=2, padx=(12, 0))

    def _build_controls(self) -> None:
        controls = ctk.CTkFrame(self, fg_color=THEME.surface, corner_radius=12)
        controls.grid(row=1, column=0, padx=24, pady=(0, 12), sticky="ew")
        controls.grid_columnconfigure(2, weight=1)

        self.group_switch = ctk.CTkSegmentedButton(
            controls,
            values=list(STYLE_GROUP_LABELS.values()),
            selected_color=THEME.primary,
            selected_hover_color=THEME.primary_hover,
            unselected_color=THEME.surface_alt,
            unselected_hover_color=THEME.border,
            command=self._switch_group,
        )
        self.group_switch.set(STYLE_GROUP_LABELS[self.group])
        self.group_switch.grid(row=0, column=0, padx=12, pady=12)

        self.mode_switch = ctk.CTkSegmentedButton(
            controls,
            values=[MODE_RANDOM_LABEL, MODE_CUSTOM_LABEL],
            selected_color=THEME.primary,
            selected_hover_color=THEME.primary_hover,
            unselected_color=THEME.surface_alt,
            unselected_hover_color=THEME.border,
            command=self._switch_mode,
        )
        self.mode_switch.grid(row=0, column=1, padx=(0, 12), pady=12)

        self.search_entry = ctk.CTkEntry(
            controls,
            placeholder_text="Tìm theo tên hiệu ứng hoặc chuyển cảnh...",
            fg_color=THEME.background,
            border_color=THEME.border,
            height=36,
        )
        self.search_entry.grid(row=0, column=2, padx=(0, 12), pady=12, sticky="ew")
        self.search_entry.bind("<KeyRelease>", self._search_changed)

        self.select_page_btn = ctk.CTkButton(
            controls,
            text="Chọn trang",
            width=105,
            fg_color=THEME.surface_alt,
            hover_color=THEME.border,
            command=self._select_page,
        )
        self.select_page_btn.grid(row=0, column=3, padx=(0, 8), pady=12)
        self.clear_btn = ctk.CTkButton(
            controls,
            text="Bỏ chọn nhóm",
            width=120,
            fg_color=THEME.surface_alt,
            hover_color=THEME.border,
            command=self._clear_group,
        )
        self.clear_btn.grid(row=0, column=4, padx=(0, 12), pady=12)

    def _build_summary(self) -> None:
        self.summary_label = ctk.CTkLabel(
            self,
            text="",
            text_color=THEME.muted,
            font=ctk.CTkFont(size=12),
            anchor="w",
        )
        self.summary_label.grid(row=2, column=0, padx=28, pady=(0, 8), sticky="ew")

    def _build_pagination(self) -> None:
        pagination = ctk.CTkFrame(self, fg_color="transparent")
        pagination.grid(row=4, column=0, padx=24, pady=(0, 20), sticky="ew")
        pagination.grid_columnconfigure(1, weight=1)
        self.prev_btn = ctk.CTkButton(
            pagination,
            text="Trang trước",
            width=110,
            fg_color=THEME.surface_alt,
            hover_color=THEME.border,
            command=lambda: self._change_page(-1),
        )
        self.prev_btn.grid(row=0, column=0)
        self.page_label = ctk.CTkLabel(
            pagination,
            text="",
            text_color=THEME.muted,
        )
        self.page_label.grid(row=0, column=1)
        self.next_btn = ctk.CTkButton(
            pagination,
            text="Trang sau",
            width=110,
            fg_color=THEME.surface_alt,
            hover_color=THEME.border,
            command=lambda: self._change_page(1),
        )
        self.next_btn.grid(row=0, column=2)

    def _items(self) -> list[tuple[str, str, ctk.BooleanVar]]:
        if self.group == "effect":
            return [
                (name, name, variable)
                for name, variable in self.owner._group_vars["effect"].items()
            ]
        if self.group == "transition":
            return [
                (name, name, variable)
                for name, variable in self.owner._group_vars["transition"].items()
            ]
        return [
            (
                preset.key,
                preset.label,
                self.owner._keyframe_vars[preset.key],
            )
            for preset in KEYFRAME_PRESETS
        ]

    def _filtered_items(self) -> list[tuple[str, str, ctk.BooleanVar]]:
        query = self.search_entry.get().strip().lower()
        return [
            item
            for item in self._items()
            if not query or query in item[0].lower() or query in item[1].lower()
        ]

    def _switch_group(self, selected_label: str) -> None:
        self.group = next(
            key for key, label in STYLE_GROUP_LABELS.items() if label == selected_label
        )
        self.page = 0
        self.search_entry.configure(state="normal")
        self.search_entry.delete(0, "end")
        self._render()

    def _switch_mode(self, selected_label: str) -> None:
        self.owner._style_modes[self.group] = (
            MODE_RANDOM if selected_label == MODE_RANDOM_LABEL else MODE_CUSTOM
        )
        self.page = 0
        self.owner._update_style_summaries()
        self._render()

    def _search_changed(self, _event=None) -> None:
        self.page = 0
        self._render()

    def _select_page(self) -> None:
        start = self.page * self.page_size
        for _, _, variable in self._filtered_items()[start : start + self.page_size]:
            variable.set(True)
        self.owner._style_modes[self.group] = MODE_CUSTOM
        self.owner._update_style_summaries()
        self._render()

    def _clear_group(self) -> None:
        for _, _, variable in self._items():
            variable.set(False)
        self.owner._style_modes[self.group] = MODE_CUSTOM
        self.owner._update_style_summaries()
        self._render()

    def _change_page(self, delta: int) -> None:
        self.page += delta
        self._render()

    def _selection_changed(self) -> None:
        self.owner._style_modes[self.group] = MODE_CUSTOM
        self.owner._update_style_summaries()
        self._render_summary()

    def _render_summary(self) -> None:
        selected = [label for _, label, variable in self._items() if variable.get()]
        mode = self.owner._style_modes[self.group]
        if mode == MODE_RANDOM:
            text = (
                f"{STYLE_GROUP_LABELS[self.group]} · hệ thống sẽ chọn ngẫu nhiên "
                f"từ {len(self._items())} mục khả dụng."
            )
        else:
            preview = ", ".join(selected[:4])
            if len(selected) > 4:
                preview += f" và {len(selected) - 4} mục khác"
            text = f"Đã chọn {len(selected)} mục"
            if preview:
                text += f" · {preview}"
            if not selected:
                text += " · khi xử lý sẽ tự chuyển sang ngẫu nhiên tất cả"
        self.summary_label.configure(text=text)

    def _render(self) -> None:
        for child in self.items_frame.winfo_children():
            child.destroy()
        for column in range(3):
            self.items_frame.grid_columnconfigure(column, weight=1, uniform="style")
        for row in range(8):
            self.items_frame.grid_rowconfigure(row, weight=1, uniform="style_row")

        mode = self.owner._style_modes[self.group]
        self.mode_switch.set(MODE_RANDOM_LABEL if mode == MODE_RANDOM else MODE_CUSTOM_LABEL)
        custom = mode == MODE_CUSTOM
        control_state = "normal" if custom else "disabled"
        self.search_entry.configure(state=control_state)
        self.select_page_btn.configure(state=control_state)
        self.clear_btn.configure(state=control_state)

        items = self._filtered_items() if custom else []
        total_pages = max(1, math.ceil(len(items) / self.page_size))
        self.page = min(max(0, self.page), total_pages - 1)
        start = self.page * self.page_size
        visible = items[start : start + self.page_size]

        if not custom:
            ctk.CTkLabel(
                self.items_frame,
                text=(
                    "Chế độ ngẫu nhiên đang bật\n\n"
                    "Ứng dụng sẽ tự phối phong cách khác nhau cho từng lần xử lý."
                ),
                text_color=THEME.muted,
                font=ctk.CTkFont(size=15, weight="bold"),
                justify="center",
            ).grid(row=0, column=0, rowspan=8, columnspan=3, padx=30, pady=30)
        elif not visible:
            ctk.CTkLabel(
                self.items_frame,
                text="Không có kết quả phù hợp.",
                text_color=THEME.muted,
            ).grid(row=0, column=0, rowspan=8, columnspan=3)
        else:
            for index, (_, label, variable) in enumerate(visible):
                item = ctk.CTkFrame(
                    self.items_frame,
                    fg_color=THEME.surface_alt,
                    corner_radius=9,
                    border_width=1,
                    border_color=THEME.border,
                )
                item.grid(
                    row=index // 3,
                    column=index % 3,
                    padx=7,
                    pady=6,
                    sticky="nsew",
                )
                ctk.CTkCheckBox(
                    item,
                    text=label,
                    variable=variable,
                    text_color=THEME.text,
                    fg_color=THEME.primary,
                    hover_color=THEME.primary_hover,
                    command=self._selection_changed,
                ).pack(fill="both", expand=True, padx=12, pady=10)

        self.prev_btn.configure(state="normal" if custom and self.page > 0 else "disabled")
        self.next_btn.configure(
            state="normal" if custom and self.page < total_pages - 1 else "disabled"
        )
        self.page_label.configure(
            text=(
                f"Trang {self.page + 1}/{total_pages} · {len(items)} kết quả"
                if custom
                else "Không cần chọn thủ công"
            )
        )
        self._render_summary()

    def _close(self) -> None:
        self.owner._style_dialog = None
        self.owner._save_ui_options()
        self.grab_release()
        self.destroy()


class MainWindow(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title("AutoCapSync Pro")
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        window_width = min(1500, max(1024, screen_width - 32))
        window_height = min(820, max(680, screen_height - 80))
        window_x = max(0, (screen_width - window_width) // 2)
        window_y = max(0, (screen_height - window_height) // 2)
        self.geometry(
            f"{window_width}x{window_height}+{window_x}+{window_y}"
        )
        self.minsize(1024, 680)
        self.configure(fg_color=THEME.background)

        self._ui_options = settings.load_ui_options()
        projects_override = str(
            self._ui_options.get("capcut_projects_dir_override", "")
        ).strip()
        if projects_override:
            settings.capcut_projects_dir = projects_override
        self._log_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self._log_history: dict[str, list[str]] = {
            "all": [],
            "generate": [],
            "draft": [],
            "system": [],
        }
        self._activity_filter = "all"
        self._active_workflow = "system"
        self._workflow_status = {
            "generate": WorkflowStatus(),
            "draft": WorkflowStatus(),
        }
        self._workflow_widgets: dict[str, WorkflowWidgets] = {}
        self._pages: dict[str, ctk.CTkFrame] = {}
        self._page_scrolls: dict[str, ctk.CTkScrollableFrame] = {}
        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        self._style_summary_buttons: dict[str, list[ctk.CTkButton]] = {
            "effect": [],
            "transition": [],
            "keyframe": [],
        }
        self._detected_drafts: dict[str, Path] = {}
        self._style_dialog: StylePickerDialog | None = None
        self._last_result: GenerateResult | None = None
        self._last_clone_dir: Path | None = None
        self._active_channel_clone_label = ""
        self._backend_process: subprocess.Popen | None = None
        self._is_running = False
        self._closing = False

        self._build_style_state()
        self.pipeline = VideoPipeline(
            settings,
            log=self._enqueue_log,
            progress=self._set_progress,
        )

        self._build_shell()
        self._navigate("generate")
        self._refresh_detected_drafts(announce=False)
        self._refresh_media_status()
        self._refresh_system_status()
        self._poll_log_queue()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_style_state(self) -> None:
        saved_effects = set(settings.load_selected_effects())
        saved_transitions = set(settings.load_selected_transitions())
        saved_keyframes = self._ui_options.get("preferred_keyframes", [])
        saved_keyframe_keys = set(saved_keyframes) if isinstance(saved_keyframes, list) else set()

        self._group_vars: dict[str, dict[str, ctk.BooleanVar]] = {
            "effect": {
                name: ctk.BooleanVar(value=name in saved_effects)
                for name in settings.video_effects
            },
            "transition": {
                name: ctk.BooleanVar(value=name in saved_transitions)
                for name in settings.transitions
            },
        }
        self._keyframe_vars = {
            preset.key: ctk.BooleanVar(value=preset.key in saved_keyframe_keys)
            for preset in KEYFRAME_PRESETS
        }

        self._style_modes = {
            "effect": self._initial_style_mode(
                "effect_selection_mode", len(saved_effects), len(settings.video_effects)
            ),
            "transition": self._initial_style_mode(
                "transition_selection_mode",
                len(saved_transitions),
                len(settings.transitions),
            ),
            "keyframe": self._initial_style_mode(
                "keyframe_selection_mode",
                len(saved_keyframe_keys),
                len(KEYFRAME_PRESETS),
            ),
        }

    def _initial_style_mode(self, key: str, selected: int, total: int) -> str:
        saved_mode = self._ui_options.get(key)
        if saved_mode in {MODE_RANDOM, MODE_CUSTOM}:
            return saved_mode
        if selected == 0 or selected >= total:
            return MODE_RANDOM
        return MODE_CUSTOM

    def _build_shell(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_sidebar()

        main = ctk.CTkFrame(self, fg_color=THEME.background, corner_radius=0)
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        self._build_header(main)

        self.content = ctk.CTkFrame(main, fg_color=THEME.background, corner_radius=0)
        self.content.grid(row=1, column=0, padx=(8, 18), pady=(0, 16), sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        self._build_generate_page()
        self._build_draft_page()
        self._build_activity_page()
        self._build_system_page()

    def _build_sidebar(self) -> None:
        sidebar = ctk.CTkFrame(
            self,
            width=200,
            fg_color=THEME.sidebar,
            corner_radius=0,
            border_width=0,
        )
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(2, weight=1)

        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, padx=18, pady=(22, 28), sticky="ew")
        ctk.CTkLabel(
            brand,
            text="AC",
            width=44,
            height=44,
            corner_radius=12,
            fg_color=THEME.primary,
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=17, weight="bold"),
        ).pack(side="left")
        brand_text = ctk.CTkFrame(brand, fg_color="transparent")
        brand_text.pack(side="left", padx=(11, 0))
        ctk.CTkLabel(
            brand_text,
            text="AutoCapSync",
            text_color=THEME.text,
            font=ctk.CTkFont(size=15, weight="bold"),
            anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            brand_text,
            text="PRO STUDIO",
            text_color=THEME.primary,
            font=ctk.CTkFont(size=9, weight="bold"),
            anchor="w",
        ).pack(anchor="w")

        ctk.CTkLabel(
            sidebar,
            text="KHÔNG GIAN LÀM VIỆC",
            text_color=THEME.muted,
            font=ctk.CTkFont(size=9, weight="bold"),
            anchor="w",
        ).grid(row=1, column=0, padx=24, pady=(0, 8), sticky="ew")

        nav = ctk.CTkFrame(sidebar, fg_color="transparent")
        nav.grid(row=2, column=0, padx=12, sticky="new")
        nav.grid_columnconfigure(0, weight=1)
        items = [
            ("generate", "Tạo video"),
            ("draft", "Draft có sẵn"),
            ("activity", "Hoạt động"),
            ("system", "Hệ thống"),
        ]
        for row, (page_key, label) in enumerate(items):
            button = ctk.CTkButton(
                nav,
                text=label,
                height=42,
                anchor="w",
                corner_radius=9,
                fg_color="transparent",
                hover_color=THEME.surface_alt,
                text_color=THEME.muted,
                font=ctk.CTkFont(size=13, weight="bold"),
                command=lambda key=page_key: self._navigate(key),
            )
            button.grid(row=row, column=0, pady=3, sticky="ew")
            self._nav_buttons[page_key] = button

        footer = ctk.CTkFrame(
            sidebar,
            fg_color=THEME.surface,
            corner_radius=12,
            border_width=1,
            border_color=THEME.border,
        )
        footer.grid(row=3, column=0, padx=14, pady=18, sticky="ew")
        ctk.CTkLabel(
            footer,
            text="Xử lý cục bộ",
            text_color=THEME.text,
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=12, pady=(10, 2))
        ctk.CTkLabel(
            footer,
            text="Dữ liệu không rời khỏi máy\nBackend · cổng 30000",
            text_color=THEME.muted,
            font=ctk.CTkFont(size=10),
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=12, pady=(0, 10))

    def _build_header(self, master) -> None:
        header = ctk.CTkFrame(master, fg_color="transparent", height=94)
        header.grid(row=0, column=0, padx=(24, 24), pady=(15, 10), sticky="ew")
        header.grid_columnconfigure(0, weight=1)
        header.grid_propagate(False)

        self.page_title = ctk.CTkLabel(
            header,
            text="",
            text_color=THEME.text,
            font=ctk.CTkFont(size=25, weight="bold"),
            anchor="w",
        )
        self.page_title.grid(row=0, column=0, pady=(7, 0), sticky="ew")
        self.page_subtitle = ctk.CTkLabel(
            header,
            text="",
            text_color=THEME.muted,
            font=ctk.CTkFont(size=12),
            anchor="w",
        )
        self.page_subtitle.grid(row=1, column=0, pady=(2, 7), sticky="ew")

        status_area = ctk.CTkFrame(header, fg_color="transparent")
        status_area.grid(row=0, column=1, rowspan=2, padx=(16, 0), sticky="e")
        self.backend_pill = StatusPill(status_area, "Backend đang kiểm tra")
        self.backend_pill.pack(side="left", padx=4)
        self.capcut_pill = StatusPill(status_area, "CapCut đang kiểm tra")
        self.capcut_pill.pack(side="left", padx=4)

    def _new_page(self, key: str) -> ctk.CTkFrame:
        page = ctk.CTkFrame(self.content, fg_color=THEME.background, corner_radius=0)
        page.grid(row=0, column=0, sticky="nsew")
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(0, weight=1)
        page.grid_remove()
        self._pages[key] = page
        return page

    def _build_generate_page(self) -> None:
        page = self._new_page("generate")
        page.grid_rowconfigure(1, weight=0)

        scroll = ctk.CTkScrollableFrame(
            page,
            fg_color="transparent",
            scrollbar_button_color=THEME.border,
            scrollbar_button_hover_color=THEME.primary,
        )
        scroll.grid(row=0, column=0, padx=(0, 4), sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)
        self._page_scrolls["generate"] = scroll

        self._build_media_card(scroll, row=0)

        option_grid = ctk.CTkFrame(scroll, fg_color="transparent")
        option_grid.grid(row=1, column=0, pady=12, sticky="ew")
        option_grid.grid_columnconfigure((0, 1), weight=1, uniform="option")
        self._build_output_card(option_grid)
        self._build_automation_card(option_grid)

        self._build_style_card(scroll, row=2, step=4, show_preview=True)
        self._build_generate_action(page)

    def _build_media_card(self, master, row: int) -> None:
        card = SectionCard(
            master,
            "1 · Nguồn nội dung",
            "Chọn một file audio và thư mục chứa ảnh để dựng timeline.",
        )
        card.grid(row=row, column=0, sticky="ew")
        body = card.body
        body.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            body,
            text="File audio",
            text_color=THEME.text,
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=(0, 12), pady=(0, 4), sticky="w")
        self.audio_entry = ctk.CTkEntry(
            body,
            placeholder_text="Chọn file MP3, WAV, M4A...",
            fg_color=THEME.background,
            border_color=THEME.border,
            height=38,
        )
        audio_path = str(self._ui_options.get("audio_path", ""))
        if audio_path:
            self.audio_entry.insert(0, audio_path)
        self.audio_entry.grid(row=0, column=1, padx=(0, 10), pady=(0, 4), sticky="ew")
        self.audio_entry.bind("<FocusOut>", lambda _event: self._refresh_media_status())
        ctk.CTkButton(
            body,
            text="Chọn file",
            width=105,
            height=38,
            fg_color=THEME.primary,
            hover_color=THEME.primary_hover,
            command=self._pick_audio,
        ).grid(row=0, column=2, pady=(0, 4))
        self.audio_status_label = ctk.CTkLabel(
            body,
            text="",
            text_color=THEME.muted,
            font=ctk.CTkFont(size=10),
            anchor="w",
        )
        self.audio_status_label.grid(row=1, column=1, columnspan=2, pady=(0, 12), sticky="ew")

        ctk.CTkLabel(
            body,
            text="Thư viện ảnh",
            text_color=THEME.text,
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).grid(row=2, column=0, padx=(0, 12), pady=(0, 4), sticky="w")
        self.images_entry = ctk.CTkEntry(
            body,
            placeholder_text="Chọn thư mục ảnh JPG, PNG, WEBP...",
            fg_color=THEME.background,
            border_color=THEME.border,
            height=38,
        )
        images_path = str(self._ui_options.get("images_dir", settings.images_dir))
        if images_path:
            self.images_entry.insert(0, images_path)
        self.images_entry.grid(row=2, column=1, padx=(0, 10), pady=(0, 4), sticky="ew")
        self.images_entry.bind("<FocusOut>", lambda _event: self._refresh_media_status())
        ctk.CTkButton(
            body,
            text="Chọn thư mục",
            width=105,
            height=38,
            fg_color=THEME.primary,
            hover_color=THEME.primary_hover,
            command=self._pick_images,
        ).grid(row=2, column=2, pady=(0, 4))
        self.images_status_label = ctk.CTkLabel(
            body,
            text="",
            text_color=THEME.muted,
            font=ctk.CTkFont(size=10),
            anchor="w",
        )
        self.images_status_label.grid(row=3, column=1, columnspan=2, sticky="ew")

    def _build_output_card(self, master) -> None:
        card = SectionCard(
            master,
            "2 · Đầu ra",
            "Thiết lập nhịp ảnh và tỷ lệ khung hình. Hiệu ứng áp dụng cho mọi ảnh.",
        )
        card.grid(row=0, column=0, padx=(0, 6), sticky="nsew")
        body = card.body
        body.grid_columnconfigure((0, 1), weight=1)

        saved_duration = self._ui_options.get(
            "clip_duration",
            self._ui_options.get("min_clip_duration", settings.clip_duration),
        )
        self.clip_duration = self._labeled_entry(
            body,
            "Thời lượng mỗi ảnh (giây)",
            str(saved_duration),
            row=0,
            column=0,
        )
        effect_coverage = MetricTile(body, "Phạm vi hiệu ứng", "Toàn bộ ảnh")
        effect_coverage.grid(row=0, column=1, padx=(8, 0), sticky="nsew")

        ctk.CTkLabel(
            body,
            text="Độ phân giải",
            text_color=THEME.muted,
            font=ctk.CTkFont(size=11, weight="bold"),
            anchor="w",
        ).grid(row=2, column=0, columnspan=2, pady=(14, 5), sticky="ew")
        self.resolution = ctk.CTkOptionMenu(
            body,
            values=list(RESOLUTIONS),
            fg_color=THEME.surface_alt,
            button_color=THEME.primary,
            button_hover_color=THEME.primary_hover,
            height=38,
        )
        saved_resolution = str(
            self._ui_options.get("resolution", "9:16 · 1080 × 1920")
        )
        self.resolution.set(LEGACY_RESOLUTIONS.get(saved_resolution, saved_resolution))
        self.resolution.grid(row=3, column=0, columnspan=2, sticky="ew")

    def _build_automation_card(self, master) -> None:
        card = SectionCard(
            master,
            "3 · Tự động hóa",
            "Bật hoặc tắt các bước được áp dụng khi tạo draft.",
        )
        card.grid(row=0, column=1, padx=(6, 0), sticky="nsew")
        body = card.body
        body.grid_columnconfigure(0, weight=1)

        self.var_transitions = ctk.BooleanVar(
            value=bool(
                self._ui_options.get("enable_transitions", settings.enable_transitions)
            )
        )
        self.var_keyframes = ctk.BooleanVar(
            value=bool(self._ui_options.get("enable_keyframes", settings.enable_keyframes))
        )
        self.var_draft_enhance = ctk.BooleanVar(
            value=bool(self._ui_options.get("enable_draft_enhance", True))
        )

        switches = [
            ("Thêm chuyển cảnh", self.var_transitions),
            ("Thêm keyframe hình ảnh", self.var_keyframes),
            ("Áp dụng tự động", self.var_draft_enhance),
        ]
        for row, (label, variable) in enumerate(switches):
            ctk.CTkSwitch(
                body,
                text=label,
                variable=variable,
                progress_color=THEME.primary,
                button_hover_color=THEME.primary_hover,
                text_color=THEME.text,
            ).grid(row=row, column=0, pady=6, sticky="w")

    def _labeled_entry(
        self,
        master,
        label: str,
        value: str,
        *,
        row: int,
        column: int,
    ) -> ctk.CTkEntry:
        wrapper = ctk.CTkFrame(master, fg_color="transparent")
        wrapper.grid(row=row, column=column, padx=(0, 8) if column == 0 else (8, 0), sticky="ew")
        wrapper.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            wrapper,
            text=label,
            text_color=THEME.muted,
            font=ctk.CTkFont(size=11, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, pady=(0, 5), sticky="ew")
        entry = ctk.CTkEntry(
            wrapper,
            fg_color=THEME.background,
            border_color=THEME.border,
            height=38,
        )
        entry.insert(0, value)
        entry.grid(row=1, column=0, sticky="ew")
        return entry

    def _build_style_card(
        self,
        master,
        row: int,
        step: int,
        show_preview: bool,
    ) -> None:
        card = SectionCard(
            master,
            f"{step} · Phong cách",
            "Chọn ngẫu nhiên hoặc giới hạn hiệu ứng, chuyển cảnh và keyframe.",
        )
        card.grid(row=row, column=0, pady=(0, 12), sticky="ew")
        ctk.CTkButton(
            card.actions,
            text="Tuỳ chỉnh phong cách",
            width=150,
            fg_color=THEME.primary,
            hover_color=THEME.primary_hover,
            command=lambda: self._open_style_dialog("effect"),
        ).pack(side="left")
        if show_preview:
            self.preview_btn = ctk.CTkButton(
                card.actions,
                text="Xem trước",
                width=95,
                fg_color=THEME.surface_alt,
                hover_color=THEME.border,
                command=self._on_preview,
            )
            self.preview_btn.pack(side="left", padx=(8, 0))

        body = card.body
        body.grid_columnconfigure((0, 1, 2), weight=1, uniform="style_summary")
        for column, group in enumerate(("effect", "transition", "keyframe")):
            button = ctk.CTkButton(
                body,
                text="",
                height=66,
                anchor="w",
                fg_color=THEME.surface_alt,
                hover_color=THEME.border,
                border_width=1,
                border_color=THEME.border,
                text_color=THEME.text,
                font=ctk.CTkFont(size=12, weight="bold"),
                command=lambda selected=group: self._open_style_dialog(selected),
            )
            button.grid(
                row=0,
                column=column,
                padx=(0, 6) if column == 0 else ((6, 0) if column == 2 else 6),
                sticky="ew",
            )
            self._style_summary_buttons[group].append(button)
        self._update_style_summaries()

    def _build_generate_action(self, page) -> None:
        action = ctk.CTkFrame(
            page,
            fg_color=THEME.surface,
            corner_radius=14,
            border_width=1,
            border_color=THEME.border,
        )
        action.grid(row=1, column=0, padx=(0, 8), pady=(12, 0), sticky="ew")
        action.grid_columnconfigure(0, weight=1)

        self.generate_progress_bar = ctk.CTkProgressBar(
            action,
            progress_color=THEME.primary,
            fg_color=THEME.border,
            height=7,
        )
        self.generate_progress_bar.set(0)
        self.generate_progress_bar.grid(
            row=0, column=0, columnspan=3, padx=18, pady=(15, 5), sticky="ew"
        )
        self.generate_progress_text = ctk.CTkLabel(
            action,
            text="Sẵn sàng",
            text_color=THEME.muted,
            font=ctk.CTkFont(size=11),
            anchor="w",
        )
        self.generate_progress_text.grid(row=1, column=0, padx=18, pady=(0, 13), sticky="ew")
        self.generate_validation_label = ctk.CTkLabel(
            action,
            text="",
            text_color=THEME.danger,
            font=ctk.CTkFont(size=11),
            anchor="e",
        )
        self.generate_validation_label.grid(row=1, column=1, columnspan=2, padx=18, pady=(0, 13), sticky="e")

        self.open_capcut_btn = ctk.CTkButton(
            action,
            text="Mở trong CapCut",
            width=155,
            height=46,
            fg_color=THEME.surface_alt,
            hover_color=THEME.border,
            state="disabled",
            command=self._open_in_capcut,
        )
        self.open_capcut_btn.grid(row=2, column=1, padx=(10, 8), pady=(0, 15))
        self.generate_btn = ctk.CTkButton(
            action,
            text="Tạo video tự động",
            width=225,
            height=46,
            fg_color=THEME.primary,
            hover_color=THEME.primary_hover,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._on_generate,
        )
        self.generate_btn.grid(row=2, column=2, padx=(0, 18), pady=(0, 15))

        self._workflow_widgets["generate"] = WorkflowWidgets(
            self.generate_progress_bar,
            self.generate_progress_text,
        )

    def _build_draft_page(self) -> None:
        page = self._new_page("draft")
        page.grid_rowconfigure(1, weight=0)

        scroll = ctk.CTkScrollableFrame(
            page,
            fg_color="transparent",
            scrollbar_button_color=THEME.border,
            scrollbar_button_hover_color=THEME.primary,
        )
        scroll.grid(row=0, column=0, padx=(0, 4), sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)
        self._page_scrolls["draft"] = scroll

        self._build_draft_source_card(scroll)
        self._build_channel_clone_card(scroll)
        self._build_draft_options_card(scroll)
        self._build_style_card(scroll, row=3, step=4, show_preview=False)
        self._build_draft_action(page)

    def _build_draft_source_card(self, master) -> None:
        card = SectionCard(
            master,
            "1 · Dự án nguồn",
            "Ứng dụng tự nhận diện draft CapCut và luôn giữ nguyên bản gốc.",
        )
        card.grid(row=0, column=0, sticky="ew")
        body = card.body
        body.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            body,
            text="Draft nhận diện",
            text_color=THEME.text,
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=(0, 12), pady=(0, 10), sticky="w")
        self.detected_draft_menu = ctk.CTkOptionMenu(
            body,
            values=[NO_DRAFT_OPTION],
            fg_color=THEME.surface_alt,
            button_color=THEME.primary,
            button_hover_color=THEME.primary_hover,
            height=38,
            command=self._select_detected_draft,
        )
        self.detected_draft_menu.grid(row=0, column=1, padx=(0, 8), pady=(0, 10), sticky="ew")
        ctk.CTkButton(
            body,
            text="Quét lại",
            width=90,
            height=38,
            fg_color=THEME.surface_alt,
            hover_color=THEME.border,
            command=self._refresh_detected_drafts,
        ).grid(row=0, column=2, padx=(0, 8), pady=(0, 10))
        ctk.CTkButton(
            body,
            text="Mới nhất",
            width=90,
            height=38,
            fg_color=THEME.surface_alt,
            hover_color=THEME.border,
            command=self._pick_latest_draft,
        ).grid(row=0, column=3, pady=(0, 10))

        ctk.CTkLabel(
            body,
            text="Đường dẫn",
            text_color=THEME.text,
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).grid(row=1, column=0, padx=(0, 12), pady=(0, 10), sticky="w")
        self.draft_entry = ctk.CTkEntry(
            body,
            placeholder_text="Chọn thư mục có draft_content.json...",
            fg_color=THEME.background,
            border_color=THEME.border,
            height=38,
        )
        saved_path = str(self._ui_options.get("existing_draft_dir", ""))
        if saved_path:
            self.draft_entry.insert(0, saved_path)
        self.draft_entry.grid(row=1, column=1, columnspan=2, padx=(0, 8), pady=(0, 10), sticky="ew")
        self.draft_entry.bind("<Return>", lambda _event: self._refresh_draft_metadata())
        self.draft_entry.bind("<FocusOut>", lambda _event: self._refresh_draft_metadata())
        ctk.CTkButton(
            body,
            text="Chọn thư mục",
            width=120,
            height=38,
            fg_color=THEME.primary,
            hover_color=THEME.primary_hover,
            command=self._pick_existing_draft,
        ).grid(row=1, column=3, pady=(0, 10))

        metrics = ctk.CTkFrame(body, fg_color="transparent")
        metrics.grid(row=2, column=0, columnspan=4, pady=(4, 0), sticky="ew")
        metrics.grid_columnconfigure((0, 1, 2), weight=1, uniform="draft_metric")
        self.draft_name_metric = MetricTile(metrics, "Tên dự án")
        self.draft_name_metric.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self.draft_duration_metric = MetricTile(metrics, "Thời lượng")
        self.draft_duration_metric.grid(row=0, column=1, padx=6, sticky="ew")
        self.draft_segments_metric = MetricTile(metrics, "Clip hình ảnh")
        self.draft_segments_metric.grid(row=0, column=2, padx=(6, 0), sticky="ew")

    def _build_channel_clone_card(self, master) -> None:
        card = SectionCard(
            master,
            "2 · Channel Clone Workspace",
            "Tạo nhanh clone theo kênh, mặc định Kênh C cho draft test.",
        )
        card.grid(row=1, column=0, pady=12, sticky="ew")
        body = card.body
        body.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            body,
            text="Kênh clone",
            text_color=THEME.text,
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=(0, 12), pady=(0, 10), sticky="w")
        self.channel_clone_channel = ctk.CTkOptionMenu(
            body,
            values=["Kênh A", "Kênh B", "Kênh C"],
            fg_color=THEME.surface_alt,
            button_color=THEME.primary,
            button_hover_color=THEME.primary_hover,
            height=38,
        )
        self.channel_clone_channel.set(str(self._ui_options.get("channel_clone_channel", "Kênh C")))
        self.channel_clone_channel.grid(row=0, column=1, padx=(0, 8), pady=(0, 10), sticky="ew")

        ctk.CTkLabel(
            body,
            text="Tên draft test",
            text_color=THEME.text,
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).grid(row=1, column=0, padx=(0, 12), pady=(0, 10), sticky="w")
        self.channel_clone_name_entry = ctk.CTkEntry(
            body,
            fg_color=THEME.background,
            border_color=THEME.border,
            height=38,
        )
        self.channel_clone_name_entry.insert(
            0,
            str(self._ui_options.get("channel_clone_draft_name", "draft test")),
        )
        self.channel_clone_name_entry.grid(row=1, column=1, padx=(0, 8), pady=(0, 10), sticky="ew")

        ctk.CTkButton(
            body,
            text="Dò draft Kênh C",
            width=130,
            height=38,
            fg_color=THEME.surface_alt,
            hover_color=THEME.border,
            command=self._select_channel_clone_draft,
        ).grid(row=0, column=2, padx=(0, 8), pady=(0, 10))
        self.channel_clone_btn = ctk.CTkButton(
            body,
            text="Tạo clone Kênh C",
            width=150,
            height=38,
            fg_color=THEME.success,
            hover_color="#22B894",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._on_create_channel_clone,
        )
        self.channel_clone_btn.grid(row=1, column=2, padx=(0, 8), pady=(0, 10))

        self.channel_clone_status = ctk.CTkLabel(
            body,
            text="Kênh C · draft test ready",
            text_color=THEME.success,
            font=ctk.CTkFont(size=11, weight="bold"),
            anchor="w",
        )
        self.channel_clone_status.grid(row=2, column=0, columnspan=3, sticky="ew")

    def _build_draft_options_card(self, master) -> None:
        card = SectionCard(
            master,
            "3 · Cấu hình bản clone",
            "Hiệu ứng được áp dụng cho mọi clip hình ảnh trong bản clone.",
        )
        card.grid(row=2, column=0, pady=12, sticky="ew")
        body = card.body
        body.grid_columnconfigure(0, weight=1)

        switches = ctk.CTkFrame(body, fg_color="transparent")
        switches.grid(row=0, column=0, sticky="ew")
        switches.grid_columnconfigure((0, 1, 2), weight=1, uniform="draft_switch")
        self.var_existing_effects = ctk.BooleanVar(
            value=bool(self._ui_options.get("existing_enable_effects", True))
        )
        self.var_existing_transitions = ctk.BooleanVar(
            value=bool(self._ui_options.get("existing_enable_transitions", True))
        )
        self.var_existing_zoom = ctk.BooleanVar(
            value=bool(self._ui_options.get("existing_enable_zoom", True))
        )
        for column, (label, variable) in enumerate(
            (
                ("Hiệu ứng cho toàn bộ ảnh", self.var_existing_effects),
                ("Thêm chuyển cảnh", self.var_existing_transitions),
                ("Thêm keyframe hình ảnh", self.var_existing_zoom),
            )
        ):
            ctk.CTkSwitch(
                switches,
                text=label,
                variable=variable,
                progress_color=THEME.primary,
                text_color=THEME.text,
            ).grid(row=0, column=column, padx=(0, 8), pady=4, sticky="w")

        note = ctk.CTkFrame(body, fg_color="#10231F", corner_radius=10)
        note.grid(row=1, column=0, pady=(15, 0), sticky="ew")
        ctk.CTkLabel(
            note,
            text=(
                "Bản gốc được giữ nguyên 100%. Bản clone sẽ có tên "
                "<draft>_enhanced_<thời gian>."
            ),
            text_color=THEME.success,
            font=ctk.CTkFont(size=11, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=14, pady=10)

    def _build_draft_action(self, page) -> None:
        action = ctk.CTkFrame(
            page,
            fg_color=THEME.surface,
            corner_radius=14,
            border_width=1,
            border_color=THEME.border,
        )
        action.grid(row=1, column=0, padx=(0, 8), pady=(12, 0), sticky="ew")
        action.grid_columnconfigure(0, weight=1)

        self.enhance_progress_bar = ctk.CTkProgressBar(
            action,
            progress_color=THEME.primary,
            fg_color=THEME.border,
            height=7,
        )
        self.enhance_progress_bar.set(0)
        self.enhance_progress_bar.grid(
            row=0, column=0, columnspan=3, padx=18, pady=(15, 5), sticky="ew"
        )
        self.enhance_progress_text = ctk.CTkLabel(
            action,
            text="Sẵn sàng",
            text_color=THEME.muted,
            font=ctk.CTkFont(size=11),
            anchor="w",
        )
        self.enhance_progress_text.grid(row=1, column=0, padx=18, pady=(0, 13), sticky="ew")
        self.draft_validation_label = ctk.CTkLabel(
            action,
            text="",
            text_color=THEME.danger,
            font=ctk.CTkFont(size=11),
            anchor="e",
        )
        self.draft_validation_label.grid(row=1, column=1, columnspan=2, padx=18, pady=(0, 13), sticky="e")

        self.open_clone_btn = ctk.CTkButton(
            action,
            text="Mở thư mục clone",
            width=165,
            height=46,
            fg_color=THEME.surface_alt,
            hover_color=THEME.border,
            state="disabled",
            command=self._open_clone_folder,
        )
        self.open_clone_btn.grid(row=2, column=1, padx=(10, 8), pady=(0, 15))
        self.enhance_draft_btn = ctk.CTkButton(
            action,
            text="Tạo bản clone đã tối ưu",
            width=235,
            height=46,
            fg_color=THEME.primary,
            hover_color=THEME.primary_hover,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._on_enhance_existing_draft,
        )
        self.enhance_draft_btn.grid(row=2, column=2, padx=(0, 18), pady=(0, 15))

        self._workflow_widgets["draft"] = WorkflowWidgets(
            self.enhance_progress_bar,
            self.enhance_progress_text,
        )

    def _build_activity_page(self) -> None:
        page = self._new_page("activity")
        page.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(
            page,
            fg_color=THEME.surface,
            corner_radius=14,
            border_width=1,
            border_color=THEME.border,
        )
        toolbar.grid(row=0, column=0, pady=(0, 12), sticky="ew")
        toolbar.grid_columnconfigure(1, weight=1)
        self.activity_switch = ctk.CTkSegmentedButton(
            toolbar,
            values=["Tất cả", "Tạo video", "Draft", "Hệ thống"],
            selected_color=THEME.primary,
            selected_hover_color=THEME.primary_hover,
            unselected_color=THEME.surface_alt,
            unselected_hover_color=THEME.border,
            command=self._switch_activity_filter,
        )
        self.activity_switch.set("Tất cả")
        self.activity_switch.grid(row=0, column=0, padx=14, pady=12)
        ctk.CTkButton(
            toolbar,
            text="Sao chép",
            width=95,
            fg_color=THEME.surface_alt,
            hover_color=THEME.border,
            command=self._copy_activity_log,
        ).grid(row=0, column=2, padx=(8, 4), pady=12)
        ctk.CTkButton(
            toolbar,
            text="Xoá màn hình",
            width=110,
            fg_color=THEME.surface_alt,
            hover_color=THEME.border,
            command=self._clear_activity_log,
        ).grid(row=0, column=3, padx=(4, 14), pady=12)

        self.activity_log_box = ctk.CTkTextbox(
            page,
            fg_color=THEME.console,
            border_width=1,
            border_color=THEME.border,
            corner_radius=14,
            text_color="#D7E0EA",
            font=ctk.CTkFont(family="Consolas", size=12),
            wrap="word",
        )
        self.activity_log_box.grid(row=1, column=0, sticky="nsew")
        self.activity_log_box.insert("end", "AutoCapSync Pro · Nhật ký hoạt động\n")
        self.activity_log_box.configure(state="disabled")

    def _build_system_page(self) -> None:
        page = self._new_page("system")
        scroll = ctk.CTkScrollableFrame(
            page,
            fg_color="transparent",
            scrollbar_button_color=THEME.border,
            scrollbar_button_hover_color=THEME.primary,
        )
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)
        self._page_scrolls["system"] = scroll

        status_card = SectionCard(
            scroll,
            "Trạng thái hệ thống",
            "Các dịch vụ cần thiết để tạo và cài draft CapCut.",
        )
        status_card.grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(
            status_card.actions,
            text="Kiểm tra lại",
            width=110,
            fg_color=THEME.primary,
            hover_color=THEME.primary_hover,
            command=self._refresh_system_status,
        ).pack()
        body = status_card.body
        body.grid_columnconfigure(0, weight=1)

        self.backend_system_status = self._status_row(
            body,
            0,
            "Backend CapCut Mate",
            "Đang kiểm tra kết nối cổng 30000...",
            self._repair_backend,
        )
        self.capcut_system_status = self._status_row(
            body,
            1,
            "Thư mục dự án CapCut",
            "Đang tự nhận diện...",
            self._repair_capcut_projects,
        )
        self.api_system_status = self._status_row(
            body,
            2,
            "Địa chỉ API",
            settings.capcut_api_url,
            self._repair_backend,
        )

        library_card = SectionCard(
            scroll,
            "Thư viện phong cách",
            "Dữ liệu khả dụng trong phiên bản hiện tại.",
        )
        library_card.grid(row=1, column=0, pady=12, sticky="ew")
        metrics = library_card.body
        metrics.grid_columnconfigure((0, 1, 2), weight=1, uniform="library")
        for column, (caption, value) in enumerate(
            (
                ("Hiệu ứng", str(len(settings.video_effects))),
                ("Chuyển cảnh", str(len(settings.transitions))),
                ("Keyframe", str(len(KEYFRAME_PRESETS))),
            )
        ):
            tile = MetricTile(metrics, caption, value)
            tile.grid(
                row=0,
                column=column,
                padx=(0, 6) if column == 0 else ((6, 0) if column == 2 else 6),
                sticky="ew",
            )

        about_card = SectionCard(
            scroll,
            "Về AutoCapSync Pro",
            "Quy trình dựng video CapCut tự động, chạy hoàn toàn trên máy.",
        )
        about_card.grid(row=2, column=0, sticky="ew")
        ctk.CTkLabel(
            about_card.body,
            text=(
                "1. Đọc thời lượng audio và quét thư viện ảnh.\n"
                "2. Chia timeline theo Thời lượng mỗi ảnh.\n"
                "3. Phối hiệu ứng, chuyển cảnh và keyframe.\n"
                "4. Tạo draft mới hoặc clone draft có sẵn.\n"
                "5. Mở trong CapCut để chỉnh sửa và xuất video.\n\n"
                "Phụ đề: dùng Smart Captions trong CapCut để tự nhận diện lời nói."
            ),
            text_color=THEME.text,
            font=ctk.CTkFont(size=12),
            justify="left",
            anchor="w",
        ).pack(fill="x")

    def _status_row(
        self,
        master,
        row: int,
        title: str,
        detail: str,
        repair_command: Callable[[], None],
    ) -> SystemStatusWidgets:
        wrapper = ctk.CTkFrame(master, fg_color=THEME.surface_alt, corner_radius=10)
        wrapper.grid(row=row, column=0, pady=5, sticky="ew")
        wrapper.grid_columnconfigure(1, weight=1)
        indicator = ctk.CTkLabel(
            wrapper,
            text="●",
            width=30,
            text_color=THEME.warning,
            font=ctk.CTkFont(size=11),
        )
        indicator.grid(row=0, column=0, padx=(8, 0), pady=11)
        ctk.CTkLabel(
            wrapper,
            text=title,
            text_color=THEME.text,
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).grid(row=0, column=1, padx=8, pady=11, sticky="w")
        detail_label = ctk.CTkLabel(
            wrapper,
            text=detail,
            text_color=THEME.muted,
            font=ctk.CTkFont(size=11),
            anchor="e",
        )
        detail_label.grid(row=0, column=2, padx=12, pady=11, sticky="e")
        repair_button = ctk.CTkButton(
            wrapper,
            text="Sửa chữa",
            width=86,
            height=30,
            fg_color=THEME.primary,
            hover_color=THEME.primary_hover,
            command=repair_command,
        )
        repair_button.grid(row=0, column=3, padx=(0, 10), pady=8)
        repair_button.grid_remove()
        return SystemStatusWidgets(
            indicator=indicator,
            detail=detail_label,
            repair_button=repair_button,
        )

    def _navigate(self, page_key: str) -> None:
        for key, page in self._pages.items():
            if key == page_key:
                page.grid()
                page.tkraise()
            else:
                page.grid_remove()
        for key, button in self._nav_buttons.items():
            selected = key == page_key
            button.configure(
                fg_color=THEME.primary if selected else "transparent",
                hover_color=THEME.primary_hover if selected else THEME.surface_alt,
                text_color="#FFFFFF" if selected else THEME.muted,
            )
        title, subtitle = PAGE_META[page_key]
        self.page_title.configure(text=title)
        self.page_subtitle.configure(text=subtitle)
        if page_key == "activity":
            self._render_activity_log()
        elif page_key in self._page_scrolls:
            scroll = self._page_scrolls[page_key]
            self.after_idle(lambda target=scroll: target._parent_canvas.yview_moveto(0))

    def _open_style_dialog(self, group: str) -> None:
        if self._style_dialog is not None and self._style_dialog.winfo_exists():
            self._style_dialog.group = group
            self._style_dialog.group_switch.set(STYLE_GROUP_LABELS[group])
            self._style_dialog.page = 0
            self._style_dialog._render()
            self._style_dialog.lift()
            self._style_dialog.focus_force()
            return
        self._style_dialog = StylePickerDialog(self, group)

    def _selected_effects_raw(self) -> list[str]:
        return [name for name, variable in self._group_vars["effect"].items() if variable.get()]

    def _selected_transitions_raw(self) -> list[str]:
        return [
            name
            for name, variable in self._group_vars["transition"].items()
            if variable.get()
        ]

    def _selected_keyframes_raw(self) -> list[str]:
        return [key for key, variable in self._keyframe_vars.items() if variable.get()]

    def _selected_effects(self) -> list[str]:
        return self._selected_effects_raw() if self._style_modes["effect"] == MODE_CUSTOM else []

    def _selected_transitions(self) -> list[str]:
        return (
            self._selected_transitions_raw()
            if self._style_modes["transition"] == MODE_CUSTOM
            else []
        )

    def _selected_keyframes(self) -> list[str]:
        return (
            self._selected_keyframes_raw()
            if self._style_modes["keyframe"] == MODE_CUSTOM
            else []
        )

    def _update_style_summaries(self) -> None:
        groups = {
            "effect": (len(self._selected_effects_raw()), len(settings.video_effects)),
            "transition": (
                len(self._selected_transitions_raw()),
                len(settings.transitions),
            ),
            "keyframe": (len(self._selected_keyframes_raw()), len(KEYFRAME_PRESETS)),
        }
        for group, (selected, total) in groups.items():
            if self._style_modes[group] == MODE_RANDOM:
                detail = f"Ngẫu nhiên · {total} khả dụng"
            else:
                detail = f"Tự chọn · {selected}/{total}"
            text = f"{STYLE_GROUP_LABELS[group]}\n{detail}"
            for button in self._style_summary_buttons[group]:
                button.configure(text=text)

    def _pick_audio(self) -> None:
        extensions = " ".join(f"*{extension}" for extension in sorted(AUDIO_EXTENSIONS))
        path = filedialog.askopenfilename(
            title="Chọn file audio",
            filetypes=[("File audio", extensions), ("Tất cả file", "*.*")],
        )
        if not path:
            return
        self.audio_entry.delete(0, "end")
        self.audio_entry.insert(0, path)
        self._refresh_media_status()

    def _pick_images(self) -> None:
        path = filedialog.askdirectory(title="Chọn thư viện ảnh")
        if not path:
            return
        self.images_entry.delete(0, "end")
        self.images_entry.insert(0, path)
        self._refresh_media_status()

    def _refresh_media_status(self) -> None:
        audio = Path(self.audio_entry.get().strip()) if self.audio_entry.get().strip() else None
        if audio and audio.is_file() and audio.suffix.lower() in AUDIO_EXTENSIONS:
            size_mb = audio.stat().st_size / (1024 * 1024)
            self.audio_status_label.configure(
                text=f"Sẵn sàng · {audio.name} · {size_mb:.1f} MB",
                text_color=THEME.success,
            )
        elif audio:
            self.audio_status_label.configure(
                text="Đường dẫn audio không hợp lệ.",
                text_color=THEME.danger,
            )
        else:
            self.audio_status_label.configure(
                text="Chưa chọn file audio.",
                text_color=THEME.muted,
            )

        images_dir = (
            Path(self.images_entry.get().strip()) if self.images_entry.get().strip() else None
        )
        if images_dir and images_dir.is_dir():
            try:
                image_count = sum(
                    1
                    for path in images_dir.rglob("*")
                    if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
                )
            except OSError:
                image_count = 0
            color = THEME.success if image_count else THEME.warning
            self.images_status_label.configure(
                text=f"Đã nhận diện {image_count} ảnh trong thư mục.",
                text_color=color,
            )
        elif images_dir:
            self.images_status_label.configure(
                text="Thư mục ảnh không hợp lệ.",
                text_color=THEME.danger,
            )
        else:
            self.images_status_label.configure(
                text="Chưa chọn thư viện ảnh.",
                text_color=THEME.muted,
            )

    @staticmethod
    def _draft_modified_time(draft_dir: Path) -> float:
        try:
            return (draft_dir / "draft_content.json").stat().st_mtime
        except OSError:
            return 0.0

    def _scan_capcut_drafts(self) -> tuple[Path | None, list[Path]]:
        projects_dir = detect_capcut_projects_dir()
        if not projects_dir or not projects_dir.exists():
            return projects_dir, []
        try:
            drafts = [
                path
                for path in projects_dir.iterdir()
                if path.is_dir()
                and "_backup_" not in path.name.lower()
                and (path / "draft_content.json").is_file()
            ]
        except OSError:
            return projects_dir, []
        drafts.sort(key=self._draft_modified_time, reverse=True)
        return projects_dir, drafts

    def _set_draft_entry(self, draft_dir: Path) -> None:
        self.draft_entry.delete(0, "end")
        self.draft_entry.insert(0, str(draft_dir))
        self._refresh_draft_metadata()
        self._save_ui_options()

    def _scan_workspace_channel_drafts(self, channel: str | None = None) -> list[Path]:
        work_root = Path(__file__).resolve().parent.parent / "work"
        if not work_root.exists():
            return []
        channel_key = (channel or "").strip().lower()
        candidates: list[Path] = []
        for content_path in work_root.glob("human_feedback_analysis/**/draft_content.json"):
            draft_dir = content_path.parent
            path_text = str(draft_dir).lower()
            if "timelines" in path_text:
                continue
            if channel_key and channel_key not in path_text and f"kenh_{channel_key}" not in path_text:
                continue
            candidates.append(draft_dir)
        candidates.sort(key=self._draft_modified_time, reverse=True)
        return candidates

    def _channel_clone_code(self) -> str:
        raw = self.channel_clone_channel.get().strip().upper()
        for code in ("A", "B", "C"):
            if code in raw:
                return code
        return "C"

    def _channel_clone_draft_name(self) -> str:
        return self.channel_clone_name_entry.get().strip() or "draft test"

    def _channel_clone_output_name(self, draft_dir: Path, channel: str) -> str:
        draft_name = self._channel_clone_draft_name().replace(" ", "_")
        return f"{draft_dir.name}_clone_kenh_{channel}_{draft_name}"

    def _select_channel_clone_draft(self, silent: bool = False) -> bool:
        channel = self._channel_clone_code()
        candidates = self._scan_workspace_channel_drafts(channel)
        if not candidates:
            candidates = self._scan_workspace_channel_drafts()
        if not candidates:
            _, detected = self._scan_capcut_drafts()
            candidates = [
                path
                for path in detected
                if channel.lower() in path.name.lower() or f"kenh_{channel.lower()}" in path.name.lower()
            ] or detected
        if not candidates:
            self.channel_clone_status.configure(
                text="Chưa tìm thấy draft test cho Channel Clone.",
                text_color=THEME.danger,
            )
            if not silent:
                self._enqueue_log("[UI] Không tìm thấy draft test cho Channel Clone.", "draft")
            return False
        selected = candidates[0]
        self._set_draft_entry(selected)
        self._refresh_detected_drafts(announce=False)
        self.channel_clone_status.configure(
            text=f"Kênh {channel} · {self._channel_clone_draft_name()} · {selected.name}",
            text_color=THEME.success,
        )
        if not silent:
            self._enqueue_log(f"[UI] Đã chọn draft test Kênh {channel}: {selected}", "draft")
        return True

    def _select_detected_draft(self, selected_label: str) -> None:
        draft_dir = self._detected_drafts.get(selected_label)
        if draft_dir is None:
            return
        self._set_draft_entry(draft_dir)
        self._enqueue_log(f"[UI] Đã chọn draft: {draft_dir}", "draft")

    def _refresh_detected_drafts(self, announce: bool = True) -> None:
        projects_dir, drafts = self._scan_capcut_drafts()
        for workspace_draft in self._scan_workspace_channel_drafts():
            if workspace_draft not in drafts:
                drafts.append(workspace_draft)
        drafts.sort(key=self._draft_modified_time, reverse=True)
        current_text = self.draft_entry.get().strip()
        current_dir = Path(current_text) if current_text else None
        if (
            current_dir is not None
            and (current_dir / "draft_content.json").is_file()
            and current_dir not in drafts
        ):
            drafts.append(current_dir)

        self._detected_drafts.clear()
        selected_label = ""
        for draft_dir in drafts:
            modified = datetime.fromtimestamp(
                self._draft_modified_time(draft_dir)
            ).strftime("%d/%m/%Y %H:%M")
            label = f"{draft_dir.name} · {modified}"
            self._detected_drafts[label] = draft_dir
            if current_dir is not None and draft_dir == current_dir:
                selected_label = label

        if not self._detected_drafts:
            self.detected_draft_menu.configure(values=[NO_DRAFT_OPTION])
            self.detected_draft_menu.set(NO_DRAFT_OPTION)
            self._refresh_draft_metadata()
            if announce:
                self._enqueue_log(
                    "[UI] Không tìm thấy draft CapCut hợp lệ.",
                    "draft",
                )
            return

        labels = list(self._detected_drafts)
        selected_label = selected_label or labels[0]
        self.detected_draft_menu.configure(values=labels)
        self.detected_draft_menu.set(selected_label)
        self._set_draft_entry(self._detected_drafts[selected_label])
        if announce:
            root_text = str(projects_dir) if projects_dir else "thư mục đã chọn thủ công"
            self._enqueue_log(
                f"[UI] Đã nhận diện {len(drafts)} draft từ: {root_text}",
                "draft",
            )

    def _pick_existing_draft(self) -> None:
        path = filedialog.askdirectory(title="Chọn thư mục draft CapCut")
        if not path:
            return
        self._set_draft_entry(Path(path))
        self._refresh_detected_drafts(announce=False)
        self._enqueue_log(f"[UI] Đã chọn draft thủ công: {path}", "draft")

    def _pick_latest_draft(self) -> None:
        projects_dir, candidates = self._scan_capcut_drafts()
        if not projects_dir or not projects_dir.exists():
            self._enqueue_log(
                "[UI] Không tìm thấy thư mục dự án CapCut.",
                "draft",
            )
            return
        if not candidates:
            self._enqueue_log(f"[UI] Không có draft hợp lệ trong: {projects_dir}", "draft")
            return
        latest = candidates[0]
        self._set_draft_entry(latest)
        self._refresh_detected_drafts(announce=False)
        self._enqueue_log(f"[UI] Đã chọn draft mới nhất: {latest}", "draft")

    def _refresh_draft_metadata(self) -> None:
        draft_text = self.draft_entry.get().strip()
        content_path = Path(draft_text) / "draft_content.json" if draft_text else None
        if not content_path or not content_path.is_file():
            self.draft_name_metric.set_value("Chưa chọn", THEME.muted)
            self.draft_duration_metric.set_value("—", THEME.muted)
            self.draft_segments_metric.set_value("—", THEME.muted)
            return
        try:
            content = json.loads(content_path.read_text(encoding="utf-8"))
            duration = int(content.get("duration", 0) or 0) / 1_000_000
            segments = sum(
                len(track.get("segments", []))
                for track in content.get("tracks", [])
                if track.get("type") == "video"
            )
            name = content_path.parent.name
            self.draft_name_metric.set_value(name)
            self.draft_duration_metric.set_value(self._format_duration(duration))
            self.draft_segments_metric.set_value(str(segments))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            self.draft_name_metric.set_value("Draft lỗi", THEME.danger)
            self.draft_duration_metric.set_value("—", THEME.muted)
            self.draft_segments_metric.set_value("—", THEME.muted)

    @staticmethod
    def _format_duration(seconds: float) -> str:
        total = max(0, int(round(seconds)))
        minutes, remaining = divmod(total, 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f"{hours}:{minutes:02d}:{remaining:02d}"
        return f"{minutes}:{remaining:02d}"

    def _enqueue_log(self, message: str, workflow: str | None = None) -> None:
        target = workflow or self._active_workflow
        if target not in {"generate", "draft", "system"}:
            target = "system"
        self._log_queue.put((target, message))

    def _set_progress(self, value: float, label: str) -> None:
        workflow = self._active_workflow
        if workflow not in self._workflow_status:
            workflow = "generate"
        self._workflow_status[workflow].progress = max(0.0, min(1.0, value))
        self._workflow_status[workflow].label = label

    def _poll_log_queue(self) -> None:
        while not self._log_queue.empty():
            workflow, message = self._log_queue.get_nowait()
            timestamp = datetime.now().strftime("%H:%M:%S")
            line = f"[{timestamp}] {message}"
            self._log_history["all"].append(line)
            self._log_history[workflow].append(line)
            if self._activity_filter in {"all", workflow}:
                self._append_activity_line(line)

        for workflow, widgets in self._workflow_widgets.items():
            status = self._workflow_status[workflow]
            widgets.progress_bar.set(status.progress)
            widgets.progress_label.configure(text=status.label)

        if not self._closing:
            self.after(120, self._poll_log_queue)

    def _append_activity_line(self, line: str) -> None:
        self.activity_log_box.configure(state="normal")
        self.activity_log_box.insert("end", line + "\n")
        self.activity_log_box.see("end")
        self.activity_log_box.configure(state="disabled")

    def _switch_activity_filter(self, label: str) -> None:
        mapping = {
            "Tất cả": "all",
            "Tạo video": "generate",
            "Draft": "draft",
            "Hệ thống": "system",
        }
        self._activity_filter = mapping[label]
        self._render_activity_log()

    def _render_activity_log(self) -> None:
        self.activity_log_box.configure(state="normal")
        self.activity_log_box.delete("1.0", "end")
        self.activity_log_box.insert("end", "AutoCapSync Pro · Nhật ký hoạt động\n\n")
        history = self._log_history[self._activity_filter]
        if history:
            self.activity_log_box.insert("end", "\n".join(history) + "\n")
        else:
            self.activity_log_box.insert("end", "Chưa có hoạt động trong nhóm này.\n")
        self.activity_log_box.see("end")
        self.activity_log_box.configure(state="disabled")

    def _copy_activity_log(self) -> None:
        text = self.activity_log_box.get("1.0", "end").strip()
        self.clipboard_clear()
        self.clipboard_append(text)
        self._enqueue_log("[UI] Đã sao chép nhật ký vào clipboard.", "system")

    def _clear_activity_log(self) -> None:
        target = self._activity_filter
        if target == "all":
            for key in self._log_history:
                self._log_history[key].clear()
        else:
            removed = set(self._log_history[target])
            self._log_history[target].clear()
            self._log_history["all"] = [
                line for line in self._log_history["all"] if line not in removed
            ]
        self._render_activity_log()

    def _save_ui_options(self) -> None:
        try:
            settings.save_ui_options(
                {
                    "audio_path": self.audio_entry.get().strip(),
                    "images_dir": self.images_entry.get().strip(),
                    "clip_duration": self.clip_duration.get().strip(),
                    "effects_apply_all": True,
                    "resolution": self.resolution.get(),
                    "enable_transitions": self.var_transitions.get(),
                    "enable_keyframes": self.var_keyframes.get(),
                    "preferred_keyframes": self._selected_keyframes_raw(),
                    "effect_selection_mode": self._style_modes["effect"],
                    "transition_selection_mode": self._style_modes["transition"],
                    "keyframe_selection_mode": self._style_modes["keyframe"],
                    "enable_draft_enhance": self.var_draft_enhance.get(),
                    "capcut_projects_dir_override": settings.capcut_projects_dir,
                    "existing_draft_dir": self.draft_entry.get().strip(),
                    "existing_enable_effects": self.var_existing_effects.get(),
                    "existing_enable_transitions": self.var_existing_transitions.get(),
                    "existing_enable_zoom": self.var_existing_zoom.get(),
                    "channel_clone_channel": self.channel_clone_channel.get(),
                    "channel_clone_draft_name": self.channel_clone_name_entry.get().strip(),
                }
            )
        except Exception:
            pass

    def _collect_options(self) -> GenerateOptions | None:
        audio = self.audio_entry.get().strip()
        images = self.images_entry.get().strip()

        if not audio or not Path(audio).is_file():
            self.generate_validation_label.configure(text="Hãy chọn file audio hợp lệ.")
            self._enqueue_log("[UI] Lỗi: chưa chọn file audio hợp lệ.", "generate")
            return None
        if not images or not Path(images).is_dir():
            self.generate_validation_label.configure(text="Hãy chọn thư viện ảnh hợp lệ.")
            self._enqueue_log("[UI] Lỗi: chưa chọn thư mục ảnh hợp lệ.", "generate")
            return None

        try:
            clip_duration = max(0.1, float(self.clip_duration.get()))
        except ValueError:
            self.generate_validation_label.configure(
                text="Thời lượng mỗi ảnh phải là một số hợp lệ."
            )
            return None

        preferred_effects = self._selected_effects()
        preferred_transitions = self._selected_transitions()
        preferred_keyframes = self._selected_keyframes()
        settings.save_selected_effects(
            self._selected_effects_raw(),
            self._selected_transitions_raw(),
        )
        self._save_ui_options()
        self.generate_validation_label.configure(text="")

        width, height = RESOLUTIONS.get(self.resolution.get(), (1080, 1920))
        self._enqueue_log(
            f"[UI] Phong cách: {self._style_summary_for_log()}",
            "generate",
        )
        return GenerateOptions(
            audio_path=audio,
            images_dir=images,
            clip_duration=clip_duration,
            width=width,
            height=height,
            enable_transitions=self.var_transitions.get(),
            enable_keyframes=self.var_keyframes.get(),
            enable_draft_enhance=self.var_draft_enhance.get(),
            preferred_effects=preferred_effects,
            preferred_transitions=preferred_transitions,
            preferred_keyframes=preferred_keyframes,
        )

    def _style_summary_for_log(self) -> str:
        parts = []
        for group, selected in (
            ("effect", len(self._selected_effects())),
            ("transition", len(self._selected_transitions())),
            ("keyframe", len(self._selected_keyframes())),
        ):
            value = "ngẫu nhiên" if self._style_modes[group] == MODE_RANDOM else str(selected)
            parts.append(f"{STYLE_GROUP_LABELS[group]}={value}")
        return " · ".join(parts)

    def _on_preview(self) -> None:
        if self._is_running:
            return
        images = self.images_entry.get().strip()
        if not images or not Path(images).is_dir():
            self.generate_validation_label.configure(text="Hãy chọn thư viện ảnh để xem trước.")
            self._enqueue_log(
                "[UI] Lỗi: chưa chọn thư mục ảnh hợp lệ để xem trước.",
                "generate",
            )
            return

        settings.save_selected_effects(
            self._selected_effects_raw(),
            self._selected_transitions_raw(),
        )
        self._save_ui_options()
        width, height = RESOLUTIONS.get(self.resolution.get(), (1080, 1920))
        options = GenerateOptions(
            audio_path="",
            images_dir=images,
            width=width,
            height=height,
            enable_transitions=self.var_transitions.get(),
            enable_keyframes=False,
            preferred_effects=self._selected_effects(),
            preferred_transitions=self._selected_transitions(),
            preferred_keyframes=self._selected_keyframes(),
        )

        self._begin_workflow("generate", "Đang dựng bản xem trước...")
        self.preview_btn.configure(text="Đang dựng...")
        self.pipeline.preview_async(options, self._on_done, self._on_error)

    def _on_generate(self) -> None:
        if self._is_running:
            return
        options = self._collect_options()
        if options is None:
            return
        self._begin_workflow("generate", "Đang bắt đầu quy trình...")
        self.generate_btn.configure(text="Đang tạo video...")
        self._enqueue_log("[UI] Bắt đầu quy trình tạo video.", "generate")
        self.pipeline.run_async(options, self._on_done, self._on_error)

    def _on_create_channel_clone(self) -> None:
        if self._is_running:
            return
        if not self.draft_entry.get().strip() and not self._select_channel_clone_draft(silent=True):
            return
        self._on_enhance_existing_draft(channel_context=True)

    def _on_enhance_existing_draft(self, channel_context: bool = False) -> None:
        if self._is_running:
            return
        draft_dir = self.draft_entry.get().strip()
        if not draft_dir or not (Path(draft_dir) / "draft_content.json").is_file():
            self.draft_validation_label.configure(text="Hãy chọn một draft hợp lệ.")
            self._enqueue_log(
                "[UI] Lỗi: hãy chọn đúng thư mục draft có draft_content.json.",
                "draft",
            )
            return
        preferred_effects = self._selected_effects()
        preferred_transitions = self._selected_transitions()
        preferred_keyframes = self._selected_keyframes()
        settings.save_selected_effects(
            self._selected_effects_raw(),
            self._selected_transitions_raw(),
        )
        self._save_ui_options()
        channel = self._channel_clone_code() if channel_context else ""
        clone_name = self._channel_clone_output_name(Path(draft_dir), channel) if channel else ""
        self._active_channel_clone_label = f"Kênh {channel} · {self._channel_clone_draft_name()}" if channel else ""
        if channel_context:
            self.channel_clone_status.configure(
                text=f"Đang tạo clone {self._active_channel_clone_label}...",
                text_color=THEME.warning,
            )
        self.draft_validation_label.configure(text="")
        self._begin_workflow("draft", "Đang nạp bộ xử lý draft...")
        self.enhance_draft_btn.configure(text="Đang tạo clone...")
        self._enqueue_log(f"[UI] Draft nguồn được giữ nguyên: {draft_dir}", "draft")

        def worker() -> None:
            try:
                from core.draft_enhancer import DraftEnhancer, EnhanceDraftOptions

                options = EnhanceDraftOptions(
                    draft_dir=draft_dir,
                    enable_effects=self.var_existing_effects.get(),
                    enable_transitions=self.var_existing_transitions.get(),
                    enable_keyframes=self.var_existing_zoom.get(),
                    preferred_effects=preferred_effects,
                    preferred_transitions=preferred_transitions,
                    preferred_keyframes=preferred_keyframes,
                    channel=channel,
                    clone_name=clone_name,
                )
                result = DraftEnhancer(
                    settings,
                    lambda message: self._enqueue_log(message, "draft"),
                ).enhance(options)
                self.after(0, lambda completed=result: self._on_enhance_done(completed))
            except Exception as exc:
                self._enqueue_log(f"[ERROR] {type(exc).__name__}: {exc}", "draft")
                self.after(0, lambda error=exc: self._on_error(error, "draft"))

        threading.Thread(target=worker, daemon=True).start()

    def _begin_workflow(self, workflow: str, label: str) -> None:
        self._active_workflow = workflow
        self._is_running = True
        self._workflow_status[workflow].progress = 0.02
        self._workflow_status[workflow].label = label
        self.generate_btn.configure(state="disabled")
        self.preview_btn.configure(state="disabled")
        self.enhance_draft_btn.configure(state="disabled")
        if hasattr(self, "channel_clone_btn"):
            self.channel_clone_btn.configure(state="disabled")
        self.open_capcut_btn.configure(state="disabled")

    def _finish_workflow(self, workflow: str) -> None:
        self._is_running = False
        self._active_workflow = "system"
        self.generate_btn.configure(state="normal", text="Tạo video tự động")
        self.preview_btn.configure(state="normal", text="Xem trước")
        self.enhance_draft_btn.configure(state="normal", text="Tạo bản clone đã tối ưu")
        if hasattr(self, "channel_clone_btn"):
            self.channel_clone_btn.configure(state="normal", text="Tạo clone Kênh C")
        if self._last_result is not None:
            self.open_capcut_btn.configure(state="normal")

    def _on_done(self, result: GenerateResult) -> None:
        def update() -> None:
            self._last_result = result
            self._workflow_status["generate"].progress = 1.0
            self._workflow_status["generate"].label = "Hoàn tất"
            self.generate_validation_label.configure(
                text="Video đã được tạo thành công.",
                text_color=THEME.success,
            )
            self._enqueue_log(f"[UI] Hoàn tất · Draft ID: {result.draft.draft_id}", "generate")
            if result.installed_path:
                self._enqueue_log(
                    f"[UI] Đã cài draft vào CapCut: {result.installed_path}",
                    "generate",
                )
            self._finish_workflow("generate")

        self.after(0, update)

    def _on_enhance_done(self, result) -> None:
        self._last_clone_dir = Path(result.enhanced_draft_dir)
        self._workflow_status["draft"].progress = 1.0
        self._workflow_status["draft"].label = "Bản clone đã sẵn sàng"
        self.draft_validation_label.configure(
            text="Đã tạo bản clone thành công.",
            text_color=THEME.success,
        )
        self.open_clone_btn.configure(state="normal")
        if self._active_channel_clone_label and hasattr(self, "channel_clone_status"):
            self.channel_clone_status.configure(
                text=f"{self._active_channel_clone_label} đã sẵn sàng: {self._last_clone_dir.name}",
                text_color=THEME.success,
            )
        self._set_draft_entry(self._last_clone_dir)
        self._refresh_detected_drafts(announce=False)
        self._enqueue_log(
            f"[UI] Draft gốc được giữ nguyên: {result.source_draft_dir}",
            "draft",
        )
        self._enqueue_log(
            f"[UI] Bản clone đã tối ưu: {result.enhanced_draft_dir}",
            "draft",
        )
        self._finish_workflow("draft")

    def _on_error(self, exc: Exception, workflow: str | None = None) -> None:
        def update() -> None:
            target = workflow or (
                self._active_workflow if self._active_workflow in self._workflow_status else "generate"
            )
            self._workflow_status[target].label = "Xử lý thất bại"
            label = self.draft_validation_label if target == "draft" else self.generate_validation_label
            label.configure(text=str(exc), text_color=THEME.danger)
            self._enqueue_log(f"[UI] Thất bại: {exc}", target)
            self._finish_workflow(target)

        self.after(0, update)

    def _open_in_capcut(self) -> None:
        if self._last_result is None:
            return
        result = self._last_result
        self._enqueue_log("[UI] Đang mở CapCut...", "generate")
        if self._launch_capcut_app():
            return
        if result.installed_path and os.path.exists(result.installed_path):
            os.startfile(result.installed_path)  # type: ignore[attr-defined]
            return
        self._enqueue_log(
            "[UI] Không tìm thấy ứng dụng CapCut; hãy mở thư mục draft thủ công.",
            "generate",
        )

    def _open_clone_folder(self) -> None:
        if self._last_clone_dir and self._last_clone_dir.exists():
            os.startfile(str(self._last_clone_dir))  # type: ignore[attr-defined]

    def _launch_capcut_app(self) -> bool:
        candidates = [
            os.path.expandvars(r"%LOCALAPPDATA%\CapCut\Apps\CapCut.exe"),
        ]
        for executable in candidates:
            hit = self._resolve_capcut_exe(executable)
            if not hit:
                continue
            try:
                os.startfile(hit)  # type: ignore[attr-defined]
                return True
            except OSError:
                continue
        return False

    @staticmethod
    def _resolve_capcut_exe(pattern_path: str) -> str | None:
        if os.path.exists(pattern_path):
            return pattern_path
        apps_dir = os.path.dirname(os.path.dirname(pattern_path))
        executable_name = os.path.basename(pattern_path)
        matches = glob.glob(os.path.join(apps_dir, "*", executable_name))
        return sorted(matches)[-1] if matches else None

    @staticmethod
    def _backend_is_ready(timeout: float = 1.5) -> bool:
        parsed = urllib.parse.urlsplit(settings.capcut_api_url)
        openapi_url = f"{parsed.scheme}://{parsed.netloc}/openapi.json"
        try:
            with urllib.request.urlopen(openapi_url, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (OSError, ValueError, json.JSONDecodeError):
            return False
        return payload.get("info", {}).get("title") == "CapCut Mate API"

    @staticmethod
    def _current_capcut_projects_dir() -> Path | None:
        configured = str(settings.capcut_projects_dir).strip()
        if configured:
            configured_path = Path(configured).expanduser()
            if configured_path.exists():
                return configured_path
        return detect_capcut_projects_dir()

    @staticmethod
    def _set_repair_button(status: SystemStatusWidgets, visible: bool) -> None:
        status.repair_button.configure(state="normal", text="Sửa chữa")
        if visible:
            status.repair_button.grid()
        else:
            status.repair_button.grid_remove()

    def _set_repair_running(
        self,
        statuses: tuple[SystemStatusWidgets, ...],
        detail: str,
    ) -> None:
        for status in statuses:
            status.repair_button.grid()
            status.repair_button.configure(state="disabled", text="Đang sửa...")
        statuses[0].detail.configure(text=detail, text_color=THEME.warning)

    def _schedule_ui(self, callback: Callable[[], None]) -> None:
        if self._closing:
            return
        try:
            self.after(0, callback)
        except RuntimeError:
            return

    def _repair_backend(self) -> None:
        statuses = (self.backend_system_status, self.api_system_status)
        self._set_repair_running(statuses, "Đang khởi động lại backend cổng 30000...")
        self.backend_pill.set_status("Backend đang sửa chữa", THEME.warning)
        self._enqueue_log("[REPAIR] Đang sửa chữa Backend CapCut Mate...", "system")

        def worker() -> None:
            error = ""
            try:
                if not self._backend_is_ready():
                    project_root = Path(__file__).resolve().parent.parent
                    backend_root = project_root / "capcut-mate"
                    backend_entry = backend_root / "main.py"
                    backend_python = backend_root / ".venv" / "Scripts" / "python.exe"
                    if not backend_entry.is_file():
                        raise FileNotFoundError(f"Không tìm thấy backend: {backend_entry}")
                    if not backend_python.is_file():
                        backend_python = Path(sys.executable)

                    creation_flags = 0
                    if os.name == "nt":
                        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                        creation_flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                    self._backend_process = subprocess.Popen(
                        [str(backend_python), str(backend_entry)],
                        cwd=str(backend_root),
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=creation_flags,
                    )

                    deadline = time.monotonic() + 20.0
                    while time.monotonic() < deadline:
                        if self._backend_is_ready(timeout=0.8):
                            break
                        if self._backend_process.poll() is not None:
                            raise RuntimeError(
                                "Backend đã dừng ngay sau khi khởi động. "
                                "Hãy kiểm tra môi trường capcut-mate."
                            )
                        time.sleep(0.5)
                    else:
                        raise TimeoutError("Backend chưa sẵn sàng sau 20 giây.")
            except Exception as exc:
                error = str(exc)

            self._schedule_ui(lambda: self._finish_backend_repair(not error, error))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_backend_repair(self, success: bool, error: str) -> None:
        if success:
            self._enqueue_log("[REPAIR] Backend đã hoạt động lại trên cổng 30000.", "system")
            self._refresh_system_status()
            return
        detail = f"Sửa chữa thất bại · {error}"
        self.backend_system_status.indicator.configure(text_color=THEME.danger)
        self.backend_system_status.detail.configure(text=detail, text_color=THEME.danger)
        self.backend_pill.set_status("Backend sửa chữa thất bại", THEME.danger)
        self._set_repair_button(self.backend_system_status, True)
        self._set_repair_button(self.api_system_status, True)
        self._enqueue_log(f"[REPAIR] Backend sửa chữa thất bại: {error}", "system")

    def _repair_capcut_projects(self) -> None:
        status = self.capcut_system_status
        self._set_repair_running((status,), "Đang khôi phục thư mục dự án CapCut...")
        self.capcut_pill.set_status("CapCut đang sửa chữa", THEME.warning)
        self._enqueue_log("[REPAIR] Đang sửa chữa thư mục dự án CapCut...", "system")

        def worker() -> None:
            target: Path | None = None
            configured = str(settings.capcut_projects_dir).strip()
            if configured:
                target = Path(configured).expanduser()
            else:
                local_app_data = os.getenv("LOCALAPPDATA", "").strip()
                if local_app_data:
                    local_root = Path(local_app_data)
                    for product in ("CapCut",):
                        product_root = local_root / product
                        if product_root.exists():
                            target = (
                                product_root
                                / "User Data"
                                / "Projects"
                                / "com.lveditor.draft"
                            )
                            break

            if target is None:
                self._schedule_ui(self._select_capcut_projects_folder)
                return
            try:
                target.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                self._enqueue_log(
                    f"[REPAIR] Không tự tạo được thư mục CapCut: {exc}",
                    "system",
                )
                self._schedule_ui(self._select_capcut_projects_folder)
                return
            self._schedule_ui(lambda: self._finish_capcut_repair(target))

        threading.Thread(target=worker, daemon=True).start()

    def _select_capcut_projects_folder(self) -> None:
        selected = filedialog.askdirectory(
            parent=self,
            title="Chọn thư mục Projects hoặc com.lveditor.draft của CapCut",
            initialdir=os.getenv("LOCALAPPDATA", str(Path.home())),
        )
        if not selected:
            self.capcut_system_status.detail.configure(
                text="Sửa chữa đã hủy · chưa chọn thư mục dự án",
                text_color=THEME.warning,
            )
            self.capcut_pill.set_status("Chưa thấy CapCut", THEME.warning)
            self._set_repair_button(self.capcut_system_status, True)
            self._enqueue_log("[REPAIR] Đã hủy chọn thư mục CapCut.", "system")
            return

        selected_path = Path(selected)
        name = selected_path.name.lower()
        if name == "projects":
            target = selected_path / "com.lveditor.draft"
        elif name == "user data":
            target = selected_path / "Projects" / "com.lveditor.draft"
        elif name == "capcut":
            target = selected_path / "User Data" / "Projects" / "com.lveditor.draft"
        else:
            target = selected_path
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.capcut_system_status.detail.configure(
                text=f"Không tạo được thư mục · {exc}",
                text_color=THEME.danger,
            )
            self._set_repair_button(self.capcut_system_status, True)
            self._enqueue_log(f"[REPAIR] Sửa thư mục CapCut thất bại: {exc}", "system")
            return
        self._finish_capcut_repair(target)

    def _finish_capcut_repair(self, target: Path) -> None:
        settings.capcut_projects_dir = str(target)
        self._ui_options["capcut_projects_dir_override"] = str(target)
        settings.save_ui_options({"capcut_projects_dir_override": str(target)})
        self._enqueue_log(f"[REPAIR] Thư mục dự án CapCut đã sẵn sàng: {target}", "system")
        self._refresh_system_status()

    def _refresh_system_status(self) -> None:
        self.backend_pill.set_status("Backend đang kiểm tra", THEME.warning)
        self.capcut_pill.set_status("CapCut đang kiểm tra", THEME.warning)
        for status in (
            self.backend_system_status,
            self.capcut_system_status,
            self.api_system_status,
        ):
            status.repair_button.grid_remove()

        def worker() -> None:
            parsed = urllib.parse.urlsplit(settings.capcut_api_url)
            backend_ready = self._backend_is_ready()
            backend_detail = f"Không kết nối được · {parsed.netloc}"
            if backend_ready:
                backend_detail = f"Sẵn sàng · {parsed.netloc}"

            projects_dir = self._current_capcut_projects_dir()
            capcut_ready = bool(projects_dir and projects_dir.exists())
            capcut_detail = (
                str(projects_dir)
                if capcut_ready
                else "Không tìm thấy thư mục dự án CapCut"
            )
            if not self._closing:
                try:
                    self.after(
                        0,
                        lambda: self._apply_system_status(
                            backend_ready,
                            backend_detail,
                            capcut_ready,
                            capcut_detail,
                        ),
                    )
                except RuntimeError:
                    return

        threading.Thread(target=worker, daemon=True).start()

    def _apply_system_status(
        self,
        backend_ready: bool,
        backend_detail: str,
        capcut_ready: bool,
        capcut_detail: str,
    ) -> None:
        self.backend_pill.set_status(
            "Backend sẵn sàng" if backend_ready else "Backend ngoại tuyến",
            THEME.success if backend_ready else THEME.danger,
        )
        self.capcut_pill.set_status(
            "CapCut đã nhận diện" if capcut_ready else "Chưa thấy CapCut",
            THEME.success if capcut_ready else THEME.warning,
        )
        self.backend_system_status.indicator.configure(
            text_color=THEME.success if backend_ready else THEME.danger,
        )
        self.backend_system_status.detail.configure(
            text=backend_detail,
            text_color=THEME.success if backend_ready else THEME.danger,
        )
        self.capcut_system_status.indicator.configure(
            text_color=THEME.success if capcut_ready else THEME.warning,
        )
        self.capcut_system_status.detail.configure(
            text=capcut_detail,
            text_color=THEME.success if capcut_ready else THEME.warning,
        )
        self.api_system_status.indicator.configure(
            text_color=THEME.success if backend_ready else THEME.warning,
        )
        self.api_system_status.detail.configure(
            text_color=THEME.muted,
        )
        self._set_repair_button(self.backend_system_status, not backend_ready)
        self._set_repair_button(self.api_system_status, not backend_ready)
        self._set_repair_button(self.capcut_system_status, not capcut_ready)

    def _on_close(self) -> None:
        self._closing = True
        try:
            settings.save_selected_effects(
                self._selected_effects_raw(),
                self._selected_transitions_raw(),
            )
            self._save_ui_options()
        except Exception:
            pass
        if self._style_dialog is not None and self._style_dialog.winfo_exists():
            self._style_dialog.destroy()
        self.destroy()


def launch() -> None:
    app = MainWindow()
    app.mainloop()
