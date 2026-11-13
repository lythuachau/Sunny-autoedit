from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .caption_phrases import DANGLING, PARTICLES, TERMINAL, _protected_cuts


@dataclass
class CaptionDisplay:
    text: str
    warnings: list[str] = field(default_factory=list)
    break_cost: float = 0


def product_terms(skus: list[dict]) -> list[str]:
    return sorted(
        {
            unicodedata.normalize("NFC", str(value)).strip()
            for sku in skus
            for value in [sku.get("name", ""), *sku.get("aliases", [])]
            if str(value).strip()
            and str(value).casefold() != str(sku.get("sku_id", "")).casefold()
        }
    )


def _product_pattern(products: list[str] | None):
    names = sorted(
        {
            unicodedata.normalize("NFC", name).strip()
            for name in products or []
            if name.strip()
        },
        key=lambda v: (-len(v), v),
    )
    if not names:
        return None
    return re.compile(
        r"(?<!\w)(?:"
        + "|".join(r"\s+".join(map(re.escape, name.split())) for name in names)
        + r")(?!\w)",
        re.IGNORECASE,
    )


def title_case_products(text: str, products: list[str] | None) -> str:
    pattern = _product_pattern(products)
    if pattern is None:
        return text
    return pattern.sub(
        lambda match: re.sub(
            r"[^\W\d_]+",
            lambda word: word[0][0].upper() + word[0][1:].lower(),
            match[0],
        ),
        unicodedata.normalize("NFC", text),
    )


def format_caption(
    text: str,
    settings,
    products: list[str] | None = None,
    *,
    title_case=True,
    bounded=False,
) -> CaptionDisplay:
    text = " ".join(text.split())
    if title_case:
        text = title_case_products(text, products)
    units = text.split()
    maximum = getattr(settings, "first_line_words", None) or 4
    if bounded:
        maximum = min(maximum, 4)
        if len(units) > maximum * 2:
            raise ValueError("Cần chia cụm trước khi bố trí tối đa 2 hàng phụ đề.")
    result = text
    break_cost = 0
    split_product = False
    protected = _protected_cuts([{"text": word} for word in units], settings)
    pattern = _product_pattern(products)
    product_spans = list(pattern.finditer(text)) if pattern else []
    candidates = []
    for cut in range(1, min(maximum, len(units) - 1) + 1):
        if bounded and len(units) - cut > maximum:
            continue
        left, right = " ".join(units[:cut]), " ".join(units[cut:])
        cost = abs(len(left) - len(right)) / 6
        cost += 80 if cut in protected else 0
        cost += 14 if units[cut - 1].casefold() in DANGLING else 0
        cost += 8 if units[cut].strip(".,!?…").casefold() in PARTICLES else 0
        cost -= 25 if TERMINAL.search(left) else 0
        splits_name = any(
            match.start() < len(left) < match.end() for match in product_spans
        )
        cost += 100 if splits_name else 0
        candidates.append((cost, cut, left + "\n" + right, splits_name))
    if len(units) > maximum:
        break_cost, _, result, split_product = min(candidates)
    warnings = []
    if split_product:
        warnings.append(
            "Tên sản phẩm dài hơn bố cục cho phép; kiểm tra vị trí xuống dòng trong CapCut."
        )
    if any(len(line) > settings.max_characters for line in result.splitlines()):
        warnings.append(
            "Dòng phụ đề dài hơn giới hạn ký tự; kiểm tra bố cục trong CapCut."
        )
    return CaptionDisplay(result, warnings, break_cost)
