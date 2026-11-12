from __future__ import annotations

import uuid
from tkinter import messagebox

import customtkinter as ctk

from core.jewelry.presentation_models import StickerSettings
from core.jewelry.stickers import sticker_options

from . import jewelry_widgets as w


class StickerSettingsUI:
    def init_stickers(self, items):
        self.stickers_configured = items is not None
        self.sticker_rows = []
        self.sticker_active = 0
        self.sticker_page = 0
        self.sticker_query = ctk.StringVar(value="")
        for item in items or []:
            self.sticker_rows.append(self.sticker_variables(item))

    def sticker_variables(self, item):
        values = {}
        for key, value in item.items():
            variable = (
                ctk.BooleanVar(value=value)
                if isinstance(value, bool)
                else ctk.StringVar(value=str(value))
            )
            variable.trace_add("write", lambda *_: self.stickers_changed())
            values[key] = variable
        return values

    def stickers_changed(self):
        self.stickers_configured = True
        self.presentation_changed()

    def gather_stickers(self):
        if not self.stickers_configured:
            return None
        return [
            StickerSettings.model_validate(
                {
                    key: value.get().replace(",", ".")
                    if isinstance(value.get(), str)
                    else value.get()
                    for key, value in row.items()
                }
            ).model_dump()
            for row in self.sticker_rows
        ]

    def render_stickers(self):
        box = self.section(
            "Sticker · lớp trang trí riêng",
            "Chọn từ các ID đã quan sát trong draft CapCut. Chưa xác minh tải gói, quyền dùng hoặc preview native; không dùng danh mục Jianying thay thế.",
        )
        try:
            options = sticker_options()
        except (OSError, ValueError):
            options = {}
            w.note(
                box, "Chưa đọc được thư viện; giữ nguyên các lớp đã chọn.", warning=True
            ).pack(padx=18, pady=10)
        w.label(
            box,
            f"Đã chọn {len(self.sticker_rows)}/12 lớp · không tự thêm sticker",
            color=w.JADE,
        ).pack(anchor="w", padx=18, pady=10)
        if self.sticker_rows:
            self.sticker_active = min(self.sticker_active, len(self.sticker_rows) - 1)
            labels = {
                f"Lớp {i + 1} · {options.get(row['resource_id'].get(), row['resource_id'].get())}": i
                for i, row in enumerate(self.sticker_rows)
            }

            def choose(label):
                self.sticker_active = labels[label]
                self.render()

            picker = ctk.CTkOptionMenu(
                box,
                values=list(labels),
                command=choose,
                width=420,
                fg_color=w.RAISED,
                button_color=w.JADE_DARK,
            )
            picker.set(
                next(
                    label
                    for label, index in labels.items()
                    if index == self.sticker_active
                )
            )
            picker.pack(anchor="w", padx=18, pady=8)
            selected = self.sticker_rows[self.sticker_active]
            if selected["resource_id"].get() not in options:
                w.note(
                    box,
                    "Mã đã chọn chưa có trong thư viện đối chiếu. Giữ nguyên lựa chọn; anh có thể tắt hoặc bỏ lớp này trước khi dựng.",
                    warning=True,
                ).pack(fill="x", padx=18, pady=8)
            self.render_sticker_fields(box, selected)
        tools = ctk.CTkFrame(box, fg_color="transparent")
        tools.pack(fill="x", padx=18, pady=(20, 10))
        search = w.entry(
            tools, self.sticker_query, placeholder_text="Tìm sticker theo tên hoặc mã…"
        )
        search.pack(side="left", fill="x", expand=True, padx=(0, 8))

        def find():
            self.sticker_page = 0
            self.render()

        search.bind("<Return>", lambda _: find())
        w.button(tools, "Tìm", find, width=70).pack(side="right")
        query = self.sticker_query.get().strip().casefold()
        matches = [
            (rid, name)
            for rid, name in options.items()
            if not query or query in name.casefold() or query in rid
        ]
        pages = max(1, (len(matches) + 7) // 8)
        self.sticker_page = min(self.sticker_page, pages - 1)
        for rid, name in matches[self.sticker_page * 8 : self.sticker_page * 8 + 8]:
            row = ctk.CTkFrame(box, fg_color=w.SIDE)
            row.pack(fill="x", padx=18, pady=3)
            w.button(
                row,
                "Thêm lớp",
                lambda identity=rid: self.add_sticker(identity),
                width=100,
                state="normal" if len(self.sticker_rows) < 12 else "disabled",
            ).pack(side="right", padx=10, pady=10)
            w.label(
                row, f"{name}\n{rid}", anchor="w", justify="left", wraplength=430
            ).pack(side="left", padx=12, pady=8)
        if not matches:
            w.note(box, "Không có sticker khớp tìm kiếm.").pack(padx=18, pady=12)
        navigation = ctk.CTkFrame(box, fg_color="transparent")
        navigation.pack(fill="x", padx=18, pady=14)
        w.button(
            navigation,
            "← Trước",
            lambda: self.change_sticker_page(-1),
            width=90,
            state="normal" if self.sticker_page else "disabled",
        ).pack(side="left")
        w.label(
            navigation,
            f"Trang {self.sticker_page + 1}/{pages} · {len(matches)} mục",
            color=w.MUTED,
        ).pack(side="left", padx=15)
        w.button(
            navigation,
            "Sau →",
            lambda: self.change_sticker_page(1),
            width=90,
            state="normal" if self.sticker_page + 1 < pages else "disabled",
        ).pack(side="right")

    def render_sticker_fields(self, box, values):
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=10)
        ctk.CTkSwitch(
            row,
            text="Bật lớp này",
            variable=values["enabled"],
            text_color=w.TEXT,
            progress_color=w.JADE_DARK,
        ).pack(side="left")
        w.button(row, "Bỏ lớp", self.remove_sticker, width=100).pack(side="right")
        fields = [
            ("start_seconds", "Bắt đầu · giây"),
            ("duration_seconds", "Hiện trong · giây"),
            ("scale_percent", "Tỷ lệ · %"),
            ("x_percent", "X · % rộng khung"),
            ("y_percent", "Y · % cao khung"),
            ("opacity_percent", "Độ hiện rõ · %"),
            ("rotation", "Xoay · độ"),
        ]
        grid = ctk.CTkFrame(box, fg_color="transparent")
        grid.pack(fill="x", padx=18, pady=10)
        for i, (key, label) in enumerate(fields):
            grid.grid_columnconfigure(i % 3, weight=1)
            cell = ctk.CTkFrame(grid, fg_color="transparent")
            cell.grid(row=i // 3, column=i % 3, sticky="ew", padx=(0, 12), pady=6)
            w.label(cell, label, color=w.MUTED).pack(anchor="w", pady=5)
            w.entry(cell, values[key]).pack(fill="x")

    def add_sticker(self, resource_id):
        if len(self.sticker_rows) >= 12 or resource_id not in sticker_options():
            self.app.set_status(
                "Chọn tối đa 12 lớp từ thư viện đã đối chiếu.", error=True
            )
            return
        item = StickerSettings(item_id=uuid.uuid4().hex, resource_id=resource_id)
        self.sticker_rows.append(self.sticker_variables(item.model_dump()))
        self.sticker_active = len(self.sticker_rows) - 1
        self.stickers_changed()
        self.render()

    def remove_sticker(self):
        if not self.sticker_rows or not messagebox.askyesno(
            "Bỏ lớp sticker",
            "Bỏ riêng lớp đang chọn khỏi bản nháp? Không xóa tài nguyên hoặc sửa dự án cũ.",
            parent=self,
        ):
            return
        self.sticker_rows.pop(self.sticker_active)
        self.sticker_active = max(
            0, min(self.sticker_active, len(self.sticker_rows) - 1)
        )
        self.stickers_changed()
        self.render()

    def change_sticker_page(self, delta):
        self.sticker_page += delta
        self.render()
