from __future__ import annotations

import sqlite3
from pathlib import Path
from tkinter import ttk

import customtkinter as ctk

from . import jewelry_widgets as w

QUEUE_STATES = {
    "queued": "Chờ chạy",
    "running": "Đang chạy",
    "succeeded": "Xong bước",
    "attention": "Cần kiểm tra",
    "cancelled": "Đã bỏ khỏi hàng",
}
ACTION_LABELS = {
    "analyze": "Phân tích audio",
    "build": "Dựng đã chốt",
    "install": "Cài vào CapCut",
}


class QueueWindow(ctk.CTkToplevel):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.queue = app.task_queue
        self.title("Hàng đợi AUTO · không tự xuất")
        self.geometry("960x580")
        self.minsize(760, 440)
        self.configure(fg_color=w.BG)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.summary = w.label(
            self, "Đang đọc hàng đợi…", size=18, bold=True, anchor="w"
        )
        self.summary.grid(row=0, column=0, sticky="ew", padx=22, pady=(22, 8))
        controls = ctk.CTkFrame(self, fg_color="transparent")
        controls.grid(row=1, column=0, sticky="ew", padx=22, pady=12)
        self.resume = w.button(
            controls, "Chạy / tiếp tục", app.run_queue, primary=True, width=155
        )
        self.resume.pack(side="left", padx=(0, 10))
        w.button(controls, "Dừng sau bước hiện tại", self.pause, width=205).pack(
            side="left", padx=(0, 10)
        )
        self.cancel_button = w.button(
            controls, "Bỏ mục đang chờ", self.cancel_selected, width=160
        )
        self.cancel_button.pack(side="left")
        listing = ctk.CTkFrame(self, fg_color=w.SURFACE)
        listing.grid(row=2, column=0, sticky="nsew", padx=22)
        listing.grid_columnconfigure(0, weight=1)
        listing.grid_rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            listing,
            columns=("audio", "action", "state"),
            show="headings",
            selectmode="extended",
            style="JewelryStudio.Treeview",
        )
        for key, title, width in (
            ("audio", "AUDIO", 300),
            ("action", "BƯỚC", 200),
            ("state", "TRẠNG THÁI", 180),
        ):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=100)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(listing, orient="vertical", command=self.tree.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.show_message())
        self.details = w.label(
            self,
            "Chọn một mục để xem kết quả bước.",
            color=w.MUTED,
            anchor="w",
            justify="left",
            wraplength=850,
        )
        self.details.grid(row=3, column=0, sticky="ew", padx=22, pady=12)
        w.note(
            self,
            "Tiến độ được lưu. Lỗi thì dừng nhận việc mới; không tự gọi lại API, chốt lời–hình hay xuất video. Mở lại tool rồi bấm Tiếp tục để chạy các mục đang chờ.",
        ).grid(row=4, column=0, sticky="ew", padx=22, pady=(0, 18))
        self.items = {}
        self.signature = None
        self.timer = None
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.poll()

    def show_message(self):
        selected = [
            self.items[key] for key in self.tree.selection() if key in self.items
        ]
        self.details.configure(
            text=selected[0]["message"]
            if len(selected) == 1
            else f"Đã chọn {len(selected)} mục"
        )
        self.cancel_button.configure(
            state="normal"
            if any(row["state"] == "queued" for row in selected)
            else "disabled"
        )

    def pause(self):
        try:
            self.queue.pause()
            self.details.configure(
                text="Đã yêu cầu dừng. Bước đang chạy được hoàn tất và lưu; mục chờ giữ nguyên."
            )
        except (OSError, ValueError, sqlite3.Error) as error:
            self.app.set_status(str(error), error=True)

    def cancel_selected(self):
        try:
            count = self.queue.cancel(list(self.tree.selection()))
            self.details.configure(
                text=f"Đã bỏ {count} mục đang chờ. Không xóa file hoặc tác vụ gốc."
            )
        except (OSError, ValueError, sqlite3.Error) as error:
            self.app.set_status(str(error), error=True)

    def poll(self):
        try:
            snapshot = self.queue.snapshot()
            counts = {
                state: sum(item["state"] == state for item in snapshot["items"])
                for state in QUEUE_STATES
            }
            self.summary.configure(
                text=(
                    "Đang dừng · " if snapshot["paused"] and counts["running"] else ""
                )
                + f"{counts['queued']} chờ · {counts['running']} đang chạy · {counts['succeeded']} xong bước · {counts['attention']} cần kiểm tra"
            )
            self.resume.configure(
                state="normal"
                if not self.app.busy and (counts["queued"] or counts["running"])
                else "disabled"
            )
            signature = tuple(
                (item["id"], item["state"], item["updated"])
                for item in snapshot["items"]
            )
            if signature != self.signature:
                selected = self.tree.selection()
                self.tree.delete(*self.tree.get_children())
                self.items = {item["id"]: item for item in snapshot["items"]}
                for item in reversed(snapshot["items"]):
                    job = self.app.rows.get(item["job_id"])
                    self.tree.insert(
                        "",
                        "end",
                        iid=item["id"],
                        values=(
                            Path(job.source_path).name if job else item["job_id"][:8],
                            ACTION_LABELS[item["request"]["action"]],
                            QUEUE_STATES[item["state"]],
                        ),
                    )
                self.tree.selection_set([key for key in selected if key in self.items])
                self.signature = signature
                self.show_message()
        except (OSError, ValueError, sqlite3.Error) as error:
            self.details.configure(text=self.app.jobs._safe_error(error))
        self.timer = self.after(1200, self.poll)

    def close(self):
        if self.timer:
            self.after_cancel(self.timer)
        self.destroy()
