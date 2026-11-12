from __future__ import annotations

import sqlite3
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image

from core.jewelry.automation import AutomationSettings
from core.jewelry.connections import check_connection
from core.jewelry.credentials import PROVIDERS, CredentialError, CredentialStore
from core.jewelry.material_catalog import (
    cache_covers,
    catalog,
    cover_path,
    with_selected_items,
)
from core.jewelry.material_previews import cached_motion_info, load_motion_cover
from core.jewelry.transition_pool import transition_metadata

from . import jewelry_widgets as w
from .jewelry_material_preview import MaterialPreview
from .jewelry_resource_audit import ResourceAuditUI


class AutomationSettingsUI(ResourceAuditUI):
    def init_automation(self):
        self.init_resource_audit()
        if not hasattr(self, "connection_results"):
            self.connection_results = {}
            self.connection_epochs = {}
        auto = self.draft.automation or AutomationSettings()
        self.auto_enabled = self.draft.automation is not None
        self.transition_ids = set(auto.transitions.resource_ids)
        self.catalog_page = 0
        self.catalog_query = ctk.StringVar(value="")
        self.catalog_filter = ctk.StringVar(value="Tất cả")
        self.auto_values = {
            "mode": ctk.StringVar(value=auto.transitions.mode),
            "duration_ms": ctk.StringVar(value=str(auto.transitions.duration_ms)),
            "avoid_adjacent_repeat": ctk.BooleanVar(
                value=auto.transitions.avoid_adjacent_repeat
            ),
            "minimum_seconds": ctk.StringVar(value=str(auto.pacing.minimum_seconds)),
            "target_seconds": ctk.StringVar(value=str(auto.pacing.target_seconds)),
            "maximum_seconds": ctk.StringVar(value=str(auto.pacing.maximum_seconds)),
            "music_fade_in_ms": ctk.StringVar(value=str(auto.music_fade_in_ms)),
            "music_fade_out_ms": ctk.StringVar(value=str(auto.music_fade_out_ms)),
            "backend_mode": ctk.StringVar(value=auto.backend_mode),
        }
        self.voice_layers = list(auto.voice.layers)
        self.voice_active_layer = 0
        for variable in self.auto_values.values():
            variable.trace_add("write", lambda *_: self.auto_changed())

    def auto_changed(self):
        self.auto_enabled = True
        self.changed()

    def gather_automation(self):
        if not self.auto_enabled:
            return None
        value = lambda key: self.auto_values[key].get()
        return AutomationSettings.model_validate(
            {
                "transitions": {
                    "resource_ids": sorted(self.transition_ids),
                    "mode": value("mode"),
                    "duration_ms": int(value("duration_ms")),
                    "avoid_adjacent_repeat": value("avoid_adjacent_repeat"),
                },
                "pacing": {
                    key: float(value(key).replace(",", "."))
                    for key in ("minimum_seconds", "target_seconds", "maximum_seconds")
                },
                "voice": {"layers": self.voice_layers},
                "music_fade_in_ms": int(value("music_fade_in_ms")),
                "music_fade_out_ms": int(value("music_fade_out_ms")),
                "backend_mode": value("backend_mode"),
                "creative": self.gather_creative(),
                "presentation": self.gather_presentation(),
            }
        )

    def auto_fields(self, box, fields):
        grid = ctk.CTkFrame(box, fg_color="transparent")
        grid.pack(fill="x", padx=18, pady=(0, 18))
        for index, (key, title) in enumerate(fields):
            grid.grid_columnconfigure(index, weight=1)
            cell = ctk.CTkFrame(grid, fg_color="transparent")
            cell.grid(row=0, column=index, sticky="ew", padx=(0, 12))
            w.label(cell, title, color=w.MUTED).pack(anchor="w", pady=6)
            w.entry(cell, self.auto_values[key]).pack(fill="x")

    def render_auto(self):
        self.render_presets()
        box = self.section(
            "Dựng tự động · theo từng lô",
            "Chỉnh những gì thường dùng trước. Cấu hình được chụp riêng khi tạo lô; không đổi các dự án đang có.",
        )
        for title, tab in [
            ("01  Chọn chuyển cảnh được phép dùng", "Chuyển cảnh"),
            ("02  Chọn giọng gốc, một lớp hoặc hai lớp", "Giọng nói"),
            ("03  Cân giọng đọc và nhạc nền", "Phối âm"),
            ("04  Màu, HSL và Làn da", "Hình ảnh & Làn da"),
        ]:
            w.button(
                box, title, lambda t=tab: self.open_settings_tab(t), width=340
            ).pack(anchor="w", padx=18, pady=6)
        pacing = self.section(
            "Nhịp B-roll",
            "Chia theo ý lời nói; câu khoảng 5 giây nên có khoảng hai cảnh đúng sản phẩm.",
        )
        self.auto_fields(
            pacing,
            [
                ("minimum_seconds", "Ngắn nhất · giây"),
                ("target_seconds", "Mục tiêu · giây"),
                ("maximum_seconds", "Dài nhất · giây"),
            ],
        )
        box = self.section(
            "Cách vận hành",
            "Request-only dừng ở mục chưa hỗ trợ, không tự chuyển sang thao tác màn hình.",
        )
        for title, value in [
            ("Ưu tiên request; báo rõ bước cần kiểm tra trên CapCut", "prefer_request"),
            ("Chỉ request; báo điểm đang chờ hỗ trợ", "request_only"),
        ]:
            ctk.CTkRadioButton(
                box,
                text=title,
                variable=self.auto_values["backend_mode"],
                value=value,
                text_color=w.TEXT,
                fg_color=w.JADE,
            ).pack(anchor="w", padx=18, pady=10)
        w.note(
            box,
            "Luôn bật: cắt voice trước B-roll · không trùng nguồn trong lô · mute B-roll · kiểm tra thật · chỉ xuất khi anh yêu cầu.",
        ).pack(fill="x", padx=18, pady=16)
        self.render_queue_settings()

    def render_queue_settings(self):
        box = self.section(
            "Hàng đợi trên máy này",
            "Lưu ngay, độc lập với preset từng lô. Mặc định chạy lần lượt; tăng song song khi máy và hạn mức API phù hợp.",
        )
        snapshot = self.app.task_queue.snapshot()
        picker = ctk.CTkOptionMenu(
            box,
            values=["1 tác vụ", "2 tác vụ", "3 tác vụ"],
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
            width=180,
        )
        picker.set(f"{snapshot['concurrency']} tác vụ")

        def configure(label):
            try:
                self.app.task_queue.configure(int(label[0]))
                self.app.set_status(
                    "Đã lưu số tác vụ đồng thời cho lượt chạy hàng đợi tiếp theo"
                )
            except (OSError, ValueError, sqlite3.Error) as error:
                picker.set(f"{self.app.task_queue.snapshot()['concurrency']} tác vụ")
                self.app.set_status(str(error), error=True)

        picker.configure(command=configure)
        picker.pack(anchor="w", padx=18, pady=12)
        w.button(box, "Mở hàng đợi AUTO", self.app.show_queue, width=200).pack(
            anchor="w", padx=18, pady=8
        )
        w.note(
            box,
            "Dừng sau bước hiện tại · giữ mục chờ khi đóng tool · lỗi thì dừng nhận việc mới. Không tự retry API hoặc vượt bước cần duyệt.",
        ).pack(fill="x", padx=18, pady=12)

    def open_settings_tab(self, tab):
        self.tabs.set(tab)
        self.render()

    def render_presets(self):
        box = self.section(
            "Preset công việc",
            "Lưu cả màu, Làn da, chuyển cảnh, giọng và phối âm. Nạp preset chỉ đổi bản nháp; bấm Lưu cấu hình để dùng cho lô mới.",
        )
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=12)
        name = ctk.StringVar(value="")
        w.entry(row, name, placeholder_text="Tên preset mới…").pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        w.button(
            row,
            "Lưu thành preset",
            lambda: self.save_named_preset(name.get()),
            width=150,
        ).pack(side="right")
        names = self.app.settings.list_presets()
        if names:
            picker = ctk.CTkOptionMenu(
                box,
                values=["Chọn preset để nạp…", *names],
                command=self.load_named_preset,
                width=320,
                fg_color=w.RAISED,
                button_color=w.JADE_DARK,
            )
            picker.pack(anchor="w", padx=18, pady=(0, 16))

    def save_named_preset(self, name):
        if self.app.busy:
            return
        try:
            self.app.settings.save_preset(name, self.gather())
        except ValueError as error:
            self.app.set_status(str(error), error=True)
            return
        self.app.set_status(
            "Đã lưu preset riêng; chưa đổi cấu hình mặc định hoặc các lô hiện tại"
        )
        self.render()

    def load_named_preset(self, name):
        if name == "Chọn preset để nạp…" or self.app.busy:
            return
        if self.dirty and not messagebox.askyesno(
            "Nạp preset", "Thay bản nháp chưa lưu bằng preset này?", parent=self
        ):
            return
        configuration = self.app.settings.load_preset(name)
        configuration.version = self.draft.version
        self.set_configuration(configuration)
        self.changed()

    def render_transitions(self):
        box = self.section(
            "Thư viện chuyển cảnh",
            "AI chỉ dùng các mục đã tick. Tên và Free/Pro lấy từ catalog CapCut; quyền dùng thực tế còn cần kiểm tra.",
        )
        tools = ctk.CTkFrame(box, fg_color="transparent")
        tools.pack(fill="x", padx=18, pady=12)
        search = w.entry(
            tools, self.catalog_query, placeholder_text="Tìm tên hoặc mã chuyển cảnh…"
        )
        search.pack(side="left", fill="x", expand=True, padx=(0, 8))
        search.bind("<Return>", lambda _: self.search_transitions())
        w.button(tools, "Tìm", self.search_transitions, width=65).pack(
            side="left", padx=4
        )
        ctk.CTkOptionMenu(
            tools,
            values=["Tất cả", "Đã chọn", "Có ánh xạ draft", "Free", "Pro"],
            variable=self.catalog_filter,
            command=lambda _: self.search_transitions(),
            width=165,
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
        ).pack(side="right")
        self.transition_counter = w.label(
            box, f"Đã chọn {len(self.transition_ids)} chuyển cảnh", color=w.JADE
        )
        self.transition_counter.pack(anchor="w", padx=18, pady=4)
        selection_tools = ctk.CTkFrame(box, fg_color="transparent")
        selection_tools.pack(fill="x", padx=18, pady=8)
        w.button(
            selection_tools,
            "Chọn cả trang",
            lambda: self.select_transition_page(True),
            width=130,
        ).pack(side="left", padx=(0, 8))
        w.button(
            selection_tools,
            "Bỏ chọn trang",
            lambda: self.select_transition_page(False),
            width=130,
        ).pack(side="left")
        w.button(
            box, "Tải ảnh thật cho trang này", self.load_transition_covers, width=220
        ).pack(anchor="w", padx=18, pady=7)
        w.note(
            box,
            "Ảnh động gốc được giữ khi tải ảnh thư viện. Bấm Xem chuyển động ở mục có ảnh động; ảnh tĩnh không được dựng thành preview giả. Đây chưa là kiểm chứng phát dự án.",
            warning=True,
        ).pack(fill="x", padx=18, pady=8)
        self.render_resource_audit(box)
        self.transition_grid = ctk.CTkFrame(box, fg_color="transparent")
        self.transition_grid.pack(fill="x", padx=18, pady=12)
        self.draw_transitions()
        settings = self.section(
            "Cách AI phân bổ",
            "Một mục: dùng lại cho các mối nối. Nhiều mục: ưu tiên đa dạng, phù hợp nhịp nói.",
        )
        for label, value in [
            ("AI chọn theo lời và nhịp dựng", "semantic"),
            ("Ngẫu nhiên cân bằng trong các mục đã tick", "balanced"),
        ]:
            ctk.CTkRadioButton(
                settings,
                text=label,
                variable=self.auto_values["mode"],
                value=value,
                text_color=w.TEXT,
                fg_color=w.JADE,
            ).pack(anchor="w", padx=18, pady=8)
        ctk.CTkCheckBox(
            settings,
            text="Tránh lặp ở hai mối nối liên tiếp khi có lựa chọn khác",
            variable=self.auto_values["avoid_adjacent_repeat"],
            text_color=w.TEXT,
            fg_color=w.JADE_DARK,
        ).pack(anchor="w", padx=18, pady=12)
        self.auto_fields(
            settings, [("duration_ms", "Thời lượng chuyển cảnh · mili giây")]
        )

    def search_transitions(self):
        self.catalog_page = 0
        self.draw_transitions()

    def draw_transitions(self):
        for child in self.transition_grid.winfo_children():
            child.destroy()
        try:
            items = with_selected_items(catalog("transitions"), self.transition_ids)
            mapped = transition_metadata()
        except (OSError, ValueError):
            w.note(
                self.transition_grid,
                "Chưa đọc được catalog CapCut. Lựa chọn đã lưu vẫn được giữ.",
                warning=True,
            ).pack()
            return
        query = self.catalog_query.get().strip().casefold()
        mode = self.catalog_filter.get()
        items = [
            item
            for item in items
            if (
                (
                    not query
                    or query in item.title.casefold()
                    or query in item.resource_id
                )
                and (mode != "Đã chọn" or item.resource_id in self.transition_ids)
                and (
                    mode != "Có ánh xạ draft"
                    or (item.listed and item.resource_id in mapped)
                )
                and (
                    mode not in {"Free", "Pro"}
                    or item.commercial_status == mode.lower()
                )
            )
        ]
        pages = max(1, (len(items) + 11) // 12)
        self.catalog_page = min(self.catalog_page, pages - 1)
        for col in range(2):
            self.transition_grid.grid_columnconfigure(col, weight=1)
        self.visible_transitions = items[
            self.catalog_page * 12 : self.catalog_page * 12 + 12
        ]
        self.cover_refs = []
        for index, item in enumerate(self.visible_transitions):
            cell = w.card(self.transition_grid)
            cell.grid(row=index // 2, column=index % 2, sticky="nsew", padx=5, pady=5)
            cached = cover_path(self.app.store_root, item)
            if cached.is_file():
                try:
                    with Image.open(cached) as source:
                        thumbnail = source.copy()
                        thumbnail.thumbnail((120, 80))
                        cover = ctk.CTkImage(
                            light_image=thumbnail,
                            dark_image=thumbnail,
                            size=thumbnail.size,
                        )
                    self.cover_refs.append(cover)
                    ctk.CTkLabel(cell, text="", image=cover).pack(padx=12, pady=(12, 0))
                    if cached_motion_info(cached).get("frame_count", 0) > 1:
                        w.button(
                            cell,
                            "Xem chuyển động",
                            lambda i=item: self.show_material_preview(i),
                            width=160,
                        ).pack(padx=12, pady=6)
                except OSError:
                    w.label(cell, "Ảnh cache cần tải lại", color=w.MUTED, size=11).pack(
                        pady=8
                    )
            checked = ctk.BooleanVar(value=item.resource_id in self.transition_ids)
            ctk.CTkCheckBox(
                cell,
                text=item.title,
                variable=checked,
                text_color=w.TEXT,
                fg_color=w.JADE_DARK,
                command=lambda i=item, v=checked: self.toggle_transition(
                    i.resource_id, v.get()
                ),
            ).pack(anchor="w", padx=12, pady=(14, 5))
            w.label(
                cell,
                f"{item.commercial_status.upper()} · {item.resource_id}",
                size=11,
                color=w.MUTED,
            ).pack(anchor="w", padx=12, pady=(0, 12))
            w.label(
                cell,
                "Thiếu catalog · bỏ tick để loại riêng mục này"
                if not item.listed
                else "Có ánh xạ draft · chưa xác minh phát dự án"
                if item.resource_id in mapped
                else "Chờ bổ sung ánh xạ request",
                size=11,
                color=w.MUTED
                if item.listed and item.resource_id in mapped
                else w.WARNING,
            ).pack(anchor="w", padx=12, pady=(0, 10))
            package_status = self.package_label(item.resource_id)
            if package_status:
                w.label(cell, package_status, size=11, color=w.WARNING).pack(
                    anchor="w", padx=12, pady=(0, 10)
                )
            if getattr(self, "cover_errors_root", None) == self.app.store_root:
                issue = getattr(self, "cover_download_errors", {}).get(item.resource_id)
                if issue:
                    w.label(
                        cell,
                        issue,
                        size=11,
                        color=w.WARNING,
                        wraplength=260,
                        justify="left",
                    ).pack(anchor="w", padx=12, pady=(0, 10))
        if not items:
            w.note(
                self.transition_grid, "Không có mục phù hợp với bộ lọc hiện tại."
            ).grid(row=0, column=0, columnspan=2, pady=18)
        controls = ctk.CTkFrame(self.transition_grid, fg_color="transparent")
        controls.grid(row=7, column=0, columnspan=2, sticky="ew", pady=10)
        w.button(
            controls,
            "← Trước",
            lambda: self.change_catalog_page(-1),
            width=90,
            state="normal" if self.catalog_page else "disabled",
        ).pack(side="left")
        w.label(
            controls,
            f"Trang {self.catalog_page + 1}/{pages} · {len(items)} mục",
            color=w.MUTED,
        ).pack(side="left", padx=15)
        w.button(
            controls,
            "Sau →",
            lambda: self.change_catalog_page(1),
            width=90,
            state="normal" if self.catalog_page + 1 < pages else "disabled",
        ).pack(side="right")

    def change_catalog_page(self, direction):
        self.catalog_page += direction
        self.draw_transitions()

    def select_transition_page(self, selected):
        self.invalidate_resource_audit()
        ids = {item.resource_id for item in getattr(self, "visible_transitions", [])}
        if selected:
            self.transition_ids.update(ids)
        else:
            self.transition_ids.difference_update(ids)
        self.transition_counter.configure(
            text=f"Đã chọn {len(self.transition_ids)} chuyển cảnh"
        )
        self.auto_changed()
        self.draw_transitions()

    def load_transition_covers(self):
        if self.app.busy:
            return
        items = list(getattr(self, "visible_transitions", []))
        items = [item for item in items if item.listed and item.cover_url]
        if not items:
            self.app.set_status("Trang này chưa có ảnh catalog để tải.")
            return
        store_root = self.app.store_root

        def finished(result):
            if self.app.store_root != store_root:
                return
            if getattr(self, "cover_errors_root", None) != store_root:
                self.cover_download_errors = {}
            self.cover_errors_root = store_root
            for item in items:
                self.cover_download_errors.pop(item.resource_id, None)
            self.cover_download_errors.update(
                (issue["resource_id"], issue["message"])
                for issue in result.get("issues", [])
            )
            self.app.set_status(
                f"Ảnh thật: {result['saved']} mục, {result.get('animated', 0)} ảnh động; {result['failed']} mục chưa tải được."
            )
            if self.tabs.get() == "Chuyển cảnh":
                self.draw_transitions()

        self.app.run(
            lambda: cache_covers(store_root, items),
            "Đang tải ảnh thư viện CapCut · không gửi media hoặc API key",
            finished,
        )

    def show_material_preview(self, item):
        try:
            frames, durations = load_motion_cover(cover_path(self.app.store_root, item))
            if len(frames) < 2:
                raise ValueError(
                    "Mục này chỉ có ảnh tĩnh, chưa có minh họa chuyển động"
                )
            previous = getattr(self, "material_preview", None)
            if previous is not None and previous.winfo_exists():
                previous.destroy()
            self.material_preview = MaterialPreview(self, item.title, frames, durations)
        except (OSError, ValueError, EOFError, Image.DecompressionBombError) as error:
            self.app.set_status(str(error), error=True)

    def toggle_transition(self, resource_id, selected):
        self.invalidate_resource_audit()
        if selected:
            self.transition_ids.add(resource_id)
        else:
            self.transition_ids.discard(resource_id)
        self.transition_counter.configure(
            text=f"Đã chọn {len(self.transition_ids)} chuyển cảnh"
        )
        self.auto_changed()
        self.draw_transitions()

    def render_voice(self):
        box = self.section(
            "Bộ lọc giọng nói",
            "Lớp 1 áp cho voice-over. Lớp 2 áp lên clip ghép chỉ chứa voice-over; giữ riêng nhạc và B-roll.",
        )
        try:
            items = catalog("voice-change")
        except (OSError, ValueError):
            w.note(
                box,
                "Chưa đọc được catalog giọng; cấu hình cũ được giữ nguyên.",
                warning=True,
            ).pack(padx=18, pady=12)
            items = ()
        lookup = {item.resource_id: item.title for item in items}
        summary = w.note(
            box,
            "Giọng gốc · không thêm bộ lọc"
            if not self.voice_layers
            else "Voice → "
            + " → Clip ghép chỉ voice → ".join(
                lookup.get(rid, f"Mục thiếu catalog ({rid})")
                for rid in self.voice_layers
            ),
        )
        summary.pack(fill="x", padx=18, pady=(8, 12))
        for layer in range(2):
            selected = (
                self.voice_layers[layer] if len(self.voice_layers) > layer else ""
            )
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x", padx=18, pady=8)
            w.label(
                row,
                f"Lớp {layer + 1}: {lookup.get(selected, f'Mục thiếu catalog ({selected})') if selected else 'Không dùng'}",
                bold=True,
                wraplength=420,
                justify="left",
            ).pack(side="left")
            w.button(
                row,
                "Bỏ lớp này",
                lambda n=layer: self.select_voice(n, ""),
                width=110,
                state="normal" if selected else "disabled",
            ).pack(side="right")
        if len(self.voice_layers) == 2:
            w.button(box, "Đảo thứ tự hai lớp", self.swap_voice_layers, width=180).pack(
                anchor="w", padx=18, pady=8
            )
        w.note(
            box,
            "Đường chạy bộ lọc native đang chờ kiểm chứng. Lựa chọn được lưu nhưng bản dựng sẽ báo chờ, không tự thay bằng mô phỏng FFmpeg.",
            warning=True,
        ).pack(fill="x", padx=18, pady=12)
        layer_row = ctk.CTkFrame(box, fg_color="transparent")
        layer_row.pack(fill="x", padx=18, pady=8)
        w.label(layer_row, "Đang chọn cho", color=w.MUTED).pack(
            side="left", padx=(0, 12)
        )
        self.voice_layer_picker = ctk.CTkOptionMenu(
            layer_row,
            values=["Lớp 1", "Lớp 2"] if self.voice_layers else ["Lớp 1"],
            command=self.change_voice_layer,
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
            width=140,
        )
        self.voice_layer_picker.set(f"Lớp {self.voice_active_layer + 1}")
        self.voice_layer_picker.pack(side="left")
        search_row = ctk.CTkFrame(box, fg_color="transparent")
        search_row.pack(fill="x", padx=18, pady=10)
        if not hasattr(self, "voice_query"):
            self.voice_query = ctk.StringVar(value="")
            self.voice_page = 0
        field = w.entry(
            search_row,
            self.voice_query,
            placeholder_text="Tìm giọng: ngọt ngào, rõ, trầm…",
        )
        field.pack(side="left", fill="x", expand=True, padx=(0, 8))

        def search():
            self.voice_page = 0
            self.render()

        field.bind("<Return>", lambda _: search())
        w.button(search_row, "Tìm", search, width=70).pack(side="right")
        query = self.voice_query.get().strip().casefold()
        matches = [
            item
            for item in items
            if not query or query in item.title.casefold() or query in item.resource_id
        ]
        pages = max(1, (len(matches) + 9) // 10)
        self.voice_page = min(self.voice_page, pages - 1)
        selected = (
            self.voice_layers[self.voice_active_layer]
            if len(self.voice_layers) > self.voice_active_layer
            else ""
        )
        self.voice_selection = ctk.StringVar(value=selected)
        if not matches:
            w.note(box, "Không có giọng phù hợp; lựa chọn hiện tại vẫn được giữ.").pack(
                fill="x", padx=18, pady=12
            )
        for item in matches[self.voice_page * 10 : self.voice_page * 10 + 10]:
            row = ctk.CTkFrame(box, fg_color=w.SIDE)
            row.pack(fill="x", padx=18, pady=3)
            ctk.CTkRadioButton(
                row,
                text=item.title,
                variable=self.voice_selection,
                value=item.resource_id,
                command=lambda r=item.resource_id: self.select_voice(
                    self.voice_active_layer, r
                ),
                text_color=w.TEXT,
                fg_color=w.JADE,
            ).pack(anchor="w", padx=12, pady=(12, 4))
            w.label(
                row,
                f"{item.commercial_status.upper()} · {item.resource_id}",
                color=w.MUTED,
                size=11,
            ).pack(anchor="w", padx=40, pady=(0, 10))
        navigation = ctk.CTkFrame(box, fg_color="transparent")
        navigation.pack(fill="x", padx=18, pady=14)
        w.button(
            navigation,
            "← Trước",
            lambda: self.change_voice_page(-1),
            width=90,
            state="normal" if self.voice_page else "disabled",
        ).pack(side="left")
        w.label(
            navigation,
            f"Trang {self.voice_page + 1}/{pages} · {len(matches)} giọng",
            color=w.MUTED,
        ).pack(side="left", padx=14)
        w.button(
            navigation,
            "Sau →",
            lambda: self.change_voice_page(1),
            width=90,
            state="normal" if self.voice_page + 1 < pages else "disabled",
        ).pack(side="right")

    def change_voice_page(self, direction):
        self.voice_page += direction
        self.render()

    def change_voice_layer(self, value):
        layer = 1 if value == "Lớp 2" else 0
        if layer and not self.voice_layers:
            layer = 0
        self.voice_active_layer = layer
        self.render()

    def swap_voice_layers(self):
        if len(self.voice_layers) != 2 or self.voice_layers[0] == self.voice_layers[1]:
            return
        self.voice_layers.reverse()
        self.auto_changed()
        self.render()

    def select_voice(self, layer, resource_id):
        if (
            layer == 0
            and not resource_id
            and len(self.voice_layers) == 2
            and not messagebox.askyesno(
                "Bỏ cả hai lớp giọng?",
                "Bỏ lớp 1 sẽ bỏ cả lớp 2 trên clip ghép và trở về giọng gốc. Các lựa chọn khác được giữ nguyên.",
                parent=self,
            )
        ):
            self.render()
            return
        previous = list(self.voice_layers)
        if layer == 0:
            self.voice_layers = (
                [resource_id, *self.voice_layers[1:]] if resource_id else []
            )
        elif resource_id and not self.voice_layers:
            self.app.set_status(
                "Chọn lớp giọng thứ nhất trước khi thêm lớp thứ hai", error=True
            )
            self.render()
            return
        else:
            self.voice_layers = self.voice_layers[:1] + (
                [resource_id] if resource_id else []
            )
        if not self.voice_layers:
            self.voice_active_layer = 0
        if self.voice_layers != previous:
            self.auto_changed()
        self.render()

    def render_credentials(self):
        box = self.section(
            "API key · lưu riêng trong Windows",
            "Dán khóa rồi rời ô hoặc nhấn Enter để tự lưu. Lưu key không gọi API. Nút Kiểm tra chỉ đọc trạng thái dịch vụ, không gửi audio hoặc chạy nhận dạng.",
        )
        self.connection_labels = {}
        for name, title in PROVIDERS.items():
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x", padx=18, pady=10)
            w.label(row, title, width=80, anchor="w").pack(side="left")
            field = w.entry(
                row,
                ctk.StringVar(value=""),
                show="•",
                placeholder_text="Dán khóa mới để thay thế…",
            )
            field.pack(side="left", fill="x", expand=True, padx=8)
            field.bind(
                "<FocusOut>", lambda _, n=name, f=field: self.save_credential(n, f)
            )
            field.bind(
                "<Return>", lambda _, n=name, f=field: self.save_credential(n, f)
            )
            w.button(
                row, "Lưu", lambda n=name, f=field: self.save_credential(n, f), width=65
            ).pack(side="left", padx=4)
            w.button(
                row, "Xóa", lambda n=name: self.delete_credential(n), width=65
            ).pack(side="right")
            w.button(
                row,
                "Kiểm tra",
                lambda n=name, f=field: self.check_credential(n, f),
                width=90,
            ).pack(side="right", padx=4)
            result = self.connection_results.get(name)
            label = w.note(
                box,
                self.connection_message(result)
                if result
                else f"{title}: chưa kiểm tra kết nối trong phiên này.",
                warning=bool(result and result.state != "connected"),
            )
            label.pack(fill="x", padx=18, pady=(0, 10))
            self.connection_labels[name] = label

    @staticmethod
    def connection_message(result):
        return f"{result.provider} · {result.message}\nKiểm tra lúc {result.checked_at} · trạng thái tại thời điểm kiểm tra."

    def invalidate_connection(self, name):
        self.connection_epochs[name] = self.connection_epochs.get(name, 0) + 1
        self.connection_results.pop(name, None)
        label = getattr(self, "connection_labels", {}).get(name)
        if label is not None and label.winfo_exists():
            label.configure(
                text=f"{PROVIDERS[name]}: khóa đã đổi, cần kiểm tra lại.",
                text_color=w.MUTED,
            )

    def check_credential(self, name, field):
        if self.app.busy or not self.save_credential(name, field):
            return
        if not messagebox.askyesno(
            "Kiểm tra kết nối dịch vụ",
            f"Gửi khóa đã lưu tới {PROVIDERS[name]} để kiểm tra bằng request chỉ đọc?\nKhông gửi audio, không chạy nhận dạng hoặc phân tích. Kết quả không bảo đảm hạn mức cho mọi tác vụ sau này.",
            parent=self,
        ):
            return
        epoch = self.connection_epochs.get(name, 0)

        def received(result):
            if epoch != self.connection_epochs.get(name, 0):
                self.app.set_status(
                    "Khóa đã đổi khi đang kiểm tra; bỏ kết quả của khóa cũ."
                )
                return
            self.connection_results[name] = result
            self.app.set_status(result.message, error=result.state != "connected")
            self.render()

        self.app.run(
            lambda: check_connection(name),
            f"Đang kiểm tra kết nối {PROVIDERS[name]} · không gửi audio",
            received,
        )

    def save_credential(self, name, field):
        if not field.get().strip():
            return True
        try:
            CredentialStore().write(name, field.get())
        except CredentialError as error:
            self.app.set_status(str(error), error=True)
            return False
        field.delete(0, "end")
        self.invalidate_connection(name)
        self.app.set_status(
            f"Đã lưu khóa {PROVIDERS[name]} trong Windows · chưa gọi API"
        )
        return True

    def delete_credential(self, name):
        if not messagebox.askyesno(
            "Xóa khóa đã lưu",
            f"Xóa khóa {PROVIDERS[name]} trong Jewelry Studio?\nBiến môi trường cũ (nếu có) không bị xóa và vẫn có thể được dùng.",
            parent=self,
        ):
            return
        try:
            CredentialStore().delete(name)
        except CredentialError as error:
            self.app.set_status(str(error), error=True)
            return
        self.app.set_status(
            f"Đã xóa khóa {PROVIDERS[name]} khỏi kho Windows của Jewelry Studio"
        )
        self.invalidate_connection(name)
        self.render()
