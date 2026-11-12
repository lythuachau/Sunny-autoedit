from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from .caption_repair import apply_repair, build_repair_preview, scan_captions, validate_windows, verify_repair_scope
from .caption_repair_audio import audio_mapping, file_hash, render_excerpt
from .caption_repair_models import RepairApplyRequest, RepairBindRequest, RepairCreateRequest, RepairImportRequest, RepairPrepareRequest
from .subtitle_models import SubtitleSettings
from .utils import json_fingerprint


class CaptionRepairJobs:
    def __init__(self, jobs):
        self.jobs, self.store, self.agent = jobs, jobs.store, jobs.agent

    def create(self, request: RepairCreateRequest):
        job = self.jobs.create_caption_job(request.draft, request.output_path)
        settings = request.settings.model_copy(update={"mode": "auto_if_missing"})
        try:
            _, content = self.agent.store.load(job.source_draft_path)
            scan = scan_captions(content, settings)
            snapshot = self.jobs.reviews.capture(job.job_id, job.source_draft_path, "caption_repair_source")
            if snapshot["content_hash"] != scan["source_fingerprint"]:
                raise ValueError("Draft thay đổi trong lúc quét; quét lại bản đã lưu")
        except Exception as exc:
            self.store.transition(job.job_id, {"created"}, "failed", str(exc), expected_revision=job.revision, caption_repair=True)
            raise
        config = deepcopy(job.configuration)
        config["subtitles"] = settings.model_dump(mode="json")
        self.store.write_artifact(job.job_id, "repair_scan.json", scan)
        output = request.output_path or str(Path(job.source_draft_path).with_name(Path(job.source_draft_path).name + "_CAPTION_REPAIR_" + job.job_id[:8]))
        return self.store.transition(job.job_id, {"created"}, "created", "Đã quét phụ đề; chọn trích đoạn và track thoại trước khi gọi CapCut",
                                     expected_revision=job.revision, caption_repair=True, source_snapshot_id=snapshot["snapshot_id"],
                                     configuration=config, confirmed_configuration=json_fingerprint(config), output_path=str(Path(output).resolve()),
                                     instruction="Sửa timing phụ đề bằng CapCut API; xem trước và xác nhận trước clone. Giữ nguyên wording/case/style/video/audio.",
                                     subtitle_status="repair_scanned")

    def source(self, job):
        if not job.caption_repair or json_fingerprint(job.configuration) != job.confirmed_configuration:
            raise ValueError("Không phải tác vụ sửa timing hoặc cấu hình đã thay đổi")
        baseline = self.jobs.reviews.load(job.source_snapshot_id)
        _, content = self.agent.store.load(job.source_draft_path)
        if baseline["job_id"] != job.job_id or baseline["content_hash"] != json_fingerprint(content):
            raise ValueError("Draft nguồn đã thay đổi; giữ tác vụ cũ và quét lại, không ép áp timing cũ")
        return content

    def request(self, job):
        self.source(job)
        request = self.store.read_artifact(job.job_id, "repair_request.json")
        fingerprint = json_fingerprint({k: v for k, v in request.items() if k != "request_fingerprint"})
        if fingerprint != request.get("request_fingerprint") or fingerprint != job.caption_request_fingerprint:
            raise ValueError("Yêu cầu nhận dạng đã thay đổi")
        if request["settings"] != job.configuration["subtitles"]:
            raise ValueError("Thông số phụ đề khác yêu cầu đã chuẩn bị")
        for sample in request["samples"]:
            if file_hash(Path(sample["file"])) != sample["sha256"]:
                raise ValueError("Audio trích đoạn đã thay đổi; không dùng VID/timing cũ")
        source_hashes = {p: digest for sample in request["samples"] for p, digest in sample["source_hashes"].items()}
        if any(file_hash(Path(p)) != digest for p, digest in source_hashes.items()):
            raise ValueError("Media thoại nguồn đã thay đổi sau nhận dạng; cần quét lại")
        return request

    def prepare(self, job_id: str, request: RepairPrepareRequest):
        current = self.store.get(job_id)
        content = self.source(current)
        if current.caption_binding_fingerprint or current.apply_started:
            raise ValueError("Đã liên kết batch CapCut; giữ request/unique_key và tiếp tục query, không chuẩn bị lại")
        settings = SubtitleSettings.model_validate(current.configuration["subtitles"])
        validate_windows(content, settings, request.windows)
        for window in request.windows:
            audio_mapping(content, window)
        job = self.store.transition(job_id, {"created", "failed"}, "preparing", "Đang dựng trích đoạn theo cuts/speed/position; không nhận dạng local",
                                    expected_revision=request.expected_revision)
        try:
            folder = self.store.folder(job_id) / ("excerpts_" + uuid4().hex[:8])
            samples = [render_excerpt(content, window, folder) for window in request.windows]
            self.source(job)
            payload = {"schema_version": 1, "source_fingerprint": json_fingerprint(content),
                       "settings": settings.model_dump(mode="json"), "unique_key": "caption-repair-" + job_id,
                       "language": "vi-VN", "samples": samples, "source_file_upload": False,
                       "upload_requires_user_confirmation": True, "provider": "capcut_auto_caption_mcp"}
            payload["request_fingerprint"] = json_fingerprint(payload)
            self.store.write_artifact(job_id, "repair_request.json", payload)
            return self.store.transition(job_id, {"preparing"}, "awaiting_captions", "Trích đoạn sẵn sàng; chờ agent upload bằng CapCut sau khi người dùng đồng ý",
                                         caption_request_fingerprint=payload["request_fingerprint"], subtitle_status="repair_awaiting_capcut")
        except Exception as exc:
            self.jobs._failed(job_id, "preparing", exc)
            raise

    def bind(self, job_id: str, request: RepairBindRequest):
        job = self.store.get(job_id)
        payload = self.request(job)
        if job.caption_binding_fingerprint:
            raise ValueError("Batch đã liên kết; đọc repair_binding.json và tiếp tục query cùng unique_key")
        if request.request_fingerprint != payload["request_fingerprint"]:
            raise ValueError("Xác nhận upload không thuộc trích đoạn hiện tại")
        resources = [r.model_dump() for r in request.resources]
        if (len(resources) != len(payload["samples"]) or len({r["vid"] for r in resources}) != len(resources)
                or {r["window_id"] for r in resources} != {s["window_id"] for s in payload["samples"]}):
            raise ValueError("Cần đúng một VID cho mỗi trích đoạn đã chuẩn bị")
        job = self.store.transition(job_id, {"awaiting_captions"}, "caption_processing", "Đang liên kết trích đoạn với VID CapCut", expected_revision=request.expected_revision)
        try:
            binding = {"request_fingerprint": payload["request_fingerprint"], "unique_key": payload["unique_key"],
                       "draft_session_id": request.draft_session_id, "resources": resources,
                       "submit_input": {"draft_session_id": request.draft_session_id, "unique_key": payload["unique_key"],
                                        "resources": [{"vid": r["vid"], "language": "vi-VN"} for r in resources]}}
            self.store.write_artifact(job_id, "repair_binding.json", binding)
            return self.store.transition(job_id, {"caption_processing"}, "awaiting_captions", "Đã liên kết; agent submit/query CapCut với unique_key đã lưu",
                                         caption_binding_fingerprint=json_fingerprint(binding), subtitle_status="repair_bound")
        except Exception as exc:
            self.jobs._failed(job_id, "caption_processing", exc)
            raise

    def binding(self, job):
        binding = self.store.read_artifact(job.job_id, "repair_binding.json")
        if not job.caption_binding_fingerprint or json_fingerprint(binding) != job.caption_binding_fingerprint:
            raise ValueError("Liên kết CapCut bị thay đổi hoặc chưa xác nhận")
        return binding

    def import_result(self, job_id: str, request: RepairImportRequest):
        job = self.store.get(job_id)
        content, payload, binding = self.source(job), self.request(job), self.binding(job)
        if request.request_fingerprint != payload["request_fingerprint"] or request.unique_key != binding["unique_key"]:
            raise ValueError("Kết quả không thuộc batch CapCut hiện tại")
        if request.response.get("next_action") != "none":
            raise ValueError("CapCut chưa kết thúc; giữ batch và tiếp tục query")
        job = self.store.transition(job_id, {"awaiting_captions", "ready", "failed"}, "caption_processing", "Đối chiếu từng từ và kiểm tra khoảng lặng/timing; chưa ghi draft",
                                    expected_revision=request.expected_revision)
        try:
            self.store.write_artifact(job_id, "repair_raw.json", request.model_dump(mode="json"))
            preview = build_repair_preview(content, payload, request.response, binding["resources"], request.semantic_phrases)
            self.source(job)
            path = self.store.write_artifact(job_id, "repair_preview.json", preview)
            count = sum(c.status == "proposed" for c in preview.changes)
            return self.store.transition(job_id, {"caption_processing"}, "ready", f"Xem trước: {count} caption đề xuất, {len(preview.changes)-count} giữ nguyên/cần kiểm tra; chờ xác nhận clone",
                                         plan_path=path, plan_fingerprint=json_fingerprint(preview.model_dump(mode="json")), subtitle_status="repair_preview")
        except Exception as exc:
            self.jobs._failed(job_id, "caption_processing", exc)
            raise

    def apply(self, job_id: str, request: RepairApplyRequest):
        job = self.store.get(job_id)
        if job.caption_repair and job.state in {"completed", "needs_review"}:
            return job
        content, payload, binding = self.source(job), self.request(job), self.binding(job)
        raw = self.store.read_artifact(job_id, "repair_raw.json")
        preview = build_repair_preview(content, payload, raw["response"], binding["resources"], raw["semantic_phrases"])
        fingerprint = json_fingerprint(preview.model_dump(mode="json"))
        saved = self.store.read_artifact(job_id, "repair_preview.json")
        if fingerprint != job.plan_fingerprint or fingerprint != request.preview_fingerprint or fingerprint != json_fingerprint(saved):
            raise ValueError("Bản xem trước đã thay đổi; cần duyệt lại đúng fingerprint")
        if not any(c.status == "proposed" for c in preview.changes):
            raise ValueError("Chưa có timing đủ căn cứ để áp dụng; giữ draft, kiểm tra các mục needs_review")
        if Path(job.output_path).exists():
            raise ValueError("Thư mục clone đã tồn tại; không ghi đè")
        job = self.store.transition(job_id, {"ready"}, "applying", "Đã duyệt xem trước; đang tạo clone chỉ sửa timing/ngắt dòng",
                                    expected_revision=request.expected_revision, apply_started=True)
        try:
            self.source(job)
            clone = self.agent.store.clone(job.source_draft_path, job.output_path, "_CAPTION_REPAIR", exclude_locks=True)
            path, clone_before = self.agent.store.load(clone)
            sources = {job.source_draft_path, Path(job.source_draft_path).as_posix()}
            expected_before, _ = self.agent.store._rewrite_value(deepcopy(content), sources, str(clone))
            if "path" in expected_before:
                expected_before["path"] = str(clone)
            if expected_before != clone_before:
                raise ValueError("Nguồn thay đổi khi copy hoặc clone khác baseline; giữ bản dở để kiểm tra")
            translated, _ = self.agent.store._rewrite_value(preview.model_dump(mode="json"), sources, str(clone))
            preview = type(preview).model_validate(translated)
            after = apply_repair(clone_before, preview)
            scope_checks = verify_repair_scope(clone_before, after, preview, SubtitleSettings.model_validate(payload["settings"]))
            if not all(scope_checks.values()):
                raise ValueError("Kiểm tra phạm vi phụ đề không đạt; chưa ghi thay đổi vào clone")
            self.agent.store.save_content(path, after, clone)
            self.agent.store.synchronize_after_edit(clone, after)
            _, readback = self.agent.store.load(clone)
            _, source_now = self.agent.store.load(job.source_draft_path)
            checks = {"source_unchanged": json_fingerprint(source_now) == payload["source_fingerprint"],
                      "written_plan_matches": readback == after, "duration_unchanged": content["duration"] == after["duration"],
                      "video_audio_unchanged": [t for t in clone_before["tracks"] if t.get("type") != "text"] == [t for t in after["tracks"] if t.get("type") != "text"]}
            checks.update(scope_checks)
            baseline = self.jobs.reviews.capture(job_id, str(clone), "ai_completed", {"repair_preview_fingerprint": fingerprint})
            checks["baseline_matches_result"] = baseline["content_hash"] == json_fingerprint(after)
            verification = {"passed": all(checks.values()), "checks": checks, "visual_audio_verified": False}
            result = {"output_path": str(clone), "preview_fingerprint": fingerprint, "verification": verification,
                      "applied_captions": sum(c.status == "proposed" for c in preview.changes),
                      "needs_review": sum(c.status == "needs_review" for c in preview.changes)}
            result_path = self.store.write_artifact(job_id, "repair_result.json", result)
            state = "completed" if verification["passed"] else "needs_review"
            return self.store.transition(job_id, {"applying"}, state, "Đã ghi clone và lưu đối chiếu; chờ anh nghe/xem trong CapCut",
                                         result_path=result_path, verification=verification, baseline_snapshot_id=baseline["snapshot_id"],
                                         initial_ai_snapshot_id=baseline["snapshot_id"], review_status="awaiting_user_completion")
        except Exception as exc:
            self.jobs._failed(job_id, "applying", exc)
            raise
