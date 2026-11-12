from __future__ import annotations

import json
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from .material_catalog import CatalogMaterial, MaterialReviewRequest, MaterialType, load_import_file


MATERIAL_LABELS = {
    "Tất cả": None, "SFX": MaterialType.sound_effect, "Video effects": MaterialType.video_effect,
    "Chuyển cảnh": MaterialType.transition, "Nhạc": MaterialType.music,
    "Font": MaterialType.font, "Word art (không phải popup)": MaterialType.text_effect,
    "Text template": MaterialType.text_template, "Face effects": MaterialType.face_effect,
    "Filter": MaterialType.filter,
}
REVIEW_LABELS = {"approved": "Ưu tiên", "rejected": "Đã loại", "unreviewed": "Chưa duyệt"}
ROLE_LABELS = {
    "reference": "Tham khảo", "background_reaction_candidate": "Phản ứng / âm nền",
    "music_or_jingle_candidate": "Có thể là nhạc / jingle", "text_popup_candidate": "Có thể ghép popup text",
    "accent_candidate": "Nhấn mạnh", "scene_boundary_candidate": "Nối hai cảnh",
    "visual_overlay_candidate": "Hiệu ứng phủ hình ảnh",
}
CAUTION_LABELS = {
    "metadata_only": "Mới đọc metadata, chưa nghe/xem",
    "desktop_preview_unverified": "Chưa xác minh preview trên Desktop",
    "audio_semantics_unverified": "Chưa nhận diện nội dung âm thanh thực tế",
    "audible_onset_unmeasured": "API chưa cung cấp audible onset",
    "duration_unknown": "Chưa rõ thời lượng", "long_sfx": "SFX dài hơn 5 giây",
    "curated_not_query_ranked": "Danh sách tuyển chọn, không xếp theo prompt tìm kiếm",
    "may_change_original_colors": "Có dấu hiệu làm thay đổi màu gốc",
    "word_art_not_popup_animation": "Trang trí chữ, không phải animation popup",
}


class MaterialCatalogWindow(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.agent = master.agent
        self.records: dict[str, CatalogMaterial] = {}
        self.title("Thư viện tài nguyên CapCut · Metadata")
        self.geometry("1120x740")
        self.minsize(940, 640)
        self.configure(fg_color="#101722")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        ctk.CTkLabel(self, text="Tài nguyên CapCut", font=ctk.CTkFont(size=23, weight="bold")).grid(
            row=0, column=0, padx=22, pady=(20, 4), sticky="w",
        )
        ctk.CTkLabel(
            self, text="Mô tả từ API ≠ đã nghe/xem. Nhập metadata không tải media và không sửa draft.",
            text_color="#F8B84E", anchor="w",
        ).grid(row=1, column=0, padx=22, pady=(0, 12), sticky="ew")
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=2, column=0, padx=22, pady=(0, 12), sticky="ew")
        toolbar.grid_columnconfigure(1, weight=1)
        self.kind = ctk.CTkOptionMenu(toolbar, values=list(MATERIAL_LABELS), width=180, command=lambda _: self.refresh())
        self.kind.grid(row=0, column=0, padx=(0, 8))
        self.query = ctk.CTkEntry(toolbar, placeholder_text="Tìm tên, mô tả hoặc nhãn...")
        self.query.grid(row=0, column=1, padx=(0, 8), sticky="ew")
        self.query.bind("<Return>", lambda _: self.refresh())
        ctk.CTkButton(toolbar, text="Lọc / tải lại", width=110, command=self.refresh).grid(row=0, column=2, padx=(0, 8))
        ctk.CTkButton(toolbar, text="Nhập JSON", width=110, command=self.import_file).grid(row=0, column=3, padx=(0, 8))
        ctk.CTkButton(toolbar, text="Lệnh tìm qua Codex", width=150, command=self.copy_search_prompt).grid(row=0, column=4)
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.grid(row=3, column=0, padx=22, pady=4, sticky="nsew")
        content.grid_columnconfigure(0, weight=1)
        content.grid_columnconfigure(1, weight=1)
        content.grid_rowconfigure(0, weight=1)
        listing = ctk.CTkFrame(content)
        listing.grid(row=0, column=0, padx=(0, 12), sticky="nsew")
        listing.grid_rowconfigure(0, weight=1)
        listing.grid_columnconfigure(0, weight=1)
        style = ttk.Style(self)
        style.configure("CapCutCatalog.Treeview", background="#151E2C", foreground="#F4F7FB", fieldbackground="#151E2C", rowheight=32)
        self.tree = ttk.Treeview(listing, columns=("name", "duration", "review"), show="headings", selectmode="browse", style="CapCutCatalog.Treeview")
        for key, label, width in (("name", "Tài nguyên", 230), ("duration", "Giây", 55), ("review", "Duyệt", 95)):
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, minwidth=45, stretch=key == "name")
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(listing, orient="vertical", command=self.tree.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.show_selected())
        right = ctk.CTkFrame(content)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=1)
        self.details = ctk.CTkTextbox(right, wrap="word")
        self.details.grid(row=0, column=0, padx=12, pady=12, sticky="nsew")
        self.note = ctk.CTkEntry(right, placeholder_text="Ghi chú: ngữ cảnh nên dùng / tránh...")
        self.note.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="ew")
        self.tags = ctk.CTkEntry(right, placeholder_text="Nhãn bổ sung: cute, popup, channel_c...")
        self.tags.grid(row=2, column=0, padx=12, pady=(0, 8), sticky="ew")
        buttons = ctk.CTkFrame(right, fg_color="transparent")
        buttons.grid(row=3, column=0, padx=12, pady=(0, 12), sticky="ew")
        for index, (decision, label) in enumerate(REVIEW_LABELS.items()):
            buttons.grid_columnconfigure(index, weight=1)
            ctk.CTkButton(buttons, text=label, width=100, command=lambda value=decision: self.save_review(value)).grid(
                row=0, column=index, padx=3, sticky="ew",
            )
        self.status = ctk.CTkLabel(self, text="", anchor="w", text_color="#8F9DB0")
        self.status.grid(row=4, column=0, padx=22, pady=(8, 16), sticky="ew")
        self.refresh()

    def refresh(self) -> None:
        try:
            result = self.agent.list_materials(MATERIAL_LABELS[self.kind.get()], self.query.get(), 500)
        except Exception as exc:
            messagebox.showerror("Lỗi danh mục", str(exc), parent=self)
            return
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        self.records = {f"{item.type}:{item.resource_id}": item for item in result.items}
        for key, item in self.records.items():
            duration = f"{item.duration_ms / 1000:g}" if item.duration_ms else "—"
            self.tree.insert("", "end", iid=key, values=(item.title or item.resource_id, duration, REVIEW_LABELS[item.review.decision]))
        if self.records:
            key = selected[0] if selected and selected[0] in self.records else next(iter(self.records))
            self.tree.selection_set(key)
        self.show_selected()
        suffix = " · đang hiển thị 500 mục đầu" if result.truncated else ""
        self.status.configure(text=f"{result.matched}/{result.total} tài nguyên · Chỉ metadata, không tự chèn vào draft{suffix}")

    def show_selected(self) -> None:
        selection = self.tree.selection()
        item = self.records.get(selection[0]) if selection else None
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.note.delete(0, "end")
        self.tags.delete(0, "end")
        if item:
            self.details.insert("end", (
                f"{item.title}\n\nLoại: {item.type}\nID: {item.resource_id}\nURI: {item.stdraft_uri}\n\n"
                f"MÔ TẢ GỐC CAPCUT\n{item.caption or 'API chưa có mô tả chi tiết.'}\n\n"
                f"NHÃN TỪ METADATA\n{', '.join(item.tags) or 'Chưa xác định'}\nVai trò gợi ý: {ROLE_LABELS.get(item.role_hint, item.role_hint)}\n\n"
                "CẦN KIỂM TRA\n" + "\n".join(f"• {CAUTION_LABELS.get(value, value)}" for value in item.cautions) + "\n\n"
                "Ưu tiên/loại là sở thích sử dụng, không phải xác nhận đã nghe/xem. "
                "Chỉ SFX có template local hợp lệ trong ngữ cảnh agent mới được chọn đích danh."
            ))
            self.note.insert(0, item.review.note)
            self.tags.insert(0, ", ".join(item.review.tags))
        self.details.configure(state="disabled")

    def save_review(self, decision: str) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        item = self.records[selection[0]]
        try:
            request = MaterialReviewRequest(decision=decision, note=self.note.get(), tags=[tag.strip() for tag in self.tags.get().split(",") if tag.strip()])
            self.agent.review_material(item.type, item.resource_id, request)
        except Exception as exc:
            messagebox.showerror("Lỗi lưu đánh giá", str(exc), parent=self)
            return
        self.refresh()

    def import_file(self) -> None:
        path = filedialog.askopenfilename(parent=self, title="Nhập kết quả CapCut: type + items", filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            request = load_import_file(Path(path), MATERIAL_LABELS[self.kind.get()])
            result = self.agent.import_materials(request)
        except ValueError:
            messagebox.showerror("JSON chưa hợp lệ", "Cần {type, items} với ID/URI đúng loại. Nếu file chỉ có items, hãy chọn loại tài nguyên trước khi nhập.", parent=self)
            return
        except OSError as exc:
            messagebox.showerror("Lỗi đọc file", str(exc), parent=self)
            return
        self.refresh()
        self.status.configure(text=f"Đã nhập: {result.inserted} mới, {result.updated} cập nhật, {result.unchanged} không đổi. Chưa tải media.")

    def copy_search_prompt(self) -> None:
        kind = MATERIAL_LABELS[self.kind.get()] or MaterialType.sound_effect
        default_query = "SFX pop cute ngắn, không lời nói, không nhạc" if kind == MaterialType.sound_effect else "Hiệu ứng nhẹ, giữ chủ thể rõ"
        query = self.query.get().strip() or default_query
        args = json.dumps({"type": kind.value, "prompt": query, "top_n": 10}, ensure_ascii=False)
        python = self.agent.settings.session_settings_path.parent.parent / ".venv" / "Scripts" / "python.exe"
        prompt = (
            f"Dùng CapCut MCP search_capcut_material với {args}. Chỉ tìm tài nguyên, không sửa draft hoặc tạo media. "
            f"Giữ nguyên items thực tế và lưu JSON dạng {{\"type\":\"{kind.value}\",\"items\":[...]}}. "
            "Không bịa ID, mô tả hoặc đánh dấu đã nghe/xem. "
            f"Nhập kết quả bằng & '{python}' -m draft_ai_agent materials-import '<file JSON tuyệt đối>'. "
            "Không cài lại plugin hoặc yêu cầu API key; nếu cần đăng nhập CapCut, báo tôi."
        )
        self.clipboard_clear()
        self.clipboard_append(prompt)
        self.status.configure(text="Đã sao chép lệnh. Dán vào Codex để tìm qua CapCut MCP; app không tự gọi dịch vụ.")
