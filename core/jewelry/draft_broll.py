from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from .draft_broll_vision import available_windows, pick, read_frames, still
from .media import probe_media
from .product_scope import ProductScopeStore, evaluate_sources
from .project import ProjectT, find_codex_executable, fingerprint
from .source_catalog import SourceCatalog
from .timeline import (
    CONTENT_TYPES,
    TimelineError,
    TimelineMedia,
    scoped_file,
    verified_media,
)
from .timeline_native import voice_cues
from .validation import _resolve_draft_media_path
from .visual_models import RegisteredMedia

MAX_LOCAL_SOURCE = 512 * 1024**2


def clip_index(clip_id: str, shots: list) -> int:
    index = int(clip_id.split("_")[1]) - 1
    if not 0 <= index < len(shots):
        raise TimelineError("DRAFT_SCENE_MISSING", "Không tìm thấy cảnh này.", 404)
    return index


def scene_parts(native: dict, index: int) -> tuple[dict, dict]:
    tracks = [
        t
        for t in native["tracks"]
        if t.get("name") == "B-roll" and t["type"] == "video"
    ]
    if len(tracks) != 1 or index >= len(tracks[0]["segments"]):
        raise TimelineError("DRAFT_SCENE_STALE", "Lớp B-roll không khớp bản đang xem.")
    segment = tracks[0]["segments"][index]
    rows = [
        m for m in native["materials"]["videos"] if m["id"] == segment["material_id"]
    ]
    if len(rows) != 1 or segment.get("speed", 1) != 1 or segment.get("reverse"):
        raise TimelineError(
            "DRAFT_SCENE_STALE", "Cảnh không có đúng nguồn video hoặc đã đổi tốc độ."
        )
    return segment, rows[0]


def binding_for(
    source, current: Path, material: dict, selected: dict | None, index: int
) -> TimelineMedia:
    path = _resolve_draft_media_path(material["path"], current)
    if selected:
        asset = selected["asset"]
        rel = Path(selected["file"])
        if (
            rel.is_absolute()
            or ".." in rel.parts
            or path != current / rel
            or material["id"] != selected["material_id"]
        ):
            raise TimelineError("DRAFT_SCENE_SOURCE", "Nguồn của cảnh đã đổi.")
        media = RegisteredMedia(
            media_id=f"m_v_{asset['sha256']}",
            kind="video",
            sha256=asset["sha256"],
            duration_us=asset["duration_us"],
        )
        return TimelineMedia(media, path, current / "assets")
    digest = source.plan.shots[index].asset.sha256
    binding = next(
        (
            b
            for b in source.scope.media
            if b.media.kind == "video" and b.media.sha256 == digest
        ),
        None,
    )
    if binding is None:
        raise TimelineError(
            "DRAFT_SCENE_SOURCE", "Nguồn của cảnh không còn trong bài dựng."
        )
    return (
        binding
        if binding.path == path
        else TimelineMedia(binding.media, path, current / "assets")
    )


def copy_verified(path: Path, target: Path, expected: str) -> None:
    with path.open("rb") as src, target.open("xb") as dst:
        shutil.copyfileobj(src, dst, length=1024 * 1024)
    with target.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise TimelineError(
                "DRAFT_SCENE_SOURCE_CHANGED", "Nội dung nguồn đã đổi. Giữ nguyên cảnh."
            )


def replace_native(native: dict, target: Path, index: int, reviewed: dict) -> dict:
    segment, old = scene_parts(native, index)
    asset = reviewed["asset"]
    leaf = Path(asset["path"]).suffix.casefold()
    folder = target / "assets" / "broll"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (asset["sha256"][:20] + leaf)
    if not path.exists():
        copy_verified(Path(asset["path"]), path, asset["sha256"])
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != asset["sha256"]:
            raise TimelineError(
                "DRAFT_SCENE_SOURCE_CHANGED",
                "Nguồn của cảnh không còn đúng kết quả đã đọc.",
            )
    material_id = uuid4().hex
    material = old | {
        "id": material_id,
        "material_id": material_id,
        "local_material_id": "",
        "path": str(path),
        "media_path": "",
        "material_name": reviewed["name"],
        "duration": asset["duration_us"],
        "height": asset["height"],
        "width": asset["width"],
        "audio_fade": None,
    }
    native["materials"]["videos"].append(material)
    segment["material_id"] = material_id
    segment["source_timerange"] = segment["source_timerange"] | {
        "start": reviewed["start_us"]
    }
    return {
        "asset": {k: v for k, v in asset.items() if k not in {"path", "file_name"}},
        "file": path.relative_to(target).as_posix(),
        "name": reviewed["name"],
        "material_id": material_id,
        "start_us": reviewed["start_us"],
        "rationale": reviewed["reason"],
        "layout": reviewed["layout"],
    }


def native_codex() -> Path:
    location = find_codex_executable()
    npm = Path(os.environ.get("APPDATA", str(Path.home()))) / "npm"
    vendor = (
        npm
        / "node_modules/@openai/codex/node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe"
    )
    for path in [Path(location), vendor] if location else [vendor]:
        if path.suffix.casefold() == ".exe" and path.is_file():
            return path.resolve()
    raise TimelineError(
        "DRAFT_CODEX_REQUIRED", "Chưa tìm thấy Codex CLI trên PC để kiểm tra cảnh.", 503
    )


def workbench_stock(project, packet):
    catalog = SourceCatalog(project)
    active = catalog._active()
    if active is not None:
        return ProductScopeStore(project).planning_scope(packet)
    with catalog.snapshot_read():
        return ProductScopeStore(project).planning_scope(packet)


def replacement_scope(jobs, source, index: int):
    request = jobs.request(source.job.batch_id)
    project = ProjectT(request.project_root)
    packet = project.content(source.job.content_id)
    intent, stock = workbench_stock(project, packet)
    shot = source.plan.shots[index]
    proof = shot.source_evidence or {}
    start, end = proof.get("script_start"), proof.get("script_end")
    if (
        type(start) is not int
        or type(end) is not int
        or not 0 <= start < end <= len(packet["script"])
    ):
        raise TimelineError(
            "DRAFT_NO_VOICE_SPAN", "Chưa có câu voice đã căn cho cảnh này."
        )
    args = {
        "script": packet["script"],
        "day": packet["production_date"],
        "script_start": start,
        "script_end": end,
        "source_use": "replacement",
    }
    return project, intent, stock, args


def catalog_context(intent: dict, stock: dict) -> str:
    return fingerprint(
        [
            intent["state"],
            intent["revision"],
            stock["revision"],
            stock.get("script_source_basket"),
        ]
    )


def current_catalog_context(jobs, source, index: int) -> str:
    _, intent, stock, _ = replacement_scope(jobs, source, index)
    return catalog_context(intent, stock)


def local_attestation(jobs, source, index: int) -> dict:
    project, intent, stock, args = replacement_scope(jobs, source, index)
    matches = evaluate_sources(stock | {"items": []}, intent, **args)
    scope = matches["scope"]
    skus = scope.get("sku_ids") or []
    if matches["intent_state"] != "confirmed" or scope.get("ambiguous"):
        raise TimelineError(
            "DRAFT_LOCAL_SCOPE",
            "Cảnh chưa có sản phẩm đã xác nhận; chọn lại cảnh hoặc dùng nguồn NAS đã gắn nhãn.",
        )
    names = {row["sku_id"]: row["name"] for row in project.skus()}
    if len(skus) != 1 and not scope.get("neutral"):
        raise TimelineError(
            "DRAFT_LOCAL_SCOPE",
            "Cảnh có nhiều sản phẩm; dùng nguồn NAS đã xác nhận theo đoạn.",
        )
    return {
        "label": "Cảnh trung tính, không có sản phẩm"
        if scope.get("neutral")
        else names.get(skus[0], skus[0]),
        "attributes": scope.get("required_attributes") or {},
        "action": scope.get("action") if scope.get("require_action") else "",
        "fingerprint": fingerprint(
            [source.fingerprint, index, intent["revision"], scope]
        ),
        "scope": scope,
        "catalog_context": catalog_context(intent, stock),
    }


def review_nas_source(
    jobs,
    source,
    current,
    native,
    state,
    index,
    source_hash,
    operation,
    *,
    read=read_frames,
) -> dict:
    project, intent, stock, args = replacement_scope(jobs, source, index)
    narrow = stock | {
        "items": [item for item in stock["items"] if item["sha256"] == source_hash]
    }
    matches = evaluate_sources(narrow, intent, **args)
    if not matches["candidates"]:
        raise TimelineError(
            "DRAFT_SOURCE_MISMATCH",
            "Nguồn chưa có nhãn đúng sản phẩm hoặc thiếu thuộc tính bắt buộc của cảnh.",
        )
    entry = matches["candidates"][0]
    original = scoped_file(Path(entry["path"]), project.broll)
    suffix = original.suffix.casefold()
    if (
        suffix not in CONTENT_TYPES["video"]
        or not 0 < original.stat().st_size <= MAX_LOCAL_SOURCE
    ):
        raise TimelineError(
            "DRAFT_SOURCE_FORMAT", "Chọn video MP4, MOV hoặc WebM tối đa 512 MB."
        )
    path = operation / f"source{suffix}"
    copy_verified(original, path, source_hash)
    asset = verify_video(path, source_hash)
    result = review_candidate(
        source,
        current,
        native,
        state,
        index,
        asset,
        entry["file_name"],
        matches,
        operation,
        read=read,
    )
    return result | {"catalog_context": catalog_context(intent, stock)}


def verify_video(path: Path, expected: str):
    import subprocess

    try:
        asset = probe_media(path)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise TimelineError(
            "DRAFT_SOURCE_FORMAT", "Chưa đọc được video đã chọn. Giữ nguyên cảnh."
        ) from exc
    if asset.sha256 != expected or min(asset.width, asset.height) <= 0:
        raise TimelineError("DRAFT_SOURCE_FORMAT", "Tệp không có luồng video hợp lệ.")
    return asset


def read_local_upload(stream: BinaryIO, name: str, size: int, operation: Path):
    suffix = Path(name).suffix.casefold()
    if suffix not in CONTENT_TYPES["video"] or not 0 < size <= MAX_LOCAL_SOURCE:
        raise TimelineError(
            "DRAFT_SOURCE_FORMAT", "Chọn MP4, MOV hoặc WebM tối đa 512 MB.", 400
        )
    path = operation / ("source" + suffix)
    remaining, digest = size, hashlib.sha256()
    try:
        with path.open("xb") as output:
            while remaining:
                block = stream.read(min(remaining, 1024 * 1024))
                if not block:
                    raise TimelineError(
                        "DRAFT_UPLOAD_INTERRUPTED", "Chưa nhận đủ video. Không gọi AI."
                    )
                digest.update(block)
                remaining -= len(block)
                output.write(block)
    except OSError as exc:
        path.unlink(missing_ok=True)
        raise TimelineError(
            "DRAFT_UPLOAD_INTERRUPTED", "Chưa nhận đủ video. Không gọi AI."
        ) from exc
    except TimelineError:
        path.unlink(missing_ok=True)
        raise
    return verify_video(path, digest.hexdigest())


def review_local_source(
    jobs,
    source,
    current,
    native,
    state,
    index,
    command,
    stream,
    size,
    operation,
    *,
    read=read_frames,
):
    confirmation = local_attestation(jobs, source, index)
    if command.scope_hash != confirmation["fingerprint"]:
        raise TimelineError(
            "DRAFT_LOCAL_SCOPE_CHANGED",
            "Yêu cầu sản phẩm của cảnh đã đổi; cần xác nhận lại.",
        )
    asset = read_local_upload(stream, command.name, size, operation)
    _, intent, stock, args = replacement_scope(jobs, source, index)
    catalog_at_upload = catalog_context(intent, stock)
    if catalog_at_upload != confirmation["catalog_context"]:
        raise TimelineError(
            "DRAFT_LOCAL_SCOPE_CHANGED",
            "Nhãn hoặc danh mục thay đổi trong lúc gửi; xác nhận lại cảnh.",
        )
    known = [item for item in stock["items"] if item["sha256"] == asset.sha256]
    if known:
        matches = evaluate_sources(stock | {"items": known}, intent, **args)
        if not matches["candidates"]:
            raise TimelineError(
                "DRAFT_SOURCE_MISMATCH",
                "Video đã có nhãn NAS không khớp cảnh. Giữ nguyên lựa chọn cũ.",
            )
    else:
        matches = {
            "scope": confirmation["scope"],
            "candidates": [{"segment": {"start_us": 0, "end_us": asset.duration_us}}],
        }
    result = review_candidate(
        source,
        current,
        native,
        state,
        index,
        asset,
        command.name,
        matches,
        operation,
        read=read,
        user_attested=not known,
    )
    return result | {"catalog_context": catalog_at_upload}


def review_candidate(
    source,
    current,
    native,
    state,
    index,
    asset,
    name,
    matches,
    operation,
    *,
    read,
    user_attested=False,
):
    shot = source.plan.shots[index]
    source_hash, path = asset.sha256, Path(asset.path)
    length = shot.duration_us
    incoming = (
        (source.plan.shots[index - 1].transition_duration_us + 1) // 2 if index else 0
    )
    outgoing = (shot.transition_duration_us + 1) // 2
    selected = state.get("selections", {})
    reused, taken = [], []
    for i, other in enumerate(source.plan.shots):
        selection = selected.get(f"video_{i + 1:04d}")
        if selection is None and (other.source_evidence or {}).get("placeholder"):
            continue
        if (
            selection["asset"]["sha256"] if selection else other.asset.sha256
        ) == source_hash:
            a = selection["start_us"] if selection else other.source_start_us
            b = a + other.duration_us
            taken.append((a, b))
            reused.append(
                {
                    "index": i,
                    "range_us": [a, b],
                    "layout": selection["layout"] if selection else other.rationale,
                }
            )
    windows = []
    for match in matches["candidates"]:
        lo, hi = (
            match["segment"]["start_us"] + incoming,
            min(asset.duration_us, match["segment"]["end_us"]) - outgoing,
        )
        if hi - lo < length:
            continue
        blocked = [
            [max(0, a - lo - outgoing), min(hi - lo, b - lo + incoming)]
            for a, b in taken
            if a - outgoing < hi and b + incoming > lo
        ]
        windows.extend(
            (lo + a, lo + b) for a, b in available_windows(hi - lo, length, blocked)
        )
    windows = sorted(set(windows))
    if not windows:
        raise TimelineError(
            "DRAFT_NO_WINDOWS", "Video không còn đoạn đủ dài và tách biệt để thay cảnh."
        )
    voice = voice_cues(source.plan)[index].text
    context = {
        "product_confirmed_for_trial": matches["scope"]["sku_ids"],
        "required_attributes": matches["scope"].get("required_attributes", {}),
        "required_action": matches["scope"]["action"]
        if matches["scope"].get("require_action")
        else "",
        "source_identity": "explicit_user_confirmation"
        if user_attested
        else "verified_catalog_labels",
        "voice": voice,
        "timeline_us": [shot.target_start_us, shot.target_start_us + length],
        "scene": index + 1,
        "previous": None,
        "following": None,
        "reused": reused,
        "windows": [],
    }
    images = []
    image_for = {}
    for key, i in (("previous", index - 1), ("following", index + 1)):
        if not 0 <= i < len(source.plan.shots):
            continue
        other = source.plan.shots[i]
        selection = selected.get(f"video_{i + 1:04d}")
        if not selection and (other.source_evidence or {}).get("placeholder"):
            continue
        segment, material = scene_parts(native, i)
        binding = binding_for(source, current, material, selection, i)
        image = operation / f"{key}.jpg"
        with verified_media(binding)[0]:
            still(
                binding.path,
                segment["source_timerange"]["start"] + other.duration_us // 2,
                image,
            )
        images.append(image)
        image_for[i] = len(images)
        context[key] = {
            "image_index": len(images),
            "layout": selection["layout"] if selection else other.rationale,
        }
    same_source = context["reused"]
    if len(images) + sum(row["index"] not in image_for for row in same_source) > 4:
        raise TimelineError(
            "DRAFT_TOO_MUCH_REUSE",
            "Nguồn đã dùng nhiều lần trong bài; chọn video khác để tránh lặp bố cục.",
        )
    for row in same_source:
        i = row.pop("index")
        if i not in image_for:
            segment, material = scene_parts(native, i)
            binding = binding_for(
                source, current, material, selected.get(f"video_{i + 1:04d}"), i
            )
            image = operation / f"used{i}.jpg"
            with verified_media(binding)[0]:
                still(
                    binding.path,
                    segment["source_timerange"]["start"]
                    + source.plan.shots[i].duration_us // 2,
                    image,
                )
            images.append(image)
            image_for[i] = len(images)
        row["image_index"] = image_for[i]
    windows = (
        [windows[0], windows[-1]]
        if len(windows) > 1 and len(images) <= 2
        else windows[:1]
    )
    for i, (a, b) in enumerate(windows):
        numbers = []
        for n, pos in enumerate((a + length // 8, b - length // 8)):
            image = operation / f"w{i}-{n}.jpg"
            still(path, pos, image)
            images.append(image)
            numbers.append(len(images))
        context["windows"].append(
            {"id": f"w{i}", "range_us": [a, b], "images": numbers}
        )
    reply, usage = read(native_codex(), operation, context, images)
    decision = pick(reply, context)
    if not decision:
        return {
            "changed": False,
            "usage": usage,
            "reason": max(reply["windows"], key=lambda row: row["score"])["reason"],
        }
    window = next(w for w in context["windows"] if w["id"] == decision["id"])
    return decision | {
        "changed": True,
        "usage": usage,
        "name": name,
        "asset": asset.model_dump(mode="json"),
        "start_us": window["range_us"][0],
    }
