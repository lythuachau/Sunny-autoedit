from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from pydantic import ValidationError

from draft_ai_agent.draft_store import DraftStore

from .draft_broll import (
    MAX_LOCAL_SOURCE,
    clip_index,
    local_attestation,
    workbench_stock,
)
from .draft_broll_vision import BrollVisionError
from .draft_revisions import (
    BrollLocalReplace,
    BrollReplace,
    CapCutCopy,
    CaptionSave,
    SceneCommand,
    SceneReview,
)
from .media import probe_media
from .product_scope import library_index
from .project import ProjectT
from .timeline import (
    JOB_ID,
    TimelineError,
    TimelineMedia,
    Timelines,
    TimelineScope,
    read_record,
    scoped_file,
)
from .timeline_http import authorize, respond
from .validation import _resolve_draft_media_path
from .visual_models import RegisteredMedia

ASSETS = frozenset(
    {
        "editor_draft_workspace.js",
        "timeline_preview.css",
        "editor_preview_model.js",
        "editor_preview_canvas.js",
        "timeline_model.js",
        "timeline_media.js",
        "timeline_resources.js",
        "timeline_canvas.js",
        "timeline_captions.js",
        "timeline_caption_editor.js",
        "timeline_pointer.js",
        "timeline_view.js",
        "timeline_player.js",
    }
)
REVISIONS_API = "/api/editor/draft/"


def bundled_track_source(
    job, job_root: Path, track_name: str, group: str
) -> tuple[Path, Path]:
    draft = Path(job.working_project_path or job.project_path)
    scoped_file(draft / "draft_content.json", job_root)
    store = DraftStore()
    document = scoped_file(store.resolve_content_path(draft), draft)
    native = read_record(document, draft)
    ids = {
        seg["material_id"]
        for track in native["tracks"]
        if track.get("name") == track_name
        for seg in track["segments"]
    }
    paths = {
        _resolve_draft_media_path(mat["path"], draft)
        for mat in native["materials"][group]
        if mat["id"] in ids
    }
    if len(paths) != 1:
        raise TimelineError(
            "DRAFT_BUNDLE_MEDIA",
            f"Lớp {track_name} chưa có đúng một nguồn đã đóng gói.",
        )
    root = draft / "assets"
    return scoped_file(next(iter(paths)), root), root


def scope_for_job(jobs, job, plan) -> TimelineScope:
    request = jobs.request(job.batch_id)
    if request.script_mode != "package" or not job.content_id:
        raise TimelineError(
            "DRAFT_SCOPE", "Bàn dựng chỉ mở hồ sơ đã gắn với Project T."
        )
    project = ProjectT(request.project_root)
    packet = project.content(job.content_id)
    scope = plan.product_scope or {}
    if (
        scope.get("content_id") != job.content_id
        or scope.get("script_hash") != packet["script_hash"]
    ):
        raise TimelineError("DRAFT_SCOPE", "Nháp không còn khớp hồ sơ và kịch bản.")
    _, stock = workbench_stock(project, packet)
    inventory_revision = scope.get("inventory_revision", "")
    if not isinstance(inventory_revision, str) or not re.fullmatch(
        r"[a-f0-9]{64}", inventory_revision
    ):
        raise TimelineError(
            "DRAFT_SCOPE", "Bài dựng không có phiên bản danh mục đã chốt."
        )

    job_root = jobs.base.folder(job.job_id).resolve(strict=True)
    indexed = {
        item["sha256"]: Path(item["path"]).resolve()
        for item in stock["items"]
        if item.get("file_stamp")
    }
    bindings = {}

    def add(
        kind: str, sha: str, path: str, root: Path, duration: int | None = None
    ) -> None:
        path = scoped_file(Path(path), root)
        key = (kind, sha)
        known = bindings.get(key)
        if known is not None:
            if path != known.path or duration != known.media.duration_us:
                raise TimelineError(
                    "DRAFT_MEDIA", "Cùng mã media đang có hai đường dẫn khác nhau."
                )
            return
        media = RegisteredMedia(
            media_id=f"m_{kind[0]}_{sha}", sha256=sha, kind=kind, duration_us=duration
        )
        bindings[key] = TimelineMedia(media, path, root)

    for shot in plan.shots:
        asset = shot.asset
        path = Path(asset.path).resolve(strict=True)
        if path.is_relative_to(job_root):
            root = job_root
        elif indexed.get(asset.sha256) == path:
            root = project.broll
        else:
            raise TimelineError(
                "DRAFT_MEDIA", "Có cảnh dùng nguồn nằm ngoài kho đã đăng ký với hồ sơ."
            )
        add("video", asset.sha256, asset.path, root, asset.duration_us)

    audio = plan.audio
    if (
        audio.source_hash != packet["audio_hash"]
        or Path(audio.source_path).resolve() != Path(packet["audio_path"]).resolve()
    ):
        raise TimelineError("DRAFT_AUDIO", "Voice của draft khác hồ sơ đang chọn.")
    add(
        "audio",
        audio.source_hash,
        audio.source_path,
        project.voice,
        audio.original_duration_us,
    )
    if plan.music_mode != "none":
        music = Path(plan.music_path)
        root = next(
            (
                where
                for where in (job_root, project.root)
                if music.resolve().is_relative_to(where)
            ),
            None,
        )
        if root is None:
            music, root = bundled_track_source(job, job_root, "Music", "audios")
        item = probe_media(scoped_file(music, root))
        add("audio", plan.music_hash, str(music), root, item.duration_us)
    configuration = jobs.effective_configuration(job)
    logo = (
        configuration.automation.presentation.logo
        if configuration and configuration.automation
        else None
    )
    if logo and logo.enabled:
        path = Path(logo.path)
        root = next(
            (
                where
                for where in (job_root, project.root)
                if path.resolve().is_relative_to(where)
            ),
            None,
        )
        if root is None:
            path, root = bundled_track_source(job, job_root, "Logo", "videos")
        add("image", logo.sha256, str(path), root)
    return TimelineScope(inventory_revision, tuple(bindings.values()))


def bind_workspace(studio) -> Timelines:
    return Timelines(
        studio.jobs,
        lambda job, plan: scope_for_job(studio.jobs, job, plan),
        device_id=studio.runtime_identity["device_id"],
        instance=studio.instance,
    )


def draft_library(service, job_id: str, query: str) -> dict:
    params = parse_qs(query, max_num_fields=3, keep_blank_values=True)
    context, term, page = (params.get(k, [""])[0] for k in ("context", "q", "page"))
    if (
        not re.fullmatch(r"[a-f0-9]{64}", context)
        or len(term) > 120
        or not re.fullmatch(r"[0-9]{1,4}", page)
    ):
        raise TimelineError("DRAFT_LIBRARY_QUERY", "Bộ lọc nguồn chưa hợp lệ.", 400)
    source, *_ = service._state(job_id, context)
    project = ProjectT(service.timelines.jobs.request(source.job.batch_id).project_root)
    packet = project.content(source.job.content_id)
    _, stock = workbench_stock(project, packet)
    items = library_index(project, {}, {"inventory": stock})["items"]

    def key(value: str) -> str:
        return "".join(
            c
            for c in unicodedata.normalize("NFKD", value.casefold().replace("đ", "d"))
            if not unicodedata.combining(c)
        )

    tokens = key(term).split()
    rows = []
    for row in items:
        label = " · ".join(
            filter(
                None, [row["product_name"], row["variant"], row["color"], row["other"]]
            )
        )
        index = key(
            " ".join(
                [row["file_name"], label, *row["sku_ids"], *row["attributes"].values()]
            )
        )
        if not all(t in index for t in tokens):
            continue
        fields = {"project_root": str(project.root), "source_hash": row["sha256"]}
        rows.append(
            {
                "source_hash": row["sha256"],
                "name": row["file_name"],
                "label": label,
                "thumbnail": "/api/editor/sources/thumbnail?" + urlencode(fields),
                "preview_fields": fields,
            }
        )
    offset = int(page) * 12
    return {
        "ok": True,
        "items": rows[offset : offset + 12],
        "has_next": offset + 12 < len(rows),
        "total": len(rows),
    }


def handle_workspace(studio, handler) -> bool:
    path = urlsplit(handler.path).path
    if not path.startswith(("/editor/draft/", "/ui/draft-workspace/")):
        return False
    try:
        authorize(studio, handler)
        if studio.mode != "editor-local" or studio.timelines is None:
            raise TimelineError(
                "DRAFT_LOCAL_ONLY", "Bàn dựng thử chỉ bật trên Editor của PC này.", 403
            )
        if path.startswith("/editor/draft/"):
            if not JOB_ID.fullmatch(path.removeprefix("/editor/draft/")):
                raise TimelineError("DRAFT_ID", "Mã bản dựng không hợp lệ.", 404)
            handler._send_html(studio.workspace / "ui/editor_draft_workspace.html")
        else:
            name = path.removeprefix("/ui/draft-workspace/")
            if name not in ASSETS:
                raise TimelineError("DRAFT_ASSET", "Không có tài nguyên này.", 404)
            handler._send_file(studio.workspace / "ui" / name)
    except TimelineError as exc:
        respond(handler, exc.status, {"ok": False, "code": exc.code, "error": str(exc)})
    return True


def handle_draft_revisions(studio, handler) -> None:
    parsed = urlsplit(handler.path)
    match = re.fullmatch(
        r"([a-f0-9]{32})/(captions|scenes|capcut|replace|undo|sources|local-source)",
        parsed.path.removeprefix(REVISIONS_API),
    )
    try:
        authorize(studio, handler)
        service = studio.draft_revisions
        if studio.mode != "editor-local" or service is None:
            raise TimelineError(
                "DRAFT_LOCAL_ONLY", "Mở Bài dựng trên Editor của PC này.", 403
            )
        if match is None:
            raise TimelineError("DRAFT_NOT_FOUND", "Không có thao tác này.", 404)
        job_id, action = match.groups()
        if action == "local-source":
            respond(
                handler,
                200,
                handle_local_source(service, handler, job_id, parsed.query),
            )
            return
        if action == "sources":
            if handler.command != "GET":
                raise TimelineError("DRAFT_METHOD", "Kho video chỉ đọc ở đây.", 405)
            respond(handler, 200, draft_library(service, job_id, parsed.query))
            return
        if handler.command == "GET":
            if action in {"capcut", "replace", "undo"}:
                raise TimelineError(
                    "DRAFT_METHOD", "Thực hiện từ nút trong Bài dựng.", 405
                )
            context = re.fullmatch(r"context=([a-f0-9]{64})", parsed.query)
            if context is None:
                raise TimelineError(
                    "DRAFT_CONTEXT", "Tải lại bài dựng trước khi sửa.", 400
                )
            result = service.status(job_id, context[1])
        else:
            lengths = handler.headers.get_all("Content-Length", [])
            if (
                parsed.query
                or len(lengths) != 1
                or not re.fullmatch(r"[0-9]{1,4}", lengths[0])
                or not 0 < int(lengths[0]) <= 8192
                or handler.headers.get("Transfer-Encoding")
                or handler.headers.get_content_type() != "application/json"
            ):
                handler.close_connection = True
                raise TimelineError("DRAFT_REQUEST", "Yêu cầu lưu chưa hợp lệ.", 400)
            handler.connection.settimeout(10)
            body = handler.rfile.read(int(lengths[0]))
            if action == "captions":
                result = service.save(job_id, CaptionSave.model_validate_json(body))
            elif action == "scenes":
                result = service.review_scene(
                    job_id, SceneReview.model_validate_json(body)
                )
            elif action in {"replace", "undo"}:
                model = BrollReplace if action == "replace" else SceneCommand
                result = service.update_broll(job_id, model.model_validate_json(body))
            else:
                result = service.open_in_capcut(
                    job_id, CapCutCopy.model_validate_json(body)
                )
        respond(handler, 200, result)
    except TimelineError as exc:
        respond(handler, exc.status, {"ok": False, "code": exc.code, "error": str(exc)})
    except BrollVisionError as exc:
        respond(
            handler,
            exc.status,
            {
                "ok": False,
                "code": "DRAFT_VISION",
                "error": str(exc),
                "usage": exc.usage,
            },
        )
    except ValidationError:
        respond(
            handler,
            400,
            {
                "ok": False,
                "code": "DRAFT_EDIT_INVALID",
                "error": "Thao tác hoặc phiên bản gửi lên chưa hợp lệ.",
            },
        )
    except FileNotFoundError:
        respond(
            handler,
            404,
            {
                "ok": False,
                "code": "DRAFT_NOT_FOUND",
                "error": "Không tìm thấy bản dựng trên PC này.",
            },
        )
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        respond(
            handler,
            409,
            {
                "ok": False,
                "code": "DRAFT_UNAVAILABLE",
                "error": "Chưa xác minh được bản dựng hoặc vị trí lưu. Bản trước giữ nguyên.",
            },
        )


def handle_local_source(service, handler, job_id: str, query: str) -> dict:
    fields = parse_qs(query, keep_blank_values=True, max_num_fields=7)
    if any(len(value) != 1 for value in fields.values()):
        raise TimelineError(
            "DRAFT_UPLOAD_REQUEST", "Yêu cầu chọn video chưa hợp lệ.", 400
        )
    fields = {key: values[0] for key, values in fields.items()}
    if handler.command == "GET":
        if (
            set(fields) != {"context", "clip_id"}
            or not re.fullmatch(r"[a-f0-9]{64}", fields["context"])
            or not re.fullmatch(r"video_[0-9]{4,6}", fields["clip_id"])
        ):
            raise TimelineError(
                "DRAFT_UPLOAD_REQUEST", "Chọn cảnh trước khi thêm video.", 400
            )
        source, *_ = service._state(job_id, fields["context"])
        attestation = local_attestation(
            service.timelines.jobs,
            source,
            clip_index(fields["clip_id"], source.plan.shots),
        )
        return {
            "ok": True,
            **{
                k: v
                for k, v in attestation.items()
                if k not in {"scope", "catalog_context"}
            },
        }
    handler.close_connection = True
    lengths = handler.headers.get_all("Content-Length", [])
    if (
        len(lengths) != 1
        or not re.fullmatch(r"[0-9]{1,9}", lengths[0])
        or not 0 < int(lengths[0]) <= MAX_LOCAL_SOURCE
        or handler.headers.get("Transfer-Encoding")
        or handler.headers.get_content_type() != "application/octet-stream"
        or not re.fullmatch(r"[0-9]{1,6}", fields.get("revision", ""))
        or fields.get("confirmed") != "true"
    ):
        raise TimelineError(
            "DRAFT_UPLOAD_REQUEST",
            "Chọn và xác nhận một video MP4, MOV hoặc WebM tối đa 512 MB.",
            400,
        )
    command = BrollLocalReplace.model_validate(
        fields
        | {
            "revision": int(fields["revision"]),
            "confirmed": True,
        }
    )
    handler.connection.settimeout(30)
    return service.update_broll(
        job_id, command, upload=handler.rfile, size=int(lengths[0])
    )
