from __future__ import annotations

from os.path import abspath, expanduser, normcase
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from core.jewelry.jobs import VOICE_EXTENSIONS
from core.jewelry.media import input_path
from core.jewelry.models import JewelryRequest
from core.jewelry.sheets import parse_google_sheet_url

from . import jewelry_widgets as w


def _path_key(value: str) -> str:
    value = value.strip()
    if len(value) > 1 and value[0] == value[-1] == '"':
        value = value[1:-1]
    return normcase(abspath(expanduser(value))) if value else ""


class IntakePage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=w.BG)
        self.app = app
        self.step = 0
        self.audio_files = []
        self.selected = set()
        self.scanned_path = ""
        self.snapshot = app.configuration.model_copy(deep=True)
        self.values = {
            key: ctk.StringVar(value=str(app.preferences.get(key, default)))
            for key, default in {
                "voice_dir": "",
                "broll_dir": "",
                "output_dir": str(app.workspace / "output" / "Jewelry"),
                "google_sheet_url": "",
                "sheet_tab": "",
                "audio_column": "audio",
                "script_column": "script",
                "music_path": "",
            }.items()
        }
        old_music = self.values["music_path"].get()
        self.music_mode = ctk.StringVar(
            value=app.preferences.get(
                "music_mode",
                "none"
                if old_music.casefold() == "none"
                else "file"
                if old_music
                else "auto",
            )
        )
        if old_music.casefold() == "none":
            self.values["music_path"].set("")
        self.sheet_mode = ctk.StringVar(value="google")
        self.consent = ctk.BooleanVar(value=False)
        self.errors = {}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        w.heading(
            self,
            "Tạo lô dựng mới",
            "Một audio · một dự án. Chọn nguồn và chốt cấu hình trước khi chạy.",
        ).grid(row=0, column=0, sticky="ew", pady=(0, 18))
        self.steps = w.label(self, "", size=13, color=w.JADE)
        self.steps.grid(row=1, column=0, sticky="w", pady=(0, 16))
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.grid(row=2, column=0, sticky="nsew")
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(0, weight=1)
        self.body = ctk.CTkScrollableFrame(
            content, fg_color=w.SURFACE, corner_radius=14
        )
        self.body.grid(row=0, column=0, sticky="nsew", padx=(0, 18))
        self.body.grid_columnconfigure(0, weight=1)
        self.summary = w.card(content, width=280)
        self.summary.grid(row=0, column=1, sticky="ns")
        self.summary.grid_propagate(False)
        self.render()

    def show(self):
        self.render_summary()

    def field(self, key, title, *, kind="", hint=""):
        box = ctk.CTkFrame(self.body, fg_color="transparent")
        box.pack(fill="x", padx=15, pady=(10, 2))
        box.grid_columnconfigure(0, weight=1)
        w.label(box, title, color=w.MUTED).grid(
            row=0, column=0, sticky="w", pady=(0, 5)
        )
        control = w.entry(box, self.values[key])
        control.grid(row=1, column=0, sticky="ew")
        if kind:
            w.button(box, "Chọn", lambda: self.browse(key, kind), width=70).grid(
                row=1, column=1, padx=(8, 0)
            )
        error = w.label(
            box, "", color=w.DANGER, anchor="w", justify="left", wraplength=620
        )
        error.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.errors[key] = (error, control)
        if hint:
            w.note(box, hint).grid(
                row=3, column=0, columnspan=2, sticky="ew", pady=(0, 3)
            )

    def browse(self, key, kind):
        if self.app.busy:
            return
        path = (
            filedialog.askdirectory(parent=self)
            if kind == "dir"
            else filedialog.askopenfilename(
                parent=self,
                filetypes=[
                    ("Nhạc", "*.mp3 *.wav *.m4a *.mp4 *.flac"),
                    ("Tất cả", "*.*"),
                ],
            )
        )
        if path:
            self.values[key].set(path)
            self.consent.set(False)

    def render(self):
        for child in self.body.winfo_children():
            child.destroy()
        self.errors = {}
        titles = ["Nguồn đầu vào", "Chọn audio", "Kịch bản & nhạc", "Kiểm tra"]
        self.steps.configure(
            text="    →    ".join(
                f"{'●' if index == self.step else '✓' if index < self.step else index + 1}  {title}"
                for index, title in enumerate(titles)
            )
        )
        if self.step == 0:
            for key, title, hint in [
                (
                    "voice_dir",
                    "Thư mục voice-over",
                    "Giữ nguyên tên file; hỗ trợ audio và lời đọc trong MOV/MP4.",
                ),
                (
                    "broll_dir",
                    "Kho B-roll sản phẩm",
                    "Đọc cả thư mục con, không lấy source bên ngoài kho.",
                ),
                (
                    "output_dir",
                    "Thư mục lưu dự án",
                    "Đặt ngoài voice-over và B-roll để giữ nguyên nguồn.",
                ),
            ]:
                self.field(key, title, kind="dir", hint=hint)
        elif self.step == 1:
            tools = ctk.CTkFrame(self.body, fg_color="transparent")
            tools.pack(fill="x", padx=15, pady=15)
            w.label(
                tools, f"{len(self.audio_files)} audio trong thư mục", bold=True
            ).pack(side="left")
            w.button(tools, "Chọn tất cả", self.select_all, width=105).pack(
                side="right"
            )
            w.button(tools, "Bỏ chọn", self.select_none, width=90).pack(
                side="right", padx=6
            )
            self.audio_choices = {}
            for path in self.audio_files:
                choice = ctk.BooleanVar(value=path.name in self.selected)
                self.audio_choices[path.name] = choice
                ctk.CTkCheckBox(
                    self.body,
                    text=path.name,
                    variable=choice,
                    command=lambda name=path.name: self.select_audio(name),
                    fg_color=w.JADE_DARK,
                    hover_color=w.RAISED,
                    text_color=w.TEXT,
                    font=ctk.CTkFont(family="Segoe UI", size=14),
                ).pack(fill="x", padx=20, pady=9)
            self.audio_error = w.note(
                self.body,
                "Mỗi tên file được chọn tạo một dự án riêng, không ghép nhiều audio thành một video.",
            )
            self.audio_error.pack(fill="x", padx=15, pady=18)
        elif self.step == 2:
            w.label(self.body, "Kịch bản & đối chiếu", bold=True, size=18).pack(
                anchor="w", padx=15, pady=15
            )
            for value, text in [
                ("google", "Dùng Google Sheets bằng liên kết"),
                ("none", "Dựng toàn bộ audio đã chọn mà không cần sheet"),
            ]:
                ctk.CTkRadioButton(
                    self.body,
                    text=text,
                    variable=self.sheet_mode,
                    value=value,
                    command=self.change_options,
                    fg_color=w.JADE,
                    hover_color=w.JADE_DARK,
                    text_color=w.TEXT,
                ).pack(anchor="w", padx=18, pady=10)
            if self.sheet_mode.get() == "google":
                for key, title in [
                    ("google_sheet_url", "Liên kết Google Sheets"),
                    ("sheet_tab", "Tên tab (nếu cần chỉ định)"),
                    ("audio_column", "Cột tên audio"),
                    ("script_column", "Cột kịch bản"),
                ]:
                    self.field(key, title)
                w.note(
                    self.body,
                    "Codex đọc sheet bằng connector có quyền truy cập trước khi phân tích audio. Không cần công khai sheet, không sửa sheet.",
                ).pack(fill="x", padx=15, pady=12)
            else:
                w.note(
                    self.body,
                    "Chưa đối chiếu kịch bản. Dùng transcript Groq cho cả lô; giữ mốc từ gốc, không tự đoán tên sản phẩm còn nghi ngờ.",
                    warning=True,
                ).pack(fill="x", padx=15, pady=12)
            w.label(self.body, "Nhạc nền", bold=True, size=18).pack(
                anchor="w", padx=15, pady=(20, 10)
            )
            for value, text in [
                ("auto", "Tự chọn phù hợp · ưu tiên không lời"),
                ("file", "Dùng file nhạc chỉ định"),
                ("none", "Không dùng nhạc"),
            ]:
                ctk.CTkRadioButton(
                    self.body,
                    text=text,
                    variable=self.music_mode,
                    value=value,
                    command=self.change_options,
                    fg_color=w.JADE,
                    hover_color=w.JADE_DARK,
                    text_color=w.TEXT,
                ).pack(anchor="w", padx=18, pady=8)
            if self.music_mode.get() == "file":
                self.field("music_path", "File nhạc nền", kind="file")
        else:
            w.label(
                self.body,
                f"Kiểm tra {len(self.selected)} dự án riêng",
                bold=True,
                size=20,
            ).pack(anchor="w", padx=15, pady=15)
            sheet = (
                "Google Sheets · chờ Codex đọc"
                if self.sheet_mode.get() == "google"
                else "Không dùng sheet · chưa đối chiếu kịch bản"
            )
            for title, value in [
                ("Audio đã chọn", "\n".join(sorted(self.selected))),
                ("Kịch bản", sheet),
                (
                    "Nhạc",
                    {
                        "auto": "Tự chọn phù hợp",
                        "file": self.values["music_path"].get(),
                        "none": "Không dùng nhạc",
                    }[self.music_mode.get()],
                ),
                (
                    "Cấu hình",
                    f"Bản riêng v{self.snapshot.version} · không đổi theo cài đặt mới",
                ),
                ("Xuất tự động", "Tắt"),
            ]:
                w.label(self.body, title, color=w.MUTED).pack(
                    anchor="w", padx=15, pady=(10, 2)
                )
                w.note(
                    self.body,
                    value,
                    warning=title == "Kịch bản" and self.sheet_mode.get() == "none",
                ).pack(fill="x", padx=15)
            ctk.CTkCheckBox(
                self.body,
                text="Cho phép gửi voice-over lô này tới Groq và AudioLab",
                variable=self.consent,
                fg_color=w.JADE_DARK,
                hover_color=w.RAISED,
                text_color=w.TEXT,
            ).pack(anchor="w", padx=15, pady=(25, 9))
            w.note(
                self.body,
                "Không ghi nhớ quyền cho lô sau. Dừng nếu dịch vụ yêu cầu thanh toán thêm. Tạo lô chưa gọi API.",
            ).pack(fill="x", padx=15)
            self.review_error = w.note(self.body, "", warning=True)
            self.review_error.pack(fill="x", padx=15, pady=8)
        footer = ctk.CTkFrame(self.body, fg_color="transparent")
        footer.pack(fill="x", padx=15, pady=22)
        if self.step:
            w.button(footer, "← Quay lại", self.back).pack(side="left")
        w.button(
            footer,
            "Tạo lô dự án" if self.step == 3 else "Tiếp tục →",
            self.create if self.step == 3 else self.next,
            primary=True,
            width=150,
        ).pack(side="right")
        self.render_summary()

    def render_summary(self):
        for child in self.summary.winfo_children():
            child.destroy()
        w.label(
            self.summary, "CẤU HÌNH CỦA LÔ NÀY", size=11, color=w.GOLD, bold=True
        ).pack(anchor="w", padx=18, pady=(20, 10))
        w.label(
            self.summary, f"Phiên bản {self.snapshot.version}", size=19, bold=True
        ).pack(anchor="w", padx=18)
        w.label(
            self.summary, "9:16  ·  1080 × 1920  ·  30 fps", size=12, color=w.JADE
        ).pack(anchor="w", padx=18, pady=(15, 8))
        values = {target.key: target.value for target in self.snapshot.targets}
        skin = " / ".join(
            f"{values[key]:g}"
            for key in ("skin.smooth", "skin.whitening", "skin.blemish", "skin.wrinkle")
        )
        mix = self.snapshot.mix_reference
        for title, text in [
            ("Nhịp nghỉ mục tiêu", "0,1 giây · bảo vệ âm"),
            ("Chuyển cảnh", "Template nhẹ nhàng, mọi mối nối"),
            ("B-roll", "Không trùng source trong lô"),
            ("Làn da · 4 mục", skin),
            ("Số thông số hình", str(len(self.snapshot.targets))),
            (
                "Giọng / nhạc tham chiếu",
                f"{mix.voice_gain_db:+.2f} / {mix.music_gain_db:+.2f} dB",
            ),
            ("Phụ đề / xuất tự động", "Không thêm / Tắt"),
        ]:
            w.label(self.summary, title, size=11, color=w.MUTED).pack(
                anchor="w", padx=18, pady=(13, 2)
            )
            w.label(self.summary, text, size=12, justify="left", wraplength=240).pack(
                anchor="w", padx=18
            )
        w.button(
            self.summary,
            "Chỉnh trong Thiết lập",
            lambda: self.app.navigate("settings"),
            width=235,
        ).pack(padx=18, pady=(24, 8))
        if self.snapshot.version != self.app.configuration.version:
            w.label(
                self.summary,
                "Có cấu hình mới; lô này chưa đổi.",
                color=w.WARNING,
                size=11,
                wraplength=235,
            ).pack(padx=18, pady=8)
            w.button(
                self.summary, "Nạp cấu hình mới", self.reload_configuration, width=235
            ).pack(padx=18, pady=6)

    def reload_configuration(self):
        self.snapshot = self.app.configuration.model_copy(deep=True)
        self.consent.set(False)
        self.render_summary()

    def change_options(self):
        self.consent.set(False)
        self.render()

    def select_all(self):
        self.selected = {path.name for path in self.audio_files}
        self.consent.set(False)
        self.render()

    def select_none(self):
        self.selected = set()
        self.consent.set(False)
        self.render()

    def select_audio(self, name):
        if self.audio_choices[name].get():
            self.selected.add(name)
        else:
            self.selected.discard(name)
        self.consent.set(False)

    def back(self):
        if not self.app.busy:
            self.step = max(0, self.step - 1)
            self.render()

    def error(self, key, message):
        error, control = self.errors[key]
        error.configure(text=message)
        control.configure(border_color=w.DANGER)
        control.focus_set()

    def next(self):
        if self.app.busy:
            return
        if self.step == 0:
            for key in ("voice_dir", "broll_dir", "output_dir"):
                if not self.values[key].get().strip():
                    return self.error(key, "Anh chọn hoặc nhập đường dẫn này.")
            paths = {
                key: self.values[key].get()
                for key in ("voice_dir", "broll_dir", "output_dir")
            }

            def scan():
                voice, repo, output = (
                    input_path(paths[key])
                    for key in ("voice_dir", "broll_dir", "output_dir")
                )
                if not voice.is_dir() or not repo.is_dir():
                    raise ValueError("Kiểm tra lại thư mục voice-over và kho B-roll")
                if (
                    output == voice
                    or voice in output.parents
                    or output == repo
                    or repo in output.parents
                ):
                    raise ValueError("Thư mục lưu dự án phải nằm ngoài nguồn")
                files = sorted(
                    path
                    for path in voice.iterdir()
                    if path.is_file() and path.suffix.casefold() in VOICE_EXTENSIONS
                )
                if not files:
                    raise ValueError("Thư mục voice-over chưa có audio hợp lệ")
                return voice, files

            def scanned(result):
                if any(
                    _path_key(self.values[key].get()) != _path_key(value)
                    for key, value in paths.items()
                ):
                    self.app.set_status(
                        "Đường dẫn đã đổi trong lúc kiểm tra. Bấm Tiếp tục để kiểm tra nguồn hiện tại.",
                        error=True,
                    )
                    return
                voice, files = result
                self.audio_files = files
                if self.scanned_path != str(voice):
                    excluded = set(
                        str(self.app.preferences.get("excluded_audio", "")).split(";")
                    )
                    previous_voice = self.app.preferences.get("voice_dir", "")
                    if _path_key(previous_voice) != _path_key(str(voice)):
                        excluded = set()
                    self.selected = {
                        path.name
                        for path in files
                        if path.name not in excluded and path.stem not in excluded
                    }
                self.scanned_path = str(voice)
                self.step = 1
                self.render()

            self.consent.set(False)
            self.app.run(
                scan, "Đang kiểm tra nguồn và liệt kê audio · chưa gọi API", scanned
            )
            return
        if self.step == 1 and not self.selected:
            self.audio_error.configure(
                text="Anh chọn ít nhất một audio để tạo lô.", text_color=w.DANGER
            )
            return
        if self.step == 2:
            if self.sheet_mode.get() == "google":
                try:
                    parse_google_sheet_url(self.values["google_sheet_url"].get())
                except ValueError as error:
                    return self.error("google_sheet_url", str(error))
                for key in ("audio_column", "script_column"):
                    if not self.values[key].get().strip():
                        return self.error(key, "Điền tên cột cần ghép trong sheet.")
            if (
                self.music_mode.get() == "file"
                and not Path(
                    self.values["music_path"].get().strip().strip('"')
                ).is_file()
            ):
                return self.error("music_path", "Anh chọn đúng file nhạc có trên máy.")
        self.step = min(3, self.step + 1)
        self.render()

    def create(self):
        if self.app.busy:
            return
        if not self.consent.get():
            self.review_error.configure(
                text="Anh cần xác nhận quyền gửi voice-over cho đúng lô này."
            )
            return
        values = {key: variable.get().strip() for key, variable in self.values.items()}
        request = JewelryRequest(
            **values,
            script_mode=self.sheet_mode.get(),
            music_mode=self.music_mode.get(),
            selected_audio=sorted(self.selected),
            external_audio_approved=True,
            configuration=self.snapshot.model_copy(deep=True),
        )
        preferences = values | {"music_mode": self.music_mode.get()}

        def created(result):
            self.consent.set(False)
            self.app.save_preferences(preferences)
            self.step = 0
            self.snapshot = self.app.configuration.model_copy(deep=True)
            self.render()
            self.app.navigate("jobs")
            self.app.pages["jobs"].select_ids([job["job_id"] for job in result["jobs"]])

        self.app.run(
            lambda: self.app.jobs.create(request),
            "Tạo lô · chưa phân tích audio · không xuất",
            created,
        )
