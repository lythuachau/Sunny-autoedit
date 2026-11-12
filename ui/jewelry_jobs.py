from __future__ import annotations

import json
from pathlib import Path
from tkinter import messagebox, ttk

import customtkinter as ctk
from PIL import Image

from core.jewelry.prompts import jobs_prompt, sheet_prompt

from . import jewelry_widgets as w

STATES = {
    "created": "Chờ phân tích",
    "needs_script": "Chờ đọc Google Sheets",
    "audio_running": "Đang xử lý audio",
    "audio_ready": "Audio đã chốt",
    "needs_review": "Chờ đối chiếu lời",
    "needs_sources": "Cần thêm B-roll",
    "planning": "Đang chốt nguồn",
    "plan_ready": "Đã chốt nguồn",
    "building": "Đang dựng",
    "pc_review": "Chờ kiểm tra PC",
    "ready_wait_export": "Sẵn sàng · chưa xuất",
    "export_requested": "Đã yêu cầu xuất",
    "exported": "Đã xuất",
    "excluded": "Đã loại khỏi lô",
    "failed": "Cần xử lý lỗi",
}
ATTENTION = {"needs_script", "needs_review", "needs_sources", "failed"}
READY = {"ready_wait_export", "export_requested", "exported"}
EXCLUDED = {"excluded"}


class JobsPage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=w.BG)
        self.app = app
        self.search = ctk.StringVar()
        self.filter = ctk.StringVar(value="Tất cả")
        self.batch = ctk.StringVar(value="Mọi lô")
        self.batch_options = {}
        self.preview_cache = {}
        self.preview_photo = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        head = w.heading(
            self,
            "Bàn dựng sản phẩm",
            "Tìm bản dựng, xem bước tiếp theo. Chỉ lưu, không tự xuất.",
        )
        head.grid(row=0, column=0, sticky="ew", pady=(0, 20))
        w.button(
            head, "+ Tạo lô mới", lambda: app.navigate("create"), primary=True
        ).pack(side="right")
        w.button(head, "Hàng đợi AUTO", app.show_queue, width=145).pack(
            side="right", padx=10
        )
        stats = ctk.CTkFrame(self, fg_color="transparent")
        stats.grid(row=1, column=0, sticky="ew", pady=(0, 17))
        self.stat_labels = []
        for index, title in enumerate(
            ["Tổng video", "Sẵn sàng", "Đang thực hiện", "Cần xử lý"]
        ):
            stats.grid_columnconfigure(index, weight=1, uniform="stats")
            box = w.card(stats)
            box.grid(row=0, column=index, sticky="ew", padx=(0, 12 if index < 3 else 0))
            w.label(box, title, size=12, color=w.MUTED).pack(
                anchor="w", padx=16, pady=(13, 0)
            )
            count = w.label(
                box,
                "0",
                size=29,
                bold=True,
                color=w.JADE if index == 1 else w.WARNING if index == 3 else w.TEXT,
            )
            count.pack(anchor="w", padx=16, pady=(1, 12))
            self.stat_labels.append(count)
        filters = ctk.CTkFrame(self, fg_color="transparent")
        filters.grid(row=2, column=0, sticky="ew", pady=(0, 14))
        filters.grid_columnconfigure(0, weight=1)
        w.entry(filters, self.search, placeholder_text="Tìm theo tên audio…").grid(
            row=0, column=0, sticky="ew", padx=(0, 12)
        )
        self.search_hint = w.label(
            filters, "Tìm theo tên audio", color=w.MUTED, size=11
        )
        self.search_hint.grid(row=1, column=0, sticky="w", pady=(4, 0))
        ctk.CTkOptionMenu(
            filters,
            variable=self.filter,
            values=["Tất cả", "Đang thực hiện", "Cần xử lý", "Sẵn sàng", "Đã loại"],
            command=lambda _: self.render_rows(),
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
            height=38,
            width=150,
        ).grid(row=0, column=1, padx=(0, 12))
        self.batch_menu = ctk.CTkOptionMenu(
            filters,
            variable=self.batch,
            values=["Mọi lô"],
            command=lambda _: self.render_rows(),
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
            height=38,
            width=160,
        )
        self.batch_menu.grid(row=0, column=2)
        self.search.trace_add("write", lambda *_: self.render_rows())
        workspace = ctk.CTkFrame(self, fg_color="transparent")
        workspace.grid(row=3, column=0, sticky="nsew")
        workspace.grid_columnconfigure(0, weight=1)
        workspace.grid_rowconfigure(0, weight=1)
        listing = w.card(workspace)
        listing.grid(row=0, column=0, sticky="nsew", padx=(0, 15))
        listing.grid_columnconfigure(0, weight=1)
        listing.grid_rowconfigure(1, weight=1)
        w.label(listing, "Các bản dựng của anh", size=17, bold=True).grid(
            row=0, column=0, sticky="w", padx=17, pady=16
        )
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "JewelryStudio.Treeview",
            background=w.SURFACE,
            fieldbackground=w.SURFACE,
            foreground=w.TEXT,
            rowheight=51,
            font=("Segoe UI", 11),
            borderwidth=0,
        )
        style.configure(
            "JewelryStudio.Treeview.Heading",
            background=w.RAISED,
            foreground=w.MUTED,
            font=("Segoe UI", 10),
            relief="flat",
        )
        style.map(
            "JewelryStudio.Treeview",
            background=[("selected", w.JADE_DARK)],
            foreground=[("selected", w.TEXT)],
        )
        self.tree = ttk.Treeview(
            listing,
            columns=("audio", "state", "parts"),
            show="headings",
            selectmode="extended",
            style="JewelryStudio.Treeview",
        )
        for key, title, width in [
            ("audio", "AUDIO / VIDEO", 160),
            ("state", "TRẠNG THÁI", 210),
            ("parts", "VOICE", 60),
        ]:
            self.tree.heading(key, text=title)
            self.tree.column(
                key,
                width=width,
                minwidth=55 if key == "parts" else 120,
                stretch=key != "parts",
            )
        self.tree.grid(row=1, column=0, sticky="nsew", padx=(8, 0), pady=(0, 8))
        scrollbar = ttk.Scrollbar(listing, orient="vertical", command=self.tree.yview)
        scrollbar.grid(row=1, column=1, sticky="ns", pady=(0, 8))
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.show_selected())
        self.inspector = ctk.CTkScrollableFrame(
            workspace, fg_color=w.SURFACE, corner_radius=14, width=280
        )
        self.inspector.grid(row=0, column=1, sticky="ns")
        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=4, column=0, sticky="ew", pady=(15, 0))
        self.action_buttons = {}
        for index, (key, title, callback) in enumerate(
            [
                ("analyze", "Phân tích audio", self.analyze),
                ("auto_plan", "Ghép B-roll Metadata", self.auto_plan),
                ("continue", "Tiếp tục bằng Codex", self.continue_skill),
                ("build", "Dựng đã chốt", self.build),
                ("install", "Cài vào CapCut", self.install),
                ("folder", "Mở dự án", self.open_folder),
                ("export", "Yêu cầu xuất…", self.request_export),
            ]
        ):
            actions.grid_columnconfigure(index, weight=1)
            control = w.button(actions, title, callback, width=100)
            control.grid(row=0, column=index, sticky="ew", padx=(0, 7))
            self.action_buttons[key] = control
        self.render_rows()

    def show(self):
        self.refresh()

    def refresh(self):
        jobs = list(self.app.rows.values())
        counts = [
            len(jobs),
            sum(job.state in READY for job in jobs),
            sum(job.state not in READY | ATTENTION | EXCLUDED for job in jobs),
            sum(job.state in ATTENTION for job in jobs),
        ]
        for control, count in zip(self.stat_labels, counts):
            control.configure(text=f"{count:02}")
        self.batch_options = {f"Lô {job.batch_id[:8]}": job.batch_id for job in jobs}
        self.batch_menu.configure(values=["Mọi lô", *self.batch_options])
        if self.batch.get() not in {"Mọi lô", *self.batch_options}:
            self.batch.set("Mọi lô")
        self.render_rows()

    def render_rows(self):
        if not hasattr(self, "tree"):
            return
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for job in self.app.rows.values():
            if (
                self.search.get().casefold()
                not in Path(job.source_path).name.casefold()
            ):
                continue
            if self.batch.get() != "Mọi lô" and job.batch_id != self.batch_options.get(
                self.batch.get()
            ):
                continue
            kind = self.filter.get()
            if (
                kind == "Sẵn sàng"
                and job.state not in READY
                or kind == "Cần xử lý"
                and job.state not in ATTENTION
                or kind == "Đang thực hiện"
                and job.state in READY | ATTENTION | EXCLUDED
                or kind == "Đã loại"
                and job.state not in EXCLUDED
            ):
                continue
            self.tree.insert(
                "",
                "end",
                iid=job.job_id,
                values=(
                    Path(job.source_path).name,
                    STATES[job.state],
                    job.verification.get(
                        "voice_segments", job.verification.get("audio_parts", "—")
                    ),
                ),
            )
        self.select_ids(selected)

    def select_ids(self, identities):
        available = [identity for identity in identities if self.tree.exists(identity)]
        self.tree.selection_set(available)
        if available:
            self.tree.see(available[0])
        self.show_selected()

    def selected(self):
        return [
            self.app.rows[key] for key in self.tree.selection() if key in self.app.rows
        ]

    def update_actions(self):
        selected = self.selected()
        enabled = {
            "analyze": bool(selected)
            and all(
                job.state == "created" or job.state == "failed" and not job.plan_path
                for job in selected
            ),
            "auto_plan": bool(selected)
            and all(
                job.state in {"created", "audio_ready", "needs_sources"}
                and bool(job.content_id)
                for job in selected
            ),
            "continue": bool(selected),
            "build": bool(selected)
            and all(job.state == "plan_ready" for job in selected),
            "install": bool(selected)
            and all(job.state == "pc_review" for job in selected),
            "folder": len(selected) == 1 and bool(selected[0].project_path),
            "export": bool(selected)
            and all(job.state == "ready_wait_export" for job in selected),
        }
        for key, control in self.action_buttons.items():
            control.configure(
                state="normal" if enabled[key] and not self.app.busy else "disabled"
            )

    def show_selected(self):
        for child in self.inspector.winfo_children():
            child.destroy()
        selected = self.selected()
        w.label(
            self.inspector, "CHI TIẾT BẢN DỰNG", color=w.GOLD, size=11, bold=True
        ).pack(anchor="w", padx=12, pady=(14, 10))
        if len(selected) != 1:
            w.label(
                self.inspector,
                f"Đã chọn {len(selected)} video" if selected else "Chọn một bản dựng",
                bold=True,
                size=18,
            ).pack(anchor="w", padx=12, pady=10)
            self.update_actions()
            return
        job = selected[0]
        w.label(
            self.inspector,
            Path(job.source_path).name,
            size=21,
            bold=True,
            wraplength=260,
        ).pack(anchor="w", padx=12, pady=5)
        w.label(
            self.inspector,
            STATES[job.state],
            color=w.JADE if job.state in READY else w.WARNING,
            wraplength=260,
            justify="left",
        ).pack(anchor="w", padx=12, pady=8)
        self.show_preview(job)
        request = self.app.jobs.request(job.batch_id)
        configuration = request.configuration
        info = [
            f"Lô {job.batch_id[:8]} · revision {job.revision}",
            f"Cấu hình v{configuration.version}"
            if configuration
            else "Cấu hình legacy · giữ preset đã duyệt",
            "Chưa đối chiếu kịch bản"
            if request.script_mode == "none"
            else "Google Sheets"
            if request.script_mode == "google"
            else f"Project T · {request.production_date} · {request.source_policy}"
            if request.script_mode == "package"
            else "Sheet / ngoại lệ cũ",
        ]
        for text in info:
            w.label(
                self.inspector,
                text,
                color=w.MUTED,
                size=11,
                wraplength=260,
                justify="left",
            ).pack(anchor="w", padx=12, pady=3)
        message = w.note(
            self.inspector,
            job.message or "Chưa thực hiện bước tiếp theo",
            warning=job.state in ATTENTION,
        )
        message.configure(wraplength=260)
        message.pack(fill="x", padx=12, pady=18)
        request_editing = job.verification.get("request_editing")
        if request_editing:
            w.label(
                self.inspector,
                f"Request repo · đã ghi {request_editing['applied_count']} thông số vào draft",
                size=12,
                color=w.JADE,
                wraplength=260,
                justify="left",
            ).pack(anchor="w", padx=12, pady=6)
            for pending in request_editing.get("pending_targets", []):
                w.label(
                    self.inspector,
                    f"Chờ PC · {pending.get('label', pending['key'])}: {pending['value']:g}",
                    size=11,
                    color=w.WARNING,
                    wraplength=260,
                    justify="left",
                ).pack(anchor="w", padx=12, pady=3)
            w.label(
                self.inspector,
                "Backend: draft JSON · chưa xác minh native/preview",
                size=11,
                color=w.WARNING,
                wraplength=260,
                justify="left",
            ).pack(anchor="w", padx=12, pady=6)
        warnings = job.verification.get("warnings", [])
        if isinstance(warnings, list) and warnings:
            w.label(
                self.inspector,
                f"Cảnh báo audio · {len(warnings)}",
                color=w.WARNING,
                size=12,
                bold=True,
            ).pack(anchor="w", padx=12, pady=(0, 6))
            for warning in warnings:
                w.label(
                    self.inspector,
                    str(warning),
                    color=w.WARNING,
                    size=11,
                    wraplength=260,
                    justify="left",
                ).pack(anchor="w", padx=12, pady=(0, 8))
        step = (
            5
            if job.state in READY
            else 3
            if job.state == "pc_review"
            else 2
            if job.state in {"plan_ready", "building"}
            else 1
            if job.state in {"audio_ready", "needs_sources", "planning"}
            else 0
        )
        for index, title in enumerate(
            [
                "Chốt voice-over",
                "Phân bổ đủ nguồn cả lô",
                "Dựng & chuyển cảnh gốc",
                "Áp preset trên CapCut PC",
                "Duyệt hình & phối âm",
            ]
        ):
            w.label(
                self.inspector,
                f"{'✓' if index < step else '○'}  {title}",
                size=12,
                color=w.JADE if index < step else w.MUTED,
            ).pack(anchor="w", padx=12, pady=6)
        if configuration:
            for target in configuration.targets:
                w.label(
                    self.inspector,
                    f"{target.label}: {target.value:g}",
                    size=11,
                    color=w.MUTED,
                    wraplength=260,
                    justify="left",
                ).pack(anchor="w", padx=12, pady=2)
        w.label(self.inspector, "Không tự xuất video", color=w.GOLD, size=12).pack(
            anchor="w", padx=12, pady=18
        )
        self.update_actions()

    def continue_skill(self):
        selected = self.selected()
        if not selected or self.app.busy:
            return
        batches = {job.batch_id for job in selected if job.state == "needs_script"}
        parts = [
            sheet_prompt(self.app.store_root, identity) for identity in sorted(batches)
        ]
        remaining = [job.job_id for job in selected if job.state != "needs_script"]
        if remaining:
            parts.append(jobs_prompt(self.app.store_root, remaining))
        prompt = "\n\n".join(parts)
        self.app.copy(prompt)

    def show_preview(self, job):
        if not job.plan_path:
            return
        try:
            key = (job.job_id, job.plan_path)
            if key not in self.preview_cache:
                plan = json.loads(Path(job.plan_path).read_text(encoding="utf-8"))
                digest = plan["shots"][0]["asset"]["sha256"]
                folder = (
                    self.app.jobs.base.folder(job.job_id) / "visual_review" / digest
                )
                path = next(folder.glob("*/frame_*.png"), None)
                if path is None:
                    return
                with Image.open(path) as source:
                    image = source.copy()
                image.thumbnail((245, 165))
                self.preview_cache[key] = image
            image = self.preview_cache[key]
            self.preview_photo = ctk.CTkImage(
                light_image=image, dark_image=image, size=image.size
            )
            ctk.CTkLabel(self.inspector, text="", image=self.preview_photo).pack(
                padx=12, pady=8
            )
            w.label(
                self.inspector,
                "Ảnh nguồn đã dùng · không phải video preview",
                color=w.MUTED,
                size=10,
                wraplength=260,
            ).pack(padx=12)
        except (OSError, ValueError, KeyError, IndexError):
            return

    def analyze(self):
        selected = self.selected()
        if selected:
            self.app.enqueue_jobs("analyze", selected)

    def auto_plan(self):
        selected = self.selected()
        if not selected or self.app.busy:
            return
        self.app.run(
            lambda: [
                self.app.jobs.auto_plan_from_metadata(job.job_id).model_dump()
                for job in selected
            ],
            "Đang tự động đối chiếu broll_metadata_index.json và chốt kế hoạch B-roll",
            lambda results: self.app.set_status(
                f"Đã ghép B-roll tự động từ Metadata NAS cho {len(results)} video. Có thể bấm Dựng đã chốt!"
            ),
        )

    def build(self):
        selected = self.selected()
        if not selected:
            return
        template = self.app.native_template.get().strip().strip('"')
        if not template or not Path(template).is_dir():
            from core.jewelry.draft import ensure_native_template

            auto_tpl = ensure_native_template(self.app.store_root)
            template = str(auto_tpl)
            self.app.native_template.set(template)
            self.app.save_preferences({"native_template": template})
        self.app.enqueue_jobs("build", selected, native_template=template)

    def install(self):
        from core.draft_installer import detect_capcut_projects_dir

        root, selected = detect_capcut_projects_dir(), self.selected()
        if root is None:
            return self.app.set_status(
                "Kiểm tra thư mục Projects của CapCut PC", error=True
            )
        if selected:
            self.app.enqueue_jobs("install", selected, projects_dir=str(root))

    def open_folder(self):
        selected = self.selected()
        if len(selected) == 1 and selected[0].project_path:
            self.app.open_folder(Path(selected[0].project_path))

    def request_export(self):
        selected = self.selected()
        if (
            self.app.busy
            or not selected
            or any(job.state != "ready_wait_export" for job in selected)
        ):
            return
        if not messagebox.askyesno(
            "Yêu cầu xuất riêng",
            f"Anh yêu cầu xuất {len(selected)} video đã chọn?\nChỉ ghi yêu cầu theo revision hiện tại, chưa render file.",
            parent=self,
        ):
            return
        self.app.run(
            lambda: [
                self.app.jobs.authorize_export(
                    job.job_id, "xuất video đã chọn trong form", job.revision
                ).model_dump()
                for job in selected
            ],
            "Ghi yêu cầu xuất riêng · chưa có file video",
        )
