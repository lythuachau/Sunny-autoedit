from __future__ import annotations

from collections import defaultdict
from tkinter import ttk

import customtkinter as ctk

from .schemas import TextSfxAgentResponse


class PlanPreview(ctk.CTkFrame):
    def __init__(self, master, colors):
        super().__init__(master, fg_color="transparent")
        self.rows: dict[str, dict] = {}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.summary = ctk.CTkLabel(self, text="", anchor="w", justify="left", wraplength=600, height=20,
                                   text_color=colors["text_muted"], font=ctk.CTkFont(size=12))
        self.summary.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 8))
        table = ctk.CTkFrame(self, fg_color="transparent")
        table.grid(row=1, column=0, sticky="nsew", padx=4)
        table.grid_columnconfigure(0, weight=1)
        table.grid_rowconfigure(0, weight=1)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Plan.Treeview", background=colors["background"], fieldbackground=colors["background"],
                        foreground=colors["text"], borderwidth=0, rowheight=30, font=("Segoe UI", 10))
        style.configure("Plan.Treeview.Heading", background=colors["surface_alt"], foreground=colors["text_muted"],
                        font=("Segoe UI", 10, "bold"), relief="flat")
        style.map("Plan.Treeview", background=[("selected", colors["primary_soft"])], foreground=[("selected", "white")])
        self.tree = ttk.Treeview(table, columns=("order", "text", "sfx", "fx", "highlight"),
                                show="headings", style="Plan.Treeview", selectmode="browse", height=5)
        for key, title, width, stretch in (("order", "#", 38, False), ("text", "Nội dung text", 220, True),
                                          ("sfx", "SFX", 90, False), ("fx", "Text FX", 65, False),
                                          ("highlight", "Cụm tô vàng", 145, True)):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=width if not stretch else 100, stretch=stretch)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ctk.CTkScrollbar(table, command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.bind("<<TreeviewSelect>>", self._show_selected)
        self.detail = ctk.CTkTextbox(self, height=80, wrap="word", fg_color=colors["background"],
                                     text_color=colors["text_muted"], font=ctk.CTkFont(size=12))
        self.detail.grid(row=2, column=0, sticky="ew", padx=4, pady=(8, 4))
        self.clear()

    def clear(self, message="Chưa có kế hoạch. Bấm “Xem trước kế hoạch” để kiểm tra các chỉnh sửa.") -> None:
        self.rows.clear()
        self.tree.delete(*self.tree.get_children())
        self.summary.configure(text=message)
        self._set_detail("Bảng này là kế hoạch dữ liệu, không phải bản phát video. Chọn một dòng để xem lý do, SFX và Text FX sẽ áp dụng.")

    def show_result(self, result: TextSfxAgentResponse) -> None:
        self.clear()
        plan = result.plan
        rewrites = {item.segment_id: item for item in plan.text_rewrites}
        contexts = {item.text_segment_id: item for item in result.context_decisions}
        sounds = defaultdict(list)
        effects = defaultdict(list)
        for item in result.decisions:
            sounds[item.text_segment_id].append(item)
        for item in plan.text_animations:
            effects[item.segment_id].append(item)
        ids = list(dict.fromkeys([*contexts, *rewrites, *(item.segment_id for item in plan.text_styles), *sounds]))
        for index, segment_id in enumerate(ids, 1):
            context = contexts.get(segment_id)
            rewrite = rewrites.get(segment_id)
            sfx = sounds[segment_id]
            fx = effects[segment_id]
            text = rewrite.text if rewrite else context.text if context else sfx[0].text if sfx else segment_id
            highlights = [text[item.start:item.end] for item in rewrite.highlights] if rewrite else []
            categories = ", ".join(item.category for item in sfx)
            detail = [f"Đoạn {index} · {segment_id}", f"Text: {text}",
                      f"Đầu câu mới: {'Có' if context.starts_new_sentence else 'Không'}" if context else "",
                      f"Tô vàng: {' | '.join(highlights) or 'Không'}",
                      f"Lý do: {context.reason}" if context else ""]
            for sound in sfx:
                detail.append(f"SFX {sound.category}: {sound.template_key} · text {sound.text_start_us / 1e6:.3f}s"
                              f" · audio {sound.sfx_start_us / 1e6:.3f}s\n{sound.reason}")
            for effect in fx:
                detail.append(f"Text FX: {effect.animation_key} · {effect.phase} · {effect.duration_us / 1e6:.3f}s")
            row_id = str(index)
            self.rows[row_id] = {"segment_id": segment_id, "detail": "\n".join(line for line in detail if line)}
            self.tree.insert("", "end", iid=row_id, values=(index, text, categories or "—", len(fx) or "—", " | ".join(highlights) or "—"))
        warnings = list(plan.warnings)
        if result.application:
            warnings = list(dict.fromkeys([*warnings, *result.application.warnings]))
        music = "có nhạc theo style" if plan.music else "không thêm nhạc"
        summary = f"{len(ids)} đoạn · {len(plan.sfx)} SFX · {len(plan.text_animations)} Text FX · {music}."
        if warnings:
            summary += f"\n{len(warnings)} cảnh báo — xem chi tiết trong Nhật ký."
        self.summary.configure(text=summary)
        if ids:
            self.tree.selection_set("1")
            self._show_selected()

    def _show_selected(self, _event=None) -> None:
        selected = self.tree.selection()
        if selected and selected[0] in self.rows:
            self._set_detail(self.rows[selected[0]]["detail"])

    def _set_detail(self, text: str) -> None:
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")
