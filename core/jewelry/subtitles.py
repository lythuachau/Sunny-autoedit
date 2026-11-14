from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .models import AudioEditPlan, Word

TOKEN = re.compile(r"\w+(?:[.,]\d+)*", re.UNICODE)
DIRECTION = re.compile(r"\[[^\[\]]*\]")
POLICY = "canonical_script_v1"


@dataclass
class SubtitleCorrection:
    words: list[Word]
    status: str
    script_hash: str
    raw_words_hash: str
    match_ratio: float
    changes: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def report(self) -> dict:
        return {
            "policy": POLICY,
            "status": self.status,
            "script_hash": self.script_hash,
            "raw_words_hash": self.raw_words_hash,
            "match_ratio": round(self.match_ratio, 4),
            "change_count": len(self.changes),
            "changes": self.changes,
            "warnings": self.warnings,
            "timestamps_rewritten": False,
            "audio_rewritten": False,
            "timing_scope": "existing_word_intervals; grouped replacements only",
            "words": [word.model_dump() for word in self.words],
        }


def spoken_script(script: str) -> str:
    text = DIRECTION.sub(" ", unicodedata.normalize("NFC", script))
    text = re.sub(r"[^\S\r\n]+", " ", text)
    return re.sub(r" +([,.;:!?…])", r"\1", text).strip()


def spoken_words(words: list[Word]) -> list[Word]:
    original = " ".join(word.text for word in words)
    cleaned = DIRECTION.sub(lambda match: " " * len(match.group()), original)
    if cleaned == original:
        return list(words)
    result = []
    offset = 0
    for word in words:
        end = offset + len(word.text)
        text = spoken_script(cleaned[offset:end])
        if text:
            result.append(word.model_copy(update={"text": text}))
        offset = end + 1
    return result


def _normalized(value: str) -> str:
    return unicodedata.normalize("NFC", value).casefold()


def correct_subtitles(audio: AudioEditPlan, script: str) -> SubtitleCorrection:
    raw_words = spoken_words(audio.mapped_words)
    raw = []
    owners = []
    for index, word in enumerate(raw_words):
        tokens = TOKEN.findall(unicodedata.normalize("NFC", word.text))
        raw.extend(map(_normalized, tokens))
        owners.extend([index] * len(tokens))
    canonical = spoken_script(script)
    tokens = list(TOKEN.finditer(canonical))
    expected = [_normalized(token.group()) for token in tokens]
    matcher = SequenceMatcher(None, raw, expected, autojunk=False)
    short_phrase_match = (
        0 < max(len(raw), len(expected)) <= 8
        and SequenceMatcher(None, " ".join(raw), " ".join(expected)).ratio() >= 0.5
    )
    result = SubtitleCorrection(
        words=[],
        status="corrected",
        script_hash=hashlib.sha256(script.encode()).hexdigest(),
        raw_words_hash=hashlib.sha256(
            json.dumps(
                [word.model_dump() for word in audio.mapped_words],
                ensure_ascii=False,
                sort_keys=True,
            ).encode()
        ).hexdigest(),
        match_ratio=matcher.ratio(),
    )
    if not raw or not expected or (matcher.ratio() < 0.45 and not short_phrase_match):
        result.status = "unaligned"
        result.words = list(raw_words)
        result.warnings.append(
            "Chưa căn được lời nhận dạng với kịch bản; giữ chữ nhận dạng, không đoán lời hoặc mốc thời gian."
        )
        return result

    def script_slice(start, end):
        left = tokens[start].start() if start else 0
        right = tokens[end].start() if end < len(tokens) else len(canonical)
        return canonical[left:right].strip()

    groups = []
    pending_start = None

    def append_group(start, end, first, last):
        nonlocal pending_start
        if pending_start is not None:
            first, pending_start = pending_start, None
        text = script_slice(first, last)
        left, right = owners[start], owners[end - 1]
        if groups and left <= groups[-1]["last_word"]:
            group = groups[-1]
            group["text"] += " " + text
            group["last_word"] = max(group["last_word"], right)
        else:
            groups.append({"first_word": left, "last_word": right, "text": text})

    for operation, start, end, first, last in matcher.get_opcodes():
        if operation == "equal":
            for offset in range(end - start):
                append_group(
                    start + offset,
                    start + offset + 1,
                    first + offset,
                    first + offset + 1,
                )
            continue
        change = {
            "operation": operation,
            "recognized": " ".join(raw[start:end]),
            "canonical": script_slice(first, last) if first < last else "",
            "raw_token_range": [start, end],
            "script_token_range": [first, last],
        }
        if operation == "delete":
            change["action"] = "omit_non_script_caption_only"
        elif operation == "insert":
            gap = (
                raw_words[owners[start]].start_us - raw_words[owners[start - 1]].end_us
                if 0 < start < len(raw)
                else None
            )
            if last - first <= 3 and gap is not None and abs(gap) <= 1_200_000:
                pending_start = first
                change["action"] = "attach_to_adjacent_recognized_phrase"
            else:
                change["action"] = "omit_without_audio_anchor"
                result.warnings.append(
                    "Bỏ phần kịch bản thiếu mốc nhận dạng khỏi phụ đề; không tự thêm thời gian."
                )
        elif max(end - start, last - first) > 24:
            change["action"] = "retain_long_unmatched_recognition"
            result.warnings.append(
                "Đoạn nhận dạng lệch dài: giữ lời nhận dạng tại đoạn đó, không ép cả câu khác vào audio."
            )
            groups.append(
                {
                    "first_word": owners[start],
                    "last_word": owners[end - 1],
                    "text": " ".join(
                        word.text.strip()
                        for word in raw_words[owners[start] : owners[end - 1] + 1]
                    ),
                }
            )
        else:
            change["action"] = "replace_text_on_recognized_interval"
            append_group(start, end, first, last)
        result.changes.append(change)
    for group in groups:
        source = raw_words[group["first_word"] : group["last_word"] + 1]
        result.words.append(
            Word(
                text=group["text"],
                start_us=min(word.start_us for word in source),
                end_us=max(word.end_us for word in source),
            )
        )
    result.warnings = list(dict.fromkeys(result.warnings))
    if result.warnings:
        result.status = "partial"
    return result
