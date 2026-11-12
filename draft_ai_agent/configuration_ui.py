from __future__ import annotations

import json
from tkinter import messagebox

import customtkinter as ctk

from .job_store import JobCreateRequest
from .schemas import StyleId
from .style_configuration import ClipConfiguration, ConfigureRequest, ConfirmationRequest, SaveProfileRequest
from .utils import json_fingerprint


GROUPS = {"subtitles": "Phụ đề tự động · CapCut", "typography": "Chữ · font / viền / bóng / vị trí", "text": "Hoa/thường & highlight", "text_fx": "Chuyển động chữ",
          "sfx": "Âm thanh SFX", "stickers": "Sticker / meme", "video_effects": "Hiệu ứng video", "transitions": "Chuyển cảnh",
          "voice": "Giọng nói do anh chọn", "music": "Nhạc & phối âm"}
LABELS = {"mode": "Chế độ", "font_name": "Tên font + biến thể", "font_path": "File font chính xác", "size": "Cỡ chữ (đơn vị draft)",
          "language": "Ngôn ngữ nhận dạng", "target_words_per_line": "Ưu tiên số từ mỗi dòng",
          "maximum_words_per_line": "Giới hạn từ mỗi dòng (giữ cụm nghĩa)", "maximum_lines": "Tối đa dòng",
          "maximum_duration_ms": "Thời lượng phụ đề tối đa (ms)", "pause_split_ms": "Tách khi khoảng lặng ≥ (ms)",
          "tail_ms": "Đuôi sau từ cuối (ms)", "protected_phrases": "Cụm nghĩa không tách giữa dòng",
          "caption_segment_ids": "ID text xác nhận là phụ đề", "decorative_text_segment_ids": "ID text trang trí (không phải phụ đề)",
          "color": "Màu chữ", "border_color": "Màu viền", "border_width": "Viền (đơn vị draft)", "shadow_alpha": "Opacity bóng (0–1)",
          "shadow_blur": "Độ nhòe bóng", "shadow_distance": "Khoảng cách bóng", "x": "Vị trí X (-1…1)", "y": "Vị trí Y (-1…1)",
          "alignment": "Căn lề (0/1/2)", "letter_spacing": "Khoảng cách chữ", "line_spacing": "Khoảng cách dòng",
          "capitalization": "Viết hoa theo câu", "highlight": "Tô màu nhấn", "highlight_color": "Màu highlight",
          "highlight_targets": "Nhóm nội dung cần nhấn", "repeat_highlight": "Nhấn lại cụm lặp", "max_highlight_fraction": "Tỷ lệ chữ được nhấn tối đa (0–1)",
          "phases": "Pha vào/ra/loop", "allowed_names": "Tên được phép (trống: agent chọn)", "duration_ms": "Thời lượng (ms)",
          "intensity": "Mức độ (0–1)", "pair_popup_sfx": "Ghép popup với SFX", "enabled": "Bật",
          "categories": "Nhóm âm", "maximum_per_minute": "Tối đa trong 60 giây", "minimum_gap_ms": "Khoảng cách tối thiểu (ms)",
          "maximum_same_asset": "Tối đa lặp cùng tài nguyên", "volume": "Âm lượng tuyến tính (0–2)",
          "align_audible_onset": "Căn tiếng thực sự phát ra", "replace_existing": "Thay SFX hiện có", "themes": "Chủ đề",
          "emotions": "Cảm xúc", "scale": "Tỷ lệ kích thước", "avoid_subject": "Tránh che chủ thể", "target": "Đối tượng tác động",
          "mask": "Mask", "inner_effects": "Hiệu ứng từng đoạn, theo thứ tự", "group_speech": "Ghép các đoạn lời thoại",
          "outer_effects": "Hiệu ứng ngoài clip ghép, theo thứ tự", "selection": "Bài nhạc chỉ định", "mood": "Cảm xúc nhạc",
          "fade_in_ms": "Fade vào (ms)", "fade_out_ms": "Fade ra (ms)", "replace_segment_ids": "ID đoạn nhạc được phép thay (trống: chỉ thêm)"}


class ConfigurationWindow(ctk.CTkToplevel):
    def __init__(self, master, jobs, job_id=None):
        super().__init__(master)
        self.jobs, self.job_id = jobs, job_id
        self.job = jobs.store.get(job_id) if job_id else None
        self.widgets = {}
        self.title("Cấu hình lần dựng · Không tự đổi mặc định kênh")
        self.geometry("1240x850")
        self.grid_columnconfigure((0, 1), weight=1)
        self.grid_rowconfigure(1, weight=1)
        header = ctk.CTkFrame(self)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=12)
        self.draft = ctk.CTkEntry(header, width=470, placeholder_text="Tên hiển thị chính xác hoặc đường dẫn draft")
        self.draft.pack(side="left", padx=8, pady=12)
        if self.job:
            self.draft.insert(0, self.job.source_draft_path)
            self.draft.configure(state="disabled")
        self.style = ctk.CTkOptionMenu(header, values=[s.value for s in StyleId], width=270, command=self._load_profile)
        self.style.pack(side="left", padx=8)
        self.style.set(self.job.style_id.value if self.job else StyleId.channel_a_tiso_montserrat.value)
        if self.job:
            self.style.configure(state="disabled")
        self.form = ctk.CTkScrollableFrame(self)
        self.form.grid(row=1, column=0, sticky="nsew", padx=(12, 6))
        self.form.grid_columnconfigure(1, weight=1)
        self.preview = ctk.CTkTextbox(self, wrap="word", font=("Consolas", 12))
        self.preview.grid(row=1, column=1, sticky="nsew", padx=(6, 12))
        footer = ctk.CTkFrame(self)
        footer.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=12)
        for title, callback in [("1 · Xem toàn bộ", self._preview), ("2 · Lưu riêng clip", self._save),
                                ("3 · Xác nhận cấu hình", self._confirm), ("Lưu làm mặc định kênh", self._save_default)]:
            ctk.CTkButton(footer, text=title, command=callback, width=200).pack(side="left", padx=8, pady=12)
        self.profile_revision = jobs.profiles.get(StyleId(self.style.get()))["revision"]
        self._build_form(ClipConfiguration.model_validate(self.job.configuration) if self.job else ClipConfiguration.model_validate(jobs.profiles.get(StyleId(self.style.get()))["configuration"]))

    def _load_profile(self, value):
        profile = self.jobs.profiles.get(StyleId(value))
        self.profile_revision = profile["revision"]
        self._build_form(ClipConfiguration.model_validate(profile["configuration"]))

    def _build_form(self, config):
        for child in self.form.winfo_children():
            child.destroy()
        self.widgets = {}
        self.base = config.model_dump(mode="json")
        row = 0
        for group, title in GROUPS.items():
            ctk.CTkLabel(self.form, text=title, font=("Segoe UI", 16, "bold")).grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=(18, 5))
            row += 1
            if group == "subtitles":
                ctk.CTkLabel(self.form, text="Thiếu phụ đề: báo anh tạo tiếng Việt trong CapCut rồi báo đã xong.\nTool chờ xác nhận, sau đó đọc lại/chia phụ đề; không điều khiển Desktop.\nAPI hiện nhận media/VID, chưa nhận timeline draft local; không upload audio gốc/Whisper.",
                             text_color="#f4b860", justify="left").grid(row=row, column=0, columnspan=2, sticky="w", padx=8)
                row += 1
            if group in {"stickers", "video_effects", "transitions", "voice"}:
                ctk.CTkLabel(self.form, text="Có cấu hình; adapter dựng đang chờ kiểm chứng", text_color="#f4b860").grid(row=row, column=0, columnspan=2, sticky="w", padx=8)
                row += 1
            schema = getattr(config, group).model_json_schema()["properties"]
            for key, value in self.base[group].items():
                label = "Mật độ text có FX (0–1)" if group == "text_fx" and key == "intensity" else LABELS.get(key, key)
                ctk.CTkLabel(self.form, text=label, anchor="w").grid(row=row, column=0, sticky="w", padx=8, pady=5)
                choices = schema[key].get("enum")
                if isinstance(value, bool):
                    widget = ctk.CTkSwitch(self.form, text="", onvalue=True, offvalue=False)
                    if value:
                        widget.select()
                elif choices:
                    widget = ctk.CTkOptionMenu(self.form, values=[str(x) for x in choices])
                    widget.set(str(value))
                else:
                    widget = ctk.CTkEntry(self.form, width=250)
                    widget.insert(0, ", ".join(value) if isinstance(value, list) else str(value))
                widget.grid(row=row, column=1, sticky="ew", padx=8, pady=5)
                self.widgets[(group, key)] = (widget, type(value))
                row += 1
        ctk.CTkLabel(self.form, text="Chỉ dẫn riêng").grid(row=row, column=0, sticky="w", padx=8)
        self.direction = ctk.CTkEntry(self.form)
        self.direction.insert(0, self.base["direction"])
        self.direction.grid(row=row, column=1, sticky="ew", padx=8, pady=8)
        self._preview()

    def _read(self):
        data = json.loads(json.dumps(self.base))
        for (group, key), (widget, kind) in self.widgets.items():
            value = widget.get()
            data[group][key] = [v.strip() for v in value.split(",") if v.strip()] if kind is list else kind(value)
        data["direction"] = self.direction.get()
        return ClipConfiguration.model_validate(data)

    def _preview(self):
        try:
            config = self._read()
            payload = {"style": self.style.get(), "channel_default_revision": self.profile_revision,
                       "configuration": config.model_dump(mode="json"), "fingerprint": json_fingerprint(config.model_dump(mode="json")),
                       "note": "Chỉ lưu riêng clip, trừ khi bấm Lưu làm mặc định. Đơn vị draft khác thang UI CapCut."}
            self.preview.delete("1.0", "end")
            self.preview.insert("end", json.dumps(payload, ensure_ascii=False, indent=2))
            return config
        except (ValueError, TypeError) as exc:
            messagebox.showerror("Thông số chưa hợp lệ", str(exc), parent=self)
            return None

    def _save(self):
        try:
            config = self._preview()
            if config is None:
                return
            if not self.job:
                self.job = self.jobs.create(JobCreateRequest(draft=self.draft.get().strip(), style_id=self.style.get()))
                self.job_id = self.job.job_id
                self.style.configure(state="disabled")
                self.draft.configure(state="disabled")
            self.job = self.jobs.configure(self.job_id, ConfigureRequest(configuration=config, expected_revision=self.job.revision))
            messagebox.showinfo("Đã lưu riêng", f"Tác vụ: {self.job_id}\nKiểm tra bảng bên phải rồi xác nhận. Mặc định kênh giữ nguyên.", parent=self)
        except (OSError, ValueError, RuntimeError) as exc:
            messagebox.showerror("Lưu cấu hình", str(exc), parent=self)

    def _confirm(self):
        try:
            config = self._read()
            if not self.job or self.job.configuration != config.model_dump(mode="json"):
                raise ValueError("Hãy bấm Lưu riêng clip sau thay đổi rồi kiểm tra toàn bộ thông số")
            if messagebox.askyesno("Xác nhận", "Dùng đúng bộ thông số đang hiển thị để dựng clip này?", parent=self):
                self.job = self.jobs.confirm(self.job_id, ConfirmationRequest(fingerprint=json_fingerprint(self.job.configuration)))
                self.clipboard_clear()
                self.clipboard_append(f"Dùng $capcut-story-agent tiếp tục tác vụ {self.job_id}. Cấu hình đã được tôi xác nhận trong tool.")
                messagebox.showinfo("Đã xác nhận", "Đã chép lệnh tiếp tục vào clipboard. Dán vào chat để ChatGPT phân tích nội dung.", parent=self)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Xác nhận cấu hình", str(exc), parent=self)

    def _save_default(self):
        try:
            config = self._preview()
            if config is not None and messagebox.askyesno("Đổi mặc định kênh", "Lưu bộ thông số này làm mặc định mới của kênh? Phiên bản trước vẫn được giữ.", parent=self):
                result = self.jobs.profiles.save(StyleId(self.style.get()), SaveProfileRequest(configuration=config, expected_revision=self.profile_revision, explicit_save=True))
                self.profile_revision = result["revision"]
                self._preview()
        except (OSError, ValueError) as exc:
            messagebox.showerror("Lưu mặc định", str(exc), parent=self)
