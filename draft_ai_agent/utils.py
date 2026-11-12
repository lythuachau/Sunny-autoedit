from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import time
import unicodedata
from pathlib import Path
from typing import Any, Iterable


def replace_file_atomic(temporary: Path, target: Path, attempts: int = 4) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        try:
            os.chmod(target, target.stat().st_mode | stat.S_IWRITE)
        except OSError:
            pass
    last_error: PermissionError | None = None
    for attempt in range(max(attempts, 1)):
        try:
            temporary.replace(target)
            return
        except PermissionError as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(0.15 * (attempt + 1))
    if last_error is not None:
        raise last_error


SEMANTIC_STOPWORDS = {
    "a",
    "ah",
    "ai",
    "anh",
    "ay",
    "ban",
    "bi",
    "boi",
    "cai",
    "cho",
    "chi",
    "co",
    "cua",
    "da",
    "dang",
    "day",
    "de",
    "di",
    "do",
    "duoc",
    "em",
    "gi",
    "ha",
    "hay",
    "hi",
    "khi",
    "khong",
    "la",
    "lai",
    "ma",
    "minh",
    "mot",
    "nao",
    "nay",
    "ne",
    "nhe",
    "nhung",
    "no",
    "o",
    "oi",
    "roi",
    "se",
    "the",
    "thi",
    "thoi",
    "toi",
    "trong",
    "va",
    "voi",
}


def normalize_text(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def semantic_terms(value: Any) -> list[str]:
    tokens = [
        token
        for token in normalize_text(value).split()
        if len(token) >= 2 and token not in SEMANTIC_STOPWORDS
    ]
    terms = [f"u:{token}" for token in tokens]
    terms.extend(f"b:{left}_{right}" for left, right in zip(tokens, tokens[1:]))
    return list(dict.fromkeys(terms))


def stable_ratio(*values: object) -> float:
    raw = "|".join(str(value) for value in values).encode("utf-8")
    return int(hashlib.sha256(raw).hexdigest()[:16], 16) / float(0xFFFFFFFFFFFFFFFF)


def json_fingerprint(value: Any) -> str:
    payload = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def timerange(
    segment: dict[str, Any], key: str = "target_timerange"
) -> tuple[int, int]:
    value = segment.get(key) or {}
    start = int(value.get("start", 0) or 0)
    duration = int(value.get("duration", 0) or 0)
    return start, duration


def median(values: Iterable[float], default: float = 0.0) -> float:
    ordered = sorted(float(value) for value in values)
    if not ordered:
        return default
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def bucket(value: float, boundaries: list[float]) -> str:
    for index, boundary in enumerate(boundaries):
        if value <= boundary:
            return f"b{index}"
    return f"b{len(boundaries)}"


def path_name(value: str) -> str:
    return Path(value.replace("\\", "/")).name if value else ""
