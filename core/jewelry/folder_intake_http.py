from __future__ import annotations

import base64
import json
import os
import re
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .source_previews import stream_preview_file
from .timeline_http import authorize, respond

PREFIX = "/api/editor/folder-intake/"
CARDS_PATH = "/api/editor/context-cards"
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
MAX_JSON_BODY = 2 * 1024 * 1024
MAX_REF_UPLOAD = 25 * 1024 * 1024


def _read_json_body(handler, limit: int = MAX_JSON_BODY) -> dict:
    from .workstation_http import _parse_content_length

    length = _parse_content_length(handler.headers)
    if length <= 0:
        return {}
    if length > limit:
        raise ValueError("Dữ liệu gửi lên vượt quá giới hạn cho phép.")
    raw = handler.rfile.read(length).decode("utf-8", errors="replace")
    data = json.loads(raw) if raw.strip() else {}
    if not isinstance(data, dict):
        raise ValueError("Yêu cầu cần dữ liệu JSON dạng object.")
    return data


def _pick_folder_windows(initial: str = "") -> str:
    from .win_dialog import pick_folder_windows

    return pick_folder_windows(
        title="Chọn thư mục bài quay (Audio + B-roll)",
        initial_dir=initial,
        timeout_sec=600,
    )


def _pick_voice_files_windows(initial: str = "") -> list[str]:
    from .win_dialog import pick_files_windows

    return pick_files_windows(
        title="Chọn file Voice / Video ghi âm (.MOV, .MP4, .MP3, .WAV)",
        filetypes=[
            (
                "Voice & Video ghi âm",
                "*.mov *.mp4 *.mp3 *.wav *.m4a *.aac *.ogg *.flac *.m4v *.mkv *.webm",
            ),
            ("Tất cả tệp", "*.*"),
        ],
        initial_dir=initial,
        timeout_sec=600,
    )


def handle_folder_intake(studio, handler, *, post: bool = False) -> bool:
    parsed = urlsplit(handler.path)
    path = parsed.path
    if not path.startswith(PREFIX) and path != CARDS_PATH:
        return False

    try:
        authorize(studio, handler)
        if studio.mode != "editor-local":
            respond(
                handler,
                403,
                {
                    "ok": False,
                    "error": "Chức năng nạp thư mục chỉ hoạt động trên Editor Local của PC này.",
                },
            )
            return True

        intake = studio.folder_intake
        query = parse_qs(parsed.query, keep_blank_values=True)

        if path == CARDS_PATH:
            if post:
                respond(handler, 405, {"ok": False, "error": "Chỉ hỗ trợ GET."})
                return True
            q_str = query.get("q", [""])[0]
            sku_id = query.get("sku_id", [""])[0]
            rel = query.get("relevance", [""])[0]
            limit = max(1, min(300, int(query.get("limit", ["80"])[0] or "80")))
            cards = studio.context_cards.search(
                q_str, sku_id=sku_id, relevance=rel, limit=limit
            )
            respond(
                handler,
                200,
                {
                    "ok": True,
                    "count": len(cards),
                    "items": [
                        c.model_dump(exclude={"histogram"})
                        | {"sheet_url": f"/api/editor/folder-intake/sheet?sha={c.sha256}"}
                        for c in cards
                    ],
                },
            )
            return True

        action = path.removeprefix(PREFIX).strip("/")

        if not post:
            if action == "session":
                sid = query.get("id", [""])[0].strip()
                if not sid:
                    raise ValueError("Thiếu mã phiên kiểm tra thư mục.")
                respond(handler, 200, {"ok": True, "session": intake.get_session(sid)})
                return True
            if action == "sheet":
                sha = query.get("sha", [""])[0].strip().lower()
                if not _SHA256_RE.fullmatch(sha):
                    raise ValueError("Mã ảnh contact-sheet chưa hợp lệ.")
                sheet_file = studio.context_cards.sheet_path(sha)
                if not sheet_file:
                    respond(handler, 404, {"ok": False, "error": "Không tìm thấy contact sheet."})
                    return True
                with sheet_file.open("rb") as stream:
                    stream_preview_file(
                        handler,
                        stream,
                        content_type="image/jpeg",
                        cache_control="private, max-age=86400, immutable",
                    )
                return True
            if action == "nas-sync":
                jid = query.get("id", [""])[0].strip()
                job = studio.nas_syncer.status(jid) if jid else None
                if not job:
                    respond(handler, 404, {"ok": False, "error": "Không tìm thấy tiến trình đồng bộ NAS."})
                    return True
                respond(handler, 200, {"ok": True, "job": job})
                return True
            respond(handler, 404, {"ok": False, "error": "Endpoint không tồn tại."})
            return True

        # POST routes
        if action == "pick-folder":
            data = _read_json_body(handler)
            chosen = _pick_folder_windows(str(data.get("initial") or ""))
            respond(handler, 200, {"ok": True, "folder_path": chosen, "cancelled": not chosen})
            return True

        if action == "pick-voice":
            data = _read_json_body(handler)
            chosen = _pick_voice_files_windows(str(data.get("initial") or ""))
            items: list[dict] = []
            warnings: list[str] = []
            for p_str in chosen:
                try:
                    items.extend(intake.inspect_voice_paths([p_str]))
                except ValueError as exc:
                    warnings.append(str(exc))
            respond(
                handler,
                200,
                {
                    "ok": True,
                    "items": items,
                    "warnings": warnings,
                    "cancelled": not chosen,
                },
            )
            return True

        if action == "inspect-voice":
            data = _read_json_body(handler)
            raw_paths = data.get("paths")
            if not isinstance(raw_paths, list):
                single = str(data.get("path") or "").strip()
                raw_paths = [single] if single else []
            if not raw_paths:
                raise ValueError("Thiếu đường dẫn tệp voice/video để kiểm tra.")
            items = intake.inspect_voice_paths([str(p) for p in raw_paths])
            respond(handler, 200, {"ok": True, "items": items})
            return True

        if action == "scan":
            data = _read_json_body(handler)
            res = intake.scan(
                str(data.get("folder_path") or ""),
                project_root=str(data.get("project_root") or studio.default_project_root),
            )
            respond(handler, 200, res)
            return True

        if action == "upload-ref":
            ctype = (handler.headers.get_content_type() or "").lower()
            if ctype == "application/json":
                data = _read_json_body(handler, limit=MAX_REF_UPLOAD)
                fname = str(data.get("file_name") or "ref.jpg")
                b64 = str(data.get("data_base64") or "")
                raw_bytes = base64.b64decode(b64.split(",", 1)[-1])
                respond(handler, 200, intake.save_uploaded_ref(fname, raw_bytes))
                return True
            from .workstation_http import _parse_content_length

            length = _parse_content_length(handler.headers)
            if not 0 < length <= MAX_REF_UPLOAD:
                raise ValueError("Ảnh/video mẫu phải từ 1 byte đến tối đa 25 MB.")
            raw_bytes = handler.rfile.read(length)
            fname = unquote(handler.headers.get("X-File-Name", "ref.jpg"))
            respond(handler, 200, intake.save_uploaded_ref(fname, raw_bytes))
            return True

        if action == "analyze":
            data = _read_json_body(handler)
            sess = intake.start_analyze(data)
            respond(handler, 200, {"ok": True, "session": sess})
            return True

        if action == "build":
            data = _read_json_body(handler)
            sid = str(data.get("session_id") or "").strip()
            if not sid:
                raise ValueError("Thiếu session_id để dựng bản nháp.")
            res = intake.build_from_storyboard(
                sid,
                beat_overrides=data.get("beat_overrides"),
                rescued_shas=data.get("rescued_shas"),
                custom_note=data.get("custom_note"),
                draft_title=data.get("draft_title"),
                sync_to_nas=bool(data.get("sync_to_nas", True)),
            )
            respond(handler, 200, res)
            return True

        respond(handler, 404, {"ok": False, "error": "Endpoint không tồn tại."})
        return True
    except KeyError as exc:
        respond(handler, 404, {"ok": False, "error": str(exc)})
        return True
    except ValueError as exc:
        respond(handler, 400, {"ok": False, "error": str(exc)})
        return True
    except Exception as exc:
        respond(handler, 500, {"ok": False, "error": str(exc)})
        return True

