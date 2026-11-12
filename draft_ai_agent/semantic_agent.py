from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Callable
from typing import Any

from .repetition import RepetitionSignal


CATEGORY_GUIDANCE = {
    "impact": "cảm thán, sốc, bất ngờ, nhấn mạnh mạnh; ví dụ: Trời ơi",
    "laugh": "hài hước, cười, châm biếm",
    "cash": "tiền, giá, chi phí, đắt hoặc rẻ",
    "eating": "ăn uống, món ăn, đồ uống",
    "cartoon": "bối rối, câu hỏi ngộ nghĩnh, phản ứng hoạt hình",
    "ding": "đúng, xác nhận, lưu ý, mẹo hoặc thông tin quan trọng",
    "whoosh": "chuyển ý, chuyển bước, bắt đầu hoặc di chuyển nhanh",
    "pop": "nhấn nhẹ một từ, vật hoặc thông tin mới xuất hiện",
    "awkward_pause": "im lặng khó xử, ngập ngừng",
    "other": "chỉ dùng khi có SFX phù hợp nhưng không thuộc nhóm trên",
}

LOCAL_SFX_CUES = {
    "impact": (
        "troi oi",
        "oi troi",
        "wow",
        "bat ngo",
        "soc",
        "het hon",
        "dinh",
        "xuat sac",
        "sieu pham",
        "qua dep",
        "qua da",
        "met qua",
        "khong the tin",
    ),
    "laugh": (
        "haha",
        "hihi",
        "cuoi",
        "cham biem",
        "dua",
        "gion",
        "dieu",
        "dan em vao doi",
        "an het",
        "idol trieu view",
    ),
    "cash": (
        "gia",
        "tien",
        "dong",
        "trieu",
        "nghin",
        "bao nhieu",
        "dat",
        "re",
        "chuyen khoan",
        "thanh toan",
    ),
    "eating": (
        "an",
        "uong",
        "mon",
        "do an",
        "sashimi",
        "buffet",
        "ngon",
    ),
    "cartoon": (
        "ua",
        "a",
        "ha",
        "hong",
        "sao",
        "gi",
        "hinh nhu",
        "boi roi",
        "nghe gi",
        "khong biet",
        "ke",
        "kia",
    ),
    "ding": (
        "dung",
        "chinh xac",
        "luu y",
        "nho",
        "meo",
        "kiem tra",
        "kiem dinh",
        "co kem",
        "co luon",
        "chon",
        "size",
        "type",
    ),
    "whoosh": (
        "ok di",
        "di tiep",
        "tiep theo",
        "bat dau",
        "chuyen sang",
        "bay gio",
        "roi gio",
        "di thoi",
        "shopping",
        "photo booth",
        "ve dien thoai",
    ),
    "pop": (
        "mau",
        "moi",
        "nay",
        "chiec",
        "loai",
        "con cai nay",
        "co mot",
        "co nhieu",
        "xuat hien",
    ),
    "awkward_pause": (
        "um",
        "uh",
        "u",
        "a",
        "hoi e",
        "ngap ngung",
    ),
}

LOCAL_SFX_STOPWORDS = {
    "a",
    "an",
    "co",
    "cua",
    "di",
    "em",
    "ha",
    "hong",
    "la",
    "ma",
    "moi",
    "nha",
    "nay",
    "oi",
    "sao",
    "se",
    "thi",
    "toi",
    "va",
}

ProgressCallback = Callable[[str], None]


class TextSfxSemanticAgent:
    def classify_local(
        self,
        observations: list[dict[str, Any]],
        available_categories: set[str],
        repetitions: dict[str, RepetitionSignal] | None = None,
        fallback_profile: dict[str, Any] | None = None,
        progress_callback: ProgressCallback | None = None,
    ) -> dict[str, dict[str, Any]]:
        if not observations:
            return {}
        ordered = sorted(
            observations,
            key=lambda item: (
                int(item.get("start_us", 0) or 0),
                str(item.get("segment_id", "")),
            ),
        )
        conversation = self._conversation_context(ordered)
        repetition_signals = repetitions or {}
        local_profile = self._compact_fallback_profile(fallback_profile or {})
        self._report_progress(
            progress_callback,
            f"Local engine: đang phân tích {len(ordered)} text bằng model đã học...",
        )
        results = self._local_fallback_batch(
            ordered,
            available_categories,
            repetition_signals,
            conversation,
            {},
            local_profile,
        )
        selected_sfx = sum(bool(value.get("use_sfx")) for value in results.values())
        self._report_progress(
            progress_callback,
            f"Local engine: hoàn tất {len(results)} text, chọn {selected_sfx} điểm SFX.",
        )
        return results


    def _local_fallback_batch(
        self,
        observations: list[dict[str, Any]],
        available_categories: set[str],
        repetitions: dict[str, RepetitionSignal],
        conversation: list[dict[str, Any]],
        story_context: dict[str, Any],
        fallback_profile: dict[str, Any],
    ) -> dict[str, dict[str, Any]]:
        return {
            str(observation.get("segment_id", "")): self._local_fallback_decision(
                observation,
                available_categories,
                repetitions.get(str(observation.get("segment_id", ""))),
                conversation,
                story_context,
                fallback_profile,
            )
            for observation in observations
        }


    def _local_fallback_decision(
        self,
        observation: dict[str, Any],
        available_categories: set[str],
        repetition: RepetitionSignal | None,
        conversation: list[dict[str, Any]],
        story_context: dict[str, Any],
        fallback_profile: dict[str, Any],
    ) -> dict[str, Any]:
        segment_id = str(observation.get("segment_id", ""))
        text = str(observation.get("text", "")).strip()
        folded = self._fold_local_text(text)
        scores: dict[str, float] = {category: 0.0 for category in LOCAL_SFX_CUES}
        cue_hits: list[str] = []

        for category, terms in LOCAL_SFX_CUES.items():
            for term in terms:
                if term in LOCAL_SFX_STOPWORDS:
                    continue
                if self._contains_local_term(folded, term):
                    scores[category] += 1.0 if " " not in term else 1.35
                    cue_hits.append(f"{category}:{term}")

        if bool(observation.get("has_exclamation")) or "!" in text:
            scores["impact"] += 1.25
            cue_hits.append("exclamation")
        if bool(observation.get("has_question")) or "?" in text:
            scores["cartoon"] += 0.9
            cue_hits.append("question")
        if "..." in text or "…" in text:
            scores["awkward_pause"] += 1.0
            cue_hits.append("pause")

        if repetition:
            scores["cartoon"] += 1.35
            cue_hits.append(f"repeat:{repetition.phrase}")
            if repetition.repeat_count >= 3:
                scores["laugh"] += 0.65

        funny_ids = self._story_segment_ids(story_context, "funny_moments")
        transition_ids = self._story_segment_ids(story_context, "topic_transitions")
        if segment_id in funny_ids:
            scores["laugh"] += 1.55
            scores["cartoon"] += 0.55
            cue_hits.append("story_funny")
        if segment_id in transition_ids:
            scores["whoosh"] += 1.45
            cue_hits.append("story_transition")

        context_key = self._fallback_context_key(observation)
        context_stats = fallback_profile.get("text_start_context_stats", {})
        context_categories = fallback_profile.get(
            "text_start_context_categories",
            {},
        )
        context = context_stats.get(context_key, {})
        context_total = max(int(context.get("total", 0) or 0), 0)
        context_positive = max(int(context.get("positive", 0) or 0), 0)
        if context_total:
            context_rate = context_positive / context_total
            if context_rate >= 0.2:
                scores["pop"] += min(context_rate, 0.8) * 0.9
                cue_hits.append("trained_context")
            for category, count in (
                context_categories.get(context_key, {}) or {}
            ).items():
                if category in scores and context_total:
                    scores[category] += min(
                        float(count or 0) / context_total,
                        0.8,
                    )

        matched_profile_terms = self._profile_term_scores(
            folded,
            fallback_profile.get("text_sfx_terms", {}),
        )
        for category, score in matched_profile_terms.items():
            scores[category] += score
        if matched_profile_terms:
            cue_hits.append("trained_terms")

        best_category, best_score = max(
            scores.items(),
            key=lambda item: (item[1], item[0]),
        )
        prior = self._clamp_float(
            fallback_profile.get("text_start_sfx_probability", 0.25)
        )
        coverage_added = False
        if (
            best_score < 1.0
            and len(text.split()) >= 2
            and available_categories
            and self._stable_local_ratio(segment_id) < max(prior * 0.3, 0.04)
        ):
            best_category = self._coverage_category(
                available_categories,
                fallback_profile,
            )
            best_score = 0.75
            coverage_added = True
            cue_hits.append("coverage")

        use_sfx = bool(available_categories) and (
            best_score >= 1.0 or repetition is not None or coverage_added
        )
        category = self._available_local_category(
            best_category,
            available_categories,
            fallback_profile,
        )
        if not use_sfx:
            category = "other" if "other" in available_categories else category
        sfx_count = 0
        sfx_sequence: list[str] = []
        if use_sfx:
            sfx_count = (
                2
                if (repetition and repetition.repeat_count >= 3)
                or (best_category in {"laugh", "cartoon"} and best_score >= 2.0)
                else 1
            )
            if repetition and repetition.repeat_count >= 5:
                sfx_count = 3
            sfx_count = min(max(sfx_count, 1), 3)
            ranked_categories = [
                item[0]
                for item in sorted(
                    scores.items(),
                    key=lambda item: item[1],
                    reverse=True,
                )
                if item[1] > 0 and item[0] in available_categories
            ]
            sfx_sequence = [
                self._available_local_category(
                    value,
                    available_categories,
                    fallback_profile,
                )
                for value in ranked_categories[:sfx_count]
            ]
            while len(sfx_sequence) < sfx_count:
                sfx_sequence.append(category)

        confidence = 0.0
        if use_sfx:
            confidence = max(
                0.42,
                min(0.92, 0.42 + min(best_score, 2.8) * 0.16),
            )
        is_funny = (
            segment_id in funny_ids
            or best_category in {"laugh", "cartoon"}
            or bool(repetition and repetition.repeat_count >= 3)
        )
        reason = (
            "fallback_local_semantic:" + ",".join(cue_hits[:4])
            if cue_hits
            else "fallback_local_semantic:no_strong_cue"
        )
        return {
            "use_sfx": use_sfx,
            "category": category,
            "sfx_count": sfx_count,
            "sfx_sequence": sfx_sequence,
            "confidence": confidence,
            "starts_new_sentence": False,
            "sentence_confidence": 0.0,
            "story_role": "fallback_local",
            "is_funny": is_funny,
            "deliberate_repetition": bool(repetition),
            "highlight_phrases": [],
            "effect_intensity": (
                max(0.0, min(1.0, best_score / 2.8)) if use_sfx else 0.0
            ),
            "reason": reason,
            "_fallback": True,
            "_fallback_mode": "local_semantic",
        }


    @staticmethod
    def _compact_fallback_profile(
        profile: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(profile, dict):
            return {}
        context_stats = profile.get("text_start_context_stats", {})
        context_categories = profile.get("text_start_context_categories", {})
        terms = profile.get("text_sfx_terms", {})
        return {
            "text_start_sfx_probability": profile.get(
                "text_start_sfx_probability",
                0.25,
            ),
            "text_start_context_stats": (
                context_stats if isinstance(context_stats, dict) else {}
            ),
            "text_start_context_categories": (
                context_categories if isinstance(context_categories, dict) else {}
            ),
            "text_sfx_terms": (
                dict(list(terms.items())[:500]) if isinstance(terms, dict) else {}
            ),
        }


    @staticmethod
    def _profile_term_scores(
        folded_text: str,
        term_profile: dict[str, Any],
    ) -> dict[str, float]:
        scores: dict[str, float] = {}
        matched = 0
        for raw_term, value in term_profile.items():
            if matched >= 6 or not isinstance(value, dict):
                break
            term = str(raw_term).split(":", 1)[-1].replace("_", " ")
            term = TextSfxSemanticAgent._fold_local_text(term)
            if len(term) < 3 or term in LOCAL_SFX_STOPWORDS:
                continue
            if not TextSfxSemanticAgent._contains_local_term(
                folded_text,
                term,
            ):
                continue
            total = max(int(value.get("total", 0) or 0), 0)
            positive = max(int(value.get("positive", 0) or 0), 0)
            if not total or not positive:
                continue
            positive_rate = positive / total
            if positive_rate < 0.22:
                continue
            matched += 1
            for category, count in (value.get("categories", {}) or {}).items():
                if category in LOCAL_SFX_CUES:
                    scores[category] = scores.get(category, 0.0) + min(
                        float(count or 0) / positive,
                        1.0,
                    ) * min(positive_rate * 1.4, 0.8)
        return scores


    @staticmethod
    def _fallback_context_key(observation: dict[str, Any]) -> str:
        return "|".join(
            [
                str(observation.get("duration_bucket", "")),
                str(observation.get("word_bucket", "")),
                str(observation.get("position_bucket", "")),
                f"q{int(bool(observation.get('has_question')))}",
                f"e{int(bool(observation.get('has_exclamation')))}",
            ]
        )


    @staticmethod
    def _story_segment_ids(
        story_context: dict[str, Any],
        field: str,
    ) -> set[str]:
        values = story_context.get(field, [])
        if not isinstance(values, list):
            return set()
        return {
            str(item.get("segment_id", ""))
            for item in values
            if isinstance(item, dict) and item.get("segment_id")
        }


    @staticmethod
    def _fold_local_text(value: str) -> str:
        normalized = unicodedata.normalize("NFD", str(value).casefold())
        folded = "".join(
            character
            for character in normalized
            if unicodedata.category(character) != "Mn"
        )
        return re.sub(r"\s+", " ", folded.replace("đ", "d")).strip()


    @staticmethod
    def _contains_local_term(text: str, term: str) -> bool:
        return bool(re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text))


    @staticmethod
    def _stable_local_ratio(segment_id: str) -> float:
        digest = hashlib.sha1(segment_id.encode("utf-8")).hexdigest()[:8]
        return int(digest, 16) / 0xFFFFFFFF


    @staticmethod
    def _coverage_category(
        available_categories: set[str],
        fallback_profile: dict[str, Any],
    ) -> str:
        if not available_categories:
            return "other"
        counts = fallback_profile.get("text_start_context_categories", {})
        totals: dict[str, int] = {}
        if isinstance(counts, dict):
            for values in counts.values():
                if not isinstance(values, dict):
                    continue
                for category, value in values.items():
                    if category in available_categories:
                        totals[category] = totals.get(category, 0) + int(value or 0)
        specific_totals = {
            category: value for category, value in totals.items() if category != "other"
        }
        if specific_totals:
            return max(specific_totals, key=specific_totals.get)
        if totals:
            return max(totals, key=totals.get)
        for category in ("pop", "ding", "cartoon", "impact", "other"):
            if category in available_categories:
                return category
        return sorted(available_categories)[0]


    @staticmethod
    def _available_local_category(
        category: str,
        available_categories: set[str],
        fallback_profile: dict[str, Any],
    ) -> str:
        if category in available_categories:
            return category
        if "other" in available_categories:
            return "other"
        return TextSfxSemanticAgent._coverage_category(
            available_categories,
            fallback_profile,
        )


    @staticmethod
    def _report_progress(
        callback: ProgressCallback | None,
        message: str,
    ) -> None:
        if callback is not None:
            callback(message)


    @staticmethod
    def _conversation_context(
        observations: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        context: list[dict[str, Any]] = []
        previous_end = 0
        for index, observation in enumerate(observations):
            start_us = int(observation.get("start_us", 0) or 0)
            duration_us = int(observation.get("duration_us", 0) or 0)
            context.append(
                {
                    "order": index,
                    "segment_id": str(observation.get("segment_id", "")),
                    "text": str(observation.get("text", "")),
                    "start_seconds": round(start_us / 1_000_000, 3),
                    "gap_before_seconds": round(
                        max(start_us - previous_end, 0) / 1_000_000,
                        3,
                    ),
                }
            )
            previous_end = max(previous_end, start_us + duration_us)
        return context


    @staticmethod
    def _clamp_float(value: Any) -> float:
        try:
            return max(0.0, min(float(value), 1.0))
        except (TypeError, ValueError):
            return 0.0
