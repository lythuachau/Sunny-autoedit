from __future__ import annotations

import json
import os
import re
import threading
import traceback
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Callable

import customtkinter as ctk

from .schemas import (
    ApplyPlanRequest,
    DraftSummary,
    EditPlan,
    PlanRequest,
    StyleId,
    TrainRequest,
)
from .training import StyleTrainer


STYLE_OPTIONS = {
    "Kênh A — Vanitosa": StyleId.channel_a_vanitosa,
    "Kênh A — TISO / Montserrat": StyleId.channel_a_tiso_montserrat,
    "Kênh B — Little Things": StyleId.channel_b_little_things,
    "Kênh C — TISO / Linotte": StyleId.channel_c_tiso_linotte,
}

STYLE_FOLDER_NAMES = {
    StyleId.channel_a_vanitosa: "A_Vanitosa",
    StyleId.channel_a_tiso_montserrat: "A_TISO_Montserrat",
    StyleId.channel_b_little_things: "B_LittleThings",
    StyleId.channel_c_tiso_linotte: "C_TISO_Linotte",
}


class DraftAITester(ctk.CTk):


    def _refresh_model_status(self) -> None:
        status = self.agent.status()
        if status.ready:
            self.model_status.configure(
                text=(
                    f"MODEL READY · {status.trained_drafts} drafts · "
                    f"{status.custom_sfx_assets}+{status.sfx_catalog_assets} SFX"
                ),
                text_color="#22C55E",
            )
        else:
            self.model_status.configure(
                text="MODEL CHƯA TRAINING",
                text_color="#F59E0B",
            )

    def _scan_drafts(self) -> None:
        try:
            drafts = self.agent.store.iter_drafts(self.agent.settings.draft_root)
        except (OSError, ValueError) as exc:
            self._log(f"[LỖI] {exc}")
            return
        self.draft_paths = {
            f"{draft.name} · {datetime.fromtimestamp(draft.stat().st_mtime):%d/%m %H:%M}": str(
                draft
            )
            for draft in sorted(
                drafts, key=lambda item: item.stat().st_mtime, reverse=True
            )
        }
        values = list(self.draft_paths) or ["Chưa tìm thấy draft"]
        self.draft_menu.configure(values=values)
        self.draft_menu.set(values[0])
        if self.draft_paths:
            self._set_entry(self.draft_path_entry, self.draft_paths[values[0]])
        self._log(f"[SCAN] Tìm thấy {len(self.draft_paths)} draft.")

    def _select_scanned_draft(self, label: str) -> None:
        path = self.draft_paths.get(label)
        if path:
            self._set_entry(self.draft_path_entry, path)
            self.current_plan = None
            self._log(f"[DRAFT] Đã chọn: {path}")

    def _browse_draft(self) -> None:
        selected = filedialog.askdirectory(title="Chọn thư mục CapCut draft")
        if selected:
            self._set_entry(self.draft_path_entry, selected)
            self.current_plan = None

    def _analyze(self) -> None:
        path = self._require_draft_path()
        if not path:
            return
        self._run_task(
            "Đang phân tích draft...",
            lambda: self.agent.analyze(path),
            self._show_analysis,
        )


    def _preview_plan(self) -> None:
        path = self._require_draft_path()
        if not path:
            return
        style = self._selected_style()
        instruction = self._instruction()
        self._run_task(
            "Đang tạo EditPlan...",
            lambda: self.agent.plan(
                PlanRequest(
                    draft_path=path,
                    style_id=style,
                    instruction=instruction,
                )
            ),
            self._show_plan,
        )

    def _save_plan(self) -> None:
        if not self.current_plan:
            messagebox.showinfo("Chưa có plan", "Hãy bấm “Xem trước plan” trước.")
            return
        path = filedialog.asksaveasfilename(
            title="Lưu EditPlan",
            defaultextension=".json",
            filetypes=[("JSON", "*.json")],
            initialfile=f"edit_plan_{self.current_plan.style_id.value}.json",
        )
        if not path:
            return
        Path(path).write_text(
            json.dumps(
                self.current_plan.model_dump(mode="json"),
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        self._log(f"[PLAN] Đã lưu: {path}")


    def _apply_selected(self) -> None:
        path = self._require_draft_path()
        if not path:
            return
        style = self._selected_style()
        instruction = self._instruction()
        output = self._selected_output_path(path, style)

        def work():
            plan = self.agent.plan(
                PlanRequest(
                    draft_path=path,
                    style_id=style,
                    instruction=instruction,
                )
            )
            result = self.agent.apply(ApplyPlanRequest(plan=plan, output_path=output))
            return plan, result

        self._run_task(
            "Đang tạo clone và áp dụng style...", work, self._show_application
        )

    def _apply_all_styles(self) -> None:
        path = self._require_draft_path()
        if not path:
            return
        source = Path(path)
        output_value = self.output_entry.get().strip()
        output_root = (
            Path(output_value).expanduser().resolve() if output_value else source.parent
        )
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        instruction = self._instruction()

        def work():
            results = []
            for style in StyleId:
                plan = self.agent.plan(
                    PlanRequest(
                        draft_path=path,
                        style_id=style,
                        instruction=instruction,
                    )
                )
                output = output_root / (
                    f"{source.name}_AI_{STYLE_FOLDER_NAMES[style]}_{stamp}"
                )
                result = self.agent.apply(
                    ApplyPlanRequest(plan=plan, output_path=str(output))
                )
                results.append((plan, result))
            return results

        self._run_task(
            "Đang tạo 4 bản so sánh...",
            work,
            self._show_comparison_results,
        )

    def _retrain(self) -> None:
        if not messagebox.askyesno(
            "Training lại",
            "Quét lại toàn bộ draft và cập nhật model?",
        ):
            return
        self._run_task(
            "Đang trích xuất dữ liệu và training...",
            lambda: self.agent.train(TrainRequest()),
            self._show_training_result,
        )

    def _show_analysis(self, summary: DraftSummary) -> None:
        self.metric_labels["texts"].configure(
            text=str(summary.segment_counts.get("text", 0))
        )
        self.metric_labels["animations"].configure(
            text=str(summary.text_animation_count)
        )
        self.metric_labels["sfx"].configure(text=str(summary.sfx_count))
        self.metric_labels["style"].configure(
            text=summary.detected_style.public_channel
            if summary.detected_style
            else "Chưa rõ"
        )
        self._log(
            "\n".join(
                [
                    "[PHÂN TÍCH]",
                    f"Đường dẫn: {summary.draft_path}",
                    f"Thời lượng: {summary.duration_us / 1_000_000:.2f}s",
                    f"Track: {summary.track_counts}",
                    f"Segment: {summary.segment_counts}",
                    f"Font: {summary.font_counts}",
                    f"Nhạc nhận diện: {summary.music or ['không có']}",
                    f"Style: {summary.detected_style.style_id.value if summary.detected_style else 'chưa xác định'}",
                ]
            )
        )

    def _show_plan(self, plan: EditPlan) -> None:
        self.current_plan = plan
        self._update_plan_metrics(plan)
        self._log(
            "\n".join(
                [
                    "[EDIT PLAN]",
                    f"Style: {plan.style_id.value}",
                    f"Text style: {len(plan.text_styles)}",
                    f"Text animation: {len(plan.text_animations)}",
                    f"SFX: {len(plan.sfx)}",
                    f"Color/filter: {sum(len(action.template_keys) for action in plan.colors)}",
                    f"Music: {'có' if plan.music else 'không thay đổi'}",
                    f"Audio effects: {len(plan.audio_effects)}",
                    f"Cảnh báo: {plan.warnings or ['không có']}",
                ]
            )
        )

    def _show_application(self, value) -> None:
        plan, result = value
        self.current_plan = plan
        self.last_output_path = result.output_draft_path
        self.open_output_button.configure(state="normal")
        self._update_plan_metrics(plan)
        self._log(
            "\n".join(
                [
                    "[HOÀN TẤT]",
                    f"Clone: {result.output_draft_path}",
                    f"Đã áp dụng: {result.applied}",
                    f"Cảnh báo: {result.warnings or ['không có']}",
                ]
            )
        )
        messagebox.showinfo(
            "Hoàn tất",
            f"Đã tạo draft clone:\n{result.output_draft_path}",
        )

    def _show_text_sfx(self, result) -> None:
        self.current_plan = result.plan
        self._update_plan_metrics(result.plan)
        if result.application:
            self.last_output_path = result.application.output_draft_path
            self.open_output_button.configure(state="normal")
        sentence_starts = sum(
            item.starts_new_sentence for item in result.context_decisions
        )
        funny_count = sum(item.is_funny for item in result.context_decisions)
        repetition_count = sum(
            item.deliberate_repetition for item in result.context_decisions
        )
        fallback_count = sum(
            item.reason.startswith("fallback_") for item in result.context_decisions
        )
        sfx_starts = [decision.sfx_start_us for decision in result.decisions]
        highlight_count = sum(
            bool(item.highlights) for item in result.plan.text_rewrites
        )
        animated_segments = {
            str(action.segment_id) for action in result.plan.text_animations
        }
        paired_segments = {
            str(action.text_segment_id)
            for action in result.plan.sfx
            if action.text_segment_id
        }
        for action in result.plan.sfx:
            if action.text_segment_id:
                continue
            match = re.match(
                r"^(?:text_context|text_start):([^:]+)",
                action.reason,
            )
            if match:
                paired_segments.add(match.group(1))
        unpaired_segments = animated_segments - paired_segments
        execution_engine = getattr(self, "_last_execution_engine", "Luật local")
        lines = [
            "[SFX THEO NGỮ CẢNH TEXT]",
            f"Engine: {execution_engine}",
            f"Style: {result.plan.style_id.value}",
            f"Số SFX được chọn: {len(result.decisions)}",
            (
                "Phạm vi SFX: "
                f"{min(sfx_starts) / 1_000_000:.3f}s → "
                f"{max(sfx_starts) / 1_000_000:.3f}s"
                if sfx_starts
                else "Phạm vi SFX: không có"
            ),
            f"Câu mới: {sentence_starts}",
            f"Đoạn vui: {funny_count}",
            f"Cụm lặp mạnh: {repetition_count}",
            f"Segment fallback an toàn: {fallback_count}",
            f"Text áp dụng font/style: {len(result.plan.text_styles)}",
            f"Text FX/SFX ghép cặp: "
            f"{len(animated_segments - unpaired_segments)}/{len(animated_segments)}",
            f"Text FX không có SFX: {len(unpaired_segments)}",
            f"Text được tô vàng: {highlight_count}",
            "Video: giữ nguyên hình ảnh/màu/filter; nhạc theo profile, audio effect nguồn giữ nguyên",
        ]
        for decision in result.decisions[:40]:
            lines.append(
                f"{decision.text_start_us / 1_000_000:8.3f}s · "
                f"{decision.category:14} · {decision.confidence:.3f} · "
                f"SFX {decision.sfx_index + 1}/{decision.sfx_count} · "
                f"{decision.text[:55]} · "
                f"Text FX: {decision.animation_key or 'không có'}"
            )
            lines.append(f"           AI: {decision.reason}")
        if len(result.decisions) > 40:
            lines.append(f"... và {len(result.decisions) - 40} quyết định khác")
        if result.application:
            lines.append(f"Clone: {result.application.output_draft_path}")
            lines.append(f"Đã áp dụng: {result.application.applied}")
        if result.plan.warnings:
            lines.append(f"Cảnh báo: {result.plan.warnings}")
        self._log("\n".join(lines))


    def _show_comparison_results(self, results) -> None:
        if not results:
            return
        self.last_output_path = str(Path(results[0][1].output_draft_path).parent)
        self.open_output_button.configure(state="normal")
        lines = ["[ĐÃ TẠO 4 BẢN SO SÁNH]"]
        for plan, result in results:
            lines.append(f"{plan.style_id.value}: {result.output_draft_path}")
            if result.warnings:
                lines.append(f"  Cảnh báo: {result.warnings}")
        self._log("\n".join(lines))
        messagebox.showinfo("Hoàn tất", "Đã tạo đủ 4 bản so sánh.")

    def _show_training_result(self, result) -> None:
        self._refresh_model_status()
        self._log(
            "\n".join(
                [
                    "[TRAINING HOÀN TẤT]",
                    f"Model: {result.model_path}",
                    f"Số draft: {result.trained_drafts}",
                    f"SFX người dùng: {result.custom_sfx_assets}",
                    f"SFX CapCut local: {result.sfx_catalog_assets}",
                    f"Phân bố: {result.style_counts}",
                    f"Cảnh báo: {result.warnings or ['không có']}",
                ]
            )
        )

    def _update_plan_metrics(self, plan: EditPlan) -> None:
        self.metric_labels["texts"].configure(text=str(len(plan.sfx)))
        self.metric_labels["animations"].configure(text=str(len(plan.text_animations)))
        self.metric_labels["sfx"].configure(text=str(len(plan.sfx)))
        self.metric_labels["style"].configure(
            text=plan.style_id.value.replace("channel_", "").upper()
        )

    def _run_task(
        self,
        label: str,
        work: Callable,
        on_success: Callable,
    ) -> None:
        self._set_busy(True, label)

        def worker() -> None:
            try:
                result = work()
            except Exception as exc:
                error_traceback = traceback.format_exc()
                self.after(
                    0,
                    lambda error=exc, detail=error_traceback: self._task_failed(
                        error,
                        detail,
                    ),
                )
                return
            self.after(0, lambda: self._task_succeeded(result, on_success))

        threading.Thread(target=worker, daemon=True).start()

    def _queue_ai_progress(self, message: str) -> None:
        self.after(
            0,
            lambda value=message: self._show_ai_progress(value),
        )

    def _show_ai_progress(self, message: str) -> None:
        self.progress_label.configure(text=message)
        self._log(f"[TIẾN ĐỘ AI] {message}")

    def _task_succeeded(self, result, callback: Callable) -> None:
        self._set_busy(False, "Hoàn tất")
        callback(result)

    def _task_failed(self, exc: Exception, error_traceback: str = "") -> None:
        self._set_busy(False, "Có lỗi")
        detail = str(exc).strip() or type(exc).__name__
        self._log(
            "\n".join(
                [
                    f"[LỖI] {type(exc).__name__}: {detail}",
                    error_traceback.strip(),
                ]
            )
        )
        messagebox.showerror("Lỗi tác vụ", detail)

    def _set_busy(self, busy: bool, label: str) -> None:
        self.progress_label.configure(text=label)
        state = "disabled" if busy else "normal"
        for button in self.action_buttons:
            button.configure(state=state)
        self.scan_button.configure(state=state)
        self.browse_button.configure(state=state)
        if busy:
            self.progress.grid()
            self.progress.start()
        else:
            self.progress.stop()
            self.progress.grid_remove()

    def _selected_style(self) -> StyleId:
        return STYLE_OPTIONS[self.style_menu.get()]

    def _instruction(self) -> str:
        return self.instruction_entry.get().strip()


    def _selected_output_path(
        self,
        source_path: str,
        style: StyleId,
        suffix: str = "",
    ) -> str | None:
        output_value = self.output_entry.get().strip()
        if not output_value:
            return None
        requested = Path(output_value).expanduser().resolve()
        if not requested.exists() or not requested.is_dir():
            return str(requested)
        suffix_value = f"_{suffix}" if suffix else ""
        return str(
            requested
            / (
                f"{Path(source_path).name}_AI_{STYLE_FOLDER_NAMES[style]}"
                f"{suffix_value}_{datetime.now():%Y%m%d_%H%M%S}"
            )
        )

    def _require_draft_path(self) -> str | None:
        value = self.draft_path_entry.get().strip()
        if not value:
            messagebox.showwarning("Thiếu draft", "Hãy chọn thư mục draft.")
            return None
        try:
            self.agent.store.resolve_content_path(value)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Draft không hợp lệ", str(exc))
            return None
        return value

    def _open_output(self) -> None:
        if not self.last_output_path:
            return
        path = Path(self.last_output_path)
        if path.exists():
            os.startfile(path)

    def _log(self, text: str) -> None:
        safe_text = self._redact_log_text(text)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            self.runtime_log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.runtime_log_path.open(
                "a", encoding="utf-8", newline="\n"
            ) as handle:
                handle.write(f"[{timestamp}] {safe_text}\n\n")
        except OSError:
            pass
        self.log_box.insert("end", f"[{timestamp}] {safe_text}\n\n")
        self.log_box.see("end")

    def _redact_log_text(self, text: str) -> str:
        value = str(text)
        value = re.sub(
            r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,;\"']+",
            r"\1[API_KEY_REDACTED]",
            value,
        )
        value = re.sub(
            r"(?i)(api[_ -]?key[\"']?\s*[:=]\s*[\"']?)[^\"'\s,;}]+",
            r"\1[API_KEY_REDACTED]",
            value,
        )
        return re.sub(
            r"(?i)(?:sk-[a-z0-9_+\-/=]{8,}|fe_[a-z0-9_+\-/=]{8,})",
            "[API_KEY_REDACTED]",
            value,
        )

    @staticmethod
    def _set_entry(entry: ctk.CTkEntry, value: str) -> None:
        entry.delete(0, "end")
        entry.insert(0, value)


def run() -> None:
    from .professional_ui import run as run_professional

    run_professional()


if __name__ == "__main__":
    run()
