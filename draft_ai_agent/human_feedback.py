from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .schemas import StyleId


@dataclass(frozen=True, slots=True)
class HumanApprovedDraft:
    draft_name: str
    source_draft_name: str
    approved_draft_path: str
    style_id: StyleId
    training_weight: int
    ai_cache_file: str
    exclude_loop_animations: bool
    exclude_music_tail: bool
    learn_text_content_changes: bool
    learn_video_changes: bool


class HumanFeedbackRegistry:
    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        self._drafts = self._load()

    def find(self, draft_name: str) -> HumanApprovedDraft | None:
        return self._drafts.get(draft_name)

    def _load(self) -> dict[str, HumanApprovedDraft]:
        if not self.path.is_file():
            return {}
        with self.path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        items = payload.get("drafts", []) if isinstance(payload, dict) else []
        if not isinstance(items, list):
            raise ValueError(f"Invalid human-approved draft registry: {self.path}")

        drafts: dict[str, HumanApprovedDraft] = {}
        for item in items:
            if not isinstance(item, dict):
                continue
            draft_name = str(item.get("draft_name", "")).strip()
            source_draft_name = str(item.get("source_draft_name", "")).strip()
            if not draft_name or not source_draft_name:
                continue
            drafts[draft_name] = HumanApprovedDraft(
                draft_name=draft_name,
                source_draft_name=source_draft_name,
                approved_draft_path=str(item.get("approved_draft_path", "")).strip(),
                style_id=StyleId(str(item.get("style_id", ""))),
                training_weight=max(
                    1,
                    min(int(item.get("training_weight", 1) or 1), 10),
                ),
                ai_cache_file=str(item.get("ai_cache_file", "")).strip(),
                exclude_loop_animations=bool(item.get("exclude_loop_animations", True)),
                exclude_music_tail=bool(item.get("exclude_music_tail", False)),
                learn_text_content_changes=bool(
                    item.get("learn_text_content_changes", False)
                ),
                learn_video_changes=bool(item.get("learn_video_changes", False)),
            )
        return drafts


class HumanCorrectionBuilder:
    def build(
        self,
        source_record: dict[str, Any],
        approved_record: dict[str, Any],
        ai_decisions: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        source_texts = self._text_index(source_record)
        approved_texts = self._text_index(approved_record)
        capitalization: list[dict[str, Any]] = []
        excluded_content_changes = 0

        for segment_id in source_texts.keys() & approved_texts.keys():
            before = str(source_texts[segment_id].get("text", ""))
            after = str(approved_texts[segment_id].get("text", ""))
            if before == after:
                continue
            collapsed_before = self._collapse_whitespace(before)
            collapsed_after = self._collapse_whitespace(after)
            if collapsed_before.casefold() != collapsed_after.casefold():
                excluded_content_changes += 1
                continue
            if collapsed_before == collapsed_after:
                continue
            capitalization.append(
                {
                    "segment_id": segment_id,
                    "before": before,
                    "after": after,
                    "action": self._capitalization_action(before, after),
                    "ai_starts_new_sentence": bool(
                        ai_decisions.get(segment_id, {}).get(
                            "starts_new_sentence",
                            False,
                        )
                    ),
                }
            )

        highlights = self._highlight_corrections(
            approved_texts,
            ai_decisions,
        )
        sfx = self._sfx_corrections(
            source_texts,
            approved_texts,
            approved_record,
            ai_decisions,
        )
        return {
            "schema_version": 1,
            "source_draft_path": source_record.get("draft_path", ""),
            "approved_draft_path": approved_record.get("draft_path", ""),
            "capitalization": capitalization,
            "highlights": highlights,
            "sfx": sfx,
            "excluded_content_changes": excluded_content_changes,
            "summary": {
                "capitalization_corrections": len(capitalization),
                "highlight_corrections": len(highlights),
                "sfx_corrections": len(sfx),
                "excluded_content_changes": excluded_content_changes,
            },
        }

    @staticmethod
    def _text_index(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return {
            str(item.get("segment_id", "")): item
            for item in record.get("text_observations", [])
            if item.get("segment_id")
        }

    def _highlight_corrections(
        self,
        approved_texts: dict[str, dict[str, Any]],
        ai_decisions: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        corrections: list[dict[str, Any]] = []
        segment_ids = set(approved_texts) | set(ai_decisions)
        for segment_id in segment_ids:
            planned = [
                self._collapse_whitespace(value)
                for value in ai_decisions.get(segment_id, {}).get(
                    "highlight_phrases",
                    [],
                )
                if self._collapse_whitespace(value)
            ]
            final = [
                self._collapse_whitespace(item.get("text", ""))
                for item in approved_texts.get(segment_id, {}).get("highlights", [])
                if self._collapse_whitespace(item.get("text", ""))
            ]
            if not planned and not final:
                continue
            planned_keys = {value.casefold() for value in planned}
            final_keys = {value.casefold() for value in final}
            if planned_keys == final_keys:
                action = "accepted"
            elif planned and final:
                action = "changed"
            elif final:
                action = "added"
            else:
                action = "removed"
            corrections.append(
                {
                    "segment_id": segment_id,
                    "text": approved_texts.get(segment_id, {}).get("text", ""),
                    "action": action,
                    "planned_phrases": planned,
                    "final_phrases": final,
                }
            )
        return corrections

    def _sfx_corrections(
        self,
        source_texts: dict[str, dict[str, Any]],
        approved_texts: dict[str, dict[str, Any]],
        approved_record: dict[str, Any],
        ai_decisions: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        planned = {
            segment_id: decision
            for segment_id, decision in ai_decisions.items()
            if decision.get("use_sfx")
        }
        final: dict[str, list[dict[str, Any]]] = {}
        for observation in approved_record.get("sfx_observations", []):
            anchor = observation.get("anchor") or {}
            segment_id = str(anchor.get("segment_id", ""))
            if not segment_id:
                continue
            final.setdefault(segment_id, []).append(observation)

        corrections: list[dict[str, Any]] = []
        for segment_id in set(planned) | set(final):
            decision = planned.get(segment_id)
            observations = final.get(segment_id, [])
            sequence = decision.get("sfx_sequence", []) if decision else []
            if decision and not sequence:
                sequence = [decision.get("category", "other")]
            planned_categories = [str(value) for value in sequence]
            final_categories = [
                str(item.get("category", "other")) for item in observations
            ]
            if planned_categories == final_categories:
                action = "accepted"
            elif planned_categories and final_categories:
                action = "changed"
            elif final_categories:
                action = "added"
            else:
                action = "removed"
            text_item = approved_texts.get(segment_id) or source_texts.get(
                segment_id,
                {},
            )
            corrections.append(
                {
                    "segment_id": segment_id,
                    "text": text_item.get("text", ""),
                    "action": action,
                    "planned_categories": planned_categories,
                    "final_categories": final_categories,
                    "final_templates": [
                        str(item.get("template_key", "")) for item in observations
                    ],
                    "final_volumes": [
                        float(item.get("volume", 0) or 0) for item in observations
                    ],
                    "final_offsets_us": [
                        int((item.get("anchor") or {}).get("offset_us", 0) or 0)
                        for item in observations
                    ],
                }
            )
        return corrections

    @staticmethod
    def _collapse_whitespace(value: Any) -> str:
        return re.sub(r"\s+", " ", str(value or "")).strip()

    @staticmethod
    def _capitalization_action(before: str, after: str) -> str:
        before_initial = HumanCorrectionBuilder._first_alpha(before)
        after_initial = HumanCorrectionBuilder._first_alpha(after)
        if (
            before_initial
            and after_initial
            and before_initial.casefold() == after_initial.casefold()
            and before_initial != after_initial
        ):
            return (
                "sentence_start" if after_initial.isupper() else "sentence_continuation"
            )
        return "proper_noun"

    @staticmethod
    def _first_alpha(value: str) -> str:
        return next((character for character in value if character.isalpha()), "")
