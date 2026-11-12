from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from typing import Any

from .utils import stable_ratio


@dataclass(frozen=True, slots=True)
class SfxAssetCandidate:
    asset_id: str
    category: str
    template_key: str
    learned_count: int


class SfxTemplateSelector:
    CATEGORY_ALTERNATIVES = {
        "awkward_pause": ("cartoon", "other"),
        "cartoon": ("pop", "awkward_pause"),
        "cash": ("ding", "pop"),
        "ding": ("pop",),
        "impact": ("whoosh", "cartoon"),
        "laugh": ("cartoon", "awkward_pause"),
        "other": ("pop", "ding"),
        "pop": ("ding", "whoosh"),
        "whoosh": ("pop",),
    }

    def __init__(
        self,
        library: dict[str, Any],
        style_id: str,
        cooldown_us: int = 9_000_000,
    ):
        self.style_id = style_id
        self.cooldown_us = cooldown_us
        self.usage_counts: Counter[str] = Counter()
        self.last_used_us: dict[str, int] = {}
        self.asset_by_template = {key: self.asset_id(item) for key, item in library.items()}
        self.candidates = self._build_candidates(library)

    def select(
        self,
        category: str,
        time_us: int,
        *seed: object,
    ) -> str:
        matching = [
            candidate for candidate in self.candidates if candidate.category == category
        ]
        if not matching:
            matching = list(self.candidates)
        if not matching:
            return ""

        matching = self._add_alternatives_when_needed(
            matching,
            category,
            time_us,
        )
        fresh = [
            candidate
            for candidate in matching
            if time_us - self.last_used_us.get(candidate.asset_id, -self.cooldown_us)
            >= self.cooldown_us
        ]
        pool = fresh or matching
        selected = max(
            pool,
            key=lambda candidate: self._selection_score(
                candidate,
                time_us,
                *seed,
            ),
        )
        self.record_selection(selected.template_key, time_us)
        return selected.template_key

    def record_selection(self, template_key: str, time_us: int) -> None:
        asset_id = self.asset_by_template[template_key]
        self.usage_counts[asset_id] += 1
        self.last_used_us[asset_id] = time_us

    def _add_alternatives_when_needed(
        self,
        matching: list[SfxAssetCandidate],
        category: str,
        time_us: int,
    ) -> list[SfxAssetCandidate]:
        if any(
            time_us - self.last_used_us.get(candidate.asset_id, -self.cooldown_us)
            >= self.cooldown_us
            for candidate in matching
        ):
            return matching
        alternatives = set(self.CATEGORY_ALTERNATIVES.get(category, ()))
        fresh_alternatives = [
            candidate
            for candidate in self.candidates
            if candidate.category in alternatives
            and time_us - self.last_used_us.get(candidate.asset_id, -self.cooldown_us)
            >= self.cooldown_us
        ]
        return matching + fresh_alternatives if fresh_alternatives else matching

    def _selection_score(
        self,
        candidate: SfxAssetCandidate,
        time_us: int,
        *seed: object,
    ) -> float:
        learned_weight = math.log1p(max(candidate.learned_count, 1))
        usage_penalty = 1 + self.usage_counts[candidate.asset_id] * 1.8
        jitter = (
            0.85
            + stable_ratio(
                self.style_id,
                candidate.asset_id,
                time_us,
                *seed,
            )
            * 0.3
        )
        return learned_weight * jitter / usage_penalty

    @classmethod
    def _build_candidates(
        cls,
        library: dict[str, Any],
    ) -> tuple[SfxAssetCandidate, ...]:
        grouped: dict[tuple[str, str], list[tuple[str, dict[str, Any]]]] = {}
        for template_key, item in library.items():
            category = str(item.get("category", "other"))
            asset_id = cls.asset_id(item)
            grouped.setdefault((category, asset_id), []).append((template_key, item))

        candidates: list[SfxAssetCandidate] = []
        for (category, asset_id), templates in grouped.items():
            representative_key, _ = max(
                templates,
                key=lambda value: (
                    int(value[1].get("count", 1) or 1),
                    value[0],
                ),
            )
            candidates.append(
                SfxAssetCandidate(
                    asset_id=asset_id,
                    category=category,
                    template_key=representative_key,
                    learned_count=sum(
                        max(int(item.get("count", 1) or 1), 1) for _, item in templates
                    ),
                )
            )
        return tuple(
            sorted(
                candidates,
                key=lambda candidate: (
                    candidate.category,
                    candidate.asset_id,
                ),
            )
        )

    @staticmethod
    def asset_id(item: dict[str, Any]) -> str:
        catalog_asset = item.get("catalog_asset", {})
        catalog_effect_id = str(catalog_asset.get("effect_id", "")).strip()
        if catalog_effect_id:
            return f"effect:{catalog_effect_id}"
        catalog_path = (
            str(catalog_asset.get("path", "")).strip().replace("\\", "/").casefold()
        )
        if catalog_path:
            return f"path:{catalog_path}"
        material = item.get("template", {}).get("audio_material", {})
        effect_id = str(material.get("effect_id", "")).strip()
        if effect_id:
            return f"effect:{effect_id}"
        resource_id = str(material.get("resource_id", "")).strip()
        if resource_id:
            return f"resource:{resource_id}"
        path = str(material.get("path", "")).strip().replace("\\", "/").casefold()
        if path:
            return f"path:{path}"
        name = str(material.get("name", "")).strip().casefold()
        if name:
            return f"name:{name}"
        return f"template:{str(item.get('key', '')).casefold()}"
