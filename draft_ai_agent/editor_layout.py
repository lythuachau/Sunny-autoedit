from __future__ import annotations

import customtkinter as ctk

from .editor_preview import PlanPreview
from .tester_ui import STYLE_OPTIONS


COLORS = {
    "background": "#0B1018", "surface": "#121B28", "surface_alt": "#192536",
    "surface_hover": "#22334A", "border": "#304158", "border_soft": "#243247",
    "text": "#F2F5FA", "text_muted": "#ACBBD0", "text_dim": "#92A6C0",
    "primary": "#2979E8", "primary_hover": "#2168CC", "primary_soft": "#173254",
    "success": "#62DDB1", "warning": "#FFD078", "danger": "#FF9494", "cyan": "#7CCFFF",
}
EXECUTION_MODES = {"ChatGPT / Codex": "agent", "Luật local": "local"}


class EditorLayout:
    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color=COLORS["surface"], corner_radius=0)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        header.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(header, text="CC", width=40, height=40, corner_radius=12,
                     fg_color=COLORS["primary"], font=ctk.CTkFont(size=17, weight="bold"),
                     text_color="white").grid(row=0, column=0, rowspan=2, padx=(20, 12), pady=10)
        ctk.CTkLabel(header, text="CapCut Story Editor", font=ctk.CTkFont(size=21, weight="bold"),
                     text_color=COLORS["text"]).grid(row=0, column=1, sticky="sw", pady=(10, 0))
        self.engine_status = ctk.CTkLabel(header, text="Chỉnh sửa draft local · Không cần API key",
                                        text_color=COLORS["text_muted"], font=ctk.CTkFont(size=12))
        self.engine_status.grid(row=1, column=1, sticky="nw", pady=(0, 10))
        self.model_status = ctk.CTkLabel(header, text="Đang kiểm tra thư viện…",
                                       font=ctk.CTkFont(size=12), text_color=COLORS["text_muted"])
        self.model_status.grid(row=0, column=2, rowspan=2, padx=14)
        button = self._secondary_button(header, "Tài nguyên CapCut", self._open_material_catalog, width=155)
        button.grid(row=0, column=3, rowspan=2, padx=(0, 20))
        self.action_buttons.append(button)

    def _build_controls(self, workspace) -> None:
        sidebar = ctk.CTkScrollableFrame(workspace, width=300, fg_color=COLORS["surface"],
                                        corner_radius=14, border_width=1, border_color=COLORS["border_soft"])
        sidebar.grid(row=0, column=0, padx=(0, 12), sticky="nsew")
        sidebar.grid_columnconfigure(0, weight=1)
        self._heading(sidebar, "Dự án của anh", 0)
        source = self._settings_card(sidebar, 1, "01  DRAFT NGUỒN")
        self.draft_menu = self._option_menu(source, ["Chọn draft…"], self._select_scanned_draft)
        self.draft_menu.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="ew")
        actions = ctk.CTkFrame(source, fg_color="transparent")
        actions.grid(row=2, column=0, padx=12, pady=(0, 8), sticky="ew")
        actions.grid_columnconfigure((0, 1), weight=1)
        self.scan_button = self._secondary_button(actions, "Quét lại", self._scan_drafts)
        self.scan_button.grid(row=0, column=0, padx=(0, 4), sticky="ew")
        self.browse_button = self._secondary_button(actions, "Chọn thư mục", self._browse_draft)
        self.browse_button.grid(row=0, column=1, padx=(4, 0), sticky="ew")
        self._hint(source, "Hoặc dán đường dẫn draft vào đây:", 3)
        self.draft_path_entry = self._entry(source, "Đường dẫn draft local", variable=self.draft_var)
        self.draft_path_entry.grid(row=4, column=0, padx=12, pady=(0, 6), sticky="ew")
        self.source_status = self._hint(source, "Chọn đúng draft trước khi bắt đầu.", 5)
        analyze = self._secondary_button(source, "Đọc thông tin draft", self._analyze)
        analyze.grid(row=6, column=0, padx=12, pady=(0, 12), sticky="ew")
        self.action_buttons.append(analyze)

        style = self._settings_card(sidebar, 2, "02  STYLE & CHỈ DẪN")
        self.style_menu = self._option_menu(style, list(STYLE_OPTIONS), self._session_style_selected)
        self.style_menu.set(self.saved_session.style if self.saved_session.style in STYLE_OPTIONS
                            else "Kênh A — TISO / Montserrat")
        self.style_menu.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="ew")
        self._hint(style, "Chỉ dẫn bổ sung cho lần dựng này", 2)
        self.instruction_entry = self._entry(style, "VD: SFX nhẹ, rải đều, không tô vàng…", variable=self.instruction_var)
        self.instruction_entry.grid(row=3, column=0, padx=12, pady=(0, 10), sticky="ew")
        self._hint(style, "Giữ video, timing và nội dung lời thoại.\nFont, tô vàng, Text FX, SFX và nhạc theo style.", 4)

        mode = self._settings_card(sidebar, 3, "03  CÁCH XỬ LÝ")
        self.execution_mode = ctk.CTkSegmentedButton(
            mode, values=list(EXECUTION_MODES), command=self._execution_mode_changed,
            height=36, font=ctk.CTkFont(size=12), selected_color=COLORS["primary"],
            unselected_color=COLORS["surface_alt"], fg_color=COLORS["background"],
        )
        self.execution_mode.set("Luật local" if self.saved_session.execution_mode == "local" else "ChatGPT / Codex")
        self.execution_mode.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="ew")
        self.mode_help = self._hint(mode, "", 2)

        output = self._settings_card(sidebar, 4, "04  LƯU BẢN CLONE")
        self._hint(output, "Để trống: tạo cạnh draft nguồn.", 1)
        self.output_entry = self._entry(output, "Để trống: tạo cạnh draft nguồn", variable=self.output_var)
        self.output_entry.grid(row=2, column=0, padx=12, pady=(0, 8), sticky="ew")
        choose_output = self._secondary_button(output, "Chọn thư mục lưu", self._choose_output)
        choose_output.grid(row=3, column=0, padx=12, pady=(0, 8), sticky="ew")
        self.action_buttons.append(choose_output)
        self._hint(output, "Luôn tạo bản mới, không ghi đè draft nguồn.", 4)
        self.save_status = self._hint(sidebar, "Thiết lập được lưu tự động trên máy.", 5)
        self.input_widgets = [self.draft_menu, self.draft_path_entry, self.style_menu,
                              self.instruction_entry, self.execution_mode, self.output_entry]

    def _build_results(self, workspace) -> None:
        main = ctk.CTkFrame(workspace, fg_color="transparent")
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(2, weight=1)
        workflow = ctk.CTkFrame(main, fg_color=COLORS["surface"], corner_radius=14,
                              border_width=1, border_color=COLORS["border_soft"])
        workflow.grid(row=0, column=0, sticky="ew")
        workflow.grid_columnconfigure(0, weight=1)
        self.workspace_title = self._heading(workflow, "Dựng clip cùng ChatGPT / Codex", 0)
        self.workspace_subtitle = self._hint(workflow, "", 1, wraplength=560)

        self.agent_steps = ctk.CTkFrame(workflow, fg_color="transparent")
        self.agent_steps.grid(row=2, column=0, padx=14, pady=(0, 12), sticky="ew")
        self.agent_steps.grid_columnconfigure(0, weight=1)
        first = ctk.CTkFrame(self.agent_steps, fg_color=COLORS["surface_alt"], corner_radius=10)
        first.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        first.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(first, text="1  Gửi ngữ cảnh vào chat", anchor="w", font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=COLORS["text"]).grid(row=0, column=0, padx=12, pady=(7, 0), sticky="w")
        self.context_status = ctk.CTkLabel(first, text="Xuất file → đính kèm vào ChatGPT / Codex", anchor="w", height=18,
                                          font=ctk.CTkFont(size=11), text_color=COLORS["text_muted"])
        self.context_status.grid(row=1, column=0, padx=12, pady=(0, 7), sticky="w")
        self.export_button = self._secondary_button(first, "Xuất ngữ cảnh", self._export_agent_context, width=115)
        self.export_button.grid(row=0, column=1, rowspan=2, padx=4, pady=10)
        self.copy_prompt_button = self._secondary_button(first, "Chép lệnh", self._copy_agent_prompt, width=85)
        self.copy_prompt_button.grid(row=0, column=2, rowspan=2, padx=4, pady=10)
        self.context_folder_button = self._secondary_button(first, "Thư mục", self._open_context_folder, width=70)
        self.context_folder_button.grid(row=0, column=3, rowspan=2, padx=(4, 10), pady=10)
        self.action_buttons.extend([self.export_button, self.copy_prompt_button, self.context_folder_button])

        second = ctk.CTkFrame(self.agent_steps, fg_color="transparent")
        second.grid(row=1, column=0, sticky="ew")
        second.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(second, text="2  Nạp decisions.json từ chat", anchor="w", height=20, font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=COLORS["text"]).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.decisions_entry = self._entry(second, "Chọn decisions.json — không phải file ngữ cảnh", variable=self.decisions_var)
        self.decisions_entry.grid(row=1, column=0, padx=(0, 8), sticky="ew")
        self.choose_decisions_button = self._secondary_button(second, "Chọn JSON", self._choose_decisions, width=100, height=36)
        self.choose_decisions_button.grid(row=1, column=1)
        self.action_buttons.append(self.choose_decisions_button)
        self.input_widgets.append(self.decisions_entry)

        metrics = ctk.CTkFrame(main, fg_color="transparent")
        metrics.grid(row=1, column=0, sticky="ew", pady=10)
        metrics.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="metric")
        self.metric_labels = {}
        for index, (key, label) in enumerate((("texts", "Đoạn text"), ("sfx", "SFX"),
                                              ("animations", "Text FX"), ("highlights", "Text tô vàng"))):
            cell = ctk.CTkFrame(metrics, fg_color=COLORS["surface"], corner_radius=10)
            cell.grid(row=0, column=index, sticky="ew", padx=(0 if index == 0 else 4, 0 if index == 3 else 4))
            value = ctk.CTkLabel(cell, text="—", font=ctk.CTkFont(size=22, weight="bold"), text_color=COLORS["text"])
            value.pack(side="left", padx=(12, 8), pady=8)
            ctk.CTkLabel(cell, text=label, font=ctk.CTkFont(size=12), text_color=COLORS["text_muted"]).pack(side="left")
            self.metric_labels[key] = value

        self.result_tabs = ctk.CTkTabview(main, fg_color=COLORS["surface"], corner_radius=12,
                                         segmented_button_selected_color=COLORS["primary"],
                                         segmented_button_unselected_color=COLORS["surface_alt"],
                                         text_color=COLORS["text"], anchor="w")
        self.result_tabs.grid(row=2, column=0, sticky="nsew")
        for name in ("Kế hoạch", "Nhật ký", "Thư viện & cài đặt"):
            tab = self.result_tabs.add(name)
            tab.grid_columnconfigure(0, weight=1)
            tab.grid_rowconfigure(0, weight=1)
        self.plan_preview = PlanPreview(self.result_tabs.tab("Kế hoạch"), COLORS)
        self.plan_preview.grid(row=0, column=0, sticky="nsew")
        self._build_log(self.result_tabs.tab("Nhật ký"))
        self._build_utilities(self.result_tabs.tab("Thư viện & cài đặt"))

        footer = ctk.CTkFrame(main, fg_color=COLORS["surface"], corner_radius=12)
        footer.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        footer.grid_columnconfigure(0, weight=1)
        self.progress_label = ctk.CTkLabel(footer, text="Chọn draft để bắt đầu", anchor="w", wraplength=620, height=20,
                                          text_color=COLORS["text_muted"], font=ctk.CTkFont(size=12))
        self.progress_label.grid(row=0, column=0, columnspan=2, padx=14, pady=(8, 2), sticky="ew")
        self.progress = ctk.CTkProgressBar(footer, height=3, mode="indeterminate", progress_color=COLORS["primary"])
        self.progress.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14)
        self.progress.grid_remove()
        buttons = ctk.CTkFrame(footer, fg_color="transparent")
        buttons.grid(row=2, column=0, columnspan=2, padx=12, pady=10, sticky="ew")
        buttons.grid_columnconfigure(0, weight=1)
        self.open_output_button = self._secondary_button(buttons, "Mở bản clone", self._open_output, width=110)
        self.open_output_button.grid(row=0, column=0, sticky="w")
        self.open_output_button.configure(state="disabled")
        self.preview_button = self._action_button(buttons, "Xem trước kế hoạch", self._preview_text_sfx, False)
        self.preview_button.grid(row=0, column=1, padx=(8, 8))
        self.clone_button = self._action_button(buttons, "3  Tạo bản clone", self._apply_text_sfx, True)
        self.clone_button.grid(row=0, column=2)
        self.action_buttons.extend([self.preview_button, self.clone_button])
        self._log("Sẵn sàng. Chọn draft → xuất ngữ cảnh → nạp quyết định → xem trước → tạo clone.\nApp không tự gọi ChatGPT và không cần API key.")

    def _build_log(self, tab) -> None:
        frame = ctk.CTkFrame(tab, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)
        self.follow_log = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(frame, text="Theo dõi log mới khi ở cuối", variable=self.follow_log,
                        font=ctk.CTkFont(size=12), checkbox_width=18, checkbox_height=18).grid(row=0, column=0, sticky="w", padx=8, pady=8)
        self._secondary_button(frame, "Xóa hiển thị", self._clear_log, width=100, height=28).grid(row=0, column=1, padx=8)
        self.log_box = ctk.CTkTextbox(frame, wrap="word", fg_color=COLORS["background"],
                                      text_color=COLORS["text_muted"], font=ctk.CTkFont(family="Consolas", size=12))
        self.log_box.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=4, pady=(0, 4))
        self.log_box.configure(state="disabled")

    def _build_utilities(self, tab) -> None:
        body = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        body.grid(row=0, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)
        sections = (
            ("Tài nguyên CapCut", "Duyệt metadata SFX, hiệu ứng và chuyển cảnh. Metadata chưa thay thế việc nghe / xem.",
             (("Mở thư viện CapCut", self._open_material_catalog),)),
            ("Âm thanh trên máy", "Thêm file vào nhóm pop, swoosh… rồi quét lại để cập nhật thư viện SFX.",
             (("Mở thư mục SFX", self._open_custom_sfx_folder), ("Quét lại SFX", self._refresh_sfx_libraries))),
            ("Học style từ draft", "Chỉ cập nhật khi có draft mẫu mới. Việc này có thể mất thời gian.",
             (("Cập nhật dữ liệu style", self._retrain),)),
            ("Cấu hình đã lưu", "Draft, style, chỉ dẫn, thư mục xuất và đường dẫn quyết định được tự khôi phục khi mở app.",
             (("Xóa cấu hình đã lưu", self._clear_session_settings),)),
        )
        for row, (title, description, actions) in enumerate(sections):
            card = self._settings_card(body, row, title)
            self._hint(card, description, 1, wraplength=540)
            bar = ctk.CTkFrame(card, fg_color="transparent")
            bar.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="w")
            for column, (label, command) in enumerate(actions):
                button = self._secondary_button(bar, label, command, width=160)
                button.grid(row=0, column=column, padx=(0, 8))
                self.action_buttons.append(button)

    @staticmethod
    def _heading(parent, text, row):
        label = ctk.CTkLabel(parent, text=text, anchor="w", height=24, text_color=COLORS["text"], font=ctk.CTkFont(size=18, weight="bold"))
        label.grid(row=row, column=0, padx=14, pady=(12, 4), sticky="ew")
        return label

    @staticmethod
    def _hint(parent, text, row, wraplength=265):
        label = ctk.CTkLabel(parent, text=text, anchor="w", justify="left", wraplength=wraplength, height=18,
                            text_color=COLORS["text_muted"], font=ctk.CTkFont(size=12))
        label.grid(row=row, column=0, padx=12, pady=(0, 10), sticky="ew")
        return label

    @staticmethod
    def _settings_card(parent, row, title):
        card = ctk.CTkFrame(parent, corner_radius=10, fg_color=COLORS["surface_alt"])
        card.grid(row=row, column=0, padx=8, pady=(0, 10), sticky="ew")
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(card, text=title, font=ctk.CTkFont(size=11, weight="bold"), text_color=COLORS["cyan"]).grid(
            row=0, column=0, padx=12, pady=(10, 8), sticky="w")
        return card

    @staticmethod
    def _entry(parent, placeholder, variable=None):
        return ctk.CTkEntry(parent, placeholder_text=placeholder, textvariable=variable,
                            height=36, corner_radius=7, fg_color=COLORS["background"],
                            border_color=COLORS["border"], text_color=COLORS["text"],
                            placeholder_text_color=COLORS["text_dim"], font=ctk.CTkFont(size=12))

    @staticmethod
    def _option_menu(parent, values, command=None):
        return ctk.CTkOptionMenu(parent, values=values, command=command, height=36, corner_radius=7,
                                fg_color=COLORS["background"], button_color=COLORS["primary_soft"],
                                button_hover_color=COLORS["primary"], text_color=COLORS["text"],
                                dropdown_fg_color=COLORS["surface_alt"], dropdown_hover_color=COLORS["surface_hover"],
                                dynamic_resizing=False, font=ctk.CTkFont(size=12))

    @staticmethod
    def _secondary_button(parent, text, command, width=0, height=34):
        return ctk.CTkButton(parent, text=text, command=command, width=width, height=height, corner_radius=7,
                             fg_color=COLORS["surface_alt"], hover_color=COLORS["surface_hover"],
                             border_width=1, border_color=COLORS["border"], text_color=COLORS["text"],
                             font=ctk.CTkFont(size=12))

    @staticmethod
    def _action_button(parent, text, command, primary):
        return ctk.CTkButton(parent, text=text, command=command, height=40, width=165, corner_radius=8,
                             font=ctk.CTkFont(size=13, weight="bold"),
                             fg_color=COLORS["primary"] if primary else COLORS["surface_alt"],
                             hover_color=COLORS["primary_hover"] if primary else COLORS["surface_hover"],
                             border_width=0 if primary else 1, border_color=COLORS["border"], text_color=COLORS["text"])
