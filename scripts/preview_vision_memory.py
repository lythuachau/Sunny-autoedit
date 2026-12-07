from __future__ import annotations

import argparse
import json
import os
import time
from html import escape
from pathlib import Path
from string import Template

from core.jewelry.vision import SourceRegistry, VisionService, write_json
from core.jewelry.visual_memory import (
    MemoryConflict,
    MemoryInvalid,
    MemoryQuery,
    MemoryUnavailable,
    VisionMemoryClient,
    VisionMemoryStore,
)
from core.jewelry.visual_models import (
    HumanVisionReview,
    RegisteredMedia,
    VisionInput,
    VisionObservation,
    VisionTask,
)


def publish(selection: Path, shared: Path, client_id: str) -> dict:
    data = json.loads(selection.read_text(encoding="utf-8"))
    registry = SourceRegistry()
    media = RegisteredMedia.model_validate(data["media"])
    registry.register(media, Path(data["source_path"]), Path(data["source_root"]))
    service = VisionService(registry, selection.parent / "runs")
    prepared = service.load(data["preparation_id"])
    task = VisionTask.model_validate_json((prepared.folder / "task.json").read_bytes())
    observation = VisionObservation.model_validate_json(
        (prepared.folder / "observation.json").read_bytes()
    )
    review = HumanVisionReview.model_validate_json(
        (selection.parent / "human-review.json").read_bytes()
    )
    task.validate_result(observation)
    review.observation.validate_observation(observation)
    registry.verify(media.media_id, media.sha256, time.monotonic() + 30)
    store = VisionMemoryStore(shared)
    memory = store.publish(task, observation, tuple(prepared.frames), client_id)
    memory = store.append_review(
        prepared.input, review, client_id, memory.revision, memory.fingerprint
    )
    return {
        "input_key": prepared.input.cache_key(),
        "revision": memory.revision,
        "fingerprint": memory.fingerprint,
        "observation": task.result.model_dump(),
        "review_ids": [item.review_id for item in memory.reviews],
        "new_ai_invocations": 0,
    }


def synchronize(args: argparse.Namespace) -> dict:
    request_data = json.loads(args.input.read_text(encoding="utf-8"))
    if args.media_id:
        request_data["source"]["media"]["media_id"] = args.media_id
    client = VisionMemoryClient(VisionMemoryStore(args.shared), args.local, args.client)
    if args.discover:
        query = MemoryQuery.model_validate_json(
            json.dumps({key: request_data[key] for key in ["source", "recipe"]})
        )
        reused = client.find(query)
    else:
        request = VisionInput.model_validate_json(json.dumps(request_data))
        reused = client.pull(request)
    if reused is None:
        raise MemoryInvalid("Chưa có trí nhớ đúng khóa để dùng lại; chưa gọi AI.")
    return {
        "client_id": client.client_id,
        "client_pid": os.getpid(),
        "lookup_without_frame_manifest": args.discover,
        "local_root": str(client.cache.base),
        "task": reused.task.model_dump(mode="json"),
        "revision": reused.memory.revision,
        "fingerprint": reused.memory.fingerprint,
        "synchronized": reused.synchronized,
        "new_ai_invocations": 0,
    }


def render_review(demo_path: Path) -> Path:
    demo = json.loads(demo_path.read_text(encoding="utf-8"))
    root = demo_path.parent.resolve()
    rows = []
    memories = []
    for receipt_name in demo["receipts"]:
        receipt_path = (root / receipt_name).resolve(strict=True)
        if not receipt_path.is_relative_to(root):
            raise MemoryInvalid("Bằng chứng client nằm ngoài vùng thử.")
        data = json.loads(receipt_path.read_text(encoding="utf-8"))
        task = VisionTask.model_validate_json(json.dumps(data["task"]))
        memory = VisionMemoryStore(Path(data["local_root"])).read(task.input)
        if memory is None or memory.fingerprint != data["fingerprint"]:
            raise MemoryInvalid("Cache client chưa khớp bằng chứng đồng bộ.")
        task.validate_result(memory.observation)
        if task.state != "reused" or task.invocations_used or task.usage is not None:
            raise MemoryInvalid("Lượt dùng lại không được mang mức dùng AI mới.")
        rows.append(
            f"<tr><td>{escape(data['client_id'])}</td>"
            f"<td>{escape(task.input.source.media.media_id)}</td>"
            f"<td>{memory.revision}</td><td>Dùng lại · 0 lượt AI mới</td>"
            f'<td><a href="{escape(receipt_name, quote=True)}">Bằng chứng</a></td></tr>'
        )
        memories.append(memory)
    if len(memories) != 2 or memories[0].fingerprint != memories[1].fingerprint:
        raise MemoryInvalid("Hai client chưa dùng chung một phiên bản trí nhớ.")
    memory = memories[-1]
    images = []
    for index, path in enumerate(memory.frames, 1):
        relative = path.resolve(strict=True).relative_to(root).as_posix()
        images.append(
            f'<img src="{escape(relative, quote=True)}" alt="Ảnh bằng chứng {index}">'
        )
    history = []
    for commit in memory.history:
        label = "Lưu quan sát AI gốc" if commit.observation else "Lưu xác nhận riêng"
        history.append(
            f"<li>Phiên bản {commit.revision}: {label} · "
            f"{escape(commit.client_id)}</li>"
        )
    checks = json.loads((root / demo["checks"]).read_text(encoding="utf-8"))
    if checks["failed"] or checks["new_ai_invocations"]:
        raise MemoryInvalid("Kiểm chứng T05 chưa đạt.")
    template = Path(__file__).resolve().parents[1] / "ui" / "vision_memory_review.html"
    html = Template(template.read_text(encoding="utf-8")).substitute(
        rows="".join(rows),
        images="".join(images),
        history="".join(history),
        summary=escape(memory.observation.reply.summary),
        review_state="Đã duyệt"
        if memory.reviews and memory.reviews[-1].verdict == "approved"
        else "Cần xem lại",
        input_key=memory.observation.input.cache_key(),
        fingerprint=memory.fingerprint,
        shared=escape(demo["shared"]),
        checks=checks["passed"],
        checks_file=escape(demo["checks"], quote=True),
    )
    output = root / "review.html"
    output.write_text(html, encoding="utf-8", newline="\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(
        description="T05: kho vision thử riêng; không gọi AI."
    )
    sub = parser.add_subparsers(dest="action", required=True)
    publish_parser = sub.add_parser("publish")
    publish_parser.add_argument("--selection", type=Path, required=True)
    sync_parser = sub.add_parser("sync")
    sync_parser.add_argument("--input", type=Path, required=True)
    sync_parser.add_argument("--local", type=Path, required=True)
    sync_parser.add_argument("--media-id")
    sync_parser.add_argument("--discover", action="store_true")
    for command in (publish_parser, sync_parser):
        command.add_argument("--shared", type=Path, required=True)
        command.add_argument("--client", required=True)
        command.add_argument("--receipt", type=Path, required=True)
    review_parser = sub.add_parser("review")
    review_parser.add_argument("--demo", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "review":
        print(render_review(args.demo.resolve(strict=True)))
        return 0
    result = (
        publish(args.selection.resolve(strict=True), args.shared, args.client)
        if args.action == "publish"
        else synchronize(args)
    )
    write_json(args.receipt, result)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (MemoryConflict, MemoryInvalid, MemoryUnavailable) as error:
        print(str(error))
        raise SystemExit(1) from None
    except (OSError, ValueError, KeyError):
        print("Chưa hoàn tất kiểm chứng trí nhớ; không tự ghi lại hoặc gọi AI.")
        raise SystemExit(1) from None
