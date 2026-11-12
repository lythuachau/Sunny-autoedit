from __future__ import annotations

import json
import re
from collections import Counter
from copy import deepcopy
from pathlib import Path

from .draft_inspection import active_content, text_payload
from .schemas import MusicAction, TextHighlightRange, TextRewriteAction, TextAnimationAction, TextStyleAction, FontFamily
from .style_configuration import ClipConfiguration


def configuration_blockers(config: ClipConfiguration) -> list[str]:
    blockers = []
    for key in ("stickers", "video_effects", "transitions"):
        if getattr(config, key).enabled:
            blockers.append(f"{key}: adapter Desktop đang chờ kiểm chứng; không bỏ qua yêu cầu này")
    if config.voice.mode != "preserve":
        blockers.append("Chuỗi hiệu ứng giọng nói/ghép clip: adapter Desktop đang chờ kiểm chứng")
    if config.music.fade_in_ms or config.music.fade_out_ms:
        blockers.append("Fade nhạc: cần mẫu Desktop đã kiểm chứng; dùng 0 để giữ bước phối âm hiện tại")
    if config.typography.mode == "custom":
        path = Path(config.typography.font_path).expanduser()
        if not path.is_file() or path.suffix.lower() not in {".ttf", ".otf", ".ttc"}:
            blockers.append("Chưa tìm thấy file font chính xác đã chỉ định")
    return blockers


def configured_profile(profile: dict, config: ClipConfiguration) -> dict:
    result = deepcopy(profile)
    result.update(sfx_enabled=config.sfx.enabled, remove_existing_sfx=config.sfx.replace_existing,
                  target_sfx_per_minute=config.sfx.maximum_per_minute, minimum_sfx_gap_us=config.sfx.minimum_gap_ms * 1000,
                  color_application_probability=0, color_library={}, audio_effect_library={})
    if config.sfx.categories:
        for key in ("sfx_library", "capcut_sfx_catalog", "custom_sfx_library"):
            result[key] = {k: v for k, v in result.get(key, {}).items() if v.get("category") in config.sfx.categories}
    animations = result.get("animation_library", {})
    def animation(item):
        return item.get("template", {}).get("selected_animation", {})
    result["animation_library"] = {key: item for key, item in animations.items()
                                   if animation(item).get("type") in config.text_fx.phases
                                   and (not config.text_fx.allowed_names or animation(item).get("name") in config.text_fx.allowed_names)}
    if config.text_fx.mode == "replace" and config.text_fx.allowed_names and not result["animation_library"]:
        raise ValueError("Không có mẫu Text FX local khớp tên và pha đã chọn; cần chọn tài nguyên thật trước")
    if config.text_fx.mode != "replace":
        result["animation_library"] = {}
    result["text_animation_probability"] = config.text_fx.intensity
    result["blueprint_highlight"] = {**result.get("blueprint_highlight", {}), "enabled": config.text.highlight == "semantic", "color": config.text.highlight_color}
    return result


def available_music(model: dict) -> dict:
    result = {}
    for profile in model.get("profiles", {}).values():
        candidates = dict(profile.get("music_library", {}))
        primary = profile.get("music", {})
        if primary.get("key"):
            candidates[primary["key"]] = primary
        for key, item in candidates.items():
            path = item.get("template", {}).get("audio_material", {}).get("path", "")
            if path and Path(path).is_file():
                result[key] = item
    return result


def audible_time(action) -> int:
    match = re.search(r"onset=(\d+)", action.reason)
    onset = int(match[1]) if match else 0
    return action.start_us + max(0, onset - action.source_offset_us)


def apply_configuration_to_plan(plan, content, config: ClipConfiguration, bundle, model):
    plan.configuration = config.model_dump(mode="json")
    active = active_content(content)
    materials = {x["id"]: x for x in content.get("materials", {}).get("texts", [])}
    segments = {s["id"]: s for t in active.get("tracks", []) if t.get("type") == "text" for s in t.get("segments", [])}
    previous = {x.segment_id: x for x in plan.text_rewrites}
    decisions = {x.segment_id: x for x in bundle.decisions}
    plan.text_rewrites = []
    seen = set()
    for sid, segment in sorted(segments.items(), key=lambda pair: pair[1]["target_timerange"]["start"]):
        original = str(text_payload(materials[segment["material_id"]]).get("text", ""))
        text = previous[sid].text if config.text.capitalization == "sentence" and sid in previous else original
        highlights = []
        if config.text.highlight == "semantic":
            for phrase in decisions[sid].highlight_phrases:
                if not config.text.repeat_highlight and phrase.casefold() in seen:
                    continue
                for match in re.finditer(rf"(?<!\w){re.escape(phrase)}(?!\w)", text, re.IGNORECASE):
                    candidate = set(range(match.start(), match.end()))
                    covered = set().union(*(set(range(h.start, h.end)) for h in highlights)) if highlights else set()
                    if len(covered | candidate) / max(len(text), 1) <= config.text.max_highlight_fraction:
                        highlights.append(TextHighlightRange(start=match.start(), end=match.end(), color=config.text.highlight_color))
                        seen.add(phrase.casefold())
        if text:
            plan.text_rewrites.append(TextRewriteAction(segment_id=sid, material_id=segment["material_id"], text=text, highlights=highlights))
    if config.typography.mode == "preserve":
        plan.text_styles = []
    else:
        plan.text_styles = [TextStyleAction(segment_id=a.segment_id, material_id=a.material_id, font_family=FontFamily.other,
                                           template_key="configuration:exact_font", position_x=config.typography.x, position_y=config.typography.y)
                            for a in plan.text_rewrites]
    plan.colors, plan.audio_effects = [], []
    plan.remove_existing_sfx = config.sfx.replace_existing
    counts, retained, last = Counter(), [], -10**15
    for action in sorted(plan.sfx, key=audible_time):
        if not config.sfx.enabled:
            break
        if counts[action.template_key] >= config.sfx.maximum_same_asset or audible_time(action) - last < config.sfx.minimum_gap_ms * 1000:
            continue
        if sum(1 for x in retained if audible_time(action) - audible_time(x) < 60_000_000) >= config.sfx.maximum_per_minute:
            continue
        action.volume = config.sfx.volume
        if not config.sfx.align_audible_onset and action.text_segment_id in segments:
            action.start_us = segments[action.text_segment_id]["target_timerange"]["start"]
            action.source_offset_us = 0
        retained.append(action)
        counts[action.template_key] += 1
        last = audible_time(action)
    plan.sfx = retained
    profile = configured_profile(model["profiles"][plan.style_id.value], config)
    animations = profile["animation_library"]
    paired = {a.text_segment_id for a in retained}
    previous_animations = {a.segment_id: a.animation_key for a in plan.text_animations}
    plan.text_animations = []
    ranked = sorted(segments, key=lambda sid: (-decisions[sid].effect_intensity, segments[sid]["target_timerange"]["start"]))
    maximum_animations = round(len(segments) * config.text_fx.intensity)
    for sid in ranked:
        choice = decisions[sid].text_animation_keys
        if choice and (choice[0] not in animations or config.text_fx.mode != "replace"):
            raise ValueError(f"Text FX {sid} không thuộc thư viện/cấu hình đã duyệt")
        if config.text_fx.mode != "replace" or len(plan.text_animations) >= maximum_animations:
            continue
        if config.text_fx.pair_popup_sfx and sid not in paired:
            continue
        if not choice and decisions[sid].effect_intensity <= 0:
            continue
        learned = profile.get("text_sfx_category_animations", {}).get(decisions[sid].category, {})
        key = choice[0] if choice else previous_animations.get(sid)
        if key not in animations:
            key = max(animations, key=lambda k: (learned.get(k, 0), animations[k].get("count", 0), k), default=None)
        if not key:
            continue
        phase = animations[key]["template"]["selected_animation"]["type"]
        duration = min(config.text_fx.duration_ms * 1000, segments[sid]["target_timerange"]["duration"])
        plan.text_animations.append(TextAnimationAction(segment_id=sid, animation_key=key, phase=phase, duration_us=duration))
        if phase == "out" and config.text_fx.pair_popup_sfx:
            audio = next(a for a in retained if a.text_segment_id == sid)
            anchor = segments[sid]["target_timerange"]["start"] + segments[sid]["target_timerange"]["duration"] - duration
            match = re.search(r"onset=(\d+):nudge=(-?\d+)", audio.reason)
            onset, nudge = (int(match[1]), max(0, min(int(match[2]), 80000))) if match and config.sfx.align_audible_onset else (0, 0)
            start = anchor + nudge - onset
            audio.start_us, audio.source_offset_us = max(0, start), max(0, -start)
    final_sfx, counts = [], Counter()
    export = active.get("config", {}).get("export_range") or {"start": 0, "duration": active.get("duration", 0)}
    export_end = export["start"] + export["duration"]
    for action in sorted(plan.sfx, key=audible_time):
        if audible_time(action) < export["start"] or audible_time(action) >= export_end:
            continue
        if final_sfx and audible_time(action) - audible_time(final_sfx[-1]) < config.sfx.minimum_gap_ms * 1000:
            continue
        if counts[action.template_key] >= config.sfx.maximum_same_asset or sum(audible_time(action) - audible_time(x) < 60_000_000 for x in final_sfx) >= config.sfx.maximum_per_minute:
            continue
        action.duration_us = min(action.duration_us, export_end - action.start_us)
        if action.duration_us > audible_time(action) - action.start_us:
            final_sfx.append(action)
            counts[action.template_key] += 1
    plan.sfx = sorted(final_sfx, key=lambda a: a.start_us)
    if config.text_fx.pair_popup_sfx:
        paired = {a.text_segment_id for a in final_sfx}
        plan.text_animations = [a for a in plan.text_animations if a.segment_id in paired]
    plan.music = None
    if config.music.mode in {"specified", "auto"}:
        library = available_music(model)
        key = bundle.music_template_key
        if key not in library:
            raise ValueError("Agent cần chọn music_template_key từ music_candidates trước khi dựng")
        item = library[key]
        name = item.get("name") or item.get("template", {}).get("audio_material", {}).get("name", "")
        if config.music.mode == "specified" and config.music.selection.casefold() not in {key.casefold(), str(name).casefold()}:
            raise ValueError("Bài nhạc agent chọn không đúng bài người dùng chỉ định")
        if not bundle.music_reason.strip():
            raise ValueError("Cần lý do chọn nhạc theo nội dung")
        audio_ids = {s["id"] for t in active.get("tracks", []) if t.get("type") == "audio" for s in t.get("segments", [])}
        if not set(config.music.replace_segment_ids) <= audio_ids:
            raise ValueError("ID nhạc được phép thay phải là đoạn audio đang hoạt động trong draft nguồn")
        if audio_ids and not config.music.replace_segment_ids:
            plan.warnings.append("Draft có audio hiện hữu. Nhạc mới được thêm riêng, không tự xóa audio cũ; kiểm tra tránh chồng nhạc.")
        plan.music = MusicAction(template_key=key, volume=config.music.volume, replace_existing=False)
    return plan


def apply_typography(content, plan):
    config = ClipConfiguration.model_validate(plan.configuration)
    index = {s["id"]: s for t in content.get("tracks", []) for s in t.get("segments", [])}
    materials = {m["id"]: m for m in content.get("materials", {}).get("texts", [])}
    rgb = lambda color: [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    for rewrite in plan.text_rewrites:
        segment = index[rewrite.segment_id]
        material = materials[segment["material_id"]]
        payload = text_payload(material)
        typo = config.typography
        for style in payload.get("styles", []):
            if config.text.highlight != "preserve":
                style["fill"] = {"content": {"render_type": "solid", "solid": {"color": rgb(typo.color if typo.mode == "custom" else "#ffffff")}}}
                style.pop("useLetterColor", None)
            if typo.mode == "custom":
                style.update(font={"path": str(Path(typo.font_path).resolve()).replace("\\", "/"), "id": ""}, size=typo.size,
                             strokes=[{"content": {"render_type": "solid", "solid": {"color": rgb(typo.border_color)}}, "width": typo.border_width, "mode": 0}],
                             shadows=[{"content": {"render_type": "solid", "solid": {"color": [0, 0, 0]}}, "alpha": typo.shadow_alpha,
                                       "diffuse": typo.shadow_blur, "distance": typo.shadow_distance, "angle": -45}])
        if typo.mode == "custom":
            material.update(font_path=str(Path(typo.font_path).resolve()).replace("\\", "/"), font_name=typo.font_name, font_title=typo.font_name,
                            font_id="", font_resource_id="", font_size=typo.size, fonts=[], text_color=typo.color,
                            border_width=typo.border_width, border_color=typo.border_color, border_alpha=1.0,
                            has_shadow=typo.shadow_alpha > 0, shadow_alpha=typo.shadow_alpha, shadow_smoothing=typo.shadow_blur,
                            shadow_distance=typo.shadow_distance, alignment=typo.alignment, letter_spacing=typo.letter_spacing, line_spacing=typo.line_spacing)
            segment.setdefault("clip", {})["transform"] = {"x": typo.x, "y": typo.y}
        material["content"] = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
