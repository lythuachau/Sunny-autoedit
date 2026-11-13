from __future__ import annotations

import re
import unicodedata
from itertools import pairwise
from math import inf

from .subtitles import TOKEN, spoken_script

PHRASES = (
    "chương trình",
    "trung thu",
    "trăng rằm",
    "độ tuổi",
    "hợp rơ",
    "hết nước chấm",
    "đặc biệt",
    "tưởng tượng",
    "kể chuyện",
    "chụp hình",
    "check in",
    "lật đật",
    "bây giờ",
    "phụ kiện",
    "cục cưng",
    "thỏ bông",
    "phân khúc",
    "lồng đèn",
    "chầm chậm",
    "chút xíu",
    "sao ta",
    "ta nói",
    "ngọc trai",
    "bạch nguyệt quang",
    "thạch anh",
    "cẩm thạch",
    "vòng tay",
    "dây chuyền",
    "mặt dây",
    "bông tai",
    "trang sức",
    "sản phẩm",
    "ưu đãi",
    "cho tới",
    "vòng đá",
    "vòng ngọc",
    "bên anh",
    "ngoan xinh iu",
    "ẵm trọn",
    "khép lại",
    "luôn á",
    "trăng tàn",
    "nhận được",
    "đỉnh đầu",
)
NUMBER_WORDS = {
    "không",
    "một",
    "hai",
    "ba",
    "bốn",
    "tư",
    "năm",
    "lăm",
    "sáu",
    "bảy",
    "tám",
    "chín",
    "mười",
    "mươi",
    "mốt",
    "trăm",
    "nghìn",
    "ngàn",
    "linh",
    "lẻ",
}
DANGLING = {
    "là",
    "của",
    "và",
    "hoặc",
    "với",
    "để",
    "thì",
    "từ",
    "tới",
    "cho",
    "chiếc",
    "những",
    "các",
    "sẽ",
    "đang",
    "được",
    "bằng",
    "ở",
    "mọi",
    "một",
    "bên",
    "có",
    "phải",
    "mới",
    "đi",
    "mà",
    "mấy",
    "hơi",
    "siêu",
    "rất",
}
PARTICLES = {
    "nha",
    "nè",
    "này",
    "á",
    "đó",
    "ta",
    "nhé",
    "nhỉ",
    "thôi",
    "ơi",
    "luôn",
    "lun",
}
CLAUSE_STARTS = {"nhưng", "chứ", "tức", "vì", "nếu", "nên", "mà"}
TERMINAL = re.compile(r"[.!?…;][\s\"'”’)]*$")


def _tokens(text: str) -> list[str]:
    return TOKEN.findall(unicodedata.normalize("NFC", text).casefold())


def _protected_cuts(components: list[dict], settings, extra_phrases=()) -> set[int]:
    text = unicodedata.normalize("NFC", " ".join(item["text"] for item in components))
    matches = list(TOKEN.finditer(text))
    tokens = [match.group().casefold() for match in matches]
    phrases = [_tokens(value) for value in PHRASES]
    phrases.extend(_tokens(value) for value in extra_phrases)
    appearance = getattr(settings, "appearance", None)
    highlight = getattr(appearance, "highlight", None)
    phrases.extend(
        _tokens(value) for value in getattr(highlight, "terms", "").splitlines()
    )
    for match in re.finditer(r'["“]([^"”]+)["”]', text):
        phrase = _tokens(match[1])
        if 1 < len(phrase) <= 7:
            phrases.append(phrase)
    capitalized = []
    for match in [*matches, None]:
        if (
            match is not None
            and match.group()[:1].isupper()
            and (
                not capitalized or text[capitalized[-1].end() : match.start()].isspace()
            )
        ):
            capitalized.append(match)
            continue
        if 1 < len(capitalized) <= 5:
            phrases.append([item.group().casefold() for item in capitalized])
        capitalized = (
            [match] if match is not None and match.group()[:1].isupper() else []
        )
    forbidden_tokens = set()
    by_first = {}
    for phrase in phrases:
        if len(phrase) > 1:
            by_first.setdefault(phrase[0], []).append(phrase)
    for index, token in enumerate(tokens):
        for phrase in by_first.get(token, []):
            end = index + len(phrase)
            if tokens[index:end] == phrase and not any(
                TERMINAL.search(text[left.end() : right.start()])
                for left, right in zip(
                    matches[index : end - 1], matches[index + 1 : end]
                )
            ):
                forbidden_tokens.update(range(index + 1, end))
        if token != "ngày":
            continue
        end = index + 1
        while end < len(tokens) and (
            tokens[end] in NUMBER_WORDS
            or tokens[end].isdigit()
            or tokens[end] in {"mùng", "mồng"}
        ):
            end += 1
        if index + 1 < end < len(tokens) and tokens[end] == "tháng":
            end += 1
            month_start = end
            while end < len(tokens) and (
                tokens[end] in NUMBER_WORDS or tokens[end].isdigit()
            ):
                end += 1
            if end > month_start:
                forbidden_tokens.update(range(index + 1, end))
    cuts = set()
    offset = 0
    for index, component in enumerate(components[:-1], 1):
        offset += len(_tokens(component["text"]))
        if offset in forbidden_tokens:
            cuts.add(index)
    return cuts


def _paragraph_cuts(components: list[dict], canonical_script: str) -> set[int]:
    canonical = spoken_script(canonical_script)
    matches = list(TOKEN.finditer(canonical))
    expected = [match.group().casefold() for match in matches]
    actual = [token for item in components for token in _tokens(item["text"])]
    if expected != actual:
        return set()
    cuts = set()
    offset = 0
    for index, item in enumerate(components[:-1], 1):
        offset += len(_tokens(item["text"]))
        if (
            0 < offset < len(matches)
            and "\n" in canonical[matches[offset - 1].end() : matches[offset].start()]
        ):
            cuts.add(index)
    return cuts


def has_internal_sentence_end(text: str) -> bool:
    matches = list(TOKEN.finditer(text))
    return any(
        TERMINAL.search(text[left.end() : right.start()])
        for left, right in pairwise(matches)
    )


def pack_phrase_components(
    components: list[dict],
    settings,
    canonical_script: str = "",
    *,
    word_limit=None,
    products=(),
    display_cost=None,
) -> list[dict]:
    if not components:
        return []
    paragraphs = _paragraph_cuts(components, canonical_script)
    protected = _protected_cuts(components, settings, products) - paragraphs
    tokens = [_tokens(item["text"]) for item in components]
    count = len(components)
    best = [inf] * count + [0.0]
    next_cut = [count] * count
    for start in range(count - 1, -1, -1):
        text = ""
        word_count = 0
        display_words = 0
        for end in range(start + 1, count + 1):
            item = components[end - 1]
            if end > start + 1:
                left = components[end - 2]
                if (
                    end - 1 in paragraphs
                    or TERMINAL.search(left["text"])
                    or item["start_us"] - left["end_us"] >= 500_000
                ):
                    break
            text = f"{text} {item['text']}".strip()
            word_count += len(tokens[end - 1])
            display_words += len(item["text"].split())
            if word_limit is not None and display_words > word_limit:
                break
            duration = (item["end_us"] - components[start]["start_us"]) / 1_000_000
            if end > start + 1 and (
                word_count > settings.max_words + 2
                or len(text) > settings.max_characters
                or duration > 8
            ):
                break
            cost = 8 + 0.15 * (word_count - min(settings.max_words, 6)) ** 2
            if display_cost is not None:
                cost += display_cost(text)
            cost += max(0, word_count - settings.max_words) * 2
            cost += (40 if duration < 1 else 0) + max(0, 1.1 - duration) * 60
            cost += max(0, len(text) / max(0.001, duration) - 22) * 0.3
            cost += max(0, duration - 3.5) * 3
            for boundary in range(start + 1, end):
                left, right = components[boundary - 1], components[boundary]
                if left["text"].rstrip().endswith(","):
                    cost += 12
                if tokens[boundary] and tokens[boundary][0] in CLAUSE_STARTS:
                    cost += 9
                cost += min(8, max(0, right["start_us"] - left["end_us"]) / 25_000)
            if end < count:
                if end in protected:
                    cost += 80
                last = tokens[end - 1][-1] if tokens[end - 1] else ""
                following = tokens[end][0] if tokens[end] else ""
                if not TERMINAL.search(item["text"]):
                    cost += (
                        (80 if word_limit is not None else 12)
                        if last in DANGLING
                        else 0
                    )
                    cost += (
                        (24 if word_limit is not None else 6)
                        if following in PARTICLES
                        else 0
                    )
                if components[end]["text"][:1].isupper() and item["text"][-1:] in {
                    "á",
                    "ạ",
                }:
                    cost -= 4
            if cost + best[end] < best[start]:
                best[start], next_cut[start] = cost + best[end], end
    packed = []
    start = 0
    while start < count:
        end = next_cut[start]
        group = components[start:end]
        reasons = [reason for item in group for reason in item["reasons"]]
        if start in protected or end in protected:
            reasons.append(
                "Cụm nghĩa dài hơn giới hạn hiển thị; cần kiểm tra điểm chia tay."
            )
        packed.append(
            {
                "text": " ".join(item["text"] for item in group),
                "start_us": group[0]["start_us"],
                "end_us": group[-1]["end_us"],
                "reasons": reasons,
            }
        )
        start = end
    return packed
