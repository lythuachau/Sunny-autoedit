from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from tkinter import messagebox, ttk

import customtkinter as ctk

from .agent_jobs import AgentJobs
from .editor_layout import COLORS
from .editor_preview import PlanPreview
from .schemas import TextSfxAgentResponse
from .service import DraftAIAgent
from .tester_ui import STYLE_OPTIONS


STATE_LABELS = {
    "awaiting_captions": "Chờ phụ đề", "caption_processing": "Kiểm tra phụ đề",
    "created": "Đã nhận lệnh", "preparing": "Đọc draft", "awaiting_agent": "Chờ ChatGPT",
    "planning": "Kiểm tra kế hoạch", "ready": "Sẵn sàng dựng", "applying": "Đang tạo clone",
    "completed": "Hoàn tất", "needs_review": "Cần kiểm tra", "failed": "Có lỗi",
}
CHECK_LABELS = {
    "source_unchanged": "Draft nguồn giữ nguyên", "duration_unchanged": "Thời lượng giữ nguyên",
    "video_and_other_tracks_unchanged": "Video và track ngoài phạm vi giữ nguyên",
    "video_colors_materials_unchanged": "Màu và tài nguyên video giữ nguyên",
    "text_content_and_timing_unchanged": "Nội dung và timing text giữ nguyên",
    "no_new_unresolved_refs": "Không phát sinh tham chiếu tài nguyên lỗi",
    "planned_actions_applied": "Áp dụng đủ hành động trong kế hoạch",
    "music_applied_if_planned": "Nhạc được thêm đúng kế hoạch",
    "planned_case_applied": "Hoa/thường đúng quyết định",
    "planned_highlight_ranges_applied": "Tô vàng đúng vùng đã chọn",
    "configured_typography_applied": "Font / viền / bóng / vị trí đúng cấu hình",
    "unrequested_audio_unchanged": "Âm thanh ngoài phạm vi giữ nguyên",
    "inactive_text_unchanged": "Text bị ẩn / ngoài vùng xuất giữ nguyên",
}


class AgentWorkspace(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.agent = DraftAIAgent()
        self.jobs = AgentJobs(self.agent)
        self.selected_job = None
        self.rendered_revision = None
        self.event_cursor = 0
        self._poll_id = None
        self._list_signature = None
        self._poll_error = ""
        self._manual_process = None
        self.title("CapCut Story Editor · ChatGPT Workspace")
        self.geometry("1320x860")
        self.minsize(1100, 740)
        self.configure(fg_color=COLORS["background"])
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._poll()

    def _button(self, parent, text, command, width=140):
        return ctk.CTkButton(parent, text=text, command=command, width=width, height=35,
                             fg_color=COLORS["surface_alt"], hover_color=COLORS["surface_hover"],
                             border_width=1, border_color=COLORS["border"], text_color=COLORS["text"])

    def _build(self):
        header = ctk.CTkFrame(self, fg_color=COLORS["surface"], corner_radius=0)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text="CapCut Story Editor", font=ctk.CTkFont(size=23, weight="bold"),
                     text_color=COLORS["text"]).grid(row=0, column=0, sticky="w", padx=22, pady=(14, 0))
        ctk.CTkLabel(header, text="ChatGPT ra quyết định  /  Tool thực thi  /  Anh kiểm tra kết quả",
                     text_color=COLORS["text_muted"], font=ctk.CTkFont(size=12)).grid(row=1, column=0, sticky="w", padx=22, pady=(0, 14))
        self._button(header, "Tài nguyên CapCut", self._open_catalog, 155).grid(row=0, column=1, rowspan=2, padx=8)
        self._button(header, "Giao diện cũ", self._open_manual, 120).grid(row=0, column=2, rowspan=2, padx=(0, 20))
        self._button(header, "Thông số dựng", self._open_configuration, 135).grid(row=0, column=3, rowspan=2, padx=(0, 20))
        self._button(header, "Dựng sản phẩm", self._open_jewelry, 135).grid(row=0, column=4, rowspan=2, padx=(0, 12))
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 16))
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)
        sidebar = ctk.CTkFrame(body, width=300, fg_color=COLORS["surface"], corner_radius=14)
        sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(sidebar, text="Tác vụ từ ChatGPT", font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=COLORS["text"]).grid(row=0, column=0, sticky="w", padx=16, pady=(16, 4))
        self.job_count = ctk.CTkLabel(sidebar, text="Chưa có tác vụ", text_color=COLORS["text_muted"])
        self.job_count.grid(row=1, column=0, sticky="w", padx=16, pady=(0, 10))
        listing = ctk.CTkFrame(sidebar, fg_color="transparent")
        listing.grid(row=2, column=0, sticky="nsew", padx=10)
        listing.grid_columnconfigure(0, weight=1)
        listing.grid_rowconfigure(0, weight=1)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Jobs.Treeview", background=COLORS["background"], fieldbackground=COLORS["background"],
                        foreground=COLORS["text"], rowheight=40, font=("Segoe UI", 10), borderwidth=0)
        style.configure("Jobs.Treeview.Heading", background=COLORS["surface_alt"], foreground=COLORS["text_muted"],
                        font=("Segoe UI", 10, "bold"), relief="flat")
        style.map("Jobs.Treeview", background=[("selected", COLORS["primary_soft"])], foreground=[("selected", "white")])
        self.tree = ttk.Treeview(listing, columns=("draft", "state"), show="headings", style="Jobs.Treeview", selectmode="browse")
        self.tree.heading("draft", text="Draft")
        self.tree.heading("state", text="Trạng thái")
        self.tree.column("draft", width=150, minwidth=80)
        self.tree.column("state", width=110, minwidth=85, stretch=False)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll = ctk.CTkScrollbar(listing, command=self.tree.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind("<<TreeviewSelect>>", self._select_job)
        self._button(sidebar, "Sao chép lệnh mẫu cho chat", self._copy_prompt, 255).grid(row=3, column=0, padx=16, pady=(14, 8), sticky="ew")
        ctk.CTkLabel(sidebar, text="Không nhập API key.\nKhông cần xuất / nạp JSON thủ công.\nCó thể đóng cửa sổ theo dõi này.",
                     justify="left", anchor="w", wraplength=260, text_color=COLORS["text_muted"],
                     font=ctk.CTkFont(size=12)).grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 16))
        main = ctk.CTkFrame(body, fg_color="transparent")
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)
        summary = ctk.CTkFrame(main, fg_color=COLORS["surface"], corner_radius=14)
        summary.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        summary.grid_columnconfigure(0, weight=1)
        self.title_label = ctk.CTkLabel(summary, text="Ra lệnh trong chat. Tool lo phần dựng.", anchor="w", wraplength=680,
                                       font=ctk.CTkFont(size=19, weight="bold"), text_color=COLORS["text"])
        self.title_label.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 4))
        self.state_label = ctk.CTkLabel(summary, text="Sẵn sàng nhận tác vụ từ skill capcut-story-agent", anchor="w", wraplength=650,
                                       text_color=COLORS["cyan"], font=ctk.CTkFont(size=13))
        self.state_label.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 14))
        self.tabs = ctk.CTkTabview(main, fg_color=COLORS["surface"], anchor="w",
                                  segmented_button_selected_color=COLORS["primary"],
                                  segmented_button_unselected_color=COLORS["surface_alt"])
        self.tabs.grid(row=1, column=0, sticky="nsew")
        for title in ("Tổng quan", "Kế hoạch", "Timing phụ đề", "Nhật ký", "Khả năng & style"):
            tab = self.tabs.add(title)
            tab.grid_columnconfigure(0, weight=1)
            tab.grid_rowconfigure(0, weight=1)
        self.overview = self._textbox(self.tabs.tab("Tổng quan"))
        self._set_text(self.overview,
            "BẮT ĐẦU TỪ CHATGPT / CODEX\n\n"
            "1. Nói tên draft, style kênh và mục tiêu của clip.\n"
            "2. Chọn hồ sơ, xem toàn bộ thông số và xác nhận cấu hình riêng cho clip.\n"
            "3. ChatGPT chọn tài nguyên; tool dựng clone và lưu bản đối chiếu.\n"
            "4. Sửa qua chat hoặc xác nhận đã hoàn thiện để đánh giá bản chỉnh tay.\n\n"
            "Ví dụ: Dùng $capcut-story-agent clone draft 0925 theo kênh C, cute, SFX rải đều và đồng bộ popup.\n\n"
            "Anh không cần chuyển file giữa chat và app. Agent có công cụ local sẽ thực hiện các bước nội bộ.\n"
            "ChatGPT web thông thường cần connector có quyền truy cập tool này; mở UI không tự tạo kết nối đó.\n\n"
            "Draft nguồn được giữ nguyên. Các tài nguyên chỉ có metadata API sẽ được phân biệt với mẫu Desktop sử dụng được.")
        self.preview = PlanPreview(self.tabs.tab("Kế hoạch"), COLORS)
        self.preview.grid(row=0, column=0, sticky="nsew")
        self.preview.clear("Kế hoạch sẽ tự xuất hiện khi ChatGPT hoàn tất phân tích.")
        self.caption_preview = self._textbox(self.tabs.tab("Timing phụ đề"))
        self._set_text(self.caption_preview, "Bản đối chiếu timing trước/sau sẽ xuất hiện tại đây; cần duyệt trong chat trước khi tạo clone.")
        self.log_box = self._textbox(self.tabs.tab("Nhật ký"), monospace=True)
        capability_box = self._textbox(self.tabs.tab("Khả năng & style"))
        self._set_text(capability_box, self._capability_text())
        footer = ctk.CTkFrame(main, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        footer.grid_columnconfigure(0, weight=1)
        self.monitor_status = ctk.CTkLabel(footer, text="Theo dõi local · tự cập nhật mỗi 1,5 giây", text_color=COLORS["text_muted"], anchor="w")
        self.monitor_status.grid(row=0, column=0, sticky="ew")
        self.open_result = self._button(footer, "Mở bản clone", self._open_result, 130)
        self.open_result.grid(row=0, column=1, padx=(8, 0))
        self.open_result.configure(state="disabled")
        self._button(footer, "Đã hoàn thiện · Đối chiếu", self._review_completed, 205).grid(row=0, column=2, padx=8)

    def _textbox(self, parent, monospace=False):
        box = ctk.CTkTextbox(parent, wrap="word", fg_color=COLORS["background"],
                             text_color=COLORS["text_muted"], font=ctk.CTkFont(family="Consolas" if monospace else "Segoe UI", size=13))
        box.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        box.configure(state="disabled")
        return box

    @staticmethod
    def _set_text(box, text):
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("end", text)
        box.configure(state="disabled")

    def _capability_text(self):
        status = self.agent.status()
        labels = "\n".join(f"• {label}" for label in STYLE_OPTIONS)
        return (f"NHÃN HỒ SƠ STYLE\n{labels}\n\nTài nguyên tham khảo cũ: {status.trained_drafts} draft mẫu · "
                f"{status.custom_sfx_assets + status.sfx_catalog_assets} SFX trong model.\n\n"
                "CHATGPT: đọc ngữ cảnh, viết hoa theo câu, chọn cụm tô vàng và SFX.\n"
                "TOOL: áp font / Text FX / SFX / nhạc theo cấu hình đã duyệt, đồng bộ onset, clone và kiểm tra.\n"
                "Profile mới chưa lưu là đề xuất, không phải thông số kênh đã được anh duyệt. Chỉnh riêng clip không đổi gốc.\n"
                "Snapshot nguồn / AI / bản chỉnh tay lưu ngoài draft. Thư viện học từ đối chiếu; không fine-tune AI.\n"
                "Sticker, video effects, transitions, chuỗi voice và fade nhạc: có schema, adapter ghi còn chờ kiểm chứng.\n\n"
                "CAPCUT API: tìm metadata SFX, nhạc, font, word art, text template, video effect, face effect, transition, filter.\n"
                "Tìm thấy trên API ≠ áp dụng được vào Desktop. Chỉ chọn template local có bộ ghi đã kiểm chứng.\n"
                "Word art ≠ animation popup. Metadata ≠ đã nghe hoặc xem. Chưa có nhận diện sticker hay nghe hiểu audio tự động.\n\n"
                "PHỤ ĐỀ: thiếu thì báo anh tạo trong CapCut và chờ anh báo xong; sau đó đọc lại/chia cụm. Không điều khiển Desktop, upload audio nguồn hay dùng Whisper. API hiện nhận media/VID, không nhận draft local.\n"
                "SỬA TIMING: có phụ đề rồi → chọn trích đoạn timeline → CapCut API → đối chiếu từng từ → xem trước → duyệt clone. Từ sai/thiếu hoặc timing lấn vùng lặng được giữ nguyên để kiểm tra.\n"
                "CHỨC NĂNG CAPCUT RIÊNG: chỉnh STDraft, rough cut và tạo media dùng skill CapCut tương ứng khi được yêu cầu.\n"
                "Không tự upload, đổi sang cloud, chỉnh video hoặc phát sinh chi phí.\n\n"
                "Skill dùng CLI local, không cần bật server. API 127.0.0.1:30000 là đường tích hợp tùy chọn, không tự công khai lên mạng.")

    def _poll(self):
        try:
            jobs = self.jobs.store.list()
            signature = [(job.job_id, job.revision) for job in jobs]
            if signature != self._list_signature:
                position = self.tree.yview()[0]
                self.tree.delete(*self.tree.get_children())
                for job in jobs:
                    self.tree.insert("", "end", iid=job.job_id, values=(Path(job.source_draft_path).name, STATE_LABELS[job.state]))
                if self.selected_job and self.tree.exists(self.selected_job):
                    self.tree.selection_set(self.selected_job)
                    self.tree.yview_moveto(position)
                elif not self.selected_job and jobs:
                    self.tree.selection_set(jobs[0].job_id)
                self._list_signature = signature
            self.job_count.configure(text=f"{len(jobs)} tác vụ gần nhất" if jobs else "Chưa có tác vụ — bắt đầu từ chat")
            if self.selected_job:
                self._render_job(self.jobs.store.get(self.selected_job))
            if self._poll_error:
                self.monitor_status.configure(text="Đã kết nối lại dữ liệu local", text_color=COLORS["success"])
                self._poll_error = ""
        except (OSError, ValueError, sqlite3.Error) as exc:
            self._poll_error = str(exc)
            self.monitor_status.configure(text=f"Lỗi đọc tác vụ: {str(exc)[:100]}", text_color=COLORS["warning"])
        finally:
            self._poll_id = self.after(1500, self._poll)

    def _select_job(self, _event=None):
        selection = self.tree.selection()
        if not selection or selection[0] == self.selected_job:
            return
        self.selected_job = selection[0]
        self.rendered_revision = None
        self.event_cursor = 0
        self._set_text(self.log_box, "")
        try:
            self._render_job(self.jobs.store.get(self.selected_job))
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.monitor_status.configure(text=f"Lỗi đọc tác vụ: {str(exc)[:100]}", text_color=COLORS["warning"])

    def _render_job(self, job):
        if job.revision != self.rendered_revision:
            self.title_label.configure(text=Path(job.source_draft_path).name)
            color = COLORS["danger"] if job.state == "failed" else COLORS["warning"] if job.state == "needs_review" else COLORS["cyan"]
            self.state_label.configure(text=f"{STATE_LABELS[job.state]} · {job.message}", text_color=color)
            verification = "Chưa có kết quả kiểm tra clone."
            if job.verification:
                verification = "\n".join(f"{'Đạt' if passed else 'CẦN KIỂM TRA'} · {CHECK_LABELS.get(key, key)}"
                                          for key, passed in job.verification.get("checks", {}).items())
                verification += "\n\nChưa xác minh bằng nghe / xem trong CapCut."
            if job.baseline_snapshot_id:
                from .review_library import REVIEW_QUESTION
                verification += f"\n\nĐã lưu bản đối chiếu: {job.baseline_snapshot_id}\n\n{REVIEW_QUESTION}"
            caption_description = ("Sửa timing qua trích đoạn CapCut API. Xem trước tại tab Timing phụ đề và duyệt trong chat; không tự sửa chữ."
                                   if job.caption_repair else f"Draft cần anh tạo phụ đề: {job.caption_workspace_path or job.source_draft_path}\n"
                                   "Chỉ đọc kết quả CapCut; không nhận dạng audio local hoặc upload file nguồn.")
            if job.sentence_subtitles:
                caption_description = "ChatGPT đọc toàn câu rồi chia cụm nghĩa; xem trước tại tab Timing phụ đề và duyệt trong chat trước khi clone."
            self._set_text(self.overview,
                f"STYLE\n{'Chỉ phụ đề · Không áp style kênh' if job.caption_only else next((name for name, style in STYLE_OPTIONS.items() if style == job.style_id), job.style_id)}\n\n"
                f"CHỈ DẪN\n{job.instruction or 'Theo profile đã học.'}\n\n"
                f"DRAFT NGUỒN\n{job.source_draft_path}\n\nCLONE\n{job.output_path}\n\n"
                f"PHỤ ĐỀ CAPCUT TIMELINE\n{job.subtitle_status}\n{caption_description}\n\n"
                f"TÁC VỤ\n{job.job_id}\nCập nhật: {job.updated_at}\n\nĐỐI CHIẾU KẾT QUẢ\n{verification}")
            artifact = "result.json" if job.result_path else "preview.json" if job.plan_path else None
            if job.sentence_subtitles:
                artifact = None
                if job.plan_path:
                    from .sentence_subtitles import sentence_preview_text
                    self._set_text(self.caption_preview, sentence_preview_text(
                        self.jobs.store.read_artifact(job.job_id, "sentence_preview.json"), applied=bool(job.result_path)))
                else:
                    self._set_text(self.caption_preview, "Đã đọc toàn hội thoại; chờ ChatGPT phân câu/cụm nghĩa. Chưa sửa draft.")
            elif job.caption_repair:
                artifact = None
                if job.plan_path:
                    from .caption_repair import preview_text
                    text = preview_text(self.jobs.store.read_artifact(job.job_id, "repair_preview.json"))
                    if job.result_path:
                        text = text.replace("XEM TRƯỚC SỬA TIMING — CHƯA GHI DRAFT", "KẾ HOẠCH TIMING ĐÃ ÁP DỤNG VÀO CLONE")
                    self._set_text(self.caption_preview, text)
                else:
                    self._set_text(self.caption_preview, job.message + "\nChưa có bản xem trước; draft nguồn giữ nguyên.")
            else:
                self._set_text(self.caption_preview, "Tác vụ này không dùng luồng sửa timing CapCut API.")
            if artifact:
                self.preview.show_result(TextSfxAgentResponse.model_validate(self.jobs.store.read_artifact(job.job_id, artifact)))
            else:
                self.preview.clear("Xem bản đối chiếu ở tab Timing phụ đề." if job.caption_repair or job.sentence_subtitles else "ChatGPT đang chuẩn bị quyết định; chưa có kế hoạch để hiển thị.")
            self.open_result.configure(state="normal" if job.apply_started and Path(job.output_path).is_dir() else "disabled")
            self.rendered_revision = job.revision
        events = self.jobs.store.events(job.job_id, self.event_cursor)
        if events:
            at_bottom = self.log_box.yview()[1] >= 0.98
            self.log_box.configure(state="normal")
            for event in events:
                self.log_box.insert("end", f"[{event['at']}] {event['message']}\n\n")
            self.log_box.configure(state="disabled")
            self.event_cursor = events[-1]["id"]
            if at_bottom:
                self.log_box.see("end")

    def _copy_prompt(self):
        prompt = "Dùng $capcut-story-agent dựng draft [tên draft] theo [style kênh]. Đọc toàn bộ câu chuyện, chọn SFX và Text FX đúng ngữ cảnh; tìm tài nguyên CapCut khi cần. Giữ nguyên video, timing và nội dung text. Tự thực hiện qua tool local và báo kết quả kiểm tra clone."
        self.clipboard_clear()
        self.clipboard_append(prompt)
        self.monitor_status.configure(text="Đã chép lệnh mẫu. Dán vào chat và điền draft / style.", text_color=COLORS["success"])

    def _open_configuration(self):
        from .configuration_ui import ConfigurationWindow
        job_id = self.selected_job
        if job_id and self.jobs.store.get(job_id).apply_started:
            job_id = None
        ConfigurationWindow(self, self.jobs, job_id)

    def _review_completed(self):
        from .review_library import REVIEW_QUESTION, ReviewScanRequest
        if not self.selected_job:
            messagebox.showinfo("Đối chiếu", "Chọn tác vụ đã dựng xong trước.", parent=self)
            return
        if not messagebox.askyesno("Anh đã hoàn thiện dự án?", REVIEW_QUESTION, parent=self):
            return
        try:
            result = self.jobs.scan_review(self.selected_job, ReviewScanRequest(completed_by_user=True))
            self.clipboard_clear()
            self.clipboard_append(f"Dùng $capcut-story-agent đánh giá review {result['review_id']}, cập nhật thư viện từ thay đổi có bằng chứng; hỏi tôi các nguyên nhân còn mơ hồ.")
            messagebox.showinfo("Đã đối chiếu", f"{len(result['diff']['changes'])} thay đổi. Đã chép lệnh đánh giá vào clipboard để gửi ChatGPT. Chưa tự suy đoán lý do xóa hiệu ứng.", parent=self)
        except (OSError, ValueError, RuntimeError) as exc:
            messagebox.showerror("Đối chiếu draft", str(exc), parent=self)

    def _open_catalog(self):
        from .material_catalog_ui import MaterialCatalogWindow
        window = getattr(self, "catalog_window", None)
        if window is not None and window.winfo_exists():
            window.lift()
        else:
            self.catalog_window = MaterialCatalogWindow(self)

    def _open_result(self):
        if self.selected_job:
            job = self.jobs.store.get(self.selected_job)
            if job.apply_started and Path(job.output_path).is_dir():
                os.startfile(job.output_path)

    def _open_jewelry(self):
        from ui.jewelry_dashboard import open_dashboard

        window = getattr(self, "_jewelry_window", None)
        if window is not None and window.winfo_exists():
            window.lift()
        else:
            self._jewelry_window = open_dashboard(self, self.agent.settings.artifact_dir / "agent_jobs")

    def _open_manual(self):
        if self._manual_process is not None and self._manual_process.poll() is None:
            messagebox.showinfo("Công cụ local", "Cửa sổ công cụ local đang mở.", parent=self)
            return
        self._manual_process = subprocess.Popen(
            [sys.executable, "-m", "draft_ai_agent.professional_ui", "--manual"],
            cwd=str(Path(__file__).resolve().parent.parent),
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )

    def _close(self):
        jewelry = getattr(self, "_jewelry_window", None)
        if jewelry is not None and jewelry.winfo_exists() and jewelry.jewelry_panel.busy:
            messagebox.showinfo("Tác vụ đang chạy", "Chờ bước dựng sản phẩm trả kết quả trước khi đóng ứng dụng.", parent=self)
            return
        if self._poll_id is not None:
            self.after_cancel(self._poll_id)
        self.destroy()
