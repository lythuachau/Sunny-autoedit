from __future__ import annotations

import copy
import json
import re
import unicodedata


def _search_text(text: str) -> tuple[str, list[tuple[int, int]]]:
    normalized = []
    offsets = []
    start = 0
    while start < len(text):
        end = start + 1
        while end < len(text) and unicodedata.combining(text[end]):
            end += 1
        value = unicodedata.normalize("NFD", text[start:end].casefold())
        normalized.append(value)
        offsets.extend([(start, end)] * len(value))
        start = end
    return "".join(normalized), offsets


def _word_character(value: str) -> bool:
    return (
        value.isalnum() or value == "_" or unicodedata.category(value).startswith("M")
    )


def highlight_ranges(text: str, settings) -> list[tuple[int, int]]:
    if not settings or not settings.enabled:
        return []
    searchable, offsets = _search_text(text)
    ranges = []
    for term in settings.terms.splitlines():
        normalized, _ = _search_text(term.strip())
        if not normalized:
            continue
        expression = r"\s+".join(re.escape(part) for part in normalized.split())
        for match in re.finditer(f"(?=({expression}))", searchable):
            start, end = match.span(1)
            if (start and _word_character(searchable[start - 1])) or (
                end < len(searchable) and _word_character(searchable[end])
            ):
                continue
            ranges.append((offsets[start][0], offsets[end - 1][1]))
    merged = []
    for start, end in sorted(set(ranges)):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def style_ranges(text: str, settings) -> list[tuple[int, int, bool]]:
    ranges = []
    cursor = 0
    for start, end in highlight_ranges(text, settings):
        if start > cursor:
            ranges.append((cursor, start, False))
        ranges.append((start, end, True))
        cursor = end
    if cursor < len(text):
        ranges.append((cursor, len(text), False))
    return ranges or [(0, len(text), False)]


def apply_text_highlights(segment, appearance) -> None:
    settings = appearance.highlight
    if not settings or not settings.enabled:
        return
    material = segment.export_material()
    original = json.loads(material["content"])["styles"][0]
    color = [int(settings.color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    styles = []
    for start, end, highlighted in style_ranges(segment.text, settings):
        style = copy.deepcopy(original)
        style["range"] = [start, end]
        if highlighted:
            style["fill"]["content"]["solid"]["color"] = color
            style["bold"] = settings.bold
        styles.append(style)
    segment.extra_styles = styles
    segment.use_extra_styles_only = True
