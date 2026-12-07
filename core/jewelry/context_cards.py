from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
import unicodedata
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import numpy as np
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field

from .media import probe_media
from .project import LOCAL_ZONE
from .source_catalog import SourceCatalog
from .source_catalog_sync import durable_json

VIDEO_EXTENSIONS = {".mov", ".mp4", ".mkv", ".m4v", ".avi", ".webm"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
_CREATION_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


def _now_iso() -> str:
    return datetime.now(LOCAL_ZONE).isoformat(timespec="seconds")


def fold_vietnamese(value: str) -> str:
    """Fold Vietnamese accents and lowercase for fast offline text matching."""
    text = unicodedata.normalize("NFKD", str(value or "").casefold())
    cleaned = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(cleaned.replace("đ", "d").split())


class BestWindow(BaseModel):
    model_config = ConfigDict(extra="ignore")

    start_us: int = Field(ge=0)
    end_us: int = Field(ge=0)
    score: float = Field(default=0.8, ge=0.0, le=1.0)
    stable: bool = True
    note: str = ""


class QualityMetrics(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sharpness: float = 0.0
    brightness: float = 0.5
    stability: float = 1.0
    passed: bool = True
    reject_reason: str = ""


class ContextCard(BaseModel):
    model_config = ConfigDict(extra="ignore")

    schema_version: Literal[1] = 1
    sha256: str
    original_file_name: str
    source_folder_hint: str = ""
    shoot_date: str = ""
    media_type: Literal["video", "image"] = "video"
    size_bytes: int = 0
    duration_us: int = 0
    width: int = 0
    height: int = 0
    rotation: int = 0
    orientation: Literal["portrait", "landscape", "square"] = "portrait"
    fps: float = 30.0
    sku_id: str = ""
    subject: str = ""
    color: str = ""
    material: str = ""
    reference_match_score: float = 0.0
    relevance: Literal["matched", "illustrative", "rejected", "unreviewed"] = (
        "unreviewed"
    )
    reject_reason: str = ""
    scene_summary: str = ""
    tags: list[str] = Field(default_factory=list)
    best_windows: list[BestWindow] = Field(default_factory=list)
    quality: QualityMetrics = Field(default_factory=QualityMetrics)
    contact_sheet_rel: str = ""
    analyzer_provider: str = "heuristic"
    histogram: list[float] = Field(default_factory=list)
    updated_at: str = Field(default_factory=_now_iso)


def stream_sha256(
    path: Path, chunk_size: int = 4 * 1024 * 1024
) -> tuple[str, int]:
    """Compute SHA-256 and exact byte count in a single sequential read pass."""
    digest = hashlib.sha256()
    total_bytes = 0
    with path.open("rb") as stream:
        while True:
            block = stream.read(chunk_size)
            if not block:
                break
            digest.update(block)
            total_bytes += len(block)
    return digest.hexdigest(), total_bytes


def _rgb_histogram_24(img: Image.Image) -> list[float]:
    small = img.convert("RGB").resize((64, 64), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.float32)
    hist_parts: list[np.ndarray] = []
    for ch in range(3):
        counts, _ = np.histogram(arr[:, :, ch], bins=8, range=(0.0, 256.0))
        hist_parts.append(counts.astype(np.float32))
    vec = np.concatenate(hist_parts)
    norm = float(np.linalg.norm(vec))
    if norm <= 1e-9:
        return [0.0] * 24
    return [round(float(x / norm), 5) for x in vec]


def cosine_similarity(h1: list[float], h2: list[float]) -> float:
    if not h1 or not h2 or len(h1) != len(h2):
        return 0.0
    a = np.asarray(h1, dtype=np.float32)
    b = np.asarray(h2, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom <= 1e-9:
        return 0.0
    val = float(np.dot(a, b) / denom)
    return max(0.0, min(1.0, val))


def _frame_sharpness_and_brightness(img: Image.Image) -> tuple[float, float, np.ndarray]:
    gray = np.asarray(
        img.convert("L").resize((160, 160), Image.Resampling.BILINEAR),
        dtype=np.float32,
    )
    brightness = float(np.mean(gray) / 255.0)
    lap = (
        -4.0 * gray[1:-1, 1:-1]
        + gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
    )
    sharpness = float(np.mean(np.abs(lap)))
    return sharpness, brightness, gray


def _extract_video_frame_jpeg(
    source: Path, timestamp_sec: float, target: Path, *, max_dim: int = 320
) -> bool:
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-ss",
                f"{max(0.0, timestamp_sec):.3f}",
                "-i",
                str(source),
                "-an",
                "-sn",
                "-frames:v",
                "1",
                "-vf",
                f"scale='if(gte(iw,ih),min({max_dim},iw),-2)':'if(gte(iw,ih),-2,min({max_dim},ih))'",
                "-q:v",
                "4",
                "-threads",
                "1",
                "-y",
                str(target),
            ],
            check=True,
            capture_output=True,
            timeout=25,
            creationflags=_CREATION_FLAGS,
        )
        return target.is_file() and target.stat().st_size > 0
    except (OSError, subprocess.SubprocessError):
        return False


def compute_reference_histogram(ref_path: Path) -> list[float]:
    suffix = ref_path.suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        with Image.open(ref_path) as raw:
            oriented = ImageOps.exif_transpose(raw)
            return _rgb_histogram_24(oriented)
    if suffix in VIDEO_EXTENSIONS:
        with tempfile.TemporaryDirectory(prefix="sunny_ref_") as tmp_dir:
            frame_path = Path(tmp_dir) / "mid.jpg"
            dur_s = 1.0
            try:
                media = probe_media(ref_path)
                dur_s = max(0.2, (media.duration_us / 1_000_000.0) * 0.45)
            except Exception:
                dur_s = 0.5
            if _extract_video_frame_jpeg(ref_path, dur_s, frame_path) or _extract_video_frame_jpeg(
                ref_path, 0.0, frame_path
            ):
                with Image.open(frame_path) as img:
                    return _rgb_histogram_24(img)
    return []


def generate_contact_sheet_and_quality(
    media_path: Path,
    sha256_hex: str,
    sheets_dir: Path,
    *,
    media_type: Literal["video", "image"],
    duration_us: int,
) -> tuple[Path, QualityMetrics, list[BestWindow], list[float]]:
    """Generate a compact 3x2 JPEG contact sheet (~25-45 KB), quality metrics, and best windows."""
    sheets_dir.mkdir(parents=True, exist_ok=True)
    sheet_path = sheets_dir / f"{sha256_hex}.jpg"

    if media_type == "image":
        with Image.open(media_path) as raw:
            oriented = ImageOps.exif_transpose(raw).convert("RGB")
            sharpness, brightness, _ = _frame_sharpness_and_brightness(oriented)
            hist = _rgb_histogram_24(oriented)
            thumb = ImageOps.fit(
                oriented, (480, 480), method=Image.Resampling.LANCZOS
            )
            thumb.save(sheet_path, format="JPEG", quality=78, optimize=True)
        reason = ""
        passed = True
        if sharpness < 3.0:
            passed = False
            reason = "Ảnh quá mờ (sharpness thấp)"
        elif brightness < 0.05:
            passed = False
            reason = "Ảnh quá tối"
        elif brightness > 0.97:
            passed = False
            reason = "Ảnh bị cháy sáng"
        quality = QualityMetrics(
            sharpness=round(sharpness, 2),
            brightness=round(brightness, 3),
            stability=1.0,
            passed=passed,
            reject_reason=reason,
        )
        return (
            sheet_path,
            quality,
            [
                BestWindow(
                    start_us=0,
                    end_us=3_500_000,
                    score=0.88 if passed else 0.2,
                    stable=True,
                    note="Ảnh tĩnh + Ken Burns",
                )
            ],
            hist,
        )

    dur_s = max(0.2, float(duration_us) / 1_000_000.0)
    fractions = (0.10, 0.26, 0.42, 0.58, 0.74, 0.90)
    sample_times_us = [int(min(dur_s * 0.96, dur_s * f) * 1_000_000) for f in fractions]

    frames: list[Image.Image] = []
    sharp_scores: list[float] = []
    bright_scores: list[float] = []
    gray_arrays: list[np.ndarray] = []

    with tempfile.TemporaryDirectory(prefix="sunny_sheet_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        for idx, t_us in enumerate(sample_times_us):
            frame_file = tmp_root / f"f_{idx}.jpg"
            ok = _extract_video_frame_jpeg(media_path, t_us / 1_000_000.0, frame_file)
            if not ok and idx == 0:
                ok = _extract_video_frame_jpeg(media_path, 0.0, frame_file)
            if ok:
                with Image.open(frame_file) as f_img:
                    rgb = f_img.convert("RGB")
                    frames.append(rgb.copy())
                    sh, br, gr = _frame_sharpness_and_brightness(rgb)
                    sharp_scores.append(sh)
                    bright_scores.append(br)
                    gray_arrays.append(gr)

    if not frames:
        raise ValueError(f"Không tách được khung hình từ video: {media_path.name}")

    while len(frames) < 6:
        frames.append(frames[-1].copy())
        sharp_scores.append(sharp_scores[-1])
        bright_scores.append(bright_scores[-1])
        gray_arrays.append(gray_arrays[-1])

    tile_w, tile_h = 240, 240
    canvas = Image.new("RGB", (tile_w * 3, tile_h * 2), (16, 20, 26))
    for idx, frame in enumerate(frames[:6]):
        fitted = ImageOps.fit(frame, (tile_w, tile_h), method=Image.Resampling.BILINEAR)
        col = idx % 3
        row = idx // 3
        canvas.paste(fitted, (col * tile_w, row * tile_h))
    canvas.save(sheet_path, format="JPEG", quality=75, optimize=True)

    mean_sharpness = float(np.mean(sharp_scores))
    mean_brightness = float(np.mean(bright_scores))

    diffs: list[float] = []
    for i in range(len(gray_arrays) - 1):
        diff = float(np.mean(np.abs(gray_arrays[i + 1] - gray_arrays[i])) / 255.0)
        diffs.append(diff)
    if len(diffs) >= 2:
        stability = max(0.0, min(1.0, 1.0 - float(np.std(diffs)) * 2.5 - float(np.mean(diffs)) * 0.4))
    else:
        stability = 0.85

    hist = _rgb_histogram_24(frames[min(2, len(frames) - 1)])

    passed = True
    reject_reason = ""
    if duration_us < 1_000_000:
        passed = False
        reject_reason = "Clip quá ngắn (< 1.0s)"
    elif mean_sharpness < 4.5:
        passed = False
        reject_reason = f"Video bị mờ nặng (độ nét {mean_sharpness:.1f})"
    elif mean_brightness < 0.06:
        passed = False
        reject_reason = "Video quá tối"
    elif mean_brightness > 0.96:
        passed = False
        reject_reason = "Video bị cháy sáng"

    quality = QualityMetrics(
        sharpness=round(mean_sharpness, 2),
        brightness=round(mean_brightness, 3),
        stability=round(stability, 3),
        passed=passed,
        reject_reason=reject_reason,
    )

    windows: list[BestWindow] = []
    if duration_us <= 4_500_000:
        windows.append(
            BestWindow(
                start_us=0,
                end_us=duration_us,
                score=round(min(1.0, (mean_sharpness / 25.0) * 0.6 + stability * 0.4), 3),
                stable=stability >= 0.55,
                note="Toàn bộ clip ngắn",
            )
        )
    else:
        safe_start = int(duration_us * 0.12)
        safe_end = int(duration_us * 0.88)
        target_win = min(4_200_000, max(3_000_000, (safe_end - safe_start) // 2))
        scored_candidates: list[tuple[float, int, int]] = []
        for idx, t_us in enumerate(sample_times_us):
            if idx in (0, 5) and (safe_end - safe_start) >= target_win:
                continue
            w_start = max(safe_start if (safe_end - safe_start) >= target_win else 0, t_us - target_win // 2)
            w_end = w_start + target_win
            if w_end > duration_us:
                w_end = duration_us
                w_start = max(0, w_end - target_win)
            norm_sharp = min(1.0, sharp_scores[idx] / 25.0)
            score = round(0.65 * norm_sharp + 0.35 * stability, 3)
            scored_candidates.append((score, w_start, w_end))
        scored_candidates.sort(key=lambda item: item[0], reverse=True)
        for score, w_start, w_end in scored_candidates:
            if any(abs(w_start - existing.start_us) < 2_200_000 for existing in windows):
                continue
            windows.append(
                BestWindow(
                    start_us=w_start,
                    end_us=w_end,
                    score=score,
                    stable=stability >= 0.55,
                    note="Đoạn giữa nét & ổn định nhất",
                )
            )
            if len(windows) >= 2:
                break
        if not windows:
            fallback_start = max(0, (duration_us - target_win) // 2)
            windows.append(
                BestWindow(
                    start_us=fallback_start,
                    end_us=min(duration_us, fallback_start + target_win),
                    score=0.75,
                    stable=True,
                    note="Đoạn trung tâm",
                )
            )

    return sheet_path, quality, windows, hist


class ContextCardStore:
    """Local SQLite WAL store for Context Cards + Contact Sheets, with Phương án A NAS mirror."""

    def __init__(self, store_root: Path):
        self.root = (store_root / "context_cards").resolve()
        self.sheets_dir = self.root / "sheets"
        self.db_path = self.root / "cards.sqlite3"
        self.root.mkdir(parents=True, exist_ok=True)
        self.sheets_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        with closing(sqlite3.connect(self.db_path, timeout=20)) as conn, conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS context_cards (
                    sha256 TEXT PRIMARY KEY,
                    updated_at TEXT NOT NULL,
                    data TEXT NOT NULL
                )
                """
            )

    def get(self, sha256_hex: str) -> ContextCard | None:
        if not _SHA256_RE.fullmatch(sha256_hex):
            return None
        with self._lock, closing(sqlite3.connect(self.db_path, timeout=15)) as conn:
            row = conn.execute(
                "SELECT data FROM context_cards WHERE sha256=?", (sha256_hex,)
            ).fetchone()
        return ContextCard.model_validate_json(row[0]) if row else None

    def get_many(self, shas: list[str]) -> dict[str, ContextCard]:
        clean = [s for s in shas if _SHA256_RE.fullmatch(s)]
        if not clean:
            return {}
        out: dict[str, ContextCard] = {}
        with self._lock, closing(sqlite3.connect(self.db_path, timeout=15)) as conn:
            for idx in range(0, len(clean), 200):
                batch = clean[idx : idx + 200]
                placeholders = ",".join("?" for _ in batch)
                rows = conn.execute(
                    f"SELECT sha256, data FROM context_cards WHERE sha256 IN ({placeholders})",
                    batch,
                ).fetchall()
                for sha, raw in rows:
                    try:
                        out[sha] = ContextCard.model_validate_json(raw)
                    except Exception:
                        continue
        return out

    def upsert(self, card: ContextCard) -> ContextCard:
        stamped = card.model_copy(update={"updated_at": _now_iso()})
        with self._lock, closing(sqlite3.connect(self.db_path, timeout=20)) as conn, conn:
            conn.execute(
                """
                INSERT INTO context_cards (sha256, updated_at, data)
                VALUES (?, ?, ?)
                ON CONFLICT(sha256) DO UPDATE SET
                    updated_at = excluded.updated_at,
                    data = excluded.data
                """,
                (stamped.sha256, stamped.updated_at, stamped.model_dump_json()),
            )
        return stamped

    def upsert_many(self, cards: list[ContextCard]) -> list[ContextCard]:
        if not cards:
            return []
        now_str = _now_iso()
        stamped_list = [c.model_copy(update={"updated_at": now_str}) for c in cards]
        with self._lock, closing(sqlite3.connect(self.db_path, timeout=20)) as conn, conn:
            conn.executemany(
                """
                INSERT INTO context_cards (sha256, updated_at, data)
                VALUES (?, ?, ?)
                ON CONFLICT(sha256) DO UPDATE SET
                    updated_at = excluded.updated_at,
                    data = excluded.data
                """,
                [(c.sha256, c.updated_at, c.model_dump_json()) for c in stamped_list],
            )
        return stamped_list

    def search(
        self,
        query: str = "",
        *,
        sku_id: str = "",
        relevance: str = "",
        limit: int = 100,
    ) -> list[ContextCard]:
        q_fold = fold_vietnamese(query)
        q_tokens = [tok for tok in q_fold.split() if tok]
        sku_low = sku_id.strip().casefold()
        rel_low = relevance.strip().casefold()

        with self._lock, closing(sqlite3.connect(self.db_path, timeout=15)) as conn:
            rows = conn.execute(
                "SELECT data FROM context_cards ORDER BY updated_at DESC LIMIT 2000"
            ).fetchall()

        matches: list[ContextCard] = []
        for (raw,) in rows:
            try:
                card = ContextCard.model_validate_json(raw)
            except Exception:
                continue
            if sku_low and card.sku_id.casefold() != sku_low:
                continue
            if rel_low and card.relevance.casefold() != rel_low:
                continue
            if q_tokens:
                haystack = fold_vietnamese(
                    " ".join(
                        [
                            card.original_file_name,
                            card.source_folder_hint,
                            card.sku_id,
                            card.subject,
                            card.color,
                            card.material,
                            card.scene_summary,
                            " ".join(card.tags),
                        ]
                    )
                )
                if not all(tok in haystack for tok in q_tokens):
                    continue
            matches.append(card)
            if len(matches) >= limit:
                break
        return matches

    def sheet_path(self, sha256_hex: str) -> Path | None:
        if not _SHA256_RE.fullmatch(sha256_hex):
            return None
        candidate = self.sheets_dir / f"{sha256_hex}.jpg"
        return candidate if candidate.is_file() else None

    def mirror_to_nas(
        self, project_root: Path, cards: list[ContextCard]
    ) -> dict[str, Any]:
        """Atomically mirror Context Cards + missing contact sheets to NAS 02_DANH_MỤC/SOURCE_CATALOG."""
        catalog_dir = project_root / "02_DANH_MỤC" / "SOURCE_CATALOG"
        sheets_nas_dir = catalog_dir / "contact_sheets"
        cards_json_path = catalog_dir / "context_cards.json"

        try:
            catalog_dir.mkdir(parents=True, exist_ok=True)
            sheets_nas_dir.mkdir(parents=True, exist_ok=True)

            existing_cards: dict[str, dict] = {}
            if cards_json_path.is_file():
                try:
                    loaded = json.loads(cards_json_path.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict) and isinstance(loaded.get("cards"), dict):
                        existing_cards = dict(loaded["cards"])
                except (OSError, ValueError):
                    existing_cards = {}

            copied_sheets = 0
            for card in cards:
                c_dump = card.model_dump()
                local_sheet = self.sheets_dir / f"{card.sha256}.jpg"
                nas_sheet = sheets_nas_dir / f"{card.sha256}.jpg"
                if local_sheet.is_file() and not nas_sheet.is_file():
                    tmp_sheet = sheets_nas_dir / f".{card.sha256}.{uuid4().hex}.tmp"
                    try:
                        shutil.copyfile(local_sheet, tmp_sheet)
                        tmp_sheet.replace(nas_sheet)
                        copied_sheets += 1
                    finally:
                        tmp_sheet.unlink(missing_ok=True)
                if nas_sheet.is_file():
                    c_dump["contact_sheet_rel"] = f"contact_sheets/{card.sha256}.jpg"
                existing_cards[card.sha256] = c_dump

            durable_json(
                cards_json_path,
                {
                    "schema_version": 1,
                    "updated_at": _now_iso(),
                    "count": len(existing_cards),
                    "cards": existing_cards,
                },
            )
            return {
                "ok": True,
                "path": str(cards_json_path),
                "total_cards": len(existing_cards),
                "copied_sheets": copied_sheets,
            }
        except (OSError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}


def _single_pass_copy_with_sha256(
    src: Path, tmp_dst: Path, expected_sha256: str, expected_size: int
) -> tuple[int, str]:
    """Read local source once, verify SHA-256 on stream, write 4MB chunks directly to NAS temp file."""
    digest = hashlib.sha256()
    written = 0
    chunk_size = 4 * 1024 * 1024
    with src.open("rb") as reader, tmp_dst.open("wb") as writer:
        while True:
            buf = reader.read(chunk_size)
            if not buf:
                break
            digest.update(buf)
            writer.write(buf)
            written += len(buf)
        writer.flush()
        os.fsync(writer.fileno())
    actual_sha = digest.hexdigest()
    if actual_sha != expected_sha256 or (expected_size > 0 and written != expected_size):
        raise ValueError(
            f"Xác minh luồng ghi không khớp cho {src.name} ({written}/{expected_size} bytes)"
        )
    return written, actual_sha


class SinglePassNasSyncer:
    """Async background syncer: deduplicates & copies approved clean clips in 1 pass to NAS (Phương án A)."""

    def __init__(self, card_store: ContextCardStore):
        self.card_store = card_store
        self._lock = threading.RLock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def enqueue(
        self,
        project,
        items: list[dict[str, Any]],
        cards: list[ContextCard],
    ) -> str:
        job_id = uuid4().hex[:16]
        job = {
            "id": job_id,
            "status": "queued",
            "phase": f"Đang xếp hàng đồng bộ {len(items)} tệp sạch lên NAS…",
            "total": len(items),
            "copied": 0,
            "reused": 0,
            "failed": 0,
            "bytes_copied": 0,
            "bytes_saved_dedup": 0,
            "current_file": "",
            "errors": [],
            "started_at": _now_iso(),
            "finished_at": "",
            "nas_metadata_backup": "pending",
            "catalog_registered": 0,
            "catalog_warning": "",
        }
        with self._lock:
            self._jobs[job_id] = job
        thread = threading.Thread(
            target=self._run_job,
            args=(job_id, project, list(items), list(cards)),
            daemon=True,
        )
        thread.start()
        return job_id

    def status(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._jobs.get(job_id)
            return dict(row) if row else None

    def _update(self, job_id: str, **fields: Any) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].update(fields)

    def _run_job(
        self,
        job_id: str,
        project,
        items: list[dict[str, Any]],
        cards: list[ContextCard],
    ) -> None:
        self._update(job_id, status="syncing")
        cards_by_sha = {c.sha256: c for c in cards}
        valid_skus = set()
        try:
            valid_skus = {s["sku_id"] for s in project.skus()}
        except Exception:
            valid_skus = set()

        catalog_pending: list[tuple[dict[str, Any], ContextCard | None]] = []

        for idx, item in enumerate(items, 1):
            sha = str(item.get("sha256") or "")
            src_path = Path(str(item.get("path") or ""))
            ext = src_path.suffix.lower() or ".mp4"
            size_bytes = int(item.get("size_bytes") or 0)
            self._update(
                job_id,
                current_file=src_path.name,
                phase=f"Đang đồng bộ NAS {idx}/{len(items)}: {src_path.name}",
            )
            if not _SHA256_RE.fullmatch(sha) or not src_path.is_file():
                with self._lock:
                    j = self._jobs[job_id]
                    j["failed"] += 1
                    j["errors"].append(f"Thiếu tệp nguồn: {src_path.name}")
                continue

            try:
                folder = project.within("01_NGUỒN", "BROLL", "_ASSETS", sha[:2])
                folder.mkdir(parents=True, exist_ok=True)
                target = folder / f"{sha}{ext}"
                if target.is_file() and (size_bytes <= 0 or target.stat().st_size == size_bytes):
                    with self._lock:
                        j = self._jobs[job_id]
                        j["reused"] += 1
                        j["bytes_saved_dedup"] += target.stat().st_size
                else:
                    temp = folder / f"{sha}.{job_id}.incoming"
                    try:
                        written, _ = _single_pass_copy_with_sha256(
                            src_path, temp, sha, size_bytes
                        )
                        temp.replace(target)
                        with self._lock:
                            j = self._jobs[job_id]
                            j["copied"] += 1
                            j["bytes_copied"] += written
                    finally:
                        temp.unlink(missing_ok=True)

                # Queue video assets for batched SourceCatalog registration after file sync
                if ext in VIDEO_EXTENSIONS:
                    card = cards_by_sha.get(sha)
                    asset_doc = {
                        "sha256": sha,
                        "path": str(target),
                        "file_name": item.get("file_name") or src_path.name,
                        "relative_path": str(target.relative_to(project.broll)),
                        "asset_id": "BR_" + sha[:16],
                        "shoot_date": (card.shoot_date if card else "")
                        or datetime.now(LOCAL_ZONE).strftime("%Y-%m-%d"),
                        "uploaded_at": _now_iso(),
                        "width": card.width if card else int(item.get("width") or 0),
                        "height": card.height if card else int(item.get("height") or 0),
                        "rotation": card.rotation if card else int(item.get("rotation") or 0),
                        "duration_us": card.duration_us
                        if card
                        else int(item.get("duration_us") or 0),
                        "identity_state": "conflict",
                        "file_stamp": [
                            size_bytes or target.stat().st_size,
                            target.stat().st_mtime_ns,
                        ],
                    }
                    catalog_pending.append((asset_doc, card))
            except Exception as exc:
                with self._lock:
                    j = self._jobs[job_id]
                    j["failed"] += 1
                    j["errors"].append(f"{src_path.name}: {exc}")

        mirror_res = self.card_store.mirror_to_nas(project.root, cards)
        catalog_registered = 0
        catalog_warning = ""
        shared_exists = (project.catalog / "SOURCE_CATALOG" / "catalog_shared.json").is_file()
        can_bootstrap = os.environ.get("SUNNY_STUDIO_MODE") in {"content-host", "both"}
        if catalog_pending and (shared_exists or can_bootstrap):
            try:
                catalog = SourceCatalog(project, self.card_store.root.parent)
                try:
                    catalog.initialize()
                except Exception:
                    pass
                with catalog.transaction() as c:
                    for asset_doc, card in catalog_pending:
                        catalog.add_asset(asset_doc, c)
                        if (
                            card
                            and card.sku_id
                            and card.sku_id in valid_skus
                            and card.duration_us > 0
                        ):
                            existing_id = catalog.record("identities", asset_doc["sha256"], c)
                            expected_rev = int((existing_id or {}).get("revision", 0))
                            try:
                                catalog.save_metadata(
                                    asset_doc["sha256"],
                                    expected_rev,
                                    {
                                        "sku_id": card.sku_id,
                                        "variant_ids": [],
                                        "attributes": {},
                                        "actions": list(card.tags[:8]),
                                        "segments": [],
                                        "note": card.scene_summary[:300],
                                    },
                                    card.duration_us,
                                    c,
                                )
                            except Exception:
                                pass
                catalog.mirror()
                catalog_registered = len(catalog_pending)
            except Exception as cat_exc:
                catalog_warning = str(cat_exc)
        elif catalog_pending:
            catalog_warning = (
                "Kho NAS chưa khởi tạo catalog_shared.json bởi Content host; "
                "tệp sạch và Context Cards đã được đồng bộ đầy đủ."
            )

        with self._lock:
            j = self._jobs[job_id]
            j["nas_metadata_backup"] = "ready" if mirror_res.get("ok") else "error"
            j["catalog_registered"] = catalog_registered
            j["catalog_warning"] = catalog_warning
            if j["failed"] == 0:
                j["status"] = "done"
                j["phase"] = (
                    f"✓ Đã đồng bộ NAS: {j['copied']} mới, {j['reused']} tái dùng "
                    f"(tiết kiệm {round(j['bytes_saved_dedup'] / (1024 * 1024), 1)} MB)"
                )
            elif j["copied"] + j["reused"] > 0:
                j["status"] = "partial"
                j["phase"] = (
                    f"⚠ Hoàn tất một phần: {j['copied'] + j['reused']}/{j['total']} tệp ({j['failed']} lỗi)"
                )
            else:
                j["status"] = "failed"
                j["phase"] = "⚠ Không ghi được tệp lên NAS (bản dựng trên PC vẫn dùng bình thường)"
            j["current_file"] = ""
            j["finished_at"] = _now_iso()

