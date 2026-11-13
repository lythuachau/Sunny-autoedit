from __future__ import annotations

from dataclasses import dataclass, field
from itertools import pairwise
from uuid import uuid4

from .caption_display import format_caption, title_case_products
from .caption_phrases import has_internal_sentence_end, pack_phrase_components
from .subtitles import correct_subtitles, spoken_script

POLICY = "display_aware_v3"
SUPPORTED_POLICIES = frozenset({"overlap_safe_v1", "phrase_aware_v2", POLICY})
REPORT_NAME = "sunny_caption_review.json"


@dataclass
class CaptionLayout:
    rows: list[dict] = field(default_factory=list)
    review_items: list[dict] = field(default_factory=list)
    merged_overlap_count: int = 0
    policy: str = POLICY

    def report(self) -> dict:
        return {
            "policy": self.policy,
            "caption_count": len(self.rows),
            "manual_count": len(self.review_items),
            "merged_overlap_count": self.merged_overlap_count,
            "review_items": self.review_items,
            "rows": self.rows,
            "audio_rewritten": False,
            "word_timestamps_rewritten": False,
        }


def layout_captions(
    audio,
    settings,
    canonical_script: str = "",
    *,
    timing_source="recognized_words",
    policy=POLICY,
    products: list[str] | None = None,
    title_case=True,
) -> CaptionLayout:
    if policy not in SUPPORTED_POLICIES:
        raise ValueError("Phiên bản chia phụ đề chưa được hỗ trợ")
    result = CaptionLayout(policy=policy)
    correction = (
        correct_subtitles(audio, canonical_script) if canonical_script.strip() else None
    )
    words = [
        word
        for word in (correction.words if correction else audio.mapped_words)
        if word.text.strip()
    ]
    global_reasons = list(correction.warnings) if correction else []
    if timing_source != "recognized_words":
        global_reasons.append(
            "Mốc chữ chưa được xác nhận từ nhận dạng audio; cần căn tay."
        )
    if not words:
        text = spoken_script(canonical_script)
        if text:
            if policy == POLICY:
                text = format_caption(
                    text, settings, products, title_case=title_case
                ).text
            result.rows.append(
                {"text": text, "start_us": 0, "duration_us": audio.duration_us}
            )
        result.review_items.append(
            _review_item(
                0 if text else None,
                text,
                0,
                audio.duration_us,
                [
                    "Thiếu mốc từ; khoảng hiển thị tạm là toàn bộ audio, cần chia và căn tay."
                ],
            )
        )
        return result

    suffix_start = [word.start_us for word in words]
    for index in range(len(words) - 2, -1, -1):
        suffix_start[index] = min(suffix_start[index], suffix_start[index + 1])

    components = []
    start_index = 0
    prefix_end = 0
    for index, word in enumerate(words):
        prefix_end = max(prefix_end, word.end_us)
        if index + 1 == len(words) or prefix_end <= suffix_start[index + 1]:
            group = words[start_index : index + 1]
            text = " ".join(item.text.strip() for item in group)
            start = min(item.start_us for item in group)
            end = max(item.end_us for item in group)
            reasons = []
            if policy != "overlap_safe_v1" and has_internal_sentence_end(text):
                reasons.append(
                    "Một nhóm mốc nhận dạng chứa cả cuối câu và đầu ý sau; cần kiểm tra/chia tay."
                )
            if any(right.start_us < left.start_us for left, right in pairwise(group)):
                reasons.append("Mốc từ đi lùi; đã giữ cụm chung để không chồng phụ đề.")
            if (
                len(text.split()) > settings.max_words
                or len(text) > settings.max_characters
            ):
                reasons.append(
                    "Cụm không thể tách an toàn theo giới hạn chữ; cần chia tay."
                )
            if end - start > 8_000_000:
                reasons.append("Cụm kéo dài trên 8 giây; cần kiểm tra nhịp chữ.")
            if start < 0 or end > audio.duration_us:
                reasons.append(
                    "Mốc hiển thị vượt audio; đã giới hạn phần hiển thị trong draft."
                )
            components.append(
                {
                    "text": text,
                    "start_us": max(0, min(start, audio.duration_us - 1)),
                    "end_us": min(audio.duration_us, max(end, 1)),
                    "reasons": reasons,
                }
            )
            result.merged_overlap_count += len(group) - 1
            start_index = index + 1

    packed = (
        pack_phrase_components(components, settings, canonical_script)
        if policy != "overlap_safe_v1"
        else _pack_overlap_components(components, settings)
    )
    if policy == POLICY and title_case:
        texts = title_case_products(
            "\n".join(" ".join(row["text"].split()) for row in packed), products
        ).split("\n")
        for row, text in zip(packed, texts, strict=True):
            row["text"] = text
    for index, row in enumerate(packed):
        if policy == POLICY:
            display = format_caption(row["text"], settings, products, title_case=False)
            row["text"] = display.text
            row["reasons"] += display.warnings
        duration = row["end_us"] - row["start_us"]
        result.rows.append(
            {
                "text": row["text"],
                "start_us": row["start_us"],
                "duration_us": duration,
            }
        )
        if row["reasons"] or global_reasons:
            result.review_items.append(
                _review_item(
                    index,
                    row["text"],
                    row["start_us"],
                    duration,
                    row["reasons"] + global_reasons,
                )
            )
    return result


def _pack_overlap_components(components, settings):
    packed = []
    for component in components:
        previous = packed[-1] if packed else None
        combined = f"{previous['text']} {component['text']}" if previous else ""
        if (
            previous
            and not previous["reasons"]
            and not component["reasons"]
            and len(combined.split()) <= settings.max_words
            and len(combined) <= settings.max_characters
            and component["end_us"] - previous["start_us"] <= 8_000_000
        ):
            previous["text"] = combined
            previous["end_us"] = component["end_us"]
        else:
            packed.append(component)
    return packed


def _review_item(index, text, start, duration, reasons) -> dict:
    return {
        "caption_index": index,
        "text": text,
        "start_us": start,
        "duration_us": duration,
        "reasons": list(dict.fromkeys(reasons)),
        "marker_label": f"SUNNY · PHỤ ĐỀ CẦN SỬA · {text}"[:120],
    }


def add_review_markers(content: dict, report: dict) -> None:
    captions = [
        segment
        for track in content.get("tracks", [])
        if track.get("type") == "text" and track.get("name") == "Captions"
        for segment in track.get("segments", [])
    ]
    if not report["review_items"]:
        return
    marks = content.get("time_marks") or {}
    content["time_marks"] = marks
    marks.setdefault("id", str(uuid4()).upper())
    items = marks.setdefault("mark_items", [])
    for review in report["review_items"]:
        marker_id = str(uuid4()).upper()
        items.append(
            {
                "id": marker_id,
                "time_range": {"start": review["start_us"], "duration": 0},
                "color": "#00c1cd",
                "title": review["marker_label"],
            }
        )
        review["marker_id"] = marker_id
        index = review["caption_index"]
        review["segment_id"] = captions[index]["id"] if index is not None else None


def inspect_review_report(content: dict, report: dict, expected: dict) -> list[str]:
    issues = []
    if not isinstance(report, dict):
        return ["Báo cáo phụ đề sai định dạng"]
    for key in (
        "policy",
        "rows",
        "caption_count",
        "manual_count",
        "merged_overlap_count",
        "audio_rewritten",
        "word_timestamps_rewritten",
    ):
        if report.get(key) != expected[key]:
            issues.append("Báo cáo căn phụ đề không khớp kế hoạch đã chốt")
    actual_reviews = report.get("review_items", [])
    if not isinstance(actual_reviews, list) or any(
        not isinstance(item, dict) for item in actual_reviews
    ):
        return issues + ["Danh sách phụ đề cần sửa tay sai định dạng"]
    if len(actual_reviews) != len(expected["review_items"]):
        issues.append("Thiếu danh sách cụm phụ đề cần sửa tay")
    marks = {
        item.get("id"): item
        for item in (content.get("time_marks") or {}).get("mark_items", [])
    }
    captions = [
        segment
        for track in content.get("tracks", [])
        if track.get("type") == "text" and track.get("name") == "Captions"
        for segment in track.get("segments", [])
    ]
    for actual, wanted in zip(actual_reviews, expected["review_items"]):
        if any(actual.get(key) != value for key, value in wanted.items()):
            issues.append("Nội dung cụm phụ đề cần sửa tay không khớp kế hoạch")
        mark = marks.get(actual.get("marker_id"), {})
        if mark.get("title") != wanted["marker_label"] or mark.get("time_range") != {
            "start": wanted["start_us"],
            "duration": 0,
        }:
            issues.append("Thiếu hoặc lệch điểm đánh dấu phụ đề trên timeline")
        index = wanted["caption_index"]
        if index is not None and (
            index >= len(captions)
            or actual.get("segment_id") != captions[index].get("id")
        ):
            issues.append("Điểm đánh dấu không gắn đúng clip phụ đề")
    return list(dict.fromkeys(issues))
