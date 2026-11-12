from __future__ import annotations

from collections import Counter
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from core.jewelry.resource_audit import audit_transitions, default_effect_cache

from . import jewelry_widgets as w

PACKAGE_LABELS = {
    "unreadable": "Chưa đọc được cache · kiểm tra quyền truy cập",
    "missing": "Chưa thấy đúng gói trong cache",
    "partial": "Gói còn tải dở",
    "needs_review": "Gói cần kiểm tra thêm",
    "files_checked": "Đã kiểm tra file · chưa thử phát",
}


class ResourceAuditUI:
    def init_resource_audit(self):
        if not hasattr(self, "effect_cache_root"):
            self.effect_cache_root = default_effect_cache()
        self.resource_audit = None

    def render_resource_audit(self, parent):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=8)
        w.button(
            row, "Kiểm tra gói đã chọn", self.check_selected_packages, width=180
        ).pack(side="left", padx=(0, 8))
        w.button(row, "Chọn thư mục cache…", self.choose_effect_cache, width=180).pack(
            side="left"
        )
        w.note(
            parent,
            "Chỉ đọc cache trên máy, không tải gói hoặc gọi API. Có file chưa đồng nghĩa có quyền dùng hay phát đúng hiệu ứng.",
        ).pack(fill="x", padx=18, pady=5)
        self.resource_audit_label = w.note(parent, self.resource_audit_summary())
        self.resource_audit_label.pack(fill="x", padx=18, pady=5)

    def choose_effect_cache(self):
        folder = filedialog.askdirectory(
            title="Chọn thư mục Cache/effect của CapCut", parent=self
        )
        if folder:
            self.effect_cache_root = Path(folder)
            self.resource_audit = None
            self.render()

    def resource_audit_summary(self):
        root = str(self.effect_cache_root) if self.effect_cache_root else "Chưa chọn"
        if not self.resource_audit:
            return f"Cache: {root}\nChưa kiểm tra lựa chọn hiện tại."
        counts = Counter(
            item["package"]["status"] for item in self.resource_audit["items"]
        )
        text = " · ".join(
            f"{PACKAGE_LABELS[key]}: {count}" for key, count in counts.items()
        )
        return (
            f"Cache: {root}\nLần kiểm tra: {self.resource_audit['checked_at']}\n{text}"
        )

    def check_selected_packages(self):
        if self.app.busy:
            return
        if not self.transition_ids or self.effect_cache_root is None:
            self.app.set_status("Chọn chuyển cảnh và thư mục cache trước khi kiểm tra.")
            return
        selected = frozenset(self.transition_ids)
        root = self.effect_cache_root
        generation = self.edit_generation
        store = self.app.store_root

        def finished(result):
            if (
                selected != frozenset(self.transition_ids)
                or root != self.effect_cache_root
                or generation != self.edit_generation
                or store != self.app.store_root
            ):
                self.app.set_status(
                    "Lựa chọn đã đổi; bấm kiểm tra lại cho cấu hình mới."
                )
                return
            self.resource_audit = result
            self.app.set_status(
                "Đã kiểm tra file cục bộ; quyền dùng và preview vẫn chờ xác minh."
            )
            if self.tabs.get() == "Chuyển cảnh":
                self.render()

        self.app.run(
            lambda: audit_transitions(list(selected), root),
            "Đang kiểm tra gói chuyển cảnh · chỉ đọc file trên máy",
            finished,
        )

    def package_label(self, resource_id):
        if not self.resource_audit:
            return ""
        row = next(
            (
                item
                for item in self.resource_audit["items"]
                if item["resource_id"] == resource_id
            ),
            None,
        )
        return PACKAGE_LABELS[row["package"]["status"]] if row else ""

    def invalidate_resource_audit(self):
        self.resource_audit = None
        label = getattr(self, "resource_audit_label", None)
        if label is not None and label.winfo_exists():
            label.configure(text=self.resource_audit_summary())
