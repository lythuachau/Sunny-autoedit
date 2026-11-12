from __future__ import annotations

from dataclasses import dataclass

from .project import BrollSubmission, normalized


@dataclass(frozen=True)
class SourceRequirements:
    values: dict[str, str]
    known: dict[str, set[str]]


def source_requirements(
    project,
    sku_id: str,
    script: str,
    daily: dict | None = None,
    explicit: dict | None = None,
) -> SourceRequirements:
    taxonomy = project.taxonomy()
    known = {
        "color": {
            "Hồng",
            "Trắng",
            "Tím",
            "Xanh",
            "Đen",
            "Vàng",
            *taxonomy.get("colors", []),
        },
        "quality": {"VIP", *taxonomy.get("variants", [])},
        "condition": {"Bị nứt", "Không nứt", *taxonomy.get("others", [])},
    }
    for name, values in taxonomy.get("custom_groups", {}).items():
        known.setdefault(BrollSubmission._normalize_attr_key(name), set()).update(
            values
        )
    for item in project.broll_metadata_index().get("items", []):
        if item.get("sku_id", "").upper() == sku_id.upper():
            for key, value in (
                item.get("raw_attributes") or item.get("attributes") or {}
            ).items():
                if value:
                    known.setdefault(key, set()).add(str(value))
    daily = daily or {}
    required = {
        key: str(daily.get(field) or "").strip()
        for key, field in (
            ("color", "color"),
            ("quality", "variant"),
            ("condition", "other_attributes"),
        )
        if daily.get(field)
    }
    required.update(explicit or {})
    text = f" {normalized(script)} "
    for key, terms in known.items():
        mentions = {
            normalized(term): term for term in terms if f" {normalized(term)} " in text
        }
        specific = {
            token: term
            for token, term in mentions.items()
            if not any(
                token != other and f" {token} " in f" {other} " for other in mentions
            )
        }
        if key in required:
            if specific and normalized(required[key]) not in specific:
                raise ValueError(
                    f"Thuộc tính {key} trong rà soát khác kịch bản; kiểm tra lại trước khi dựng."
                )
        elif len(specific) > 1:
            raise ValueError(
                f"Kịch bản nhắc nhiều giá trị {key}; cần xác nhận thuộc tính trước khi dựng."
            )
        elif specific:
            required[key] = next(iter(specific.values()))
    return SourceRequirements(BrollSubmission.clean_attributes(required), known)


def matching_sources(
    project, sku_id: str, requirements: dict[str, str], production_date: str
) -> list[dict]:
    return [
        item
        for item in project.broll_metadata_index().get("items", [])
        if item.get("sku_id", "").upper() == sku_id.upper()
        and item.get("shoot_date", "") <= production_date
        and all(
            normalized((item.get("attributes") or {}).get(key, "")) == normalized(value)
            for key, value in requirements.items()
        )
    ]
