from __future__ import annotations

from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from core.jewelry.animations import animation_options
from core.jewelry.draft import mate_library
from core.jewelry.media import file_hash
from core.jewelry.presentation import font_options, validate_logo
from core.jewelry.presentation_models import (
    PresentationSettings,
    TextAnimationSettings,
    TextBackgroundSettings,
    TextHighlightSettings,
)

from . import jewelry_widgets as w
from .jewelry_stickers import StickerSettingsUI


class PresentationSettingsUI(StickerSettingsUI):
    def init_presentation(self):
        settings = self.draft.automation.presentation if self.draft.automation else None
        self.presentation_enabled = settings is not None
        settings = settings or PresentationSettings()
        self.presentation_values = {}
        self.presentation_numeric_keys = {"logo.duration_seconds"}
        self.background_configured = set()
        self.highlight_configured = set()
        self.text_animations_configured = set()
        self.highlight_editors = {}
        self.title_editor = None
        self.text_style_sections = {"title": "Kiểu chữ", "captions": "Kiểu chữ"}
        data = settings.model_dump()
        self.init_stickers(data.pop("stickers"))
        for group in ("title", "captions"):
            if data[group]["appearance"]["animations"] is not None:
                self.text_animations_configured.add(group)
            else:
                data[group]["appearance"]["animations"] = (
                    TextAnimationSettings().model_dump()
                )
            if data[group]["appearance"]["highlight"] is not None:
                self.highlight_configured.add(group)
            else:
                data[group]["appearance"]["highlight"] = (
                    TextHighlightSettings().model_dump()
                )
            if data[group]["appearance"]["background"] is not None:
                self.background_configured.add(group)
            else:
                data[group]["appearance"]["background"] = (
                    TextBackgroundSettings().model_dump()
                )

        def add_fields(values, prefix=""):
            for name, item in values.items():
                key = f"{prefix}.{name}" if prefix else name
                if isinstance(item, dict):
                    add_fields(item, key)
                    continue
                if isinstance(item, bool):
                    variable = ctk.BooleanVar(value=item)
                else:
                    variable = ctk.StringVar(value="" if item is None else str(item))
                    if isinstance(item, (int, float)):
                        self.presentation_numeric_keys.add(key)
                variable.trace_add(
                    "write",
                    lambda *_, field=key: self.presentation_field_changed(field),
                )
                self.presentation_values[key] = variable

        add_fields(data)
        self.presentation_tab = ctk.StringVar(value="Tiêu đề")
        self.font_query = ctk.StringVar(value="")

    def presentation_changed(self):
        self.presentation_enabled = True
        self.auto_changed()

    def presentation_field_changed(self, key):
        if ".appearance.background." in key:
            self.background_configured.add(key.split(".")[0])
        if ".appearance.highlight." in key:
            self.highlight_configured.add(key.split(".")[0])
        if ".appearance.animations." in key:
            self.text_animations_configured.add(key.split(".")[0])
        self.presentation_changed()

    def sync_presentation_editors(self):
        for key, editor in getattr(self, "highlight_editors", {}).items():
            if editor.winfo_exists():
                current = editor.get("1.0", "end-1c")
                if self.presentation_values[key].get() != current:
                    self.presentation_values[key].set(current)
        editor = getattr(self, "title_editor", None)
        if editor is not None and editor.winfo_exists():
            current = editor.get("1.0", "end-1c")
            if self.presentation_values["title.text"].get() != current:
                self.presentation_values["title.text"].set(current)

    def gather_presentation(self):
        if not self.presentation_enabled:
            return None
        self.sync_presentation_editors()
        data = {}
        for key, variable in self.presentation_values.items():
            value = variable.get()
            if key in self.presentation_numeric_keys:
                value = (
                    None
                    if key == "logo.duration_seconds" and not value.strip()
                    else value.strip().replace(",", ".")
                )
                if key.endswith(".background.style"):
                    value = int(value)
            parts = key.split(".")
            target = data
            for part in parts[:-1]:
                target = target.setdefault(part, {})
            target[parts[-1]] = value
        for group in ("title", "captions"):
            if group not in self.background_configured:
                data[group]["appearance"]["background"] = None
            if group not in self.highlight_configured:
                data[group]["appearance"]["highlight"] = None
            if group not in self.text_animations_configured:
                data[group]["appearance"]["animations"] = None
        data["stickers"] = self.gather_stickers()
        return PresentationSettings.model_validate(data)

    def render_presentation(self):
        ctk.CTkSegmentedButton(
            self.body,
            values=["Tiêu đề", "Phụ đề", "Logo", "Sticker"],
            variable=self.presentation_tab,
            command=lambda _: self.render(),
            selected_color=w.JADE_DARK,
            unselected_color=w.SIDE,
            text_color=w.TEXT,
            height=36,
        ).pack(fill="x", padx=4, pady=(0, 15))
        if self.presentation_tab.get() == "Sticker":
            self.render_stickers()
            return
        group = {"Tiêu đề": "title", "Phụ đề": "captions", "Logo": "logo"}[
            self.presentation_tab.get()
        ]
        box = self.section(
            self.presentation_tab.get(),
            "Mặc định tắt; chỉ thêm khi anh bật. Dự án vẫn chỉnh sửa được, không tự xuất.",
        )
        ctk.CTkSwitch(
            box,
            text=f"Bật {self.presentation_tab.get().lower()}",
            variable=self.presentation_values[f"{group}.enabled"],
            command=self.render,
            text_color=w.TEXT,
            progress_color=w.JADE_DARK,
        ).pack(anchor="w", padx=18, pady=16)
        if not self.presentation_values[f"{group}.enabled"].get():
            w.note(
                box, "Đang tắt. Các lựa chọn được giữ nhưng chưa đưa vào video."
            ).pack(fill="x", padx=18, pady=16)
            return
        if group == "title":
            w.label(box, "Nội dung tiêu đề", color=w.MUTED).pack(
                anchor="w", padx=18, pady=5
            )
            text = ctk.CTkTextbox(
                box, height=100, fg_color=w.SIDE, text_color=w.TEXT, wrap="word"
            )
            self.title_editor = text
            text.pack(fill="x", padx=18, pady=(0, 14))
            text.insert("1.0", self.presentation_values["title.text"].get())
            text.bind(
                "<KeyRelease>",
                lambda _: self.presentation_values["title.text"].set(
                    text.get("1.0", "end-1c")
                ),
            )
            text.bind(
                "<FocusOut>",
                lambda _: self.presentation_values["title.text"].set(
                    text.get("1.0", "end-1c")
                ),
            )
            self.presentation_fields(
                box,
                [
                    ("title.start_seconds", "Bắt đầu · giây"),
                    ("title.duration_seconds", "Hiện trong · giây"),
                ],
            )
        elif group == "captions":
            w.note(
                box,
                "Dùng từ và mốc thời gian đã có sau cắt voice, không gọi API nhận dạng mới. Cần đọc lại nội dung; không coi đây là kịch bản đã sửa. Nhóm từ chồng thời gian được giữ chung để bảo vệ mốc gốc.",
                warning=True,
            ).pack(fill="x", padx=18, pady=14)
            self.presentation_fields(
                box,
                [
                    ("captions.max_words", "Số từ mỗi nhóm · mục tiêu"),
                    ("captions.max_characters", "Số ký tự · mục tiêu"),
                ],
            )
        else:
            self.render_logo_fields(box)
            return
        self.render_text_style(box, group)

    def presentation_fields(self, box, fields):
        grid = ctk.CTkFrame(box, fg_color="transparent")
        grid.pack(fill="x", padx=18, pady=10)
        for col in range(3):
            grid.grid_columnconfigure(col, weight=1)
        for index, (key, label) in enumerate(fields):
            cell = ctk.CTkFrame(grid, fg_color="transparent")
            cell.grid(
                row=index // 3, column=index % 3, sticky="ew", padx=(0, 12), pady=6
            )
            w.label(cell, label, color=w.MUTED, wraplength=230).pack(anchor="w", pady=5)
            w.entry(cell, self.presentation_values[key]).pack(fill="x")

    def render_text_style(self, box, group):
        prefix = f"{group}.appearance"
        enabled = [
            label
            for key, label in (
                ("background", "Nền"),
                ("highlight", "Nhấn từ"),
                ("animations", "Hoạt ảnh"),
            )
            if self.presentation_values[f"{prefix}.{key}.enabled"].get()
        ]
        w.note(
            box,
            "Đang bật: " + " · ".join(enabled)
            if enabled
            else "Nền, nhấn từ và hoạt ảnh đang tắt. Mở từng nhóm để tùy chỉnh.",
        ).pack(fill="x", padx=18, pady=(14, 6))
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=8)
        w.label(row, "Nhóm thông số chữ", color=w.MUTED).pack(side="left", padx=(0, 12))
        picker = ctk.CTkOptionMenu(
            row,
            values=["Kiểu chữ", "Vị trí", "Nền & viền", "Nhấn từ", "Hoạt ảnh"],
            command=lambda value: self.change_text_style_section(group, value),
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
            width=180,
        )
        section = self.text_style_sections[group]
        picker.set(section)
        picker.pack(side="left")
        if section == "Vị trí":
            self.presentation_fields(
                box,
                [
                    (f"{prefix}.opacity_percent", "Độ hiện rõ · %"),
                    (f"{prefix}.x_percent", "X · % rộng khung"),
                    (f"{prefix}.y_percent", "Y · % cao khung"),
                ],
            )
        elif section == "Nền & viền":
            self.presentation_fields(
                box,
                [
                    (f"{prefix}.border_width", "Viền · 0–100"),
                    (f"{prefix}.border_color", "Màu viền · #RRGGBB"),
                ],
            )
            ctk.CTkCheckBox(
                box,
                text="Bóng chữ",
                variable=self.presentation_values[f"{prefix}.shadow"],
                text_color=w.TEXT,
                fg_color=w.JADE_DARK,
            ).pack(anchor="w", padx=18, pady=10)
            self.render_text_background(box, group)
        elif section == "Nhấn từ":
            self.render_text_highlight(box, group)
        elif section == "Hoạt ảnh":
            self.render_text_animations(box, group)
        else:
            self.render_text_font(box, group)

    def change_text_style_section(self, group, value):
        self.text_style_sections[group] = value
        self.render()

    def render_text_font(self, box, group):
        prefix = f"{group}.appearance"
        self.presentation_fields(
            box,
            [
                (f"{prefix}.size", "Cỡ chữ · thang CapCut"),
                (f"{prefix}.color", "Màu chữ · #RRGGBB"),
            ],
        )
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=14)
        ctk.CTkCheckBox(
            row,
            text="Chữ đậm",
            variable=self.presentation_values[f"{prefix}.bold"],
            text_color=w.TEXT,
            fg_color=w.JADE_DARK,
        ).pack(side="left", padx=(0, 25))
        fonts = font_options(mate_library())
        selected = self.presentation_values[f"{prefix}.font_resource_id"].get()
        title = (
            fonts[selected].value.name
            if selected in fonts
            else "Font mặc định CapCut"
            if not selected
            else f"Mã font cần kiểm tra: {selected}"
        )
        w.label(box, f"Font: {title}", color=w.JADE).pack(anchor="w", padx=18, pady=8)
        tools = ctk.CTkFrame(box, fg_color="transparent")
        tools.pack(fill="x", padx=18, pady=8)
        field = w.entry(tools, self.font_query, placeholder_text="Tìm font theo tên…")
        field.pack(side="left", fill="x", expand=True, padx=(0, 8))
        field.bind("<Return>", lambda _: self.render())
        w.button(tools, "Tìm font", self.render, width=90).pack(side="right")
        query = self.font_query.get().strip().casefold()
        matches = {
            f"{item.value.name} · {resource_id}": resource_id
            for resource_id, item in fonts.items()
            if query and (query in item.value.name.casefold() or query in resource_id)
        }
        choices = ["Font mặc định CapCut", *list(matches)[:30]]

        def choose(label):
            self.presentation_values[f"{prefix}.font_resource_id"].set(
                matches.get(label, "")
            )
            self.render()

        picker = ctk.CTkOptionMenu(
            box,
            values=choices,
            command=choose,
            width=320,
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
        )
        picker.set("Chọn font trong kết quả…")
        picker.pack(anchor="w", padx=18, pady=10)
        note = (
            f"{len(matches)} kết quả; hiển thị tối đa 30. Thu hẹp từ tìm kiếm nếu cần. "
            if query
            else "Nhập tên để tìm trong thư viện font. "
        )
        w.note(
            box,
            note
            + "Tên font trong repo chưa chứng minh đã tải hoặc hỗ trợ đủ dấu tiếng Việt; cần xem bản dựng thật.",
        ).pack(fill="x", padx=18, pady=14)

    def render_text_animations(self, box, group):
        prefix = f"{group}.appearance.animations"
        ctk.CTkSwitch(
            box,
            text="Hoạt ảnh chữ · tùy chọn nâng cao",
            variable=self.presentation_values[f"{prefix}.enabled"],
            command=self.render,
            text_color=w.TEXT,
            progress_color=w.JADE_DARK,
        ).pack(anchor="w", padx=18, pady=(18, 10))
        if not self.presentation_values[f"{prefix}.enabled"].get():
            return
        w.note(
            box,
            "Dùng mẫu CapCut đúng loại; chưa xác minh preview/quyền dùng. Chỉ áp cho nhóm chữ này, không đổi mốc lời hoặc hoạt ảnh B-roll. Lặp chạy trong phần còn lại sau vào/trước ra, không phải karaoke.",
            warning=True,
        ).pack(fill="x", padx=18, pady=10)
        for field, kind, title in (
            ("intro_id", "in", "Xuất hiện"),
            ("outro_id", "out", "Biến mất"),
            ("loop_id", "loop", "Lặp khi đang hiện"),
        ):
            try:
                options = animation_options(kind, media="text")
            except (OSError, ValueError):
                w.note(
                    box,
                    f"{title}: chưa đọc được catalog; giữ nguyên lựa chọn.",
                    warning=True,
                ).pack(padx=18, pady=6)
                continue
            key = f"{prefix}.{field}"
            current = self.presentation_values[key].get()
            if not options and not current:
                w.note(box, f"{title}: chưa có mẫu đúng loại để chọn.").pack(
                    anchor="w", padx=18, pady=6
                )
                continue
            labels = {"Không dùng": ""} | {
                f"{item['name']} · {rid}": rid for rid, item in options.items()
            }
            if current and current not in options:
                labels[f"Chưa đối chiếu · {current}"] = current
            w.label(box, title, color=w.MUTED).pack(anchor="w", padx=18, pady=(12, 4))
            picker = ctk.CTkOptionMenu(
                box,
                values=list(labels),
                width=400,
                fg_color=w.RAISED,
                button_color=w.JADE_DARK,
                command=lambda label, k=key, choices=labels: self.presentation_values[
                    k
                ].set(choices[label]),
            )
            picker.set(next(label for label, rid in labels.items() if rid == current))
            picker.pack(anchor="w", padx=18, pady=6)
        self.presentation_fields(
            box, [(f"{prefix}.duration_ms", "Thời lượng vào/ra · 100–2000 ms")]
        )
        w.note(
            box,
            "Đoạn chữ ngắn: tự rút thời lượng vào/ra để giữ chỗ cho lặp, không chồng hoặc vượt đoạn. Hoạt ảnh B-roll và chữ được chọn riêng.",
        ).pack(fill="x", padx=18, pady=10)

    def render_text_highlight(self, box, group):
        prefix = f"{group}.appearance.highlight"
        ctk.CTkSwitch(
            box,
            text="Nhấn từ/cụm từ bằng màu riêng",
            variable=self.presentation_values[f"{prefix}.enabled"],
            command=self.render,
            text_color=w.TEXT,
            progress_color=w.JADE_DARK,
        ).pack(anchor="w", padx=18, pady=(18, 10))
        if not self.presentation_values[f"{prefix}.enabled"].get():
            return
        w.note(
            box,
            "Mỗi dòng một từ/cụm từ, ví dụ VIP hoặc bạch nguyệt quang. Khớp nguyên từ, không phân biệt hoa/thường nhưng giữ dấu. Tô mọi lần xuất hiện trong từng đoạn chữ, không sửa nội dung hay timestamp. Đây không phải karaoke chạy theo tiếng đọc.",
        ).pack(fill="x", padx=18, pady=8)
        terms = ctk.CTkTextbox(
            box, height=90, fg_color=w.SIDE, text_color=w.TEXT, wrap="word"
        )
        terms.pack(fill="x", padx=18, pady=8)
        self.highlight_editors[f"{prefix}.terms"] = terms
        terms.insert("1.0", self.presentation_values[f"{prefix}.terms"].get())
        for event in ("<KeyRelease>", "<FocusOut>"):
            terms.bind(
                event,
                lambda _, field=terms, key=f"{prefix}.terms": self.presentation_values[
                    key
                ].set(field.get("1.0", "end-1c")),
            )
        self.presentation_fields(box, [(f"{prefix}.color", "Màu nhấn · #RRGGBB")])
        ctk.CTkCheckBox(
            box,
            text="Chữ nhấn đậm",
            variable=self.presentation_values[f"{prefix}.bold"],
            text_color=w.TEXT,
            fg_color=w.JADE_DARK,
        ).pack(anchor="w", padx=18, pady=10)

    def render_text_background(self, box, group):
        prefix = f"{group}.appearance.background"
        ctk.CTkSwitch(
            box,
            text="Nền chữ · giúp dễ đọc trên cảnh sáng",
            variable=self.presentation_values[f"{prefix}.enabled"],
            command=self.render,
            text_color=w.TEXT,
            progress_color=w.JADE_DARK,
        ).pack(anchor="w", padx=18, pady=14)
        if not self.presentation_values[f"{prefix}.enabled"].get():
            return
        picker = ctk.CTkOptionMenu(
            box,
            values=["Kiểu nền 1", "Kiểu nền 2"],
            command=lambda label: self.presentation_values[f"{prefix}.style"].set(
                label[-1]
            ),
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
        )
        picker.set(f"Kiểu nền {self.presentation_values[f'{prefix}.style'].get()}")
        picker.pack(anchor="w", padx=18, pady=10)
        self.presentation_fields(
            box,
            [
                (f"{prefix}.color", "Màu nền · #RRGGBB"),
                (f"{prefix}.opacity_percent", "Độ hiện rõ · %"),
                (f"{prefix}.corner_percent", "Bo góc · 0–100"),
                (f"{prefix}.width_percent", "Mở rộng ngang · 0–100"),
                (f"{prefix}.height_percent", "Mở rộng dọc · 0–100"),
                (f"{prefix}.x_percent", "Dịch nền ngang · −50 đến 50"),
                (f"{prefix}.y_percent", "Dịch nền dọc · −50 đến 50"),
            ],
        )
        w.note(
            box,
            "Thông số riêng của nền chữ, không phải % khung video. Cần xem bản dựng thật để kiểm tra nền có che sản phẩm không.",
        ).pack(fill="x", padx=18, pady=12)

    def render_logo_fields(self, box):
        path = self.presentation_values["logo.path"].get()
        w.note(box, Path(path).name if path else "Chưa chọn logo").pack(
            fill="x", padx=18, pady=8
        )
        w.button(box, "Chọn ảnh logo…", self.choose_logo, width=180).pack(
            anchor="w", padx=18, pady=10
        )
        self.presentation_fields(
            box,
            [
                ("logo.scale_percent", "Tỷ lệ · %"),
                ("logo.opacity_percent", "Độ hiện rõ · %"),
                ("logo.x_percent", "X · % rộng khung"),
                ("logo.y_percent", "Y · % cao khung"),
                ("logo.start_seconds", "Bắt đầu · giây"),
                ("logo.duration_seconds", "Thời lượng · trống = tới cuối"),
            ],
        )
        w.note(
            box,
            "Logo ở track riêng, luôn tắt tiếng; không áp màu/Làn da của B-roll. File được sao chép nguyên vẹn và kiểm tra hash, giữ nguyên tên nguồn.",
        ).pack(fill="x", padx=18, pady=14)

    def choose_logo(self):
        if self.app.busy:
            return
        path = filedialog.askopenfilename(
            parent=self,
            title="Chọn logo",
            filetypes=[("Ảnh logo", "*.png *.jpg *.jpeg *.webp")],
        )
        if not path:
            return

        def inspect():
            resolved = str(Path(path).resolve())
            digest = file_hash(Path(resolved))
            validate_logo(resolved, digest)
            return resolved, digest

        def received(result):
            self.presentation_values["logo.path"].set(result[0])
            self.presentation_values["logo.sha256"].set(result[1])
            self.render()

        self.app.run(inspect, "Đang kiểm tra ảnh logo · chưa chỉnh dự án", received)
