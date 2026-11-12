from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


TOKEN_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
MIN_STRONG_REPEAT_COUNT = 3


@dataclass(frozen=True, slots=True)
class TextToken:
    value: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class RepetitionSignal:
    segment_id: str
    phrase: str
    repeat_count: int
    anchor_fractions: tuple[float, ...]
    crosses_segments: bool = False

    def to_prompt(self) -> dict[str, Any]:
        return {
            "phrase": self.phrase,
            "repeat_count": self.repeat_count,
            "crosses_segments": self.crosses_segments,
        }


class RepetitionDetector:
    def detect(
        self,
        observations: list[dict[str, Any]],
    ) -> dict[str, RepetitionSignal]:
        ordered = sorted(
            observations,
            key=lambda item: (
                int(item.get("start_us", 0) or 0),
                str(item.get("segment_id", "")),
            ),
        )
        tokenized = [
            (
                observation,
                self._tokens(str(observation.get("text", ""))),
            )
            for observation in ordered
        ]
        signals: dict[str, RepetitionSignal] = {}
        for observation, tokens in tokenized:
            signal = self._within_segment(observation, tokens)
            if signal:
                signals[signal.segment_id] = signal

        for (left, left_tokens), (right, right_tokens) in zip(
            tokenized,
            tokenized[1:],
        ):
            self._merge_cross_segment(
                left,
                left_tokens,
                right,
                right_tokens,
                signals,
            )
        return signals

    def _within_segment(
        self,
        observation: dict[str, Any],
        tokens: list[TextToken],
    ) -> RepetitionSignal | None:
        text = str(observation.get("text", ""))
        candidates: list[tuple[int, int, str, list[TextToken]]] = []
        cursor = 0
        while cursor < len(tokens):
            end = cursor + 1
            while end < len(tokens) and tokens[end].value == tokens[cursor].value:
                end += 1
            if end - cursor >= MIN_STRONG_REPEAT_COUNT:
                run = tokens[cursor:end]
                candidates.append((len(run), len(run), run[0].value, run))
            cursor = end

        for width in (2, 3):
            cursor = 0
            while cursor + width * 2 <= len(tokens):
                phrase = [token.value for token in tokens[cursor : cursor + width]]
                repeats = 1
                while (
                    cursor + (repeats + 1) * width <= len(tokens)
                    and [
                        token.value
                        for token in tokens[
                            cursor + repeats * width : cursor + (repeats + 1) * width
                        ]
                    ]
                    == phrase
                ):
                    repeats += 1
                if repeats >= MIN_STRONG_REPEAT_COUNT:
                    anchors = [
                        tokens[cursor + repeat_index * width]
                        for repeat_index in range(repeats)
                    ]
                    candidates.append(
                        (
                            repeats * width,
                            repeats,
                            " ".join(phrase),
                            anchors,
                        )
                    )
                    cursor += repeats * width
                else:
                    cursor += 1

        if not candidates:
            return None
        _, repeat_count, phrase, anchors = max(
            candidates,
            key=lambda item: (item[0], item[1], len(item[2])),
        )
        return RepetitionSignal(
            segment_id=str(observation.get("segment_id", "")),
            phrase=phrase,
            repeat_count=repeat_count,
            anchor_fractions=self._anchor_fractions(text, anchors),
        )

    def _merge_cross_segment(
        self,
        left: dict[str, Any],
        left_tokens: list[TextToken],
        right: dict[str, Any],
        right_tokens: list[TextToken],
        signals: dict[str, RepetitionSignal],
    ) -> None:
        if not left_tokens or not right_tokens:
            return
        phrase = left_tokens[-1].value
        if phrase != right_tokens[0].value:
            return
        left_run = self._suffix_count(left_tokens, phrase)
        right_run = self._prefix_count(right_tokens, phrase)
        left_end = int(left.get("start_us", 0) or 0) + int(
            left.get("duration_us", 0) or 0
        )
        gap_us = int(right.get("start_us", 0) or 0) - left_end
        if left_run < 2 or right_run < 2 or gap_us > 500_000:
            return

        total = left_run + right_run
        self._store_cross_signal(
            left,
            left_tokens[-left_run:],
            phrase,
            total,
            signals,
        )
        self._store_cross_signal(
            right,
            right_tokens[:right_run],
            phrase,
            total,
            signals,
        )

    def _store_cross_signal(
        self,
        observation: dict[str, Any],
        anchors: list[TextToken],
        phrase: str,
        repeat_count: int,
        signals: dict[str, RepetitionSignal],
    ) -> None:
        segment_id = str(observation.get("segment_id", ""))
        existing = signals.get(segment_id)
        text = str(observation.get("text", ""))
        signal = RepetitionSignal(
            segment_id=segment_id,
            phrase=phrase,
            repeat_count=max(repeat_count, existing.repeat_count if existing else 0),
            anchor_fractions=self._anchor_fractions(text, anchors),
            crosses_segments=True,
        )
        signals[segment_id] = signal

    @staticmethod
    def _tokens(text: str) -> list[TextToken]:
        return [
            TextToken(
                value=match.group(0).casefold(),
                start=match.start(),
                end=match.end(),
            )
            for match in TOKEN_PATTERN.finditer(text)
        ]

    @staticmethod
    def _anchor_fractions(
        text: str,
        anchors: list[TextToken],
    ) -> tuple[float, ...]:
        length = max(len(text), 1)
        return tuple(max(0.0, min(token.start / length, 0.95)) for token in anchors)

    @staticmethod
    def _suffix_count(tokens: list[TextToken], value: str) -> int:
        count = 0
        for token in reversed(tokens):
            if token.value != value:
                break
            count += 1
        return count

    @staticmethod
    def _prefix_count(tokens: list[TextToken], value: str) -> int:
        count = 0
        for token in tokens:
            if token.value != value:
                break
            count += 1
        return count
