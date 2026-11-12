from __future__ import annotations

import os
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core.jewelry.capcut_env import (
    check_capcut_environment,
    default_capcut_drafts_dir,
    ensure_or_install_capcut,
)
from core.jewelry.library import ProjectLibrary
from core.jewelry.models import JewelryRequest
from core.jewelry.portal import IntakePortal
from core.jewelry.project import (
    DEFAULT_PROJECT_ROOT,
    DEFAULT_TAXONOMY_OPTIONS,
    LOCAL_ZONE,
    TIKTOK_POLICY_CATEGORIES,
    BrollFileOverride,
    BrollSubmission,
    BrollUploadInterruptedError,
    ContentBatchItem,
    ContentSubmission,
    ProjectT,
    clear_broll_upload_checkpoint,
    load_broll_upload_checkpoint,
    sanitize_folder_segment,
)
from core.jewelry.prompts import daily_scan_prompt
from core.jewelry.transition_pool import transition_options

from . import jewelry_widgets as w

POLICIES = {
    "Ưu tiên cùng ngày · cho phép dùng kho cũ": "prefer_same_day",
    "Chỉ B-roll quay cùng ngày": "same_day",
}

TAB_CONTENT = "1 · Content Upload (Lẻ & Hàng loạt)"
TAB_SCAN = "2 · Rà soát & B-roll Cần Quay (Codex)"
TAB_BROLL = "3 · Editor Upload B-roll lên NAS"
TAB_BATCH = "4 · Kho Metadata & Dựng Auto"


class ProjectPage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=w.BG)
        self.app = app
        self.portal: IntakePortal | None = None
        self.connected_root = ""
        self.checkpoint_path = app.store_root / "broll_upload_checkpoint.json"
        self.broll_files: tuple[str, ...] = ()
        self.per_file_vars: dict[str, dict[str, ctk.StringVar]] = {}
        self.batch_content_rows: list[dict] = []
        self.sku_options: dict[str, str] = {}
        self.taxonomy_data: dict = {
            "colors": list(DEFAULT_TAXONOMY_OPTIONS["colors"]),
            "variants": list(DEFAULT_TAXONOMY_OPTIONS["variants"]),
            "others": list(DEFAULT_TAXONOMY_OPTIONS["others"]),
        }
        self.sku_name = ctk.StringVar()
        self.sku_code = ctk.StringVar()
        self.new_color_var = ctk.StringVar()
        self.new_variant_var = ctk.StringVar()
        self.new_other_var = ctk.StringVar()
        self.packet_vars: dict[str, ctk.BooleanVar] = {}
        self.root = ctk.StringVar(
            value=app.preferences.get("project_root", DEFAULT_PROJECT_ROOT)
        )
        self.day = ctk.StringVar(value=datetime.now(LOCAL_ZONE).date().isoformat())
        self.audio = ctk.StringVar()
        self.author = ctk.StringVar(value="Content Team")
        self.allow_lan = ctk.BooleanVar(value=False)
        self.attributes = {
            "color": ctk.StringVar(value=""),
            "quality": ctk.StringVar(value=""),
            "condition": ctk.StringVar(value=""),
        }
        self.broll_description = ctk.StringVar()
        self.upload_mode = ctk.StringVar(value="cluster")
        self.owner = ctk.StringVar(value="Editor Team")
        self.shoot_time = ctk.StringVar(
            value=datetime.now(LOCAL_ZONE).strftime("%H:%M")
        )
        self.confirmed = ctk.BooleanVar(value=True)
        self.in_place = ctk.BooleanVar(value=False)
        self.policy = ctk.StringVar(value=next(iter(POLICIES)))
        self.external = ctk.BooleanVar(value=False)
        self.output = ctk.StringVar()
        self.music_mode = ctk.StringVar(value="Không dùng nhạc")
        self.music_path = ctk.StringVar()
        self.meta_search = ctk.StringVar()

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        role = getattr(app, "role", "all")
        self.is_content_role = role == "content"
        if role == "content":
            heading_title = "🌸 Content Studio · Đẩy Kịch Bản & Kiểm Tra Vi Phạm TikTok (Codex Login)"
            heading_sub = (
                "Giao diện dành riêng cho Đội Content: 1. Đẩy Audio + Kịch bản (lẻ hoặc hàng loạt 20+ bài/ngày) vào NAS  ·  "
                "2. Khung Kiểm Tra Vi Phạm Nền Tảng TikTok (Codex Login · Chống Đánh Gậy & Gợi Ý Sửa Câu)."
            )
            self.visible_tabs = (TAB_CONTENT, TAB_SCAN)
        elif role == "editor":
            heading_title = "🎬 Editor & Auto CapCut Studio · B-roll NAS & Dựng Tự Động"
            heading_sub = (
                "Giao diện dành riêng cho Đội Editor (6 máy độc lập): 1. Xem Checklist B-roll cần quay  ·  "
                "2. Upload B-roll (Tự lưu danh mục & Auto-Retry/Resume)  ·  3. Ghép Metadata & Dựng dự án CapCut PC."
            )
            self.visible_tabs = (TAB_SCAN, TAB_BROLL, TAB_BATCH)
        else:
            heading_title = "Project T · Quy trình Content → Codex Rà soát → Editor B-roll → Dựng Auto"
            heading_sub = (
                "1. Content đẩy Audio + Kịch bản (20 bài/ngày)  ·  2. Codex Login rà soát B-roll cần quay  ·  "
                "3. Editor upload B-roll theo Sản phẩm/Biến thể/Ngày  ·  4. Đối chiếu Metadata dựng Auto."
            )
            self.visible_tabs = (TAB_CONTENT, TAB_SCAN, TAB_BROLL, TAB_BATCH)

        w.heading(self, heading_title, heading_sub).grid(
            row=0, column=0, sticky="ew", pady=(0, 12)
        )

        top = w.card(self)
        top.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        top.grid_columnconfigure(1, weight=1)
        w.label(top, "Thư mục NAS Project T", bold=True).grid(
            row=0, column=0, padx=14, pady=(12, 8), sticky="w"
        )
        w.entry(top, self.root).grid(row=0, column=1, sticky="ew", padx=8, pady=(12, 8))
        w.button(top, "Chọn", self.choose_root, width=72).grid(
            row=0, column=2, padx=4, pady=(12, 8)
        )
        w.button(
            top, "Kết nối / Khởi tạo NAS", self.connect, primary=True, width=165
        ).grid(row=0, column=3, padx=(6, 14), pady=(12, 8))

        w.label(top, "Ngày làm việc (YYYY-MM-DD)", bold=True).grid(
            row=1, column=0, padx=14, pady=(0, 12), sticky="w"
        )
        day_row = ctk.CTkFrame(top, fg_color="transparent")
        day_row.grid(row=1, column=1, sticky="ew", padx=8, pady=(0, 12))
        w.entry(day_row, self.day, width=135).pack(side="left")
        w.button(
            day_row,
            "Hôm nay",
            lambda: self.set_today(),
            width=85,
        ).pack(side="left", padx=(8, 12))
        self.nas_summary_badge = w.label(
            day_row,
            "Chưa kết nối NAS · Bấm Kết nối / Khởi tạo NAS để nạp danh mục",
            color=w.GOLD,
            size=12,
        )
        self.nas_summary_badge.pack(side="left", padx=6)

        w.button(
            top, "Làm mới toàn bộ", self.refresh_all_views, width=165
        ).grid(row=1, column=3, padx=(6, 14), pady=(0, 8))

        capcut_row = ctk.CTkFrame(top, fg_color=w.SIDE, corner_radius=8)
        if role != "content":
            capcut_row.grid(
                row=2, column=0, columnspan=4, sticky="ew", padx=14, pady=(0, 12)
            )
        self.capcut_env_label = w.label(
            capcut_row,
            "",
            size=12,
            bold=True,
            color=w.JADE,
        )
        self.capcut_env_label.pack(
            side="left", padx=12, pady=7, fill="x", expand=True
        )
        w.button(
            capcut_row,
            "📂 Mở com.lveditor.draft",
            self.open_local_capcut_drafts_dir,
            width=185,
        ).pack(side="right", padx=(4, 10), pady=6)
        w.button(
            capcut_row,
            "⚙️ Kiểm tra / Cài CapCut PC",
            self.check_or_install_capcut_action,
            width=195,
        ).pack(side="right", padx=4, pady=6)
        self.refresh_capcut_env_banner()

        self._hidden_tabs_host = ctk.CTkFrame(self, fg_color="transparent")
        self.tabs = ctk.CTkTabview(
            self, fg_color=w.SURFACE, segmented_button_selected_color=w.JADE_DARK
        )
        self.tabs.grid(row=2, column=0, sticky="nsew")
        for title in self.visible_tabs:
            tab = self.tabs.add(title)
            tab.grid_columnconfigure(0, weight=1)
            tab.grid_rowconfigure(0, weight=1)

        self.build_content()
        self.build_daily_scan()
        self.build_library()
        self.build_batch()

        for var in (
            self.attributes["color"],
            self.attributes["quality"],
            self.attributes["condition"],
            self.day,
        ):
            var.trace_add("write", lambda *_: self.update_nas_path_preview())

    def show(self):
        self.refresh_capcut_env_banner()
        self.refresh_settings_summary_banner()
        self.refresh_resume_state()

    def refresh_capcut_env_banner(self):
        if not hasattr(self, "capcut_env_label"):
            return
        env_info = check_capcut_environment(self.root.get())
        self.capcut_env_label.configure(
            text=env_info["status_text"],
            text_color=w.JADE if env_info["installed"] else w.WARNING,
        )

    def check_or_install_capcut_action(self):
        if self.app.busy:
            return
        res = ensure_or_install_capcut(self.root.get(), auto_launch_installer=True)
        self.refresh_capcut_env_banner()
        self.app.set_status(res["message"], error=not res["installed"] and not res.get("installer_launched"))

    def open_local_capcut_drafts_dir(self):
        drafts_dir = default_capcut_drafts_dir(create=True)
        try:
            if hasattr(os, "startfile"):
                os.startfile(str(drafts_dir))
            self.app.set_status(f"Đã mở thư mục nháp CapCut: {drafts_dir}")
        except OSError as exc:
            self.app.set_status(str(exc), error=True)

    def set_today(self):
        self.day.set(datetime.now(LOCAL_ZONE).date().isoformat())
        if self.connected_root:
            self.refresh_all_views()

    def body(self, tab):
        parent_tab = (
            self.tabs.tab(tab)
            if tab in self.visible_tabs
            else self._hidden_tabs_host
        )
        frame = ctk.CTkScrollableFrame(parent_tab, fg_color="transparent")
        if tab in self.visible_tabs:
            frame.grid(row=0, column=0, sticky="nsew")
            frame.grid_columnconfigure(0, weight=1)
        return frame

    def field(self, parent, text, variable, *, command=None, placeholder=""):
        w.label(parent, text, bold=True).pack(anchor="w", padx=16, pady=(12, 5))
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=16)
        row.grid_columnconfigure(0, weight=1)
        w.entry(row, variable, placeholder_text=placeholder).grid(
            row=0, column=0, sticky="ew"
        )
        if command:
            w.button(row, "Chọn", command, width=80).grid(row=0, column=1, padx=(9, 0))

    # =========================================================================
    # TAB 1: CONTENT UPLOAD (SINGLE & BATCH UP TO 20+ SCRIPTS/DAY)
    # =========================================================================
    def build_content(self):
        body = self.body(TAB_CONTENT)
        batch_card = w.card(body)
        batch_card.pack(fill="x", padx=16, pady=(10, 14))
        w.label(
            batch_card,
            "A · Upload Hàng Loạt Lên NAS (1 ngày 20+ kịch bản & audio)",
            bold=True,
            size=16,
            color=w.JADE,
        ).pack(anchor="w", padx=16, pady=(14, 4))
        w.note(
            batch_card,
            "Chọn nhiều file ghi âm cùng lúc. Có thể ghép tự động với các file .TXT cùng tên hoặc dán/chỉnh kịch bản trực tiếp cho từng audio trước khi đẩy vào 01_NGUỒN/VOICE/<Ngày>.",
        ).pack(anchor="w", padx=16, pady=(0, 10))

        batch_bar = ctk.CTkFrame(batch_card, fg_color="transparent")
        batch_bar.pack(fill="x", padx=16, pady=(0, 10))
        w.button(
            batch_bar,
            "+ Chọn nhiều Audio",
            self.choose_batch_audios,
            primary=True,
            width=165,
        ).pack(side="left", padx=(0, 8))
        w.button(
            batch_bar,
            "📂 Ghép nhanh nhiều file .TXT cùng tên",
            self.pair_batch_txt_files,
            width=255,
        ).pack(side="left", padx=(0, 8))
        w.button(
            batch_bar,
            "Xóa danh sách chờ",
            self.clear_batch_content_rows,
            width=140,
        ).pack(side="left", padx=(0, 12))
        w.label(batch_bar, "Người gửi:", color=w.MUTED).pack(
            side="left", padx=(8, 6)
        )
        w.entry(batch_bar, self.author, width=150).pack(side="left")

        self.batch_rows_frame = ctk.CTkFrame(batch_card, fg_color=w.SIDE, corner_radius=10)
        self.batch_rows_frame.pack(fill="x", padx=16, pady=(0, 10))
        self.render_batch_content_rows()

        batch_footer = ctk.CTkFrame(batch_card, fg_color="transparent")
        batch_footer.pack(fill="x", padx=16, pady=(4, 14))
        w.button(
            batch_footer,
            "🚀 Upload toàn bộ danh sách lên NAS & Chuyển sang Rà soát",
            self.submit_content_batch_action,
            primary=True,
            width=390,
        ).pack(side="left")

        single_card = w.card(body)
        single_card.pack(fill="x", padx=16, pady=(0, 14))
        w.label(
            single_card,
            "B · Gửi Trước Kịch Bản Lên NAS (Kiểm Tra Vi Phạm Trước) & Bổ Sung Audio Sau",
            bold=True,
            size=16,
            color=w.JADE,
        ).pack(anchor="w", padx=16, pady=(14, 4))
        w.note(
            single_card,
            "Có thể gửi trước Kịch bản (để trống ô Audio) lên NAS để kiểm tra vi phạm TikTok & sửa câu chữ chuẩn trước, sau khi thu âm xong mới bổ sung file Audio.",
        ).pack(anchor="w", padx=16, pady=(0, 6))
        self.field(
            single_card,
            "Audio voice-over (Tùy chọn — Để trống nếu gửi trước Kịch bản)",
            self.audio,
            command=self.choose_audio,
            placeholder="Để trống để gửi kịch bản trước, hoặc chọn file .wav / .mp3 / .m4a...",
        )
        w.label(single_card, "Nội dung Kịch bản (Kiểm tra vi phạm TikTok trước khi thu âm)", bold=True).pack(
            anchor="w", padx=16, pady=(12, 6)
        )
        self.script = ctk.CTkTextbox(
            single_card,
            height=125,
            fg_color=w.SIDE,
            border_width=1,
            border_color=w.LINE,
            font=("Segoe UI", 13),
        )
        self.script.pack(fill="x", padx=16)
        actions = ctk.CTkFrame(single_card, fg_color="transparent")
        actions.pack(fill="x", padx=16, pady=14)
        w.button(actions, "📄 Đọc file TXT", self.choose_script).pack(
            side="left", padx=(0, 10)
        )
        w.button(
            actions,
            "⬆️ Gửi Trước Kịch Bản (Hoặc Kèm Audio) Lên NAS",
            self.submit_content,
            primary=True,
            width=310,
        ).pack(side="left", padx=(0, 10))
        w.button(
            actions,
            "🎙️ + Bổ Sung Audio Cho Kịch Bản Trên NAS",
            self.attach_audio_to_nas_dialog,
            width=265,
        ).pack(side="left")

        portal = w.card(body)
        portal.pack(fill="x", padx=16, pady=(0, 16))
        w.label(
            portal,
            "C · Cổng Web LAN cho máy Content khác gửi trực tiếp vào NAS",
            bold=True,
            size=15,
        ).pack(anchor="w", padx=16, pady=(14, 4))
        ctk.CTkCheckBox(
            portal,
            text="Cho phép máy khác trong mạng LAN truy cập · không tự mở firewall",
            variable=self.allow_lan,
            text_color=w.TEXT,
        ).pack(anchor="w", padx=16, pady=6)
        self.portal_label = w.note(
            portal,
            "Cổng đang đóng. Link chỉ nhận nội dung vào NAS, không gọi API hoặc xuất video.",
        )
        self.portal_label.pack(anchor="w", padx=16, pady=4)
        controls = ctk.CTkFrame(portal, fg_color="transparent")
        controls.pack(fill="x", padx=16, pady=(6, 14))
        for text, callback in (
            ("Mở cổng", self.start_portal),
            ("Mở form", self.open_portal),
            ("Copy link cho content", self.copy_portal),
            ("Đóng cổng", self.stop_portal),
        ):
            w.button(controls, text, callback, width=145).pack(side="left", padx=(0, 8))

    def render_batch_content_rows(self):
        for child in self.batch_rows_frame.winfo_children():
            child.destroy()
        if not self.batch_content_rows:
            w.note(
                self.batch_rows_frame,
                "Chưa có file nào trong danh sách chờ hàng loạt. Có thể bấm [📂 Ghép / Chọn nhiều file .TXT] để gửi kịch bản trước, hoặc [+ Chọn nhiều Audio] để bổ sung Audio.",
            ).pack(anchor="w", padx=14, pady=14)
            return
        for idx, row_data in enumerate(self.batch_content_rows):
            box = ctk.CTkFrame(
                self.batch_rows_frame,
                fg_color=w.SURFACE,
                corner_radius=8,
                border_width=1,
                border_color=w.LINE,
            )
            box.pack(fill="x", padx=10, pady=6)
            box.grid_columnconfigure(1, weight=1)
            raw_audio = row_data.get("audio_path") or ""
            label_name = (
                f"🎵 {Path(raw_audio).name}"
                if raw_audio
                else f"📄 {row_data.get('title') or f'Kịch bản {idx + 1}'}.txt (Gửi kịch bản trước)"
            )
            w.label(
                box,
                f"#{idx + 1:02d} · {label_name}",
                bold=True,
                color=w.JADE if raw_audio else w.GOLD,
            ).grid(row=0, column=0, padx=12, pady=(8, 4), sticky="w")
            w.entry(
                box,
                row_data["script_var"],
                placeholder_text="Nội dung kịch bản (hoặc để trống nếu bổ sung Audio vào kịch bản cùng tên trên NAS)...",
            ).grid(row=0, column=1, padx=8, pady=(8, 8), sticky="ew")
            w.button(
                box,
                "Chọn TXT",
                lambda r=row_data: self.choose_row_txt(r),
                width=90,
            ).grid(row=0, column=2, padx=4, pady=8)
            w.button(
                box,
                "Xóa",
                lambda i=idx: self.remove_batch_row(i),
                width=60,
            ).grid(row=0, column=3, padx=(4, 10), pady=8)

    def choose_batch_audios(self):
        paths = filedialog.askopenfilenames(
            parent=self,
            title="Chọn nhiều file Audio voice-over (tối đa 50 bài/lượt)",
            filetypes=[
                (
                    "Audio / video có lời",
                    "*.wav *.mp3 *.m4a *.aac *.flac *.ogg *.mp4 *.mov *.mkv *.webm",
                )
            ],
        )
        if not paths:
            return
        existing = {r.get("audio_path") for r in self.batch_content_rows if r.get("audio_path")}
        for raw_p in paths:
            if raw_p in existing:
                continue
            p = Path(raw_p)
            stem = p.stem.strip().casefold()
            matched_row = next(
                (
                    r
                    for r in self.batch_content_rows
                    if not r.get("audio_path")
                    and str(r.get("title") or "").strip().casefold() == stem
                ),
                None,
            )
            if matched_row is not None:
                matched_row["audio_path"] = raw_p
                continue
            auto_txt = p.with_suffix(".txt")
            initial_script = ""
            if auto_txt.is_file():
                try:
                    initial_script = auto_txt.read_text(encoding="utf-8-sig").strip()
                except OSError:
                    initial_script = ""
            self.batch_content_rows.append(
                {
                    "audio_path": raw_p,
                    "title": p.stem,
                    "script_var": ctk.StringVar(value=initial_script),
                }
            )
        self.render_batch_content_rows()
        self.app.set_status(
            f"Đã nạp {len(self.batch_content_rows)} mục vào danh sách chuẩn bị upload NAS."
        )

    def pair_batch_txt_files(self):
        paths = filedialog.askopenfilenames(
            parent=self,
            title="Chọn các file kịch bản .TXT (Gửi kịch bản trước hoặc ghép với Audio)",
            filetypes=[("Kịch bản TXT", "*.txt")],
        )
        if not paths:
            return
        if not self.batch_content_rows:
            for raw_txt in paths:
                tp = Path(raw_txt)
                try:
                    txt_content = tp.read_text(encoding="utf-8-sig").strip()
                except OSError:
                    txt_content = ""
                self.batch_content_rows.append(
                    {
                        "audio_path": "",
                        "title": tp.stem,
                        "script_var": ctk.StringVar(value=txt_content),
                    }
                )
            self.render_batch_content_rows()
            self.app.set_status(
                f"Đã nạp {len(paths)} file kịch bản .TXT để gửi trước lên NAS kiểm tra vi phạm TikTok!"
            )
            return
        by_stem = {Path(p).stem.casefold(): Path(p) for p in paths}
        matched = 0
        for idx, row_data in enumerate(self.batch_content_rows):
            raw_audio = row_data.get("audio_path") or ""
            stem = (
                Path(raw_audio).stem.casefold()
                if raw_audio
                else str(row_data.get("title") or "").strip().casefold()
            )
            txt_path = by_stem.get(stem)
            if txt_path is None and len(paths) == len(self.batch_content_rows):
                txt_path = Path(paths[idx])
            if txt_path and txt_path.is_file():
                try:
                    row_data["script_var"].set(
                        txt_path.read_text(encoding="utf-8-sig").strip()
                    )
                    matched += 1
                except OSError:
                    continue
        self.app.set_status(f"Đã ghép nội dung kịch bản từ {matched} file TXT.")

    def choose_row_txt(self, row_data: dict):
        label = (
            Path(row_data["audio_path"]).name
            if row_data.get("audio_path")
            else str(row_data.get("title") or "kịch bản")
        )
        value = filedialog.askopenfilename(
            parent=self,
            title="Chọn kịch bản TXT cho " + label,
            filetypes=[("Kịch bản TXT", "*.txt")],
        )
        if value:
            try:
                row_data["script_var"].set(
                    Path(value).read_text(encoding="utf-8-sig").strip()
                )
            except OSError as error:
                self.app.set_status(str(error), error=True)

    def remove_batch_row(self, index: int):
        if 0 <= index < len(self.batch_content_rows):
            self.batch_content_rows.pop(index)
            self.render_batch_content_rows()

    def clear_batch_content_rows(self):
        self.batch_content_rows.clear()
        self.render_batch_content_rows()

    def submit_content_batch_action(self):
        if self.app.busy:
            return
        try:
            project = self.project()
            if not self.batch_content_rows:
                raise ValueError("Danh sách chờ đang trống; hãy chọn file .TXT hoặc file Audio.")
            items = []
            for idx, r in enumerate(self.batch_content_rows):
                sc = r["script_var"].get().strip()
                raw_audio = str(r.get("audio_path") or "").strip()
                title = str(r.get("title") or "").strip()
                if not raw_audio and not sc:
                    raise ValueError(
                        f"Mục #{idx + 1} ({title or 'Kịch bản'}) chưa có nội dung kịch bản."
                    )
                items.append(
                    ContentBatchItem(
                        audio_path=raw_audio,
                        title=title,
                        script=sc,
                        submitted_by=self.author.get().strip(),
                    )
                )
            day = self.day.get().strip()
            author = self.author.get().strip()

            def done(res):
                self.clear_batch_content_rows()
                self.refresh_all_views()
                self.tabs.set(TAB_SCAN)
                self.app.set_status(
                    f"Đã cập nhật thành công {res['count']} hồ sơ Kịch bản / Audio vào NAS ({day}). Đã chuyển sang tab Kiểm tra vi phạm TikTok!"
                )

            self.app.run(
                lambda: project.submit_content_batch(items, day, submitted_by=author),
                f"Đang đẩy {len(items)} hồ sơ Kịch bản / Audio lên NAS 01_NGUỒN/VOICE/{day}...",
                done,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    # =========================================================================
    # TAB 2: DAILY SCRIPT SCAN VIA CODEX LOGIN (TIKTOK COMPLIANCE FOR CONTENT / B-ROLL FOR EDITOR)
    # =========================================================================
    def build_daily_scan(self):
        body = self.body(TAB_SCAN)
        ctrl_card = w.card(body)
        ctrl_card.pack(fill="x", padx=16, pady=(10, 14))
        is_content = getattr(self, "is_content_role", False)
        w.label(
            ctrl_card,
            (
                "Bước 2 · Khung Kiểm Tra Vi Phạm Nền Tảng TikTok (Codex Login · Chống Đánh Gậy)"
                if is_content
                else "Bước 2 · Rà soát Kịch bản bằng Codex Login & Lập Danh sách B-roll Cần Quay"
            ),
            bold=True,
            size=17,
            color=w.JADE,
        ).pack(anchor="w", padx=16, pady=(14, 4))
        w.note(
            ctrl_card,
            (
                "Quét toàn bộ kịch bản đã đẩy lên NAS trong ngày qua Codex Login để bắt các lỗi TikTok & TikTok Shop hay đánh gậy ngành trang sức đá quý (mê tín phong thủy quá đà, chữa bệnh/luân xa, điều hướng ngoài sàn, cam kết 100%, kiểm định khống) và gợi ý câu thay thế an toàn để Content sửa ngay."
                if is_content
                else "Hệ thống chạy qua Codex Login (codex exec, không dùng LLM API ngoài) để đọc toàn bộ kịch bản trong ngày, xác định từng bài có Sản phẩm/Biến thể gì, cần những cảnh B-roll nào và đối chiếu trực tiếp với kho NAS hiện tại."
            ),
        ).pack(anchor="w", padx=16, pady=(0, 12))

        btn_row = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(0, 14))
        w.button(
            btn_row,
            (
                "🛡️✨ Quét Vi Phạm TikTok (Chạy bằng Codex Login)"
                if is_content
                else "🔍 Rà soát kịch bản trong ngày (Chạy bằng Codex Login)"
            ),
            self.run_codex_scan_action,
            primary=True,
            width=360,
        ).pack(side="left", padx=(0, 10))
        w.button(
            btn_row,
            "📋 Copy lệnh cho phiên Codex",
            self.copy_codex_scan_command,
            width=210,
        ).pack(side="left", padx=(0, 10))
        w.button(
            btn_row,
            (
                "🔄 Đọc lại kết quả kiểm tra TikTok"
                if is_content
                else "🔄 Đọc lại bảng & Đối chiếu NAS"
            ),
            self.refresh_daily_scan_view,
            width=240,
        ).pack(side="left")

        kpi_row = ctk.CTkFrame(body, fg_color="transparent")
        kpi_row.pack(fill="x", padx=16, pady=(0, 12))
        self.scan_kpi_labels = []
        kpi_defs = (
            [
                ("TỔNG KỊCH BẢN QUÉT", w.TEXT),
                ("ĐẠT CHUẨN AN TOÀN TIKTOK", w.JADE),
                ("DỄ ĂN GẬY / CẢNH BÁO", w.WARNING),
                ("ĐIỂM AN TOÀN TB (/100)", w.GOLD),
            ]
            if is_content
            else [
                ("TỔNG KỊCH BẢN TRONG NGÀY", w.TEXT),
                ("SẢN PHẨM / MÃ SKU NHẬN DIỆN", w.GOLD),
                ("TỔNG CẢNH B-ROLL CẦN QUAY", w.WARNING),
                ("ĐÃ CÓ SẴN TRONG KHO NAS", w.JADE),
            ]
        )
        for idx, (title, color) in enumerate(kpi_defs):
            kpi_row.grid_columnconfigure(idx, weight=1, uniform="scan_kpi")
            box = w.card(kpi_row)
            box.grid(row=0, column=idx, sticky="ew", padx=(0, 10 if idx < 3 else 0))
            w.label(box, title, size=11, color=w.MUTED, bold=True).pack(
                anchor="w", padx=14, pady=(10, 2)
            )
            val_lbl = w.label(box, "0", size=24, bold=True, color=color)
            val_lbl.pack(anchor="w", padx=14, pady=(0, 10))
            self.scan_kpi_labels.append(val_lbl)

        if is_content:
            policy_card = w.card(body)
            policy_card.pack(fill="x", padx=16, pady=(0, 12))
            w.label(
                policy_card,
                "📚 CẨM NANG 7 NHÓM LỖI VI PHẠM TIKTOK & TIKTOK SHOP ĐÁNH GẬY (NGÀNH TRANG SỨC ĐÁ QUÝ)",
                bold=True,
                size=13,
                color=w.GOLD,
            ).pack(anchor="w", padx=16, pady=(10, 4))
            pol_grid = ctk.CTkFrame(policy_card, fg_color="transparent")
            pol_grid.pack(fill="x", padx=12, pady=(0, 10))
            pol_grid.grid_columnconfigure(0, weight=1)
            pol_grid.grid_columnconfigure(1, weight=1)
            for p_idx, cat in enumerate(TIKTOK_POLICY_CATEGORIES):
                p_cell = ctk.CTkFrame(
                    pol_grid,
                    fg_color=w.SIDE,
                    corner_radius=8,
                    border_width=1,
                    border_color=w.LINE,
                )
                p_cell.grid(
                    row=p_idx // 2,
                    column=p_idx % 2,
                    sticky="nsew",
                    padx=4,
                    pady=3,
                )
                w.label(
                    p_cell,
                    f"{cat.get('category_label', '')}  ·  [{cat.get('severity_label', '')}]",
                    bold=True,
                    size=12,
                    color=w.WARNING if cat.get("severity") == "critical" else w.GOLD,
                    justify="left",
                    wraplength=460,
                ).pack(anchor="w", padx=8, pady=(6, 2))
                safe_ex = ", ".join(cat.get("safe_examples", [])[:2])
                w.label(
                    p_cell,
                    f"✅ Cụm từ an toàn: {safe_ex}",
                    size=11,
                    color=w.JADE,
                    justify="left",
                    wraplength=460,
                ).pack(anchor="w", padx=8, pady=(0, 6))

        self.scan_summary_card = w.card(body)
        self.scan_summary_card.pack(fill="x", padx=16, pady=(0, 12))
        w.label(
            self.scan_summary_card,
            (
                "🛡️ TỔNG HỢP KIỂM TRA VI PHẠM CHÍNH SÁCH TIKTOK TRONG NGÀY"
                if is_content
                else "📋 TỔNG HỢP NHANH CÁC NHÓM B-ROLL ĐỘI EDITOR CẦN QUAY TRONG NGÀY"
            ),
            bold=True,
            size=14,
            color=w.GOLD,
        ).pack(anchor="w", padx=16, pady=(12, 4))
        self.scan_summary_body = ctk.CTkFrame(
            self.scan_summary_card, fg_color="transparent"
        )
        self.scan_summary_body.pack(fill="x", padx=16, pady=(0, 12))
        w.note(
            self.scan_summary_body,
            (
                "Chưa có dữ liệu kiểm tra vi phạm TikTok cho ngày đang chọn. Bấm [🛡️✨ Quét Vi Phạm TikTok (Chạy bằng Codex Login)] ở trên."
                if is_content
                else "Chưa có dữ liệu rà soát cho ngày đang chọn. Bấm [🔍 Rà soát kịch bản trong ngày (Chạy bằng Codex Login)] ở trên."
            ),
        ).pack(anchor="w")

        checklist_header = ctk.CTkFrame(body, fg_color="transparent")
        checklist_header.pack(fill="x", padx=16, pady=(4, 6))
        w.label(
            checklist_header,
            (
                "🛡️ CHI TIẾT LỖI VI PHẠM TIKTOK & BẢN VIẾT LẠI AN TOÀN CHO TỪNG KỊCH BẢN"
                if is_content
                else "🎬 CHI TIẾT TỪNG KỊCH BẢN · SẢN PHẨM & DANH SÁCH B-ROLL CẦN QUAY"
            ),
            bold=True,
            size=16,
        ).pack(side="left")

        self._desktop_card_togglers: list = []
        if is_content:
            btns_box = ctk.CTkFrame(checklist_header, fg_color="transparent")
            btns_box.pack(side="right")
            w.button(
                btns_box,
                "▼ Mở tất cả",
                lambda: self.toggle_all_desktop_scan_cards(True),
                width=110,
            ).pack(side="left", padx=4)
            w.button(
                btns_box,
                "▲ Thu gọn tất cả",
                lambda: self.toggle_all_desktop_scan_cards(False),
                width=130,
            ).pack(side="left")

        self.scan_cards_container = ctk.CTkFrame(body, fg_color="transparent")
        self.scan_cards_container.pack(fill="x", padx=16, pady=(0, 20))

    def toggle_all_desktop_scan_cards(self, expand: bool):
        for toggler in getattr(self, "_desktop_card_togglers", []):
            try:
                toggler(expand)
            except Exception:
                pass

    def run_codex_scan_action(self):
        if self.app.busy:
            return
        try:
            project = self.project()
            day = self.day.get().strip()
            is_content = getattr(self, "is_content_role", False)

            def finished(scan_result):
                self.render_daily_scan(scan_result)
                self.app.set_status(
                    (
                        f"Đã quét vi phạm nền tảng TikTok cho {scan_result.get('total_scripts', 0)} kịch bản ngày {day}!"
                        if is_content
                        else f"Đã rà soát {scan_result.get('total_scripts', 0)} kịch bản ngày {day} bằng Codex Login và cập nhật bảng B-roll cần quay!"
                    )
                )

            self.app.run(
                lambda: project.run_codex_daily_scan(day, allow_fallback=True),
                (
                    f"Đang chạy Codex Login kiểm tra vi phạm chính sách TikTok ngày {day}..."
                    if is_content
                    else f"Đang chạy Codex Login rà soát kịch bản ngày {day} & đối chiếu kho B-roll NAS..."
                ),
                finished,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def copy_codex_scan_command(self):
        try:
            project = self.project()
            day = self.day.get().strip()
            project.daily_scan_context(day)
            prompt = daily_scan_prompt(project.root, day)
            self.app.copy(prompt)
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def refresh_daily_scan_view(self):
        if not self.connected_root:
            return
        try:
            project = self.project()
            day = self.day.get().strip()
            scan = project.load_daily_scan(day)
            self.render_daily_scan(scan)
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def render_daily_scan(self, scan: dict | None):
        for child in self.scan_summary_body.winfo_children():
            child.destroy()
        for child in self.scan_cards_container.winfo_children():
            child.destroy()
        self._desktop_card_togglers = []

        is_content = getattr(self, "is_content_role", False)
        if not scan or not scan.get("items"):
            for lbl in self.scan_kpi_labels:
                lbl.configure(text="0")
            w.note(
                self.scan_summary_body,
                (
                    f"Chưa có kết quả kiểm tra vi phạm TikTok cho ngày {self.day.get()}. Hãy upload kịch bản ở Tab 1 rồi bấm [🛡️✨ Quét Vi Phạm TikTok (Chạy bằng Codex Login)]."
                    if is_content
                    else f"Chưa có kết quả rà soát cho ngày {self.day.get()}. Hãy upload kịch bản ở Tab 1 rồi bấm [🔍 Rà soát kịch bản trong ngày (Chạy bằng Codex Login)]."
                ),
            ).pack(anchor="w")
            return

        items = scan.get("items", [])
        total_scripts = len(items)
        if is_content:
            safe_count = int(
                scan.get(
                    "tiktok_safe_scripts_count",
                    sum(
                        1
                        for item in items
                        if item.get("tiktok_compliance_status") == "safe"
                    ),
                )
            )
            violation_count = int(
                scan.get(
                    "tiktok_flagged_scripts_count",
                    scan.get(
                        "tiktok_violation_scripts_count",
                        max(0, total_scripts - safe_count),
                    ),
                )
            )
            avg_score = int(
                round(
                    sum(int(item.get("tiktok_safety_score", 100)) for item in items)
                    / max(1, total_scripts)
                )
            )
            for lbl, val in zip(
                self.scan_kpi_labels,
                (total_scripts, safe_count, violation_count, avg_score),
            ):
                lbl.configure(text=f"{val:02d}")
        else:
            unique_products = len(
                {
                    (item.get("sku_id") or item.get("product_name", "")).strip()
                    for item in items
                }
            )
            total_shots = sum(len(item.get("required_brolls", [])) for item in items)
            ready_on_nas = sum(
                1 for item in items if item.get("nas_matching_count", 0) > 0
            )
            for lbl, val in zip(
                self.scan_kpi_labels,
                (total_scripts, unique_products, total_shots, ready_on_nas),
            ):
                lbl.configure(text=f"{val:02d}")

        summaries = (
            scan.get("tiktok_summary")
            or scan.get("daily_tiktok_summary")
            or scan.get("daily_shooting_summary", [])
            if is_content
            else scan.get("daily_shooting_summary", [])
        )
        if summaries:
            for line in summaries:
                w.label(
                    self.scan_summary_body,
                    f"•  {line}",
                    color=w.TEXT,
                    size=13,
                    justify="left",
                    wraplength=980,
                ).pack(anchor="w", pady=2)
        else:
            w.note(
                self.scan_summary_body,
                f"Đã quét {total_scripts} kịch bản lúc {scan.get('scanned_at', '')}.",
            ).pack(anchor="w")

        for idx, item in enumerate(items):
            card = w.card(self.scan_cards_container)
            card.pack(fill="x", pady=7)
            head = ctk.CTkFrame(card, fg_color=w.RAISED, corner_radius=10)
            head.pack(fill="x", padx=12, pady=(12, 8))

            left_info = ctk.CTkFrame(head, fg_color="transparent")
            left_info.pack(side="left", fill="x", expand=True, padx=12, pady=10)

            sku_badge = (
                f"[{item['sku_id']}] " if item.get("sku_id") else "[SP mới] "
            )
            title_text = (
                f"Kịch bản #{idx + 1:02d} · {item.get('audio_name', '')}   ➔   💎 {sku_badge}{item.get('product_name', '')}"
            )
            w.label(left_info, title_text, bold=True, size=15, color=w.JADE).pack(
                anchor="w"
            )

            tags = []
            if item.get("color"):
                tags.append(f"🎨 Màu sắc: {item['color']}")
            if item.get("variant"):
                tags.append(f"✨ Biến thể: {item['variant']}")
            if item.get("other_attributes"):
                tags.append(f"📌 Khác: {item['other_attributes']}")
            tag_line = (
                "   |   ".join(tags)
                if tags
                else "Thuộc tính: Tiêu chuẩn / Không ràng buộc riêng"
            )
            w.label(left_info, tag_line, size=12, color=w.GOLD, bold=True).pack(
                anchor="w", pady=(3, 0)
            )

            right_box = ctk.CTkFrame(head, fg_color="transparent")
            right_box.pack(side="right", padx=12, pady=10)
            t_status = item.get("tiktok_compliance_status", "safe")
            t_score = int(item.get("tiktok_safety_score", 100))
            t_label = item.get("tiktok_status_label") or (
                "An toàn TikTok"
                if t_status == "safe"
                else (
                    "Nguy cơ ăn gậy TikTok"
                    if t_status == "violation"
                    else "Cần sửa từ nhạy cảm"
                )
            )
            t_icon = (
                "🟢 "
                if t_status == "safe"
                else ("🔴 " if t_status == "violation" else "🟠 ")
            )
            t_color = w.JADE if t_status == "safe" else w.WARNING
            if is_content:
                w.label(
                    right_box,
                    f"{t_icon}{t_label} · Điểm {t_score}/100",
                    color=t_color,
                    size=13,
                    bold=True,
                ).pack(anchor="e", pady=(0, 6))
                safe_script_txt = item.get("tiktok_safe_script_suggestion", "").strip()
                if safe_script_txt:
                    w.button(
                        right_box,
                        "📋 Copy Bản Sửa An Toàn TikTok",
                        lambda txt=safe_script_txt: self.app.copy(txt),
                        width=235,
                    ).pack(anchor="e")
                details_frame = ctk.CTkFrame(card, fg_color="transparent")
                is_expanded = {"val": (idx == 0)}

                def _make_toggler(df=details_frame, flag=is_expanded):
                    btn_ref = {}
                    def _do_toggle(force_expand: bool | None = None):
                        if force_expand is None:
                            flag["val"] = not flag["val"]
                        else:
                            flag["val"] = force_expand
                        if flag["val"]:
                            df.pack(fill="x", padx=14, pady=(0, 10))
                            if "b" in btn_ref:
                                btn_ref["b"].configure(text="▲ Thu gọn tab")
                        else:
                            df.pack_forget()
                            if "b" in btn_ref:
                                btn_ref["b"].configure(text="▼ Mở xem chi tiết")
                    return _do_toggle, btn_ref

                toggler_fn, b_holder = _make_toggler(details_frame, is_expanded)
                card_t_btn = w.button(
                    right_box,
                    "▲ Thu gọn tab" if is_expanded["val"] else "▼ Mở xem chi tiết",
                    toggler_fn,
                    width=170,
                )
                card_t_btn.pack(anchor="e", pady=(4, 0))
                b_holder["b"] = card_t_btn
                self._desktop_card_togglers.append(toggler_fn)

                if is_expanded["val"]:
                    details_frame.pack(fill="x", padx=14, pady=(0, 10))
            else:
                has_nas = item.get("nas_matching_count", 0) > 0
                status_text = item.get("nas_status") or (
                    f"Đã có {item.get('nas_matching_count', 0)} trong kho"
                    if has_nas
                    else "Chưa có cần quay"
                )
                w.label(
                    right_box,
                    ("🟢 " if has_nas else "🟠 ")
                    + status_text
                    + f"  |  {t_icon}TikTok {t_score}/100",
                    color=w.JADE if has_nas else w.WARNING,
                    size=12,
                    bold=True,
                ).pack(anchor="e", pady=(0, 6))
                w.button(
                    right_box,
                    "🎬 Chọn SP này để Upload B-roll",
                    lambda it=item: self.prefill_broll_from_scan_item(it),
                    width=220,
                ).pack(anchor="e")

            if is_content:
                item_summary_txt = (
                    item.get("tiktok_summary")
                    or f"{t_label} · Điểm an toàn {t_score}/100 · Tóm tắt bài: {item.get('script_summary', '')}"
                )
                w.label(
                    details_frame,
                    f"🛡️ Đánh giá TikTok: {item_summary_txt}",
                    color=t_color,
                    size=12,
                    bold=True,
                    justify="left",
                    wraplength=1020,
                ).pack(anchor="w", padx=4, pady=(0, 6))
                violations = item.get("tiktok_violations", [])
                if violations:
                    v_box = ctk.CTkFrame(details_frame, fg_color=w.SIDE, corner_radius=9)
                    v_box.pack(fill="x", padx=2, pady=(0, 10))
                    w.label(
                        v_box,
                        f"🚨 PHÁT HIỆN {len(violations)} CỤM TỪ VI PHẠM / NHẠY CẢM TIKTOK CẦN THAY THẾ:",
                        size=11,
                        color=w.WARNING,
                        bold=True,
                    ).pack(anchor="w", padx=12, pady=(8, 4))
                    for v_idx, v in enumerate(violations):
                        v_row = ctk.CTkFrame(
                            v_box,
                            fg_color=w.SURFACE,
                            corner_radius=8,
                            border_width=1,
                            border_color=w.LINE,
                        )
                        v_row.pack(fill="x", padx=10, pady=3)
                        sev = v.get("severity", "warning")
                        sev_icon = (
                            "🔴"
                            if sev == "critical"
                            else ("🟠" if sev == "warning" else "🟡")
                        )
                        w.label(
                            v_row,
                            f"{sev_icon} Lỗi #{v_idx + 1} · {v.get('category_label', '')} [{v.get('severity_label', '')}]  —  Cụm từ dính gậy: “{v.get('matched_phrase', '')}”",
                            bold=True,
                            size=12,
                            color=w.WARNING if sev == "critical" else w.GOLD,
                            justify="left",
                            wraplength=960,
                        ).pack(anchor="w", padx=10, pady=(6, 2))
                        w.label(
                            v_row,
                            f"⚠️ Lý do TikTok đánh gậy: {v.get('policy_reason', '')}",
                            size=11,
                            color=w.MUTED,
                            justify="left",
                            wraplength=960,
                        ).pack(anchor="w", padx=10, pady=(0, 2))
                        w.label(
                            v_row,
                            f"✅ Gợi ý viết lại an toàn: {v.get('safe_rewrite', '')}",
                            size=11,
                            color=w.JADE,
                            bold=True,
                            justify="left",
                            wraplength=960,
                        ).pack(anchor="w", padx=10, pady=(0, 6))
                safe_script_txt = item.get("tiktok_safe_script_suggestion", "").strip()
                if safe_script_txt:
                    s_box = ctk.CTkFrame(details_frame, fg_color=w.SIDE, corner_radius=9)
                    s_box.pack(fill="x", padx=2, pady=(0, 12))
                    w.label(
                        s_box,
                        "✨ KỊCH BẢN ĐÃ THAY TỪ AN TOÀN CHỐNG ĐÁNH GẬY TIKTOK:",
                        size=11,
                        color=w.JADE,
                        bold=True,
                    ).pack(anchor="w", padx=12, pady=(8, 2))
                    w.label(
                        s_box,
                        safe_script_txt,
                        size=12,
                        color=w.TEXT,
                        justify="left",
                        wraplength=980,
                    ).pack(anchor="w", padx=12, pady=(0, 8))
                continue

            aud_sec = item.get("audio_duration_sec", 0.0)
            rec_cnt = item.get(
                "recommended_broll_count", len(item.get("required_brolls", []))
            )
            quota_txt = item.get("broll_quota_status") or (
                f"Thời lượng Audio: {aud_sec:.1f}s  ➔  Cần tối thiểu {rec_cnt} cảnh B-roll (3-5s/cảnh) để chạy Auto không thiếu"
            )
            w.label(
                card,
                f"⏱️ {quota_txt}",
                color=w.GOLD,
                size=12,
                bold=True,
                justify="left",
                wraplength=1020,
            ).pack(anchor="w", padx=16, pady=(0, 4))

            w.label(
                card,
                f"Tóm tắt kịch bản: {item.get('script_summary', '')}",
                color=w.MUTED,
                size=12,
                justify="left",
                wraplength=1020,
            ).pack(anchor="w", padx=16, pady=(0, 8))

            shots_box = ctk.CTkFrame(card, fg_color=w.SIDE, corner_radius=9)
            shots_box.pack(fill="x", padx=14, pady=(0, 12))
            shots_list = item.get("required_brolls", [])
            top_bar = ctk.CTkFrame(shots_box, fg_color="transparent")
            top_bar.pack(fill="x", padx=12, pady=(8, 4))
            w.label(
                top_bar,
                f"DANH SÁCH {rec_cnt} CẢNH B-ROLL THEO NHỊP CÂU TỪ (3-5S / CẢNH — LƯỚI GỌN 2 CỘT):",
                size=11,
                color=w.GOLD,
                bold=True,
            ).pack(side="left")

            grid_frame = ctk.CTkFrame(shots_box, fg_color="transparent")
            grid_frame.pack(fill="x", padx=10, pady=(2, 8))
            grid_frame.grid_columnconfigure(0, weight=1)
            grid_frame.grid_columnconfigure(1, weight=1)

            def _populate_shots(limit: int | None = 4):
                for ch in grid_frame.winfo_children():
                    ch.destroy()
                visible = shots_list if limit is None else shots_list[:limit]
                for s_idx, shot in enumerate(visible):
                    prio = shot.get("priority", "high")
                    prio_color = w.WARNING if prio == "high" else w.JADE
                    t_range = shot.get("time_range", "")
                    est_sec = shot.get("estimated_seconds", 4.0)
                    sent_no = shot.get("sentence_index", s_idx + 1)
                    clause_txt = shot.get("script_clause", "")
                    timing_badge = (
                        f"[{t_range} · {est_sec:.1f}s | C{sent_no}] "
                        if t_range
                        else ""
                    )
                    cell = ctk.CTkFrame(
                        grid_frame,
                        fg_color=w.SURFACE,
                        corner_radius=8,
                        border_width=1,
                        border_color=w.LINE,
                    )
                    cell.grid(
                        row=s_idx // 2,
                        column=s_idx % 2,
                        sticky="nsew",
                        padx=4,
                        pady=3,
                    )
                    w.label(
                        cell,
                        f"🎬 Cảnh {s_idx + 1} {timing_badge}· {shot.get('shot_title', '')}",
                        bold=True,
                        color=prio_color,
                        size=12,
                        justify="left",
                        wraplength=460,
                    ).pack(anchor="w", padx=8, pady=(6, 2))
                    if clause_txt:
                        w.label(
                            cell,
                            f"💬 “{clause_txt[:95]}{'...' if len(clause_txt) > 95 else ''}”",
                            color=w.GOLD,
                            size=11,
                            justify="left",
                            wraplength=460,
                        ).pack(anchor="w", padx=8, pady=(0, 2))
                    w.label(
                        cell,
                        f"🎥 {shot.get('shot_description', '')[:120]}",
                        color=w.TEXT,
                        size=11,
                        justify="left",
                        wraplength=460,
                    ).pack(anchor="w", padx=8, pady=(0, 6))

            _populate_shots(limit=4)
            if len(shots_list) > 4:
                state_flag = {"expanded": False}

                def _toggle_more():
                    state_flag["expanded"] = not state_flag["expanded"]
                    _populate_shots(
                        limit=None if state_flag["expanded"] else 4
                    )
                    toggle_btn.configure(
                        text=(
                            "▲ Thu gọn danh sách B-roll"
                            if state_flag["expanded"]
                            else f"▼ Xem đủ {len(shots_list)} nhịp B-roll (3-5s)"
                        )
                    )

                toggle_btn = w.button(
                    top_bar,
                    f"▼ Xem đủ {len(shots_list)} nhịp B-roll (3-5s)",
                    _toggle_more,
                    width=210,
                )
                toggle_btn.pack(side="right")

    def prefill_broll_from_scan_item(self, item: dict):
        sku_id = item.get("sku_id", "").strip().upper()
        prod_name = item.get("product_name", "").strip()
        if sku_id:
            for display, code in self.sku_options.items():
                if code == sku_id:
                    self.sku_menu.set(display)
                    break
        elif prod_name:
            self.sku_name.set(prod_name)
        if item.get("color"):
            self.attributes["color"].set(item["color"])
        if item.get("variant"):
            self.attributes["quality"].set(item["variant"])
        if item.get("other_attributes"):
            self.attributes["condition"].set(item["other_attributes"])
        shots_titles = ", ".join(
            s.get("shot_title", "") for s in item.get("required_brolls", [])[:2]
        )
        if shots_titles:
            self.broll_description.set(
                f"B-roll {prod_name}: {shots_titles}"[:200]
            )
        self.update_nas_path_preview()
        if TAB_BROLL in self.visible_tabs:
            self.tabs.set(TAB_BROLL)
        else:
            self.app.switch_role_ui("editor")
        self.app.set_status(
            f"Đã điền sẵn thông số {sku_id or prod_name} vào Tab Upload B-roll. Hãy chọn video từ máy Editor để đẩy lên NAS!"
        )

    # =========================================================================
    # TAB 3: EDITOR B-ROLL UPLOAD WITH SELF-SAVING TAXONOMY & CLUSTER/PER-VIDEO
    # =========================================================================
    def build_library(self):
        body = self.body(TAB_BROLL)
        tax_card = w.card(body)
        tax_card.pack(fill="x", padx=16, pady=(10, 14))
        w.label(
            tax_card,
            "1 · Chọn Sản phẩm / Màu sắc / Biến thể / Khác (Thêm lần đầu tự lưu cho các lần sau)",
            bold=True,
            size=16,
            color=w.JADE,
        ).pack(anchor="w", padx=16, pady=(14, 4))
        w.note(
            tax_card,
            "Chọn trực tiếp từ danh sách sổ xuống. Nếu có Sản phẩm, Màu sắc, Biến thể hoặc thuộc tính Khác mới, nhập vào ô bên phải và bấm [+ Thêm & Lưu] — hệ thống tự lưu vào NAS để lần sau chỉ việc chọn.",
        ).pack(anchor="w", padx=16, pady=(0, 10))

        # Row 1: Product / SKU
        sku_row = ctk.CTkFrame(tax_card, fg_color="transparent")
        sku_row.pack(fill="x", padx=16, pady=6)
        sku_row.grid_columnconfigure(1, weight=1)
        w.label(sku_row, "Sản phẩm (SKU):", bold=True, width=140, anchor="w").grid(
            row=0, column=0, padx=(0, 8), sticky="w"
        )
        self.sku_menu = ctk.CTkOptionMenu(
            sku_row,
            values=["Kết nối NAS trước"],
            command=lambda _: self.update_nas_path_preview(),
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
            width=300,
        )
        self.sku_menu.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        w.entry(
            sku_row,
            self.sku_name,
            placeholder_text="Tên SP mới (VD: Vòng Cẩm Thạch)",
            width=210,
        ).grid(row=0, column=2, padx=4)
        w.entry(
            sku_row,
            self.sku_code,
            placeholder_text="Mã SKU (trống=tự cấp)",
            width=145,
        ).grid(row=0, column=3, padx=4)
        w.button(
            sku_row,
            "+ Thêm SP",
            self.add_sku,
            primary=True,
            width=110,
        ).grid(row=0, column=4, padx=(6, 0))

        # Row 2: Color (Màu sắc)
        self.color_combo = self._build_taxonomy_row(
            tax_card,
            label_text="Màu sắc:",
            var=self.attributes["color"],
            new_var=self.new_color_var,
            category="colors",
            placeholder="Thêm màu mới (VD: Xanh Dương)...",
        )
        # Row 3: Variant / Quality (Biến thể)
        self.variant_combo = self._build_taxonomy_row(
            tax_card,
            label_text="Biến thể / Hạng:",
            var=self.attributes["quality"],
            new_var=self.new_variant_var,
            category="variants",
            placeholder="Thêm biến thể mới (VD: VIP / Bản Cao Cấp)...",
        )
        # Row 4: Other / Condition (Khác)
        self.other_combo = self._build_taxonomy_row(
            tax_card,
            label_text="Khác / Tình trạng:",
            var=self.attributes["condition"],
            new_var=self.new_other_var,
            category="others",
            placeholder="Thêm mục khác (VD: Không nứt / Hộp nhung)...",
        )

        # Path Preview Banner (Cách A)
        self.path_preview_label = w.label(
            tax_card,
            "📁 Thư mục lưu trên NAS (Cách A): 01_NGUỒN / BROLL / <Sản_Phẩm> / <Biến_Thể> / <Ngày_Upload> /",
            color=w.GOLD,
            size=12,
            bold=True,
        )
        self.path_preview_label.pack(anchor="w", padx=16, pady=(10, 14))

        # Card 2: Video Description, Time & Cluster vs Individual Video Selection
        desc_card = w.card(body)
        desc_card.pack(fill="x", padx=16, pady=(0, 14))
        w.label(
            desc_card,
            "2 · Thông số Mô tả Video & Chế độ Upload (Theo Cụm hoặc Chọn Riêng Từng Video)",
            bold=True,
            size=16,
            color=w.JADE,
        ).pack(anchor="w", padx=16, pady=(14, 6))

        meta_grid = ctk.CTkFrame(desc_card, fg_color="transparent")
        meta_grid.pack(fill="x", padx=16, pady=4)
        meta_grid.grid_columnconfigure(1, weight=1)
        meta_grid.grid_columnconfigure(3, weight=1)

        w.label(meta_grid, "Mô tả chung về cụm video:", bold=True).grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=6
        )
        w.entry(
            meta_grid,
            self.broll_description,
            placeholder_text="VD: Cận cảnh vòng cẩm thạch dưới ánh đèn vàng, đeo trên tay mẫu...",
        ).grid(row=0, column=1, columnspan=3, sticky="ew", pady=6)

        w.label(meta_grid, "Giờ upload / quay (HH:MM):", bold=True).grid(
            row=1, column=0, sticky="w", padx=(0, 8), pady=6
        )
        w.entry(meta_grid, self.shoot_time, width=120).grid(
            row=1, column=1, sticky="w", pady=6
        )
        w.label(meta_grid, "Người upload / xác nhận:", bold=True).grid(
            row=1, column=2, sticky="w", padx=(16, 8), pady=6
        )
        w.entry(meta_grid, self.owner).grid(row=1, column=3, sticky="ew", pady=6)

        mode_row = ctk.CTkFrame(desc_card, fg_color="transparent")
        mode_row.pack(fill="x", padx=16, pady=(8, 6))
        w.label(mode_row, "Chế độ chọn & điền thông số:", bold=True).pack(
            side="left", padx=(0, 12)
        )
        ctk.CTkRadioButton(
            mode_row,
            text="Theo Cụm Video (Dùng chung Sản phẩm, Biến thể & Mô tả trên)",
            variable=self.upload_mode,
            value="cluster",
            command=self.render_selected_broll_files,
            text_color=w.TEXT,
        ).pack(side="left", padx=(0, 18))
        ctk.CTkRadioButton(
            mode_row,
            text="Chọn riêng từng Video (Điền Mô tả / Sản phẩm / Biến thể riêng cho từng file)",
            variable=self.upload_mode,
            value="individual",
            command=self.render_selected_broll_files,
            text_color=w.TEXT,
        ).pack(side="left")

        pick_row = ctk.CTkFrame(desc_card, fg_color="transparent")
        pick_row.pack(fill="x", padx=16, pady=(8, 8))
        w.button(
            pick_row,
            "🎬 Chọn các file Video B-roll từ máy Editor",
            self.choose_broll,
            primary=True,
            width=280,
        ).pack(side="left", padx=(0, 10))
        w.button(
            pick_row,
            "Xóa danh sách video đã chọn",
            self.clear_selected_broll,
            width=190,
        ).pack(side="left", padx=(0, 12))
        self.broll_label = w.note(pick_row, "Chưa chọn video B-roll nào.")
        self.broll_label.pack(side="left")

        self.broll_files_frame = ctk.CTkFrame(
            desc_card, fg_color=w.SIDE, corner_radius=10
        )
        self.broll_files_frame.pack(fill="x", padx=16, pady=(4, 10))
        self.render_selected_broll_files()

        ctk.CTkCheckBox(
            desc_card,
            text="Đăng ký tại chỗ: file đã nằm sẵn trong thư mục SKU trên NAS, không chép lại",
            variable=self.in_place,
            text_color=w.TEXT,
        ).pack(anchor="w", padx=16, pady=4)
        ctk.CTkCheckBox(
            desc_card,
            text="Xác nhận thông số Sản phẩm, Biến thể, Mô tả và Ngày upload để lưu vào file đối chiếu broll_metadata_index.json",
            variable=self.confirmed,
            text_color=w.TEXT,
        ).pack(anchor="w", padx=16, pady=4)

        actions = ctk.CTkFrame(desc_card, fg_color="transparent")
        actions.pack(fill="x", padx=16, pady=(10, 8))
        w.button(
            actions,
            "⬆️ Upload B-roll lên NAS & Cập nhật Metadata Index",
            self.submit_broll,
            primary=True,
            width=330,
        ).pack(side="left", padx=(0, 10))
        self.resume_broll_btn = w.button(
            actions,
            "🔄 Tiếp tục gửi B-roll đang dở (Resume)",
            self.resume_broll_action,
            width=270,
        )
        self.resume_broll_btn.pack(side="left", padx=(0, 10))
        w.button(
            actions,
            "🔄 Quét & Đồng bộ lại Catalog NAS",
            self.scan_library,
            width=220,
        ).pack(side="left")

        self.resume_banner_label = w.label(
            desc_card,
            "",
            color=w.WARNING,
            size=12,
            bold=True,
            justify="left",
            wraplength=980,
        )
        self.resume_banner_label.pack(anchor="w", padx=16, pady=(0, 12))

        self.library_label = w.note(
            body,
            "Video sau khi upload sẽ tự động gom vào 01_NGUỒN/BROLL/<Sản_Phẩm>/<Biến_Thể>/<Ngày_Upload>/ và cập nhật vào 02_DANH_MỤC/broll_metadata_index.json.",
        )
        self.library_label.pack(anchor="w", padx=16, pady=(0, 16))
        self.refresh_resume_state()

    def _build_taxonomy_row(
        self,
        parent,
        *,
        label_text: str,
        var: ctk.StringVar,
        new_var: ctk.StringVar,
        category: str,
        placeholder: str,
    ):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=5)
        row.grid_columnconfigure(1, weight=1)
        w.label(row, label_text, bold=True, width=140, anchor="w").grid(
            row=0, column=0, padx=(0, 8), sticky="w"
        )
        initial_vals = ["(Để trống)", *self.taxonomy_data.get(category, [])]

        def on_select(choice: str):
            var.set("" if choice == "(Để trống)" else choice)
            self.update_nas_path_preview()

        combo = ctk.CTkComboBox(
            row,
            values=initial_vals,
            variable=var,
            command=on_select,
            fg_color=w.SIDE,
            border_color=w.LINE,
            button_color=w.JADE_DARK,
            text_color=w.TEXT,
            height=36,
            width=300,
        )
        combo.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        w.entry(row, new_var, placeholder_text=placeholder, width=360).grid(
            row=0, column=2, columnspan=2, padx=4, sticky="ew"
        )
        w.button(
            row,
            "+ Thêm & Lưu",
            lambda c=category, nv=new_var, tv=var: self.add_taxonomy_item(c, nv, tv),
            width=110,
        ).grid(row=0, column=4, padx=(6, 4))
        w.button(
            row,
            "🗑️ Xóa",
            lambda c=category, tv=var: self.remove_taxonomy_item(c, tv),
            width=76,
        ).grid(row=0, column=5, padx=(2, 0))
        return combo

    def remove_taxonomy_item(self, category: str, target_var: ctk.StringVar):
        if self.app.busy:
            return
        val = target_var.get().strip()
        if not val or val == "(Để trống)":
            self.app.set_status("Hãy chọn một mục trong danh sách trước khi bấm [🗑️ Xóa].", error=True)
            return
        try:
            project = self.project()

            def removed(tax):
                self.taxonomy_data = tax
                self.refresh_taxonomy_menus()
                target_var.set("")
                self.update_nas_path_preview()
                self.app.set_status(
                    f"Đã xóa '{val}' khỏi danh mục {category} trên NAS!"
                )

            self.app.run(
                lambda: project.remove_taxonomy_option(category, val),
                f"Đang xóa '{val}' khỏi taxonomy_options.json trên NAS...",
                removed,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def add_taxonomy_item(
        self, category: str, new_var: ctk.StringVar, target_var: ctk.StringVar
    ):
        if self.app.busy:
            return
        val = new_var.get().strip()
        if not val:
            self.app.set_status("Nhập tên mục mới trước khi bấm [+ Thêm & Lưu].", error=True)
            return
        try:
            project = self.project()

            def saved(tax):
                self.taxonomy_data = tax
                self.refresh_taxonomy_menus()
                target_var.set(val)
                new_var.set("")
                self.update_nas_path_preview()
                self.app.set_status(
                    f"Đã thêm '{val}' vào danh mục {category} trên NAS. Các lần sau chỉ cần chọn trong danh sách!"
                )

            self.app.run(
                lambda: project.add_taxonomy_option(category, val),
                f"Đang lưu mục mới '{val}' vào taxonomy_options.json trên NAS...",
                saved,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def refresh_taxonomy_menus(self):
        for combo, key in (
            (self.color_combo, "colors"),
            (self.variant_combo, "variants"),
            (self.other_combo, "others"),
        ):
            vals = ["(Để trống)", *self.taxonomy_data.get(key, [])]
            combo.configure(values=vals)

    def update_nas_path_preview(self):
        if not hasattr(self, "path_preview_label"):
            return
        sku_label = self.sku_menu.get() if hasattr(self, "sku_menu") else ""
        sku_id = self.sku_options.get(sku_label, "ID_XX_San_Pham")
        raw_attrs = {}
        for k in ("quality", "color", "condition"):
            val = self.attributes[k].get().strip()
            if val and val != "(Để trống)":
                raw_attrs[k] = val
        variant_folder = ProjectT._build_variant_folder_name(raw_attrs)
        day_str = self.day.get().strip() or "YYYY-MM-DD"
        self.path_preview_label.configure(
            text=f"📁 Thư mục lưu trên NAS (Cách A): 01_NGUỒN / BROLL / {sku_id}_... / {variant_folder} / {day_str} / <video.mp4>"
        )

    def render_selected_broll_files(self):
        for child in self.broll_files_frame.winfo_children():
            child.destroy()
        if not self.broll_files:
            w.note(
                self.broll_files_frame,
                "Chưa chọn file video nào. Bấm [🎬 Chọn các file Video B-roll từ máy Editor] để chọn 1 hoặc nhiều cụm video.",
            ).pack(anchor="w", padx=14, pady=12)
            return
        is_individual = self.upload_mode.get() == "individual"
        header_txt = (
            f"Đã chọn {len(self.broll_files)} video · Chế độ CHỌN RIÊNG TỪNG VIDEO (Điền mô tả / biến thể riêng cho từng file):"
            if is_individual
            else f"Đã chọn {len(self.broll_files)} video · Chế độ CỤM VIDEO (Tất cả file dùng chung thông số & mô tả bên trên):"
        )
        w.label(
            self.broll_files_frame, header_txt, bold=True, size=12, color=w.GOLD
        ).pack(anchor="w", padx=12, pady=(10, 4))

        default_sku = self.sku_options.get(self.sku_menu.get(), "")
        default_color = self.attributes["color"].get().strip()
        default_variant = self.attributes["quality"].get().strip()
        default_desc = self.broll_description.get().strip()
        ckpt = load_broll_upload_checkpoint(self.checkpoint_path)
        completed_set = set(ckpt.get("completed_files", [])) if ckpt else set()

        for idx, file_path in enumerate(self.broll_files):
            fname = Path(file_path).name
            is_done = str(Path(file_path).resolve()) in completed_set or str(file_path) in completed_set
            status_prefix = "✓ Đã lên NAS · " if is_done else ("⏳ Chờ gửi · " if completed_set else "")
            if fname not in self.per_file_vars:
                self.per_file_vars[fname] = {
                    "sku_id": ctk.StringVar(value=default_sku),
                    "color": ctk.StringVar(
                        value="" if default_color == "(Để trống)" else default_color
                    ),
                    "quality": ctk.StringVar(
                        value=""
                        if default_variant == "(Để trống)"
                        else default_variant
                    ),
                    "description": ctk.StringVar(value=default_desc),
                }
            row = ctk.CTkFrame(
                self.broll_files_frame,
                fg_color=w.SURFACE,
                corner_radius=8,
                border_width=1,
                border_color=w.LINE,
            )
            row.pack(fill="x", padx=10, pady=4)
            row.grid_columnconfigure(4, weight=1)
            w.label(
                row,
                f"{idx + 1:02d}. {status_prefix}{fname}",
                bold=True,
                color=w.JADE if is_done or not completed_set else w.WARNING,
                width=230,
                anchor="w",
            ).grid(row=0, column=0, padx=10, pady=8, sticky="w")
            if is_individual:
                vars_map = self.per_file_vars[fname]
                w.entry(
                    row,
                    vars_map["sku_id"],
                    placeholder_text="SKU (trống=chung)",
                    width=110,
                ).grid(row=0, column=1, padx=4, pady=6)
                w.entry(
                    row,
                    vars_map["color"],
                    placeholder_text="Màu sắc",
                    width=110,
                ).grid(row=0, column=2, padx=4, pady=6)
                w.entry(
                    row,
                    vars_map["quality"],
                    placeholder_text="Biến thể",
                    width=110,
                ).grid(row=0, column=3, padx=4, pady=6)
                w.entry(
                    row,
                    vars_map["description"],
                    placeholder_text="Mô tả riêng cho video này (VD: Góc cận mặt đá / Đeo trên tay)...",
                ).grid(row=0, column=4, padx=(4, 10), pady=6, sticky="ew")
            else:
                w.label(
                    row,
                    "Dùng chung SKU, Màu sắc, Biến thể & Mô tả của cụm",
                    color=w.MUTED,
                    size=12,
                ).grid(row=0, column=1, columnspan=4, padx=10, pady=8, sticky="w")

    def clear_selected_broll(self):
        self.broll_files = ()
        self.per_file_vars.clear()
        clear_broll_upload_checkpoint(self.checkpoint_path)
        self.broll_label.configure(text="Chưa chọn video B-roll nào.")
        self.render_selected_broll_files()
        self.refresh_resume_state()

    def refresh_resume_state(self):
        ckpt = load_broll_upload_checkpoint(self.checkpoint_path)
        if not hasattr(self, "resume_broll_btn"):
            return
        if ckpt and ckpt.get("pending_files"):
            done_n = len(ckpt.get("completed_files", []))
            pend_n = len(ckpt.get("pending_files", []))
            total_n = len(ckpt.get("all_files", [])) or (done_n + pend_n)
            self.resume_broll_btn.configure(
                state="normal",
                text=f"🔄 Tiếp tục gửi {pend_n}/{total_n} video còn lại (Resume)",
            )
            err_hint = f" · {ckpt.get('last_error', '')}" if ckpt.get("last_error") else ""
            self.resume_banner_label.configure(
                text=f"⚠️ Có phiên upload đang dở (Đã lưu an toàn {done_n}/{total_n} video lên NAS, còn {pend_n} video chờ gửi tiếp){err_hint}"
            )
            if not self.broll_files:
                existing_files = [
                    p for p in ckpt.get("all_files", []) if Path(p).is_file()
                ]
                if existing_files:
                    self.broll_files = tuple(existing_files)
                    sub = ckpt.get("submission", {})
                    if sub.get("description"):
                        self.broll_description.set(sub["description"])
                    if sub.get("upload_mode") in {"cluster", "individual"}:
                        self.upload_mode.set(sub["upload_mode"])
                    attrs = sub.get("attributes") or {}
                    for k in ("color", "quality", "condition"):
                        if attrs.get(k):
                            self.attributes[k].set(attrs[k])
                    self.broll_label.configure(
                        text=f"Đã khôi phục {len(existing_files)} video từ phiên đang dở ({pend_n} chưa gửi)"
                    )
                    self.render_selected_broll_files()
        else:
            self.resume_broll_btn.configure(
                state="disabled",
                text="🔄 Tiếp tục gửi B-roll đang dở (Resume)",
            )
            self.resume_banner_label.configure(text="")

    # =========================================================================
    # TAB 4: CENTRALIZED METADATA INDEX & AUTO CAPCUT DRAFT BATCH BUILD
    # =========================================================================
    def build_batch(self):
        body = self.body(TAB_BATCH)
        meta_card = w.card(body)
        meta_card.pack(fill="x", padx=16, pady=(10, 14))
        w.label(
            meta_card,
            "1 · File Đối Chiếu Trung Tâm (02_DANH_MỤC / broll_metadata_index.json)",
            bold=True,
            size=16,
            color=w.JADE,
        ).pack(anchor="w", padx=16, pady=(14, 4))
        w.note(
            meta_card,
            "Mọi video B-roll sau khi Editor upload lên NAS đều được chuẩn hóa và lưu thông số Sản phẩm, Màu sắc, Biến thể, Mô tả góc quay, Ngày giờ upload & mã băm SHA256 tại đây để AI tự động tìm kiếm và dựng nhanh.",
        ).pack(anchor="w", padx=16, pady=(0, 10))

        search_row = ctk.CTkFrame(meta_card, fg_color="transparent")
        search_row.pack(fill="x", padx=16, pady=(0, 10))
        search_row.grid_columnconfigure(0, weight=1)
        w.entry(
            search_row,
            self.meta_search,
            placeholder_text="Tìm nhanh B-roll theo mã SKU, tên sản phẩm, màu sắc, biến thể, mô tả góc quay...",
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))
        w.button(
            search_row,
            "🔍 Lọc Metadata",
            self.refresh_metadata_index_view,
            width=130,
        ).grid(row=0, column=1, padx=4)
        w.button(
            search_row,
            "🔄 Đồng bộ lại Index",
            self.sync_metadata_index_action,
            width=155,
        ).grid(row=0, column=2, padx=(4, 0))

        self.meta_list_frame = ctk.CTkFrame(
            meta_card, fg_color=w.SIDE, corner_radius=10
        )
        self.meta_list_frame.pack(fill="x", padx=16, pady=(0, 14))
        w.note(
            self.meta_list_frame,
            "Kết nối NAS để xem danh sách đối chiếu broll_metadata_index.json.",
        ).pack(anchor="w", padx=12, pady=12)

        batch_card = w.card(body)
        batch_card.pack(fill="x", padx=16, pady=(0, 20))
        w.label(
            batch_card,
            "2 · Lập Lô & Tự Động Ghép B-roll Dựng Dự Án CapCut PC (Áp Dụng Thiết Lập & Chuyển Cảnh Người Dùng Chọn)",
            bold=True,
            size=16,
            color=w.JADE,
        ).pack(anchor="w", padx=16, pady=(14, 6))

        settings_banner = ctk.CTkFrame(batch_card, fg_color=w.RAISED, corner_radius=10)
        settings_banner.pack(fill="x", padx=16, pady=(0, 10))
        self.settings_summary_label = w.label(
            settings_banner,
            "",
            size=12,
            color=w.GOLD,
            bold=True,
            justify="left",
            wraplength=760,
        )
        self.settings_summary_label.pack(side="left", padx=14, pady=10, fill="x", expand=True)
        w.button(
            settings_banner,
            "⚙️ Chọn Chuyển cảnh / Hiệu ứng trong Thiết lập",
            self.open_settings_transitions,
            width=290,
        ).pack(side="right", padx=12, pady=8)
        self.refresh_settings_summary_banner()

        controls = ctk.CTkFrame(batch_card, fg_color="transparent")
        controls.pack(fill="x", padx=16, pady=4)
        w.button(
            controls, "Chọn mọi hồ sơ chưa dựng", self.select_all, width=210
        ).pack(side="left", padx=(0, 10))
        w.button(controls, "Làm mới hồ sơ", self.refresh_contents).pack(side="left")

        self.packet_list = ctk.CTkFrame(batch_card, fg_color=w.SIDE, corner_radius=10)
        self.packet_list.pack(fill="x", padx=16, pady=10)
        w.note(self.packet_list, "Kết nối NAS để đọc hồ sơ nội dung trong ngày.").pack(
            anchor="w", padx=12, pady=12
        )

        w.label(batch_card, "Chính sách chọn nguồn B-roll trên NAS", bold=True).pack(
            anchor="w", padx=16, pady=(8, 4)
        )
        ctk.CTkOptionMenu(
            batch_card,
            values=list(POLICIES),
            variable=self.policy,
            width=420,
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
        ).pack(anchor="w", padx=16)

        self.field(
            batch_card,
            "Thư mục bàn giao dự án · trống = NAS / 03_BÀN_GIAO / ngày",
            self.output,
            command=self.choose_output,
        )
        w.label(batch_card, "Nhạc nền", bold=True).pack(
            anchor="w", padx=16, pady=(12, 4)
        )
        ctk.CTkOptionMenu(
            batch_card,
            values=["Không dùng nhạc", "Tự chọn", "File chỉ định"],
            variable=self.music_mode,
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
        ).pack(anchor="w", padx=16)
        self.field(
            batch_card,
            "File nhạc · chỉ dùng khi chọn File chỉ định",
            self.music_path,
            command=self.choose_music,
        )
        ctk.CTkCheckBox(
            batch_card,
            text="Cho phép gửi voice của đúng lô này tới Groq và AudioLab khi bấm Phân tích audio",
            variable=self.external,
            text_color=w.TEXT,
        ).pack(anchor="w", padx=16, pady=(14, 6))

        btn_bar = ctk.CTkFrame(batch_card, fg_color="transparent")
        btn_bar.pack(fill="x", padx=16, pady=(10, 18))
        w.button(
            btn_bar,
            "🚀 Tự động Ghép B-roll & Dựng luôn Dự án CapCut PC (Full Auto)",
            self.create_batch_auto_plan_and_build,
            primary=True,
            width=430,
        ).pack(side="left", padx=(0, 10))
        w.button(
            btn_bar,
            "⚡ Tạo lô & Tự động ghép B-roll (Auto-Plan)",
            self.create_batch_and_auto_plan,
            width=310,
        ).pack(side="left", padx=(0, 10))
        w.button(
            btn_bar,
            "Tạo lô tiêu chuẩn (Duyệt từng bước)",
            self.create_batch,
            width=235,
        ).pack(side="left")

    def _current_active_configuration(self):
        settings_page = self.app.pages.get("settings")
        if settings_page is not None and getattr(settings_page, "dirty", False):
            try:
                cfg = settings_page.gather()
                self.app.configuration = self.app.config_store.save(
                    cfg, expected_version=self.app.configuration.version
                )
                settings_page.set_configuration(self.app.configuration)
                settings_page.saved_label.configure(
                    text="Đã tự động đồng bộ cấu hình sang Project T",
                    text_color=w.JADE,
                )
            except ValueError:
                pass
        return self.app.configuration

    def refresh_settings_summary_banner(self):
        if not hasattr(self, "settings_summary_label"):
            return
        from core.jewelry.automation import AutomationSettings

        cfg = self.app.configuration
        auto = cfg.automation or AutomationSettings()
        selected_trans = [
            item.get("title") or item.get("plan_name") or item.get("resource_id", "")
            for item in transition_options(cfg)
        ]
        preview_trans = ", ".join(selected_trans[:6])
        if len(selected_trans) > 6:
            preview_trans += f", ... (+{len(selected_trans) - 6})"
        mode_label = (
            "Phân bổ đều trong danh sách đã chọn"
            if auto.transitions.mode == "balanced"
            else "AI chọn theo ngữ cảnh cảnh cắt"
        )
        skin_targets = [
            f"{t.label}: {t.value:g}"
            for t in cfg.targets
            if t.key.startswith("skin.") and t.value > 0
        ]
        skin_summary = (
            f"Bật ({', '.join(skin_targets[:4])})" if skin_targets else "Mặc định"
        )
        self.settings_summary_label.configure(
            text=(
                f"✨ Cấu hình Auto đang áp dụng từ Thiết lập:\n"
                f"• Chuyển cảnh đã chọn ({len(selected_trans)} hiệu ứng · {auto.transitions.duration_ms}ms · {mode_label}): {preview_trans}\n"
                f"• Nhịp cắt B-roll: {auto.pacing.minimum_seconds:g}s – {auto.pacing.maximum_seconds:g}s (mục tiêu {auto.pacing.target_seconds:g}s)  |  "
                f"Làn da: {skin_summary}  |  Phối âm: Voice {cfg.mix_reference.voice_gain_db:+.1f}dB / Nhạc {cfg.mix_reference.music_gain_db:+.1f}dB"
            )
        )

    def open_settings_transitions(self):
        self.app.navigate("settings")
        settings_page = self.app.pages.get("settings")
        if settings_page is not None:
            settings_page.tabs.set("Chuyển cảnh")
            settings_page.render()

    def sync_metadata_index_action(self):
        if self.app.busy:
            return
        try:
            project = self.project()
            self.app.run(
                project.sync_broll_metadata_index,
                "Đang đồng bộ toàn bộ kho B-roll vào broll_metadata_index.json...",
                lambda idx: (
                    self.render_metadata_index(idx.get("items", [])),
                    self.app.set_status(
                        f"Đã đồng bộ {idx.get('total_videos', 0)} video vào 02_DANH_MỤC/broll_metadata_index.json!"
                    ),
                ),
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def refresh_metadata_index_view(self):
        if not self.connected_root:
            return
        try:
            project = self.project()
            query = self.meta_search.get().strip()
            items = project.search_broll_metadata(
                query=query, source_policy="prefer_same_day"
            )
            self.render_metadata_index(items)
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def render_metadata_index(self, items: list[dict]):
        for child in self.meta_list_frame.winfo_children():
            child.destroy()
        if not items:
            w.note(
                self.meta_list_frame,
                "Chưa có video B-roll nào trong broll_metadata_index.json khớp điều kiện lọc.",
            ).pack(anchor="w", padx=12, pady=12)
            return
        w.label(
            self.meta_list_frame,
            f"Hiển thị {min(len(items), 25)} / {len(items)} video B-roll đã đối chiếu trong broll_metadata_index.json:",
            bold=True,
            size=12,
            color=w.GOLD,
        ).pack(anchor="w", padx=12, pady=(10, 4))
        for idx, item in enumerate(items[:25]):
            row = ctk.CTkFrame(
                self.meta_list_frame,
                fg_color=w.SURFACE,
                corner_radius=7,
                border_width=1,
                border_color=w.LINE,
            )
            row.pack(fill="x", padx=10, pady=3)
            dur_s = item.get("duration_us", 0) / 1_000_000
            tags = " · ".join(
                t
                for t in (
                    item.get("variant"),
                    item.get("color"),
                    item.get("other"),
                )
                if t
            )
            left_txt = (
                f"[{item.get('sku_id')}] {item.get('product_name')}  |  "
                f"Biến thể: {tags or 'Mặc định'}  |  Ngày: {item.get('shoot_date')} {item.get('shoot_time') or ''}  |  "
                f"{item.get('file_name')} ({dur_s:.1f}s)"
            )
            w.label(row, left_txt, bold=True, size=12, color=w.JADE).pack(
                anchor="w", padx=10, pady=(6, 2)
            )
            if item.get("description"):
                w.label(
                    row,
                    f"Mô tả: {item['description']}   ·   Đường dẫn NAS: 01_NGUỒN/BROLL/{item.get('relative_path', '')}",
                    size=11,
                    color=w.MUTED,
                    justify="left",
                    wraplength=980,
                ).pack(anchor="w", padx=10, pady=(0, 6))

    # =========================================================================
    # FILE CHOOSERS & ACTIONS
    # =========================================================================
    def choose_root(self):
        if self.app.busy:
            return
        value = filedialog.askdirectory(parent=self, title="Chọn thư mục gốc Project T")
        if value:
            self.root.set(value)

    def choose_audio(self):
        value = filedialog.askopenfilename(
            parent=self,
            title="Chọn voice-over",
            filetypes=[
                (
                    "Audio / video có lời",
                    "*.wav *.mp3 *.m4a *.aac *.flac *.ogg *.mp4 *.mov *.mkv *.webm",
                )
            ],
        )
        if value:
            self.audio.set(value)

    def choose_script(self):
        value = filedialog.askopenfilename(
            parent=self,
            title="Chọn kịch bản UTF-8",
            filetypes=[("Kịch bản TXT", "*.txt")],
        )
        if value:
            try:
                path = Path(value)
                if path.stat().st_size > 400000:
                    raise ValueError("Kịch bản quá lớn; tối đa 100.000 ký tự")
                text = path.read_text(encoding="utf-8-sig")
                if len(text) > 100000:
                    raise ValueError("Kịch bản tối đa 100.000 ký tự")
                self.script.delete("1.0", "end")
                self.script.insert("1.0", text)
            except (OSError, ValueError) as error:
                self.app.set_status(str(error), error=True)

    def choose_broll(self):
        paths = filedialog.askopenfilenames(
            parent=self,
            title="Chọn các file video B-roll",
            filetypes=[("B-roll", "*.mp4 *.mov *.mkv *.avi *.webm *.m4v")],
        )
        if paths:
            self.broll_files = paths
            self.broll_label.configure(
                text=f"Đã chọn {len(paths)} video · {Path(paths[0]).name}"
            )
            self.render_selected_broll_files()

    def choose_output(self):
        value = filedialog.askdirectory(parent=self, title="Chọn nơi lưu dự án")
        if value:
            self.output.set(value)

    def choose_music(self):
        value = filedialog.askopenfilename(parent=self, title="Chọn nhạc nền")
        if value:
            self.music_path.set(value)
            self.music_mode.set("File chỉ định")

    def project(self) -> ProjectT:
        project = ProjectT(self.root.get())
        if str(project.root) != self.connected_root:
            raise ValueError("Bấm Kết nối / Khởi tạo NAS sau khi chọn đúng Project T")
        return project

    def connect(self):
        if self.app.busy:
            return
        if self.portal:
            self.app.set_status(
                "Đóng cổng tiếp nhận trước khi kết nối lại hoặc đổi Project T.",
                error=True,
            )
            return
        root = self.root.get()

        def connected(result):
            self.connected_root = result["project_root"]
            self.app.save_preferences({"project_root": self.connected_root})
            self.sku_options = {
                f"{item['sku_id']} · {item['name']}": item["sku_id"]
                for item in result["skus"]
            }
            values = list(self.sku_options) or ["Chưa có thư mục SKU"]
            self.sku_menu.configure(values=values)
            self.sku_menu.set(values[0])
            if "taxonomy" in result:
                self.taxonomy_data = result["taxonomy"]
                self.refresh_taxonomy_menus()
            self.update_nas_path_preview()
            day_packets = [
                p
                for p in result["contents"]
                if p["production_date"] == self.day.get().strip()
            ]
            self.nas_summary_badge.configure(
                text=f"🟢 Đã kết nối NAS · {len(day_packets)} kịch bản ngày {self.day.get()} · {len(self.sku_options)} SKU · {result.get('total_broll_videos', 0)} video B-roll",
                 text_color=w.JADE,
            )
            self.app.set_status(
                f"Đã kết nối Project T · {len(result['contents'])} hồ sơ · {len(self.sku_options)} SKU · {result.get('total_broll_videos', 0)} video trong broll_metadata_index.json."
            )
            self.render_packets(result["contents"])
            self.refresh_daily_scan_view()
            self.refresh_metadata_index_view()
            self.refresh_resume_state()
            self.refresh_settings_summary_banner()
            self.refresh_capcut_env_banner()

        self.app.run(
            lambda: ProjectT(root).initialize(),
            "Kiểm tra NAS, đồng bộ taxonomy_options.json và broll_metadata_index.json...",
            connected,
        )

    def refresh_all_views(self):
        if not self.connected_root or self.app.busy:
            return
        self.connect()

    def render_packets(self, packets):
        selected = {key for key, value in self.packet_vars.items() if value.get()}
        self.packet_vars = {}
        for widget in self.packet_list.winfo_children():
            widget.destroy()
        assigned = {
            job.content_id
            for job in self.app.rows.values()
            if job.content_id and job.state != "excluded"
        }
        visible = [
            packet for packet in packets if packet["production_date"] == self.day.get()
        ]
        if not visible:
            w.note(
                self.packet_list,
                "Chưa có hồ sơ trong ngày đã chọn. Content gửi trước kịch bản (hoặc kèm audio) ở Tab 1.",
            ).pack(anchor="w", padx=12, pady=14)
        for packet in visible:
            identity = packet["content_id"]
            has_audio = bool(packet.get("has_audio", True))
            used = identity in assigned
            disabled = used or not has_audio
            variable = ctk.BooleanVar(
                value=(identity in selected or not selected) and not disabled
            )
            preview = packet.get("script_preview", "")
            status_tag = (
                "🟢 Đủ Audio"
                if has_audio
                else "🟠 Mới có Kịch bản (Chờ gắn Audio)"
            )
            display_name = packet.get("title") or packet["audio_name"]
            text = (
                f"{status_tag}  ·  {display_name}  ·  {identity[3:11]}  ·  {packet['submitted_by'] or 'Content'}"
                + (f"  ·  “{preview[:70]}...”" if preview else "")
                + ("  ·  [Đã có job]" if used else "")
            )
            ctk.CTkCheckBox(
                self.packet_list,
                text=text,
                variable=variable,
                state="disabled" if disabled else "normal",
                text_color=w.TEXT if has_audio else w.WARNING,
            ).pack(anchor="w", fill="x", padx=14, pady=7)
            if not disabled:
                self.packet_vars[identity] = variable

    def refresh_contents(self):
        if self.app.busy:
            return
        try:
            project, day = self.project(), self.day.get()
            self.app.run(
                lambda: project.contents(day),
                "Đang đọc hồ sơ nội dung trong ngày · chưa gọi API",
                self.render_packets,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def select_all(self):
        for value in self.packet_vars.values():
            value.set(True)

    def submit_content(self):
        if self.app.busy:
            return
        try:
            project = self.project()
            audio = self.audio.get().strip()
            script_txt = self.script.get("1.0", "end-1c")
            submission = ContentSubmission(
                production_date=self.day.get(),
                script=script_txt,
                submitted_by=self.author.get(),
            )

            def received(result):
                self.audio.set("")
                self.script.delete("1.0", "end")
                self.refresh_contents()
                self.refresh_daily_scan_view()
                if result.get("has_audio", True):
                    self.app.set_status(
                        f"Đã nhận Kịch bản + Audio {result['audio_name']} · {result['content_id']} vào NAS 01_NGUỒN/VOICE/{result['production_date']}."
                    )
                else:
                    self.app.set_status(
                        f"📝 Đã gửi trước kịch bản ({result['content_id']}) lên NAS 01_NGUỒN/VOICE/{result['production_date']} để kiểm tra vi phạm TikTok! (Có thể bổ sung Audio sau)"
                    )

            self.app.run(
                lambda: project.submit_content(audio or None, submission),
                "Đang gửi kịch bản vào NAS...",
                received,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def attach_audio_to_nas_dialog(self):
        if self.app.busy:
            return
        try:
            project = self.project()
            day = self.day.get().strip()
            records = project.contents(day)
            if not records:
                self.app.set_status(
                    f"Chưa có kịch bản nào trong ngày {day} trên NAS để bổ sung Audio.",
                    error=True,
                )
                return
            audio_file = filedialog.askopenfilename(
                parent=self,
                title="Chọn file Audio (.wav/.mp3/.m4a) để bổ sung vào kịch bản trên NAS",
                filetypes=[
                    (
                        "Audio / video có lời",
                        "*.wav *.mp3 *.m4a *.aac *.flac *.ogg *.mp4 *.mov *.mkv *.webm",
                    )
                ],
            )
            if not audio_file:
                return
            pending = [r for r in records if not r.get("has_audio", True)]
            stem = Path(audio_file).stem.strip().casefold()
            target = next(
                (
                    r
                    for r in (pending or records)
                    if Path(str(r.get("title") or "")).stem.strip().casefold() == stem
                    or Path(str(r.get("audio_name") or "")).stem.strip().casefold() == stem
                ),
                None,
            )
            if target is None:
                target = (pending or records)[0]
            cid = target["content_id"]

            def attached(result):
                self.refresh_contents()
                self.refresh_daily_scan_view()
                self.app.set_status(
                    f"🎙️ Đã bổ sung Audio {result['audio_name']} vào hồ sơ kịch bản {cid} trên NAS!"
                )

            self.app.run(
                lambda: project.attach_content_audio(cid, audio_file, production_date=day),
                f"Đang gắn bổ sung Audio vào hồ sơ {cid} trên NAS...",
                attached,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def submit_broll(self):
        if self.app.busy:
            return
        try:
            project = self.project()
            raw_attrs = {}
            for key, var in self.attributes.items():
                val = var.get().strip()
                if val and val != "(Để trống)":
                    raw_attrs[key] = val
            per_file_overrides: dict[str, BrollFileOverride] = {}
            if self.upload_mode.get() == "individual":
                for fname, vmap in self.per_file_vars.items():
                    f_attrs = dict(raw_attrs)
                    if vmap["color"].get().strip():
                        f_attrs["color"] = vmap["color"].get().strip()
                    if vmap["quality"].get().strip():
                        f_attrs["quality"] = vmap["quality"].get().strip()
                    per_file_overrides[fname] = BrollFileOverride(
                        sku_id=vmap["sku_id"].get().strip(),
                        attributes=f_attrs,
                        description=vmap["description"].get().strip(),
                    )
            submission = BrollSubmission(
                shoot_date=self.day.get(),
                sku_id=self.sku_options.get(self.sku_menu.get(), ""),
                shoot_time=self.shoot_time.get().strip() or None,
                attributes=raw_attrs,
                description=self.broll_description.get().strip(),
                upload_mode=self.upload_mode.get(),
                per_file_metadata=per_file_overrides,
                owner_reference=self.owner.get().strip() or "Editor Team",
                metadata_confirmed=self.confirmed.get(),
            )
            files, copy = tuple(self.broll_files), not self.in_place.get()

            def run_upload():
                try:
                    return project.submit_broll(
                        list(files),
                        submission,
                        copy=copy,
                        checkpoint_path=self.checkpoint_path,
                    )
                except BrollUploadInterruptedError as err:
                    return {"interrupted": True, "error": str(err)}

            def received(result):
                if result.get("interrupted"):
                    self.render_selected_broll_files()
                    self.refresh_resume_state()
                    self.library_label.configure(
                        text=result["error"]
                    )
                    self.app.set_status(result["error"], error=True)
                    return
                self.clear_selected_broll()
                self.refresh_resume_state()
                self.taxonomy_data = project.taxonomy()
                self.refresh_taxonomy_menus()
                self.refresh_daily_scan_view()
                self.refresh_metadata_index_view()
                self.library_label.configure(
                    text=(
                        f"✓ Đã upload {result['count']} video vào {result.get('target_folder', result['sku_id'])} "
                        f"và cập nhật 02_DANH_MỤC/broll_metadata_index.json!"
                    )
                )
                self.app.set_status(
                    f"Đã upload {result['count']} video B-roll ({result['sku_id']} / {result.get('variant_folder', result['variant_id'])}) lên NAS và đồng bộ broll_metadata_index.json!"
                )

            self.app.run(
                run_upload,
                "Đang upload video B-roll vào thư mục Sản phẩm/Biến thể/Ngày (hỗ trợ tự động thử lại & lưu tiến độ Resume)...",
                received,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def resume_broll_action(self):
        if self.app.busy:
            return
        try:
            project = self.project()

            def run_resume():
                try:
                    return project.resume_broll_upload(self.checkpoint_path)
                except BrollUploadInterruptedError as err:
                    return {"interrupted": True, "error": str(err)}

            def resumed(result):
                if result.get("interrupted"):
                    self.render_selected_broll_files()
                    self.refresh_resume_state()
                    self.library_label.configure(text=result["error"])
                    self.app.set_status(result["error"], error=True)
                    return
                self.clear_selected_broll()
                self.refresh_resume_state()
                self.taxonomy_data = project.taxonomy()
                self.refresh_taxonomy_menus()
                self.refresh_daily_scan_view()
                self.refresh_metadata_index_view()
                self.library_label.configure(
                    text=(
                        f"✓ Đã tiếp tục gửi hoàn tất {result['count']} video B-roll lên NAS "
                        f"và đồng bộ 02_DANH_MỤC/broll_metadata_index.json!"
                    )
                )
                self.app.set_status(
                    f"Đã hoàn tất Resume {result['count']} video B-roll lên NAS mà không cần chọn lại từ đầu!"
                )

            self.app.run(
                run_resume,
                "Đang tiếp tục gửi các file B-roll còn dở lên NAS từ tiến độ đã lưu...",
                resumed,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def add_sku(self):
        if self.app.busy:
            return
        try:
            project, name, code = (
                self.project(),
                self.sku_name.get(),
                self.sku_code.get(),
            )

            def created(result):
                title = f"{result['sku_id']} · {result['name']}"
                self.sku_options[title] = result["sku_id"]
                self.sku_menu.configure(values=list(self.sku_options))
                self.sku_menu.set(title)
                self.sku_name.set("")
                self.sku_code.set("")
                self.update_nas_path_preview()
                self.app.set_status(
                    f"Đã tạo và lưu sản phẩm {result['sku_id']} · {result['name']} trên NAS."
                )

            self.app.run(
                lambda: project.add_sku(name, code),
                "Đang tạo thư mục SKU mới trên NAS...",
                created,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def scan_library(self):
        if self.app.busy:
            return
        try:
            project = self.project()

            def done(result):
                self.refresh_metadata_index_view()
                self.refresh_daily_scan_view()
                self.library_label.configure(
                    text=f"Đã đồng bộ {result['count']} file B-roll · {result['unconfirmed_count']} chưa xác nhận nhãn · {len(result['issues'])} vấn đề."
                )

            self.app.run(
                lambda: ProjectLibrary(project, self.app.store_root).catalog(),
                "Đang quét thư viện B-roll và đồng bộ broll_metadata_index.json...",
                done,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def _build_batch_request(self, project: ProjectT, *, require_external: bool) -> JewelryRequest:
        if require_external and not self.external.get():
            raise ValueError(
                "Xác nhận quyền gửi voice của đúng lô này tới Groq/AudioLab trước khi tạo lô tiêu chuẩn, hoặc bấm nút [⚡ Tạo lô & Tự động ghép B-roll từ Metadata Index]."
            )
        mode = {
            "Tự chọn": "auto",
            "File chỉ định": "file",
            "Không dùng nhạc": "none",
        }[self.music_mode.get()]
        selected_ids = [
            key for key, value in self.packet_vars.items() if value.get()
        ]
        if not selected_ids:
            raise ValueError("Hãy tích chọn ít nhất 1 hồ sơ nội dung trong ngày để lập lô.")
        active_cfg = self._current_active_configuration().model_copy(deep=True)
        self.refresh_settings_summary_banner()
        return JewelryRequest(
            voice_dir=str(project.voice),
            broll_dir=str(project.broll),
            output_dir=self.output.get().strip()
            or str(project.delivery / self.day.get()),
            script_mode="package",
            project_root=str(project.root),
            production_date=self.day.get(),
            content_ids=selected_ids,
            source_policy=POLICIES[self.policy.get()],
            configuration=active_cfg,
            music_mode=mode,
            music_path=self.music_path.get() if mode == "file" else "",
            external_audio_approved=self.external.get(),
        )

    def create_batch(self):
        if self.app.busy:
            return
        try:
            project = self.project()
            request = self._build_batch_request(project, require_external=True)

            def created(result):
                self.external.set(False)
                self.app.navigate("jobs")
                self.app.pages["jobs"].select_ids(
                    [job["job_id"] for job in result["jobs"]]
                )
                self.app.set_status(
                    "Đã tạo lô từ hồ sơ. Bấm Phân tích audio, Ghép B-roll Metadata hoặc Tiếp tục bằng Codex."
                )

            self.app.run(
                lambda: self.app.jobs.create(request),
                "Đang ghép hồ sơ và chụp cấu hình lô · chưa gọi API",
                created,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def create_batch_and_auto_plan(self):
        if self.app.busy:
            return
        try:
            project = self.project()
            request = self._build_batch_request(project, require_external=False)
            from core.jewelry.automation import AutomationSettings, PacingSettings

            cfg = (request.configuration or self.app.settings.load()).model_copy(
                deep=True
            )
            if cfg.automation is None:
                cfg.automation = AutomationSettings()
            cfg.automation.pacing = PacingSettings(
                minimum_seconds=2.5, target_seconds=3.8, maximum_seconds=5.0
            )
            request = request.model_copy(update={"configuration": cfg})

            def task():
                self.app.jobs.supersede_content_jobs(
                    list(request.content_ids or []),
                    reason="Lập kế hoạch mới từ Desktop Editor Studio",
                )
                batch_res = self.app.jobs.create(request)
                planned_jobs = []
                for job_dict in batch_res["jobs"]:
                    planned = self.app.jobs.auto_plan_from_metadata(
                        job_dict["job_id"], use_latest_settings=False
                    )
                    planned_jobs.append(planned.model_dump())
                return {"batch_id": batch_res["batch_id"], "jobs": planned_jobs}

            def finished(result):
                self.app.navigate("jobs")
                self.app.pages["jobs"].select_ids(
                    [job["job_id"] for job in result["jobs"]]
                )
                self.app.set_status(
                    f"Đã tạo lô và tự động ghép B-roll theo nhịp câu (3–5s) từ broll_metadata_index.json cho {len(result['jobs'])} video! Bấm [Dựng đã chốt] để tạo dự án CapCut PC."
                )

            self.app.run(
                task,
                "Đang tạo lô và đối chiếu broll_metadata_index.json để ghép B-roll tự động...",
                finished,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def create_batch_auto_plan_and_build(self):
        if self.app.busy:
            return
        try:
            project = self.project()
            request = self._build_batch_request(project, require_external=False)
            from core.jewelry.automation import AutomationSettings, PacingSettings

            cfg = (request.configuration or self.app.settings.load()).model_copy(
                deep=True
            )
            if cfg.automation is None:
                cfg.automation = AutomationSettings()
            cfg.automation.pacing = PacingSettings(
                minimum_seconds=2.5, target_seconds=3.8, maximum_seconds=5.0
            )
            request = request.model_copy(update={"configuration": cfg})

            def task():
                self.app.jobs.supersede_content_jobs(
                    list(request.content_ids or []),
                    reason="Dựng mới từ Desktop Editor Studio",
                )
                batch_res = self.app.jobs.create(request)
                planned_ids = []
                errors = []
                for job_dict in batch_res["jobs"]:
                    jid = job_dict["job_id"]
                    try:
                        self.app.jobs.auto_plan_from_metadata(
                            jid, use_latest_settings=False
                        )
                        planned_ids.append(jid)
                    except Exception as exc:  # noqa: BLE001
                        errors.append(str(exc))
                        try:
                            self.app.jobs.exclude(jid, f"Bỏ qua tự động: {exc}")
                        except Exception:  # noqa: BLE001
                            pass
                if not planned_ids:
                    raise ValueError(
                        "; ".join(errors) or "Không có kịch bản nào đủ nguồn B-roll để dựng"
                    )
                built_jobs = []
                for jid in planned_ids:
                    built = self.app.jobs.build(jid)
                    built_jobs.append(built.model_dump())
                return {"batch_id": batch_res["batch_id"], "jobs": built_jobs}

            def finished(result):
                self.app.navigate("jobs")
                self.app.pages["jobs"].select_ids(
                    [job["job_id"] for job in result["jobs"]]
                )
                self.app.set_status(
                    f"Đã tự động ghép B-roll theo nhịp câu (3–5s), áp dụng chuyển cảnh và dựng xong {len(result['jobs'])} dự án CapCut PC!"
                )

            self.app.run(
                task,
                "Đang ghép B-roll từ broll_metadata_index.json, chọn chuyển cảnh từ Thiết lập và dựng dự án CapCut PC...",
                finished,
            )
        except (OSError, ValueError) as error:
            self.app.set_status(str(error), error=True)

    def start_portal(self):
        if self.app.busy or self.portal:
            return
        try:
            project = self.project()
            if self.allow_lan.get() and not messagebox.askyesno(
                "Mở cổng LAN",
                "Cổng HTTP nội bộ có link cấp quyền gửi file. Chỉ chia sẻ cho nhóm tin cậy; không đưa ra Internet. Không tự mở firewall. Tiếp tục?",
                parent=self,
            ):
                return
            self.portal = IntakePortal(
                project, self.app.store_root, allow_lan=self.allow_lan.get()
            )
            info = self.portal.start()
            self.portal_label.configure(
                text=f"Đang nhận tại {info['share_origin']} · link có quyền gửi file · đóng cổng để thu hồi."
            )
        except (OSError, ValueError) as error:
            self.portal = None
            self.app.set_status(str(error), error=True)

    def open_portal(self):
        if self.portal:
            webbrowser.open(self.portal.link(local=True))
        else:
            self.app.set_status("Mở cổng trước để xem form gửi nội dung.")

    def copy_portal(self):
        if self.portal:
            self.app.clipboard_clear()
            self.app.clipboard_append(self.portal.link())
            self.app.set_status(
                "Đã copy link tiếp nhận. Chỉ gửi cho nhóm content tin cậy; không dán API key vào form."
            )
        else:
            self.app.set_status("Mở cổng trước khi copy link.")

    def stop_portal(self, on_stopped=None):
        if not self.portal or self.app.busy:
            return False
        portal, self.portal = self.portal, None
        portal.revoke()
        self.portal_label.configure(
            text="Đã thu hồi link. Đang chờ lượt chép file đang chạy kết thúc; giao diện vẫn hoạt động."
        )

        def stopped(_result):
            self.portal_label.configure(
                text="Cổng đã đóng; link cũ hết hiệu lực. Hồ sơ đã gửi vẫn được giữ."
            )
            if on_stopped:
                on_stopped()

        self.app.run(
            portal.stop,
            "Đóng cổng và xử lý lượt tải đang chạy · không chặn giao diện",
            stopped,
        )
        return True
