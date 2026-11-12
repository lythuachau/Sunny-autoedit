from __future__ import annotations

import json
import math
import re
from copy import deepcopy
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from .draft_inspection import inspect_content, text_payload
from .draft_store import DraftStore
from .subtitle_layout import align_recognized_words, format_lines, timed_chunks, tokens
from .subtitle_models import CaptionCue, CaptionWord, SubtitlePlan, SubtitleSettings
from .utils import json_fingerprint


ROUTE = "capcut_desktop_timeline"


def milliseconds(value) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError("Timestamp CapCut phải là số mili giây không âm")
    return round(value * 1000)


def subtitle_presence(content: dict, settings: SubtitleSettings) -> dict:
    events = [e for e in inspect_content(content)["events"] if e["category"] == "texts" and e["visible"] and e["in_export"] and e["text"].strip()]
    ids = [str(e["segment_id"]) for e in events]
    declared, decorative = set(settings.caption_segment_ids), set(settings.decorative_text_segment_ids)
    if len(set(ids)) != len(ids) or declared & decorative or (declared | decorative) - set(ids):
        raise ValueError("Phân loại text phụ đề/trang trí có ID trùng, thiếu hoặc mâu thuẫn")
    captions, ambiguous = [], []
    for event in events:
        sid, material = str(event["segment_id"]), event["material"]
        if sid in decorative:
            continue
        if sid in declared or material.get("type") == "subtitle" or material.get("recognize_task_id"):
            captions.append(sid)
        else:
            ambiguous.append({"segment_id": sid, "text": event["text"], "start_us": event["start_us"], "end_us": event["end_us"]})
    return {"status": "existing" if captions else "needs_text_review" if ambiguous else "missing",
            "caption_segment_ids": captions, "ambiguous_texts": ambiguous}


def make_caption_request(content: dict, settings: SubtitleSettings, configuration_fingerprint: str, unique_key: str) -> dict:
    presence = subtitle_presence(content, settings)
    status = "off" if settings.mode == "off" else presence["status"]
    request = {"schema_version": 3, "route": ROUTE, "source_fingerprint": json_fingerprint(content),
               "configuration_fingerprint": configuration_fingerprint, "unique_key": unique_key,
               "language": settings.language, "presence": presence,
               "status": "awaiting_user_captions" if status == "missing" else status,
               "recognition_input": "edited_timeline_in_capcut_desktop",
               "source_upload": False, "local_asr": False, "automatic_desktop_control": False,
               "user_completion_required": True,
               "api_assessment": {"tools": ["auto_caption_submit", "auto_caption_query"],
                                  "accepted_input": "vid or workspace_id/resource_id",
                                  "local_draft_timeline_supported": False,
                                  "vietnamese_recognition_tested": True,
                                  "tested_scope": "3 edited timeline audio excerpts; separate caption-repair workflow"},
               "instructions": ["Draft chưa có phụ đề: báo anh tạo phụ đề tiếng Việt trong CapCut trên đúng timeline đã cắt.",
                                "Chờ anh báo đã tạo xong và lưu draft; không tự điều khiển Desktop hay quét tiếp để tự coi là đã duyệt.",
                                "Không upload audio gốc, không xuất/ghép audio để nhận dạng ngoài, không dùng Whisper/local ASR.",
                                "Sau khi anh báo xong: đọc lại draft, đối chiếu mốc trước phụ đề rồi chia cụm nghĩa; không dùng kế hoạch cũ."]}
    request["request_fingerprint"] = json_fingerprint(request)
    return request


def new_desktop_captions(before: dict, after: dict) -> list[tuple[dict, dict]]:
    for key in ("id", "duration", "canvas_config", "fps"):
        if before.get(key) != after.get(key):
            raise ValueError(f"Bản làm việc thay đổi ngoài phụ đề: {key}")
    if before.get("config", {}).get("export_range") != after.get("config", {}).get("export_range"):
        raise ValueError("Vùng xuất đã đổi trong CapCut")
    old_ids = {s["id"] for t in before.get("tracks", []) for s in t.get("segments", [])}
    old_materials = {m["id"] for rows in before.get("materials", {}).values() if isinstance(rows, list) for m in rows if isinstance(m, dict) and "id" in m}
    all_ids = [m["id"] for rows in after.get("materials", {}).values() if isinstance(rows, list) for m in rows if isinstance(m, dict) and "id" in m]
    if len(all_ids) != len(set(all_ids)):
        raise ValueError("ID tài nguyên trùng trong bản CapCut")
    materials = {m["id"]: m for m in after.get("materials", {}).get("texts", [])}
    result, ids, mids = [], set(), set()
    export = before.get("config", {}).get("export_range") or {"start": 0, "duration": before["duration"]}
    for track in after.get("tracks", []):
        for segment in track.get("segments", []):
            if segment["id"] in ids:
                raise ValueError("ID segment trùng trong bản CapCut")
            ids.add(segment["id"])
            if segment["id"] in old_ids:
                continue
            material = materials.get(segment.get("material_id"), {})
            if track.get("type") != "text" or material.get("type") != "subtitle" or material.get("id") in old_materials:
                raise ValueError("Bản làm việc có phần thêm mới không phải phụ đề CapCut")
            timing = segment.get("target_timerange") or {}
            start, duration = timing.get("start", -1), timing.get("duration", 0)
            if (not track.get("visible", True) or not segment.get("visible", True) or duration <= 0
                    or start < export["start"] or start + duration > export["start"] + export["duration"]):
                raise ValueError("Phụ đề ẩn, rỗng hoặc ngoài vùng timeline đã duyệt")
            if (segment.get("extra_material_refs") or segment.get("common_keyframes") or segment.get("keyframe_refs")
                    or segment.get("source_timerange") or segment.get("reverse") or segment.get("speed", 1) != 1):
                raise ValueError("Cần phụ đề CapCut thường, chưa gắn FX/keyframe hoặc retime")
            if not text_payload(material).get("text", "").strip():
                raise ValueError("Phụ đề CapCut rỗng")
            result.append((segment, material))
            mids.add(material["id"])
    restored = deepcopy(after)
    new_ids = {s["id"] for s, _ in result}
    old_track_ids = {t["id"] for t in before.get("tracks", [])}
    for track in restored.get("tracks", []):
        track["segments"] = [s for s in track.get("segments", []) if s["id"] not in new_ids]
    restored["tracks"] = [t for t in restored.get("tracks", []) if t.get("segments") or t["id"] in old_track_ids]
    if restored.get("tracks") != before.get("tracks"):
        raise ValueError("Video, audio, thứ tự cắt hoặc text có sẵn đã thay đổi; dừng nhập phụ đề")
    restored.setdefault("materials", {}).setdefault("texts", [])[:] = [m for m in restored.get("materials", {}).get("texts", []) if m["id"] not in mids]
    if {k: v for k, v in before.get("materials", {}).items() if v} != {k: v for k, v in restored.get("materials", {}).items() if v}:
        raise ValueError("Tài nguyên ngoài phụ đề bị thay đổi trong bản làm việc")
    if not result:
        raise ValueError("Chưa có phụ đề mới do CapCut tạo; tác vụ vẫn chờ CapCut, không dùng ASR thay thế")
    return sorted(result, key=lambda item: item[0]["target_timerange"]["start"])


def sliced_material(material: dict, layout: str, first: int, last: int) -> dict:
    result = deepcopy(material)
    payload = text_payload(material)
    original_tokens = list(re.finditer(r"\S+", payload["text"]))[first:last]
    output_tokens = list(re.finditer(r"\S+", layout))
    if [m.group() for m in original_tokens] != [m.group() for m in output_tokens]:
        raise ValueError("Chia phụ đề làm thay đổi nguyên văn CapCut")
    styles = payload.get("styles", [])
    if not styles:
        raise ValueError("Phụ đề CapCut thiếu kiểu chữ gốc")
    mapping = {}
    for old, new in zip(original_tokens, output_tokens):
        mapping.update({new.start() + i: old.start() + i for i in range(len(new.group()))})
    spans, previous = [], original_tokens[0].start()
    for index in range(len(layout)):
        previous = mapping.get(index, previous)
        candidates = [s for s in styles if len(s.get("range", [])) == 2 and s["range"][0] <= previous < s["range"][1]]
        if not candidates:
            raise ValueError("Khoảng style CapCut thiếu ký tự phụ đề")
        style = {k: deepcopy(v) for k, v in candidates[0].items() if k != "range"}
        if spans and {k: v for k, v in spans[-1].items() if k != "range"} == style:
            spans[-1]["range"][1] = index + 1
        else:
            spans.append({**style, "range": [index, index + 1]})
    payload.update(text=layout, styles=spans)
    result.update(content=json.dumps(payload, ensure_ascii=False), base_content=layout, recognize_text=layout)
    return result


def build_desktop_subtitle_plan(request: dict, before: dict, after: dict, settings: SubtitleSettings, phrases: list[str]) -> SubtitlePlan:
    entries = new_desktop_captions(before, after)
    transcript = " ".join(" ".join(tokens(text_payload(m)["text"])) for _, m in entries)
    for phrase in phrases:
        if not phrase.strip() or " ".join(tokens(phrase)).casefold() not in transcript.casefold() or len(tokens(phrase)) > settings.maximum_words_per_line:
            raise ValueError("Cụm nghĩa phải có trong phụ đề CapCut và vừa giới hạn một dòng")
    protected = [*settings.protected_phrases, *phrases]
    cues, warnings = [], []
    for segment, material in entries:
        start, duration = (segment["target_timerange"][k] for k in ("start", "duration"))
        text = text_payload(material)["text"]
        native = material.get("words") or {}
        arrays = [native.get(k, []) for k in ("text", "start_time", "end_time")]
        if any(not isinstance(x, list) for x in arrays) or len({len(x) for x in arrays}) != 1:
            raise ValueError("Word timing CapCut thiếu mảng/từ; không tự ước lượng")
        records = [{"text": t, "start_time": a, "end_time": b} for t, a, b in zip(*arrays)]
        for record in records:
            end = milliseconds(record["end_time"])
            if duration < end <= duration + 50_000:
                record["end_time"] = duration / 1000
                warnings.append("Đã giới hạn sai số làm tròn word timing ≤50 ms ở cuối caption CapCut")
        words = align_recognized_words({"text": text, "start_time": 0, "end_time": duration/1000, "words": records}, milliseconds)
        words = [CaptionWord(text=w.text, start_us=start+w.start_us, end_us=start+w.end_us) for w in words]
        if words:
            parts, offsets = [], [0]
            for w in words:
                offsets.append(offsets[-1] + len(tokens(w.text)))
            for first, last, layout in timed_chunks(words, settings, protected):
                end = min(words[last-1].end_us + settings.tail_ms*1000, start+duration,
                          words[last].start_us if last < len(words) else start+duration,
                          words[first].start_us + settings.maximum_duration_ms*1000)
                parts.append((words[first].start_us, end, layout, words[first:last], offsets[first], offsets[last]))
        else:
            layout = format_lines(text, settings, protected)
            if layout is None or duration > settings.maximum_duration_ms*1000:
                raise ValueError("CapCut chưa lưu word timing đủ để chia câu dài; giữ kết quả và dừng, không dùng Whisper/local ASR")
            warnings.append("Caption ngắn thiếu word timing: giữ nguyên timing do CapCut tạo")
            parts = [(start, start+duration, layout, [], 0, len(tokens(text)))]
        for a, b, layout, timed, first, last in parts:
            cid = uuid5(NAMESPACE_URL, f"{request['unique_key']}:{segment['id']}:{a}:{b}:{layout}").hex
            cues.append(CaptionCue(cue_id=cid, text=layout, start_us=a, end_us=b, words=timed,
                                  source_segment_id=segment["id"], native_material=sliced_material(material, layout, first, last),
                                  native_segment=deepcopy(segment)))
    plan = SubtitlePlan(source_fingerprint=request["source_fingerprint"], configuration_fingerprint=request["configuration_fingerprint"],
                        request_fingerprint=request["request_fingerprint"], unique_key=request["unique_key"], provenance=ROUTE,
                        recognition_fingerprint=json_fingerprint(after), cues=cues, warnings=sorted(set(warnings)))
    validate_cues(plan, settings, after["duration"])
    return plan


def validate_cues(plan: SubtitlePlan, settings: SubtitleSettings, duration: int) -> None:
    previous_end, ids = 0, set()
    for cue in plan.cues:
        if cue.cue_id in ids or not previous_end <= cue.start_us < cue.end_us <= duration:
            raise ValueError("Phụ đề bị trùng ID, chồng lấn hoặc vượt timeline")
        if cue.end_us-cue.start_us > settings.maximum_duration_ms*1000:
            raise ValueError("Phụ đề vượt thời lượng đã duyệt")
        lines = cue.text.splitlines()
        if not lines or len(lines) > settings.maximum_lines or any(not tokens(l) or len(tokens(l)) > settings.maximum_words_per_line for l in lines):
            raise ValueError("Phụ đề vượt giới hạn dòng/từ đã duyệt")
        if cue.words and (tokens(cue.text) != tokens(" ".join(w.text for w in cue.words)) or
                          any(not cue.start_us <= w.start_us < w.end_us <= cue.end_us for w in cue.words)):
            raise ValueError("Nội dung/timing từ không khớp cue phụ đề")
        if cue.words and (cue.start_us != cue.words[0].start_us or any(a.end_us > b.start_us for a, b in zip(cue.words, cue.words[1:]))):
            raise ValueError("Phụ đề bắt đầu trước lời thoại hoặc word timing chồng lấn")
        ids.add(cue.cue_id)
        previous_end = cue.end_us


def append_subtitles(content: dict, plan: SubtitlePlan, settings: SubtitleSettings) -> int:
    if plan.provenance != ROUTE or not plan.recognition_fingerprint:
        raise ValueError("Chỉ nhận phụ đề CapCut Desktop từ timeline; kế hoạch API nguồn cũ đã ngừng áp dụng")
    validate_cues(plan, settings, int(content.get("duration", 0)))
    if not plan.cues:
        return 0
    existing = {str(x.get("id")) for t in content.get("tracks", []) for x in t.get("segments", [])}
    existing |= {str(m.get("id")) for rows in content.get("materials", {}).values() if isinstance(rows, list) for m in rows if isinstance(m, dict)}
    track_id = uuid5(NAMESPACE_URL, plan.unique_key + ":subtitle-track").hex
    if any(c.cue_id in existing or uuid5(NAMESPACE_URL, c.cue_id + ":text").hex in existing for c in plan.cues) or any(t.get("id") == track_id for t in content.get("tracks", [])):
        raise ValueError("Phụ đề đã có trên timeline; không thêm trùng")
    track = {"id": track_id, "type": "text", "flag": 0, "attribute": 0, "name": "Phụ đề · CapCut Timeline", "is_default_name": False, "segments": []}
    materials = content.setdefault("materials", {}).setdefault("texts", [])
    layer = 1 + max((int(s.get("render_index", 0)) for t in content.get("tracks", []) for s in t.get("segments", [])), default=0)
    for cue in plan.cues:
        if not cue.native_material or not cue.native_segment or text_payload(cue.native_material).get("text") != cue.text:
            raise ValueError("Thiếu mẫu phụ đề nguyên bản từ CapCut")
        material, segment = deepcopy(cue.native_material), deepcopy(cue.native_segment)
        mid = uuid5(NAMESPACE_URL, cue.cue_id + ":text").hex
        words = {"text": [], "start_time": [], "end_time": []}
        for index, word in enumerate(cue.words):
            if index:
                words["text"].append(" ")
                words["start_time"].append(words["end_time"][-1])
                words["end_time"].append(words["end_time"][-1])
            words["text"].append(word.text)
            words["start_time"].append((word.start_us-cue.start_us)/1000)
            words["end_time"].append((word.end_us-cue.start_us)/1000)
        material.update(id=mid, words=words, current_words={"text": [], "start_time": [], "end_time": []})
        segment.update(id=cue.cue_id, material_id=mid, source_timerange=None,
                       target_timerange={"start": cue.start_us, "duration": cue.end_us-cue.start_us},
                       render_timerange={"start": 0, "duration": 0}, render_index=layer, track_render_index=layer)
        materials.append(material)
        track["segments"].append(segment)
    content.setdefault("tracks", []).append(track)
    return len(plan.cues)


class CaptionOverlayStore(DraftStore):
    def __init__(self, source: str, content: dict):
        self.source = Path(source).resolve()
        self.content = content

    def load(self, draft_path):
        path, data = super().load(draft_path)
        return (path, deepcopy(self.content)) if self.draft_dir_for_content(path).resolve() == self.source else (path, data)
