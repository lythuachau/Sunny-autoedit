from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .material_catalog import MaterialReviewRequest, MaterialType, load_import_file
from .agent_jobs import AgentJobs, capabilities
from .job_store import JobCreateRequest

from .schemas import (
    AgentDecisionBundle,
    AgentEditRequest,
    DatasetBuildRequest,
    PlanRequest,
    StyleId,
    TextSfxAgentRequest,
    TrainRequest,
)
from .service import DraftAIAgent


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="draft-ai-agent")
    subparsers = parser.add_subparsers(dest="command", required=True)

    dataset_parser = subparsers.add_parser("dataset")
    dataset_parser.add_argument("--draft-root")
    dataset_parser.add_argument("--output")

    train_parser = subparsers.add_parser("train")
    train_parser.add_argument("--draft-root")
    train_parser.add_argument("--dataset")
    train_parser.add_argument("--model")
    train_parser.add_argument("--no-rebuild", action="store_true")

    analyze_parser = subparsers.add_parser("analyze")
    analyze_parser.add_argument("draft_path")

    plan_parser = subparsers.add_parser("plan")
    plan_parser.add_argument("draft_path")
    plan_parser.add_argument("--style", choices=[style.value for style in StyleId])
    plan_parser.add_argument("--instruction", default="")

    edit_parser = subparsers.add_parser("edit")
    edit_parser.add_argument("draft_path")
    edit_parser.add_argument("--style", choices=[style.value for style in StyleId])
    edit_parser.add_argument("--instruction", default="")
    edit_parser.add_argument("--output")
    edit_parser.add_argument("--dry-run", action="store_true")

    text_sfx_parser = subparsers.add_parser("text-sfx")
    text_sfx_parser.add_argument("draft_path")
    text_sfx_parser.add_argument("--style", choices=[style.value for style in StyleId])
    text_sfx_parser.add_argument("--instruction", default="")
    text_sfx_parser.add_argument("--minimum-confidence", type=float, default=0.05)
    text_sfx_parser.add_argument("--maximum-sfx", type=int)
    text_sfx_parser.add_argument("--output")
    text_sfx_parser.add_argument("--apply", action="store_true")
    mode = text_sfx_parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--decisions", help="JSON quyết định ChatGPT/Codex")
    mode.add_argument("--local", action="store_true", help="Dùng luật local, không suy luận ChatGPT")

    context_parser = subparsers.add_parser("agent-context", help="Xuất toàn bộ text và schema cho ChatGPT/Codex")
    context_parser.add_argument("draft_path")
    context_parser.add_argument("--style", choices=[style.value for style in StyleId])
    context_parser.add_argument("--instruction", default="")
    context_parser.add_argument("--output", help="File JSON ngữ cảnh; bỏ trống để in ra stdout")

    agent_parser = subparsers.add_parser("agent-edit", help="Kiểm tra/áp dụng quyết định do agent tạo, không gọi AI provider")
    agent_parser.add_argument("decisions_file")
    agent_parser.add_argument("--apply", action="store_true", help="Tạo clone; mặc định chỉ xem kế hoạch")
    agent_parser.add_argument("--output", help="Thư mục clone")
    agent_parser.add_argument("--maximum-sfx", type=int)

    subparsers.add_parser("styles")
    drafts_parser = subparsers.add_parser("drafts")
    drafts_parser.add_argument("--draft-root")

    subparsers.add_parser("status")
    subparsers.add_parser("capabilities", help="Hợp đồng tool cho skill: phân biệt API CapCut và adapter Desktop")
    job_create = subparsers.add_parser("job-create", help="Tạo tác vụ từ lệnh chat; không sửa draft")
    job_create.add_argument("draft", help="Tên thư mục chính xác hoặc đường dẫn draft")
    job_create.add_argument("--style", choices=[style.value for style in StyleId], required=True)
    job_create.add_argument("--instruction", default="")
    job_create.add_argument("--output", help="Đường dẫn thư mục clone mới, chưa tồn tại")
    subparsers.add_parser("job-list", help="Theo dõi tác vụ do ChatGPT điều phối")
    for name in ("job-context", "job-show", "job-apply"):
        command = subparsers.add_parser(name)
        command.add_argument("job_id")
        if name == "job-show":
            command.add_argument("--artifact", choices=["context.json", "preview.json", "result.json"])
    decide = subparsers.add_parser("job-decide", help="Agent nộp quyết định và kiểm tra kế hoạch; chưa ghi clone")
    decide.add_argument("job_id")
    decide.add_argument("decisions_file")
    resolve = subparsers.add_parser("job-resolve-materials", help="Đối chiếu mã API với tài nguyên Desktop thực sự sử dụng được")
    resolve.add_argument("job_id")
    resolve.add_argument("type", choices=[kind.value for kind in MaterialType])
    resolve.add_argument("resource_ids", nargs="+")
    materials_parser = subparsers.add_parser("materials", help="Xem metadata CapCut đã nhập; không gọi mạng")
    materials_parser.add_argument("--type", choices=[kind.value for kind in MaterialType])
    materials_parser.add_argument("--query", default="")
    materials_parser.add_argument("--limit", type=int, default=100)
    import_parser = subparsers.add_parser("materials-import", help="Nhập JSON kết quả search_capcut_material")
    import_parser.add_argument("json_file")
    import_parser.add_argument("--type", choices=[kind.value for kind in MaterialType], help="Loại tài nguyên nếu JSON chỉ có items")
    review_parser = subparsers.add_parser("materials-review", help="Lưu sở thích; không đánh dấu đã nghe/xem")
    review_parser.add_argument("type", choices=[kind.value for kind in MaterialType])
    review_parser.add_argument("resource_id")
    review_parser.add_argument("--decision", choices=["approved", "rejected", "unreviewed"], required=True)
    review_parser.add_argument("--note", default="")
    review_parser.add_argument("--tag", action="append", default=[])
    subparsers.add_parser("serve")
    from .workflow_cli import COMMANDS, register_commands, run_command
    register_commands(subparsers)
    args = parser.parse_args()
    agent = DraftAIAgent()

    if args.command == "serve":
        from .api import run

        run()
        return
    if args.command in COMMANDS:
        result = run_command(args, agent)
    elif args.command.startswith("job-"):
        jobs = AgentJobs(agent)
        if args.command == "job-create":
            result = jobs.create(JobCreateRequest(draft=args.draft, style_id=args.style, instruction=args.instruction, output_path=args.output))
        elif args.command == "job-list":
            result = [job.model_dump(mode="json") for job in jobs.store.list()]
        elif args.command == "job-context":
            result = jobs.context(args.job_id)
        elif args.command == "job-decide":
            bundle = AgentDecisionBundle.model_validate_json(Path(args.decisions_file).read_text(encoding="utf-8-sig"))
            result = jobs.decide(args.job_id, bundle)
        elif args.command == "job-apply":
            result = jobs.apply(args.job_id)
        elif args.command == "job-resolve-materials":
            result = jobs.resolve_materials(args.job_id, MaterialType(args.type), args.resource_ids)
        elif args.artifact:
            result = jobs.store.read_artifact(args.job_id, args.artifact)
        else:
            result = {"job": jobs.store.get(args.job_id).model_dump(mode="json"), "events": jobs.store.events(args.job_id)}
    elif args.command == "capabilities":
        result = capabilities()
    elif args.command == "materials":
        result = agent.list_materials(MaterialType(args.type) if args.type else None, args.query, args.limit)
    elif args.command == "materials-import":
        result = agent.import_materials(load_import_file(Path(args.json_file), MaterialType(args.type) if args.type else None))
    elif args.command == "materials-review":
        result = agent.review_material(MaterialType(args.type), args.resource_id, MaterialReviewRequest(
            decision=args.decision, note=args.note, tags=args.tag,
        ))
    elif args.command == "styles":
        from .style_configuration import ProfileStore
        profiles = ProfileStore(agent.settings.artifact_dir)
        result = {style.value: profiles.get(style) for style in StyleId}
    elif args.command == "drafts":
        result = [{"name": agent.store.display_name(path), "folder_name": path.name, "draft_path": str(path)} for path in agent.store.iter_drafts(args.draft_root or agent.settings.draft_root)]
    elif args.command == "agent-context":
        result = agent.prepare_agent_context(PlanRequest(draft_path=args.draft_path, style_id=args.style, instruction=args.instruction))
        if args.output:
            output = Path(args.output).expanduser().resolve()
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("x", encoding="utf-8") as handle:
                handle.write(result.model_dump_json(indent=2))
            result = {"context_path": str(output), "text_count": len(result.texts)}
    elif args.command == "agent-edit":
        bundle = AgentDecisionBundle.model_validate_json(Path(args.decisions_file).read_text(encoding="utf-8-sig"))
        result = agent.text_sfx(TextSfxAgentRequest(
            draft_path=bundle.source_draft_path, style_id=bundle.style_id,
            instruction=bundle.instruction, agent_decisions=bundle,
            apply=args.apply, output_path=args.output, maximum_sfx=args.maximum_sfx,
        ))
    elif args.command == "dataset":
        result = agent.build_dataset(
            DatasetBuildRequest(draft_root=args.draft_root, output_path=args.output)
        )
    elif args.command == "train":
        result = agent.train(
            TrainRequest(
                draft_root=args.draft_root,
                dataset_path=args.dataset,
                model_path=args.model,
                rebuild_dataset=not args.no_rebuild,
            )
        )
    elif args.command == "analyze":
        result = agent.analyze(args.draft_path)
    elif args.command == "plan":
        result = agent.plan(
            PlanRequest(
                draft_path=args.draft_path,
                style_id=StyleId(args.style) if args.style else None,
                instruction=args.instruction,
            )
        )
    elif args.command == "edit":
        result = agent.edit(
            AgentEditRequest(
                draft_path=args.draft_path,
                style_id=StyleId(args.style) if args.style else None,
                instruction=args.instruction,
                output_path=args.output,
                dry_run=args.dry_run,
            )
        )
    elif args.command == "text-sfx":
        bundle = AgentDecisionBundle.model_validate_json(Path(args.decisions).read_text(encoding="utf-8-sig")) if args.decisions else None
        result = agent.text_sfx(
            TextSfxAgentRequest(
                draft_path=args.draft_path,
                style_id=StyleId(args.style) if args.style else bundle.style_id if bundle else None,
                instruction=args.instruction or (bundle.instruction if bundle else ""),
                minimum_confidence=args.minimum_confidence,
                maximum_sfx=args.maximum_sfx,
                apply=args.apply,
                output_path=args.output,
                agent_decisions=bundle,
                execution_mode="agent" if bundle else "local",
            )
        )
    else:
        result = agent.status()
    print(json.dumps(result.model_dump(mode="json") if hasattr(result, "model_dump") else result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
