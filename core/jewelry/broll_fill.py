from __future__ import annotations

import subprocess
from math import ceil
from pathlib import Path

from .media import probe_media
from .project import fingerprint

FILL_POLICY = "attached_footage_only_v1"


def attached_footage(stock: dict, status: dict) -> list[dict]:
    basket = stock.get("script_source_basket")
    if basket is not None:
        hashes = set(basket["hashes"])
    elif status.get("state") == "confirmed":
        hashes = set(
            (status.get("record") or {}).get("intent", {}).get("source_hashes", [])
        )
    else:
        return []
    return [
        item
        for item in stock["items"]
        if item["sha256"] in hashes
        and item.get("identity_state") != "missing_file"
        and item.get("file_stamp")
        and item["duration_us"] > 0
    ]


def illustration_segments(item: dict) -> list[dict]:
    segments = [
        segment
        for segment in item["segments"]
        if 0 <= segment["start_us"] < segment["end_us"] <= item["duration_us"]
    ]
    if item["identity_state"] not in {"confirmed", "catalog_confirmed"} or not segments:
        segments = [
            {
                "start_us": 0,
                "end_us": item["duration_us"],
                "sku_ids": [],
                "attributes": {},
                "actions": [],
                "neutral": False,
            }
        ]
    return [
        item
        | {
            "segment": segment,
            "attributes": segment["attributes"],
            "actions": segment["actions"],
            "effective_sku_ids": segment["sku_ids"],
            "source_fit": "nearest",
            "source_basis": "basket",
        }
        for segment in segments
    ]


def repeat_footage(media, segment: dict, duration: int, folder: Path):
    start = segment["start_us"]
    span = min(segment["end_us"], media.duration_us) - start
    if span <= 0:
        raise ValueError("Đoạn video không có khung hình để lặp.")
    recipe = {
        "source_hash": media.sha256,
        "source_path": media.path,
        "start_us": start,
        "duration_us": span,
        "output_us": duration,
    }
    key = fingerprint(recipe)[:16]
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"broll_repeat_{key}.mp4"
    if not target.exists():
        excerpt = folder / f"excerpt_{key}.mp4"
        pending = folder / f"partial_{key}.mp4"
        base = ["ffmpeg", "-nostdin", "-v", "error", "-n"]
        codec = [
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-threads",
            "2",
        ]
        try:
            subprocess.run(
                base
                + [
                    "-ss",
                    f"{start / 1e6:.6f}",
                    "-i",
                    media.path,
                    "-map",
                    "0:V:0",
                    "-t",
                    f"{span / 1e6:.6f}",
                    "-vf",
                    "scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1,fps=30:round=up",
                ]
                + codec
                + [str(excerpt)],
                check=True,
                capture_output=True,
                timeout=120,
            )
            subprocess.run(
                base
                + [
                    "-stream_loop",
                    "-1",
                    "-i",
                    str(excerpt),
                    "-map",
                    "0:V:0",
                    "-frames:v",
                    str(ceil(duration * 30 / 1_000_000) + 1),
                ]
                + codec
                + [str(pending)],
                check=True,
                capture_output=True,
                timeout=120,
            )
            checked = probe_media(pending)
            if (
                not checked.width
                or not checked.height
                or checked.duration_us < duration
            ):
                raise ValueError("Đoạn lặp chưa đủ khung hình.")
            pending.replace(target)
        finally:
            excerpt.unlink(missing_ok=True)
            pending.unlink(missing_ok=True)
    asset = probe_media(target)
    return asset, recipe | {"asset_hash": asset.sha256}


def is_repeated_broll(plan, shot) -> bool:
    scope = plan.product_scope or {}
    proof = shot.source_evidence or {}
    repeat = proof.get("repeat")
    if scope.get("source_fill_policy") != FILL_POLICY or not isinstance(repeat, dict):
        return False
    root = Path(scope.get("generated_root", "")).resolve()
    output = Path(shot.asset.path).resolve()
    origin = Path(repeat.get("source_path") or ".").resolve()
    recipe = {k: v for k, v in repeat.items() if k != "asset_hash"}
    return (
        root.name == "generated"
        and root.parent.name.startswith("product_scope_")
        and root.parent.parent.name == plan.job_id
        and output.parent == root
        and output.name == f"broll_repeat_{fingerprint(recipe)[:16]}.mp4"
        and origin.is_relative_to(Path(plan.repo_root).resolve())
        and repeat.get("asset_hash") == shot.asset.sha256
        and proof.get("source_fit") == "nearest"
    )
