from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from . import jewelry_widgets as w


class MaterialPreview(ctk.CTkToplevel):
    def __init__(self, parent, title, frames, durations):
        super().__init__(parent, fg_color=w.BG)
        self.title("Xem chuyển động · CapCut Jewelry")
        self.geometry("440x520")
        self.resizable(False, False)
        self._timer = None
        self._closed = False
        self._playing = True
        self._index = 0
        self._durations = durations
        self._frames = [
            ctk.CTkImage(light_image=frame, dark_image=frame, size=frame.size)
            for frame in frames
        ]
        w.label(self, title, size=17, bold=True, wraplength=390).pack(
            padx=20, pady=(18, 8)
        )
        canvas = ctk.CTkFrame(self, fg_color=w.SIDE, height=290)
        canvas.pack(fill="x", padx=20, pady=8)
        canvas.pack_propagate(False)
        self.image_label = ctk.CTkLabel(canvas, text="", image=self._frames[0])
        self.image_label.pack(expand=True)
        self.play_button = w.button(self, "Tạm dừng", self.toggle, width=130)
        self.play_button.pack(pady=6)
        notice = w.note(
            self,
            "Ảnh động minh họa từ thư viện CapCut; không phải bản render dự án và không xác nhận quyền dùng hiệu ứng.",
        )
        notice.configure(wraplength=390)
        notice.pack(padx=20, pady=8)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.advance()

    def advance(self):
        self._timer = None
        if self._closed or not self._playing:
            return
        self.image_label.configure(image=self._frames[self._index])
        delay = self._durations[self._index]
        self._index = (self._index + 1) % len(self._frames)
        self._timer = self.after(delay, self.advance)

    def toggle(self):
        self._playing = not self._playing
        self.play_button.configure(text="Tạm dừng" if self._playing else "Phát tiếp")
        self.cancel_timer()
        if self._playing:
            self.advance()

    def cancel_timer(self):
        if self._timer is not None:
            try:
                self.after_cancel(self._timer)
            except tk.TclError:
                pass
            self._timer = None

    def destroy(self):
        self._closed = True
        self.cancel_timer()
        super().destroy()
        self._frames.clear()
