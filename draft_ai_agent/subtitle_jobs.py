from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from .style_configuration import ClipConfiguration
from .subtitle_models import CaptionImportRequest, CaptionStageRequest, SubtitlePlan, SubtitleSettings
from .subtitle_pipeline import ROUTE, CaptionOverlayStore, append_subtitles, build_desktop_subtitle_plan, make_caption_request
from .utils import json_fingerprint


class CaptionJobs:
    def __init__(self, jobs):
        self.jobs, self.store, self.agent = jobs, jobs.store, jobs.agent

    def request(self, job):
        _, content = self.agent.store.load(job.source_draft_path)
        settings = ClipConfiguration.model_validate(job.configuration).subtitles if "subtitles" in job.configuration else SubtitleSettings(mode="off")
        key = "desktop-caption-" + job.job_id
        return make_caption_request(content, settings, job.confirmed_configuration, key)

    def current_request(self, job):
        request = self.store.read_artifact(job.job_id, "caption_request.json")
        if json_fingerprint(request) != job.caption_request_fingerprint:
            raise ValueError("Caption request đã thay đổi bên ngoài tác vụ")
        if request.get("route") != ROUTE:
            raise ValueError("Tác vụ phụ đề dùng luồng API nguồn cũ đã dừng; giữ artifact cũ và tạo tác vụ Desktop timeline mới")
        if request["status"] == "awaiting_user_captions":
            if request["configuration_fingerprint"] != job.confirmed_configuration:
                raise ValueError("Cấu hình đã đổi trong khi chờ anh tạo phụ đề")
            baseline = self.store.read_artifact(job.job_id, "caption_stage_baseline.json")
            if json_fingerprint(baseline) != request["source_fingerprint"]:
                raise ValueError("Mốc trước khi anh tạo phụ đề đã thay đổi")
            return request
        current = self.request(job)
        if (current["source_fingerprint"] != request["source_fingerprint"]
                or current["configuration_fingerprint"] != request["configuration_fingerprint"]):
            raise ValueError("Draft nguồn/cấu hình đã đổi; giữ kết quả CapCut để kiểm tra, không tự nhận dạng lại")
        return request

    def prepare(self, job) -> bool:
        request = self.current_request(job) if job.caption_request_fingerprint else self.request(job)
        if request["status"] in {"off", "existing"}:
            if job.subtitle_plan_fingerprint:
                raise ValueError("Draft đã có phụ đề hoặc cấu hình đổi sau nhận dạng")
            return False
        if job.subtitle_plan_fingerprint:
            return False
        if not job.caption_request_fingerprint:
            if request["status"] == "awaiting_user_captions":
                _, baseline = self.agent.store.load(job.source_draft_path)
                if json_fingerprint(baseline) != request["source_fingerprint"]:
                    raise ValueError("Draft đang thay đổi; lưu draft rồi kiểm tra lại")
                self.store.write_artifact(job.job_id, "caption_stage_baseline.json", baseline)
            self.store.write_artifact(job.job_id, "caption_request.json", request)
        messages = {"needs_text_review": "Phân biệt tiêu đề/trang trí với phụ đề; không tự nhận dạng lại text có sẵn",
                    "awaiting_user_captions": "Draft chưa có phụ đề. Anh tạo phụ đề tiếng Việt trong CapCut, lưu draft rồi báo em đã xong nhé; em sẽ đọc lại để chia cụm/ngắt dòng. Tool đang chờ anh, không chạy nhận dạng.",
                    "needs_desktop_stage": "Chưa có phụ đề: tạo bản làm việc để dùng Phụ đề tự động trong CapCut Desktop",
                    "awaiting_desktop_captions": "Chờ CapCut Desktop tạo phụ đề trên timeline đã cắt; tool chưa nhận dạng",
                    "stage_preparing": "Bản làm việc chưa hoàn tất; kiểm tra artifact/path đã lưu trước khi tiếp tục"}
        self.store.transition(job.job_id, {"preparing"}, "awaiting_captions", messages.get(request["status"], "Kiểm tra bước phụ đề CapCut Desktop"),
                              subtitle_status=request["status"], caption_request_fingerprint=json_fingerprint(request))
        return True

    def bind(self, job_id: str, incoming):
        raise ValueError("Đã bỏ upload/bind VID của audio nguồn; dùng job-caption-stage rồi tạo phụ đề trong CapCut Desktop")

    def stage(self, job_id: str, incoming: CaptionStageRequest):
        job = self.store.get(job_id)
        self.jobs._require_configuration(job)
        request = self.current_request(job)
        if job.revision != incoming.expected_revision:
            raise ValueError("Tác vụ đã thay đổi; tải lại trước khi tạo bản làm việc")
        if request["status"] == "awaiting_user_captions":
            raise ValueError("Luồng mới chờ anh tạo phụ đề trên draft đã cung cấp rồi báo xong; không tự tạo bản Desktop hoặc điều khiển CapCut")
        if request["status"] == "awaiting_desktop_captions":
            return job
        if request["status"] != "needs_desktop_stage":
            raise ValueError("Bước phụ đề chưa sẵn sàng tạo bản làm việc; không tạo bản khác khi có lỗi")
        working = Path(job.source_draft_path).with_name(Path(job.source_draft_path).name + "_CAPCUT_CAPTIONS_" + job.job_id[:8])
        if working.resolve() == Path(job.output_path).resolve():
            raise ValueError("Bản làm việc phụ đề phải khác đường dẫn clone kết quả")
        if working.exists():
            raise ValueError("Bản làm việc đã tồn tại; kiểm tra để phục hồi, không ghi đè")
        job = self.store.transition(job_id, {"awaiting_captions"}, "caption_processing", "Tạo bản làm việc giữ nguyên timeline cho CapCut", expected_revision=job.revision)
        request.update(status="stage_preparing", working_draft_path=str(working))
        self.store.write_artifact(job_id, "caption_request.json", request)
        job = self.store.transition(job_id, {"caption_processing"}, "caption_processing", "Đã lưu đường dẫn trước khi tạo bản làm việc",
                                    caption_request_fingerprint=json_fingerprint(request), caption_workspace_path=str(working))
        try:
            self.agent.store.clone(job.source_draft_path, working, "", exclude_locks=True)
            _, baseline = self.agent.store.load(working)
            if self.request(job)["source_fingerprint"] != request["source_fingerprint"]:
                raise ValueError("Draft nguồn đổi khi đang sao chép; giữ bản làm việc và dừng")
            self.store.write_artifact(job_id, "caption_stage_baseline.json", baseline)
            request.update(status="awaiting_desktop_captions", stage_baseline_fingerprint=json_fingerprint(baseline))
            self.store.write_artifact(job_id, "caption_request.json", request)
            return self.store.transition(job_id, {"caption_processing"}, "awaiting_captions",
                                         "Mở đúng bản CAPCUT_CAPTIONS, dùng Phụ đề tự động tiếng Việt, lưu rồi đóng; không gửi audio nguồn/Whisper",
                                         caption_request_fingerprint=json_fingerprint(request), subtitle_status="awaiting_desktop_captions")
        except Exception as exc:
            self.store.transition(job_id, {"caption_processing"}, "failed", f"{type(exc).__name__}: {exc}; giữ bản làm việc, không tự tạo lại",
                                  caption_request_fingerprint=json_fingerprint(request), subtitle_status="desktop_stage_failed")
            raise

    def import_result(self, job_id: str, incoming: CaptionImportRequest):
        job = self.store.get(job_id)
        self.jobs._require_configuration(job)
        request = self.current_request(job)
        if request["status"] != "awaiting_desktop_captions" or request.get("working_draft_path") != job.caption_workspace_path:
            raise ValueError("Cần bản làm việc đã đăng ký; không nhận text từ API, Whisper hoặc file audio nguồn")
        baseline = self.store.read_artifact(job_id, "caption_stage_baseline.json")
        if json_fingerprint(baseline) != request["stage_baseline_fingerprint"]:
            raise ValueError("Mốc trước CapCut bị thay đổi")
        locked = self.store.transition(job_id, {"awaiting_captions", "created", "awaiting_agent", "ready", "failed"}, "caption_processing",
                                      "Đọc phụ đề CapCut đã lưu và kiểm tra timeline", expected_revision=incoming.expected_revision,
                                      subtitle_plan_fingerprint="", context_path="", plan_path="", plan_fingerprint="")
        try:
            _, content = self.agent.store.load(job.caption_workspace_path)
            snapshot = self.jobs.reviews.capture(job_id, job.caption_workspace_path, "capcut_captions", {"confirmed_in_capcut": True})
            if snapshot["content_hash"] != json_fingerprint(content):
                raise ValueError("CapCut còn đang ghi; lưu/đóng bản làm việc rồi nhập lại")
            self.store.write_artifact(job_id, "caption_raw.json", {"route": ROUTE, "snapshot_id": snapshot["snapshot_id"],
                                      "content_hash": snapshot["content_hash"], "semantic_phrases": incoming.semantic_phrases})
            self.current_request(job)
            settings = ClipConfiguration.model_validate(job.configuration).subtitles
            plan = build_desktop_subtitle_plan(request, baseline, content, settings, incoming.semantic_phrases)
            self.store.write_artifact(job_id, "caption_plan.json", plan)
            return self.store.transition(job_id, {"caption_processing"}, "created", f"Đã đọc/chia {len(plan.cues)} phụ đề từ CapCut; chưa ghi clone kết quả",
                                         expected_revision=locked.revision, subtitle_plan_fingerprint=json_fingerprint(plan.model_dump(mode="json")),
                                         caption_snapshot_id=snapshot["snapshot_id"], subtitle_status="ready")
        except Exception as exc:
            self.store.transition(job_id, {"caption_processing"}, "awaiting_captions",
                                  f"{type(exc).__name__}: {exc}; giữ phụ đề CapCut, không dùng nhận dạng thay thế", subtitle_status="awaiting_desktop_captions")
            raise

    def plan(self, job) -> SubtitlePlan | None:
        if not job.subtitle_plan_fingerprint:
            return None
        request = self.current_request(job)
        plan = SubtitlePlan.model_validate(self.store.read_artifact(job.job_id, "caption_plan.json"))
        snapshot = self.jobs.reviews.load(job.caption_snapshot_id) if job.caption_snapshot_id else {}
        if (json_fingerprint(plan.model_dump(mode="json")) != job.subtitle_plan_fingerprint
                or plan.source_fingerprint != request["source_fingerprint"] or plan.configuration_fingerprint != job.confirmed_configuration
                or plan.provenance != ROUTE or plan.recognition_fingerprint != snapshot.get("content_hash")
                or snapshot.get("job_id") != job.job_id or snapshot.get("phase") != "capcut_captions"):
            raise ValueError("Kế hoạch phụ đề không khớp bản CapCut/tác vụ đã kiểm tra")
        return plan

    def planning_agent(self, job):
        plan = self.plan(job)
        if plan is None:
            if self.request(job)["status"] not in {"existing", "off"}:
                raise ValueError("Đang chờ phụ đề do CapCut Desktop tạo; không tự trích lời từ media")
            return self.agent
        from .service import DraftAIAgent
        _, content = self.agent.store.load(job.source_draft_path)
        virtual = deepcopy(content)
        append_subtitles(virtual, plan, ClipConfiguration.model_validate(job.configuration).subtitles)
        return DraftAIAgent(self.agent.settings, CaptionOverlayStore(job.source_draft_path, virtual))
