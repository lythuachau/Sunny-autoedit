from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from string import Template

from core.jewelry.codex_vision import CodexVisionProvider
from core.jewelry.vision import (
    SourceRegistry,
    VisionApproval,
    VisionExecutionError,
    VisionReadRequest,
    VisionService,
    vision_recipe,
    write_json,
)
from core.jewelry.visual_models import (
    RegisteredMedia,
    VisionLimits,
    VisionObservation,
    VisionTask,
)


def selected_service(selection: Path) -> tuple[VisionService, str]:
    data = json.loads(selection.read_text(encoding="utf-8"))
    registry = SourceRegistry()
    registry.register(
        RegisteredMedia.model_validate(data["media"]),
        Path(data["source_path"]),
        Path(data["source_root"]),
    )
    return VisionService(registry, selection.parent / "runs"), data["preparation_id"]


def render_review(selection: Path) -> Path:
    service, preparation_id = selected_service(selection)
    prepared = service.load(preparation_id)
    root = selection.parent.resolve()
    task_path = prepared.folder / "task.json"
    task = (
        VisionTask.model_validate_json(task_path.read_bytes())
        if task_path.exists()
        else None
    )
    observation = None
    if task is not None and task.state == "ready":
        observation = VisionObservation.model_validate_json(
            (prepared.folder / "observation.json").read_bytes()
        )
        task.validate_result(observation)
    state = f"{len(prepared.frames)} ảnh đã chuẩn bị · chưa gọi AI"
    if task is not None:
        state = (
            task.failure.message
            if task.failure
            else {
                "queued": "Đang chờ chạy; chưa có kết quả AI mới",
                "running": "Đang đọc hình; chưa có kết quả để duyệt",
                "ready": "Đã có phản hồi AI · chưa được người dùng duyệt",
                "reused": "Dùng lại kết quả cũ; không tạo lượt gọi AI mới",
                "cancelled": "Đã dừng lượt xử lý",
            }.get(task.state, "Chưa có kết quả hợp lệ")
        )
    if observation is not None and observation.reply.status == "insufficient_evidence":
        state = "AI báo chưa đủ bằng chứng · chưa coi là đã hiểu nguồn"
    frames = []
    descriptions = (
        {frame.frame_index: frame.description for frame in observation.reply.frames}
        if observation
        else {}
    )
    for index, (path, evidence) in enumerate(
        zip(prepared.frames, prepared.input.frames, strict=True), 1
    ):
        relative = path.relative_to(root).as_posix()
        description = descriptions.get(
            index, "Ảnh local đã kiểm hash và PTS; chưa có quan sát AI mới."
        )
        timestamp = evidence.source_time_us / 1_000_000
        frames.append(
            f"<article><h3>Ảnh {index} · {timestamp:.6f}s</h3>"
            f'<img src="{escape(relative, quote=True)}" alt="Ảnh nguồn số {index}">'
            f"<p>{escape(description)}</p></article>"
        )
    result = (
        "<p>Chưa có kết quả đọc ảnh mới. Không dùng mô tả cũ của T02 "
        "để thay cho lượt T04.</p>"
    )
    if observation:
        result = (
            f"<p>{escape(observation.reply.summary)}</p><ul>"
            + "".join(
                f"<li>Ảnh {change.from_frame} → {change.to_frame}: "
                f"{escape(change.description)}</li>"
                for change in observation.reply.changes
            )
            + "</ul><ul>"
            + "".join(
                f"<li>{escape(note)}</li>" for note in observation.reply.limitations
            )
            + "</ul>"
        )
    data = prepared.input
    template = Path(__file__).resolve().parents[1] / "ui" / "vision_review.html"
    html = Template(template.read_text(encoding="utf-8")).substitute(
        state=escape(state),
        media_id=escape(data.source.media.media_id.upper()),
        source_range=(
            f"{data.source.range.start_us / 1_000_000:g}–"
            f"{data.source.range.end_us / 1_000_000:g}"
        ),
        frame_count=len(data.frames),
        timeout_seconds=task.limits.timeout_seconds if task else 90,
        model=escape(data.recipe.model),
        frames="".join(frames),
        result=result,
        preparation_id=preparation_id,
        input_key=data.cache_key(),
        source_hash=data.source.media.sha256,
        generated_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )
    target = root / "review.html"
    target.write_text(html, encoding="utf-8", newline="\n")
    return target


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Bề mặt thử vision local; không gọi AI khi prepare/review."
    )
    sub = parser.add_subparsers(dest="action", required=True)
    prepare = sub.add_parser("prepare")
    for name in ("source", "source-root", "output"):
        prepare.add_argument(f"--{name}", type=Path, required=True)
    prepare.add_argument("--source-hash", required=True)
    prepare.add_argument("--duration-us", type=int, required=True)
    prepare.add_argument("--start-us", type=int, required=True)
    prepare.add_argument("--end-us", type=int, required=True)
    prepare.add_argument("--image-count", type=int, default=6)
    review = sub.add_parser("review")
    review.add_argument("--selection", type=Path, required=True)
    analyze = sub.add_parser("analyze")
    analyze.add_argument("--selection", type=Path, required=True)
    analyze.add_argument("--codex-exe", type=Path, required=True)
    analyze.add_argument("--approval-id", required=True)
    analyze.add_argument("--approve-input", required=True)
    args = parser.parse_args()
    if args.action == "prepare":
        registry = SourceRegistry()
        media = RegisteredMedia(
            media_id="v01",
            sha256=args.source_hash,
            kind="video",
            duration_us=args.duration_us,
        )
        registry.register(media, args.source, args.source_root)
        service = VisionService(registry, args.output / "runs")
        prepared = service.prepare(
            VisionReadRequest(
                media_id=media.media_id,
                source_hash=media.sha256,
                range={"start_us": args.start_us, "end_us": args.end_us},
                image_count=args.image_count,
            ),
            vision_recipe(),
        )
        selection = service.root.parent / "prepared-selection.json"
        write_json(
            selection,
            {
                "media": media.model_dump(),
                "source_path": str(args.source.resolve()),
                "source_root": str(args.source_root.resolve()),
                "preparation_id": prepared.preparation_id,
                "input_key": prepared.input.cache_key(),
            },
        )
    else:
        selection = args.selection.resolve(strict=True)
    if args.action == "analyze":
        service, preparation_id = selected_service(selection)
        prepared_model = service.load(preparation_id).input.recipe.model
        approval = VisionApproval(
            approval_id=args.approval_id,
            input_key=args.approve_input,
            limits=VisionLimits(),
        )
        task = service.analyze(
            preparation_id,
            CodexVisionProvider(args.codex_exe, model=prepared_model),
            approval,
        )
        render_review(selection)
        print(task.model_dump_json())
        return 0 if task.state == "ready" else 1
    print(render_review(selection))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except VisionExecutionError as error:
        print(error.failure.message)
        raise SystemExit(1) from None
    except (OSError, ValueError, KeyError, TimeoutError):
        print("Chưa hoàn tất bước vision; kiểm tra đầu vào và trạng thái lượt thử.")
        raise SystemExit(1) from None
