from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from itertools import pairwise
from math import ceil, floor

_DANGLING_PREV_WORDS: frozenset[str] = frozenset(
    {
        "càng", "rất", "quá", "đang", "sẽ", "đã", "được", "bị", "vào", "lên",
        "xuống", "ra", "về", "của", "các", "những", "một", "hai", "ba", "bốn",
        "năm", "mấy", "chơi", "đeo", "có", "làm", "đi", "sức", "trang", "thể",
        "trong", "đáng", "vòng", "việc", "chất", "hoạt", "tình", "cách", "không",
        "chỉ", "rồi", "với", "và", "hoặc", "hay", "là", "để", "cho", "từ", "tại",
        "khi", "nếu", "như", "nên", "thì", "mà", "vì", "do", "bởi", "nhưng",
        "tuy", "giúp", "cần", "phải", "muốn", "thấy", "nói", "biết", "dùng",
        "giữ", "bảo", "tránh", "hạn", "chế", "tiếp", "xúc", "khuân", "vác", "tập",
        "rửa", "giặt", "bôi", "ngâm", "cất", "tháo", "mang", "thấm", "dần",
        "nhìn", "cảm", "giác", "tăng", "tuổi", "thọ", "lưu", "ý", "dưỡng",
        "kinh", "nghiệm", "hiệu", "quả", "thời", "gian", "sinh", "nhẹ", "nhàng",
        "va", "đập", "trầy", "xước", "nứt", "vỡ", "an", "toàn", "mồ", "hơi",
        "bề", "mặt", "găng", "dầu", "nước", "dễ", "tức",
    }
)
_CLAUSE_STARTER_WORDS: frozenset[str] = frozenset(
    {
        "nhưng", "vì", "nên", "nếu", "khi", "hoặc", "còn", "mà", "thì", "để",
        "giúp", "chứ", "tuy", "do", "sau", "trước", "cuối", "đầu", "tip", "tips",
        "một", "hai", "ba", "bốn", "năm", "1.", "2.", "3.", "4.", "5.",
    }
)
_CONNECTOR_BEFORE_CAP: frozenset[str] = frozenset(
    {"của", "với", "tại", "và", "là", "ở", "trong", "cho", "từ", "về", "như"}
)
_SENTENCE_END_PUNCT: tuple[str, ...] = (".", "!", "?", "…")
_CLAUSE_END_PUNCT: tuple[str, ...] = (",", ";", ":")
_ENUM_MARKER_RE = re.compile(r"^\d+[.)]$")
_SECTION_CUE_WORDS: frozenset[str] = frozenset(
    {"tip", "tips", "một", "hai", "ba", "bốn", "năm", "cuối"}
)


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


def _merge_protected_words(words: list) -> tuple[list[dict], int, int]:
    """Sort words and coalesce overlapping/reversed timestamps without mutating speech order."""
    protected: list[dict] = []
    overlap_count = 0
    reversals = sum(right.start_us < left.start_us for left, right in pairwise(words))
    ordered = sorted(
        enumerate(words), key=lambda item: (item[1].start_us, item[1].end_us, item[0])
    )
    for original_index, word in ordered:
        text = str(getattr(word, "text", "") or "").strip()
        if not text:
            continue
        if protected and word.start_us < protected[-1]["end"]:
            protected[-1]["end"] = max(protected[-1]["end"], word.end_us)
            protected[-1]["indexes"].append(original_index)
            protected[-1]["texts"].append(text)
            overlap_count += 1
        else:
            protected.append(
                {
                    "start": word.start_us,
                    "end": word.end_us,
                    "indexes": [original_index],
                    "texts": [text],
                }
            )
    for group in protected:
        group["text"] = " ".join(group["texts"]).strip()
    return protected, overlap_count, reversals


def _solve_frame_dp(
    candidates: list[tuple[int, float, str, bool]],
    total_frames: int,
    min_f: int,
    tgt_f: int,
    max_f: int,
    fps: int,
) -> list[tuple[int, float, str, bool]] | None:
    """Find minimum-cost cut chain from frame 0 to total_frames respecting pacing bounds."""
    n = len(candidates)
    inf = 1e18
    dp = [inf] * n
    parent = [-1] * n
    dp[0] = 0.0
    min_last = max(1, min(min_f, max(15, min_f // 2)))

    for j in range(1, n):
        fj, cj, _, _ = candidates[j]
        is_last = j == n - 1
        best = inf
        best_i = -1
        for i in range(j - 1, -1, -1):
            fi = candidates[i][0]
            df = fj - fi
            if df > max_f:
                break
            if df < min_f and not is_last:
                continue
            if is_last and df < min_f:
                if df < min_last:
                    continue
                tail_pen = 40.0
            else:
                tail_pen = 0.0
            cost = dp[i] + cj + tail_pen + 0.25 * abs((df - tgt_f) / fps)
            if cost < best:
                best = cost
                best_i = i
        dp[j] = best
        parent[j] = best_i

    if parent[-1] < 0 or dp[-1] >= inf * 0.5:
        return None
    path: list[tuple[int, float, str, bool]] = []
    cur = n - 1
    while cur >= 0:
        path.append(candidates[cur])
        cur = parent[cur]
    path.reverse()
    return path


def build_sentence_first_beats(
    words: list,
    *,
    total_duration_us: int,
    minimum_us: int,
    target_us: int,
    maximum_us: int,
    fps: int = 30,
) -> tuple[list[dict], dict]:
    """Build 30fps beats directly from recognized word timestamps, prioritizing sentence/clause starts."""
    fallback_report = {
        "mode": "estimated_script",
        "cut_count": 0,
        "word_aligned_count": 0,
        "inside_word_count": 0,
        "sentence_cut_count": 0,
        "clause_cut_count": 0,
        "mid_phrase_cut_count": 0,
        "boundaries": [],
        "warnings": [],
    }
    if not words or total_duration_us <= 0 or len(words) > 50000:
        return [], fallback_report

    protected, overlap_count, reversals = _merge_protected_words(words)
    if not protected:
        return [], fallback_report

    total_frames = max(1, round(total_duration_us * fps / 1_000_000))
    min_f = max(1, ceil(minimum_us * fps / 1_000_000))
    max_f = max(min_f, floor(maximum_us * fps / 1_000_000))
    tgt_f = max(min_f, min(max_f, round(target_us * fps / 1_000_000)))
    warnings: list[str] = []
    if reversals:
        warnings.append(
            f"Có {reversals} mốc từ lùi; chỉ hợp vùng bảo vệ khi căn cảnh, không sửa thứ tự lời hoặc timestamp gốc."
        )

    if total_frames <= max_f:
        dur_us = total_frames * 1_000_000 // fps
        full_text = " ".join(g["text"] for g in protected)
        return (
            [
                {
                    "duration_us": dur_us,
                    "clause_text": full_text,
                    "spoken_text": full_text,
                    "shot_title": "Câu 1",
                    "shot_description": "",
                    "boundary_kind": "START",
                }
            ],
            {
                "mode": "sentence_first_word_boundaries",
                "cut_count": 0,
                "word_aligned_count": 0,
                "inside_word_count": 0,
                "sentence_cut_count": 0,
                "clause_cut_count": 0,
                "mid_phrase_cut_count": 0,
                "overlapping_word_count": overlap_count,
                "timestamp_reversal_count": reversals,
                "boundaries": [],
                "warnings": warnings,
            },
        )

    half_frame_us = 1_000_000 / fps / 2
    by_frame: dict[int, tuple[float, str, bool]] = {0: (0.0, "START", False)}

    for i in range(1, len(protected)):
        prev_g = protected[i - 1]
        next_g = protected[i]
        gap_us = max(0, next_g["start"] - prev_g["end"])
        cut_us = next_g["start"] - min(gap_us // 2, 40_000)
        cut_us = max(prev_g["end"], min(next_g["start"], cut_us))
        frame = round(cut_us * fps / 1_000_000)
        if frame * 1_000_000 / fps < prev_g["end"] - half_frame_us:
            frame = ceil(prev_g["end"] * fps / 1_000_000)
        if frame <= 0 or frame >= total_frames:
            continue

        q_us = frame * 1_000_000 // fps
        inside = prev_g["start"] + half_frame_us < q_us < prev_g["end"] - half_frame_us
        if inside:
            # Prefer stepping forward to clean gap edge if still inside timeline
            cand_f = ceil(prev_g["end"] * fps / 1_000_000)
            if 0 < cand_f < total_frames:
                frame = cand_f
                q_us = frame * 1_000_000 // fps
                inside = False

        prev_t = prev_g["text"]
        next_t = next_g["text"]
        prev_clean = re.sub(r"[^\wÀ-ỹ]", "", prev_t).casefold()
        next_clean = re.sub(r"[^\wÀ-ỹ.]", "", next_t).casefold()
        prev_prev_t = protected[i - 2]["text"] if i >= 2 else ""

        is_enum_prev = bool(_ENUM_MARKER_RE.match(prev_t.strip()))
        prev_after_sentence = prev_prev_t.rstrip().endswith(_SENTENCE_END_PUNCT)
        is_orphan_starter = is_enum_prev or (
            prev_after_sentence and not prev_t.rstrip().endswith(_SENTENCE_END_PUNCT)
        )

        is_sent_punct = prev_t.rstrip().endswith(_SENTENCE_END_PUNCT) and not is_enum_prev
        is_next_cue = bool(_ENUM_MARKER_RE.match(next_t.strip())) or (
            next_clean.rstrip(".") in _SECTION_CUE_WORDS
            and next_t[:1].isupper()
            and (prev_after_sentence or prev_t.rstrip().endswith(_SENTENCE_END_PUNCT) or gap_us >= 100_000)
        )
        is_cap_start = (
            next_t[:1].isupper()
            and (gap_us >= 80_000 or prev_clean not in _DANGLING_PREV_WORDS)
            and prev_clean not in _CONNECTOR_BEFORE_CAP
        )
        is_clause_punct = prev_t.rstrip().endswith(_CLAUSE_END_PUNCT)

        if is_orphan_starter:
            cost, kind = 55.0, "ORPHAN_STARTER"
        elif is_sent_punct or is_next_cue:
            cost, kind = 0.0, "SENTENCE"
        elif gap_us >= 200_000 or is_cap_start:
            cost, kind = 1.2, "NEW_SENTENCE_PAUSE"
        elif is_clause_punct:
            cost, kind = 4.0, "CLAUSE_COMMA"
        elif next_clean in _CLAUSE_STARTER_WORDS and prev_clean not in _DANGLING_PREV_WORDS:
            cost, kind = 7.0, "CLAUSE_CONJ"
        elif prev_clean in _DANGLING_PREV_WORDS:
            cost, kind = 65.0, "BAD_COMPOUND"
        else:
            cost, kind = 25.0, "MID_PHRASE"

        if inside:
            cost += 1000.0
        existing = by_frame.get(frame)
        if existing is None or cost < existing[0]:
            by_frame[frame] = (cost, kind, inside)

    by_frame[total_frames] = (0.0, "END", False)
    candidates = sorted(
        (frame, meta[0], meta[1], meta[2]) for frame, meta in by_frame.items()
    )

    # Fill any gaps wider than max_f (e.g. silent instrumental spans) so DP is always feasible
    filled: list[tuple[int, float, str, bool]] = [candidates[0]]
    for cand in candidates[1:]:
        prev_f = filled[-1][0]
        if cand[0] - prev_f > max_f:
            segments = ceil((cand[0] - prev_f) / tgt_f)
            for step_i in range(1, segments):
                gf = prev_f + round((cand[0] - prev_f) * step_i / segments)
                if prev_f < gf < cand[0]:
                    filled.append((gf, 30.0, "SILENCE_GRID", False))
        filled.append(cand)

    path = _solve_frame_dp(filled, total_frames, min_f, tgt_f, max_f, fps)
    if path is None:
        # Densify with uniform grid fallbacks so pacing constraints always resolve
        grid = dict(by_frame)
        step = max(min_f, (min_f + max_f) // 2)
        for gf in range(step, total_frames, step):
            grid.setdefault(gf, (35.0, "SILENCE_GRID", False))
        dense = sorted((f, m[0], m[1], m[2]) for f, m in grid.items())
        path = _solve_frame_dp(dense, total_frames, min_f, tgt_f, max_f, fps)
    if path is None:
        return [], fallback_report | {"warnings": warnings}

    starts = [g["start"] for g in protected]
    ends = [g["end"] for g in protected]
    beats: list[dict] = []
    boundaries: list[dict] = []
    sent_cnt = 0
    clause_cnt = 0
    mid_cnt = 0
    inside_cnt = 0

    for k in range(len(path) - 1):
        f0, _, k0, _ = path[k]
        f1, _, k1, inside1 = path[k + 1]
        t0 = f0 * 1_000_000 // fps
        t1 = f1 * 1_000_000 // fps
        # Words whose midpoint lies inside [t0, t1)
        lo = bisect_right(ends, t0)
        hi = bisect_left(starts, t1)
        phrase = " ".join(
            protected[idx]["text"]
            for idx in range(max(0, lo - 1), min(len(protected), hi + 1))
            if t0 <= ((protected[idx]["start"] + protected[idx]["end"]) // 2) < t1
        ).strip()
        beats.append(
            {
                "duration_us": max(1, t1 - t0),
                "clause_text": phrase,
                "spoken_text": phrase,
                "shot_title": f"Câu {k + 1}",
                "shot_description": "",
                "boundary_kind": k0,
            }
        )
        if k + 1 < len(path) - 1:
            if inside1:
                inside_cnt += 1
            if k1 in {"SENTENCE", "NEW_SENTENCE_PAUSE"}:
                sent_cnt += 1
            elif k1 in {"CLAUSE_COMMA", "CLAUSE_CONJ"}:
                clause_cnt += 1
            else:
                mid_cnt += 1
            boundaries.append(
                {
                    "time_us": t1,
                    "kind": k1,
                    "inside_word": inside1,
                }
            )

    cut_count = max(0, len(beats) - 1)
    if inside_cnt:
        warnings.append(
            f"Còn {inside_cnt} điểm cắt nằm trong từ để giữ giới hạn nhịp; cần xem/nghe lại."
        )
    report = {
        "mode": "sentence_first_word_boundaries",
        "cut_count": cut_count,
        "word_aligned_count": cut_count - inside_cnt,
        "inside_word_count": inside_cnt,
        "sentence_cut_count": sent_cnt,
        "clause_cut_count": clause_cnt,
        "mid_phrase_cut_count": mid_cnt,
        "overlapping_word_count": overlap_count,
        "timestamp_reversal_count": reversals,
        "frame_tolerance_ms": round(1000 / fps / 2, 2),
        "boundaries": boundaries,
        "warnings": warnings,
    }
    return beats, report
