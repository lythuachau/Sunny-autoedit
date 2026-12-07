from __future__ import annotations

import subprocess
from collections import Counter
from pathlib import Path
from uuid import uuid4

from .broll_fill import (
    FILL_POLICY,
    attached_footage,
    illustration_segments,
    is_repeated_broll,
    repeat_footage,
)
from .media import file_hash, probe_media
from .models import AudioEditPlan, JewelryPlan, MixSettings, Shot
from .product_scope import (
    POLICY,
    ProductIntent,
    ProductScopeStore,
    evaluate_sources,
    quote_span,
    scene_scope,
    text_key,
)
from .project import atomic_json, fingerprint
from .source_models import values as source_values
from .subtitles import DIRECTION, TOKEN, correct_subtitles


def _script_clock(audio, script: str) -> list[tuple]:
    correction = correct_subtitles(audio, script)
    tokens = [
        t
        for t in TOKEN.finditer(script)
        if not any(a.start() <= t.start() < a.end() for a in DIRECTION.finditer(script))
    ]
    words = [
        (token, word) for word in correction.words for token in TOKEN.findall(word.text)
    ]
    if correction.status != "corrected" or [text_key(t.group()) for t in tokens] != [
        text_key(t) for t, _ in words
    ]:
        return []
    return [
        (t.start(), t.end(), w.start_us, w.end_us) for t, (_, w) in zip(tokens, words)
    ]


def _inspect(
    candidate: dict, start: int, duration: int, folder: Path, root: Path
) -> dict:
    from .catalog import inspect_source

    data = inspect_source(
        str(root), candidate["path"], folder, start_us=start, duration_us=duration
    )
    parent = folder / candidate["sha256"] / f"{start}_{duration}"
    inspection = parent / "inspection.json"
    contact = parent / "contact.png"
    return {
        "source_path": candidate["path"],
        "source_hash": candidate["sha256"],
        "inspection_path": str(inspection),
        "inspection_hash": file_hash(inspection),
        "frame_hashes": {p: file_hash(Path(p)) for p in data["frames"]},
        "contact_path": str(contact),
        "contact_hash": file_hash(contact),
        "start_us": start,
        "duration_us": duration,
        "review_method": "metadata",
        "matches_product": None,
        "observation_reference": "Nhãn chủ nguồn; chưa xác nhận hình bằng mắt",
        "notes": "Đúng khoảng nguồn và nhãn đã khóa, vẫn cần duyệt hình trong Editor.",
    }


def auto_plan(
    jobs,
    job,
    request,
    library,
    *,
    inspect_frames: bool = False,
    use_ai_semantic: bool = False,
):
    from .audio_timing import align_beats_to_words, build_sentence_first_beats
    from .transition_pool import select_transitions_for_plan

    project = library.project
    packet = project.content(job.content_id)
    status, stock = ProductScopeStore(project).planning_scope(packet)
    saved_audio = AudioEditPlan.model_validate_json(
        Path(job.audio_plan_path).read_text(encoding="utf-8")
    )
    cfg = request.configuration
    auto = cfg.automation if cfg else None
    minimum = round(auto.pacing.minimum_seconds * 1e6) if auto else 2_800_000
    target = round(auto.pacing.target_seconds * 1e6) if auto else 3_800_000
    maximum = round(auto.pacing.maximum_seconds * 1e6) if auto else 5_000_000
    transition_us = auto.transitions.duration_ms * 1000 if auto else 350_000
    handle = (transition_us + 1) // 2
    recognized_text = " ".join(
        w.text.strip()
        for w in saved_audio.mapped_words
        if w.text and w.text.strip() and w.text.strip().casefold() != "voice"
    ).strip()
    effective_script = job.script_text.strip() or recognized_text
    timing_source = job.verification.get("timing_source", "unknown")
    beats: list[dict] = []
    timing: dict = {}
    if timing_source == "recognized_words" and recognized_text:
        beats, timing = build_sentence_first_beats(
            saved_audio.mapped_words,
            total_duration_us=saved_audio.duration_us,
            minimum_us=minimum,
            target_us=target,
            maximum_us=maximum,
        )
    if not beats:
        beats = jobs._compute_smart_beat_plan(
            effective_script, None, saved_audio.duration_us, minimum, target, maximum
        )
        beats, timing = align_beats_to_words(
            beats,
            saved_audio.mapped_words,
            minimum_us=minimum,
            maximum_us=maximum,
            recognized=timing_source == "recognized_words",
        )
    beat_cursor = 0
    for beat in beats:
        dur_b = beat["duration_us"]
        preset_spoken = str(beat.get("spoken_text") or "").strip()
        if preset_spoken:
            beat["_spoken_text"] = preset_spoken
        elif not job.script_text.strip() and saved_audio.mapped_words:
            spoken_words_in_beat = [
                w.text.strip()
                for w in saved_audio.mapped_words
                if w.text
                and w.text.strip()
                and w.text.strip().casefold() != "voice"
                and beat_cursor <= ((w.start_us + w.end_us) // 2) < beat_cursor + dur_b
            ]
            beat["_spoken_text"] = " ".join(spoken_words_in_beat) or beat.get("clause_text", "")
        else:
            beat["_spoken_text"] = beat.get("clause_text", "")
        beat_cursor += dur_b
    transitions = select_transitions_for_plan(
        cfg,
        len(beats) - 1,
        job.job_id,
        shot_descriptions=[b.get("clause_text", "") for b in beats],
    )
    intent = (
        ProductIntent.model_validate(status["record"]["intent"])
        if status["state"] == "confirmed"
        else None
    )
    clock = _script_clock(saved_audio, job.script_text)
    used = Counter()
    windows, used_ranges = {}, {}
    already_used = {
        r["sha256"] for r in jobs.ledger.list(job.batch_id) if r["job_id"] != job.job_id
    }
    reserved = (
        already_used
        if intent and not intent.reuse_sources
        else jobs.ledger.exclusive_sources(job.batch_id, job.job_id)
    )
    folder = jobs.base.folder(job.job_id) / ("product_scope_" + uuid4().hex)
    generated = folder / "generated"
    attached = [
        item
        for item in attached_footage(stock, status)
        if item["sha256"] not in reserved
    ]
    if not attached:
        raise ValueError(
            "Giỏ của bài chưa có video dùng được. Thêm video vào bài để dựng; không tạo khung chờ."
        )
    eligible_hashes = {item["sha256"] for item in attached}
    illustrations = [
        candidate for item in attached for candidate in illustration_segments(item)
    ]
    vision_cards: dict = {}
    ai_picks: dict = {}
    ai_report: dict = {"enabled": False, "vision": {}, "director": {}}
    if use_ai_semantic and attached:
        from .ai_broll_matcher import run_semantic_broll_ai

        sku_names = {s["sku_id"]: s["name"] for s in project.skus()}
        subject_hint = sku_names.get(intent.primary_sku_id, "") if intent else ""
        vision_cards, ai_picks, ai_report = run_semantic_broll_ai(
            jobs.base.root,
            beats,
            attached,
            subject_hint=subject_hint,
        )
    probed = {}
    shots, details = [], []
    cursor, previous = 0, ""
    overlap_us = 0
    eval_cache: dict[str, dict] = {}

    def _cached_eval(start_char: int, end_char: int) -> dict:
        scope_key = (
            fingerprint(scene_scope(intent, job.script_text, start_char, end_char))
            if intent
            else "__empty__"
        )
        cached = eval_cache.get(scope_key)
        if cached is not None:
            return cached
        res = evaluate_sources(
            stock,
            status,
            script=job.script_text,
            day=request.production_date,
            source_policy=request.source_policy,
            script_start=start_char,
            script_end=end_char,
        )
        eval_cache[scope_key] = res
        return res

    for index, beat in enumerate(beats):
        duration = beat["duration_us"]
        incoming, outgoing = (
            (handle if index else 0),
            (handle if index < len(beats) - 1 else 0),
        )
        spoken = [c for c in clock if c[2] < cursor + duration and c[3] > cursor]
        start_char, end_char = (
            (min(c[0] for c in spoken), max(c[1] for c in spoken))
            if spoken
            else (0, len(job.script_text))
        )
        evaluation = _cached_eval(start_char, end_char)
        reason = ""
        if intent and intent.scene_rules:
            if not spoken:
                reason = (
                    "Chưa căn được câu với mốc nhận dạng để chuyển sản phẩm an toàn"
                )
            for rule in intent.scene_rules:
                left, right = quote_span(job.script_text, rule.quote, rule.occurrence)
                if (
                    start_char < right
                    and end_char > left
                    and (start_char < left or end_char > right)
                    and rule.kind in {"product", "comparison", "neutral"}
                ):
                    reason = "Nhịp cảnh giao ranh giới quy tắc sản phẩm; cần chia hoặc thay hình tại marker"
        required = duration + incoming + outgoing
        candidates = (
            []
            if reason
            else [
                item | {"source_basis": "scoped"}
                for item in evaluation["candidates"]
                if item["sha256"] in eligible_hashes
            ]
        )
        candidates.extend(illustrations)
        clause = (
            job.script_text[start_char:end_char].strip()
            if job.script_text.strip() and spoken
            else ""
        ) or beat.get("_spoken_text") or beat.get("clause_text", "")
        terms = set(text_key(clause).split())
        ai_pick = ai_picks.get(index)

        def score(
            candidate,
            evaluation=evaluation,
            previous=previous,
            terms=terms,
            required=required,
            ai_pick=ai_pick,
            vision_cards=vision_cards,
        ):
            digest = candidate["sha256"]
            vcard = vision_cards.get(digest)
            vision_txt = (
                f"{vcard.scene_summary} {' '.join(vcard.tags)}" if vcard else ""
            )
            desc = " ".join(
                candidate.get("actions", [])
                + [candidate.get("description", ""), vision_txt]
            )
            preferred = sum(
                bool(
                    {
                        text_key(v)
                        for v in source_values(candidate["attributes"].get(k, []))
                    }
                    & {text_key(v) for v in allowed}
                )
                for k, allowed in evaluation["scope"]
                .get("preferred_attributes", {})
                .items()
            )
            action = evaluation["scope"].get("action", "")
            return (
                {"scoped": 1, "basket": 0}[candidate["source_basis"]],
                candidate["source_fit"] == "match",
                bool(
                    set(candidate["effective_sku_ids"])
                    & set(evaluation["scope"].get("sku_ids", []))
                ),
                candidate["segment"]["end_us"] - candidate["segment"]["start_us"]
                >= required,
                ai_pick is not None and digest == ai_pick["sha256"],
                preferred,
                bool(action and text_key(action) in text_key(desc)),
                len(terms & set(text_key(desc).split())),
                digest != previous,
                -used[digest],
                request.source_policy == "prefer_same_day"
                and candidate.get("shoot_date") == request.production_date,
                candidate["segment"]["end_us"] - candidate["segment"]["start_us"],
                digest,
            )

        proof = {
            "script_start": start_char,
            "script_end": end_char,
            "scope": dict(evaluation["scope"]),
            "rejected_counts": dict(evaluation["rejected_counts"]),
        }
        for candidate in sorted(candidates, key=score, reverse=True):
            digest = candidate["sha256"]
            try:
                if digest not in probed:
                    path = Path(candidate["path"]).resolve(strict=True)
                    if not path.is_relative_to(project.broll.resolve()):
                        raise ValueError("Video của bài nằm ngoài kho đã đăng ký.")
                    probed[digest] = probe_media(path)
                original = probed[digest]
                if (
                    original.sha256 != digest
                    or not original.width
                    or not original.height
                ):
                    raise ValueError("Video của bài không còn đúng tệp đã gửi.")
                segment = candidate["segment"]
                key = (digest, segment["start_us"], segment["end_us"])
                low, high = (
                    segment["start_us"] + incoming,
                    min(segment["end_us"], original.duration_us) - duration - outgoing,
                )
                repeat = None
                if high >= low:
                    media = original
                    source_start = min(high, windows.get(key, low))
                    inspection_root = project.broll
                    usage_range = (source_start, source_start + duration)
                else:
                    media, repeat = repeat_footage(
                        original, segment, required, generated
                    )
                    source_start = incoming
                    inspection_root = generated
                    usage_range = (
                        repeat["start_us"],
                        repeat["start_us"] + repeat["duration_us"],
                    )
                if inspect_frames:
                    inspection = _inspect(
                        media.model_dump(),
                        source_start - incoming,
                        required,
                        folder / "inspection",
                        inspection_root,
                    )
                else:
                    inspection = {
                        "frames_deferred": True,
                        "inspection_root": str(inspection_root),
                        "source_path": media.path,
                        "source_hash": media.sha256,
                        "inspection_path": "",
                        "inspection_hash": "",
                        "frame_hashes": {},
                        "contact_path": "",
                        "contact_hash": "",
                        "start_us": source_start - incoming,
                        "duration_us": required,
                        "review_method": "metadata",
                        "matches_product": None,
                        "observation_reference": "Nhãn chủ nguồn; hoãn trích xuất frame tới bước duyệt hình",
                        "notes": "Đúng khoảng nguồn và nhãn đã khóa; frame kiểm tra sẽ tạo khi mở duyệt hình.",
                    }
            except (OSError, ValueError, subprocess.SubprocessError):
                continue
            break
        else:
            raise ValueError(
                "Không có video trong giỏ đọc được để dựng cảnh này. Thêm hoặc thay tệp nguồn; bản dựng cũ giữ nguyên."
            )
        for a, b in used_ranges.get(digest, []):
            overlap_us += max(0, min(b, usage_range[1]) - max(a, usage_range[0]))
        used_ranges.setdefault(digest, []).append(usage_range)
        windows[key] = usage_range[1]
        basis = candidate["source_basis"]
        product_id = (
            "+".join(candidate["effective_sku_ids"]) or "NEUTRAL"
            if basis == "scoped"
            else "BROLL_ILLUSTRATION"
        )
        fit = "nearest" if repeat else candidate["source_fit"]
        proof.update(
            placeholder=False,
            source_fit=fit,
            source_basis=basis,
            catalog_fit=candidate["source_fit"],
            label_fingerprint=candidate["label_fingerprint"],
            segment=segment,
            file_stamp=candidate["file_stamp"],
            inspection=inspection,
        )
        if ai_pick is not None and digest == ai_pick["sha256"]:
            proof["ai_semantic"] = {
                "provider": ai_pick["provider"],
                "model": ai_pick["model"],
                "reason": ai_pick["reason"],
                "vision_summary": vision_cards[digest].scene_summary
                if digest in vision_cards
                else "",
            }
        elif digest in vision_cards and vision_cards[digest].scene_summary:
            proof["ai_vision_summary"] = vision_cards[digest].scene_summary
        if repeat:
            proof["repeat"] = repeat
        ai_note = (
            f" ✨ AI khớp cảnh ({ai_pick['provider']}): {ai_pick['reason']}."
            if ai_pick is not None and digest == ai_pick["sha256"]
            else ""
        )
        explanation = (
            "Cảnh gần nhất trong giỏ; đoạn nguồn ngắn được lặp. Xem lại B-roll."
            if repeat
            else "Minh họa gần nhất trong giỏ; chưa xác nhận khớp lời hoặc sản phẩm. Xem lại B-roll."
            if basis == "basket"
            else "Cảnh gần nhất trong giỏ: đúng sản phẩm, chưa xác nhận đủ chi tiết/hành động theo lời. Xem lại B-roll."
            if fit == "nearest"
            else f"Đúng {product_id}; đã lọc trong giỏ video của bài."
        ) + ai_note
        if reason:
            explanation += " " + reason
        used[digest] += 1
        previous = digest
        proof["reason"] = explanation
        shot = Shot(
            asset=media,
            source_start_us=source_start,
            target_start_us=cursor,
            duration_us=duration,
            product_id=product_id,
            rationale=explanation,
            transition_name=transitions[index] if index < len(transitions) else "",
            transition_duration_us=transition_us if index < len(transitions) else 0,
            source_evidence=proof,
        )
        shots.append(shot)
        details.append(
            {
                "shot_index": index + 1,
                "file_name": original.file_name,
                "clip_total_sec": round(media.duration_us / 1e6, 2),
                "duration_sec": round(duration / 1e6, 2),
                "target_range_sec": f"{cursor / 1e6:.2f}s → {(cursor + duration) / 1e6:.2f}s",
                "source_range_sec": f"{source_start / 1e6:.2f}s → {(source_start + duration) / 1e6:.2f}s",
                "beat_title": beat.get("shot_title", ""),
                "beat_clause": clause,
                "spoken_text": clause,
                "sku_ids": evaluation["scope"].get("sku_ids", []),
                "placeholder": proof["placeholder"],
                "source_fit": proof.get("source_fit"),
                "reason": explanation,
                "rejected_counts": proof["rejected_counts"],
                "transition": shot.transition_name,
            }
        )
        cursor += duration
    scope = {
        "policy": POLICY,
        "intent": status,
        "script_hash": packet["script_hash"],
        "audio_hash": packet["audio_hash"],
        "content_id": job.content_id,
        "inventory_revision": stock["revision"],
        "script_source_basket": stock.get("script_source_basket"),
        "source_policy": request.source_policy,
        "production_date": request.production_date,
        "generated_root": str(generated.resolve()),
        "source_fill_policy": FILL_POLICY,
        "reuse_sources": intent.reuse_sources if intent else True,
    }
    if request.music_mode == "auto":
        request = request.model_copy(update={"music_mode": "none"})
        with jobs.base.connect() as connection, connection:
            connection.execute(
                "UPDATE jewelry_batches SET request=? WHERE id=?",
                (request.model_dump_json(), job.batch_id),
            )
    plan = JewelryPlan(
        job_id=job.job_id,
        batch_id=job.batch_id,
        repo_root=str(project.broll),
        audio=saved_audio,
        shots=shots,
        music_mode=request.music_mode,
        music_path=request.music_path if request.music_mode == "file" else "",
        music_hash=file_hash(Path(request.music_path))
        if request.music_mode == "file"
        else None,
        music_rationale="Theo cấu hình đã chốt",
        mix=MixSettings(
            voice_gain_db=cfg.mix_reference.voice_gain_db
            if cfg and cfg.mix_reference
            else 0,
            music_gain_db=cfg.mix_reference.music_gain_db
            if cfg and cfg.mix_reference
            else -18,
            reference="Confirmed product scope",
        ),
        configuration_fingerprint=cfg.fingerprint() if cfg else "",
        source_scope_fingerprint=fingerprint(scope),
        product_scope=scope,
    )
    count = 0
    nearest_count = sum(d["source_fit"] == "nearest" for d in details)
    report = {
        "policy": POLICY,
        "scope": scope,
        "shots": details,
        "placeholder_count": count,
        "nearest_count": nearest_count,
        "cross_job_reuse_count": len(set(used) & already_used),
        "source_requirements_met": not (count or nearest_count)
        and status["state"] == "confirmed",
        "pc_visual_review_required": True,
    }
    report_path = folder / "source_decisions.json"
    atomic_json(report_path, report)
    ready = jobs.set_plan(job.job_id, plan)
    seconds = [s.duration_us / 1e6 for s in shots]
    summary = {
        "audio_name": saved_audio.source_name,
        "audio_duration_sec": round(saved_audio.duration_us / 1e6, 2),
        "original_audio_duration_sec": round(saved_audio.original_duration_us / 1e6, 2),
        "trimmed_silence_sec": round(
            (saved_audio.original_duration_us - saved_audio.duration_us) / 1e6, 2
        ),
        "video_duration_sec": round(cursor / 1e6, 2),
        "coverage_pct": round(cursor / saved_audio.duration_us * 100, 2),
        "source_coverage_pct": round(
            sum(s.duration_us for s in shots if not s.source_evidence["placeholder"])
            / saved_audio.duration_us
            * 100,
            2,
        ),
        "shot_count": len(shots),
        "unique_broll_files": len(used),
        "allocated_pool_sec": round(
            sum(i["duration_us"] for i in stock["items"] if i["sha256"] in used) / 1e6,
            2,
        ),
        "min_shot_sec": round(min(seconds), 2),
        "avg_shot_sec": round(sum(seconds) / len(seconds), 2),
        "max_shot_sec": round(max(seconds), 2),
        "overlapping_source_frames_sec": round(overlap_us / 1e6, 2),
        "sku_id": intent.primary_sku_id if intent else "Chờ xác nhận",
        "sku_match_method": POLICY,
        "sku_warning": f"{count} khung chờ: thay hình tại marker trước khi bàn giao."
        if count
        else f"{nearest_count} cảnh gần nhất từ giỏ video: xem lại trước khi bàn giao."
        if nearest_count
        else "",
        "timing_alignment": timing,
        "ai_report": ai_report,
        "audio_engine": job.verification.get("audio_engine", ""),
        "stt_provider": job.verification.get("stt_provider", ""),
        "recognized_word_count": int(job.verification.get("recognized_word_count", 0) or 0),
        "auto_title": job.verification.get("auto_title", ""),
        "visual_review_required": True,
        "shots_detail": details,
        "placeholder_count": count,
        "nearest_count": nearest_count,
        "cross_job_reuse_count": len(set(used) & already_used),
        "source_decisions_path": str(report_path),
        "source_decisions_hash": file_hash(report_path),
    }
    return jobs._update(
        ready,
        ready.state,
        "Đã dựng đủ hình từ giỏ; có cảnh cần xem lại B-roll"
        if nearest_count
        else ready.message,
        verification=ready.verification
        | {
            "auto_plan_summary": summary,
            "product_scope": scope,
            "source_placeholder_count": count,
            "source_nearest_count": nearest_count,
        },
    )


def is_placeholder(plan, shot) -> bool:
    scope, evidence = plan.product_scope or {}, shot.source_evidence or {}
    if scope.get("policy") != POLICY or evidence.get("placeholder") is not True:
        return False
    root = Path(scope.get("generated_root", "")).resolve()
    path = Path(shot.asset.path).resolve()
    return (
        root.name == "generated"
        and root.parent.name.startswith("product_scope_")
        and root.parent.parent.name == plan.job_id
        and path.parent == root
        and path.name == "waiting.mp4"
        and shot.product_id == "PENDING_SOURCE"
    )


def validate_product_plan(project, job, request, plan, store_root: Path) -> None:
    from .library import ProjectLibrary

    scope = plan.product_scope
    if (
        not scope
        or scope.get("policy") != POLICY
        or fingerprint(scope) != plan.source_scope_fingerprint
    ):
        raise ValueError("Ràng buộc sản phẩm của kế hoạch chưa hợp lệ.")
    packet = project.content(job.content_id)
    status, stock = ProductScopeStore(project).planning_scope(packet)
    expected_reuse = (
        status["record"]["intent"].get("reuse_sources", True)
        if status["state"] == "confirmed"
        else True
    )
    if scope.get("reuse_sources", True) != expected_reuse:
        raise ValueError("Chính sách dùng lại nguồn khác xác nhận của bài.")
    if (
        packet["script"] != job.script_text
        or packet["script_hash"] != scope["script_hash"]
        or packet["audio_hash"] != scope["audio_hash"]
        or status != scope["intent"]
        or request.source_policy != scope["source_policy"]
        or request.production_date != scope["production_date"]
        or stock["revision"] != scope["inventory_revision"]
        or (
            "script_source_basket" in scope
            and scope["script_source_basket"] != stock.get("script_source_basket")
        )
    ):
        raise ValueError(
            "Kịch bản, sản phẩm hoặc nhãn nguồn đã đổi; lập kế hoạch mới, giữ nguyên draft cũ."
        )
    by_hash = {i["sha256"]: i for i in stock["items"]}
    no_placeholders = scope.get("source_fill_policy") == FILL_POLICY
    attached_hashes = {i["sha256"] for i in attached_footage(stock, status)}
    clock = _script_clock(plan.audio, job.script_text)
    checked = set()
    intent = (
        ProductIntent.model_validate(status["record"]["intent"])
        if status["state"] == "confirmed"
        else None
    )
    eval_cache: dict[str, dict] = {}

    def _cached_eval(start_char: int, end_char: int) -> dict:
        scope_key = (
            fingerprint(scene_scope(intent, job.script_text, start_char, end_char))
            if intent
            else "__empty__"
        )
        cached = eval_cache.get(scope_key)
        if cached is not None:
            return cached
        res = evaluate_sources(
            stock,
            status,
            script=job.script_text,
            day=request.production_date,
            source_policy=request.source_policy,
            script_start=start_char,
            script_end=end_char,
        )
        eval_cache[scope_key] = res
        return res

    for index, shot in enumerate(plan.shots):
        proof = shot.source_evidence or {}
        if proof.get("placeholder"):
            if no_placeholders:
                raise ValueError(
                    "Lượt dựng mới cần video thật cho từng cảnh, không dùng khung chờ."
                )
            if not is_placeholder(plan, shot) or not Path(
                shot.asset.path
            ).resolve().is_relative_to(store_root.resolve() / job.job_id):
                raise ValueError("Khung chờ không thuộc đúng kho tác vụ này.")
            continue
        spoken = [
            c
            for c in clock
            if c[2] < shot.target_start_us + shot.duration_us
            and c[3] > shot.target_start_us
        ]
        expected_span = (
            (min(c[0] for c in spoken), max(c[1] for c in spoken))
            if spoken
            else (0, len(job.script_text))
        )
        if expected_span != (proof.get("script_start"), proof.get("script_end")):
            raise ValueError("Câu dùng để chọn sản phẩm lệch vị trí lời đọc của cảnh.")
        repeat = proof.get("repeat")
        source_hash = repeat["source_hash"] if repeat else shot.asset.sha256
        source_path = repeat["source_path"] if repeat else shot.asset.path
        item = by_hash.get(source_hash)
        if (
            not item
            or str(Path(source_path).resolve()) != item["path"]
            or proof.get("label_fingerprint") != item["label_fingerprint"]
            or (no_placeholders and source_hash not in attached_hashes)
        ):
            raise ValueError("Nguồn hoặc nhãn nguồn đổi sau khi lập kế hoạch.")
        evaluation = _cached_eval(proof["script_start"], proof["script_end"])
        if evaluation["scope"] != proof.get("scope"):
            raise ValueError("Quy tắc sản phẩm của cảnh đã thay đổi.")
        basis = proof.get("source_basis", "scoped")
        if basis not in {"scoped", "basket"} or (
            basis == "basket" and not no_placeholders
        ):
            raise ValueError("Cảnh không có nguồn khớp với chế độ dựng đã chọn.")
        source_options = (
            illustration_segments(item)
            if basis == "basket"
            else evaluation["candidates"]
        )
        candidates = [
            c
            for c in source_options
            if c["sha256"] == source_hash
            and c["segment"] == proof.get("segment")
            and c["source_fit"]
            == proof.get("catalog_fit", proof.get("source_fit", "match"))
        ]
        incoming = (
            (plan.shots[index - 1].transition_duration_us + 1) // 2 if index else 0
        )
        outgoing = (shot.transition_duration_us + 1) // 2
        if not candidates:
            raise ValueError(
                "Cảnh dùng sản phẩm hoặc thuộc tính ngoài phạm vi đã xác nhận."
            )
        expected_product = (
            "+".join(candidates[0]["effective_sku_ids"]) or "NEUTRAL"
            if basis == "scoped"
            else "BROLL_ILLUSTRATION"
        )
        if shot.product_id != expected_product or (
            no_placeholders
            and proof.get("source_fit")
            != ("nearest" if repeat else candidates[0]["source_fit"])
        ):
            raise ValueError("Nhãn cảnh minh họa hoặc sản phẩm chưa hợp lệ.")
        segment = candidates[0]["segment"]
        if repeat:
            required = incoming + shot.duration_us + outgoing
            if (
                not is_repeated_broll(plan, shot)
                or not Path(shot.asset.path)
                .resolve()
                .is_relative_to(store_root.resolve() / job.job_id)
                or repeat.get("start_us") != segment["start_us"]
                or not 0
                < repeat.get("duration_us", 0)
                <= segment["end_us"] - segment["start_us"]
                or repeat.get("output_us") != required
                or shot.source_start_us != incoming
                or shot.asset.duration_us < required
            ):
                raise ValueError("Đoạn lặp không khớp video và mốc thời gian đã chốt.")
        elif (
            shot.source_start_us - incoming < segment["start_us"]
            or shot.source_start_us + shot.duration_us + outgoing > segment["end_us"]
        ):
            raise ValueError("Chuyển cảnh chạm ngoài đoạn nguồn đã xác nhận sản phẩm.")
        for path, digest in {
            (shot.asset.path, shot.asset.sha256),
            (source_path, source_hash),
        }:
            if (path, digest) not in checked:
                if file_hash(Path(path)) != digest:
                    raise ValueError("Video nguồn đã đổi nội dung.")
                checked.add((path, digest))
        inspection = proof.get("inspection", {})
        if inspection.get("frames_deferred") is True and not inspection.get(
            "inspection_path"
        ):
            if (
                inspection.get("source_hash") != shot.asset.sha256
                or inspection.get("start_us", -1) < 0
                or inspection.get("start_us", -1) > shot.source_start_us - incoming
                or inspection.get("start_us", -1) + inspection.get("duration_us", 0)
                < shot.source_start_us + shot.duration_us + outgoing
            ):
                raise ValueError("Thiếu bằng chứng hình đúng phạm vi nguồn của cảnh.")
        elif (
            not Path(inspection.get("inspection_path", ""))
            .resolve()
            .is_relative_to(store_root.resolve() / job.job_id)
            or inspection.get("source_hash") != shot.asset.sha256
            or inspection.get("start_us", -1) > shot.source_start_us - incoming
            or inspection.get("start_us", -1) + inspection.get("duration_us", 0)
            < shot.source_start_us + shot.duration_us + outgoing
            or not ProjectLibrary._evidence_current(inspection)
        ):
            raise ValueError("Thiếu bằng chứng hình đúng phạm vi nguồn của cảnh.")


def is_nearest_source(shot) -> bool:
    proof = shot.source_evidence or {}
    visual = proof.get("visual") or {}
    return (
        proof.get("review_broll") is True
        or proof.get("source_fit") == "nearest"
        or (
            visual.get("assessment", {}).get("fit")
            in {"supporting", "insufficient_evidence", "unrelated"}
        )
    )


def source_marker_title(shot, index: int) -> str:
    proof = shot.source_evidence or {}
    if proof.get("placeholder"):
        return f"SUNNY · CHỜ NGUỒN · CẢNH {index:02d}"
    if is_nearest_source(shot):
        return f"SUNNY · CẢNH GẦN NHẤT · CẢNH {index:02d}"
    if (proof.get("visual") or {}).get("needs_review"):
        return f"SUNNY · XEM LẠI · CẢNH {index:02d}"
    return ""


def add_source_markers(content: dict, plan) -> None:
    pending = [(i, s) for i, s in enumerate(plan.shots, 1) if source_marker_title(s, i)]
    if not pending:
        return
    marks = content.get("time_marks") or {}
    content["time_marks"] = marks
    marks.setdefault("id", str(uuid4()).upper())
    for index, shot in pending:
        marks.setdefault("mark_items", []).append(
            {
                "id": str(uuid4()).upper(),
                "time_range": {"start": shot.target_start_us, "duration": 0},
                "color": "#f2bd60",
                "title": source_marker_title(shot, index),
            }
        )


def visual_items(plan, selected_index: int | None = None) -> list[dict]:
    from .library import ProjectLibrary

    result = []
    for index, shot in enumerate(plan.shots, 1):
        if selected_index is not None and index != selected_index:
            continue
        proof = shot.source_evidence or {}
        record = proof.get("inspection", {})
        repeat = proof.get("repeat")
        if record.get("frames_deferred") and (
            not record.get("inspection_path")
            or not Path(record["inspection_path"]).is_file()
        ):
            scope = plan.product_scope or {}
            generated_root = scope.get("generated_root", "")
            inspection_dir = (
                Path(generated_root).parent / "inspection"
                if generated_root
                else Path(plan.audio.source_path).resolve().parent / "inspection"
            )
            inspection_root = Path(
                record.get("inspection_root")
                or (generated_root if repeat and generated_root else plan.repo_root)
            )
            start_us = int(record.get("start_us", shot.source_start_us))
            duration_us = int(record.get("duration_us", shot.duration_us))
            record = _inspect(
                shot.asset.model_dump(),
                start_us,
                duration_us,
                inspection_dir,
                inspection_root,
            )
            if isinstance(shot.source_evidence, dict):
                shot.source_evidence["inspection"] = record
        if not ProjectLibrary._evidence_current(record):
            raise ValueError(
                f"Ảnh bằng chứng cảnh {index} đã đổi; cần lập lại kế hoạch."
            )
        result.append(
            {
                "shot_index": index,
                "file_name": Path(repeat["source_path"]).name
                if repeat
                else shot.asset.file_name,
                "source_path": shot.asset.path,
                "source_hash": shot.asset.sha256,
                "sku_id": shot.product_id,
                "source_start_us": shot.source_start_us,
                "duration_us": shot.duration_us,
                "record": record,
                "contact": record["contact_path"],
                "placeholder": bool(proof.get("placeholder")),
                "source_fit": "nearest"
                if is_nearest_source(shot)
                else proof.get("source_fit"),
            }
        )
    return result
