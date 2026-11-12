from __future__ import annotations

from collections import Counter
from copy import deepcopy
from difflib import SequenceMatcher
from uuid import NAMESPACE_URL, uuid5

from .caption_repair_models import RepairChange, RepairPreview, RepairWindow
from .draft_inspection import text_payload
from .subtitle_layout import align_recognized_words, lexical, timed_chunks, tokens
from .subtitle_models import CaptionCue, CaptionWord, SubtitlePlan, SubtitleSettings
from .subtitle_pipeline import milliseconds, sliced_material, subtitle_presence, validate_cues
from .utils import json_fingerprint


def caption_entries(content: dict, settings: SubtitleSettings) -> list[tuple[dict, dict]]:
    segment_ids = [s["id"] for t in content["tracks"] for s in t.get("segments", [])]
    material_ids = [m["id"] for rows in content.get("materials", {}).values() if isinstance(rows, list)
                    for m in rows if isinstance(m, dict) and "id" in m]
    if len(set(segment_ids)) != len(segment_ids) or len(set(material_ids)) != len(material_ids):
        raise ValueError("Draft có ID segment/material trùng; kiểm tra trước khi sửa timing")
    presence = subtitle_presence(content, settings)
    if presence["status"] != "existing":
        raise ValueError("Draft chưa có phụ đề đã xác định. Anh tạo phụ đề tiếng Việt trong CapCut, lưu và báo đã xong nhé.")
    ids = set(presence["caption_segment_ids"])
    materials = {m["id"]: m for m in content.get("materials", {}).get("texts", [])}
    result = [(s, materials[s["material_id"]]) for t in content["tracks"] for s in t.get("segments", [])
              if s["id"] in ids and s.get("material_id") in materials]
    result.sort(key=lambda item: item[0]["target_timerange"]["start"])
    if len(result) != len(ids):
        raise ValueError("Phụ đề trong clip ghép chưa được bộ sửa timing hỗ trợ")
    previous = 0
    for segment, _ in result:
        timerange = segment["target_timerange"]
        if timerange["start"] < previous or timerange["duration"] <= 0:
            raise ValueError("Phụ đề nguồn chồng lấn hoặc có thời lượng không hợp lệ; cần kiểm tra trước")
        previous = timerange["start"] + timerange["duration"]
    return result


def scan_captions(content: dict, settings: SubtitleSettings) -> dict:
    entries = caption_entries(content, settings)
    rows = []
    for i, (segment, material) in enumerate(entries):
        timerange, text = segment["target_timerange"], text_payload(material)["text"]
        end = timerange["start"] + timerange["duration"]
        next_start = entries[i + 1][0]["target_timerange"]["start"] if i + 1 < len(entries) else content["duration"]
        gap = max(0, next_start - end)
        reasons = []
        if gap >= settings.pause_split_ms * 1000:
            reasons.append("Khoảng trống sau caption; chưa kết luận có lời thoại")
        if len(tokens(text)) > settings.maximum_words_per_line * 2 or timerange["duration"] > settings.maximum_duration_ms * 1000:
            reasons.append("Caption dài; cần kiểm tra lời có bị dồn về trước")
        rows.append({"segment_id": segment["id"], "text": text, "start_us": timerange["start"],
                     "end_us": end, "gap_after_us": gap, "reasons": reasons})
    return {"source_fingerprint": json_fingerprint(content), "captions": rows,
            "suspicious_count": sum(bool(r["reasons"]) for r in rows),
            "note": "Chỉ phát hiện cấu trúc nghi vấn, chưa nghe audio; agent chọn các cửa sổ và đúng track thoại."}


def validate_windows(content: dict, settings: SubtitleSettings, windows: list[RepairWindow]) -> None:
    entries = {s["id"]: s for s, _ in caption_entries(content, settings)}
    ids, names = set(), set()
    previous_end = 0
    for window in sorted(windows, key=lambda w: w.start_us):
        if window.window_id in names or window.start_us < previous_end or window.end_us > content["duration"]:
            raise ValueError("Cửa sổ nhận dạng trùng tên, chồng lấn hoặc vượt timeline")
        names.add(window.window_id)
        previous_end = window.end_us
        for sid in window.caption_segment_ids:
            if sid not in entries or sid in ids:
                raise ValueError("Caption thiếu hoặc được chọn nhiều lần")
            timing = entries[sid]["target_timerange"]
            if not window.start_us <= timing["start"] < timing["start"] + timing["duration"] <= window.end_us:
                raise ValueError("Cần trích đoạn chứa trọn caption gốc để đối chiếu nguyên văn")
            ids.add(sid)


def resource_words(resource: dict, sample: dict) -> list[CaptionWord]:
    if resource.get("status") != 0:
        raise ValueError("CapCut trả lỗi cho trích đoạn này; giữ nguyên caption")
    result = []
    duration = sample["end_us"] - sample["start_us"]
    for utterance in resource.get("utterances", []):
        words = align_recognized_words(utterance, milliseconds)
        if not words:
            raise ValueError("CapCut thiếu word timing")
        for word in words:
            if len(tokens(word.text)) != 1 or word.end_us > duration + 1000:
                raise ValueError("Word timing thiếu độ phân giải hoặc vượt trích đoạn")
            result.append(CaptionWord(text=word.text, start_us=sample["start_us"] + word.start_us,
                                      end_us=sample["start_us"] + min(word.end_us, duration)))
    if not result or any(a.end_us > b.start_us for a, b in zip(result, result[1:])):
        raise ValueError("CapCut thiếu từ hoặc word timing giữa các câu chồng lấn")
    return result


def build_repair_preview(content: dict, request: dict, response: dict, resources: list[dict], phrases: list[str]) -> RepairPreview:
    settings = SubtitleSettings.model_validate(request["settings"])
    if request["source_fingerprint"] != json_fingerprint(content):
        raise ValueError("Draft khác bản đã chuẩn bị nhận dạng")
    if response.get("next_action") != "none":
        raise ValueError("Batch CapCut chưa kết thúc; tiếp tục query cùng unique_key, không gửi batch mới")
    returned = response.get("resources")
    expected = {r["window_id"]: r["vid"] for r in resources}
    if (not isinstance(returned, list) or len(returned) != len(resources)
            or len({r.get("vid") for r in returned}) != len(returned)
            or {r.get("vid") for r in returned} != set(expected.values())):
        raise ValueError("Kết quả CapCut thiếu/trùng VID hoặc không thuộc batch đã liên kết")
    entries = caption_entries(content, settings)
    by_id = {s["id"]: (s, m) for s, m in entries}
    transcript = " ".join(lexical(w) for _, m in entries for w in tokens(text_payload(m)["text"]))
    if any(not p.strip() or len(tokens(p)) > settings.maximum_words_per_line
           or " " + " ".join(lexical(w) for w in tokens(p)) + " " not in " " + transcript + " " for p in phrases):
        raise ValueError("Cụm nghĩa phải xuất hiện nguyên văn và vừa một dòng")
    material_counts = Counter(s.get("material_id") for t in content["tracks"] for s in t.get("segments", []))
    inert_refs = {m["id"] for m in content.get("materials", {}).get("material_animations", [])
                  if m.get("type") == "sticker_animation" and not m.get("animations")
                  and m.get("multi_language_current", "none") == "none"}
    changes = []
    for sample in request["samples"]:
        resource = next(r for r in returned if r["vid"] == expected[sample["window_id"]])
        samples_entries = sorted((by_id[sid] for sid in sample["caption_segment_ids"]), key=lambda item: item[0]["target_timerange"]["start"])
        try:
            recognized = resource_words(resource, sample)
            error = ""
        except (ValueError, KeyError, TypeError) as exc:
            recognized, error = [], str(exc)
        original_terms = [lexical(w) for _, m in samples_entries for w in tokens(text_payload(m)["text"])]
        recognized_terms = [lexical(w.text) for w in recognized]
        matches = {}
        for block in SequenceMatcher(None, original_terms, recognized_terms, autojunk=False).get_matching_blocks():
            matches.update({block.a + i: block.b + i for i in range(block.size)})
        offset = 0
        for segment, material in samples_entries:
            text, timerange = text_payload(material)["text"], segment["target_timerange"]
            original = tokens(text)
            indices = [matches.get(offset + i) for i in range(len(original))]
            offset += len(original)
            change = RepairChange(segment_id=segment["id"], window_id=sample["window_id"], original_text=text,
                                  original_start_us=timerange["start"], original_end_us=timerange["start"] + timerange["duration"],
                                  status="needs_review")
            changes.append(change)
            if error:
                change.reasons.append(error)
                continue
            if any(i is None for i in indices) or indices != list(range(indices[0], indices[0] + len(original))):
                change.reasons.append("API khác/thiếu từ so với text gốc; không sửa chữ hoặc nội suy timing")
                change.recognized_text = " ".join(w.text for w in recognized)
                continue
            terms = [lexical(w) for w in original]
            occurrences = sum(recognized_terms[i:i + len(terms)] == terms for i in range(len(recognized_terms) - len(terms) + 1))
            if occurrences != 1:
                change.reasons.append("Cụm lặp có nhiều vị trí nhận dạng; cần kiểm tra thủ công")
                continue
            timed = [CaptionWord(text=term, start_us=recognized[i].start_us, end_us=recognized[i].end_us)
                     for term, i in zip(original, indices)]
            change.recognized_text = " ".join(recognized[i].text for i in indices)
            if any(min(w.end_us, q["end_us"]) - max(w.start_us, q["start_us"]) >= 100_000
                   for w in timed for q in sample["quiet_intervals"]):
                change.reasons.append("Word timing lấn ≥100 ms vào vùng năng lượng thấp ≥250 ms; cần nghe lại, không tự dời theo RMS")
                continue
            if (material_counts[material["id"]] != 1 or set(segment.get("extra_material_refs", [])) - inert_refs or segment.get("common_keyframes")
                    or segment.get("keyframe_refs") or segment.get("source_timerange") or segment.get("reverse") or segment.get("speed", 1) != 1):
                change.reasons.append("Caption có FX/keyframe/retime hoặc dùng chung material; giữ nguyên để bảo toàn hiệu ứng")
                continue
            try:
                for first, last, layout in timed_chunks(timed, settings, [*settings.protected_phrases, *phrases]):
                    # Preserve silence: API word end is evidence; no tail extends it into a pause.
                    a, b = timed[first].start_us, timed[last - 1].end_us
                    cue_id = uuid5(NAMESPACE_URL, f"{request['unique_key']}:{segment['id']}:{a}:{b}").hex
                    change.cues.append(CaptionCue(cue_id=cue_id, text=layout, start_us=a, end_us=b,
                                                  words=timed[first:last], source_segment_id=segment["id"],
                                                  native_material=sliced_material(material, layout, first, last), native_segment=deepcopy(segment)))
                export = content.get("config", {}).get("export_range") or {"start": 0, "duration": content["duration"]}
                if any(c.start_us < export["start"] or c.end_us > export["start"] + export["duration"] for c in change.cues):
                    raise ValueError("Timing API ngoài vùng xuất; giữ nguyên caption")
                plan = SubtitlePlan(source_fingerprint="", request_fingerprint="", configuration_fingerprint="", unique_key="", cues=change.cues)
                validate_cues(plan, settings, content["duration"])
                change.status = "proposed"
            except ValueError as exc:
                change.cues = []
                change.reasons.append(str(exc))
    by_change = {c.segment_id: c for c in changes}
    while True:
        intervals = []
        for segment, _ in entries:
            change = by_change.get(segment["id"])
            if change and change.status == "proposed":
                intervals.append((change.cues[0].start_us, change.cues[-1].end_us, change))
            else:
                timing = segment["target_timerange"]
                intervals.append((timing["start"], timing["start"] + timing["duration"], None))
        conflicts = []
        for first, second in zip(intervals, intervals[1:]):
            if first[1] > second[0]:
                conflicts.extend(c for c in (first[2], second[2]) if c is not None)
        if not conflicts:
            break
        for change in conflicts:
            change.status, change.cues = "needs_review", []
            change.reasons.append("Timing đề xuất chồng caption lân cận; giữ nguyên để kiểm tra")
    proposed = {c.segment_id for c in changes if c.status == "proposed"}
    return RepairPreview(source_fingerprint=request["source_fingerprint"], request_fingerprint=request["request_fingerprint"],
                         response_fingerprint=json_fingerprint(response), changes=changes,
                         preserved_segment_ids=[s["id"] for s, _ in entries if s["id"] not in proposed],
                         warnings=["Timestamp API là căn cứ đề xuất, chưa kiểm tra cảm quan; không áp offset cố định.",
                                   "Chỉ các mục proposed được áp dụng sau xác nhận. needs_review và caption ngoài cửa sổ giữ nguyên."])


def apply_repair(content: dict, preview: RepairPreview) -> dict:
    result = deepcopy(content)
    existing = {s["id"] for t in result["tracks"] for s in t.get("segments", [])}
    existing |= {m["id"] for rows in result.get("materials", {}).values() if isinstance(rows, list)
                 for m in rows if isinstance(m, dict) and "id" in m}
    materials = result["materials"]["texts"]
    replacements = {}
    for change in preview.changes:
        if change.status != "proposed":
            continue
        if tokens(change.original_text) != [w for cue in change.cues for w in tokens(cue.text)]:
            raise ValueError("Kế hoạch làm đổi nguyên văn phụ đề")
        segments = []
        for i, cue in enumerate(change.cues):
            material, segment = deepcopy(cue.native_material), deepcopy(cue.native_segment)
            sid = segment["id"] if i == 0 else cue.cue_id
            mid = material["id"] if i == 0 else uuid5(NAMESPACE_URL, cue.cue_id + ":text").hex
            if i and (sid in existing or mid in existing):
                raise ValueError("ID phụ đề đề xuất trùng tài nguyên có sẵn")
            existing.update((sid, mid))
            native_words = {"text": [], "start_time": [], "end_time": []}
            for n, word in enumerate(cue.words):
                if n:
                    native_words["text"].append(" ")
                    for key in ("start_time", "end_time"):
                        native_words[key].append((word.start_us - cue.start_us) / 1000)
                native_words["text"].append(word.text)
                native_words["start_time"].append((word.start_us - cue.start_us) / 1000)
                native_words["end_time"].append((word.end_us - cue.start_us) / 1000)
            material.update(id=mid, words=native_words, current_words={"text": [], "start_time": [], "end_time": []})
            segment.update(id=sid, material_id=mid, target_timerange={"start": cue.start_us, "duration": cue.end_us - cue.start_us},
                           render_timerange={"start": 0, "duration": 0})
            if i == 0:
                index = next(index for index, item in enumerate(materials) if item["id"] == mid)
                materials[index] = material
            else:
                materials.append(material)
            segments.append(segment)
        replacements[change.segment_id] = segments
    for track in result["tracks"]:
        track["segments"] = [part for segment in track.get("segments", []) for part in replacements.get(segment["id"], [segment])]
    return result


def preview_text(preview: dict) -> str:
    plan = RepairPreview.model_validate(preview)
    lines = ["XEM TRƯỚC SỬA TIMING — CHƯA GHI DRAFT", "Chỉ chỉnh timing/ngắt dòng; nguyên văn, font, video, audio giữ nguyên.", ""]
    for change in plan.changes:
        lines.append(f"{change.original_start_us/1e6:.3f}–{change.original_end_us/1e6:.3f}s | {change.original_text}")
        if change.status == "proposed":
            lines.extend(f"  → {cue.start_us/1e6:.3f}–{cue.end_us/1e6:.3f}s | {cue.text.replace(chr(10), ' / ')}" for cue in change.cues)
        else:
            lines.append("  GIỮ NGUYÊN / CẦN KIỂM TRA: " + "; ".join(change.reasons))
        lines.append("")
    return "\n".join(lines + plan.warnings)


def verify_repair_scope(before: dict, after: dict, preview: RepairPreview, settings: SubtitleSettings) -> dict:
    restored = deepcopy(after)
    words_preserved = True
    for change in preview.changes:
        if change.status != "proposed":
            continue
        original = next(s for t in before["tracks"] for s in t.get("segments", []) if s["id"] == change.segment_id)
        added_ids = {c.cue_id for c in change.cues[1:]}
        affected = {change.segment_id, *added_ids}
        actual = [s for t in after["tracks"] for s in t.get("segments", []) if s["id"] in affected]
        actual.sort(key=lambda s: s["target_timerange"]["start"])
        text_index = {m["id"]: m for m in after["materials"]["texts"]}
        words_preserved &= tokens(change.original_text) == [word for s in actual for word in tokens(text_payload(text_index[s["material_id"]])["text"])]
        added_materials = {uuid5(NAMESPACE_URL, c.cue_id + ":text").hex for c in change.cues[1:]}
        for track in restored["tracks"]:
            track["segments"] = [deepcopy(original) if s["id"] == change.segment_id else s
                                 for s in track.get("segments", []) if s["id"] not in added_ids]
        original_material = next(m for m in before["materials"]["texts"] if m["id"] == original["material_id"])
        restored["materials"]["texts"] = [deepcopy(original_material) if m["id"] == original_material["id"] else m
                                           for m in restored["materials"]["texts"] if m["id"] not in added_materials]
    classification = settings.without_source_binding()
    classification.caption_segment_ids = [s["id"] for s, _ in caption_entries(before, settings)]
    classification.caption_segment_ids += [c.cue_id for change in preview.changes if change.status == "proposed" for c in change.cues[1:]]
    classification.decorative_text_segment_ids = settings.decorative_text_segment_ids
    caption_entries(after, classification)
    return {"unrequested_structure_unchanged": restored == before, "subtitle_words_preserved": words_preserved,
            "caption_ids_and_nonoverlap_valid": True}
