from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .schemas import AgentDecisionBundle


def validate_decisions(
    bundle: AgentDecisionBundle,
    draft_dir: Path,
    source_fingerprint: str,
    model_fingerprint: str,
    blueprint_fingerprint: str,
    style_id: str,
    instruction: str,
    observations: list[dict[str, Any]],
    available_categories: set[str],
    available_templates: dict[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
    if Path(bundle.source_draft_path).expanduser().resolve() != draft_dir.resolve():
        raise ValueError("Quyết định thuộc draft khác. Hãy xuất lại ngữ cảnh đúng draft.")
    for label, actual, expected in (
        ("Draft", bundle.source_fingerprint, source_fingerprint),
        ("Model đã học", bundle.model_fingerprint, model_fingerprint),
        ("Blueprint", bundle.blueprint_fingerprint, blueprint_fingerprint),
        ("Style", bundle.style_id.value, style_id),
        ("Chỉ dẫn", bundle.instruction, instruction),
    ):
        if actual != expected:
            raise ValueError(f"{label} đã thay đổi. Hãy xuất ngữ cảnh và phân tích lại.")
    source = {str(item["segment_id"]): item for item in observations}
    ids = [item.segment_id for item in bundle.decisions]
    if len(ids) != len(set(ids)):
        raise ValueError("Quyết định có segment_id trùng lặp")
    missing, extra = set(source) - set(ids), set(ids) - set(source)
    if missing or extra:
        raise ValueError(
            f"Quyết định phải bao phủ đúng mọi text: thiếu {len(missing)}, dư {len(extra)}. "
            f"ID thiếu: {sorted(missing)[:10]}; ID dư: {sorted(extra)[:10]}"
        )
    results = {}
    for decision in bundle.decisions:
        categories = set(decision.sfx_sequence)
        if decision.category:
            categories.add(decision.category)
        if categories - available_categories:
            raise ValueError(
                f"Nhóm SFX chưa có trong thư viện: {sorted(categories - available_categories)}"
            )
        for index, template_key in enumerate(decision.sfx_template_keys):
            category = (available_templates or {}).get(template_key)
            if category is None:
                raise ValueError(f"SFX chưa có mẫu local hợp lệ hoặc đã bị loại: {template_key}")
            expected = decision.sfx_sequence[index] if decision.sfx_sequence else decision.category
            if category != expected:
                raise ValueError(f"Nhóm SFX không khớp mẫu {template_key}: cần {category}")
        text = str(source[decision.segment_id].get("text", ""))
        for phrase in decision.highlight_phrases:
            if not phrase.strip() or not re.search(
                rf"(?<!\w){re.escape(phrase)}(?!\w)", text, re.IGNORECASE
            ):
                raise ValueError(
                    f"Cụm tô vàng không khớp nguyên văn tại {decision.segment_id}: {phrase!r}"
                )
        results[decision.segment_id] = decision.model_dump(exclude={"segment_id"})
    return results
