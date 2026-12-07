from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from fastapi import Request

from core.jewelry.immutable_folders import FolderConflict, FolderInvalid
from core.jewelry.vision import (
    PreparedVision,
    ProviderResult,
    SourceRegistry,
    VisionExecutionError,
    VisionReadRequest,
    VisionService,
    content_hash,
    remaining_seconds,
    run_owned_process,
    vision_recipe,
    write_json,
)
from core.jewelry.vision_job_runner import VisionJobRunner
from core.jewelry.vision_jobs import VisionJobStore
from core.jewelry.visual_memory import VisionMemoryClient, VisionMemoryStore
from core.jewelry.visual_models import RegisteredMedia, VisionReply


class FixtureProvider:
    execution_mode = "simulation"

    def __init__(
        self, model: str, calls: Path, delay: float = 0, failure: str | None = None
    ):
        if not model.startswith("t06_fixture_") or not 0 <= delay <= 90:
            raise ValueError("Chỉ chạy provider giả lập T06 với giới hạn hữu hạn.")
        self.model = model
        self.calls = calls
        self.delay = delay
        self.failure = failure

    def recipe(self):
        return vision_recipe(self.model)

    def read(self, prepared: PreparedVision, deadline: float) -> ProviderResult:
        self.calls.mkdir(parents=True, exist_ok=True)
        write_json(
            self.calls / f"invocation_{uuid4().hex}.json",
            {
                "mode": "simulation",
                "pid": os.getpid(),
                "key": prepared.input.cache_key(),
                "model": self.model,
                "external_ai_calls": 0,
            },
        )
        if self.delay:
            time.sleep(min(self.delay, remaining_seconds(deadline)))
        remaining_seconds(deadline)
        if self.failure:
            raise VisionExecutionError(self.failure)
        return ProviderResult(
            reply=VisionReply(
                status="insufficient_evidence",
                summary="GIẢ LẬP T06: kiểm điều phối, không kết luận nội dung video.",
                frames=[],
                temporal_evidence="insufficient_evidence",
                limitations=["Nguồn màu kiểm thử; không gọi dịch vụ AI."],
            ),
            usage=None,
            proof={
                "image_hashes": [content_hash(p, deadline) for p in prepared.frames],
                "completed_turns": 1,
                "tool_calls": 0,
            },
        )


def prepare_fixture(output: Path) -> dict:
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    descriptor = output / "fixture.json"
    if descriptor.exists():
        return json.loads(descriptor.read_text(encoding="utf-8"))
    video = output / "fixture.mp4"
    code, _, _ = run_owned_process(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-n",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=240x320:rate=30:duration=2",
            "-an",
            "-c:v",
            "mpeg4",
            "-q:v",
            "6",
            str(video),
        ],
        deadline=time.monotonic() + 30,
    )
    if code:
        raise ValueError("Chưa tạo được video kiểm thử cục bộ.")
    media = RegisteredMedia(
        media_id="t06_synthetic",
        kind="video",
        duration_us=2_000_000,
        sha256=hashlib.sha256(video.read_bytes()).hexdigest(),
    )
    registry = SourceRegistry()
    registry.register(media, video, output)
    service = VisionService(registry, output / "runs")
    prepared = service.prepare(
        VisionReadRequest(
            media_id=media.media_id,
            source_hash=media.sha256,
            range={"start_us": 0, "end_us": 2_000_000},
        ),
        vision_recipe("t06_fixture_baseline"),
    )
    data = {
        "media": media.model_dump(mode="json"),
        "source": str(video),
        "preparation_id": prepared.preparation_id,
        "external_ai_calls": 0,
    }
    write_json(descriptor, data)
    return data


def fixture_service(output: Path) -> tuple[VisionService, str]:
    data = json.loads((output / "fixture.json").read_text(encoding="utf-8"))
    registry = SourceRegistry()
    registry.register(
        RegisteredMedia.model_validate(data["media"]), Path(data["source"]), output
    )
    return VisionService(registry, output / "runs"), data["preparation_id"]


def run_fixture_worker(args: argparse.Namespace) -> dict:
    service, _ = fixture_service(args.fixture)
    prepared = service.load(args.preparation)
    runner = VisionJobRunner(
        VisionJobStore(args.shared),
        VisionMemoryClient(
            VisionMemoryStore(args.shared), args.local / "cache", args.worker
        ),
        args.local / "outbox",
        args.worker,
    )
    result = runner.run(
        prepared.input.cache_key(),
        service,
        prepared.preparation_id,
        FixtureProvider(prepared.input.recipe.model, args.calls, args.delay),
    )
    return {
        "pid": os.getpid(),
        "key": result.key,
        "phase": result.phase,
        "state": result.task.state,
        "pending_sync": result.pending_sync,
        "external_ai_calls": 0,
    }


def create_review_app(demo_path: Path):
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import HTMLResponse, JSONResponse
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    demo_path = demo_path.resolve(strict=True)
    demo = json.loads(demo_path.read_text(encoding="utf-8"))
    if demo.get("mode") != "simulation" or not 1 <= len(demo["cases"]) <= 10:
        raise ValueError("Trang thử chỉ nhận tối đa 10 tác vụ giả lập đã có.")
    cases = {item["id"]: item for item in demo["cases"]}
    if len(cases) != len(demo["cases"]):
        raise ValueError("Mã ca thử cần duy nhất.")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    nonce = uuid4().hex

    def context(case_id: str):
        item = cases.get(case_id)
        if item is None:
            raise HTTPException(404, "Không có ca thử này.")
        jobs = VisionJobStore(Path(item["shared"]))
        current = jobs.required(item["key"])
        if current.event.grant.mode != "simulation":
            raise FolderInvalid("Trang thử không xử lý tác vụ dịch vụ AI thật.")
        return item, jobs, current

    def view(case_id: str) -> dict:
        item, jobs, current = context(case_id)
        usage = jobs.usage_receipt(current.event.key)
        return {
            "id": case_id,
            "title": item["title"],
            "key": current.event.key,
            "model": current.task.input.recipe.model,
            "phase": current.event.phase,
            "state": current.task.state,
            "revision": current.task.revision,
            "invocations_used": current.task.invocations_used,
            "failure": current.task.failure.model_dump()
            | {"message": current.task.failure.message}
            if current.task.failure
            else None,
            "usage": (usage.usage if usage else current.task.usage).model_dump()
            if usage or current.task.usage
            else None,
            "deadline_at": current.event.deadline_at.isoformat()
            if current.event.deadline_at
            else None,
            "expired": bool(
                current.event.deadline_at
                and datetime.now(UTC) >= current.event.deadline_at
            ),
            "history": [
                {
                    "phase": event.phase,
                    "state": event.task.state,
                    "revision": event.task.revision,
                }
                for event in current.history
            ],
            "mode": "simulation",
            "external_ai_calls": 0,
        }

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            f"default-src 'self'; script-src 'nonce-{nonce}'; "
            "style-src 'unsafe-inline'; connect-src 'self'; "
            "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'"
        )
        return response

    @app.exception_handler(ValueError)
    async def invalid_request(request: Request, error: ValueError):
        status = 409 if isinstance(error, FolderConflict) else 422
        return JSONResponse(
            {
                "detail": (
                    "Dữ liệu xung đột hoặc chưa hợp lệ; chưa ghi đè hay chạy lại."
                )
            },
            status_code=status,
        )

    @app.exception_handler(OSError)
    async def unavailable(request: Request, error: OSError):
        return JSONResponse(
            {
                "detail": (
                    "Chưa đọc/ghi được kho thử. Giữ trạng thái cũ; không tạo lượt mới."
                )
            },
            status_code=503,
        )

    @app.get("/", response_class=HTMLResponse)
    def index():
        template = (
            Path(__file__).resolve().parents[1] / "ui" / "vision_jobs_review.html"
        )
        return template.read_text(encoding="utf-8").replace("__NONCE__", nonce)

    @app.get("/api/demo")
    def overview():
        return {
            "mode": "simulation",
            "external_ai_calls": 0,
            "pid": os.getpid(),
            "cases": [
                {"id": item["id"], "title": item["title"]} for item in cases.values()
            ],
            "checks": demo["checks"],
        }

    @app.get("/api/jobs/{case_id}")
    def status(case_id: str):
        return view(case_id)

    @app.post("/api/jobs/{case_id}/{action}")
    def control(case_id: str, action: str, request: Request):
        if request.headers.get("origin") != str(request.base_url).rstrip("/"):
            raise HTTPException(403, "Cần thao tác từ chính trang thử trên PC này.")
        if action not in {"cancel", "recover"}:
            raise HTTPException(404, "Không có hành động này.")
        item, jobs, _ = context(case_id)
        if action == "cancel":
            jobs.cancel(item["key"])
        else:
            memory = VisionMemoryClient(
                VisionMemoryStore(Path(item["shared"])),
                Path(item["local"]) / "review-cache",
                "t06_review",
            )
            runner = VisionJobRunner(
                jobs, memory, Path(item["local"]) / "review-outbox", "t06_review"
            )
            runner.reconcile(item["key"])
        return view(case_id)

    return app


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Bản thử T06, chỉ có provider giả lập."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    worker = commands.add_parser("worker")
    worker.add_argument("--fixture", type=Path, required=True)
    worker.add_argument("--preparation", required=True)
    worker.add_argument("--shared", type=Path, required=True)
    worker.add_argument("--local", type=Path, required=True)
    worker.add_argument("--worker", required=True)
    worker.add_argument("--calls", type=Path, required=True)
    worker.add_argument("--delay", type=float, default=0)
    serve = commands.add_parser("serve")
    serve.add_argument("--demo", type=Path, required=True)
    serve.add_argument("--port", type=int, choices=[18886], default=18886)
    args = parser.parse_args()
    if args.command == "serve":
        import uvicorn

        uvicorn.run(create_review_app(args.demo), host="127.0.0.1", port=args.port)
    else:
        print(json.dumps(run_fixture_worker(args), ensure_ascii=False))


if __name__ == "__main__":
    main()
