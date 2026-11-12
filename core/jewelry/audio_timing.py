from __future__ import annotations

from bisect import bisect_left, bisect_right
from itertools import pairwise
from math import ceil, floor


def align_beats_to_words(
    beats: list[dict],
    words: list,
    *,
    minimum_us: int,
    maximum_us: int,
    recognized: bool,
    fps: int = 30,
) -> tuple[list[dict], dict]:
    report = {
        "mode": "estimated_script",
        "cut_count": max(0, len(beats) - 1),
        "word_aligned_count": 0,
        "inside_word_count": 0,
        "boundaries": [],
        "warnings": [],
    }
    if not recognized or not words:
        report["warnings"].append(
            "Nhịp cảnh còn ước lượng; chưa có timestamp từ nhận dạng để căn điểm cắt."
        )
        return beats, report
    if len(words) > 50000 or len(beats) > 2500:
        report["warnings"].append(
            "Timestamp từ vượt giới hạn; giữ nhịp cũ và chờ kiểm tra."
        )
        return beats, report
    count = len(beats)
    if not count:
        return beats, report
    total_frames = round(sum(beat["duration_us"] for beat in beats) * fps / 1_000_000)
    minimum, maximum = (
        ceil(minimum_us * fps / 1_000_000),
        floor(maximum_us * fps / 1_000_000),
    )
    if not count * minimum <= total_frames <= count * maximum:
        report["warnings"].append(
            "Giới hạn nhịp không đủ chỗ căn từ trên lưới frame; giữ kế hoạch và chờ kiểm tra."
        )
        return beats, report
    desired = []
    cursor = 0
    for beat in beats[:-1]:
        cursor += beat["duration_us"]
        desired.append(round(cursor * fps / 1_000_000))
    protected = []
    overlap_count = 0
    reversals = sum(right.start_us < left.start_us for left, right in pairwise(words))
    if reversals:
        report["warnings"].append(
            f"Có {reversals} mốc từ lùi; chỉ hợp vùng bảo vệ khi căn cảnh, không sửa thứ tự lời hoặc timestamp gốc."
        )
    ordered = sorted(
        enumerate(words), key=lambda item: (item[1].start_us, item[1].end_us, item[0])
    )
    for original_index, word in ordered:
        if protected and word.start_us < protected[-1]["end"]:
            protected[-1]["end"] = max(protected[-1]["end"], word.end_us)
            protected[-1]["indexes"].append(original_index)
            overlap_count += 1
        else:
            protected.append(
                {
                    "start": word.start_us,
                    "end": word.end_us,
                    "indexes": [original_index],
                }
            )
    for group in protected:
        group["text"] = " ".join(
            words[index].text for index in sorted(group["indexes"])
        )
    starts = [word["start"] for word in protected]
    ends = [word["end"] for word in protected]
    report["overlapping_word_count"] = overlap_count
    report["timestamp_reversal_count"] = reversals
    tolerance = 1_000_000 / fps / 2

    def boundary(frame):
        time_us = frame * 1_000_000 // fps
        index = bisect_left(ends, time_us)
        inside = (
            index < len(protected)
            and starts[index] + tolerance < time_us < ends[index] - tolerance
        )
        sentence = index > 0 and protected[index - 1]["text"].rstrip().endswith(
            (".", "!", "?", ";", ":", ",", "…")
        )
        return time_us, inside, sentence

    previous = {0: 0.0}
    parents = []
    radius = ceil(0.75 * fps)
    for index, target in enumerate(desired, 1):
        low = max(
            index * minimum, total_frames - (count - index) * maximum, target - radius
        )
        high = min(
            index * maximum, total_frames - (count - index) * minimum, target + radius
        )
        current, choices = {}, {}
        for frame in range(low, high + 1):
            eligible = [
                (score, old)
                for old, score in previous.items()
                if minimum <= frame - old <= maximum
            ]
            if not eligible:
                continue
            score, old = min(eligible)
            _, inside, sentence = boundary(frame)
            current[frame] = (
                score
                + (1000 if inside else 0)
                + abs(frame - target) / fps
                - (0.2 if sentence and not inside else 0)
            )
            choices[frame] = old
        if not current:
            report["warnings"].append(
                "Chưa tìm được chuỗi điểm cắt hợp lệ; giữ nguyên kế hoạch."
            )
            return beats, report
        parents.append(choices)
        previous = current
    feasible = [
        (score, frame)
        for frame, score in previous.items()
        if minimum <= total_frames - frame <= maximum
    ]
    if not feasible:
        report["warnings"].append(
            "Cảnh cuối chưa đủ độ dài để căn theo từ; giữ nguyên kế hoạch."
        )
        return beats, report
    _, last = min(feasible)
    cuts = []
    for choices in reversed(parents):
        cuts.append(last)
        last = choices[last]
    cuts.reverse()
    frames = [0, *cuts, total_frames]
    aligned = []
    for index, beat in enumerate(beats):
        start, end = (
            frames[index] * 1_000_000 // fps,
            frames[index + 1] * 1_000_000 // fps,
        )
        spoken = " ".join(
            word["text"]
            for word in protected[bisect_right(ends, start) : bisect_left(starts, end)]
        )
        aligned.append(beat | {"duration_us": end - start, "spoken_text": spoken})
    for target, frame in zip(desired, cuts):
        time_us, inside, _ = boundary(frame)
        report["boundaries"].append(
            {
                "time_us": time_us,
                "shift_ms": round((frame - target) * 1000 / fps, 2),
                "inside_word": inside,
            }
        )
    report.update(
        mode="recognized_word_boundaries",
        inside_word_count=sum(item["inside_word"] for item in report["boundaries"]),
    )
    report["frame_tolerance_ms"] = round(1000 / fps / 2, 2)
    report["word_aligned_count"] = len(cuts) - report["inside_word_count"]
    if report["inside_word_count"]:
        report["warnings"].append(
            f"Còn {report['inside_word_count']} điểm cắt nằm trong từ để giữ giới hạn nhịp; cần xem/nghe lại."
        )
    return aligned, report
