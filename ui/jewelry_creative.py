from __future__ import annotations

import customtkinter as ctk

from core.jewelry.animations import animation_options
from core.jewelry.color_catalog import HSL_CHANNELS, color_parameters
from core.jewelry.creative import material_options
from core.jewelry.creative_models import (
    CreativeSettings,
    FilterScope,
    VideoAnimationSettings,
)
from core.jewelry.draft import mate_library
from core.jewelry.effect_parameters import validate_effect_parameters
from core.jewelry.material_catalog import catalog, with_selected_items
from core.jewelry.settings import KNOWN_PARAMETERS

from . import jewelry_widgets as w
from .jewelry_effect_parameters import EffectParametersUI

CREATIVE_TABS = {
    "Bộ lọc màu": "color_filter",
    "Hiệu ứng": "effects",
    "Khung hình": "framing",
    "Chuyển động": "motion",
    "Hoạt ảnh": "animations",
    "Mặt nạ": "mask",
}
MOTION_LABELS = {
    "Không dùng": "none",
    "Phóng gần nhẹ": "zoom_in",
    "Thu xa nhẹ": "zoom_out",
    "Dịch trái": "pan_left",
    "Dịch phải": "pan_right",
}
MASK_LABELS = {
    "Tròn": "circle",
    "Chữ nhật": "rectangle",
    "Ngang": "horizontal",
    "Trái tim": "heart",
    "Ngôi sao": "star",
}
FRAMING_LABELS = {
    "Giữ cách căn hiện tại": None,
    "Vừa khung · giữ trọn hình": "fit",
    "Lấp đầy · cắt bớt mép": "fill",
}
FILTER_SCOPE_LABELS = {
    "Toàn bộ B-roll": "all",
    "Nhóm cảnh mở đầu": "opening",
    "Nhóm cảnh ở giữa": "middle",
    "Nhóm cảnh kết": "ending",
}


class CreativeSettingsUI(EffectParametersUI):
    def init_creative(self):
        creative = self.draft.automation.creative if self.draft.automation else None
        self.creative_enabled = creative is not None
        creative = creative or CreativeSettings()
        self.init_effect_parameters(creative.effects)
        self.filter_scope_configured = creative.color_filter.scope is not None
        scope = creative.color_filter.scope or FilterScope()
        self.filter_scope_mode = ctk.StringVar(value=scope.mode)
        self.filter_scope_count = ctk.StringVar(value=str(scope.edge_shots))
        for variable in (self.filter_scope_mode, self.filter_scope_count):
            variable.trace_add("write", lambda *_: self.filter_scope_changed())
        self.creative_values = {}
        self.effect_ids = set(creative.effects.resource_ids)
        for group, values in creative.model_dump().items():
            if group == "animations":
                continue
            for field, value in values.items():
                if field in {
                    "resource_ids",
                    "scope",
                    "parameter_overrides",
                    "parameter_schema_bindings",
                }:
                    continue
                variable = (
                    ctk.BooleanVar(value=value)
                    if isinstance(value, bool)
                    else ctk.StringVar(value="" if value is None else str(value))
                )
                variable.trace_add("write", lambda *_: self.creative_changed())
                self.creative_values[f"{group}.{field}"] = variable
        self.animations_configured = creative.animations is not None
        animations = creative.animations or VideoAnimationSettings()
        self.animation_values = {}
        for field, value in animations.model_dump().items():
            variable = (
                ctk.BooleanVar(value=value)
                if isinstance(value, bool)
                else ctk.StringVar(value=str(value))
            )
            variable.trace_add("write", lambda *_: self.animations_changed())
            self.animation_values[field] = variable
        self.creative_tab = ctk.StringVar(value="Bộ lọc màu")
        self.creative_query = ctk.StringVar(value="")
        self.creative_filter = ctk.StringVar(value="Tất cả")
        self.creative_page = 0
        self.image_group = ctk.StringVar(value="Làn da")
        self.hsl_channel = ctk.StringVar(value="Đỏ")

    def creative_changed(self):
        self.creative_enabled = True
        self.auto_changed()

    def filter_scope_changed(self):
        self.filter_scope_configured = True
        self.creative_changed()

    def animations_changed(self):
        self.animations_configured = True
        self.creative_changed()

    def gather_creative(self):
        if not self.creative_enabled:
            return None
        data = {}
        for key, variable in self.creative_values.items():
            group, field = key.split(".")
            value = variable.get()
            if key == "framing.mode" and not value:
                value = None
            data.setdefault(group, {})[field] = (
                value.replace(",", ".") if isinstance(value, str) else value
            )
        data["effects"]["resource_ids"] = sorted(self.effect_ids)
        data["effects"]["parameter_overrides"] = self.gather_effect_parameters()
        data["effects"]["parameter_schema_bindings"] = self.effect_parameter_bindings
        data["animations"] = (
            {field: variable.get() for field, variable in self.animation_values.items()}
            if self.animations_configured
            else None
        )
        data["color_filter"]["scope"] = (
            {
                "mode": self.filter_scope_mode.get(),
                "edge_shots": self.filter_scope_count.get(),
            }
            if self.filter_scope_configured
            else None
        )
        settings = CreativeSettings.model_validate(data)
        validate_effect_parameters(settings.effects)
        return settings

    def render_creative(self):
        tabs = ctk.CTkSegmentedButton(
            self.body,
            values=list(CREATIVE_TABS),
            variable=self.creative_tab,
            command=lambda _: self.reset_creative_search(),
            selected_color=w.JADE_DARK,
            unselected_color=w.SIDE,
            text_color=w.TEXT,
            height=36,
        )
        tabs.pack(fill="x", padx=4, pady=(0, 15))
        group = CREATIVE_TABS[self.creative_tab.get()]
        box = self.section(
            self.creative_tab.get(),
            "Tùy chọn bổ sung, mặc định tắt. Số được ghi/đọc lại trong draft; vẫn cần xem bản dựng thật để xác minh hình ảnh.",
        )
        if group == "animations":
            self.render_video_animations(box)
            return
        if group != "motion":
            ctk.CTkSwitch(
                box,
                text="Bật cho bản dựng mới",
                variable=self.creative_values[f"{group}.enabled"],
                command=self.render,
                text_color=w.TEXT,
                progress_color=w.JADE_DARK,
            ).pack(anchor="w", padx=18, pady=14)
            if not self.creative_values[f"{group}.enabled"].get():
                w.note(
                    box, "Đang tắt. Các lựa chọn trước vẫn được giữ, chưa áp lên video."
                ).pack(fill="x", padx=18, pady=14)
                return
        if group == "color_filter":
            self.creative_fields(box, [("color_filter.intensity", "Cường độ · 0–100")])
            self.render_filter_scope(box)
            self.render_material_choices(box, "filter")
        elif group == "effects":
            self.creative_fields(
                box, [("effects.every_n_shots", "Một hiệu ứng mỗi N cảnh")]
            )
            w.note(
                box,
                "Chỉ dùng mục đã tick, luân phiên trong pool. Giữ thông số gốc, trừ những mục anh chủ động tùy chỉnh bên dưới; không dùng một thang cường độ chung cho mọi hiệu ứng.",
            ).pack(fill="x", padx=18, pady=8)
            self.render_effect_parameters(box)
            self.render_material_choices(box, "effects2")
        elif group == "framing":
            picker = ctk.CTkOptionMenu(
                box,
                values=list(FRAMING_LABELS),
                command=lambda label: self.creative_values["framing.mode"].set(
                    FRAMING_LABELS[label] or ""
                ),
                fg_color=w.RAISED,
                button_color=w.JADE_DARK,
                width=280,
            )
            picker.set(
                next(
                    label
                    for label, value in FRAMING_LABELS.items()
                    if (value or "") == self.creative_values["framing.mode"].get()
                )
            )
            picker.pack(anchor="w", padx=18, pady=16)
            w.note(
                box,
                "Tự căn riêng từng nguồn, giữ tỷ lệ hình. Lấp đầy có thể cắt mất vòng ở mép: cần kiểm tra bố cục thật. Tỷ lệ 100%, X/Y = 0 là kết quả căn giữa; chỉnh tay hoặc pan có thể làm lộ viền.",
            ).pack(fill="x", padx=18, pady=8)
            self.creative_fields(
                box,
                [
                    ("framing.scale_percent", "Tinh chỉnh tỷ lệ · %"),
                    ("framing.rotation", "Xoay · độ"),
                    ("framing.opacity_percent", "Độ hiện rõ · %"),
                    ("framing.x_percent", "X · % rộng khung"),
                    ("framing.y_percent", "Y · % cao khung"),
                ],
            )
        elif group == "motion":
            picker = ctk.CTkOptionMenu(
                box,
                values=list(MOTION_LABELS),
                command=lambda label: self.creative_values["motion.mode"].set(
                    MOTION_LABELS[label]
                ),
                fg_color=w.RAISED,
                button_color=w.JADE_DARK,
                width=240,
            )
            picker.set(
                next(
                    label
                    for label, value in MOTION_LABELS.items()
                    if value == self.creative_values["motion.mode"].get()
                )
            )
            picker.pack(anchor="w", padx=18, pady=16)
            self.creative_fields(
                box, [("motion.amount_percent", "Biên độ nhẹ · 1–15%")]
            )
            w.note(
                box,
                "Chỉ chuyển động trong cảnh. Chuyển cảnh template ở mọi mối nối vẫn được giữ; không dùng keyframe thay thế chuyển cảnh.",
            ).pack(fill="x", padx=18, pady=14)
        elif group == "mask":
            picker = ctk.CTkOptionMenu(
                box,
                values=list(MASK_LABELS),
                command=self.select_mask,
                fg_color=w.RAISED,
                button_color=w.JADE_DARK,
                width=240,
            )
            picker.set(
                next(
                    label
                    for label, value in MASK_LABELS.items()
                    if value == self.creative_values["mask.shape"].get()
                )
            )
            picker.pack(anchor="w", padx=18, pady=16)
            fields = [
                ("mask.height_percent", "Chiều cao · % nguồn"),
                ("mask.feather", "Mềm viền · 0–100"),
                ("mask.rotation", "Xoay · độ"),
                ("mask.x_percent", "X · % rộng nguồn"),
                ("mask.y_percent", "Y · % cao nguồn"),
            ]
            if self.creative_values["mask.shape"].get() == "rectangle":
                fields.insert(1, ("mask.width_percent", "Chiều rộng · % nguồn"))
            self.creative_fields(box, fields)
            ctk.CTkCheckBox(
                box,
                text="Đảo vùng mặt nạ",
                variable=self.creative_values["mask.invert"],
                text_color=w.TEXT,
                fg_color=w.JADE_DARK,
            ).pack(anchor="w", padx=18, pady=16)

    def select_mask(self, label):
        self.creative_values["mask.shape"].set(MASK_LABELS[label])
        self.render()

    def render_video_animations(self, box):
        ctk.CTkSwitch(
            box,
            text="Bật hoạt ảnh vào / ra cho B-roll",
            variable=self.animation_values["enabled"],
            command=self.render,
            text_color=w.TEXT,
            progress_color=w.JADE_DARK,
        ).pack(anchor="w", padx=18, pady=14)
        if not self.animation_values["enabled"].get():
            w.note(
                box, "Đang tắt. Giữ các lựa chọn cũ; không thêm hoạt ảnh vào bản dựng."
            ).pack(fill="x", padx=18, pady=12)
            return
        w.note(
            box,
            "Chỉ liệt kê mã có mẫu CapCut xác định đúng loại vào/ra. Chưa xác minh phát native hoặc quyền dùng. Hoạt ảnh không thay chuyển cảnh template tại các mối nối.",
            warning=True,
        ).pack(fill="x", padx=18, pady=10)
        for field, kind, title in (
            ("intro_id", "in", "Hoạt ảnh vào"),
            ("outro_id", "out", "Hoạt ảnh ra"),
        ):
            w.label(box, title, color=w.MUTED).pack(anchor="w", padx=18, pady=(12, 4))
            try:
                options = animation_options(kind)
            except (OSError, ValueError):
                w.note(
                    box, "Catalog đang cần kiểm tra; giữ nguyên lựa chọn.", warning=True
                ).pack(padx=18, pady=8)
                continue
            labels = {"Không dùng": ""} | {
                f"{item['name']} · {rid}": rid for rid, item in options.items()
            }
            current = self.animation_values[field].get()
            if current and current not in options:
                labels[f"Chưa đối chiếu · {current}"] = current
            picker = ctk.CTkOptionMenu(
                box,
                values=list(labels),
                command=lambda label, f=field, choices=labels: self.animation_values[
                    f
                ].set(choices[label]),
                fg_color=w.RAISED,
                button_color=w.JADE_DARK,
                width=400,
            )
            picker.set(next(label for label, rid in labels.items() if rid == current))
            picker.pack(anchor="w", padx=18, pady=6)
        w.label(box, "Phạm vi áp dụng", color=w.MUTED).pack(
            anchor="w", padx=18, pady=(16, 4)
        )
        scope_labels = {"Chỉ đầu và cuối video": "edges", "Mỗi cảnh B-roll": "all"}
        scope = ctk.CTkOptionMenu(
            box,
            values=list(scope_labels),
            command=lambda label: self.animation_values["scope"].set(
                scope_labels[label]
            ),
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
            width=260,
        )
        scope.set(
            next(
                label
                for label, value in scope_labels.items()
                if value == self.animation_values["scope"].get()
            )
        )
        scope.pack(anchor="w", padx=18, pady=6)
        w.label(box, "Thời lượng mỗi hoạt ảnh · 100–2000 ms", color=w.MUTED).pack(
            anchor="w", padx=18, pady=(16, 4)
        )
        w.entry(box, self.animation_values["duration_ms"], width=120).pack(
            anchor="w", padx=18, pady=6
        )
        w.note(
            box,
            "Cảnh ngắn: tự rút thời lượng để hai hoạt ảnh không chồng nhau hoặc vượt cảnh. Logo và chữ giữ riêng, không nhận hoạt ảnh B-roll.",
        ).pack(fill="x", padx=18, pady=12)

    def render_filter_scope(self, box):
        def choose(label):
            self.filter_scope_mode.set(FILTER_SCOPE_LABELS[label])
            self.render()

        picker = ctk.CTkOptionMenu(
            box,
            values=list(FILTER_SCOPE_LABELS),
            command=choose,
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
            width=240,
        )
        picker.set(
            next(
                label
                for label, mode in FILTER_SCOPE_LABELS.items()
                if mode == self.filter_scope_mode.get()
            )
        )
        picker.pack(anchor="w", padx=18, pady=12)
        mode = self.filter_scope_mode.get()
        if mode != "all":
            w.label(
                box,
                "Số cảnh đầu/cuối loại khỏi nhóm giữa"
                if mode == "middle"
                else "Số cảnh trong nhóm",
                color=w.MUTED,
            ).pack(anchor="w", padx=18, pady=4)
            w.entry(box, self.filter_scope_count, width=100).pack(
                anchor="w", padx=18, pady=6
            )
        w.note(
            box,
            "Nhóm tính theo thứ tự B-roll riêng từng video, không gồm logo. Với nhóm giữa, bỏ N cảnh đầu và N cảnh cuối. Nếu nhóm rỗng sẽ báo để chỉnh lại, không tự áp lên toàn clip. Màu cơ bản/HSL/Làn da vẫn theo preset chung.",
        ).pack(fill="x", padx=18, pady=10)

    def creative_fields(self, box, fields):
        grid = ctk.CTkFrame(box, fg_color="transparent")
        grid.pack(fill="x", padx=18, pady=10)
        for col in range(3):
            grid.grid_columnconfigure(col, weight=1)
        for index, (key, title) in enumerate(fields):
            cell = ctk.CTkFrame(grid, fg_color="transparent")
            cell.grid(
                row=index // 3, column=index % 3, sticky="ew", padx=(0, 12), pady=7
            )
            w.label(cell, title, color=w.MUTED).pack(anchor="w", pady=5)
            w.entry(cell, self.creative_values[key]).pack(fill="x")

    def reset_creative_search(self):
        self.creative_query.set("")
        self.creative_filter.set("Tất cả")
        self.creative_page = 0
        self.render()

    def render_material_choices(self, box, panel):
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=12)
        field = w.entry(
            row, self.creative_query, placeholder_text="Tìm theo tên hoặc mã…"
        )
        field.pack(side="left", fill="x", expand=True, padx=(0, 8))

        def search():
            self.creative_page = 0
            self.render()

        field.bind("<Return>", lambda _: search())
        w.button(row, "Tìm", search, width=70).pack(side="right")
        ctk.CTkOptionMenu(
            row,
            values=["Tất cả", "Đã chọn", "Có ánh xạ draft"],
            variable=self.creative_filter,
            command=lambda _: search(),
            width=165,
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
        ).pack(side="right", padx=8)
        query = self.creative_query.get().strip().casefold()
        selected = (
            {self.creative_values["color_filter.resource_id"].get()}
            if panel == "filter"
            else self.effect_ids
        )
        try:
            mapped = material_options(panel, mate_library())
            mode = self.creative_filter.get()
            items = [
                item
                for item in with_selected_items(catalog(panel), selected)
                if (
                    not query
                    or query in item.title.casefold()
                    or query in item.resource_id
                )
                and (mode != "Đã chọn" or item.resource_id in selected)
                and (
                    mode != "Có ánh xạ draft"
                    or (item.listed and item.resource_id in mapped)
                )
            ]
        except (OSError, ValueError):
            w.note(
                box,
                "Catalog đang cần kiểm tra; giữ nguyên lựa chọn đã lưu.",
                warning=True,
            ).pack(padx=18, pady=12)
            return
        w.label(box, f"Đã chọn: {len(selected - {''})} mục", color=w.JADE).pack(
            anchor="w", padx=18, pady=6
        )
        pages = max(1, (len(items) + 9) // 10)
        self.creative_page = min(self.creative_page, pages - 1)
        for item in items[self.creative_page * 10 : self.creative_page * 10 + 10]:
            row = ctk.CTkFrame(box, fg_color=w.SIDE)
            row.pack(fill="x", padx=18, pady=3)
            checked = ctk.BooleanVar(value=item.resource_id in selected)
            ctk.CTkCheckBox(
                row,
                text=f"{item.title} · {item.commercial_status.upper()}",
                variable=checked,
                text_color=w.TEXT,
                fg_color=w.JADE_DARK,
                command=lambda i=item, v=checked: self.select_material(
                    panel, i.resource_id, v.get()
                ),
            ).pack(anchor="w", padx=12, pady=10)
            w.label(
                row,
                "Thiếu catalog · bỏ tick để loại riêng mục này"
                if not item.listed
                else "Có ánh xạ draft; chờ preview native"
                if item.resource_id in mapped
                else "Chờ bổ sung ánh xạ request",
                size=11,
                color=w.MUTED
                if item.listed and item.resource_id in mapped
                else w.WARNING,
            ).pack(anchor="w", padx=12, pady=(0, 10))
            w.label(row, item.resource_id, size=10, color=w.MUTED).pack(
                anchor="w", padx=12, pady=(0, 8)
            )
        if not items:
            w.note(box, "Không có mục khớp từ tìm kiếm.").pack(padx=18, pady=16)
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=14)
        w.button(
            row,
            "← Trước",
            lambda: self.change_material_page(-1),
            width=90,
            state="normal" if self.creative_page else "disabled",
        ).pack(side="left")
        w.label(
            row,
            f"Trang {self.creative_page + 1}/{pages} · {len(items)} mục",
            color=w.MUTED,
        ).pack(side="left", padx=15)
        w.button(
            row,
            "Sau →",
            lambda: self.change_material_page(1),
            width=90,
            state="normal" if self.creative_page + 1 < pages else "disabled",
        ).pack(side="right")

    def select_material(self, panel, resource_id, checked):
        if panel == "filter":
            self.creative_values["color_filter.resource_id"].set(
                resource_id if checked else ""
            )
        else:
            if checked:
                self.effect_ids.add(resource_id)
            else:
                self.effect_ids.discard(resource_id)
            self.creative_changed()
        self.render()

    def change_material_page(self, delta):
        self.creative_page += delta
        self.render()

    def render_color_controls(self):
        ctk.CTkSegmentedButton(
            self.body,
            values=["Làn da", "Màu cơ bản", "HSL"],
            variable=self.image_group,
            command=lambda _: self.render(),
            selected_color=w.JADE_DARK,
            unselected_color=w.SIDE,
            text_color=w.TEXT,
            height=36,
        ).pack(fill="x", padx=4, pady=(0, 15))
        group = {"Làn da": "skin", "Màu cơ bản": "basic", "HSL": "hsl"}[
            self.image_group.get()
        ]
        box = self.section(
            self.image_group.get(),
            "Giữ số đang dùng; chỉ thêm thông số cần chỉnh. Các mục bổ sung có ánh xạ draft, chưa thay việc kiểm tra trên CapCut.",
        )
        channel = None
        if group == "hsl":
            ctk.CTkOptionMenu(
                box,
                values=list(HSL_CHANNELS.values()),
                variable=self.hsl_channel,
                command=lambda _: self.render(),
                fg_color=w.RAISED,
                button_color=w.JADE_DARK,
            ).pack(anchor="w", padx=18, pady=12)
            channel = next(
                key
                for key, value in HSL_CHANNELS.items()
                if value == self.hsl_channel.get()
            )
        targets = [
            target
            for target in self.draft.targets
            if target.key.split(".")[0] == group
            and (channel is None or target.channel == channel)
        ]
        grid = ctk.CTkFrame(box, fg_color="transparent")
        grid.pack(fill="x", padx=18, pady=12)
        for col in range(3):
            grid.grid_columnconfigure(col, weight=1)
        for index, target in enumerate(targets):
            cell = ctk.CTkFrame(grid, fg_color="transparent")
            cell.grid(
                row=index // 3, column=index % 3, sticky="ew", padx=(0, 12), pady=8
            )
            w.label(cell, target.label, color=w.MUTED, wraplength=230, anchor="w").pack(
                anchor="w", pady=(0, 5)
            )
            w.entry(cell, self.target_values[target.key]).pack(fill="x")
            if target.import_id:
                badge = w.label(cell, "Đã đối chiếu từ ảnh", color=w.JADE, size=10)
                badge.pack(anchor="w", pady=3)
                self.proof_badges[target.key] = badge
            if target.key not in KNOWN_PARAMETERS:
                w.button(
                    cell,
                    "Bỏ mục này",
                    lambda key=target.key: self.remove_color_target(key),
                    width=105,
                ).pack(anchor="w", pady=5)
        present = {target.key for target in self.draft.targets}
        options = {
            target.label: target
            for target in color_parameters()
            if target.key not in present
            and target.key.startswith(group + ".")
            and (channel is None or target.channel == channel)
        }
        if options:
            picker = ctk.CTkOptionMenu(
                box,
                values=["Thêm thông số…", *options],
                command=lambda label: self.add_color_target(options.get(label)),
                width=280,
                fg_color=w.RAISED,
                button_color=w.JADE_DARK,
            )
            picker.pack(anchor="w", padx=18, pady=14)
        if group == "skin":
            w.note(
                box,
                "Chọn toàn bộ B-roll trên PC, không chọn logo/overlay; cuộn kiểm tra đủ bốn mục. Mục bị khóa phải báo rõ và xin duyệt ngoại lệ.",
            ).pack(fill="x", padx=18, pady=12)
        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(fill="x", padx=4, pady=10)
        w.button(row, "Nhập thông số từ ảnh…", self.open_import, width=230).pack(
            side="left"
        )
        w.button(row, "Khôi phục mặc định", self.reset, width=155).pack(side="right")
        self.refresh_proof_badges()

    def add_color_target(self, target):
        if target is None or target.key in self.target_values:
            return
        self.draft.targets.append(target)
        variable = ctk.StringVar(value=f"{target.value:g}")
        variable.trace_add("write", lambda *_: self.changed())
        self.target_values[target.key] = variable
        self.changed()
        self.render()

    def remove_color_target(self, key):
        if key in KNOWN_PARAMETERS:
            return
        self.draft.targets = [
            target for target in self.draft.targets if target.key != key
        ]
        self.target_values.pop(key, None)
        self.changed()
        self.render()
