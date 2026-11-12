from __future__ import annotations

import re
import unicodedata

from .subtitle_models import CaptionWord, SubtitleSettings


def tokens(text: str) -> list[str]:
    return re.findall(r"\S+", text)


def lexical(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFC", text).casefold() if c.isalnum())


def protected_boundaries(words: list[str], phrases: list[str]) -> set[int]:
    normalized = [lexical(w) for w in words]
    protected = set()
    for phrase in phrases:
        terms = [lexical(w) for w in tokens(phrase)]
        if len(terms) < 2:
            continue
        for start in range(len(words) - len(terms) + 1):
            if normalized[start:start + len(terms)] == terms:
                protected.update(range(start + 1, start + len(terms)))
    return protected


def format_lines(text: str, settings: SubtitleSettings, phrases: list[str]) -> str | None:
    words = tokens(text)
    if not words or len(words) > settings.maximum_words_per_line * settings.maximum_lines:
        return None
    if len(words) <= settings.target_words_per_line:
        return " ".join(words)
    blocked = protected_boundaries(words, phrases)
    candidates = []
    if len(words) <= settings.maximum_words_per_line:
        candidates.append((35, " ".join(words)))
    for boundary in range(1, len(words)):
        left, right = words[:boundary], words[boundary:]
        if boundary in blocked or max(len(left), len(right)) > settings.maximum_words_per_line:
            continue
        penalty = 60 * (min(len(left), len(right)) == 1)
        penalty += 20 * sum(n > settings.target_words_per_line for n in (len(left), len(right)))
        penalty += abs(len(left) - len(right))
        if re.search(r"[,;:.!?…]$", left[-1]):
            penalty -= 4
        candidates.append((penalty, " ".join(left) + "\n" + " ".join(right)))
    return min(candidates, key=lambda x: x[0])[1] if candidates else None


def timed_chunks(words: list[CaptionWord], settings: SubtitleSettings, phrases: list[str]) -> list[tuple[int, int, str]]:
    if not words:
        return []
    counts = [len(tokens(word.text)) for word in words]
    flat = [term for word in words for term in tokens(word.text)]
    protected = protected_boundaries(flat, phrases)
    offsets = [0]
    for count in counts:
        offsets.append(offsets[-1] + count)
    forced = {i for i in range(1, len(words)) if words[i].start_us - words[i - 1].end_us >= settings.pause_split_ms * 1000}
    blocked = {i for i in range(1, len(words)) if offsets[i] in protected} - forced

    scores = {len(words): 0}
    choices = {}
    for start in range(len(words) - 1, -1, -1):
        winner = None
        for end in range(start + 1, min(len(words), start + settings.maximum_words_per_line * 2) + 1):
            count = offsets[end] - offsets[start]
            if count > settings.maximum_words_per_line * 2 or any(start < p < end for p in forced):
                break
            if end in blocked:
                continue
            duration = words[end - 1].end_us - words[start].start_us
            if duration > settings.maximum_duration_ms * 1000:
                break
            layout = format_lines(" ".join(w.text for w in words[start:end]), settings, phrases)
            if layout is None:
                continue
            if end not in scores:
                continue
            cost = 8 + (count - 5) ** 2 + (30 if count == 1 and len(words) > 1 else 0)
            cost += 8 * sum(len(tokens(line)) > settings.target_words_per_line for line in layout.splitlines())
            if end == len(words) or end in forced or re.search(r"[.!?;…]$", words[end - 1].text):
                cost -= 5
            candidate = (cost + scores[end], end, layout)
            if winner is None or candidate[0] < winner[0]:
                winner = candidate
        if winner is not None:
            scores[start], end, layout = winner
            choices[start] = (start, end, layout)
    if 0 not in choices:
        raise ValueError("Chưa chia được phụ đề theo timing/cụm nghĩa đã chọn; cần kiểm tra word timing hoặc semantic_phrases")
    result, start = [], 0
    while start < len(words):
        result.append(choices[start])
        start = choices[start][1]
    return result


def align_recognized_words(utterance: dict, to_us) -> list[CaptionWord]:
    original = tokens(utterance["text"])
    result, cursor = [], 0
    previous_end = to_us(utterance["start_time"])
    utterance_end = to_us(utterance["end_time"])
    for item in utterance.get("words") or []:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            raise ValueError("Word timing của CapCut không hợp lệ")
        if not item["text"].strip():
            continue
        count = len(tokens(item["text"]))
        written = " ".join(original[cursor:cursor + count])
        if lexical(written) != lexical(item["text"]):
            raise ValueError("Word timing không khớp nguyên văn nhận dạng; không tự ước lượng thời gian")
        start, end = to_us(item["start_time"]), to_us(item["end_time"])
        if start < previous_end or end > utterance_end:
            raise ValueError("Word timing chồng lấn hoặc nằm ngoài câu nhận dạng")
        result.append(CaptionWord(text=written, start_us=start, end_us=end))
        cursor += count
        previous_end = end
    if result and cursor != len(original):
        raise ValueError("Word timing thiếu từ so với nguyên văn nhận dạng")
    return result
