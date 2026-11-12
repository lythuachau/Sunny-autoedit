from __future__ import annotations

import json
import os
import queue
import sqlite3
import threading
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core.jewelry.jobs import JewelryJobs
from core.jewelry.preset_imports import PresetImports
from core.jewelry.queue import JewelryQueue, QueueRequest
from core.jewelry.settings import ConfigurationStore
from core.jewelry.workflow import write_json

from . import jewelry_widgets as w
from .jewelry_intake import IntakePage
from .jewelry_jobs import JobsPage
from .jewelry_project import ProjectPage
from .jewelry_settings import SettingsPage


class JewelryDashboard(ctk.CTkFrame):
    def __init__(self, master, store_root: Path, role: str = "all"):
        super().__init__(master, fg_color=w.BG)
        self.workspace = Path(__file__).resolve().parents[1]
        self.role = role if role in ("content", "editor", "all") else "all"
        self.busy = False
        self.messages = queue.Queue()
        self.rows = {}
        self.signature = None
        self.route = "project"
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.load_store(store_root)
        self.build()
        self.refresh(force=True)
        self.navigate("project")
        self.after(250, self.poll)

    def load_store(self, root):
        self.store_root = root.resolve()
        self.jobs = JewelryJobs(self.store_root)
        self.task_queue = JewelryQueue(self.jobs)
        self.settings = ConfigurationStore(self.store_root)
        self.imports = PresetImports(self.store_root)
        self.configuration = self.settings.load()
        path = self.store_root / "jewelry_form_preferences.json"
        try:
            raw = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
            self.preferences = raw if isinstance(raw, dict) else {}
        except (OSError, ValueError):
            self.preferences = {}
        self.native_template = ctk.StringVar(
            value=str(self.preferences.get("native_template", ""))
        )
        default_theme = (
            "clay-3d"
            if self.role == "content"
            else ("crystal-3d" if self.role == "editor" else "arcade-dark-3d")
        )
        theme_pref_key = f"ui_theme_{self.role}" if self.role in ("content", "editor") else "ui_theme"
        self.ui_theme = str(
            self.preferences.get(theme_pref_key)
            or self.preferences.get("ui_theme")
            or default_theme
        )
        w.set_theme_palette(self.ui_theme)
        self.configure(fg_color=w.BG)

    def build(self):
        sidebar = ctk.CTkFrame(self, fg_color=w.SIDE, corner_radius=0, width=215)
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)
        sidebar.grid_rowconfigure(6, weight=1)
        brand_title = (
            "Content Studio"
            if self.role == "content"
            else ("Editor Studio" if self.role == "editor" else "CapCut Jewelry")
        )
        brand_sub = (
            "SUNNY GEMS · CONTENT UI"
            if self.role == "content"
            else ("SUNNY GEMS · 6 PC" if self.role == "editor" else "SUNNY GEMS STUDIO")
        )
        brand_row = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand_row.grid(row=0, column=0, rowspan=2, sticky="ew", padx=14, pady=(20, 22))
        logo_box = ctk.CTkFrame(
            brand_row,
            fg_color="#0F172A",
            corner_radius=12,
            border_width=2,
            border_color="#E5C93C",
            width=46,
            height=46,
        )
        logo_box.pack(side="left", padx=(0, 10))
        logo_box.pack_propagate(False)
        logo_path = self.workspace / "ui" / "sunny_gems_logo.png"
        if logo_path.is_file():
            try:
                from PIL import Image

                pil_img = Image.open(logo_path)
                self._brand_logo_ctk = ctk.CTkImage(
                    light_image=pil_img, dark_image=pil_img, size=(34, 38)
                )
                ctk.CTkLabel(
                    logo_box, text="", image=self._brand_logo_ctk
                ).place(relx=0.5, rely=0.5, anchor="center")
            except Exception:
                w.label(logo_box, "☀️", size=18, bold=True, color="#E5C93C").place(
                    relx=0.5, rely=0.5, anchor="center"
                )
        else:
            w.label(logo_box, "☀️", size=18, bold=True, color="#E5C93C").place(
                relx=0.5, rely=0.5, anchor="center"
            )
        brand_text_col = ctk.CTkFrame(brand_row, fg_color="transparent")
        brand_text_col.pack(side="left", fill="x", expand=True)
        w.label(brand_text_col, brand_title, size=17, bold=True).pack(
            anchor="w", pady=(2, 0)
        )
        w.label(brand_text_col, brand_sub, size=9, color=w.GOLD).pack(
            anchor="w", pady=(1, 0)
        )
        self.nav = {}
        if self.role == "content":
            nav_items = [
                ("project", "🌸 Content & Rà soát"),
            ]
        elif self.role == "editor":
            nav_items = [
                ("project", "🎬 B-roll & Dựng Auto"),
                ("jobs", "🎞️ Bàn dựng CapCut"),
                ("create", "⚡ Tạo lô nâng cao"),
                ("settings", "⚙️ Thiết lập Hiệu ứng"),
            ]
        else:
            nav_items = [
                ("project", "Project T"),
                ("jobs", "Bàn dựng"),
                ("create", "Tạo lô nâng cao"),
                ("settings", "Thiết lập"),
            ]
        for index, (key, title) in enumerate(nav_items):
            control = w.button(
                sidebar, title, lambda name=key: self.navigate(name), width=180
            )
            control.grid(row=index + 2, column=0, padx=17, pady=6)
            self.nav[key] = control
        safe = w.card(sidebar)
        safe.grid(row=7, column=0, padx=16, pady=20, sticky="ew")
        if self.role == "content":
            w.label(safe, "UI riêng Đội Content", size=12, color=w.JADE, bold=True).pack(
                anchor="w", padx=12, pady=(14, 8)
            )
            w.label(
                safe,
                "1. Đẩy Audio + Kịch bản (20+ bài/ngày).\n2. Bấm Rà soát bằng Codex Login.\n3. Xuất danh sách B-roll cần quay.",
                color=w.MUTED,
                size=11,
                justify="left",
            ).pack(anchor="w", padx=12, pady=(0, 14))
        else:
            w.label(safe, "Anh luôn là người duyệt", size=12, color=w.JADE, bold=True).pack(
                anchor="w", padx=12, pady=(14, 8)
            )
            w.label(
                safe,
                "B-roll trỏ thẳng NAS cố định.\nLưu kép com.lveditor.draft & NAS.\nKhông tự xuất video.",
                color=w.MUTED,
                size=11,
                justify="left",
            ).pack(anchor="w", padx=12, pady=(0, 14))
        content = ctk.CTkFrame(self, fg_color=w.BG, corner_radius=0)
        content.grid(row=0, column=1, sticky="nsew")
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(1, weight=1)
        header = ctk.CTkFrame(content, fg_color=w.SIDE, corner_radius=0, height=56)
        header.grid(row=0, column=0, sticky="ew")
        self.crumb = w.label(
            header, "Không gian làm việc / Project T", color=w.MUTED, size=12
        )
        self.crumb.pack(side="left", padx=22, pady=15)

        theme_bar = ctk.CTkFrame(
            header,
            fg_color=w.SURFACE,
            corner_radius=18,
            border_width=2,
            border_color=w.LINE,
        )
        theme_bar.pack(side="right", padx=16, pady=7)

        for r_key, r_label in (("content", "🌸 UI Content"), ("editor", "🎬 UI Editor")):
            r_active = self.role == r_key
            ctk.CTkButton(
                theme_bar,
                text=r_label,
                command=lambda rk=r_key: self.switch_role_ui(rk),
                width=98,
                height=30,
                corner_radius=12,
                fg_color=w.JADE if r_active else w.RAISED,
                hover_color=w.JADE_HOVER if r_active else w.LINE,
                text_color=w.JADE_TEXT if r_active else w.TEXT,
                border_width=2 if r_active else 1,
                border_color=w.JADE_DARK if r_active else w.LINE,
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            ).pack(side="left", padx=(6 if r_key == "content" else 2, 2), pady=4)

        ctk.CTkButton(
            theme_bar,
            text="🎨",
            command=self.cycle_theme_3d,
            width=34,
            height=32,
            corner_radius=14,
            fg_color=w.JADE,
            hover_color=w.JADE_HOVER,
            text_color=w.JADE_TEXT,
            font=ctk.CTkFont(family="Segoe UI Emoji", size=14, weight="bold"),
        ).pack(side="left", padx=(8, 4), pady=4)
        for t_key in w.THEME_ORDER:
            t_info = w.THEMES_3D[t_key]
            is_active = t_key == w.CURRENT_THEME
            ctk.CTkButton(
                theme_bar,
                text=t_info["icon"],
                command=lambda k=t_key: self.apply_theme_3d(k),
                width=34,
                height=32,
                corner_radius=14,
                fg_color=w.JADE if is_active else w.RAISED,
                hover_color=w.JADE_HOVER if is_active else w.LINE,
                text_color=w.JADE_TEXT if is_active else w.TEXT,
                border_width=2 if is_active else 1,
                border_color=w.JADE_DARK if is_active else w.LINE,
                font=ctk.CTkFont(family="Segoe UI Emoji", size=13, weight="bold"),
            ).pack(side="left", padx=2, pady=4)
        w.label(
            theme_bar,
            w.THEMES_3D[w.CURRENT_THEME]["short"],
            size=11,
            bold=True,
            color=w.JADE,
        ).pack(side="left", padx=(6, 8))
        ctk.CTkButton(
            theme_bar,
            text="🌐 Mở HTML 3D",
            command=self.open_html_3d_studio,
            width=102,
            height=30,
            corner_radius=12,
            fg_color=w.RAISED,
            hover_color=w.LINE,
            text_color=w.TEXT,
            border_width=1,
            border_color=w.LINE,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(side="left", padx=(0, 8), pady=4)
        self.host = ctk.CTkFrame(content, fg_color="transparent")
        self.host.grid(row=1, column=0, sticky="nsew", padx=24, pady=(22, 12))
        self.host.grid_columnconfigure(0, weight=1)
        self.host.grid_rowconfigure(0, weight=1)
        self.pages = {
            "project": ProjectPage(self.host, self),
            "jobs": JobsPage(self.host, self),
            "create": IntakePage(self.host, self),
            "settings": SettingsPage(self.host, self),
        }
        for page in self.pages.values():
            page.grid(row=0, column=0, sticky="nsew")
            page.grid_remove()
        self.progress = ctk.CTkProgressBar(
            content,
            height=3,
            mode="indeterminate",
            progress_color=w.JADE,
            fg_color=w.LINE,
        )
        self.progress.grid(row=2, column=0, sticky="ew", padx=24)
        self.progress.set(0)
        self.status = w.label(
            content,
            "Sẵn sàng · chỉ lưu dự án · không tự xuất",
            color=w.MUTED,
            anchor="w",
            justify="left",
            wraplength=1100,
        )
        self.status.grid(row=3, column=0, sticky="ew", padx=25, pady=(8, 13))

    def navigate(self, name):
        if self.busy:
            return
        if name not in self.nav:
            name = "project"
        for key, page in self.pages.items():
            if key == name:
                page.grid()
            else:
                page.grid_remove()
            if key in self.nav:
                self.nav[key].configure(
                    fg_color=w.JADE_DARK if key == name else w.SIDE, border_width=0
                )
        self.route = name
        role_prefix = (
            "🌸 UI Đội Content / "
            if self.role == "content"
            else ("🎬 UI Đội Editor / " if self.role == "editor" else "Không gian làm việc / ")
        )
        self.crumb.configure(
            text=role_prefix
            + {
                "project": "Project T",
                "jobs": "Bàn dựng",
                "create": "Tạo lô nâng cao",
                "settings": "Thiết lập",
            }[name]
        )
        self.pages[name].show()

    def set_status(self, text, *, error=False):
        self.status.configure(
            text=JewelryJobs._safe_error(ValueError(text)),
            text_color=w.DANGER if error else w.JADE,
        )

    def copy(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.set_status(
            "Đã sao chép yêu cầu. Dán vào chat Codex hiện tại; không cần chuyển JSON thủ công."
        )

    def save_preferences(self, updates):
        allowed = {
            "voice_dir",
            "broll_dir",
            "output_dir",
            "google_sheet_url",
            "sheet_tab",
            "audio_column",
            "script_column",
            "music_path",
            "music_mode",
            "native_template",
            "excluded_audio",
            "project_root",
            "ui_theme",
            "ui_theme_content",
            "ui_theme_editor",
        }
        self.preferences.update(
            {
                key: value
                for key, value in updates.items()
                if key in allowed and isinstance(value, str)
            }
        )
        write_json(self.store_root / "jewelry_form_preferences.json", self.preferences)

    def _restore_project_page_state(
        self, prev_connected_root: str, prev_root_val: str, prev_day_val: str, prev_sku_opts: dict, prev_tax: dict
    ):
        new_proj = self.pages.get("project")
        if not new_proj:
            return
        if prev_root_val:
            new_proj.root.set(prev_root_val)
        if prev_day_val:
            new_proj.day.set(prev_day_val)
        if prev_sku_opts:
            new_proj.sku_options = dict(prev_sku_opts)
            values = list(new_proj.sku_options) or ["Chưa có thư mục SKU"]
            new_proj.sku_menu.configure(values=values)
            new_proj.sku_menu.set(values[0])
        if prev_tax:
            new_proj.taxonomy_data = dict(prev_tax)
            new_proj.refresh_taxonomy_menus()
        if prev_connected_root:
            new_proj.connected_root = prev_connected_root
            new_proj.update_nas_path_preview()
            new_proj.refresh_daily_scan_view()
            new_proj.refresh_metadata_index_view()
            new_proj.refresh_resume_state()
            new_proj.refresh_settings_summary_banner()
            new_proj.refresh_capcut_env_banner()

    def switch_role_ui(self, role_key: str):
        if self.busy or role_key not in ("content", "editor", "all"):
            return
        prev_proj = self.pages.get("project")
        prev_connected_root = getattr(prev_proj, "connected_root", "") if prev_proj else ""
        prev_root_val = prev_proj.root.get() if prev_proj else ""
        prev_day_val = prev_proj.day.get() if prev_proj else ""
        prev_sku_opts = getattr(prev_proj, "sku_options", {}) if prev_proj else {}
        prev_tax = getattr(prev_proj, "taxonomy_data", {}) if prev_proj else {}

        self.role = role_key
        default_theme = (
            "clay-3d"
            if self.role == "content"
            else ("crystal-3d" if self.role == "editor" else self.ui_theme)
        )
        theme_pref_key = f"ui_theme_{self.role}" if self.role in ("content", "editor") else "ui_theme"
        self.ui_theme = str(self.preferences.get(theme_pref_key) or default_theme)
        w.set_theme_palette(self.ui_theme)
        self.configure(fg_color=w.BG)
        for child in list(self.winfo_children()):
            child.destroy()
        self.build()
        self._restore_project_page_state(
            prev_connected_root, prev_root_val, prev_day_val, prev_sku_opts, prev_tax
        )
        self.refresh(force=True)
        self.navigate("project")
        role_title = "🌸 UI Đội Content" if role_key == "content" else "🎬 UI Đội Editor"
        self.set_status(f"Đã chuyển sang {role_title} ({w.THEMES_3D[self.ui_theme]['name']})!")

    def cycle_theme_3d(self):
        self.apply_theme_3d(w.next_theme_key(w.CURRENT_THEME))

    def apply_theme_3d(self, theme_key: str):
        if self.busy:
            return
        prev_route = self.route
        prev_proj = self.pages.get("project")
        prev_connected_root = getattr(prev_proj, "connected_root", "") if prev_proj else ""
        prev_root_val = prev_proj.root.get() if prev_proj else ""
        prev_day_val = prev_proj.day.get() if prev_proj else ""
        prev_sku_opts = getattr(prev_proj, "sku_options", {}) if prev_proj else {}
        prev_tax = getattr(prev_proj, "taxonomy_data", {}) if prev_proj else {}

        self.ui_theme = theme_key
        palette = w.set_theme_palette(theme_key)
        pref_updates = {"ui_theme": theme_key}
        if self.role in ("content", "editor"):
            pref_updates[f"ui_theme_{self.role}"] = theme_key
        self.save_preferences(pref_updates)
        self.configure(fg_color=w.BG)
        for child in list(self.winfo_children()):
            child.destroy()
        self.build()
        self._restore_project_page_state(
            prev_connected_root, prev_root_val, prev_day_val, prev_sku_opts, prev_tax
        )
        self.refresh(force=True)
        self.navigate(prev_route)
        self.set_status(f"Đã đổi giao diện sang {palette['name']}!")

    def open_html_3d_studio(self):
        fname = (
            "content_3d_studio.html"
            if self.role == "content"
            else (
                "editor_3d_studio.html"
                if self.role == "editor"
                else "jewelry_3d_studio.html"
            )
        )
        html_path = self.workspace / "ui" / fname
        if not html_path.is_file():
            html_path = self.workspace / "ui" / "jewelry_3d_studio.html"
        if html_path.is_file():
            webbrowser.open(html_path.as_uri())
            self.set_status(f"Đã mở giao diện 3D HTML Studio: {html_path.name}")

    def run(self, operation, label, callback=None):
        if self.busy:
            return
        self.busy = True
        self.status.configure(text=label, text_color=w.WARNING)
        self.progress.start()
        for control in self.nav.values():
            control.configure(state="disabled")
        self.pages["jobs"].update_actions()

        def worker():
            try:
                self.messages.put((True, operation(), callback))
            except Exception as error:  # noqa: BLE001
                self.messages.put((False, JewelryJobs._safe_error(error), None))

        threading.Thread(target=worker, daemon=True).start()

    def show_queue(self):
        from .jewelry_queue import QueueWindow

        window = getattr(self, "queue_window", None)
        if window is not None and window.winfo_exists():
            window.lift()
        else:
            self.queue_window = QueueWindow(self.winfo_toplevel(), self)

    def enqueue_jobs(self, action, jobs, **options):
        if self.busy or not jobs:
            return
        try:
            waiting = sum(
                item["state"] == "queued"
                for item in self.task_queue.snapshot()["items"]
            )
            if waiting and not messagebox.askyesno(
                "Tiếp tục các mục đang chờ?",
                f"Hàng đợi còn {waiting} bước chưa chạy. Anh muốn thêm {len(jobs)} bước vừa chọn và chạy cả hàng đợi?\nChọn Không để giữ nguyên hàng đợi hiện tại.",
                parent=self,
            ):
                return
            requests = [
                QueueRequest(
                    job_id=job.job_id,
                    expected_revision=job.revision,
                    action=action,
                    **options,
                )
                for job in jobs
            ]
            self.task_queue.add(requests)
        except (OSError, ValueError, sqlite3.Error) as error:
            self.set_status(str(error), error=True)
            return
        self.show_queue()
        self.run_queue()

    def run_queue(self):
        def finished(snapshot):
            attention = sum(item["state"] == "attention" for item in snapshot["items"])
            waiting = sum(item["state"] == "queued" for item in snapshot["items"])
            self.set_status(
                f"Hàng đợi đã lưu · {waiting} mục chờ · {attention} mục cần kiểm tra · chưa xuất",
                error=bool(attention),
            )

        self.run(
            self.task_queue.run,
            "Hàng đợi AUTO đang chạy · có thể dừng sau bước hiện tại",
            finished,
        )

    def poll(self):
        try:
            while True:
                success, result, callback = self.messages.get_nowait()
                self.busy = False
                self.progress.stop()
                self.progress.set(0)
                for control in self.nav.values():
                    control.configure(state="normal")
                self.set_status(
                    "Đã cập nhật; xem trạng thái thực tế" if success else str(result),
                    error=not success,
                )
                self.refresh(force=True)
                if success and callback:
                    callback(result)
        except queue.Empty:
            pass
        except (OSError, ValueError, sqlite3.Error) as error:
            self.set_status(str(error), error=True)
        if not self.busy:
            self.refresh()
            try:
                self.pages["settings"].poll_import()
            except (OSError, ValueError, sqlite3.Error) as error:
                self.set_status(str(error), error=True)
        self.after(1200, self.poll)

    def refresh(self, force=False):
        try:
            jobs = self.jobs.list()
            signature = tuple((job.job_id, job.revision) for job in jobs)
            if not force and signature == self.signature:
                return
            self.signature = signature
            self.rows = {job.job_id: job for job in jobs}
            self.pages["jobs"].refresh()
        except (OSError, ValueError, sqlite3.Error) as error:
            self.set_status(str(error), error=True)

    def switch_store(self):
        if self.busy:
            return
        path = filedialog.askdirectory(parent=self, title="Chọn kho tác vụ")
        if not path:
            return
        if not messagebox.askyesno(
            "Đổi kho tác vụ",
            "Mở kho khác và bỏ các ô chưa lưu? Không di chuyển hoặc xóa dữ liệu kho hiện tại.",
            parent=self,
        ):
            return
        if self.pages["project"].stop_portal(
            on_stopped=lambda: self._switch_store(Path(path))
        ):
            return
        self._switch_store(Path(path))

    def _switch_store(self, path: Path):
        try:
            window = getattr(self, "queue_window", None)
            if window is not None and window.winfo_exists():
                window.close()
            self.load_store(path)
            for page in self.pages.values():
                page.destroy()
            self.rows, self.signature = {}, None
            self.pages = {
                "project": ProjectPage(self.host, self),
                "jobs": JobsPage(self.host, self),
                "create": IntakePage(self.host, self),
                "settings": SettingsPage(self.host, self),
            }
            for page in self.pages.values():
                page.grid(row=0, column=0, sticky="nsew")
                page.grid_remove()
            self.refresh(force=True)
            self.navigate("jobs")
        except (OSError, ValueError, sqlite3.Error) as error:
            self.set_status(str(error), error=True)

    def open_folder(self, path):
        if not self.busy and path.is_dir():
            os.startfile(str(path))


def open_dashboard(
    master=None, store_root: Path | None = None, role: str = "all"
):
    from draft_ai_agent.config import AgentSettings

    ctk.set_appearance_mode("dark")
    window = ctk.CTkToplevel(master) if master else ctk.CTk()
    if role == "content":
        window.title("☀️ Sunny Gems · CapCut Jewelry Content Studio (UI Riêng Đội Content)")
    elif role == "editor":
        window.title("☀️ Sunny Gems · CapCut Jewelry Editor & Auto CapCut Studio (UI Riêng Đội Editor)")
    else:
        window.title("☀️ Sunny Gems · CapCut Jewelry Editing Studio")
    try:
        from tkinter import PhotoImage

        icon_path = Path(__file__).resolve().parents[1] / "ui" / "sunny_gems_logo.png"
        if icon_path.is_file():
            window._sunny_icon = PhotoImage(file=str(icon_path))
            window.iconphoto(False, window._sunny_icon)
    except Exception:
        pass
    width = min(1440, max(900, window.winfo_screenwidth() - 60))
    height = min(960, max(650, window.winfo_screenheight() - 100))
    x = max(0, (window.winfo_screenwidth() - width) // 2)
    y = max(0, (window.winfo_screenheight() - height) // 2)
    window.geometry(f"{width}x{height}+{x}+{y}")
    window.minsize(min(1180, width), min(780, height))
    window.grid_columnconfigure(0, weight=1)
    window.grid_rowconfigure(0, weight=1)
    panel = JewelryDashboard(
        window,
        store_root or AgentSettings().artifact_dir / "agent_jobs",
        role=role,
    )
    panel.grid(row=0, column=0, sticky="nsew")

    def finish_close():
        queue_window = getattr(panel, "queue_window", None)
        if queue_window is not None and queue_window.winfo_exists():
            queue_window.close()
        window.destroy()

    def close():
        if panel.busy:
            messagebox.showinfo(
                "Tác vụ đang chạy",
                "Chờ bước hiện tại hoàn tất để tránh mất trạng thái hoặc gọi API trùng.",
                parent=window,
            )
        else:
            if not panel.pages["project"].stop_portal(
                on_stopped=lambda: window.after_idle(finish_close)
            ):
                finish_close()

    window.protocol("WM_DELETE_WINDOW", close)
    window.jewelry_panel = panel
    if master is None:
        window.mainloop()
    return window
