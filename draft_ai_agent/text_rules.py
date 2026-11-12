from __future__ import annotations

import re
from collections import Counter
from typing import Any


WORD_PATTERN = re.compile(r"[^\W_]+", flags=re.UNICODE)


class SharedTextRules:
    @classmethod
    def highlight_phrases(
        cls,
        observations: list[dict[str, Any]],
        config: dict[str, Any],
    ) -> dict[str, list[str]]:
        topics = cls._context_topics(observations, config)
        result: dict[str, list[str]] = {}
        for index, observation in enumerate(observations):
            segment_id = str(observation.get("segment_id", ""))
            text = str(observation.get("text", ""))
            previous_text = (
                str(observations[index - 1].get("text", "")) if index else ""
            )
            spans = cls._highlight_spans(text, previous_text, topics, config)
            if segment_id and spans:
                result[segment_id] = [text[start:end] for _, start, end in spans]
        return result

    @classmethod
    def sentence_starts(
        cls,
        observations: list[dict[str, Any]],
        ai_decisions: dict[str, dict[str, Any]],
        config: dict[str, Any],
    ) -> dict[str, bool]:
        result: dict[str, bool] = {}
        previous: dict[str, Any] | None = None
        for index, observation in enumerate(observations):
            segment_id = str(observation.get("segment_id", ""))
            if index == 0:
                result[segment_id] = True
                previous = observation
                continue

            text = cls._fold(str(observation.get("text", "")))
            previous_text = cls._fold(str(previous.get("text", "")))
            current_recognize = cls._fold(
                str(observation.get("recognize_text", ""))
            )
            previous_recognize = cls._fold(
                str(previous.get("recognize_text", ""))
            )
            gap_us = int(observation.get("start_us", 0) or 0) - (
                int(previous.get("start_us", 0) or 0)
                + int(previous.get("duration_us", 0) or 0)
            )
            same_recognize = bool(current_recognize) and (
                current_recognize == previous_recognize
            )
            recognition_changed = bool(current_recognize and previous_recognize) and (
                current_recognize != previous_recognize
            )
            ai_decision = ai_decisions.get(segment_id, {})
            raw_ai_start = ai_decision.get("starts_new_sentence")
            has_ai_boundary = isinstance(raw_ai_start, bool) or (
                isinstance(raw_ai_start, str)
                and raw_ai_start.strip().casefold() in {"true", "false"}
            )
            ai_start = raw_ai_start is True or (
                isinstance(raw_ai_start, str)
                and raw_ai_start.strip().casefold() == "true"
            )
            try:
                ai_confidence = float(ai_decision.get("sentence_confidence", 0) or 0)
            except (TypeError, ValueError):
                ai_confidence = 0.0
            ai_confidence_threshold = float(
                config.get("ai_confidence_threshold", 0.72) or 0.72
            )
            starts = False
            if re.search(r"[.!?][\s\"'”’)]*$", str(previous.get("text", ""))):
                starts = True
            elif has_ai_boundary and ai_confidence >= ai_confidence_threshold:
                starts = ai_start
            elif cls._starts_with_any(
                text,
                [
                    *config.get("response_starters", []),
                    *config.get("greeting_patterns", []),
                ],
            ):
                starts = True
            elif cls._starts_new_sentence_after_closure(
                previous_text,
                text,
                config,
                recognition_changed,
            ):
                starts = True
            elif cls._starts_with_any(
                text,
                config.get("continuation_starters", []),
            ):
                starts = False
            elif cls._ends_with_any(
                previous_text,
                config.get("incomplete_endings", []),
            ):
                starts = False
            elif cls._starts_with_any(
                text,
                config.get("subject_starters", []),
            ) and (
                cls._ends_with_any(
                    previous_text,
                    config.get("closing_particles", []),
                )
                or current_recognize != previous_recognize
            ):
                starts = True
            elif cls._fold(text) in {
                cls._fold(value)
                for value in config.get("standalone_responses", [])
            }:
                starts = True
            elif gap_us >= int(config.get("long_gap_us", 800_000) or 800_000):
                starts = True
            elif same_recognize:
                starts = False
            result[segment_id] = starts
            previous = observation
        return result

    @staticmethod
    def capitalize_sentence_start(text: str, starts: bool) -> str:
        if not starts or not text:
            return text
        match = re.match(r"\s*[\"'“‘([{]*([A-Za-zÀ-ỹĐđ])", text)
        if not match:
            return text
        index = match.start(1)
        return text[:index] + text[index].upper() + text[index + 1 :]

    @classmethod
    def _starts_new_sentence_after_closure(
        cls,
        previous_text: str,
        text: str,
        config: dict[str, Any],
        recognition_changed: bool,
    ) -> bool:
        if not cls._ends_with_any(
            previous_text,
            [
                *config.get("sentence_end_particles", []),
                *config.get("address_endings", []),
            ],
        ):
            return False

        restart_markers = config.get("sentence_restart_markers", [])
        starts_with_restart_marker = cls._starts_with_any(text, restart_markers)
        starts_with_subject = cls._starts_with_any(
            text,
            config.get("subject_starters", []),
        )
        starts_with_continuation = cls._starts_with_any(
            text,
            config.get("continuation_starters", []),
        )
        previous_is_incomplete = cls._ends_with_any(
            previous_text,
            config.get("incomplete_endings", []),
        )
        previous_is_address = cls._ends_with_any(
            previous_text,
            config.get("address_endings", []),
        )
        if starts_with_restart_marker:
            if cls._starts_with_any(
                text,
                config.get("reported_speech_continuations", []),
            ) and cls._starts_with_any(
                previous_text,
                config.get("reported_speech_contexts", []),
            ):
                return False
            return True
        if previous_is_incomplete or starts_with_continuation or previous_is_address:
            return False
        return starts_with_subject or recognition_changed

    @classmethod
    def _highlight_spans(
        cls,
        text: str,
        previous_text: str,
        topics: list[str],
        config: dict[str, Any],
    ) -> list[tuple[float, int, int]]:
        patterns: list[tuple[str, float]] = []
        for field, score in (
            ("noun_phrases", 6.5),
            ("action_phrases", 5.1),
            ("warning_phrases", 6.0),
            ("exclamation_phrases", 5.8),
        ):
            pattern = cls._phrase_alternation(config.get(field, []))
            if pattern:
                patterns.append((rf"(?<!\w)(?:{pattern})(?!\w)", score))

        strong_terms = cls._phrase_alternation(config.get("strong_single_terms", []))
        if strong_terms:
            patterns.append((rf"(?<!\w)(?:{strong_terms})(?!\w)", 5.0))

        colors = cls._phrase_alternation(config.get("color_terms", []))
        qualifiers = cls._phrase_alternation(config.get("color_qualifiers", []))
        if colors:
            patterns.extend(
                [
                    (r"\b(?:hông|không)\s+có\s+màu\b", 6.0),
                    (r"\bmàu\s+(?:càng\s+)?(?:đậm|nhạt|sắc|xíu|nhiều|ít)\b", 5.8),
                    (r"\bmàu\s+sắc\b", 5.8),
                    (
                        rf"\bmàu\s+(?:{colors})(?:\s+(?:{qualifiers}))?\b",
                        5.7,
                    ),
                    (rf"\b(?:sắc|điểm)\s+(?:{colors})\b", 5.7),
                    (
                        rf"\b(?:{colors})(?:\s+(?:{colors}|{qualifiers}))?\b",
                        5.4,
                    ),
                ]
            )

        emotion_terms = cls._phrase_alternation(config.get("emotion_terms", []))
        if emotion_terms:
            patterns.append(
                (
                    rf"\b(?:(?:rất|cực\s+kỳ|hơi|không|hông|chẳng)\s+)?"
                    rf"(?:{emotion_terms})(?:\s+(?:lắm|quá|luôn|màu\s+này|"
                    rf"cái\s+này|chiếc\s+này|ha))?\b",
                    6.0,
                )
            )

        patterns.extend(
            [
                (r"\btype\s+[A-Z]\b", 6.1),
                (r"\bbản\s+(?:VIP|thường|đũa)\b", 5.8),
                (r"\bgấp\s+(?:đôi|ba|bốn|năm|mười)\b", 6.2),
                (
                    r"\b(?:giá(?:\s+(?:nó|thì|sẽ|càng)){0,3}\s+"
                    r"(?:cao|thấp|rẻ|mắc|đắt)|đắt\s+quá|mắc\s+quá|"
                    r"rẻ\s+(?:vậy|quá|thế)|sao\s+(?:mắc|đắt)\s+(?:vậy|thế))\b",
                    6.3,
                ),
                (
                    r"\b(?:chủng|chất|dòng|loại|mẫu)\s+"
                    r"(?!(?:gì|nào|này|đó|đâu|bên|em|chị|mình)\b)"
                    r"[^\s\n,.!?]+(?:\s+[^\s\n,.!?]+){0,2}",
                    4.8,
                ),
                (r"\b(?:đậm|nhạt|trong|đẹp|hợp)\s+(?:hơn|nhất)\b", 5.0),
            ]
        )

        unit_pattern = cls._phrase_alternation(
            [*config.get("price_units", []), *config.get("size_units", [])]
        )
        number_noun_pattern = cls._phrase_alternation(
            config.get("number_noun_terms", [])
        )
        if unit_pattern:
            patterns.extend(
                [
                    (rf"\b\d+(?:[.,]\d+)?\s*(?:{unit_pattern})\b", 6.0),
                    (r"\b(?:ni|size)\s+\d+(?:[.,]\d+)?\b", 6.0),
                ]
            )
        if number_noun_pattern:
            patterns.append(
                (
                    rf"\b\d+(?:[.,]\d+)?(?:\s*[-–]\s*\d+(?:[.,]\d+)?)?\s+"
                    rf"(?:{number_noun_pattern})\b",
                    6.2,
                )
            )

        for topic in topics:
            pattern = cls._phrase_pattern(topic)
            if pattern:
                patterns.append((rf"(?<!\w){pattern}(?!\w)", 4.6))

        matches: list[tuple[float, int, int]] = []
        for pattern, score in patterns:
            for match in re.finditer(pattern, text, flags=re.IGNORECASE | re.UNICODE):
                span = cls._trim_span(text, match.start(), match.end(), config)
                if span and cls._valid_span(text, *span, config):
                    matches.append((score, *span))

        if cls._has_number_context(text, previous_text, config):
            for match in re.finditer(r"(?<!\w)\d{2,}(?:[.,]\d+)?(?!\w)", text):
                matches.append((5.6, match.start(), match.end()))

        selected: list[tuple[float, int, int]] = []
        for candidate in sorted(
            set(matches),
            key=lambda item: (-(item[2] - item[1]), -item[0], item[1]),
        ):
            _, start, end = candidate
            if any(
                start < chosen_end and chosen_start < end
                for _, chosen_start, chosen_end in selected
            ):
                continue
            selected.append(candidate)
        return sorted(selected, key=lambda item: item[1])

    @classmethod
    def _context_topics(
        cls,
        observations: list[dict[str, Any]],
        config: dict[str, Any],
    ) -> list[str]:
        minimum = max(int(config.get("context_ngram_minimum_occurrences", 2)), 2)
        minimum_words = max(int(config.get("context_ngram_minimum_words", 2)), 2)
        maximum_words = min(int(config.get("context_ngram_maximum_words", 4)), 4)
        stopwords = {cls._fold(value) for value in config.get("stopwords", [])}
        stop_phrases = {
            cls._fold(value) for value in config.get("stop_phrases", [])
        }
        anchors = {cls._fold(value) for value in config.get("topic_anchor_terms", [])}
        general_anchors = {
            cls._fold(value)
            for value in config.get("general_topic_anchor_terms", [])
        }
        discover_general = bool(config.get("discover_general_topics", True))
        general_minimum = max(
            int(config.get("general_topic_minimum_occurrences", 3) or 3),
            minimum,
        )
        general_limit = max(int(config.get("general_topic_limit", 12) or 12), 0)
        counts: Counter[str] = Counter()
        anchored: set[str] = set()
        for observation in observations:
            text = str(observation.get("text", ""))
            tokens = [match.group(0) for match in WORD_PATTERN.finditer(text)]
            folded = [cls._fold(token) for token in tokens]
            for width in range(minimum_words, maximum_words + 1):
                for index in range(len(tokens) - width + 1):
                    values = folded[index : index + width]
                    if values[0] in stopwords or values[-1] in stopwords:
                        continue
                    phrase = " ".join(values)
                    if phrase in stop_phrases:
                        continue
                    is_anchored = any(
                        anchor in phrase or phrase in anchor
                        for anchor in anchors
                        if anchor
                    )
                    is_general_topic = not general_anchors or any(
                        anchor in phrase or phrase in anchor
                        for anchor in general_anchors
                        if anchor
                    )
                    if not is_anchored and not discover_general:
                        continue
                    if not is_anchored and not is_general_topic:
                        continue
                    counts[phrase] += 1
                    if is_anchored:
                        anchored.add(phrase)
        anchored_topics = [
            phrase for phrase in anchored if counts[phrase] >= minimum
        ]
        general_topics = [
            phrase
            for phrase, count in counts.items()
            if (
                phrase not in anchored
                and count >= general_minimum
                and any(token not in stopwords for token in phrase.split())
            )
        ]
        general_topics.sort(
            key=lambda value: (
                -counts[value],
                -len(value.split()),
                -len(value),
                value,
            )
        )
        topics = [*anchored_topics, *general_topics[:general_limit]]
        return sorted(
            set(topics),
            key=lambda value: (-len(value.split()), -counts[value], -len(value), value),
        )

    @classmethod
    def _has_number_context(
        cls,
        text: str,
        previous_text: str,
        config: dict[str, Any],
    ) -> bool:
        if not re.search(r"(?<!\w)\d{2,}(?:[.,]\d+)?(?!\w)", text):
            return False
        cues = [cls._fold(value) for value in config.get("number_context_cues", [])]
        folded_current = cls._fold(text)
        folded_previous = cls._fold(previous_text)
        return any(cue and (cue in folded_current or cue in folded_previous) for cue in cues)

    @classmethod
    def _valid_span(
        cls,
        text: str,
        start: int,
        end: int,
        config: dict[str, Any],
    ) -> bool:
        phrase = cls._fold(text[start:end])
        tokens = phrase.split()
        if not phrase or not tokens:
            return False
        if len(tokens) > int(config.get("maximum_words", 5) or 5):
            return False
        stop_phrases = {cls._fold(value) for value in config.get("stop_phrases", [])}
        if phrase in stop_phrases:
            return False
        if re.fullmatch(r"\d+\s+(?:chiếc|cái|mẫu)(?:\s+này)?", phrase):
            return False
        if len(tokens) == 1:
            allowed = {
                cls._fold(value)
                for field in ("strong_single_terms", "exclamation_phrases")
                for value in config.get(field, [])
                if len(cls._fold(value).split()) == 1
            }
            if phrase not in allowed and not re.fullmatch(r"\d{2,}(?:[.,]\d+)?", phrase):
                return False
        stopwords = {cls._fold(value) for value in config.get("stopwords", [])}
        return not all(token in stopwords for token in tokens)

    @classmethod
    def _trim_span(
        cls,
        text: str,
        start: int,
        end: int,
        config: dict[str, Any],
    ) -> tuple[int, int] | None:
        while start < end and (text[start].isspace() or text[start] in ",.;:!?"):
            start += 1
        while start < end and (text[end - 1].isspace() or text[end - 1] in ",.;:!?"):
            end -= 1
        fillers = [
            cls._phrase_pattern(value)
            for value in config.get("trailing_fillers", [])
            if cls._phrase_pattern(value)
        ]
        protected_phrases = {
            cls._fold(value)
            for field in (
                "noun_phrases",
                "action_phrases",
                "warning_phrases",
                "exclamation_phrases",
            )
            for value in config.get(field, [])
        }
        if (
            fillers
            and start < end
            and cls._fold(text[start:end]) not in protected_phrases
        ):
            raw = text[start:end]
            match = re.search(
                rf"\s+(?:{'|'.join(fillers)})$",
                raw,
                flags=re.IGNORECASE | re.UNICODE,
            )
            if match:
                end = start + match.start()
        leading_fillers = [
            cls._phrase_pattern(value)
            for value in config.get("leading_fillers", [])
            if cls._phrase_pattern(value)
        ]
        if leading_fillers and start < end:
            raw = text[start:end]
            match = re.match(
                rf"(?:{'|'.join(leading_fillers)})\s+",
                raw,
                flags=re.IGNORECASE | re.UNICODE,
            )
            if match:
                start += match.end()
        return (start, end) if start < end else None

    @staticmethod
    def _phrase_pattern(value: str) -> str:
        tokens = re.sub(r"\s+", " ", str(value)).strip().split(" ")
        return r"\s+".join(re.escape(token) for token in tokens if token)

    @classmethod
    def _phrase_alternation(cls, values: list[Any]) -> str:
        patterns = [cls._phrase_pattern(str(value)) for value in values]
        return "|".join(
            pattern
            for pattern in sorted(patterns, key=len, reverse=True)
            if pattern
        )

    @staticmethod
    def _fold(value: Any) -> str:
        return re.sub(r"\s+", " ", str(value).casefold()).strip()

    @classmethod
    def _starts_with_any(cls, text: str, values: list[Any]) -> bool:
        return any(
            re.match(rf"{cls._phrase_pattern(str(value))}(?:\b|$)", text)
            for value in values
            if cls._phrase_pattern(str(value))
        )

    @classmethod
    def _ends_with_any(cls, text: str, values: list[Any]) -> bool:
        return any(
            re.search(rf"(?:^|\b){cls._phrase_pattern(str(value))}$", text)
            for value in values
            if cls._phrase_pattern(str(value))
        )
