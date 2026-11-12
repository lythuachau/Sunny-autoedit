from __future__ import annotations

from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise
from pathlib import Path

from .models import (
    AudioEditPlan,
    SourceSpan,
    SpeechAnalysis,
    TimeRange,
    Transcript,
    Word,
)


def seconds_to_us(value: float | str) -> int:
    number = Decimal(str(value))
    if not number.is_finite() or number < 0:
        raise ValueError("Thời gian API phải hữu hạn và không âm")
    return int((number * 1_000_000).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def merge_ranges(ranges: list[TimeRange]) -> list[TimeRange]:
    result: list[TimeRange] = []
    for region in sorted(ranges, key=lambda item: (item.start_us, item.end_us)):
        if result and region.start_us <= result[-1].end_us:
            result[-1] = TimeRange(
                start_us=result[-1].start_us,
                end_us=max(result[-1].end_us, region.end_us),
            )
        else:
            result.append(TimeRange(start_us=region.start_us, end_us=region.end_us))
    return result


def map_source_time(source_us: int, spans: list[SourceSpan]) -> int:
    for span in spans:
        if span.source_start_us <= source_us <= span.source_end_us:
            return span.target_start_us + source_us - span.source_start_us
    raise ValueError("Mốc nguồn nằm trong phần đã cắt bỏ")


def plan_audio_edits(
    source_path: str,
    transcript: Transcript,
    speech: SpeechAnalysis,
    *,
    sheet_status: str,
    sheet_exception: str = "",
    waveform_guard: Callable[[int, int], bool] | None = None,
) -> AudioEditPlan:
    if transcript.source_hash != speech.source_hash:
        raise ValueError("Groq và AudioLab không thuộc cùng một nguồn")
    duration = transcript.duration_us
    if abs(duration - speech.duration_us) > 50000:
        raise ValueError("Thời lượng Groq và AudioLab lệch quá 0,05 giây")
    if not speech.regions:
        raise ValueError("AudioLab chưa tìm thấy vùng nói; cần kiểm tra audio")
    detected = [
        TimeRange(start_us=r.start_us, end_us=min(r.end_us, duration))
        for r in speech.regions
        if r.start_us < duration
    ]
    protected = merge_ranges(
        detected
        + (
            []
            if waveform_guard
            else [
                TimeRange(start_us=w.start_us, end_us=w.end_us)
                for w in transcript.words
            ]
        )
    )
    candidates: list[TimeRange] = []
    lead_end = protected[0].start_us - 50000
    if lead_end >= 50000:
        candidates.append(TimeRange(start_us=0, end_us=lead_end))
    for left, right in pairwise(protected):
        start, end = left.end_us + 50000, right.start_us - 50000
        if end - start >= 50000:
            candidates.append(TimeRange(start_us=start, end_us=end))
    tail_start = protected[-1].end_us + 50000
    if duration - tail_start >= 50000:
        candidates.append(TimeRange(start_us=tail_start, end_us=duration))
    warnings: list[str] = list(transcript.timing_warnings)
    removed = []
    for region in candidates:
        start, end = region.start_us, region.end_us
        if waveform_guard is not None:
            for _ in range(21):
                if waveform_guard(start, end):
                    break
                if start != 0:
                    start += 10000
                if end != duration:
                    end -= 10000
                if end - start < 50000:
                    break
        if end - start < 50000 or (
            waveform_guard is not None and not waveform_guard(start, end)
        ):
            warnings.append(
                f"Giữ vùng {region.start_us}:{region.end_us}: waveform còn năng lượng cần bảo vệ"
            )
            continue
        ambiguous = False
        for word in transcript.words:
            if word.end_us <= start or word.start_us >= end:
                continue
            anchored = any(
                r.start_us < word.end_us and word.start_us < r.end_us for r in detected
            )
            fully_removed = start <= word.start_us and word.end_us <= end
            split_in_middle = word.start_us < start and end < word.end_us
            if not anchored or fully_removed or split_in_middle:
                ambiguous = True
                break
        if ambiguous:
            warnings.append(
                f"Giữ vùng {start}:{end}: ranh giới Groq/AudioLab cần đối chiếu"
            )
        else:
            removed.append(TimeRange(start_us=start, end_us=end))
    spans: list[SourceSpan] = []
    source_cursor = target_cursor = 0
    for region in removed:
        if region.start_us > source_cursor:
            length = region.start_us - source_cursor
            spans.append(
                SourceSpan(
                    source_start_us=source_cursor,
                    target_start_us=target_cursor,
                    duration_us=length,
                )
            )
            target_cursor += length
        source_cursor = region.end_us
    if source_cursor < duration:
        spans.append(
            SourceSpan(
                source_start_us=source_cursor,
                target_start_us=target_cursor,
                duration_us=duration - source_cursor,
            )
        )
    mapped_words: list[Word] = []
    adjustments = []
    for word in transcript.words:
        hosts = [
            s
            for s in spans
            if s.source_start_us < word.end_us and word.start_us < s.source_end_us
        ]
        if len(hosts) != 1:
            raise ValueError(
                "Mối cắt làm mất hoặc chia đôi một từ; giữ audio để kiểm tra"
            )
        host = hosts[0]
        start, end = (
            max(word.start_us, host.source_start_us),
            min(word.end_us, host.source_end_us),
        )
        if (start, end) != (word.start_us, word.end_us):
            adjustments.append(
                {
                    "word": word.text,
                    "raw_start_us": word.start_us,
                    "raw_end_us": word.end_us,
                    "retained_start_us": start,
                    "retained_end_us": end,
                    "reason": "AudioLab unvoiced region plus quiet waveform; raw ASR timing preserved separately",
                }
            )
        mapped_words.append(
            Word(
                start_us=host.target_start_us + start - host.source_start_us,
                end_us=host.target_start_us + end - host.source_start_us,
                text=word.text,
            )
        )
    return AudioEditPlan(
        source_path=str(Path(source_path).resolve()),
        source_name=Path(source_path).name,
        source_hash=transcript.source_hash,
        original_duration_us=duration,
        spans=spans,
        removed=removed,
        mapped_words=mapped_words,
        sheet_status=sheet_status,
        sheet_exception=sheet_exception,
        warnings=warnings,
        boundary_adjustments=adjustments,
    )
