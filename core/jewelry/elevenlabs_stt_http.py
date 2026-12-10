"""HTTP router for ElevenLabs Speech-to-Text Draft -> SRT workspace (/api/editor/elevenlabs/*)."""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit

from pydantic import ValidationError

from .credentials import CredentialError
from .elevenlabs_stt import (
    ElevenLabsSttError,
    ElevenLabsSttService,
    discover_drafts_in_folder,
    extract_existing_srt_from_draft,
    inspect_draft_tracks,
)
from .srt_ai_agent import SrtAiAgentError
from .source_previews import stream_preview_file
from .timeline_http import authorize, respond

PREFIX = "/api/editor/elevenlabs/"
MAX_JSON_BODY = 4 * 1024 * 1024


def _get_service(studio) -> ElevenLabsSttService:
    svc = getattr(studio, "elevenlabs_stt", None)
    if svc is None:
        svc = ElevenLabsSttService(studio)
        studio.elevenlabs_stt = svc
    return svc


def _read_json_body(handler, limit: int = MAX_JSON_BODY) -> dict:
    from .workstation_http import _parse_content_length

    length = _parse_content_length(handler.headers)
    if length <= 0:
        return {}
    if length > limit:
        raise ElevenLabsSttError(
            "BODY_TOO_LARGE", "Dữ liệu gửi lên vượt quá giới hạn 4 MB.", 413
        )
    raw = handler.rfile.read(length).decode("utf-8", errors="replace")
    data = json.loads(raw) if raw.strip() else {}
    if not isinstance(data, dict):
        raise ElevenLabsSttError(
            "INVALID_JSON", "Payload phải là JSON object.", 400
        )
    return data


def handle_elevenlabs_stt(studio, handler, *, post: bool = False) -> bool:
    parsed = urlsplit(handler.path)
    path = parsed.path
    if not path.startswith(PREFIX):
        return False

    try:
        authorize(studio, handler)
        if studio.mode == "content-host":
            raise ElevenLabsSttError(
                "EDITOR_REQUIRED",
                "Công cụ ElevenLabs STT cho Draft CapCut chỉ chạy trên Sunny Editor.",
                403,
            )

        svc = _get_service(studio)
        action = path.removeprefix(PREFIX).strip("/")
        query = parse_qs(parsed.query, keep_blank_values=True)

        if not post:
            if action == "bootstrap":
                respond(handler, 200, svc.bootstrap())
                return True
            if action == "quota":
                force_flag = query.get("force", ["0"])[0].strip().lower() in {
                    "1",
                    "true",
                    "yes",
                }
                respond(handler, 200, svc.check_key_and_quota(force=force_flag))
                return True
            if action == "profiles":
                respond(handler, 200, {"ok": True, **svc.profiles.list_profiles()})
                return True
            if action == "prefs":
                respond(
                    handler,
                    200,
                    {"ok": True, "workspace_prefs": svc.load_workspace_prefs()},
                )
                return True
            if action == "job":
                job_id = query.get("job_id", [""])[0].strip()
                if not job_id:
                    raise ElevenLabsSttError("MISSING_JOB_ID", "Thiếu mã job_id.", 400)
                respond(handler, 200, {"ok": True, "job": svc.get_job(job_id)})
                return True
            if action == "preview-audio":
                token = query.get("token", [""])[0].strip()
                audio_file, ctype = svc.resolve_preview_audio(token)
                with audio_file.open("rb") as stream:
                    stream_preview_file(
                        handler,
                        stream,
                        content_type=ctype,
                        cache_control="private, max-age=300",
                    )
                return True
            raise ElevenLabsSttError(
                "NOT_FOUND", f"Không tìm thấy endpoint ElevenLabs STT: {action}", 404
            )

        data = _read_json_body(handler)

        if action == "key/save":
            raw_key = str(data.get("value") or data.get("api_key") or "").strip()
            if not raw_key:
                raise ElevenLabsSttError(
                    "EMPTY_KEY", "Hãy nhập khóa API ElevenLabs trước khi lưu.", 400
                )
            respond(handler, 200, svc.save_key(raw_key))
            return True

        if action == "key/delete":
            respond(handler, 200, svc.delete_key())
            return True

        if action == "openai-key/save":
            raw_key = str(data.get("value") or data.get("api_key") or "").strip()
            if not raw_key:
                raise ElevenLabsSttError(
                    "EMPTY_OPENAI_KEY", "Hãy nhập khóa OpenAI API (sk-...) trước khi lưu.", 400
                )
            respond(handler, 200, svc.save_openai_key(raw_key))
            return True

        if action == "openai-key/delete":
            respond(handler, 200, svc.delete_openai_key())
            return True

        if action == "openai-models/refresh":
            raw_key = str(data.get("value") or data.get("api_key") or "").strip()
            respond(handler, 200, svc.refresh_openai_models(raw_key=raw_key))
            return True

        if action == "prefs/save":
            saved = svc.save_workspace_prefs(data)
            respond(handler, 200, {"ok": True, "workspace_prefs": saved})
            return True

        if action == "ai-review":
            res = svc.run_ai_review_on_srt(data)
            respond(handler, 200, res)
            return True

        if action == "key/check":
            raw_key = str(data.get("value") or data.get("api_key") or "").strip()
            force_flag = bool(data.get("force", True))
            respond(
                handler,
                200,
                svc.check_key_and_quota(raw_key=raw_key, force=force_flag),
            )
            return True

        if action == "profiles/save":
            profile_payload = data.get("profile") if isinstance(data.get("profile"), dict) else data
            set_active = bool(data.get("set_active", True))
            res = svc.profiles.save_profile(profile_payload, set_active=set_active)
            respond(
                handler,
                200,
                {
                    "ok": True,
                    **res,
                    "message": f"Đã lưu Profile '{res['profile']['name']}'!",
                },
            )
            return True

        if action == "profiles/select":
            pid = str(data.get("profile_id") or "").strip()
            res = svc.profiles.select_profile(pid)
            respond(handler, 200, {"ok": True, **res})
            return True

        if action == "profiles/delete":
            pid = str(data.get("profile_id") or "").strip()
            res = svc.profiles.delete_profile(pid)
            respond(
                handler,
                200,
                {"ok": True, **res, "message": "Đã xóa Profile ElevenLabs."},
            )
            return True

        if action == "drafts/pick":
            respond(handler, 200, svc.pick_draft_folder())
            return True

        if action == "drafts/scan":
            folder_path = str(data.get("folder_path") or data.get("path") or "").strip()
            drafts = discover_drafts_in_folder(folder_path)
            for item in drafts:
                d_dir = str(item.get("draft_dir") or "")
                if d_dir and not item.get("error"):
                    has_w, w_ck = svc.has_cached_words_for_draft(d_dir)
                    item["has_cached_words"] = has_w
                    item["cached_words_key"] = w_ck
                else:
                    item["has_cached_words"] = False
                    item["cached_words_key"] = ""
            respond(
                handler,
                200,
                {
                    "ok": True,
                    "folder_path": folder_path,
                    "count": len(drafts),
                    "drafts": drafts,
                },
            )
            return True

        if action == "drafts/inspect":
            draft_path = str(data.get("draft_path") or data.get("draft_dir") or "").strip()
            if not draft_path:
                raise ElevenLabsSttError(
                    "EMPTY_PATH", "Thiếu đường dẫn thư mục Draft CapCut.", 400
                )
            info = inspect_draft_tracks(draft_path)
            info.pop("_internal_tracks", None)
            existing_srt, existing_src = extract_existing_srt_from_draft(draft_path)
            has_words, words_ck = svc.has_cached_words_for_draft(draft_path)
            info["existing_srt_text"] = existing_srt
            info["existing_srt_source"] = existing_src
            info["has_cached_words"] = has_words
            info["cached_words_key"] = words_ck
            respond(handler, 200, {"ok": True, "draft": info})
            return True

        if action == "drafts/preview-audio":
            draft_path = str(data.get("draft_path") or data.get("draft_dir") or "").strip()
            audio_export = data.get("audio_export") if isinstance(data.get("audio_export"), dict) else None
            res = svc.prepare_preview_audio(draft_path, audio_export)
            respond(handler, 200, res)
            return True

        if action == "run":
            sync = bool(data.get("sync", False))
            res = svc.start_job(data, sync=sync)
            respond(handler, 200, res)
            return True

        if action == "resplit":
            res = svc.resplit_draft_srt(data)
            src_label = (
                "từ words[] cache (0 credit)"
                if res.get("source") in {"cached_words", "cached_words_basic"}
                else "từ nội dung SRT hiện tại (0 credit)"
            )
            ml = int(res.get("max_lines") or 2)
            respond(
                handler,
                200,
                {
                    **res,
                    "message": (
                        f"Đã chia lại {res['cue_count']} câu {src_label} "
                        f"(tối đa {ml} dòng · ≤ {res['effective_max_chars_per_line']} kt/dòng)."
                    ),
                },
            )
            return True

        if action == "auto-fit":
            res = svc.auto_fit_draft_srt(data)
            safe_rep = res.get("tiktok_safety") or {}
            cue_reps = safe_rep.get("cues") or []
            has_x_pos = any(c.get("x_position_danger") for c in cue_reps)
            has_y_pos = any(c.get("y_position_danger") for c in cue_reps)
            axes = "/".join([ax for ax, flag in (("Y", has_y_pos), ("X", has_x_pos)) if flag]) or "Y/X"
            ml = int(res.get("max_lines") or 2)
            pos_note = (
                f" · Lưu ý: vị trí {axes} hiện tại đang chạm vùng đỏ, hãy canh lại ở mục 2."
                if safe_rep.get("position_issue_cues", 0) > 0
                else ""
            )
            respond(
                handler,
                200,
                {
                    **res,
                    "message": (
                        f"Đã căn gọn {res['cue_count']} câu vào chiều rộng an toàn TikTok "
                        f"(tối đa {ml} dòng · ≤ {res['target_max_chars_per_line']} kt/dòng){pos_note}"
                    ),
                },
            )
            return True

        if action == "apply-srt":
            res = svc.apply_edited_srt(data)
            respond(
                handler,
                200,
                {
                    **res,
                    "message": (
                        f"Đã cập nhật {res['cue_count']} dòng SRT vào Draft '{res['draft_name']}' "
                        f"(track: {res['inserted_track_name']}, không gọi lại ElevenLabs API)."
                    ),
                },
            )
            return True

        raise ElevenLabsSttError(
            "NOT_FOUND", f"Thao tác ElevenLabs STT chưa được hỗ trợ: {action}", 404
        )
    except (ElevenLabsSttError, SrtAiAgentError) as exc:
        respond(
            handler,
            exc.status,
            {"ok": False, "code": exc.code, "error": str(exc)},
        )
    except (CredentialError, ValidationError, ValueError) as exc:
        respond(
            handler,
            400,
            {"ok": False, "code": "ELEVENLABS_VALIDATION", "error": str(exc)},
        )
    except FileNotFoundError as exc:
        respond(
            handler,
            404,
            {"ok": False, "code": "ELEVENLABS_NOT_FOUND", "error": str(exc)},
        )
    except (UnicodeDecodeError, json.JSONDecodeError):
        respond(
            handler,
            400,
            {"ok": False, "code": "INVALID_JSON", "error": "JSON gửi lên không hợp lệ."},
        )
    except OSError as exc:
        respond(
            handler,
            409,
            {"ok": False, "code": "ELEVENLABS_IO_ERROR", "error": str(exc)},
        )
    return True
