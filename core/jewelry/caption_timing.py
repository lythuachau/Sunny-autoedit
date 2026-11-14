from __future__ import annotations

from dataclasses import dataclass, field
from itertools import pairwise
from uuid import uuid4

from .caption_display import format_caption, title_case_products
from .caption_phrases import has_internal_sentence_end, pack_phrase_components
from .subtitles import correct_subtitles, spoken_script, spoken_words

POLICY = "two_line_four_words_v4"
DISPLAY_POLICIES = frozenset({"display_aware_v3", POLICY})
SUPPORTED_POLICIES = frozenset(
    {"overlap_safe_v1", "phrase_aware_v2", *DISPLAY_POLICIES}
)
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
        for word in spoken_words(correction.words if correction else audio.mapped_words)
        if word.text.strip()
    ]
    global_reasons = list(correction.warnings) if correction else []
    if timing_source != "recognized_words":
        global_reasons.append(
            "Mốc chữ chưa được xác nhận từ nhận dạng audio; cần căn tay."
        )
    if not words:
        text = spoken_script(canonical_script)
        if text and policy == POLICY:
            components = [
                {
                    "text": text,
                    "start_us": 0,
                    "end_us": audio.duration_us,
                    "reasons": [
                        "Thiếu mốc từ; các cụm hiển thị tạm trong khoảng audio, cần căn tay."
                    ],
                }
            ]
            return _display_rows(
                result,
                _bounded_components(components, settings, products),
                settings,
                products,
                title_case,
                global_reasons,
            )
        if text:
            if policy in DISPLAY_POLICIES:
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

    if policy == POLICY:
        components = _bounded_components(components, settings, products)
    packed = (
        pack_phrase_components(
            components,
            settings,
            canonical_script,
            word_limit=min(settings.first_line_words or 4, 4) * 2,
            products=products or [],
            display_cost=lambda text: _bounded_break_cost(text, settings, products),
        )
        if policy == POLICY
        else pack_phrase_components(components, settings, canonical_script)
        if policy != "overlap_safe_v1"
        else _pack_overlap_components(components, settings)
    )
    return _display_rows(result, packed, settings, products, title_case, global_reasons)


def _bounded_components(components, settings, products):
    limit = min(settings.first_line_words or 4, 4) * 2
    bounded = []
    for component in components:
        units = component["text"].split()
        if len(units) <= limit:
            bounded.append(component)
            continue
        chunks = pack_phrase_components(
            [
                {
                    "text": text,
                    "start_us": index * 300_000,
                    "end_us": (index + 1) * 300_000,
                    "reasons": [],
                }
                for index, text in enumerate(units)
            ],
            settings,
            word_limit=limit,
            products=products or [],
            display_cost=lambda text: _bounded_break_cost(text, settings, products),
        )
        duration = component["end_us"] - component["start_us"]
        if duration < len(chunks):
            raise ValueError(
                "Khoảng audio quá ngắn để hiển thị đủ cụm phụ đề không chồng nhau."
            )
        offset = 0
        previous_end = component["start_us"]
        for index, chunk in enumerate(chunks):
            offset += len(chunk["text"].split())
            end = max(
                previous_end + 1,
                min(
                    component["end_us"] - (len(chunks) - index - 1),
                    component["start_us"] + duration * offset // len(units),
                ),
            )
            bounded.append(
                chunk
                | {
                    "start_us": previous_end,
                    "end_us": end,
                    "reasons": component["reasons"]
                    + chunk["reasons"]
                    + [
                        "Nhóm chữ dài thiếu mốc tách an toàn; đã chia khoảng hiển thị tạm, cần căn tay."
                    ],
                }
            )
            previous_end = end
    return bounded


def _bounded_break_cost(text, settings, products):
    return 4 * max(
        0,
        format_caption(
            text, settings, products, title_case=False, bounded=True
        ).break_cost,
    )


def _display_rows(result, packed, settings, products, title_case, global_reasons):
    policy = result.policy
    if policy in DISPLAY_POLICIES and title_case:
        texts = title_case_products(
            "\n".join(" ".join(row["text"].split()) for row in packed), products
        ).split("\n")
        for row, text in zip(packed, texts, strict=True):
            row["text"] = text
    for index, row in enumerate(packed):
        if policy in DISPLAY_POLICIES:
            display = format_caption(
                row["text"],
                settings,
                products,
                title_case=False,
                bounded=policy == POLICY,
            )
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
