from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from .sentence_models import SentenceApplyRequest, SentenceCreateRequest, SentenceDecisionRequest
from .sentence_subtitles import apply_sentence_preview, build_sentence_preview, sentence_context
from .subtitle_models import SubtitleSettings
from .utils import json_fingerprint


class SentenceSubtitleJobs:
    def __init__(self, jobs):
        self.jobs, self.store, self.agent = jobs, jobs.store, jobs.agent

    def create(self, request: SentenceCreateRequest):
        job = self.jobs.create_caption_job(request.draft, request.output_path)
        try:
            _, content = self.agent.store.load(job.source_draft_path)
            context = sentence_context(content, request.settings)
            baseline = self.jobs.reviews.capture(job.job_id, job.source_draft_path, "sentence_source")
            if baseline["content_hash"] != context["source_fingerprint"]:
                raise ValueError("Draft đang thay đổi; đọc lại bản đã lưu trước khi phân tích câu")
            path = self.store.write_artifact(job.job_id, "sentence_context.json", context)
            config = deepcopy(job.configuration)
            config["subtitles"] = request.settings.model_dump(mode="json")
            output = request.output_path or str(Path(job.source_draft_path).with_name(Path(job.source_draft_path).name + "_SENTENCE_" + job.job_id[:8]))
            return self.store.transition(job.job_id, {"created"}, "awaiting_agent", "Đã đọc toàn hội thoại; ChatGPT phân câu/cụm nghĩa, chưa sửa draft",
                                         expected_revision=job.revision, sentence_subtitles=True, source_snapshot_id=baseline["snapshot_id"],
                                         context_path=path, output_path=str(Path(output).resolve()), configuration=config,
                                         confirmed_configuration=json_fingerprint(config), subtitle_status="sentence_context",
                                         instruction="Phụ đề theo câu/cụm nghĩa; giữ mốc ngoài, không tự lấp khoảng lặng; duyệt preview trước clone.")
        except Exception as exc:
            self.jobs._failed(job.job_id, "created", exc)
            raise

    def source(self, job):
        if not job.sentence_subtitles or json_fingerprint(job.configuration) != job.confirmed_configuration:
            raise ValueError("Không phải tác vụ phụ đề theo câu hoặc cấu hình đã thay đổi")
        baseline = self.jobs.reviews.load(job.source_snapshot_id)
        _, content = self.agent.store.load(job.source_draft_path)
        if baseline["job_id"] != job.job_id or baseline["content_hash"] != json_fingerprint(content):
            raise ValueError("Draft nguồn đã thay đổi; lập lượt phân tích mới, không sửa hash bản cũ")
        context = self.store.read_artifact(job.job_id, "sentence_context.json")
        settings = SubtitleSettings.model_validate(job.configuration["subtitles"])
        if sentence_context(content, settings) != context:
            raise ValueError("Ngữ cảnh/mốc timing đã thay đổi; lập lượt phân tích mới")
        return content, settings

    def preview(self, job_id: str, request: SentenceDecisionRequest):
        job = self.store.get(job_id)
        content, settings = self.source(job)
        preview = build_sentence_preview(content, settings, request)
        apply_sentence_preview(content, preview)
        job = self.store.transition(job_id, {"awaiting_agent", "ready", "failed"}, "planning", "Kiểm tra câu, token, khoảng trống và style; chưa ghi draft",
                                    expected_revision=request.expected_revision)
        try:
            self.source(job)
            self.store.write_artifact(job_id, "sentence_decisions.json", request)
            path = self.store.write_artifact(job_id, "sentence_preview.json", preview)
            summary = preview["summary"]
            return self.store.transition(job_id, {"planning"}, "ready",
                                         f"Xem trước: {summary['proposed']} câu đề xuất, {summary['needs_review']} câu cần kiểm tra; chờ duyệt clone",
                                         plan_path=path, plan_fingerprint=json_fingerprint(preview), subtitle_status="sentence_preview")
        except Exception as exc:
            self.jobs._failed(job_id, "planning", exc)
            raise

    def apply(self, job_id: str, request: SentenceApplyRequest):
        job = self.store.get(job_id)
        if job.sentence_subtitles and job.state in {"completed", "needs_review"}:
            if request.preview_fingerprint != job.plan_fingerprint:
                raise ValueError("Fingerprint khác lần đã áp; không tạo clone lặp")
            return job
        content, settings = self.source(job)
        decision = SentenceDecisionRequest.model_validate(self.store.read_artifact(job_id, "sentence_decisions.json"))
        preview = build_sentence_preview(content, settings, decision)
        fingerprint = json_fingerprint(preview)
        if fingerprint != request.preview_fingerprint or fingerprint != job.plan_fingerprint or preview != self.store.read_artifact(job_id, "sentence_preview.json"):
            raise ValueError("Bản xem trước đã đổi; cần duyệt đúng fingerprint mới")
        if not preview["summary"]["proposed"]:
            raise ValueError("Chưa có câu đủ căn cứ để ghi; xem các mục cần kiểm tra")
        output, source = Path(job.output_path).resolve(), Path(job.source_draft_path).resolve()
        if output.exists() or output == source or source in output.parents or output in source.parents:
            raise ValueError("Clone phải là thư mục mới nằm ngoài draft nguồn")
        after, checks = apply_sentence_preview(content, preview)
        project = self.agent.store.read_json(source / "Timelines/project.json")
        if project.get("main_timeline_id") != content.get("id") or len(project.get("timelines", [])) != 1:
            raise ValueError("Adapter câu hiện hỗ trợ một timeline chính; giữ nguồn để kiểm tra")
        job = self.store.transition(job_id, {"ready"}, "applying", "Đã duyệt preview; tạo clone phụ đề theo câu",
                                    expected_revision=request.expected_revision, apply_started=True)
        try:
            self.source(job)
            clone = self.agent.store.clone(source, output, "_SENTENCE", exclude_locks=True)
            _, clone_before = self.agent.store.load(clone)
            paths = {str(source), source.as_posix()}
            expected, _ = self.agent.store._rewrite_value(deepcopy(content), paths, str(clone))
            edited, _ = self.agent.store._rewrite_value(after, paths, str(clone))
            for value in (expected, edited):
                if "path" in value:
                    value["path"] = str(clone)
            if expected != clone_before:
                raise ValueError("Nguồn thay đổi trong lúc sao chép; giữ clone dở để kiểm tra")
            self.source(job)
            identity = self.agent.store.refresh_clone_identity(clone, edited)
            self.agent.store.synchronize_after_edit(clone, edited)
            _, readback = self.agent.store.load(clone)
            self.source(job)
            baseline = self.jobs.reviews.capture(job_id, str(clone), "ai_completed", {"sentence_preview_fingerprint": fingerprint})
            cloned_project = self.agent.store.read_json(clone / "Timelines/project.json")
            cloned_meta = self.agent.store.read_json(clone / "draft_meta_info.json")
            cached = [folder / name for folder in (clone, clone / "Timelines" / edited["id"])
                      for name in ("draft_content.json", "draft_content.json.bak", "template-2.tmp") if (folder / name).exists()]
            checks.update(readback_matches=readback == edited, source_unchanged=True,
                          baseline_matches=baseline["content_hash"] == json_fingerprint(edited),
                          clone_identity_valid=cloned_project["main_timeline_id"] == edited["id"] == identity["new_timeline_id"]
                          and cloned_project["id"] == identity["new_project_id"] and cloned_meta["draft_name"] == clone.name,
                          cached_copies_synchronized=all(self.agent.store.read_json(path) == edited for path in cached))
            result = {"output_path": str(clone), "preview_fingerprint": fingerprint, "summary": preview["summary"],
                      "identity": identity, "verification": {"passed": all(checks.values()), "checks": checks, "visual_audio_verified": False}}
            result_path = self.store.write_artifact(job_id, "sentence_result.json", result)
            return self.store.transition(job_id, {"applying"}, "completed" if all(checks.values()) else "needs_review",
                                         "Đã lưu clone và snapshot; chờ anh xem/nghe trong CapCut",
                                         result_path=result_path, verification=result["verification"], baseline_snapshot_id=baseline["snapshot_id"],
                                         initial_ai_snapshot_id=baseline["snapshot_id"], review_status="awaiting_user_completion")
        except Exception as exc:
            self.jobs._failed(job_id, "applying", exc)
            raise
