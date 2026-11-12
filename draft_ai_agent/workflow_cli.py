from __future__ import annotations

import json
from pathlib import Path

from .agent_jobs import AgentJobs
from .draft_inspection import inspect_content
from .review_library import LearningRequest, PromptReviewRequest, ReviewScanRequest
from .schemas import StyleId
from .style_configuration import ClipConfiguration, ConfigureRequest, ConfirmationRequest, SaveProfileRequest
from .subtitle_models import CaptionStageRequest, CaptionImportRequest
from .caption_repair_models import RepairApplyRequest, RepairBindRequest, RepairCreateRequest, RepairImportRequest, RepairPrepareRequest
from .sentence_models import SentenceApplyRequest, SentenceCreateRequest, SentenceDecisionRequest


COMMANDS = {"caption-create", "job-captions", "job-caption-stage", "job-caption-bind", "job-caption-import", "profile-show", "profile-save", "profile-history", "configuration-schema", "job-configure", "job-confirm",
            "draft-inspect", "review-scan", "review-show", "review-prompt-before", "review-prompt-after", "library-show", "library-learn", "library-retract", "snapshot-show"}
COMMANDS |= {"caption-repair-create", "caption-repair-show", "caption-repair-prepare", "caption-repair-bind", "caption-repair-import", "caption-repair-apply"}
COMMANDS |= {"caption-sentence-create", "caption-sentence-show", "caption-sentence-preview", "caption-sentence-apply"}


def register_commands(subparsers):
    sentence = subparsers.add_parser("caption-sentence-create", help="Đọc toàn hội thoại để ChatGPT phân câu/cụm nghĩa; chưa sửa draft")
    sentence.add_argument("request_file")
    sentence_show = subparsers.add_parser("caption-sentence-show")
    sentence_show.add_argument("job_id")
    sentence_show.add_argument("--artifact", choices=["sentence_context.json", "sentence_decisions.json", "sentence_preview.json", "sentence_result.json"], default="sentence_context.json")
    for name in ("caption-sentence-preview", "caption-sentence-apply"):
        sentence_action = subparsers.add_parser(name)
        sentence_action.add_argument("job_id")
        sentence_action.add_argument("request_file")
    repair = subparsers.add_parser("caption-repair-create", help="Quét phụ đề nghi lệch timing; chưa nhận dạng hoặc sửa draft")
    repair.add_argument("request_file")
    show = subparsers.add_parser("caption-repair-show", help="Đọc artifact sửa timing")
    show.add_argument("job_id")
    show.add_argument("--artifact", choices=["repair_scan.json", "repair_request.json", "repair_binding.json", "repair_raw.json", "repair_preview.json", "repair_result.json"], default="repair_scan.json")
    for name in ("caption-repair-prepare", "caption-repair-bind", "caption-repair-import", "caption-repair-apply"):
        command = subparsers.add_parser(name)
        command.add_argument("job_id")
        command.add_argument("request_file")
    create = subparsers.add_parser("caption-create", help="Tạo tác vụ chỉ phụ đề CapCut, không chọn/áp style kênh")
    create.add_argument("draft")
    create.add_argument("--output")
    captions = subparsers.add_parser("job-captions", help="Đọc yêu cầu/kế hoạch/kết quả Auto Captions; không gọi dịch vụ")
    captions.add_argument("job_id")
    captions.add_argument("--artifact", choices=["caption_request.json", "caption_plan.json", "caption_raw.json"], default="caption_request.json")
    stage = subparsers.add_parser("job-caption-stage", help="Tạo bản làm việc để CapCut tạo phụ đề trên timeline đã cắt")
    stage.add_argument("job_id")
    stage.add_argument("--expected-revision", type=int, required=True)
    for name in ("job-caption-bind", "job-caption-import"):
        command = subparsers.add_parser(name)
        command.add_argument("job_id")
        command.add_argument("request_file")
    subparsers.add_parser("configuration-schema")
    for name in ("profile-show", "profile-history", "profile-save"):
        command = subparsers.add_parser(name)
        command.add_argument("style", choices=[s.value for s in StyleId])
        if name == "profile-save":
            command.add_argument("configuration_file")
            command.add_argument("--expected-revision", type=int, required=True)
            command.add_argument("--explicit-save", action="store_true", required=True)
    configure = subparsers.add_parser("job-configure")
    configure.add_argument("job_id")
    configure.add_argument("configuration_file")
    configure.add_argument("--expected-revision", type=int, required=True)
    confirm = subparsers.add_parser("job-confirm")
    confirm.add_argument("job_id")
    confirm.add_argument("fingerprint")
    inspect = subparsers.add_parser("draft-inspect")
    inspect.add_argument("draft")
    for name in ("review-scan", "review-prompt-before", "review-prompt-after"):
        command = subparsers.add_parser(name)
        command.add_argument("job_id")
        command.add_argument("--draft-path")
        if name == "review-scan":
            command.add_argument("--completed-by-user", action="store_true", required=True)
        elif name == "review-prompt-before":
            command.add_argument("--prompt", required=True)
        else:
            command.add_argument("snapshot_id")
    subparsers.add_parser("review-show").add_argument("review_id")
    subparsers.add_parser("snapshot-show").add_argument("snapshot_id")
    subparsers.add_parser("library-show")
    learn = subparsers.add_parser("library-learn")
    learn.add_argument("review_id")
    learn.add_argument("decisions_file")
    subparsers.add_parser("library-retract").add_argument("lesson_id")


def run_command(args, agent):
    jobs = AgentJobs(agent)
    command = args.command
    read = lambda file: json.loads(Path(file).read_text(encoding="utf-8-sig"))
    if command == "caption-sentence-create":
        return jobs.sentence_subtitles.create(SentenceCreateRequest.model_validate(read(args.request_file)))
    if command == "caption-sentence-show":
        return jobs.store.read_artifact(args.job_id, args.artifact)
    if command == "caption-sentence-preview":
        return jobs.sentence_subtitles.preview(args.job_id, SentenceDecisionRequest.model_validate(read(args.request_file)))
    if command == "caption-sentence-apply":
        return jobs.sentence_subtitles.apply(args.job_id, SentenceApplyRequest.model_validate(read(args.request_file)))
    if command == "caption-repair-create":
        return jobs.caption_repair.create(RepairCreateRequest.model_validate(read(args.request_file)))
    if command == "caption-repair-show":
        return jobs.store.read_artifact(args.job_id, args.artifact)
    repair_commands = {"caption-repair-prepare": (RepairPrepareRequest, jobs.caption_repair.prepare),
                       "caption-repair-bind": (RepairBindRequest, jobs.caption_repair.bind),
                       "caption-repair-import": (RepairImportRequest, jobs.caption_repair.import_result),
                       "caption-repair-apply": (RepairApplyRequest, jobs.caption_repair.apply)}
    if command in repair_commands:
        model, action = repair_commands[command]
        return action(args.job_id, model.model_validate(read(args.request_file)))
    if command == "caption-create":
        return jobs.create_caption_job(args.draft, args.output)
    if command == "job-captions":
        return jobs.store.read_artifact(args.job_id, args.artifact)
    if command == "job-caption-bind":
        return jobs.captions.bind(args.job_id, None)
    if command == "job-caption-stage":
        return jobs.captions.stage(args.job_id, CaptionStageRequest(expected_revision=args.expected_revision))
    if command == "job-caption-import":
        return jobs.captions.import_result(args.job_id, CaptionImportRequest.model_validate(read(args.request_file)))
    if command == "configuration-schema":
        return ClipConfiguration.model_json_schema()
    if command == "profile-show":
        return jobs.profiles.get(StyleId(args.style))
    if command == "profile-history":
        return jobs.profiles.history(StyleId(args.style))
    if command == "profile-save":
        return jobs.profiles.save(StyleId(args.style), SaveProfileRequest(configuration=read(args.configuration_file),
                                  expected_revision=args.expected_revision, explicit_save=args.explicit_save))
    if command == "job-configure":
        return jobs.configure(args.job_id, ConfigureRequest(configuration=read(args.configuration_file), expected_revision=args.expected_revision))
    if command == "job-confirm":
        return jobs.confirm(args.job_id, ConfirmationRequest(fingerprint=args.fingerprint))
    if command == "draft-inspect":
        path = Path(args.draft)
        if not path.is_absolute() and len(path.parts) == 1:
            path = agent.store.find_exact(agent.settings.draft_root, args.draft)
        content_path, content = agent.store.load(path)
        return {"content_path": str(content_path), **inspect_content(content)}
    if command == "review-scan":
        return jobs.scan_review(args.job_id, ReviewScanRequest(completed_by_user=args.completed_by_user, draft_path=args.draft_path))
    if command == "review-prompt-before":
        return jobs.prompt_before(args.job_id, PromptReviewRequest(prompt=args.prompt, draft_path=args.draft_path))
    if command == "review-prompt-after":
        return jobs.prompt_after(args.job_id, args.snapshot_id, args.draft_path)
    if command == "review-show":
        return jobs.reviews.review(args.review_id)
    if command == "snapshot-show":
        return jobs.reviews.load(args.snapshot_id)
    if command == "library-show":
        jobs.reviews.render()
        return {"markdown_path": str(jobs.reviews.markdown_path), "lessons": jobs.reviews.lessons()}
    if command == "library-learn":
        return jobs.reviews.learn(args.review_id, LearningRequest.model_validate(read(args.decisions_file)))
    return jobs.reviews.retract(args.lesson_id)
