from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable
from pathlib import Path

from draft_ai_agent.draft_store import DraftStore

from .caption_timing import (
    REPORT_NAME as CAPTION_REPORT_NAME,
)
from .caption_timing import SUPPORTED_POLICIES as CAPTION_POLICIES
from .caption_timing import (
    inspect_review_report,
    layout_captions,
)
from .creative import inspect_creative
from .media import file_hash, input_path
from .models import JewelryPlan, PCReview
from .presentation import inspect_presentation, presentation_for
from .settings import StudioConfiguration
from .transition_pool import resolve_transition, validate_automation_plan

GENTLE_TRANSITIONS = {
    "Kết hợp": "6724845717472416269",
    "Hòa tan": "6724845717472416269",
    "叠化": "6724845717472416269",
}
SKIN_PRESET = {
    "smooth": 40,
    "whitening": 40,
    "blemish": 40,
    "wrinkle": 40,
    "remove": 0,
    "face_lift": 0,
}
BASIC_PRESET = {
    "temperature": 0,
    "tint": 0,
    "saturation": 0,
    "exposure": 5,
    "contrast": 0,
    "highlights": 0,
    "shadows": 0,
    "whites": 0,
}
RED_HSL_PRESET = {"hue": 0, "saturation": 30, "lightness": 0}


DRAFTPATH_PLACEHOLDER = (
    "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##"
)


def _resolve_draft_media_path(raw_path: str, project_path: Path) -> Path:
    text = str(raw_path or "").strip()
    if not text:
        return Path("")
    norm = text.replace("\\", "/")
    if norm.startswith(f"{DRAFTPATH_PLACEHOLDER}/"):
        rel = norm[len(DRAFTPATH_PLACEHOLDER) + 1 :]
        base = project_path.resolve()
        candidate = (base / Path(rel)).resolve()
        if not candidate.is_relative_to(base):
            return Path("")
        return candidate
    if norm == DRAFTPATH_PLACEHOLDER:
        return project_path.resolve()
    return Path(text)


def plan_fingerprint(plan: JewelryPlan) -> str:
    excluded = {"mix"} if plan.mix is None else set()
    if not plan.caption_script:
        excluded.add("caption_script")
    if plan.caption_timing_source == "unknown":
        excluded.add("caption_timing_source")
    if not plan.configuration_fingerprint:
        excluded.add("configuration_fingerprint")
    if not plan.source_scope_fingerprint:
        excluded.add("source_scope_fingerprint")
    return hashlib.sha256(
        plan.model_dump_json(exclude=excluded or None).encode()
    ).hexdigest()


def draft_fingerprint(project_path: Path) -> str:
    path = DraftStore().resolve_content_path(project_path)
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return content_fingerprint(data)


def content_fingerprint(data: dict) -> str:
    stable = {
        key: value
        for key, value in data.items()
        if key not in {"create_time", "update_time"}
    }
    return hashlib.sha256(
        json.dumps(stable, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def validate_sources(
    plan: JewelryPlan,
    configuration: StudioConfiguration | None = None,
    *,
    allow_pending_script: bool = False,
) -> None:
    validate_automation_plan(plan, configuration)
    if plan.audio.sheet_status == "needs_review" and not allow_pending_script:
        raise ValueError("Đối chiếu kịch bản chưa chốt; chưa thêm B-roll")
    root = input_path(plan.repo_root)
    if file_hash(input_path(plan.audio.source_path)) != plan.audio.source_hash:
        raise ValueError("Voice-over đã thay đổi so với kế hoạch")
    checked = set()
    for index, shot in enumerate(plan.shots):
        path = input_path(shot.asset.path)
        from .broll_fill import is_repeated_broll
        from .product_planning import is_placeholder

        if not path.is_relative_to(root) and not (
            is_placeholder(plan, shot) or is_repeated_broll(plan, shot)
        ):
            raise ValueError("B-roll nằm ngoài kho nguồn đã chỉ định")
        if shot.asset.file_name != path.name:
            raise ValueError("Tên B-roll không khớp nguồn")
        if str(path) not in checked:
            if file_hash(path) != shot.asset.sha256:
                raise ValueError("B-roll đã thay đổi so với kế hoạch")
            checked.add(str(path))
        if shot.transition_name:
            if (
                not (configuration and configuration.automation)
                and shot.transition_name not in GENTLE_TRANSITIONS
            ):
                raise ValueError("Chuyển cảnh chưa thuộc nhóm nhẹ nhàng đã kiểm chứng")
            following = plan.shots[index + 1]
            handle = (shot.transition_duration_us + 1) // 2
            if (
                shot.source_start_us + shot.duration_us + handle
                > shot.asset.duration_us
            ):
                raise ValueError(
                    "B-roll trước mối nối thiếu footage đuôi cho chuyển cảnh"
                )
            if following.source_start_us < handle:
                raise ValueError("B-roll sau mối nối thiếu footage đầu cho chuyển cảnh")
            if shot.transition_duration_us > min(
                shot.duration_us, following.duration_us
            ):
                raise ValueError("Chuyển cảnh dài hơn cảnh kề nhau")
    if (
        plan.music_mode != "none"
        and file_hash(input_path(plan.music_path)) != plan.music_hash
    ):
        raise ValueError("Nhạc đã chọn không tồn tại hoặc đã đổi nội dung")


def inspect_native_project(
    plan: JewelryPlan,
    project_path: Path,
    *,
    frame_rounding_guard: Callable[[int, int], bool] | None = None,
    configuration: StudioConfiguration | None = None,
    known_file_hashes: dict[str, tuple[int, int, str]] | None = None,
    skip_reread_check: bool = False,
) -> dict:
    _, content = DraftStore().load(project_path)
    baseline_fingerprint = content_fingerprint(content)

    def _fast_hash(target_path: Path) -> str:
        if known_file_hashes:
            resolved = str(target_path.resolve())
            entry = known_file_hashes.get(resolved)
            if entry is not None:
                st = target_path.stat()
                if (st.st_size, st.st_mtime_ns) == (entry[0], entry[1]):
                    return entry[2]
        return file_hash(target_path)
    issues = []
    if plan.product_scope:
        from .product_planning import source_marker_title

        marks = (content.get("time_marks") or {}).get("mark_items", [])
        for index, shot in enumerate(plan.shots, 1):
            title = source_marker_title(shot, index)
            if title and not any(
                m.get("title") == title
                and m.get("time_range")
                == {"start": shot.target_start_us, "duration": 0}
                for m in marks
            ):
                issues.append(f"Thiếu marker đối chiếu nguồn ở cảnh {index}")
    creative_issues = []
    canvas = content.get("canvas_config", {})
    canvas_size = (canvas.get("width"), canvas.get("height"))
    if canvas_size != (1080, 1920) or content.get("fps") != 30:
        issues.append("Khung hình/fps lệch cấu hình 1080×1920 · 30 fps")
    tracks = content.get("tracks", [])
    video_tracks = [t for t in tracks if t.get("type") == "video" and t.get("segments")]
    presentation = presentation_for(configuration)
    if presentation and presentation.logo.enabled:
        video_tracks = [track for track in video_tracks if track.get("name") != "Logo"]
    videos = video_tracks[0]["segments"] if len(video_tracks) == 1 else []
    if len(video_tracks) != 1 or len(videos) != len(plan.shots):
        issues.append("Số track/đoạn B-roll không khớp một main track")
    if any(not int(track.get("attribute") or 0) & 1 for track in video_tracks):
        issues.append("Track B-roll chưa tắt tiếng")
    materials = content.get("materials", {})
    video_materials = {v["id"]: v for v in materials.get("videos", [])}
    transitions = {t["id"]: t for t in materials.get("transitions", [])}
    effects = {item["id"]: item for item in materials.get("effects", [])}
    exposure = (
        next(
            (
                target.value
                for target in configuration.targets
                if target.key == "basic.exposure"
            ),
            None,
        )
        if configuration
        else None
    )
    exposure_issues = []
    attached = 0
    for index, (segment, shot) in enumerate(zip(videos, plan.shots)):
        if exposure is not None:
            adjustments = [
                effects[ref]
                for ref in segment.get("extra_material_refs", [])
                if effects.get(ref, {}).get("type") == "brightness"
            ]
            observed = adjustments[0].get("value", 0) if len(adjustments) == 1 else 0
            if (
                len(adjustments) > 1
                or not isinstance(observed, (int, float))
                or not math.isclose(observed, exposure / 50, abs_tol=1e-6)
                or (
                    exposure != 0
                    and (
                        segment.get("enable_adjust") is False
                        or not adjustments
                        or adjustments[0].get("visible") is False
                    )
                )
            ):
                exposure_issues.append(
                    f"B-roll {index + 1}: Phơi sáng chưa bằng {exposure:g}"
                )
        if segment.get("volume") != 0:
            issues.append(f"B-roll {index + 1} còn âm thanh nguồn")
        material = video_materials.get(segment.get("material_id"), {})
        path = _resolve_draft_media_path(material.get("path", ""), project_path)
        if not path.is_file() or _fast_hash(path) != shot.asset.sha256:
            issues.append(f"Sai file nguồn hoặc nội dung B-roll {index + 1}")
        target, source = (
            segment.get("target_timerange", {}),
            segment.get("source_timerange", {}),
        )
        if (
            abs(target.get("start", -1) - shot.target_start_us) > 33334
            or abs(target.get("duration", -1) - shot.duration_us) > 33334
        ):
            issues.append(f"Timing B-roll {index + 1} lệch kế hoạch")
        if (
            abs(source.get("start", -1) - shot.source_start_us) > 33334
            or abs(source.get("duration", -1) - shot.duration_us) > 33334
        ):
            issues.append(f"Chọn sai đoạn nguồn B-roll {index + 1}")
        refs = [
            transitions[r]
            for r in segment.get("extra_material_refs", [])
            if r in transitions
        ]
        if index < len(plan.shots) - 1:
            if len(refs) != 1 or str(refs[0].get("resource_id")) != str(
                resolve_transition(shot.transition_name).value.resource_id
            ):
                issues.append(f"Thiếu/sai chuyển cảnh gốc tại mối nối {index + 1}")
            elif abs(refs[0].get("duration", 0) - shot.transition_duration_us) > 33334:
                issues.append(f"Sai thời lượng chuyển cảnh {index + 1}")
            else:
                attached += 1
        elif refs:
            issues.append("Có chuyển cảnh thừa ở cuối clip")
        creative_issues.extend(
            f"B-roll {index + 1}: {issue}"
            for issue in inspect_creative(
                segment,
                index,
                shot,
                materials,
                configuration,
                canvas_size,
                len(plan.shots),
            )
        )
    audio_materials = {m["id"]: m for m in materials.get("audios", [])}
    manifest_path = project_path / "jewelry_manifest.json"
    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest_path.is_file()
        else {}
    )
    checked_voice_files = set()
    voice_tracks = [
        t for t in tracks if t.get("type") == "audio" and t.get("name") == "Voice-over"
    ]
    voice = voice_tracks[0].get("segments", []) if len(voice_tracks) == 1 else []
    if any(int(track.get("attribute") or 0) & 1 for track in voice_tracks):
        issues.append("Track voice-over đang bị tắt tiếng")
    if any(
        track.get("type") == "audio"
        and track.get("segments")
        and track.get("name") not in {"Voice-over", "Music", "SFX", "AI SFX 1"}
        and "sfx" not in str(track.get("name") or "").casefold()
        for track in tracks
    ):
        issues.append("Có track âm thanh ngoài voice-over, nhạc và SFX đã chốt")
    for sfx_track in tracks:
        if (
            sfx_track.get("type") == "audio"
            and sfx_track.get("segments")
            and (
                sfx_track.get("name") in {"SFX", "AI SFX 1"}
                or "sfx" in str(sfx_track.get("name") or "").casefold()
            )
        ):
            for sfx_seg in sfx_track.get("segments") or []:
                sfx_mat = audio_materials.get(sfx_seg.get("material_id"), {})
                sfx_path = _resolve_draft_media_path(sfx_mat.get("path", ""), project_path)
                if (
                    sfx_mat.get("type") != "sound"
                    or int(sfx_mat.get("duration") or 0) <= 0
                    or not sfx_path.is_file()
                    or sfx_path.stat().st_size <= 0
                ):
                    issues.append("SFX audio material chưa hợp lệ hoặc thiếu tệp WAV trên đĩa")

    expected_voice_layers = (
        [
            str(r).strip()
            for r in configuration.automation.voice.layers
            if str(r).strip()
        ][:2]
        if (
            configuration
            and configuration.automation
            and configuration.automation.voice
        )
        else []
    )
    outer_audio_effects = {
        e["id"]: e
        for e in materials.get("audio_effects", [])
        if isinstance(e, dict) and "id" in e
    }
    outer_draft_mats = {
        d["id"]: d
        for d in materials.get("drafts", [])
        if isinstance(d, dict) and "id" in d
    }

    voice_to_verify = voice
    voice_audio_materials = audio_materials
    voice_target_offset_us = 0

    if (
        len(expected_voice_layers) == 2
        and len(voice) == 1
        and any(r in outer_draft_mats for r in voice[0].get("extra_material_refs", []))
    ):
        comp_seg = voice[0]
        comp_mat = audio_materials.get(comp_seg.get("material_id"), {})
        comb_path = _resolve_draft_media_path(comp_mat.get("path", ""), project_path)
        if not comb_path.is_file():
            issues.append("Thiếu file audio compound 2 lớp của voice-over")
        comp_eff_ids = [
            str(outer_audio_effects[r].get("resource_id", ""))
            for r in comp_seg.get("extra_material_refs", [])
            if r in outer_audio_effects
        ]
        if str(expected_voice_layers[1]) not in comp_eff_ids:
            issues.append("Thiếu hoặc sai bộ lọc giọng Lớp 2 trên clip compound")
        d_mat = next(
            outer_draft_mats[r]
            for r in comp_seg.get("extra_material_refs", [])
            if r in outer_draft_mats
        )
        inner_draft = d_mat.get("draft") or {}
        inner_mats = inner_draft.get("materials") or {}
        inner_audio_tracks = [
            t
            for t in inner_draft.get("tracks", [])
            if t.get("type") == "audio" and t.get("segments")
        ]
        voice_to_verify = (
            inner_audio_tracks[0].get("segments", [])
            if len(inner_audio_tracks) == 1
            else []
        )
        voice_audio_materials = {
            m["id"]: m
            for m in inner_mats.get("audios", [])
            if isinstance(m, dict) and "id" in m
        }
        inner_effs = {
            e["id"]: e
            for e in inner_mats.get("audio_effects", [])
            if isinstance(e, dict) and "id" in e
        }
        voice_target_offset_us = int(
            (comp_seg.get("target_timerange") or {}).get("start", 0)
        )
        for v_seg in voice_to_verify:
            seg_l1_ids = [
                str(inner_effs[r].get("resource_id", ""))
                for r in v_seg.get("extra_material_refs", [])
                if r in inner_effs
            ]
            if str(expected_voice_layers[0]) not in seg_l1_ids:
                issues.append("Thiếu hoặc sai bộ lọc giọng Lớp 1 trong subdraft")
    elif len(expected_voice_layers) == 2:
        issues.append("Cấu hình 2 lớp giọng chưa tạo compound subdraft hợp lệ")
    elif len(expected_voice_layers) == 1:
        for v_seg in voice_to_verify:
            seg_l1_ids = [
                str(outer_audio_effects[r].get("resource_id", ""))
                for r in v_seg.get("extra_material_refs", [])
                if r in outer_audio_effects
            ]
            if str(expected_voice_layers[0]) not in seg_l1_ids:
                issues.append("Thiếu hoặc sai bộ lọc giọng Lớp 1 trên voice-over")

    if len(voice_to_verify) != len(plan.audio.spans):
        issues.append("Số mối cắt audio thực tế không khớp kế hoạch")
    native_audio_spans = []
    audio_cursor = source_cursor = 0
    for segment, span in zip(voice_to_verify, plan.audio.spans):
        material = voice_audio_materials.get(segment.get("material_id"), {})
        voice_path = _resolve_draft_media_path(material.get("path", ""), project_path)
        if (
            material.get("name") != plan.audio.source_name
            or voice_path.name != plan.audio.source_name
        ):
            issues.append("Tên voice-over đã bị đổi")
        if str(voice_path) not in checked_voice_files:
            if not voice_path.is_file() or _fast_hash(voice_path) != manifest.get(
                "staged_audio_hash"
            ):
                issues.append("Nội dung nguồn voice-over đã thay đổi")
            checked_voice_files.add(str(voice_path))
        source_range, raw_target_range = (
            segment.get("source_timerange", {}),
            segment.get("target_timerange", {}),
        )
        target_range = {
            "start": int(raw_target_range.get("start", -1)) + voice_target_offset_us
            if raw_target_range.get("start") is not None
            else -1,
            "duration": raw_target_range.get("duration", -1),
        }
        source_start, source_duration = (
            source_range.get("start", -1),
            source_range.get("duration", -1),
        )
        target_start, target_duration = (
            target_range.get("start", -1),
            target_range.get("duration", -1),
        )
        seg_speed = float(segment.get("speed", 1) or 1)
        if (
            min(source_start, target_start) < 0
            or min(source_duration, target_duration) <= 0
            or source_start < source_cursor
            or abs(target_start - audio_cursor) > 1
            or (abs(seg_speed - 1.0) <= 1e-6 and abs(source_duration - target_duration) > 1)
            or not (0.75 <= seg_speed <= 1.25)
        ):
            issues.append("Audio native hở/chồng/đảo nguồn hoặc đổi tốc độ vượt giới hạn")
        audio_cursor, source_cursor = (
            target_start + target_duration,
            source_start + source_duration,
        )
        if source_cursor > plan.audio.original_duration_us + 33334:
            issues.append("Audio native vượt thời lượng nguồn")
        changed = False
        for t_range, expected_start in (
            (source_range, span.source_start_us),
            (target_range, span.target_start_us),
        ):
            delta = max(
                abs(t_range.get("start", -1) - expected_start),
                abs(t_range.get("duration", -1) - span.duration_us),
            )
            changed |= delta > 1
            if delta > (33334 if frame_rounding_guard else 1):
                issues.append("Mối cắt audio nguồn/đích không khớp")
        if changed and frame_rounding_guard:
            if abs(source_cursor - span.source_end_us) > 33334:
                issues.append("Làm tròn audio vượt một frame")
            for start, end in (
                (span.source_start_us, source_start),
                (source_cursor, span.source_end_us),
            ):
                if end > start and not frame_rounding_guard(start, end):
                    issues.append(
                        "Làm tròn frame có thể cắt vào âm; cần nới mối cắt trên PC"
                    )
        native_audio_spans.append(
            {
                "source_start_us": source_start,
                "target_start_us": target_start,
                "duration_us": target_duration,
                "frame_adjusted": changed,
            }
        )
    music_tracks = [
        t for t in tracks if t.get("type") == "audio" and t.get("name") == "Music"
    ]
    music = [s for t in music_tracks for s in t.get("segments", [])]
    if plan.music_mode == "none":
        if music:
            issues.append("Có nhạc dù người dùng đã tắt")
    elif len(music_tracks) != 1 or len(music) != 1:
        issues.append("Track nhạc thiếu hoặc thừa đoạn")
    else:
        material = audio_materials.get(music[0].get("material_id"), {})
        music_path = _resolve_draft_media_path(material.get("path", ""), project_path)
        target = music[0].get("target_timerange", {})
        if not music_path.is_file() or _fast_hash(music_path) != manifest.get(
            "staged_music_hash"
        ):
            issues.append("Nội dung nguồn nhạc chưa được xác minh hoặc đã đổi")
        if (
            target.get("start") != 0
            or abs(target.get("duration", 0) - plan.audio.duration_us) > 33334
        ):
            issues.append("Track nhạc không phủ đúng thời lượng bản dựng")
    for kind in ("videos", "audios"):
        for material in materials.get(kind, []):
            if material.get("path"):
                m_path = _resolve_draft_media_path(material["path"], project_path)
                if not m_path.is_file():
                    issues.append(f"Media chưa liên kết: {m_path.name}")
    if not skip_reread_check and draft_fingerprint(project_path) != baseline_fingerprint:
        issues.append("CapCut đang thay đổi dự án; chờ lưu xong rồi kiểm tra lại")
    issues.extend(creative_issues)
    issues.extend(exposure_issues)
    caption_policy = manifest.get("caption_timing_policy", "legacy")
    caption_timing = {}
    caption_issues = []
    if (
        caption_policy in CAPTION_POLICIES
        and presentation
        and presentation.captions.enabled
    ):
        expected_caption_report = layout_captions(
            plan.audio,
            presentation.captions,
            plan.caption_script,
            timing_source=plan.caption_timing_source,
            policy=caption_policy,
            products=plan.caption_products,
            title_case=presentation.product_title_case is not False,
        ).report()
        report_path = project_path / CAPTION_REPORT_NAME
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
            if not isinstance(report, dict):
                raise TypeError("Báo cáo phụ đề sai định dạng")
            if file_hash(report_path) != manifest.get(
                "caption_review_sha256"
            ) or report.get("plan_fingerprint") != plan_fingerprint(plan):
                caption_issues.append("Báo cáo phụ đề không khớp bản dựng")
            caption_issues.extend(
                inspect_review_report(content, report, expected_caption_report)
            )
            caption_timing = {
                key: report[key]
                for key in (
                    "policy",
                    "caption_count",
                    "manual_count",
                    "merged_overlap_count",
                    "review_items",
                )
            }
        except (OSError, ValueError, KeyError, TypeError):
            caption_issues.append("Thiếu hoặc lỗi báo cáo phụ đề cần sửa tay")
    elif caption_policy != "legacy" and caption_policy not in CAPTION_POLICIES:
        caption_issues.append("Chưa hỗ trợ phiên bản căn phụ đề của draft")
    presentation_issues = (
        inspect_presentation(
            plan, configuration, content, caption_policy=caption_policy
        )
        + caption_issues
    )
    issues.extend(presentation_issues)
    return {
        "structural_passed": not issues,
        "exposure_draft_readback_passed": not exposure_issues
        if exposure is not None
        else None,
        "exposure_readback_issues": exposure_issues,
        "creative_draft_readback_passed": not creative_issues
        if configuration
        and configuration.automation
        and configuration.automation.creative
        else None,
        "creative_readback_issues": creative_issues,
        "presentation_draft_readback_passed": not presentation_issues
        if presentation
        else None,
        "presentation_readback_issues": presentation_issues,
        "caption_timing": caption_timing,
        "issues": list(dict.fromkeys(issues)),
        "video_segments": len(videos),
        "voice_segments": len(voice_to_verify),
        "voice_layers_applied": len(expected_voice_layers),
        "native_audio_spans": native_audio_spans,
        "timeline_duration_us": content.get("duration"),
        "native_transitions": attached,
        "expected_transitions": len(plan.shots) - 1,
        "plan_fingerprint": plan_fingerprint(plan),
        "draft_fingerprint": baseline_fingerprint,
        "pc_review_verified": False,
        "exported": False,
    }


def validate_pc_review(
    review: PCReview,
    *,
    expected_count: int,
    current_fingerprint: str,
    configuration: StudioConfiguration | None = None,
) -> list[str]:
    issues = []
    if review.draft_fingerprint != current_fingerprint:
        issues.append("Dự án đã đổi sau lần kiểm tra PC")
    if review.selected_video_count != expected_count:
        issues.append("Chưa chọn đủ toàn bộ video")
    labels = {
        "opened_on_pc": "mở dự án trên CapCut PC",
        "media_linked": "media liên kết đầy đủ",
        "timeline_editable": "timeline còn chỉnh sửa được",
        "full_preview_checked": "xem trọn preview",
        "voice_picture_checked": "khớp lời–hình",
        "mix_checked": "nghe kiểm tra phối âm",
        "all_video_multiselected": "chọn chung toàn bộ B-roll, không gồm logo",
        "skin_panel_scrolled": "cuộn kiểm tra đủ mục Làn da",
    }
    for key, label in labels.items():
        if not getattr(review, key):
            issues.append(f"Chưa xác minh: {label}")
    groups = {
        "skin_values": SKIN_PRESET,
        "basic_values": BASIC_PRESET,
        "red_hsl_values": RED_HSL_PRESET,
    }
    if configuration is not None:
        if review.configuration_fingerprint != configuration.fingerprint():
            issues.append("Bản kiểm tra PC không gắn đúng cấu hình riêng của lô")
        groups = {
            "skin_values": {},
            "basic_values": {},
            "red_hsl_values": {},
            "additional_values": {},
        }
        for target in configuration.targets:
            if target.key.startswith("skin."):
                group, key = "skin_values", target.key.removeprefix("skin.")
            elif target.key.startswith("basic."):
                group, key = "basic_values", target.key.removeprefix("basic.")
            elif target.key.startswith("hsl.red."):
                group, key = "red_hsl_values", target.key.removeprefix("hsl.red.")
            else:
                group, key = "additional_values", target.key
            groups[group][key] = target.value
    for group, expected in groups.items():
        values = getattr(review, group)
        for key, value in expected.items():
            if (
                values.get(key) != value
                and not review.exceptions.get(f"{group}.{key}", "").strip()
            ):
                issues.append(f"Preset {group}.{key} chưa bằng {value}")
    return issues
