from __future__ import annotations

import argparse
import json
from pathlib import Path

from .jobs import JewelryJobs
from .media import input_path
from .models import JewelryPlan, JewelryRequest, PCReview, ScriptReview
from .preset_imports import PresetImports, PresetRecognition
from .scripts import read_script_rows
from .settings import ConfigurationStore
from .sheets import SheetSnapshot
from .workflow import analyze_source, preflight


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Dựng trang sức: phân tích trước, không tự xuất"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preflight")
    dashboard = commands.add_parser("dashboard")
    dashboard.add_argument("--store", type=Path)
    dashboard.add_argument(
        "--role",
        choices=("all", "content", "editor"),
        default="all",
        help="Chế độ giao diện riêng biệt: content (UI Đội Content), editor (UI Đội Editor), hoặc all",
    )
    for name in (
        "queue-list",
        "queue-add",
        "queue-run",
        "queue-pause",
        "queue-cancel",
        "queue-config",
    ):
        action = commands.add_parser(name)
        action.add_argument("--store", type=Path, required=True)
        if name == "queue-add":
            action.add_argument("request_file", type=Path)
        elif name == "queue-cancel":
            action.add_argument("identities", nargs="+")
        elif name == "queue-config":
            action.add_argument(
                "--concurrency", type=int, choices=(1, 2, 3), required=True
            )
    for name in (
        "project-init",
        "project-status",
        "project-catalog",
        "submit-content",
        "submit-broll",
        "daily-scan-context",
        "run-daily-scan",
        "submit-daily-scan",
        "taxonomy",
        "add-taxonomy",
        "broll-index",
    ):
        action = commands.add_parser(name)
        action.add_argument("--project-root", required=True)
        if name == "project-catalog":
            action.add_argument("--store", type=Path, required=True)
        if name == "submit-content":
            action.add_argument("audio")
            action.add_argument("--script-file", type=Path, required=True)
            action.add_argument("--date", required=True)
            action.add_argument("--submitted-by", default="")
        if name == "submit-broll":
            action.add_argument("request_file", type=Path)
            action.add_argument("--in-place", action="store_true")
        if name in {"daily-scan-context", "run-daily-scan", "submit-daily-scan"}:
            action.add_argument("--date", required=True)
        if name == "submit-daily-scan":
            action.add_argument("result_file", type=Path)
        if name == "add-taxonomy":
            action.add_argument("--category", required=True)
            action.add_argument("--value", required=True)
            action.add_argument("--code", default="")
    for name in (
        "settings",
        "preset-imports",
        "preset-context",
        "submit-preset",
        "sheet-context",
        "import-sheet",
        "sync-usage",
    ):
        action = commands.add_parser(name)
        action.add_argument("--store", type=Path, required=True)
        if name not in {"settings", "preset-imports"}:
            action.add_argument("identity")
        if name in {"submit-preset", "import-sheet"}:
            action.add_argument("result_file", type=Path)
    for name in (
        "create",
        "jobs",
        "analyze-job",
        "context",
        "catalog-job",
        "inspect-source",
        "review-script",
        "select-product",
        "review-source",
        "learn-mix",
        "set-plan",
        "auto-plan-job",
        "exclude-job",
        "build-job",
        "install-job",
        "verify-pc",
        "request-export",
    ):
        action = commands.add_parser(name)
        action.add_argument("--store", type=Path, required=True)
        if name == "create":
            action.add_argument("request_file", type=Path)
        elif name == "jobs":
            action.add_argument("--batch")
        else:
            action.add_argument("job_id")
            if name in {
                "set-plan",
                "verify-pc",
                "review-script",
                "select-product",
                "review-source",
            }:
                action.add_argument("request_file", type=Path)
            if name == "auto-plan-job":
                action.add_argument("--sku", default="")
            if name == "exclude-job":
                action.add_argument("--reason", required=True)
            if name == "inspect-source":
                action.add_argument("source")
                action.add_argument("--start-us", type=int, required=True)
                action.add_argument("--duration-us", type=int, required=True)
            if name == "build-job":
                action.add_argument("--native-template", type=Path)
            if name == "install-job":
                action.add_argument("--projects-dir", type=Path, required=True)
            if name == "request-export":
                action.add_argument("--message", required=True)
                action.add_argument("--revision", type=int, required=True)
    analyze = commands.add_parser("analyze")
    analyze.add_argument("source")
    analyze.add_argument("--work", type=Path, required=True)
    analyze.add_argument("--allow-external-audio", action="store_true")
    analyze.add_argument("--pilot-without-sheet", default="")
    analyze.add_argument("--script-file", default="")
    analyze.add_argument("--sheet-tab", default="")
    analyze.add_argument("--audio-column", default="audio")
    analyze.add_argument("--script-column", default="script")
    args = parser.parse_args()
    if args.command == "preflight":
        result = preflight()
    elif args.command.startswith("queue-"):
        from .queue import JewelryQueue, QueueRequest

        queue = JewelryQueue(JewelryJobs(args.store.resolve()))
        if args.command == "queue-add":
            raw = json.loads(args.request_file.read_text(encoding="utf-8-sig"))
            if not isinstance(raw, list):
                raise ValueError("Yêu cầu hàng đợi cần danh sách các bước đã chọn")
            result = {
                "queued_ids": queue.add(
                    [QueueRequest.model_validate(row) for row in raw]
                )
            }
        elif args.command == "queue-run":
            result = queue.run()
        elif args.command == "queue-pause":
            queue.pause()
            result = queue.snapshot()
        elif args.command == "queue-cancel":
            result = {"cancelled": queue.cancel(args.identities)}
        elif args.command == "queue-config":
            queue.configure(args.concurrency)
            result = queue.snapshot()
        else:
            result = queue.snapshot()
    elif args.command == "dashboard":
        from ui.jewelry_dashboard import open_dashboard

        open_dashboard(store_root=args.store, role=args.role)
        return 0
    elif args.command == "analyze":
        script = ""
        if args.script_file:
            rows = read_script_rows(
                input_path(args.script_file),
                audio_column=args.audio_column,
                script_column=args.script_column,
                tab=args.sheet_tab,
            )
            key = input_path(args.source).name.casefold()
            if key not in rows:
                raise ValueError("Sheet chưa có hàng ghép chính xác với audio")
            script = rows[key]
        result = analyze_source(
            args.source,
            args.work,
            approved_external=args.allow_external_audio,
            pilot_without_sheet_approval=args.pilot_without_sheet,
            script_text=script,
        )
    elif args.command in {
        "project-init",
        "project-status",
        "project-catalog",
        "submit-content",
        "submit-broll",
        "daily-scan-context",
        "run-daily-scan",
        "submit-daily-scan",
        "taxonomy",
        "add-taxonomy",
        "broll-index",
    }:
        from .project import BrollSubmission, ContentSubmission, ProjectT

        project = ProjectT(args.project_root)
        if args.command == "project-init":
            result = project.initialize()
        elif args.command == "project-status":
            result = project.status()
        elif args.command == "project-catalog":
            from .library import ProjectLibrary

            result = ProjectLibrary(project, args.store.resolve()).catalog()
        elif args.command == "submit-content":
            result = project.submit_content(
                args.audio,
                ContentSubmission(
                    production_date=args.date,
                    script=args.script_file.read_text(encoding="utf-8-sig"),
                    submitted_by=args.submitted_by,
                ),
            )
        elif args.command == "daily-scan-context":
            result = project.daily_scan_context(args.date)
        elif args.command == "run-daily-scan":
            result = project.run_codex_daily_scan(args.date)
        elif args.command == "submit-daily-scan":
            raw = json.loads(args.result_file.read_text(encoding="utf-8-sig"))
            result = project.submit_daily_scan(args.date, raw)
        elif args.command == "taxonomy":
            result = project.taxonomy()
        elif args.command == "add-taxonomy":
            result = project.add_taxonomy_option(
                args.category, args.value, code=args.code
            )
        elif args.command == "broll-index":
            result = project.sync_broll_metadata_index()
        else:
            data = json.loads(args.request_file.read_text(encoding="utf-8-sig"))
            files = data.pop("files")
            result = project.submit_broll(
                files, BrollSubmission.model_validate(data), copy=not args.in_place
            )
    elif args.command == "settings":
        result = ConfigurationStore(args.store).load().model_dump()
    elif args.command in {"preset-imports", "preset-context", "submit-preset"}:
        imports = PresetImports(args.store)
        if args.command == "preset-imports":
            result = imports.list()
        elif args.command == "preset-context":
            result = imports.context(args.identity)
        else:
            result = imports.submit(
                args.identity,
                PresetRecognition.model_validate_json(
                    args.result_file.read_text(encoding="utf-8-sig")
                ),
            )
    elif args.command == "sync-usage":
        result = JewelryJobs(args.store).sync_usage(args.identity)
    elif args.command in {"sheet-context", "import-sheet"}:
        jobs = JewelryJobs(args.store)
        result = (
            jobs.sheet_context(args.identity)
            if args.command == "sheet-context"
            else jobs.import_sheet(
                args.identity,
                SheetSnapshot.model_validate_json(
                    args.result_file.read_text(encoding="utf-8-sig")
                ),
            )
        )
    else:
        jobs = JewelryJobs(args.store)
        if args.command == "create":
            result = jobs.create(
                JewelryRequest.model_validate_json(
                    args.request_file.read_text(encoding="utf-8-sig")
                )
            )
        elif args.command == "jobs":
            result = [j.model_dump() for j in jobs.list(args.batch)]
        elif args.command == "analyze-job":
            result = jobs.analyze(args.job_id).model_dump()
        elif args.command == "context":
            result = jobs.context(args.job_id)
        elif args.command == "learn-mix":
            result = jobs.record_mix(args.job_id)
        elif args.command == "catalog-job":
            result = jobs.catalog_job(args.job_id)
        elif args.command == "select-product":
            from .library import ProductSelection

            result = jobs.select_product(
                args.job_id,
                ProductSelection.model_validate_json(
                    args.request_file.read_text(encoding="utf-8-sig")
                ),
            ).model_dump()
        elif args.command == "review-source":
            from .library import SourceVisualReview

            result = jobs.review_source(
                args.job_id,
                SourceVisualReview.model_validate_json(
                    args.request_file.read_text(encoding="utf-8-sig")
                ),
            )
        elif args.command == "inspect-source":
            from .catalog import inspect_source

            job = jobs.get(args.job_id)
            result = inspect_source(
                jobs.request(job.batch_id).broll_dir,
                args.source,
                jobs.base.folder(job.job_id) / "visual_review",
                start_us=args.start_us,
                duration_us=args.duration_us,
            )
        elif args.command == "review-script":
            result = jobs.review_script(
                args.job_id,
                ScriptReview.model_validate_json(
                    args.request_file.read_text(encoding="utf-8-sig")
                ),
            ).model_dump()
        elif args.command == "set-plan":
            result = jobs.set_plan(
                args.job_id,
                JewelryPlan.model_validate_json(
                    args.request_file.read_text(encoding="utf-8-sig")
                ),
            ).model_dump()
        elif args.command == "auto-plan-job":
            result = jobs.auto_plan_from_metadata(
                args.job_id, sku_id=args.sku
            ).model_dump()
        elif args.command == "exclude-job":
            result = jobs.exclude(args.job_id, args.reason).model_dump()
        elif args.command == "build-job":
            from .draft import ensure_native_template

            tpl = args.native_template or ensure_native_template(args.store.resolve())
            result = jobs.build(args.job_id, tpl).model_dump()
        elif args.command == "install-job":
            result = jobs.install(args.job_id, args.projects_dir).model_dump()
        elif args.command == "verify-pc":
            result = jobs.verify_pc(
                args.job_id,
                PCReview.model_validate_json(
                    args.request_file.read_text(encoding="utf-8-sig")
                ),
            ).model_dump()
        else:
            result = jobs.authorize_export(
                args.job_id, args.message, args.revision
            ).model_dump()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
