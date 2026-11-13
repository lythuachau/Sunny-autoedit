from __future__ import annotations

import subprocess
from collections import Counter
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont

from .media import file_hash, probe_media
from .models import AudioEditPlan, JewelryPlan, MixSettings, Shot
from .product_scope import (
    POLICY,
    ProductIntent,
    ProductScopeStore,
    evaluate_sources,
    inventory,
    quote_span,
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


def _placeholder(folder: Path, duration_us: int, job_id: str):
    folder.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (1080, 1920), "#101f30")
    draw = ImageDraw.Draw(image)
    font_path = Path("C:/Windows/Fonts/arial.ttf")
    font = (
        ImageFont.truetype(str(font_path), 48)
        if font_path.is_file()
        else ImageFont.load_default(size=48)
    )
    small = (
        ImageFont.truetype(str(font_path), 28)
        if font_path.is_file()
        else ImageFont.load_default(size=28)
    )
    draw.rounded_rectangle((90, 680, 990, 1160), radius=35, outline="#d8bd87", width=3)
    draw.text(
        (540, 840), "SUNNY · CHỜ B-ROLL ĐÚNG", fill="#edd29d", font=font, anchor="mm"
    )
    draw.text(
        (540, 940),
        "Giữ lời đọc · thay video tại marker",
        fill="white",
        font=small,
        anchor="mm",
    )
    draw.text((540, 1040), job_id[:8], fill="#9eafc1", font=small, anchor="mm")
    still, target = folder / "waiting.png", folder / "waiting.mp4"
    image.save(still)
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-loop",
            "1",
            "-i",
            str(still),
            "-t",
            f"{duration_us / 1e6 + 1:.6f}",
            "-r",
            "30",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "28",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "2",
            str(target),
        ],
        capture_output=True,
        check=True,
        timeout=180,
    )
    return probe_media(target)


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


def auto_plan(jobs, job, request, library):
    from .audio_timing import align_beats_to_words
    from .transition_pool import select_transitions_for_plan

    project = library.project
    packet = project.content(job.content_id)
    status = ProductScopeStore(project).intent(job.content_id, packet["script_hash"])
    stock = inventory(project)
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
    beats = jobs._compute_smart_beat_plan(
        job.script_text, None, saved_audio.duration_us, minimum, target, maximum
    )
    timing_source = job.verification.get("timing_source", "unknown")
    beats, timing = align_beats_to_words(
        beats,
        saved_audio.mapped_words,
        minimum_us=minimum,
        maximum_us=maximum,
        recognized=timing_source == "recognized_words",
    )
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
    placeholder = None
    shots, details = [], []
    cursor, previous = 0, ""
    overlap_us = 0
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
        evaluation = evaluate_sources(
            stock,
            status,
            script=job.script_text,
            day=request.production_date,
            source_policy=request.source_policy,
            script_start=start_char,
            script_end=end_char,
        )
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
        candidates = [
            c
            for c in evaluation["candidates"]
            if c["sha256"] not in reserved
            and c["segment"]["end_us"] - c["segment"]["start_us"]
            >= duration + incoming + outgoing
        ]
        if reason:
            candidates = []
        clause = job.script_text[start_char:end_char]
        terms = set(text_key(clause).split())

        def score(candidate, evaluation=evaluation, previous=previous, terms=terms):
            digest = candidate["sha256"]
            desc = " ".join(
                candidate.get("actions", []) + [candidate.get("description", "")]
            )
            preferred = sum(
                bool({text_key(v) for v in source_values(candidate["attributes"].get(k, []))}
                & {text_key(v) for v in allowed})
                for k, allowed in evaluation["scope"]
                .get("preferred_attributes", {})
                .items()
            )
            action = evaluation["scope"].get("action", "")
            return (
                digest != previous,
                -used[digest],
                preferred,
                bool(action and text_key(action) in text_key(desc)),
                len(terms & set(text_key(desc).split())),
                request.source_policy == "prefer_same_day"
                and candidate.get("shoot_date") == request.production_date,
                candidate["segment"]["end_us"] - candidate["segment"]["start_us"],
                digest,
            )

        proof = {
            "script_start": start_char,
            "script_end": end_char,
            "scope": evaluation["scope"],
            "rejected_counts": evaluation["rejected_counts"],
        }
        if candidates:
            candidate = max(candidates, key=score)
            digest = candidate["sha256"]
            media = probe_media(Path(candidate["path"]))
            if media.sha256 != digest:
                raise ValueError(
                    "Video đổi nội dung sau kiểm tra; quét kho và lập lại kế hoạch."
                )
            segment = candidate["segment"]
            low, high = (
                segment["start_us"] + incoming,
                segment["end_us"] - duration - outgoing,
            )
            key = (digest, segment["start_us"], segment["end_us"])
            source_start = min(high, windows.get(key, low))
            for a, b in used_ranges.get(digest, []):
                overlap_us += max(
                    0, min(b, source_start + duration) - max(a, source_start)
                )
            used_ranges.setdefault(digest, []).append(
                (source_start, source_start + duration)
            )
            windows[key] = source_start + duration
            product_id = "+".join(candidate["effective_sku_ids"]) or "NEUTRAL"
            proof.update(
                placeholder=False,
                label_fingerprint=candidate["label_fingerprint"],
                segment=segment,
                file_stamp=candidate["file_stamp"],
                inspection=_inspect(
                    candidate,
                    source_start - incoming,
                    duration + incoming + outgoing,
                    folder / "inspection",
                    project.broll,
                ),
            )
            explanation = f"Đúng {product_id}; thuộc tính bắt buộc và giỏ nguồn đã lọc trước khi xếp hạng hành động/góc quay."
            used[digest] += 1
            previous = digest
        else:
            if placeholder is None:
                placeholder = _placeholder(
                    folder / "generated",
                    max(b["duration_us"] for b in beats) + 2 * handle,
                    job.job_id,
                )
            media, source_start, product_id = placeholder, incoming, "PENDING_SOURCE"
            reason = reason or (
                "Chờ xác nhận sản phẩm theo kịch bản mới"
                if status["state"] != "confirmed"
                else "Chưa có đoạn nguồn đúng sản phẩm/thuộc tính/hành động đủ dài và chưa được phân cho bài khác"
            )
            proof.update(
                placeholder=True,
                reason=reason,
                inspection=_inspect(
                    media.model_dump(),
                    0,
                    duration + incoming + outgoing,
                    folder / "inspection",
                    folder / "generated",
                ),
            )
            explanation = "KHUNG CHỜ · " + reason
            previous = ""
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
                "file_name": media.file_name,
                "clip_total_sec": round(media.duration_us / 1e6, 2),
                "duration_sec": round(duration / 1e6, 2),
                "target_range_sec": f"{cursor / 1e6:.2f}s → {(cursor + duration) / 1e6:.2f}s",
                "source_range_sec": f"{source_start / 1e6:.2f}s → {(source_start + duration) / 1e6:.2f}s",
                "beat_title": beat.get("shot_title", ""),
                "beat_clause": clause,
                "spoken_text": clause,
                "sku_ids": evaluation["scope"].get("sku_ids", []),
                "placeholder": proof["placeholder"],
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
        "source_policy": request.source_policy,
        "production_date": request.production_date,
        "generated_root": str((folder / "generated").resolve()),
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
    count = sum(d["placeholder"] for d in details)
    report = {
        "policy": POLICY,
        "scope": scope,
        "shots": details,
        "placeholder_count": count,
        "cross_job_reuse_count": len(set(used) & already_used),
        "source_requirements_met": not count and status["state"] == "confirmed",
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
        else "",
        "timing_alignment": timing,
        "visual_review_required": True,
        "shots_detail": details,
        "placeholder_count": count,
        "cross_job_reuse_count": len(set(used) & already_used),
        "source_decisions_path": str(report_path),
        "source_decisions_hash": file_hash(report_path),
    }
    return jobs._update(
        ready,
        ready.state,
        "Đã tạo kế hoạch có khung chờ cần bổ sung" if count else ready.message,
        verification=ready.verification
        | {
            "auto_plan_summary": summary,
            "product_scope": scope,
            "source_placeholder_count": count,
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
    status = ProductScopeStore(project).intent(job.content_id, packet["script_hash"])
    stock = inventory(project)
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
    ):
        raise ValueError(
            "Kịch bản, sản phẩm hoặc nhãn nguồn đã đổi; lập kế hoạch mới, giữ nguyên draft cũ."
        )
    by_hash = {i["sha256"]: i for i in stock["items"]}
    clock = _script_clock(plan.audio, job.script_text)
    checked = set()
    for index, shot in enumerate(plan.shots):
        proof = shot.source_evidence or {}
        if proof.get("placeholder"):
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
        item = by_hash.get(shot.asset.sha256)
        if (
            not item
            or str(Path(shot.asset.path).resolve()) != item["path"]
            or proof.get("label_fingerprint") != item["label_fingerprint"]
        ):
            raise ValueError("Nguồn hoặc nhãn nguồn đổi sau khi lập kế hoạch.")
        evaluation = evaluate_sources(
            stock,
            status,
            script=job.script_text,
            day=request.production_date,
            source_policy=request.source_policy,
            script_start=proof["script_start"],
            script_end=proof["script_end"],
        )
        if evaluation["scope"] != proof.get("scope"):
            raise ValueError("Quy tắc sản phẩm của cảnh đã thay đổi.")
        candidates = [
            c
            for c in evaluation["candidates"]
            if c["sha256"] == shot.asset.sha256 and c["segment"] == proof.get("segment")
        ]
        incoming = (
            (plan.shots[index - 1].transition_duration_us + 1) // 2 if index else 0
        )
        outgoing = (shot.transition_duration_us + 1) // 2
        if not candidates or shot.product_id != (
            "+".join(candidates[0]["effective_sku_ids"]) or "NEUTRAL"
        ):
            raise ValueError(
                "Cảnh dùng sản phẩm hoặc thuộc tính ngoài phạm vi đã xác nhận."
            )
        segment = candidates[0]["segment"]
        if (
            shot.source_start_us - incoming < segment["start_us"]
            or shot.source_start_us + shot.duration_us + outgoing > segment["end_us"]
        ):
            raise ValueError("Chuyển cảnh chạm ngoài đoạn nguồn đã xác nhận sản phẩm.")
        if shot.asset.sha256 not in checked:
            if file_hash(Path(shot.asset.path)) != shot.asset.sha256:
                raise ValueError("Video nguồn đã đổi nội dung.")
            checked.add(shot.asset.sha256)
        inspection = proof.get("inspection", {})
        if (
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


def add_source_markers(content: dict, plan) -> None:
    pending = [
        (i, s)
        for i, s in enumerate(plan.shots, 1)
        if (s.source_evidence or {}).get("placeholder")
    ]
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
                "title": f"SUNNY · CHỜ NGUỒN · CẢNH {index:02d}",
            }
        )


def visual_items(plan, selected_index: int | None = None) -> list[dict]:
    from .library import ProjectLibrary

    result = []
    for index, shot in enumerate(plan.shots, 1):
        if selected_index is not None and index != selected_index:
            continue
        record = (shot.source_evidence or {}).get("inspection", {})
        if not ProjectLibrary._evidence_current(record):
            raise ValueError(
                f"Ảnh bằng chứng cảnh {index} đã đổi; cần lập lại kế hoạch."
            )
        result.append(
            {
                "shot_index": index,
                "file_name": shot.asset.file_name,
                "source_path": shot.asset.path,
                "source_hash": shot.asset.sha256,
                "sku_id": shot.product_id,
                "source_start_us": shot.source_start_us,
                "duration_us": shot.duration_us,
                "record": record,
                "contact": record["contact_path"],
                "placeholder": bool((shot.source_evidence or {}).get("placeholder")),
            }
        )
    return result
