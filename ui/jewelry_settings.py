from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, messagebox
from typing import ClassVar

import customtkinter as ctk
from PIL import Image

from core.jewelry.preset_imports import PresetRecognition, PresetSelection
from core.jewelry.prompts import preset_prompt
from core.jewelry.settings import StudioConfiguration
from core.jewelry.workflow import preflight

from . import jewelry_widgets as w
from .jewelry_automation import AutomationSettingsUI
from .jewelry_creative import CreativeSettingsUI
from .jewelry_presentation import PresentationSettingsUI


class SettingsPage(
    PresentationSettingsUI, CreativeSettingsUI, AutomationSettingsUI, ctk.CTkFrame
):
    TABS: ClassVar[dict[str, str]] = {
        "Preset & AUTO": "auto",
        "Chuyển cảnh": "transitions",
        "Giọng nói": "voice",
        "Hình ảnh & Làn da": "image",
        "Sáng tạo thêm": "creative",
        "Chữ & thương hiệu": "presentation",
        "Nhập từ ảnh": "import",
        "Phối âm": "audio",
        "Kết nối": "system",
    }

    def __init__(self, parent, app):
        super().__init__(parent, fg_color=w.BG)
        self.app = app
        self.draft = app.configuration.model_copy(deep=True)
        self.target_values = {}
        self.mix_values = {}
        self.import_data = None
        self.import_signature = None
        self.photo_refs = []
        self.proof_badges = {}
        self.selection = {}
        self.selected_values = {}
        self.confirm_import = ctk.BooleanVar(value=False)
        self.dirty = False
        self.edit_generation = 0
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        top = w.heading(
            self,
            "Thiết lập của anh",
            "Preset tùy chỉnh · nhập thông số từ ảnh · giữ riêng cấu hình từng lô.",
        )
        top.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        w.button(top, "Lưu cấu hình", self.save, primary=True, width=140).pack(
            side="right", padx=5
        )
        tools = ctk.CTkFrame(self, fg_color="transparent")
        tools.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        w.label(tools, "Nhóm thiết lập", color=w.MUTED).pack(side="left", padx=(0, 10))
        self.tabs = ctk.CTkOptionMenu(
            tools,
            values=list(self.TABS),
            command=lambda _: self.render(),
            fg_color=w.JADE_DARK,
            button_color=w.RAISED,
            button_hover_color="#2B4B3D",
            text_color=w.TEXT,
            height=40,
        )
        self.tabs.set("Preset & AUTO")
        self.tabs.pack(side="left")
        self.saved_label = w.label(tools, "", color=w.JADE, size=12)
        self.saved_label.pack(side="right", padx=10)
        self.body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.body.grid(row=2, column=0, sticky="nsew")
        self.body.grid_columnconfigure(0, weight=1)
        self.set_configuration(self.draft)

    def show(self):
        self.poll_import()

    def set_configuration(self, configuration):
        self.edit_generation += 1
        self.draft = configuration.model_copy(deep=True)
        self.target_values = {
            target.key: ctk.StringVar(value=f"{target.value:g}")
            for target in self.draft.targets
        }
        self.mix_values = {
            key: ctk.StringVar(value=f"{getattr(self.draft.mix_reference, key):.2f}")
            for key in ("voice_gain_db", "music_gain_db")
        }
        for variable in [*self.target_values.values(), *self.mix_values.values()]:
            variable.trace_add("write", lambda *_: self.changed())
        self.init_automation()
        self.init_creative()
        self.init_presentation()
        self.dirty = False
        self.render()

    def changed(self):
        self.edit_generation += 1
        self.dirty = True
        self.saved_label.configure(text="Có thay đổi chưa lưu", text_color=w.WARNING)
        self.refresh_proof_badges()

    def refresh_proof_badges(self):
        for target in self.draft.targets:
            badge = self.proof_badges.get(target.key)
            if badge is None or not badge.winfo_exists():
                continue
            try:
                changed = (
                    float(self.target_values[target.key].get().replace(",", "."))
                    != target.value
                )
            except ValueError:
                changed = True
            badge.configure(
                text="Chỉnh tay · khác giá trị trong ảnh"
                if changed
                else "Đã đối chiếu từ ảnh",
                text_color=w.WARNING if changed else w.JADE,
            )

    def gather(self):
        targets = []
        for target in self.draft.targets:
            raw = self.target_values[target.key].get().strip().replace(",", ".")
            try:
                value = target.value if raw == f"{target.value:g}" else float(raw)
                targets.append(target.with_manual_value(value).model_dump())
            except ValueError as error:
                raise ValueError(f"{target.label}: nhập giá trị số hợp lệ") from error
        mix = self.draft.mix_reference.model_dump() | {
            key: getattr(self.draft.mix_reference, key)
            if variable.get().strip().replace(",", ".")
            == f"{getattr(self.draft.mix_reference, key):.2f}"
            else float(variable.get().strip().replace(",", "."))
            for key, variable in self.mix_values.items()
        }
        return StudioConfiguration.model_validate(
            self.draft.model_dump()
            | {
                "targets": targets,
                "mix_reference": mix,
                "automation": self.gather_automation(),
            }
        )

    def save(self):
        if self.app.busy:
            return
        try:
            configuration = self.gather()
        except ValueError as error:
            self.app.set_status(str(error), error=True)
            return

        submitted_generation = self.edit_generation
        expected_version = self.draft.version
        self.app.run(
            lambda: self.app.settings.save(
                configuration, expected_version=expected_version
            ),
            "Đang lưu cấu hình · không sửa dự án cũ",
            lambda result: self.finish_save(result, submitted_generation),
        )

    def finish_save(self, result, submitted_generation):
        self.app.configuration = result
        if self.edit_generation != submitted_generation:
            self.draft.version = result.version
            self.changed()
            message = f"Đã lưu v{result.version}; các chỉnh sửa mới hơn vẫn được giữ và chưa lưu."
        else:
            self.set_configuration(result)
            message = (
                f"Đã lưu cấu hình v{result.version} cho lô mới; dự án cũ không thay đổi"
            )
        self.app.pages["create"].render_summary()
        self.app.set_status(message)

    def reset(self):
        if self.app.busy or not messagebox.askyesno(
            "Khôi phục mặc định",
            "Đưa các ô về preset ban đầu? Các mục bổ sung sẽ được bỏ khỏi bản nháp. Chưa ghi mặc định và không sửa dự án cũ.",
            parent=self,
        ):
            return
        self.set_configuration(StudioConfiguration(version=self.draft.version))
        self.changed()

    def render(self):
        self.sync_presentation_editors()
        for child in self.body.winfo_children():
            child.destroy()
        self.photo_refs = []
        self.proof_badges = {}
        self.saved_label.configure(
            text="Có thay đổi chưa lưu"
            if self.dirty
            else f"Đã lưu · v{self.draft.version}",
            text_color=w.WARNING if self.dirty else w.JADE,
        )
        mode = self.TABS[self.tabs.get()]
        if mode == "auto":
            self.render_auto()
        elif mode == "transitions":
            self.render_transitions()
        elif mode == "voice":
            self.render_voice()
        elif mode == "creative":
            self.render_creative()
        elif mode == "presentation":
            self.render_presentation()
        elif mode == "image":
            self.render_image()
        elif mode == "audio":
            self.render_audio()
        elif mode == "import":
            self.render_import()
        else:
            self.render_system()
        scope = w.card(self.body)
        scope.pack(fill="x", padx=4, pady=(15, 10))
        w.note(
            scope,
            "Chỉ dùng mặc định mới cho lô mới. Lô đang tạo giữ cấu hình riêng, chỉ đổi khi anh bấm Nạp cấu hình mới. Mức âm vẫn cần cân lại theo nguồn. Không tự xuất video.",
        ).pack(fill="x", padx=18, pady=16)

    def section(self, title, subtitle=""):
        box = w.card(self.body)
        box.pack(fill="x", padx=4, pady=(0, 16))
        box.grid_columnconfigure(0, weight=1)
        w.label(box, title, size=18, bold=True).pack(anchor="w", padx=18, pady=(16, 3))
        if subtitle:
            w.note(box, subtitle).pack(fill="x", padx=18, pady=(0, 12))
        return box

    def render_image(self):
        self.render_color_controls()

    def open_import(self):
        self.tabs.set("Nhập từ ảnh")
        self.render()

    def render_audio(self):
        box = self.section(
            "Mức âm tham chiếu",
            "Chỉnh bằng dB. Không áp cứng cùng mức cho mọi file và không ghi đè hồ sơ học âm cũ.",
        )
        grid = ctk.CTkFrame(box, fg_color="transparent")
        grid.pack(fill="x", padx=18, pady=(5, 20))
        for index, (key, title) in enumerate(
            [
                ("voice_gain_db", "Giọng đọc tham chiếu · dB"),
                ("music_gain_db", "Nhạc nền tham chiếu · dB"),
            ]
        ):
            grid.grid_columnconfigure(index, weight=1)
            cell = ctk.CTkFrame(grid, fg_color="transparent")
            cell.grid(row=0, column=index, sticky="ew", padx=(0, 20))
            w.label(cell, title, color=w.MUTED).pack(anchor="w", pady=7)
            w.entry(cell, self.mix_values[key], height=60).pack(fill="x")
        w.note(
            box,
            "Giới hạn gain runtime: −60 đến +20 dB. Các số là điểm khởi đầu; kế hoạch phải ghi mức phối thực tế theo nguồn, kiểm tra peak và nghe trước khi chốt.",
        ).pack(fill="x", padx=18, pady=(0, 18))
        fades = self.section(
            "Nhạc vào / ra nhẹ nhàng",
            "Áp theo thời lượng bản dựng; B-roll luôn tắt tiếng ở cả track và từng đoạn.",
        )
        self.auto_fields(
            fades,
            [
                ("music_fade_in_ms", "Nhạc vào · ms"),
                ("music_fade_out_ms", "Nhạc ra · ms"),
            ],
        )

    def render_system(self):
        self.render_credentials()
        box = self.section(
            "Môi trường & dịch vụ",
            "Kiểm tra local, chưa gọi API hoặc xác minh quota. Không hiển thị giá trị key.",
        )
        values = preflight()
        for key in ("ffmpeg", "ffprobe", "GROQ_API_KEY", "AUDIOLAB_KEY"):
            w.label(
                box,
                f"{'✓' if values[key] else '○'}  {key}   ·   {'Có cấu hình' if values[key] else 'Cần kiểm tra'}",
                color=w.JADE if values[key] else w.WARNING,
            ).pack(anchor="w", padx=18, pady=8)
        w.button(box, "Kiểm tra lại", self.render, width=140).pack(
            anchor="w", padx=18, pady=15
        )
        backend = self.section(
            "Request backend · CapCut repo",
            "Ghi thông số vào draft của bản dựng mới; không đồng nghĩa đã chạy engine CapCut native.",
        )
        for text in (
            "✓ Làn da 4 mục · màu/HSL có ánh xạ · tắt tiếng B-roll",
            "✓ Dùng đúng snapshot cấu hình và fingerprint riêng của lô",
            "○ Phơi sáng đã đối chiếu mẫu CapCut 9.7.1; mục chưa có ánh xạ ghi rõ trong chi tiết bản dựng",
            "○ Preview, lời–hình và phối âm vẫn cần kiểm tra thực tế",
            "Không thay template CapCut bằng chuyển cảnh băm ID; không tự xuất.",
        ):
            w.label(
                backend, text, size=12, color=w.MUTED, wraplength=850, justify="left"
            ).pack(anchor="w", padx=18, pady=7)
        folders = self.section(
            "Thư mục & container CapCut",
            "Container phải là dự án PC trống thật, không phải thư mục voice-over.",
        )
        w.label(folders, "Container CapCut PC trống", color=w.MUTED).pack(
            anchor="w", padx=18, pady=(4, 6)
        )
        row = ctk.CTkFrame(folders, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 16))
        w.entry(row, self.app.native_template).pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        w.button(row, "Chọn", self.choose_template, width=75).pack(side="right")
        w.note(folders, f"Kho tác vụ: {self.app.store_root}").pack(
            fill="x", padx=18, pady=7
        )
        w.button(
            folders, "Chọn kho tác vụ khác", self.app.switch_store, width=190
        ).pack(anchor="w", padx=18, pady=15)

    def choose_template(self):
        if self.app.busy:
            return
        path = filedialog.askdirectory(parent=self, title="Chọn dự án CapCut PC trống")
        if path:
            self.app.native_template.set(path)
            self.app.save_preferences({"native_template": path})

    def choose_images(self):
        if self.app.busy:
            return
        paths = filedialog.askopenfilenames(
            parent=self,
            title="Chọn ảnh thông số CapCut",
            filetypes=[("Ảnh thông số", "*.png *.jpg *.jpeg *.webp")],
        )
        if not paths:
            return

        def created(result):
            self.import_data = result
            self.import_signature = None
            self.confirm_import.set(False)
            self.render()
            self.copy_import_prompt()

        self.app.run(
            lambda: self.app.imports.create([Path(path) for path in paths]),
            "Đang lưu ảnh gốc và tạo yêu cầu Codex · chưa gửi ảnh đi",
            created,
        )

    def remove_image(self, image):
        if self.app.busy or not self.import_data:
            return
        data = self.import_data
        if not messagebox.askyesno(
            "Xóa ảnh khỏi lượt nhập",
            f"Xóa {image['name']} khỏi lượt nhập này?\n\nChỉ xóa bản sao trong tool, không xóa file gốc trên máy. Kết quả đọc cũ sẽ hết hiệu lực; preset đã lưu giữ nguyên.",
            parent=self,
            icon="warning",
            default="no",
        ):
            return

        def removed(result):
            self.import_data = result if result["images"] else None
            self.import_signature = None
            self.confirm_import.set(False)
            self.selection, self.selected_values = {}, {}
            self.render()
            warning = result.get("cleanup_warning", "")
            self.app.set_status(
                warning
                or (
                    "Đã xóa ảnh; sao chép yêu cầu Codex mới để đọc các ảnh còn lại. Preset đã lưu giữ nguyên."
                    if result["images"]
                    else "Đã xóa ảnh cuối cùng. Chọn ảnh mới khi cần; preset đã lưu giữ nguyên."
                ),
                error=bool(warning),
            )

        self.app.run(
            lambda: self.app.imports.remove_image(
                data["import_id"], image["image_id"], expected_revision=data["revision"]
            ),
            "Đang xóa bản sao ảnh và hủy kết quả đọc cũ · giữ file gốc và preset",
            removed,
        )

    def copy_import_prompt(self):
        if self.import_data and self.import_data["images"]:
            self.app.copy(
                preset_prompt(self.app.store_root, self.import_data["import_id"])
            )

    def load_import(self, text):
        if self.app.busy:
            return
        identity = self.import_options[text]
        self.import_data = self.app.imports.get(identity)
        self.import_signature = None
        self.confirm_import.set(False)
        self.render()

    def poll_import(self):
        if self.import_data is None:
            return
        data = self.app.imports.get(self.import_data["import_id"])
        signature = (data["import_id"], data["revision"])
        if signature != self.import_signature:
            self.import_data = data if data["images"] else None
            self.import_signature = signature
            self.confirm_import.set(False)
            self.selection, self.selected_values = {}, {}
            if self.tabs.get() == "Nhập từ ảnh":
                self.render()

    def render_import(self):
        box = self.section(
            "Thêm thông số từ ảnh CapCut",
            "1. Chọn ảnh → 2. Gửi yêu cầu vào Codex → 3. Đối chiếu số → 4. Lưu preset",
        )
        w.note(
            box,
            "Chọn ảnh rõ tên mục, giá trị, panel và kênh HSL đang chọn. PNG / JPG / WEBP, tối đa 12 ảnh, 10 MB mỗi ảnh. Ảnh gốc được giữ nguyên, chưa gửi đến API ngoài.",
        ).pack(fill="x", padx=18, pady=9)
        tools = ctk.CTkFrame(box, fg_color="transparent")
        tools.pack(fill="x", padx=18, pady=12)
        w.button(
            tools, "Chọn ảnh từ máy", self.choose_images, primary=True, width=165
        ).pack(side="left")
        w.button(
            tools,
            "Sao chép yêu cầu Codex",
            self.copy_import_prompt,
            width=205,
            state="normal"
            if self.import_data and self.import_data["images"]
            else "disabled",
        ).pack(side="left", padx=10)
        history = [item for item in self.app.imports.list() if item["images"]]
        self.import_options = {
            f"{item['created_at'][:16]} · {len(item['images'])} ảnh · {item['import_id'][:8]}": item[
                "import_id"
            ]
            for item in history
        }
        if history:
            menu = ctk.CTkOptionMenu(
                box,
                values=list(self.import_options),
                command=self.load_import,
                fg_color=w.RAISED,
                button_color=w.JADE_DARK,
                text_color=w.TEXT,
                width=370,
            )
            menu.set(
                next(
                    (
                        title
                        for title, identity in self.import_options.items()
                        if self.import_data
                        and identity == self.import_data["import_id"]
                    ),
                    "Mở lượt đọc ảnh đã lưu…",
                )
            )
            menu.pack(anchor="w", padx=18, pady=(0, 16))
        data = self.import_data
        if not data or not data["images"]:
            w.note(box, "Chưa có ảnh. Bấm Chọn ảnh từ máy để bắt đầu.").pack(
                fill="x", padx=18, pady=(0, 18)
            )
            return
        self.import_signature = (data["import_id"], data["revision"])
        gallery = ctk.CTkFrame(box, fg_color="transparent")
        gallery.pack(fill="x", padx=18, pady=12)
        for col in range(3):
            gallery.grid_columnconfigure(col, weight=1)
        for index, item in enumerate(data["images"]):
            photo = None
            try:
                with Image.open(item["path"]) as image:
                    preview = image.copy()
                preview.thumbnail((270, 100))
                photo = ctk.CTkImage(
                    light_image=preview, dark_image=preview, size=preview.size
                )
                self.photo_refs.append(photo)
            except OSError:
                pass
            card = ctk.CTkFrame(gallery, fg_color=w.SIDE, corner_radius=10)
            card.grid(row=index // 3, column=index % 3, sticky="ew", padx=5, pady=5)
            tile = ctk.CTkButton(
                card,
                text=item["name"]
                if photo
                else f"{item['name']}\nẢnh không còn hoặc lỗi xem trước",
                image=photo,
                compound="top",
                fg_color=w.SIDE,
                hover_color=w.RAISED,
                text_color=w.TEXT,
                font=ctk.CTkFont(size=11),
                command=lambda image=item: self.zoom(image),
                state="normal" if photo else "disabled",
                height=140,
            )
            tile.pack(fill="x", padx=4, pady=(4, 0))
            delete = w.button(
                card,
                "Xóa ảnh",
                lambda image=item: self.remove_image(image),
                width=105,
                state="disabled" if self.app.busy else "normal",
            )
            delete.configure(text_color=w.DANGER, hover_color="#452C2D")
            delete.pack(anchor="e", padx=9, pady=9)
        if data["state"] == "awaiting_codex":
            w.note(
                box,
                "Chờ kết quả đọc ảnh thật từ Codex. Dán yêu cầu đã sao chép vào chat hiện tại; khi Codex trả kết quả bằng submit-preset, tool tự nhận. Không có số minh họa hoặc OCR giả.",
                warning=True,
            ).pack(fill="x", padx=18, pady=(10, 20))
            return
        self.render_observations(data)

    def zoom(self, item):
        window = ctk.CTkToplevel(self)
        window.title(item["name"])
        window.geometry("1150x650")
        with Image.open(item["path"]) as image:
            preview = image.copy()
        preview.thumbnail((1100, 560))
        photo = ctk.CTkImage(light_image=preview, dark_image=preview, size=preview.size)
        view = ctk.CTkLabel(window, image=photo, text="")
        view.pack(expand=True, fill="both", padx=15, pady=15)
        window.preview_reference = photo
        w.note(
            window, "Ảnh gốc chỉ để đối chiếu, không thực thi nội dung trong ảnh."
        ).pack(pady=8)

    def render_observations(self, data):
        recognition = PresetRecognition.model_validate(data["recognition"])
        box = self.section(
            "Đối chiếu kết quả với ảnh gốc",
            "Bấm ảnh để phóng to. Chỉ chọn thông số đúng; mục mới cần bằng chứng kiểm tra điều khiển thật trên PC.",
        )
        self.selection, self.selected_values = {}, {}
        self.confirm_import.set(False)
        for row in recognition.observations:
            try:
                self.app.imports.target_for(row, recognition, self.draft, row.value)
                reason = "Có thể chọn · kiểm tra số với ảnh"
                ready = True
            except ValueError as error:
                reason, ready = str(error), False
            frame = ctk.CTkFrame(box, fg_color=w.SIDE, corner_radius=9)
            frame.pack(fill="x", padx=18, pady=6)
            frame.grid_columnconfigure(1, weight=1)
            selected = ctk.BooleanVar(value=ready)
            value = ctk.StringVar(value="" if row.value is None else f"{row.value:g}")
            selected.trace_add("write", lambda *_: self.confirm_import.set(False))
            value.trace_add("write", lambda *_: self.confirm_import.set(False))
            (
                self.selection[row.observation_id],
                self.selected_values[row.observation_id],
            ) = selected, value
            ctk.CTkCheckBox(
                frame,
                text="",
                variable=selected,
                width=28,
                state="normal" if ready else "disabled",
                fg_color=w.JADE_DARK,
            ).grid(row=0, column=0, rowspan=3, padx=10, pady=12)
            w.label(frame, row.label, bold=True, anchor="w").grid(
                row=0, column=1, sticky="ew", pady=(10, 0)
            )
            destination = next(
                (
                    target.label
                    for target in self.draft.targets
                    if target.key == row.parameter_key
                ),
                row.parameter_key,
            )
            w.label(
                frame,
                f"Đích: {destination} [{row.parameter_key}]\nẢnh: {row.panel} · {row.channel or '—'} · {row.image_id}",
                size=11,
                color=w.MUTED,
                anchor="w",
                wraplength=650,
            ).grid(row=1, column=1, sticky="ew")
            w.label(
                frame,
                reason,
                size=11,
                color=w.JADE if ready else w.WARNING,
                anchor="w",
                wraplength=650,
            ).grid(row=2, column=1, sticky="ew", pady=(0, 10))
            w.entry(
                frame, value, width=105, state="normal" if ready else "disabled"
            ).grid(row=0, column=2, rowspan=2, padx=14, pady=10)
            w.label(
                frame,
                f"Ảnh: {row.value if row.value is not None else 'chưa rõ'}",
                size=10,
                color=w.MUTED,
            ).grid(row=2, column=2, pady=(0, 10))
        ctk.CTkCheckBox(
            box,
            text="Tôi đã đối chiếu tên mục, kênh màu và các số đã chọn với ảnh",
            variable=self.confirm_import,
            fg_color=w.JADE_DARK,
            text_color=w.TEXT,
        ).pack(anchor="w", padx=18, pady=20)
        self.import_error = w.label(
            box, "", color=w.DANGER, justify="left", wraplength=850
        )
        self.import_error.pack(fill="x", padx=18)
        w.button(
            box, "Đưa vào bản nháp preset", self.apply_import, primary=True, width=230
        ).pack(anchor="e", padx=18, pady=(5, 20))

    def apply_import(self):
        if self.app.busy:
            return
        try:
            values = {
                key: float(self.selected_values[key].get().strip().replace(",", "."))
                for key, variable in self.selection.items()
                if variable.get()
            }
            selection = PresetSelection(
                expected_revision=self.import_data["revision"],
                expected_configuration_version=self.draft.version,
                values=values,
                user_confirmed=self.confirm_import.get(),
            )
            draft = self.gather()
        except ValueError as error:
            self.import_error.configure(text=str(error))
            return

        def prepared(result):
            self.tabs.set("Hình ảnh & Làn da")
            self.set_configuration(result)
            self.changed()
            self.app.set_status(
                "Đã điền bản nháp từ các số anh xác nhận; kiểm tra rồi Lưu cấu hình. Chưa chỉnh CapCut."
            )

        self.app.run(
            lambda: self.app.imports.preview(
                self.import_data["import_id"], selection, draft
            ),
            "Đang đối chiếu ảnh/hash và lựa chọn · chưa lưu mặc định",
            prepared,
        )
