from __future__ import annotations

import argparse
import json
import time
from html import escape
from pathlib import Path

from core.jewelry.codex_candidates import CodexCandidateRanker
from core.jewelry.scene_candidates import (
    CandidateRequest,
    CandidateService,
    PreparedCandidates,
    ScopeSnapshot,
    SemanticReply,
    semantic_payload,
)
from core.jewelry.vision import SourceRegistry, write_json
from core.jewelry.visual_memory import VisionMemoryClient, VisionMemoryStore
from core.jewelry.visual_models import RegisteredMedia, VisionInput


def load_context(folder: Path) -> CandidateService:
    context = json.loads((folder / "context.json").read_text(encoding="utf-8"))
    registry = SourceRegistry()
    for item in context["sources"]:
        registry.register(
            RegisteredMedia.model_validate(item["media"]),
            Path(item["path"]),
            Path(item["root"]),
        )
    client = VisionMemoryClient(
        VisionMemoryStore(Path(context["shared"])),
        folder / "memory-cache",
        "t07_preview",
    )
    inputs = [
        VisionInput.model_validate_json(json.dumps(item))
        for item in context["memory_inputs"]
    ]

    def snapshot():
        return ScopeSnapshot(
            **json.loads((folder / "snapshot.json").read_text(encoding="utf-8"))
        )

    def memories(digest):
        return [
            reused
            for item in inputs
            if item.source.media.sha256 == digest
            if (reused := client.pull(item)) is not None
        ]

    return CandidateService(registry, snapshot, memories)


def prepare(folder: Path) -> dict:
    service = load_context(folder)
    request = CandidateRequest.model_validate_json(
        (folder / "request.json").read_bytes()
    )
    prepared = service.prepare(request, time.monotonic() + 60)
    write_json(folder / "prepared.json", prepared.model_dump(mode="json"))
    if prepared.candidates:
        write_json(folder / "payload-preview.json", semantic_payload(prepared))
    else:
        result = service.empty_result(prepared, time.monotonic() + 60)
        write_json(folder / "result.json", result.model_dump(mode="json"))
    return {
        "input_fingerprint": prepared.fingerprint(),
        "candidates": len(prepared.candidates),
        "analysis_required": prepared.analysis_required,
        "new_ai_invocations": 0,
    }


def analyze(folder: Path, executable: Path, approved_input: str) -> dict:
    service = load_context(folder)
    prepared = PreparedCandidates.model_validate_json(
        (folder / "prepared.json").read_bytes()
    )
    if prepared.fingerprint() != approved_input:
        raise ValueError("Hash được duyệt không khớp lượt chuẩn bị.")
    if (
        service.prepare(prepared.request, time.monotonic() + 60).fingerprint()
        != approved_input
    ):
        raise ValueError("Đầu vào đã đổi trước khi gọi AI; cần kiểm tra lại.")
    approval = json.loads((folder / "approval.json").read_text(encoding="utf-8")) | {
        "approved_input": approved_input
    }
    receipt = CodexCandidateRanker(executable, model=approval["model"]).rank_once(
        prepared, folder / "live", approval
    )
    if receipt["state"] == "received":
        reply = SemanticReply.model_validate(receipt["reply"])
        result = service.complete(prepared, reply, time.monotonic() + 60)
        write_json(folder / "result.json", result.model_dump(mode="json"))
    return receipt


def render(folder: Path) -> Path:
    prepared = PreparedCandidates.model_validate_json(
        (folder / "prepared.json").read_bytes()
    )
    result_path = folder / "result.json"
    result = (
        json.loads(result_path.read_text(encoding="utf-8"))
        if result_path.is_file()
        else None
    )
    receipt_path = folder / "live" / "receipt.json"
    receipt = (
        json.loads(receipt_path.read_text(encoding="utf-8"))
        if receipt_path.is_file()
        else None
    )
    labels = {
        "direct": "Khớp trực tiếp",
        "supporting": "Minh họa — cần xem lại",
        "unrelated": "Không khớp",
        "insufficient_evidence": "Thiếu bằng chứng",
    }
    cards = []
    for ranked in result["ranked"] if result else []:
        candidate, assessment = ranked["candidate"], ranked["assessment"]
        window = candidate["source"]["range"]
        cards.append(
            f'<article class="candidate"><span class="tag">{labels[assessment["fit"]]}</span>'
            f"<h3>V01 · {window['start_us'] / 1e6:g}–{window['end_us'] / 1e6:g} giây</h3>"
            f"<p>{escape(assessment['rationale'])}</p>"
            "<small>Đề xuất AI, chưa phải duyệt cảnh của anh.</small></article>"
        )
    if not cards:
        cards.append(
            '<article class="candidate"><h3>Chưa có cảnh đạt yêu cầu</h3><p>Không dùng cảnh ngẫu nhiên để lấp chỗ trống.</p></article>'
        )
    rejected = "".join(
        f"<li>{escape(part['reason'])}</li>"
        for part in (result or prepared.model_dump())["rejected"]
    )
    images = (
        "".join(
            f'<figure><img src="assets/frame_{i:02d}.jpg" alt="Khung bằng chứng {i}" loading="lazy"><figcaption>Ảnh {i} · {frame.source_time_us / 1e6:.3f}s</figcaption></figure>'
            for i, frame in enumerate(prepared.evidence[0].observation.input.frames, 1)
        )
        if prepared.evidence
        else ""
    )
    usage = receipt.get("usage") if receipt else None
    stats = (
        f"{receipt['elapsed_seconds']:g} giây · 1 lượt · 0 ảnh/video gửi mới"
        if receipt
        else "Chưa gọi AI"
    )
    tokens = (
        f"{usage['input_tokens']} token vào / {usage['output_tokens']} token ra"
        if usage
        else "Mức dùng: chưa có số liệu từ dịch vụ"
    )
    observation_text = (
        prepared.evidence[0].observation.reply.summary
        if prepared.evidence
        else "Chưa có quan sát"
    )
    html = f"""<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>T07 · Sunny Gems</title><style>
:root{{color-scheme:dark;font-family:system-ui,sans-serif;color:#e6edf4;background:#081724}}*{{box-sizing:border-box}}body{{margin:0;padding:28px;line-height:1.55}}main{{max-width:1120px;margin:auto}}header{{display:flex;align-items:center;justify-content:space-between;gap:20px}}h1{{font-size:26px;margin:5px 0}}h2{{font-size:19px}}h3{{font-size:16px}}p{{margin:10px 0}}small,.muted{{color:#acc0d0}}.tag{{display:inline-block;padding:5px 10px;border:1px solid #d6b975;border-radius:20px;color:#edd39c;font-size:12px}}.panel,.candidate{{background:#112b3d;border:1px solid #375063;border-radius:16px;padding:22px;margin-top:18px}}.grid{{display:grid;grid-template-columns:330px 1fr;gap:20px}}.candidate{{margin:12px 0;background:#0d2233;padding:17px}}video{{width:100%;max-height:430px;background:#071019;border-radius:12px}}blockquote{{margin:16px 0;padding:8px 16px;border-left:3px solid #d6b975;font-size:18px}}.images{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}figure{{margin:0}}img{{width:100%;border-radius:8px}}figcaption{{font-size:12px;color:#acc0d0}}summary{{cursor:pointer;padding:8px 0}}a{{color:#efd497}}.notice{{border-left:3px solid #d6b975;padding:8px 14px}}@media(max-width:720px){{body{{padding:14px}}.grid{{grid-template-columns:1fr}}header{{align-items:flex-start;flex-direction:column}}.images{{grid-template-columns:repeat(2,1fr)}}}}
</style><main><header><div><small>SUNNY GEMS / BẢN THỬ T07</small><h1>Chọn cảnh theo lời</h1></div><span class="tag">Chưa thay Editor chính</span></header>
<section class="panel"><h2>Câu BNQ VIP đang đối chiếu</h2><blockquote>{escape(prepared.request.voice.text)}</blockquote>
<p class="notice">Script và quan sát là dữ liệu thật đã duyệt. Thời lượng cảnh 3,8 giây là mốc thử T07, <b>chưa căn theo audio</b>; chưa dựng cả bài.</p></section>
<section class="grid"><div class="panel"><h2>V01 · giây 5–9</h2><video controls preload="metadata" playsinline src="assets/clip.mp4"></video><p class="muted">Bản xem cơ bản 12fps từ mẫu V01 đã duyệt giây 5–9; không phát hiệu ứng CapCut.</p><h3>Quan sát T04 đã duyệt</h3><p>{escape(observation_text)}</p></div>
<div class="panel"><h2>Đề xuất sau khi lọc nguồn</h2>{"".join(cards)}<details><summary>Nguồn bị loại / lý do</summary><ul>{rejected}</ul></details></div></section>
<section class="panel"><h2>Đối chiếu cách chọn cũ</h2><p>Cùng bộ dữ liệu và khóa SKU/VIP của T01: chỉ V01 đủ nhãn xác nhận. Cách cũ chọn theo metadata; T07 đối chiếu thêm hình đã đọc với câu voice và nêu phần cần xem lại.</p><p class="muted">Chưa có nhiều nguồn hợp lệ để đo cảnh nào tốt hơn; không dùng timeline cũ của bài khác làm baseline BNQ.</p></section>
<details class="panel"><summary>6 ảnh bằng chứng và kiểm chứng</summary><div class="images">{images}</div><p>{escape(stats)}<br>{escape(tokens)} · Credit thực tế: dịch vụ không báo.</p><p><a href="verification.json">Kết quả kiểm tra</a> · <a href="result.json">Đề xuất có cấu trúc</a></p><p class="muted">T07 chỉ đề xuất, không ghi lên catalog làm việc, không tạo draft và không gọi lại AI khi mở/F5 trang.</p></details></main></html>"""
    target = folder / "review.html"
    target.write_text(html, encoding="utf-8")
    return target


def create_review_app(folder: Path, port: int):
    from fastapi import FastAPI, HTTPException, Request
    from fastapi.responses import FileResponse, JSONResponse, Response
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    folder = folder.resolve(strict=True)
    paths = {
        "": folder / "review.html",
        "verification.json": folder / "verification.json",
        "result.json": folder / "result.json",
        "assets/clip.mp4": folder / "assets/clip.mp4",
    }
    paths.update(
        {
            f"assets/frame_{i:02d}.jpg": folder / "assets" / f"frame_{i:02d}.jpg"
            for i in range(1, 7)
        }
    )
    allowed_origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def headers(request: Request, call_next):
        if (
            str(request.base_url).rstrip("/") not in allowed_origins
            or request.headers.get("origin", str(request.base_url).rstrip("/"))
            not in allowed_origins
        ):
            return JSONResponse(
                {"detail": "Chỉ xem từ trang thử trên PC này."}, status_code=403
            )
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; media-src 'self'; frame-ancestors 'none'; base-uri 'none'",
            }
        )
        return response

    @app.get("/{path:path}")
    def artifact(path: str):
        if path == "favicon.ico":
            return Response(status_code=204)
        target = paths.get(path)
        if (
            target is None
            or not target.is_file()
            or not target.resolve().is_relative_to(folder)
        ):
            raise HTTPException(404, "Không có tệp xem này.")
        return FileResponse(target)

    return app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "analyze", "render", "serve"])
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--codex-exe", type=Path)
    parser.add_argument("--approve-input")
    parser.add_argument("--port", type=int, default=18887)
    args = parser.parse_args()
    folder = args.folder.resolve(strict=True)
    if args.action == "prepare":
        print(json.dumps(prepare(folder), ensure_ascii=False))
    elif args.action == "analyze":
        if args.codex_exe is None or args.approve_input is None:
            parser.error(
                "analyze cần Codex native và đúng input fingerprint được duyệt"
            )
        receipt = analyze(folder, args.codex_exe, args.approve_input)
        print(
            json.dumps(
                {
                    key: receipt.get(key)
                    for key in (
                        "state",
                        "failure",
                        "elapsed_seconds",
                        "usage",
                        "invocations_used",
                    )
                },
                ensure_ascii=False,
            )
        )
    elif args.action == "render":
        print(render(folder))
    else:
        import uvicorn

        uvicorn.run(
            create_review_app(folder, args.port), host="127.0.0.1", port=args.port
        )


if __name__ == "__main__":
    main()
