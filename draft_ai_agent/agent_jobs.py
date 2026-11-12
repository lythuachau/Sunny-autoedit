from __future__ import annotations

import os
from pathlib import Path

from .clone_verification import verify_clone
from .job_store import AgentJob, JobCreateRequest, JobStore
from .material_catalog import MaterialType
from .schemas import AgentContext, AgentDecisionBundle, ApplyPlanRequest, PlanRequest, StyleId, TextSfxAgentRequest, TextSfxAgentResponse
from .utils import json_fingerprint
from .configured_editing import available_music, configured_profile, configuration_blockers
from .draft_inspection import inspect_content
from .review_library import REVIEW_QUESTION, ReviewLibrary, ReviewScanRequest, PromptReviewRequest
from .style_configuration import ClipConfiguration, ConfigureRequest, ConfirmationRequest, ProfileStore
from .training import StyleTrainer
from .subtitle_jobs import CaptionJobs
from .caption_repair_jobs import CaptionRepairJobs
from .sentence_jobs import SentenceSubtitleJobs


def capabilities() -> dict:
    return {
        "engine": "chatgpt-skill-local-executor", "version": "3.6",
        "ai_provider_key_required": False, "ui_required": False,
        "connection": {
            "codex": "Skill gọi CLI local trực tiếp; JSON là dữ liệu nội bộ, người dùng không phải chuyển file.",
            "chatgpt_web": "Cần connector có quyền gọi tool local; skill văn bản riêng không tự cấp quyền đọc máy.",
            "http": "Tùy chọn: serve tại 127.0.0.1:30000; không mở ra Internet.",
        },
        "desktop_execution": ["trained_text_style", "sentence_case", "semantic_highlight", "paired_text_animation_sfx", "trained_music"],
        "automatic_subtitles": {"mode": "auto_if_missing", "provider": "CapCut Desktop Auto Captions on edited timeline",
            "recognition_input": "edited_timeline_in_capcut_desktop", "source_file_upload": False, "whisper_or_local_asr": False,
            "desktop_control_built_in": False, "agent_desktop_control_allowed": False,
            "requires_capcut_desktop_action": True, "missing_captions_action": "ask_user_to_generate_then_wait_for_completion",
            "capcut_api": {"tools": ["auto_caption_submit", "auto_caption_query"],
                           "accepted_input": "vid or workspace_id/resource_id", "local_draft_timeline_supported": False,
                           "vietnamese_recognition_tested": True, "tested_scope": "3 timeline audio excerpts; not direct local draft input"},
            "local_application": "read CapCut captions, split and clone; preserve native typography",
            "preferred_words_per_line": 4, "maximum_words_per_line": 5,
            "maximum_lines": 2, "requires_word_timing_for_splitting": True, "preserve_existing_captions": True,
            "human_semantic_phrases": True, "visual_preview_verified": False},
        "subtitle_timing_repair": {"provider": "CapCut auto_caption_submit/query via agent MCP",
            "requires_existing_captions": True, "input": "selected edited timeline excerpts up to 30s",
            "source_file_upload": False, "upload_requires_consent": True, "local_asr": False,
            "preview_confirmation_required": True, "preserve_original_words": True,
            "uncertain_matches": "keep original and flag for review", "silence_analysis": "RMS guard only, not ASR/VAD",
            "desktop_control": False, "fixed_timestamp_offset": False, "visual_audio_verified": False},
        "sentence_subtitles": {"semantic_reasoner": "ChatGPT via skill, not local ASR/provider API",
            "commands": ["caption-sentence-create", "caption-sentence-show", "caption-sentence-preview", "caption-sentence-apply"],
            "whole_dialogue_required": True, "preserve_sentence_outer_bounds": True,
            "approved_single_token_corrections": True, "cross_caption_resegmentation": True,
            "timing_anchors": "validated native words or existing caption boundaries at the same token position",
            "missing_timing": "needs_review; no proportional interpolation",
            "gaps": "preserve unless explicitly confirmed continuous speech",
            "existing_fx_or_audio_links": "needs_review; not automatically remapped",
            "preview_confirmation_required": True, "clone_only": True, "visual_audio_verified": False},
        "capcut_material_search": {
            "tool": "search_capcut_material", "top_n": [1, 20],
            "types": [kind.value for kind in MaterialType],
            "query_ranked": ["sound_effect", "video_effect", "music (region dependent)"],
            "curated": ["font", "text_effect", "text_template", "face_effect", "transition", "filter"],
            "auth": "Dùng kết nối CapCut của agent; không lưu OAuth/API key trong tool này.",
        },
        "desktop_material_bridge": {
            "sound_effect": "Chỉ chọn sfx_template_keys có file audio và segment template local hợp lệ.",
            "font_music_text_animation": "Dùng mẫu profile đã học; không tự chuyển mã tài nguyên cloud sang mẫu Desktop.",
            "other_cloud_materials": "Chỉ tìm/tham khảo metadata; chưa có adapter Desktop đã xác minh.",
            "text_effect": "API text_effect là word art, không phải animation popup.",
            "stickers": "Không nằm trong search_capcut_material hiện có.",
        },
        "separate_capcut_workflows": ["stdraft_material_editing", "rough_cut_if_requested", "media_generation_with_confirmation"],
        "scope": "Không tự đổi draft local sang cloud STDraft, upload, trả phí, đổi màu hoặc sửa video.",
        "perception": {"metadata_understanding": True, "audio_semantic_listening": False, "visual_effect_preview": False},
        "configuration": {"required_confirmation": True, "per_job_overrides": True, "channel_defaults_explicit_save_only": True,
                          "profile_inference_from_music_font": False, "native_units": True},
        "review": {"immutable_structural_snapshots": True, "prompt_and_manual_diff": True, "manual_scan_requires_finished_confirmation": True,
                   "markdown_library": True, "full_media_backup": False, "automatic_semantic_cause_inference": False},
    }


class AgentJobs:
    def __init__(self, agent):
        self.agent = agent
        self.store = JobStore(agent.settings.artifact_dir / "agent_jobs")
        self.profiles = ProfileStore(agent.settings.artifact_dir)
        self.reviews = ReviewLibrary(agent.settings.artifact_dir / "review_library", agent.store)
        self.captions = CaptionJobs(self)
        self.caption_repair = CaptionRepairJobs(self)
        self.sentence_subtitles = SentenceSubtitleJobs(self)

    def create(self, request: JobCreateRequest) -> AgentJob:
        value = Path(request.draft).expanduser()
        if value.is_absolute() or len(value.parts) > 1:
            content_path = self.agent.store.resolve_content_path(value)
            source = self.agent.store.draft_dir_for_content(content_path)
        else:
            source = self.agent.store.find_exact(self.agent.settings.draft_root, request.draft)
        job = self.store.create(str(source.resolve()), request)
        profile = self.profiles.get(request.style_id)
        configuration = ClipConfiguration.model_validate(profile["configuration"])
        if request.caption_only:
            configuration = ClipConfiguration()
            configuration.text.capitalization = "preserve"
            configuration.text.highlight = "preserve"
            configuration.sfx.enabled = False
            configuration.text_fx.mode = "preserve"
            configuration.music.mode = "preserve"
        configuration.subtitles = configuration.subtitles.without_source_binding()
        return self.store.transition(job.job_id, {"created"}, "created", "Chọn và xác nhận toàn bộ thông số cho clip trước khi phân tích",
                                     configuration=configuration.model_dump(mode="json"), profile_revision=profile["revision"])

    def create_caption_job(self, draft: str, output_path: str | None = None) -> AgentJob:
        job = self.create(JobCreateRequest(draft=draft, style_id=StyleId.channel_a_tiso_montserrat, output_path=output_path,
                                          caption_only=True, instruction="Chỉ tạo/chia phụ đề CapCut trên timeline đã cắt; giữ mọi phần khác, không áp style kênh."))
        return self.confirm(job.job_id, ConfirmationRequest(fingerprint=json_fingerprint(job.configuration)))

    def configure(self, job_id: str, request: ConfigureRequest) -> AgentJob:
        job = self.store.get(job_id)
        if job.caption_repair or job.sentence_subtitles:
            raise ValueError("Tác vụ phụ đề chuyên biệt dùng cấu hình đã chụp; tạo tác vụ mới nếu đổi phạm vi")
        if job.apply_started:
            raise ValueError("Tác vụ đã bắt đầu ghi; dùng luồng sửa prompt hoặc tác vụ mới")
        if job.caption_workspace_path or job.subtitle_status in {"bound", "ready", "no_speech"}:
            raise ValueError("Đã tạo bản làm việc phụ đề: giữ cấu hình và kết quả; không tự nhận dạng lại hoặc bỏ mốc đối chiếu")
        return self.store.transition(job_id, {"created", "awaiting_captions", "awaiting_agent", "ready", "failed"}, "created", "Đã lưu tùy chỉnh riêng; cần xác nhận lại",
                                     expected_revision=request.expected_revision, configuration=request.configuration.model_dump(mode="json"),
                                     confirmed_configuration="", context_path="", plan_path="", plan_fingerprint="",
                                     caption_request_fingerprint="", subtitle_plan_fingerprint="", subtitle_status="not_checked")

    def confirm(self, job_id: str, request: ConfirmationRequest) -> AgentJob:
        job = self.store.get(job_id)
        if job.caption_repair or job.sentence_subtitles:
            command = "caption-sentence-apply" if job.sentence_subtitles else "caption-repair-apply"
            raise ValueError(f"Duyệt phụ đề bằng {command} và fingerprint bản xem trước")
        config = ClipConfiguration.model_validate(job.configuration)
        if json_fingerprint(job.configuration) != request.fingerprint:
            raise ValueError("Thông số đã thay đổi so với bản người dùng duyệt")
        blockers = configuration_blockers(config)
        if job.caption_only and (config.typography.mode != "preserve" or config.text.capitalization != "preserve"
                or config.text.highlight != "preserve" or config.text_fx.mode != "preserve" or config.sfx.enabled
                or config.sfx.replace_existing or config.music.mode != "preserve"):
            blockers.append("Tác vụ chỉ phụ đề không áp style/hoa-thường/highlight/FX/SFX/nhạc")
        if blockers:
            raise ValueError("; ".join(blockers))
        return self.store.transition(job_id, {"created"}, "created", "Người dùng đã xác nhận thông số lần dựng",
                                     expected_revision=job.revision, confirmed_configuration=request.fingerprint)

    def _require_configuration(self, job):
        if job.caption_repair or job.sentence_subtitles:
            command = "caption-sentence" if job.sentence_subtitles else "caption-repair"
            raise ValueError(f"Tác vụ phụ đề dùng các lệnh {command}; không dùng đường dựng style/job-apply")
        if not job.confirmed_configuration or json_fingerprint(job.configuration) != job.confirmed_configuration:
            raise ValueError("Cần hiển thị toàn bộ thông số và người dùng xác nhận bằng job-confirm trước khi dựng")

    def scan_review(self, job_id: str, request: ReviewScanRequest) -> dict:
        job = self.store.get(job_id)
        if job.state not in {"completed", "needs_review"} or not job.baseline_snapshot_id:
            raise ValueError("Tác vụ chưa lưu bản em đã dựng; không tự tạo baseline từ bản người dùng đã sửa")
        result = self.reviews.compare(job_id, job.baseline_snapshot_id, request.draft_path or job.output_path, "manual")
        self.store.transition(job_id, {"completed", "needs_review"}, job.state, "Đã đối chiếu bản người dùng; cần đánh giá nguyên nhân thay đổi", review_status="compared")
        return result

    def prompt_before(self, job_id: str, request: PromptReviewRequest) -> dict:
        job = self.store.get(job_id)
        if job.state not in {"completed", "needs_review"}:
            raise ValueError("Chỉ đánh giá sửa prompt sau khi đã có clone")
        captured = self.reviews.capture(job_id, request.draft_path or job.output_path, "prompt_before", {"prompt": request.prompt})
        original = self.reviews.load(job.baseline_snapshot_id)
        if not original["draft_id"] or captured["draft_id"] != original["draft_id"]:
            raise ValueError("Mốc trước sửa không thuộc clone đã dựng của tác vụ")
        return captured

    def prompt_after(self, job_id: str, snapshot_id: str, draft_path: str | None = None) -> dict:
        job = self.store.get(job_id)
        if job.state not in {"completed", "needs_review"}:
            raise ValueError("Tác vụ chưa sẵn sàng đối chiếu sửa prompt")
        baseline = self.reviews.load(snapshot_id)
        if baseline["phase"] != "prompt_before":
            raise ValueError("Cần mốc trước sửa prompt")
        result = self.reviews.compare(job_id, snapshot_id, draft_path or job.output_path, "prompt", baseline["metadata"]["prompt"])
        self.store.transition(job_id, {"completed", "needs_review"}, job.state, "Đã đối chiếu sửa theo prompt; lưu mốc mới và cập nhật thư viện từ bằng chứng",
                              baseline_snapshot_id=result["current_id"], review_status="prompt_compared")
        return result

    def context(self, job_id: str) -> AgentJob:
        current = self.store.get(job_id)
        self._require_configuration(current)
        job = self.store.transition(job_id, {"created", "awaiting_captions", "awaiting_agent", "ready", "failed"}, "preparing", "Đang đọc draft và cấu hình đã duyệt", expected_revision=current.revision, plan_path="", result_path="")
        try:
            if self.captions.prepare(job):
                return self.store.get(job_id)
            planning_agent = self.captions.planning_agent(job)
            context = planning_agent.prepare_agent_context(PlanRequest(draft_path=job.source_draft_path, style_id=job.style_id, instruction=job.instruction, configuration=job.configuration))
            context.configuration_fingerprint = job.confirmed_configuration
            context.effective_configuration = job.configuration
            context.style_rules = job.configuration
            model = StyleTrainer.load_model(self.agent.settings.model_path)
            profile = configured_profile(model["profiles"][job.style_id.value], ClipConfiguration.model_validate(job.configuration))
            context.text_animation_candidates = [{"key": key, "name": item["template"]["selected_animation"].get("name", ""),
                                                   "phase": item["template"]["selected_animation"]["type"]}
                                                  for key, item in profile["animation_library"].items()]
            _, draft = self.agent.store.load(job.source_draft_path)
            context.existing_audio = [{k: event[k] for k in ("segment_id", "name", "media", "start_us", "end_us", "volume")}
                                      for event in inspect_content(draft)["events"] if event["category"] == "audios" and event["visible"] and event["in_export"]]
            context.music_candidates = [{"key": key, "name": item.get("name") or item.get("template", {}).get("audio_material", {}).get("name", "")}
                                        for key, item in available_music(StyleTrainer.load_model(self.agent.settings.model_path)).items()]
            context.experience_library = self.reviews.lessons()
            context.rules = [rule for rule in context.rules if "blueprint" not in rule]
            context.rules.extend(["effective_configuration là cấu hình người dùng đã xác nhận; không suy style từ tên nhạc/font.",
                                  "Nếu đã có caption_plan, text trong context gồm phụ đề mới chưa ghi vào draft; giữ nguyên ngắt dòng và chỉ đổi hoa/thường theo ranh giới câu.",
                                  "Giữ configuration_fingerprint. Với nhạc auto/specified chọn music_template_key và giải thích music_reason.",
                                  "Có thể chọn tối đa một text_animation_keys cho mỗi text từ text_animation_candidates. Cường độ hiện tại là mật độ chọn text có FX, không chỉnh biên độ bên trong hiệu ứng.",
                                  "Phân tích case và cụm highlight theo effective_configuration.text; font phải đúng typography. SFX theo ngữ cảnh và giới hạn đã duyệt.",
                                  "Thư viện là bằng chứng có ngữ cảnh; không áp tránh dùng vào mọi tình huống. Không suy đoán đã nghe/xem."])
            path = self.store.write_artifact(job_id, "context.json", context)
            return self.store.transition(job_id, {"preparing"}, "awaiting_agent", f"Chờ ChatGPT phân tích {len(context.texts)} đoạn text", context_path=path)
        except Exception as exc:
            self._failed(job_id, "preparing", exc)
            raise

    def decide(self, job_id: str, bundle: AgentDecisionBundle) -> AgentJob:
        current = self.store.get(job_id)
        self._require_configuration(current)
        job = self.store.transition(job_id, {"awaiting_agent", "ready", "failed"}, "planning", "Đang kiểm tra quyết định ChatGPT và ghép SFX / Text FX", expected_revision=current.revision)
        try:
            context = AgentContext.model_validate(self.store.read_artifact(job_id, "context.json"))
            for field in ("source_draft_path", "source_fingerprint", "model_fingerprint", "blueprint_fingerprint", "style_id", "instruction", "configuration_fingerprint"):
                if getattr(context, field) != getattr(bundle, field):
                    raise ValueError(f"Quyết định không thuộc ngữ cảnh tác vụ này: {field}")
            result = self.captions.planning_agent(job).text_sfx(TextSfxAgentRequest(draft_path=job.source_draft_path, style_id=job.style_id,
                instruction=job.instruction, agent_decisions=bundle, apply=False, configuration=job.configuration),
                lambda message: self.store.event(job_id, message))
            subtitles = self.captions.plan(job)
            if subtitles is not None:
                result.plan.subtitle_plan = subtitles
                result.plan.source_fingerprint = subtitles.source_fingerprint
                result.plan.warnings.extend(subtitles.warnings)
            if result.plan.colors or result.plan.audio_effects:
                raise ValueError("Tác vụ này chỉ dựng text/SFX/nhạc; kế hoạch có chỉnh màu hoặc audio effects ngoài phạm vi")
            self.store.write_artifact(job_id, "decisions.json", bundle)
            path = self.store.write_artifact(job_id, "preview.json", result)
            return self.store.transition(job_id, {"planning"}, "ready", f"Kế hoạch sẵn sàng: {len(result.plan.sfx)} SFX, {len(result.plan.text_animations)} Text FX", plan_path=path,
                                         plan_fingerprint=json_fingerprint(result.model_dump(mode="json")))
        except Exception as exc:
            self._failed(job_id, "planning", exc)
            raise

    def apply(self, job_id: str) -> AgentJob:
        existing = self.store.get(job_id)
        if existing.state in {"completed", "needs_review"}:
            return existing
        self._require_configuration(existing)
        job = self.store.transition(job_id, {"ready"}, "applying", "Đang tạo clone từ kế hoạch đã kiểm tra", expected_revision=existing.revision, apply_started=True)
        try:
            raw_preview = self.store.read_artifact(job_id, "preview.json")
            if json_fingerprint(raw_preview) != job.plan_fingerprint:
                raise ValueError("File kế hoạch đã thay đổi sau kiểm tra. Tạo tác vụ mới thay vì sửa trực tiếp artifact")
            preview = TextSfxAgentResponse.model_validate(raw_preview)
            plan = preview.plan
            if plan.configuration != job.configuration:
                raise ValueError("Cấu hình kế hoạch khác cấu hình đã duyệt")
            if plan.subtitle_plan != self.captions.plan(job):
                raise ValueError("Kế hoạch dựng không khớp kế hoạch phụ đề đã kiểm tra")
            if (os.path.normcase(str(Path(plan.source_draft_path).resolve())) != os.path.normcase(job.source_draft_path)
                    or plan.style_id != job.style_id or plan.instruction != job.instruction or plan.colors or plan.audio_effects):
                raise ValueError("Kế hoạch không khớp tác vụ hoặc vượt phạm vi")
            _, before = self.agent.store.load(job.source_draft_path)
            source_snapshot = self.reviews.capture(job_id, job.source_draft_path, "source", {"configuration": job.configuration})
            if source_snapshot["content_hash"] != plan.source_fingerprint:
                raise ValueError("Draft thay đổi trước khi chụp nguồn; lập lại kế hoạch")
            self.store.event(job_id, f"Đã lưu bản đối chiếu nguồn: {source_snapshot['snapshot_id']}")
            application = self.agent.apply(ApplyPlanRequest(plan=plan, output_path=job.output_path))
            result = preview.model_copy(update={"application": application})
            path = self.store.write_artifact(job_id, "result.json", result)
            self.store.event(job_id, "Đã ghi clone. Đang đối chiếu video, nội dung text, timing và số thao tác")
            _, after = self.agent.store.load(application.output_draft_path)
            _, source_now = self.agent.store.load(job.source_draft_path)
            verification = verify_clone(before, after, source_now, plan, application.applied)
            baseline = self.reviews.capture(job_id, application.output_draft_path, "ai_completed", {"configuration": job.configuration, "plan": plan.model_dump(mode="json")})
            if baseline["content_hash"] != json_fingerprint(after):
                raise ValueError("Clone đã thay đổi khi chụp baseline; cần kiểm tra, không đánh dấu hoàn tất")
            state = "completed" if verification["passed"] else "needs_review"
            message = "Hoàn tất kiểm tra dữ liệu; chờ anh nghe/xem trong CapCut" if state == "completed" else "Clone cần kiểm tra: có khác biệt ngoài dự kiến; không tự tạo thêm bản"
            self.store.event(job_id, REVIEW_QUESTION)
            return self.store.transition(job_id, {"applying"}, state, message, result_path=path, verification=verification,
                                         source_snapshot_id=source_snapshot["snapshot_id"], initial_ai_snapshot_id=baseline["snapshot_id"],
                                         baseline_snapshot_id=baseline["snapshot_id"], review_status="awaiting_user_completion")
        except Exception as exc:
            self._failed(job_id, "applying", exc)
            raise

    def resolve_materials(self, job_id: str, kind: MaterialType, resource_ids: list[str]) -> dict:
        job = self.store.get(job_id)
        context = self.agent.prepare_agent_context(PlanRequest(draft_path=job.source_draft_path, style_id=job.style_id, instruction=job.instruction, configuration=job.configuration))
        items = []
        for resource_id in dict.fromkeys(resource_ids):
            matches = [item for item in context.sfx_candidates if resource_id in item["resource_ids"]] if kind == MaterialType.sound_effect else []
            items.append({"resource_id": resource_id, "type": kind.value,
                          "desktop_status": "existing_local_template" if matches else "no_verified_desktop_adapter",
                          "reason": "exact_native_id_match" if matches else "no_local_native_id_match" if kind == MaterialType.sound_effect else "desktop_adapter_not_implemented",
                          "candidates": matches, "preview_verified": False})
        return {"job_id": job_id, "items": items,
                "local_sfx_with_native_ids": sum(bool(item["resource_ids"]) for item in context.sfx_candidates),
                "local_sfx_without_native_ids": sum(not item["resource_ids"] for item in context.sfx_candidates),
                "note": "Chỉ ghép bằng mã CapCut gốc, không đoán theo tên file. Mã API không phải template_key Desktop; dữ liệu thực tế được kiểm tra lại khi lập kế hoạch."}

    def _failed(self, job_id: str, phase: str, exc: Exception) -> None:
        result_path = self.store.folder(job_id) / "result.json"
        updates = {"result_path": str(result_path)} if phase == "applying" and result_path.is_file() else {}
        self.store.transition(job_id, {phase}, "failed", f"{type(exc).__name__}: {exc}", **updates)
