from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import threading
import time as time_mod
import unicodedata
from contextlib import contextmanager, nullcontext
from datetime import date, datetime, time, timedelta, timezone
from functools import wraps
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .media import file_hash, input_path, probe_media

DEFAULT_PROJECT_ROOT = r"\\MYCLOUDPR4100\editor\Project T"
VOICE_TYPES = {
    ".wav",
    ".mp3",
    ".m4a",
    ".aac",
    ".flac",
    ".ogg",
    ".mp4",
    ".mov",
    ".mkv",
    ".webm",
}
VIDEO_TYPES = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
LOCAL_ZONE = timezone(timedelta(hours=7))
_TAXONOMY_LOCK = threading.RLock()
_TAXONOMY_WRITES = threading.local()
_SMB_CACHE_TTL_SEC = 4.0
_SMB_CACHE_LOCK = threading.RLock()
_SMB_DIR_CACHE: dict[tuple[str, ...], tuple[float, Any]] = {}
_CACHE_MISS = object()


def _norm_project_key(project_root: str | Path) -> str:
    return os.path.normcase(os.path.normpath(str(Path(project_root).resolve())))


def _smb_cache_get(key: tuple[str, ...], *, ttl: float = _SMB_CACHE_TTL_SEC) -> Any:
    now = time_mod.monotonic()
    with _SMB_CACHE_LOCK:
        entry = _SMB_DIR_CACHE.get(key)
        if entry is not None and (now - entry[0]) < ttl:
            return copy.deepcopy(entry[1])
        if entry is not None:
            _SMB_DIR_CACHE.pop(key, None)
    return _CACHE_MISS


def _smb_cache_set(key: tuple[str, ...], value: Any) -> Any:
    with _SMB_CACHE_LOCK:
        if len(_SMB_DIR_CACHE) >= 512:
            now = time_mod.monotonic()
            expired = [
                k
                for k, (ts, _) in _SMB_DIR_CACHE.items()
                if (now - ts) >= _SMB_CACHE_TTL_SEC
            ]
            for k in expired:
                _SMB_DIR_CACHE.pop(k, None)
            if len(_SMB_DIR_CACHE) >= 512:
                _SMB_DIR_CACHE.clear()
        _SMB_DIR_CACHE[key] = (time_mod.monotonic(), copy.deepcopy(value))
    return copy.deepcopy(value)


def invalidate_project_smb_cache(
    project_root: str | Path | None = None, *, scopes: set[str] | None = None
) -> None:
    root_key = _norm_project_key(project_root) if project_root is not None else None
    with _SMB_CACHE_LOCK:
        if root_key is None and scopes is None:
            _SMB_DIR_CACHE.clear()
            return
        to_delete = [
            key
            for key in _SMB_DIR_CACHE
            if (root_key is None or key[0] == root_key)
            and (scopes is None or (len(key) > 1 and key[1] in scopes))
        ]
        for key in to_delete:
            _SMB_DIR_CACHE.pop(key, None)


def _taxonomy_update(method):
    @wraps(method)
    def update(self, *args, **kwargs):
        with _TAXONOMY_LOCK:
            held = getattr(_TAXONOMY_WRITES, "roots", set())
            root = str(self.root)
            if root in held:
                return method(self, *args, **kwargs)
            lock = self.within("02_DANH_MỤC", ".taxonomy.lock")
            lock.parent.mkdir(parents=True, exist_ok=True)
            try:
                lock.touch(exist_ok=False)
            except FileExistsError:
                raise ValueError("Danh mục đang được cập nhật; thử lại sau.") from None
            _TAXONOMY_WRITES.roots = held | {root}
            try:
                return method(self, *args, **kwargs)
            finally:
                _TAXONOMY_WRITES.roots = held
                lock.unlink()

    return update

DEFAULT_TAXONOMY_OPTIONS = {
    "colors": [
        "Hồng",
        "Trắng",
        "Xanh Ngọc",
        "Vàng",
        "Tím",
        "Đỏ Huyết",
        "Đen",
    ],
    "variants": [
        "VIP",
        "Tiêu chuẩn",
        "Bản Đặc Biệt",
        "Bọc Vàng 18K",
        "Bạc S925",
    ],
    "others": [
        "Không nứt",
        "Bị nứt",
        "Vân mây tự nhiên",
        "Trong suốt",
        "Ánh kim",
        "Có hộp nhung",
    ],
}


class ProjectModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ContentSubmission(ProjectModel):
    production_date: date
    script: str = Field(default="", max_length=100000)
    submitted_by: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=200)
    allow_empty_script: bool = Field(default=False)

    @model_validator(mode="after")
    def validate_script_requirement(self):
        if not self.allow_empty_script and not self.script.strip():
            raise ValueError("Cần nhập nội dung kịch bản")
        return self


_EXPLICIT_TITLE_LINE_RE = re.compile(
    r"^(?:[#*\-•\s]*|\d+[.)]\s*)?(?:tiêu\s*đề|tieu\s*de|chủ\s*đề|chu\s*de|tên\s*bài|ten\s*bai|title|topic)\s*[:：\-–]\s*(.+)$",
    re.IGNORECASE | re.UNICODE,
)
_SCRIPT_PREFIX_STRIP_RE = re.compile(
    r"^(?:[#*\-•\s]+|\d+[.)]\s*|(?:hook|mở\s*đầu|mo\s*dau|lời\s*thoại|loi\s*thoai|kịch\s*bản|kich\s*ban|script|voice|vo|cảnh\s*\d+|canh\s*\d+)\s*[:：\-–]\s*)+",
    re.IGNORECASE | re.UNICODE,
)


def derive_smart_title(text: str, *, fallback: str = "", max_len: int = 64) -> str:
    """Derive a crisp title from a script (explicit heading or first line) or transcribed audio."""
    lines = [ln.strip() for ln in str(text or "").splitlines() if ln.strip()]
    chosen = ""
    for line in lines[:3]:
        m = _EXPLICIT_TITLE_LINE_RE.match(line)
        if m and m.group(1).strip():
            chosen = m.group(1).strip()
            break
    if not chosen and lines:
        for line in lines:
            cleaned = _SCRIPT_PREFIX_STRIP_RE.sub("", line).strip()
            if cleaned:
                chosen = cleaned
                break
        if not chosen:
            chosen = lines[0]
    if chosen:
        clauses = [c.strip() for c in re.split(r"[.!?\n]+", chosen) if c.strip()]
        if clauses:
            first_clause = clauses[0]
            if len(first_clause) >= 4:
                chosen = first_clause
        chosen = " ".join(chosen.split()).strip(" .,:;!?-–—\"'")
    if not chosen:
        return str(fallback or "").strip()[:max_len]
    if len(chosen) <= max_len:
        return chosen
    cut = chosen[:max_len].rsplit(" ", 1)[0].strip(" .,:;!?-–—")
    if len(cut) < max(8, max_len // 3):
        cut = chosen[: max_len - 1].strip()
    return f"{cut}…"


class ContentBatchItem(ProjectModel):
    audio_path: str = Field(default="", max_length=1000)
    script: str = Field(default="", max_length=100000)
    submitted_by: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=200)
    content_id: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_batch_item(self):
        has_aud = bool(self.audio_path.strip())
        has_scr = bool(self.script.strip())
        has_cid = bool(self.content_id.strip())
        if not has_scr and not has_aud and not has_cid:
            raise ValueError("Cần nhập nội dung kịch bản hoặc chọn file Audio để gửi lên NAS")
        return self


class ContentVersionConflict(ValueError):
    pass


class BrollFileOverride(ProjectModel):
    sku_id: str = Field(default="", max_length=64)
    attributes: dict[str, str] = Field(default_factory=dict, max_length=20)
    description: str = Field(default="", max_length=2000)

    @field_validator("attributes")
    @classmethod
    def clean_override_attributes(cls, value: dict[str, str]) -> dict[str, str]:
        if not value:
            return {}
        return BrollSubmission.clean_attributes(value)


class BrollSubmission(ProjectModel):
    shoot_date: date
    shoot_time: time | None = None
    sku_id: str = Field(min_length=1, max_length=64)
    attributes: dict[str, str] = Field(default_factory=dict, max_length=20)
    attribute_labels: dict[str, str] = Field(default_factory=dict, max_length=20)
    description: str = Field(default="", max_length=2000)
    tab_note: str = Field(default="", max_length=4000)
    upload_mode: Literal["cluster", "individual"] = "cluster"
    per_file_metadata: dict[str, BrollFileOverride] = Field(default_factory=dict)
    owner_reference: str = Field(min_length=1, max_length=1000)
    metadata_confirmed: bool = False

    @staticmethod
    def _normalize_attr_key(raw_key: str) -> str:
        slug_key = str(raw_key).strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", slug_key):
            slug_key = re.sub(r"[^a-z0-9]+", "_", normalized(raw_key)).strip("_")
            if slug_key and slug_key[0].isdigit():
                slug_key = f"attr_{slug_key}"
            slug_key = slug_key[:40]
        return slug_key

    @field_validator("attributes")
    @classmethod
    def clean_attributes(cls, value: dict[str, str]) -> dict[str, str]:
        result = {}
        for key, item in value.items():
            raw_key, item = str(key).strip(), str(item).strip()
            if not item:
                continue
            slug_key = cls._normalize_attr_key(raw_key)
            if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", slug_key) or len(item) > 120:
                raise ValueError(
                    "Thuộc tính cần key ngắn (color/quality/condition) và giá trị rõ ràng"
                )
            result[slug_key] = item
        return dict(sorted(result.items()))

    @field_validator("attribute_labels")
    @classmethod
    def clean_attribute_labels(cls, value: dict[str, str]) -> dict[str, str]:
        if not value:
            return {}
        result = {}
        for key, lbl in value.items():
            raw_key, clean_lbl = str(key).strip(), str(lbl).strip()
            if not raw_key or not clean_lbl:
                continue
            slug_key = cls._normalize_attr_key(raw_key)
            if re.fullmatch(r"[a-z][a-z0-9_]{0,39}", slug_key):
                result[slug_key] = clean_lbl[:120]
        return dict(sorted(result.items()))

    @field_validator("owner_reference")
    @classmethod
    def confirmed_reference(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Cần người quay/chủ sản phẩm xác nhận nhãn nguồn")
        return value.strip()


class DailyBrollShotNeed(ProjectModel):
    beat_index: int = Field(default=1, ge=1)
    sentence_index: int = Field(default=1, ge=1)
    time_range: str = Field(default="00:00 - 00:04", max_length=60)
    estimated_seconds: float = Field(default=4.0, ge=0.5, le=30.0)
    script_clause: str = Field(default="", max_length=1000)
    shot_title: str = Field(min_length=1, max_length=300)
    shot_description: str = Field(min_length=1, max_length=2000)
    priority: Literal["high", "medium", "optional"] = "high"


class TikTokPolicyViolation(ProjectModel):
    violation_id: str = Field(default="", max_length=80)
    category_key: str = Field(default="general_policy", max_length=80)
    category_label: str = Field(min_length=1, max_length=200)
    severity: Literal["critical", "warning", "notice"] = "warning"
    severity_label: str = Field(default="🟠 Cảnh báo bóp tương tác", max_length=120)
    matched_phrase: str = Field(min_length=1, max_length=300)
    sentence_index: int = Field(default=1, ge=1)
    time_range: str = Field(default="00:00 - 00:05", max_length=60)
    sentence_excerpt: str = Field(default="", max_length=1200)
    policy_reason: str = Field(min_length=1, max_length=1500)
    safe_rewrite: str = Field(min_length=1, max_length=1500)


class DailyScriptScanItem(ProjectModel):
    content_id: str = Field(min_length=1, max_length=80)
    audio_name: str = Field(min_length=1, max_length=260)
    has_audio: bool = True
    title: str = Field(default="", max_length=260)
    script_text: str = Field(default="", max_length=100000)
    product_name: str = Field(min_length=1, max_length=200)
    sku_id: str = Field(default="", max_length=64)
    color: str = Field(default="", max_length=120)
    variant: str = Field(default="", max_length=120)
    other_attributes: str = Field(default="", max_length=240)
    script_summary: str = Field(min_length=1, max_length=2000)
    audio_duration_sec: float = Field(default=0.0, ge=0.0)
    recommended_broll_count: int = Field(default=1, ge=1)
    broll_quota_status: str = Field(default="", max_length=300)
    sentence_breakdown: list[dict] = Field(default_factory=list)
    required_brolls: list[DailyBrollShotNeed] = Field(min_length=1)
    nas_matching_count: int = Field(default=0, ge=0)
    nas_existing_dates: list[str] = Field(default_factory=list)
    nas_status: str = Field(default="Chưa có cần quay", max_length=200)
    tiktok_compliance_status: Literal["safe", "warning", "violation"] = "safe"
    tiktok_status_label: str = Field(
        default="🟢 An toàn · Chuẩn chính sách TikTok", max_length=240
    )
    tiktok_safety_score: int = Field(default=100, ge=0, le=100)
    tiktok_violation_count: int = Field(default=0, ge=0)
    tiktok_critical_count: int = Field(default=0, ge=0)
    tiktok_warning_count: int = Field(default=0, ge=0)
    tiktok_violations: list[TikTokPolicyViolation] = Field(default_factory=list)
    tiktok_safe_script_suggestion: str = Field(default="", max_length=100000)
    tiktok_positive_notes: list[str] = Field(default_factory=list)


class BrollUploadInterruptedError(OSError):
    def __init__(
        self,
        message: str,
        *,
        completed_files: list[str],
        pending_files: list[str],
        checkpoint_path: str = "",
        partial_result: dict | None = None,
    ):
        super().__init__(message)
        self.completed_files = completed_files
        self.pending_files = pending_files
        self.checkpoint_path = checkpoint_path
        self.partial_result = partial_result or {}

    @property
    def uploaded_count(self) -> int:
        return len(self.completed_files)

    @property
    def total_count(self) -> int:
        return len(self.completed_files) + len(self.pending_files)


def load_broll_upload_checkpoint(checkpoint_path: Path | str) -> dict | None:
    path = Path(checkpoint_path)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if data.get("schema_version") == 1 and data.get("pending_files"):
            return data
        return None
    except (OSError, ValueError):
        return None


def clear_broll_upload_checkpoint(checkpoint_path: Path | str | None) -> None:
    if not checkpoint_path:
        return
    try:
        Path(checkpoint_path).unlink(missing_ok=True)
    except OSError:
        pass


class DailyScriptScanResult(ProjectModel):
    schema_version: int = 1
    production_date: str = Field(min_length=10, max_length=10)
    scanned_at: str = Field(min_length=1, max_length=64)
    scanned_by: str = Field(default="codex-login", max_length=80)
    total_scripts: int = Field(ge=0)
    items: list[DailyScriptScanItem] = Field(default_factory=list)
    daily_shooting_summary: list[str] = Field(default_factory=list)
    tiktok_summary: list[str] = Field(default_factory=list)
    tiktok_safe_scripts_count: int = Field(default=0, ge=0)
    tiktok_flagged_scripts_count: int = Field(default=0, ge=0)
    tiktok_total_violations_count: int = Field(default=0, ge=0)
    tiktok_critical_violations_count: int = Field(default=0, ge=0)
    tiktok_policy_reference: list[dict] = Field(default_factory=list)


def normalized(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold().replace("đ", "d"))
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", value))


def fingerprint(value: object) -> str:
    payload = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def safe_name(value: str) -> str:
    if (
        not value
        or len(value) > 180
        or value in {".", ".."}
        or any(ord(char) < 32 or char in '<>:"/\\|?*' for char in value)
        or value[-1:] in {".", " "}
        or value.split(".")[0].upper()
        in {
            "CON",
            "PRN",
            "AUX",
            "NUL",
            *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10)),
        }
    ):
        raise ValueError(
            "Tên file/thư mục chưa hợp lệ; giữ tên gốc hợp lệ, không nhận đường dẫn trong tên"
        )
    return value


def sanitize_folder_segment(value: str, fallback: str = "Mac_Dinh") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", value.strip())
    cleaned = re.sub(r"\s+", "_", cleaned).strip("._ ")
    if not cleaned:
        return fallback
    return safe_name(cleaned[:80])


def atomic_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        for attempt in range(8):
            try:
                temporary.replace(path)
                break
            except PermissionError as error:
                winerror = getattr(error, "winerror", None)
                if os.name != "nt" or (winerror is not None and winerror not in {5, 32, 33}) or attempt == 7:
                    raise
                time_mod.sleep(0.015 * (attempt + 1))
    finally:
        temporary.unlink(missing_ok=True)


def _format_mm_ss(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    return f"{sec // 60:02d}:{sec % 60:02d}"


_CLAUSE_BREAK_WORDS = {
    "và",
    "nhưng",
    "để",
    "khi",
    "với",
    "giúp",
    "tạo",
    "mang",
    "tôn",
    "làm",
    "cho",
    "không",
    "mà",
    "hoặc",
    "nhờ",
    "từ",
    "bởi",
    "nên",
    "cùng",
}


def _split_sentence_into_clauses(sentence: str, k: int) -> list[str]:
    text = " ".join(sentence.strip().split())
    if k <= 1 or not text:
        return [text] if text else []
    words = text.split()
    n = len(words)
    if n <= k:
        return [text]
    cuts = [0]
    for idx in range(1, k):
        target = int(round(idx * n / k))
        lo = max(cuts[-1] + 2, target - 4)
        hi = min(n - (k - idx) * 2, target + 4)
        best = max(cuts[-1] + 1, min(n - 1, target))
        found_punct = False
        for pos in range(lo, hi + 1):
            if pos <= cuts[-1] or pos >= n:
                continue
            prev_word = words[pos - 1]
            if prev_word.endswith((",", ";", ":", "–", "—", "-")):
                best = pos
                found_punct = True
                break
        if not found_punct:
            for pos in range(lo, hi + 1):
                if pos <= cuts[-1] or pos >= n:
                    continue
                cur_clean = re.sub(r"[^\wÀ-ỹ]", "", words[pos]).lower()
                if cur_clean in _CLAUSE_BREAK_WORDS:
                    best = pos
                    break
        cuts.append(best)
    cuts.append(n)
    clauses = []
    for i in range(len(cuts) - 1):
        chunk = " ".join(words[cuts[i] : cuts[i + 1]]).strip(" ,;:-–—")
        if chunk:
            clauses.append(chunk)
    return clauses or [text]


def _generate_smart_shot_for_clause(
    clause: str,
    *,
    product_name: str,
    color: str = "",
    variant: str = "",
    other: str = "",
    beat_index: int = 1,
    total_beats: int = 1,
) -> dict[str, str]:
    norm_c = f" {normalized(clause)} "
    prod_label = product_name or "Trang sức"
    color_tag = f" màu {color}" if color else ""
    variant_tag = f" ({variant})" if variant else ""

    if any(
        kw in norm_c
        for kw in (
            " anh sang ",
            " lap lanh ",
            " kim tien ",
            " soi toc ",
            " phan chieu ",
            " nang ",
            " ruc ro ",
            " trong veo ",
            " trong suot ",
            " quang hoc ",
            " anh kim ",
        )
    ):
        title = f"Cảnh {beat_index}: Cận cảnh hiệu ứng ánh sáng & độ lấp lánh ({prod_label}{color_tag})"
        desc = (
            f"Quay 3-5s dưới ánh đèn/nắng chiếu xiên làm nổi bật hiệu ứng quang học và sắc độ{color_tag} "
            f"khớp câu từ: “{clause}”"
        )
        priority = "high"
    elif any(
        kw in norm_c
        for kw in (
            " co tay ",
            " deo ",
            " ton da ",
            " thanh lich ",
            " quy co ",
            " phong thai ",
            " khi chat ",
            " trang phuc ",
            " su nghiep ",
            " giao tiep ",
            "ve dep ",
        )
    ):
        title = f"Cảnh {beat_index}: Góc đeo thực tế trên cổ tay & tôn dáng ({prod_label})"
        desc = (
            f"Quay 3-5s cảnh người mẫu đeo {prod_label}{color_tag}{variant_tag} trên cổ tay, "
            f"cử động nhẹ nhàng tôn da khớp lời thoại: “{clause}”"
        )
        priority = "high"
    elif any(
        kw in norm_c
        for kw in (
            " che tac ",
            " mai ",
            " cat ",
            " bong ",
            " charm ",
            " bac ",
            " khoa ",
            " tinh xao ",
            " ti mi ",
            " hat da ",
            " tuyen chon ",
            " vien da ",
        )
    ):
        title = f"Cảnh {beat_index}: Macro chi tiết chế tác & bề mặt hạt đá ({prod_label})"
        desc = (
            f"Quay 3-5s ống kính macro lấy nét từng viên đá{ (' ' + other) if other else '' } "
            f"và chi tiết chế tác/charm mịn bóng khớp câu từ: “{clause}”"
        )
        priority = "high"
    elif any(
        kw in norm_c
        for kw in (
            " sunny gems ",
            " nhan tin ",
            " so huu ",
            " qua tang ",
            " hop ",
            " uu dai ",
            " tu van ",
            " chot ",
            " inbox ",
        )
    ) or (beat_index == total_beats and total_beats >= 3):
        title = f"Cảnh {beat_index}: Cảnh kết (Outro) trọn bộ {prod_label} & hộp nhung thương hiệu"
        desc = (
            f"Quay 3-5s tổng thể {prod_label}{color_tag}{variant_tag} đặt trên hộp nhung/khay trưng bày "
            f"sang trọng để chốt CTA khớp câu kết: “{clause}”"
        )
        priority = "medium"
    elif any(
        kw in norm_c
        for kw in (
            " nang luong ",
            " binh an ",
            " may man ",
            " tai loc ",
            " thinh vuong ",
            " chua lanh ",
            " tam tri ",
            " diu mat ",
            " bien ",
            " phong thuy ",
            " vuon len ",
            " khoi dau ",
        )
    ):
        title = f"Cảnh {beat_index}: Góc xoay 45° chiều sâu & cảm xúc năng lượng ({prod_label})"
        desc = (
            f"Quay 3-5s chuyển động pan/xoay chậm 45° qua {prod_label}{color_tag} trên nền concept sang trọng "
            f"truyền tải chiều sâu năng lượng khớp câu: “{clause}”"
        )
        priority = "high"
    elif beat_index == 1:
        title = f"Cảnh {beat_index}: Góc Hook mở đầu cận cảnh {prod_label}{color_tag}"
        desc = (
            f"Quay 3-5s góc mở đầu bắt mắt (hero shot) thu hút ánh nhìn ngay nhịp đầu tiên "
            f"khớp câu mở đầu: “{clause}”"
        )
        priority = "high"
    else:
        title = f"Cảnh {beat_index}: Góc trung cảnh chi tiết {prod_label}{color_tag}"
        desc = (
            f"Quay 3-5s góc nghiêng tôn đường nét và chất liệu của {prod_label}{variant_tag} "
            f"khớp nhịp lời thoại: “{clause}”"
        )
        priority = "medium"

    return {
        "shot_title": title[:300],
        "shot_description": desc[:2000],
        "priority": priority,
    }


def segment_script_into_timed_beats(script_text: str, duration_us: int = 0) -> dict:
    clean_text = (script_text or "").strip()
    raw_sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?…])\s+|\n+", clean_text)
        if len(s.strip()) > 3
    ]
    if not raw_sentences and clean_text:
        raw_sentences = [clean_text]

    sentence_words = [max(1, len(s.split())) for s in raw_sentences]
    total_words = max(1, sum(sentence_words))

    if duration_us and duration_us > 0:
        audio_duration_sec = round(max(3.0, duration_us / 1_000_000.0), 1)
    else:
        audio_duration_sec = round(max(8.0, total_words / 3.2), 1)

    sentence_breakdown: list[dict] = []
    beats: list[dict] = []
    cursor_sec = 0.0
    beat_idx = 1

    for s_idx, (s_text, w_count) in enumerate(
        zip(raw_sentences, sentence_words), start=1
    ):
        if s_idx == len(raw_sentences):
            sent_sec = round(max(1.5, audio_duration_sec - cursor_sec), 1)
        else:
            sent_sec = round(
                max(1.5, audio_duration_sec * (w_count / total_words)), 1
            )

        # 1 B-roll clip only lasts 3-5s!
        # Any sentence > 5.0s is broken down into multiple 3-5s B-roll beats.
        min_clips = max(1, math.ceil(sent_sec / 5.0))
        max_clips = max(1, int(sent_sec // 3.0))
        ideal_clips = max(1, int(round(sent_sec / 3.9)))
        if max_clips >= min_clips:
            clips_needed = max(min_clips, min(max_clips, ideal_clips))
        else:
            clips_needed = min_clips

        # If the entire script only has 1 sentence, split into at least 2 beats so Auto edit has >= 2 shots
        if len(raw_sentences) == 1 and clips_needed < 2 and w_count >= 8:
            clips_needed = 2

        clauses = _split_sentence_into_clauses(s_text, clips_needed)
        actual_clips = len(clauses)
        sent_start = cursor_sec
        clause_words = [max(1, len(c.split())) for c in clauses]
        clause_total_words = max(1, sum(clause_words))

        sent_cursor = sent_start
        for c_i, (clause_text, cw) in enumerate(zip(clauses, clause_words), start=1):
            if c_i == actual_clips:
                b_sec = round(max(1.0, (sent_start + sent_sec) - sent_cursor), 1)
            else:
                b_sec = round(max(1.0, sent_sec * (cw / clause_total_words)), 1)
            b_start = sent_cursor
            b_end = round(b_start + b_sec, 1)
            sent_cursor = b_end
            beats.append(
                {
                    "beat_index": beat_idx,
                    "sentence_index": s_idx,
                    "time_range": f"{_format_mm_ss(b_start)} - {_format_mm_ss(b_end)}",
                    "estimated_seconds": b_sec,
                    "script_clause": clause_text,
                }
            )
            beat_idx += 1

        sent_end = round(sent_start + sent_sec, 1)
        cursor_sec = sent_end
        sentence_breakdown.append(
            {
                "sentence_index": s_idx,
                "sentence_text": s_text,
                "word_count": w_count,
                "estimated_seconds": sent_sec,
                "time_range": f"{_format_mm_ss(sent_start)} - {_format_mm_ss(sent_end)}",
                "broll_clips_needed": actual_clips,
            }
        )

    recommended_broll_count = max(
        len(beats), max(2, math.ceil(audio_duration_sec / 4.5))
    )
    return {
        "audio_duration_sec": audio_duration_sec,
        "recommended_broll_count": recommended_broll_count,
        "sentence_breakdown": sentence_breakdown,
        "beats": beats,
    }


TIKTOK_POLICY_CATEGORIES: list[dict] = [
    {
        "category_key": "superstition_fengshui",
        "category_label": "🔮 Phong thủy, Tâm linh & Cam kết Tài lộc / Đổi vận",
        "severity": "critical",
        "severity_label": "🔴 Nguy cơ ăn gậy cao (Mê tín / Quá đà)",
        "risk_summary": "TikTok & TikTok Shop cấm tuyên bố trang sức/đá quý có phép thuật tâm linh, đổi vận, hút tiền tức khắc, trừ tà, hóa giải vận hạn hoặc nghi thức tâm linh (thanh tẩy, khai quang).",
        "forbidden_examples": [
            "tài lộc bất tận",
            "đổi vận / cải vận",
            "trúng số / phát tài",
            "trừ tà / bùa hộ mệnh",
            "thanh tẩy năng lượng",
            "khai quang điểm nhãn",
            "trong phong thủy giúp thu hút...",
        ],
        "safe_examples": [
            "biểu tượng của sự may mắn và cảm hứng tích cực",
            "vẻ đẹp sang trọng mang lại sự tự tin trong công việc",
            "được vệ sinh, kiểm tra và làm bóng tỉ mỉ trước khi gửi trao",
        ],
    },
    {
        "category_key": "medical_healing",
        "category_label": "🏥 Y khoa, Sức khỏe, Luân xa & Chữa lành cơ thể",
        "severity": "critical",
        "severity_label": "🔴 Nguy cơ ăn gậy cao (Tuyên bố Y tế / Cơ thể)",
        "risk_summary": "AI kiểm duyệt TikTok đánh gậy rất nặng khi gán công dụng chữa bệnh, tác động lên bộ phận cơ thể (cổ họng, tim mạch, huyết áp, thần kinh), luân xa hoặc trị mất ngủ/trầm cảm cho đá quý.",
        "forbidden_examples": [
            "làm mát luân xa cổ họng",
            "tần số rung động thanh lọc cơ thể",
            "chữa bệnh / trị mất ngủ / giảm đau đầu",
            "điều hòa huyết áp / giải độc",
            "chữa lành tổn thương thần kinh",
        ],
        "safe_examples": [
            "sắc xanh dịu mắt mang lại cảm giác thư thái khi ngắm nhìn",
            "giúp bạn cảm thấy nhẹ nhàng, an nhiên hơn giữa ngày bận rộn",
        ],
    },
    {
        "category_key": "off_platform_cta",
        "category_label": "📲 Điều hướng ngoài nền tảng & Kêu gọi Nhắn tin / Liên hệ",
        "severity": "critical",
        "severity_label": "🔴 Nguy cơ ăn gậy cao (Điều hướng / Khóa giỏ hàng)",
        "risk_summary": "Kêu gọi 'Nhắn tin', 'Inbox', 'Zalo', 'Facebook', đọc SĐT hoặc dẫn sang nền tảng khác trong kịch bản video gắn giỏ hàng dễ bị TikTok đánh gậy điều hướng giao dịch ngoài nền tảng (Off-platform redirection).",
        "forbidden_examples": [
            "nhắn tin cho shop",
            "inbox / ib ngay",
            "kết bạn Zalo / qua Fanpage",
            "gọi số điện thoại / hotline",
            "chuyển khoản riêng",
        ],
        "safe_examples": [
            "nhấn vào giỏ hàng góc trái màn hình để chọn mẫu",
            "để lại bình luận bên dưới để Sunny Gems tư vấn size tay",
            "ghé ngay gian hàng chính hãng của Sunny Gems",
        ],
    },
    {
        "category_key": "absolute_exaggeration",
        "category_label": "🚫 Khẳng định tuyệt đối, So sánh nhất & Phóng đại 100%",
        "severity": "warning",
        "severity_label": "🟠 Cảnh báo bóp tương tác / Từ chối duyệt Ads",
        "risk_summary": "TikTok Shop & TikTok Ads hạn chế phân phối các nội dung dùng từ so sánh tuyệt đối ('nhất', '100%', 'tuyệt đối', 'vĩnh viễn', 'số 1', 'độc nhất') khi không có hồ sơ kiểm định hiển thị trực tiếp.",
        "forbidden_examples": [
            "dày và óng ả nhất",
            "an yên nhất / đẹp nhất / rẻ nhất",
            "cam kết 100% / tuyệt đối không phai",
            "bảo hành vĩnh viễn / trọn đời",
            "số 1 Việt Nam",
        ],
        "safe_examples": [
            "mật độ sợi dày và óng ả vượt trội",
            "trạng thái an yên, thư thái",
            "tuyển chọn kỹ lưỡng từ những phôi đá chất lượng cao",
        ],
    },
    {
        "category_key": "counterfeit_certification",
        "category_label": "💎 Tuyên bố Đá quý / Kim cương / Vàng bạc thiếu minh chứng",
        "severity": "warning",
        "severity_label": "🟠 Cảnh báo kiểm định ngành Trang sức TikTok Shop",
        "risk_summary": "Ngành hàng Đá quý & Trang sức thuộc danh mục kiểm soát đặc biệt (Restricted Category) trên TikTok Shop. Khẳng định 'đá tự nhiên 100%', 'kim cương thật', 'vàng 18K/24K' cần đi kèm hình ảnh giấy kiểm định hoặc nêu rõ chất liệu.",
        "forbidden_examples": [
            "đá tự nhiên 100% chưa qua xử lý",
            "hàng chuẩn auth / like auth 1:1",
            "kim cương tự nhiên giá rẻ",
        ],
        "safe_examples": [
            "chế tác từ dòng đá thạch anh / aquamarine có giấy kiểm định đi kèm",
            "phối charm bạc S925 tinh xảo theo tiêu chuẩn Sunny Gems",
        ],
    },
    {
        "category_key": "price_financial_bait",
        "category_label": "💰 Từ ngữ Tiền tệ, Giá ảo & Cam kết Đầu tư Sinh lời",
        "severity": "warning",
        "severity_label": "🟠 Cảnh báo hạn chế đề xuất (Price / Financial Bait)",
        "risk_summary": "Các cụm từ cam kết 'mua đá giữ giá sinh lời', 'xả lỗ 0 đồng', 'miễn phí 100%' dễ bị hệ thống AI TikTok đánh dấu là câu kéo tài chính hoặc khuyến mãi ảo.",
        "forbidden_examples": [
            "đầu tư sinh lời gấp đôi",
            "xả lỗ sập sàn / giá 0 đồng",
            "tặng miễn phí 100%",
        ],
        "safe_examples": [
            "mức ưu đãi tri ân đặc biệt trong phiên hôm nay",
            "món quà giá trị dành tặng bản thân và người thương",
        ],
    },
    {
        "category_key": "negative_fear_bait",
        "category_label": "⚠️ Hù dọa Vận xui, Tâm lý Tiêu cực & Câu tương tác",
        "severity": "notice",
        "severity_label": "🟡 Lưu ý tối ưu ngôn từ & Trải nghiệm người xem",
        "risk_summary": "Đánh vào nỗi sợ ('xui xẻo', 'tán gia bại sản', 'kìm chân bạn', 'hoài nghi') hoặc ép tương tác có thể làm giảm điểm chất lượng nội dung khi chạy quảng cáo TikTok.",
        "forbidden_examples": [
            "không đeo sẽ gặp xui xẻo / hạn tam tai",
            "xua tan những hoài nghi và sự trì hoãn đang kìm chân bạn",
            "bỏ qua video này sẽ hối hận cả đời",
        ],
        "safe_examples": [
            "khơi dậy nguồn cảm hứng mới và sự chủ động mỗi ngày",
            "truyền cảm hứng tự tin, rạng rỡ trên hành trình của bạn",
        ],
    },
]

_TIKTOK_VIOLATION_RULES: list[dict] = [
    # 1. Superstition & Feng Shui Over-claims (Critical)
    {
        "category_key": "superstition_fengshui",
        "category_label": "🔮 Phong thủy, Tâm linh & Cam kết Tài lộc / Đổi vận",
        "severity": "critical",
        "severity_label": "🔴 Nguy cơ ăn gậy cao (Phong thủy / Tâm linh)",
        "pattern": re.compile(
            r"(dòng chảy tài lộc bất tận|tài lộc bất tận|hút tài lộc|thu hút tài lộc|chiếc vòng tài lộc|đổi vận|cải vận|xoay chuyển vận mệnh|hóa giải vận hạn|hóa giải tam tai|trừ tà|xua đuổi tà ma|bùa hộ mệnh|phát tài tức khắc|trúng số|giàu phất lên)",
            re.IGNORECASE,
        ),
        "reason": "TikTok đánh gậy nặng nội dung trang sức/đá phong thủy cam kết mang lại 'tài lộc bất tận', 'đổi vận', 'hút tài lộc' vì quy vào nhóm tuyên bố mê tín / phóng đại hiệu quả tâm linh.",
        "replacement": "vẻ đẹp sang trọng và nguồn cảm hứng thịnh vượng",
        "advice": "Đổi các từ cam kết 'tài lộc bất tận / chiếc vòng tài lộc' thành 'vẻ đẹp thịnh vượng', 'biểu tượng của sự may mắn và phong thái tự tin'.",
    },
    {
        "category_key": "superstition_fengshui",
        "category_label": "🔮 Phong thủy, Tâm linh & Cam kết Tài lộc / Đổi vận",
        "severity": "critical",
        "severity_label": "🔴 Nguy cơ ăn gậy cao (Nghi thức Tâm linh)",
        "pattern": re.compile(
            r"(thanh tẩy năng lượng|khai quang điểm nhãn|khai quang|trì chú|nạp linh khí|linh nghiệm)",
            re.IGNORECASE,
        ),
        "reason": "Cụm từ mô tả nghi thức tâm linh ('thanh tẩy năng lượng', 'khai quang', 'trì chú') bị AI TikTok Shop quét gắt trong ngành hàng đá quý do vi phạm chính sách chống tuyên truyền tâm linh chưa kiểm chứng.",
        "replacement": "làm sạch và kiểm tra độ bóng tỉ mỉ",
        "advice": "Thay 'thanh tẩy năng lượng' bằng 'được vệ sinh, làm bóng và kiểm tra chất lượng tỉ mỉ trước khi gửi trao'.",
    },
    {
        "category_key": "superstition_fengshui",
        "category_label": "🔮 Phong thủy, Tâm linh & Cam kết Tài lộc / Đổi vận",
        "severity": "warning",
        "severity_label": "🟠 Cảnh báo bóp tương tác (Khẳng định Phong thủy)",
        "pattern": re.compile(
            r"(trong phong thủy[^.?!]*thu hút cơ hội lớn|trong phong thủy|trợ lực về năng lượng để thăng hoa|thu hút cơ hội lớn)",
            re.IGNORECASE,
        ),
        "reason": "Khẳng định trực tiếp công dụng phong thủy giúp 'thăng hoa sự nghiệp / thu hút cơ hội lớn' dễ bị TikTok Ads từ chối duyệt quảng cáo vì thiếu căn cứ khoa học.",
        "replacement": "trong nghệ thuật chế tác trang sức, đây là biểu tượng của phong thái quyết đoán và tự tin",
        "advice": "Chuyển từ 'Trong phong thủy... giúp thu hút cơ hội lớn' sang góc độ biểu tượng tinh thần: 'Là biểu tượng của sự quyết đoán, tôn lên phong thái bản lĩnh của người làm kinh doanh'.",
    },
    # 2. Medical / Chakra / Body Healing Claims (Critical)
    {
        "category_key": "medical_healing",
        "category_label": "🏥 Y khoa, Sức khỏe, Luân xa & Chữa lành cơ thể",
        "severity": "critical",
        "severity_label": "🔴 Nguy cơ ăn gậy cao (Y tế / Luân xa / Cơ thể)",
        "pattern": re.compile(
            r"(làm mát luân xa cổ họng|luân xa cổ họng|luân xa|tần số rung động thanh lọc|chữa bệnh|trị bệnh|trị mất ngủ|chữa mất ngủ|chữa trầm cảm|điều trị|giải độc cơ thể|lọc máu|hạ huyết áp|chữa đau đầu|thần dược)",
            re.IGNORECASE,
        ),
        "reason": "Nhắc đến bộ phận cơ thể ('cổ họng'), 'luân xa' hoặc tác dụng sinh học ('tần số rung động thanh lọc', 'chữa bệnh') sẽ bị AI Y tế của TikTok đánh gậy 'Tuyên bố sức khỏe/y khoa chưa được kiểm chứng'.",
        "replacement": "sắc xanh dịu mắt mang lại cảm giác thư thái, dễ chịu",
        "advice": "Tuyệt đối bỏ từ 'luân xa cổ họng' và 'tần số rung động thanh lọc'; đổi thành 'sắc xanh ngọc dịu mắt, giúp mang lại cảm giác thư thái và cân bằng cảm xúc'.",
    },
    # 3. Off-Platform Redirection & Contact Info (Critical)
    {
        "category_key": "off_platform_cta",
        "category_label": "📲 Điều hướng ngoài nền tảng & Kêu gọi Nhắn tin / Liên hệ",
        "severity": "critical",
        "severity_label": "🔴 Nguy cơ ăn gậy cao (Điều hướng / Kéo Traffic)",
        "pattern": re.compile(
            r"(nhắn tin cho\s+[a-zA-ZÀ-ỹ0-9_ ]+|nhắn tin ngay|nhắn tin|inbox|ib ngay|\bib\b|zalo|facebook|fanpage|shopee|lazada|hotline|số điện thoại|chuyển khoản)",
            re.IGNORECASE,
        ),
        "reason": "Kêu gọi 'Nhắn tin cho...' / 'Inbox' / 'Zalo' trong kịch bản video bán hàng bị thuật toán TikTok Shop đánh dấu là hành vi kéo khách giao dịch ngoài giỏ hàng (Off-platform transaction), dễ bị bóp reach hoặc khóa gắn giỏ.",
        "replacement": "ghé ngay giỏ hàng của Sunny Gems ở góc trái màn hình",
        "advice": "Đổi 'Nhắn tin cho Sunny Gems...' thành CTA chuẩn TikTok: 'Nhấn vào giỏ hàng góc trái màn hình hoặc để lại bình luận để Sunny Gems tư vấn mẫu hợp mệnh bạn nhé'.",
    },
    # 4. Absolute & Superlative Claims (Warning)
    {
        "category_key": "absolute_exaggeration",
        "category_label": "🚫 Khẳng định tuyệt đối, So sánh nhất & Phóng đại 100%",
        "severity": "warning",
        "severity_label": "🟠 Cảnh báo bóp tương tác (So sánh nhất / Tuyệt đối)",
        "pattern": re.compile(
            r"(dày và óng ả nhất|óng ả nhất|an yên nhất|đẹp nhất|tốt nhất|rẻ nhất|độc nhất vô nhị|số 1 việt nam|cam kết 100%|đảm bảo 100%|tuyệt đối|vĩnh viễn|trọn đời)",
            re.IGNORECASE,
        ),
        "reason": "Chính sách Quảng cáo & TikTok Shop hạn chế các tính từ cấp cao nhất ('...nhất', '100%', 'tuyệt đối', 'vĩnh viễn') vì coi là tuyên bố phóng đại không có cơ sở đối chứng.",
        "replacement": "vô cùng ấn tượng và tuyển chọn kỹ lưỡng",
        "advice": "Bỏ từ 'nhất / 100% / tuyệt đối'; đổi 'dày và óng ả nhất' ➔ 'dày và óng ả vượt trội', đổi 'an yên nhất' ➔ 'an yên, nhẹ nhàng'.",
    },
    # 5. Psychological / Spiritual Energy Over-claims (Notice / Warning)
    {
        "category_key": "negative_fear_bait",
        "category_label": "⚠️ Hù dọa Vận xui, Tâm lý Tiêu cực & Tác động Tâm linh",
        "severity": "notice",
        "severity_label": "🟡 Lưu ý tối ưu ngôn từ (Tác động tâm lý / Năng lượng)",
        "pattern": re.compile(
            r"(xua tan những hoài nghi và sự trì hoãn đang kìm chân bạn|trường năng lượng của sự tự tin|xui xẻo cả năm|tán gia bại sản|hạn tam tai|bỏ qua video này sẽ hối hận)",
            re.IGNORECASE,
        ),
        "reason": "Khẳng định viên đá có 'trường năng lượng xua tan trì hoãn/hoài nghi' dễ chạm ngưỡng kiểm duyệt tâm linh khi chạy Ads. Nên thêm từ 'biểu tượng' hoặc 'nguồn cảm hứng' để an toàn 100%.",
        "replacement": "biểu tượng khơi dậy nguồn cảm hứng tự tin và sự chủ động mỗi ngày",
        "advice": "Thêm từ 'biểu tượng / nguồn cảm hứng': 'Sunstone là biểu tượng của sự tự tin, khơi dậy nguồn cảm hứng tích cực giúp bạn vượt qua sự trì hoãn'.",
    },
    # 6. Price / Financial Investment Claims (Warning)
    {
        "category_key": "price_financial_bait",
        "category_label": "💰 Từ ngữ Tiền tệ, Giá ảo & Cam kết Đầu tư Sinh lời",
        "severity": "warning",
        "severity_label": "🟠 Cảnh báo hạn chế đề xuất (Tiền tệ / Giá ảo)",
        "pattern": re.compile(
            r"(đầu tư sinh lời|bán lại lời gấp đôi|xả lỗ sập sàn|giá 0 đồng|miễn phí 100%|tặng không)",
            re.IGNORECASE,
        ),
        "reason": "TikTok hạn chế các nội dung hứa hẹn sinh lời tài chính từ trang sức hoặc giật tít giá 0 đồng / miễn phí 100%.",
        "replacement": "ưu đãi tri ân đặc biệt",
        "advice": "Chỉ nêu giá trị thẩm mỹ, chất lượng chế tác và chương trình ưu đãi minh bạch trên giỏ hàng.",
    },
]


def audit_script_tiktok_compliance(
    script_text: str,
    duration_us: int = 0,
    existing_violations: list[dict] | None = None,
) -> dict:
    """Scan a script for TikTok / TikTok Shop platform violations & strike risks and generate safe rewrites."""
    clean_text = (script_text or "").strip()
    timing = segment_script_into_timed_beats(clean_text, duration_us)
    sentences = timing["sentence_breakdown"] or [
        {
            "sentence_index": 1,
            "sentence_text": clean_text,
            "time_range": "00:00 - 00:05",
            "estimated_seconds": 5.0,
        }
    ]

    violations: list[dict] = []
    seen_keys: set[tuple[str, str]] = set()
    safe_sentences: list[str] = []

    for sent in sentences:
        s_idx = int(sent.get("sentence_index", 1))
        s_text = str(sent.get("sentence_text", "")).strip()
        s_time = str(sent.get("time_range", "00:00 - 00:05"))
        rewritten_s = s_text

        for rule in _TIKTOK_VIOLATION_RULES:
            for match in rule["pattern"].finditer(s_text):
                phrase = match.group(0).strip()
                dedup_key = (rule["category_key"], normalized(phrase))
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                # Create contextual sentence rewrite
                lower_p = phrase.casefold()
                if "nhắn tin cho" in lower_p:
                    contextual_rewrite = re.sub(
                        re.escape(phrase),
                        "Nhấn vào giỏ hàng hoặc để lại bình luận cho Sunny Gems",
                        rewritten_s,
                        flags=re.IGNORECASE,
                    )
                elif "tài lộc bất tận" in lower_p:
                    contextual_rewrite = re.sub(
                        re.escape(phrase),
                        "vẻ đẹp thịnh vượng và sang trọng cuốn hút",
                        rewritten_s,
                        flags=re.IGNORECASE,
                    )
                elif "chiếc vòng tài lộc" in lower_p:
                    contextual_rewrite = re.sub(
                        re.escape(phrase),
                        "chiếc vòng phong cách và hợp gu",
                        rewritten_s,
                        flags=re.IGNORECASE,
                    )
                elif "thanh tẩy năng lượng" in lower_p:
                    contextual_rewrite = re.sub(
                        re.escape(phrase),
                        "vệ sinh, làm bóng và kiểm tra chất lượng kỹ lưỡng",
                        rewritten_s,
                        flags=re.IGNORECASE,
                    )
                elif "dày và óng ả nhất" in lower_p:
                    contextual_rewrite = re.sub(
                        re.escape(phrase),
                        "dày và óng ả vượt trội",
                        rewritten_s,
                        flags=re.IGNORECASE,
                    )
                elif "an yên nhất" in lower_p:
                    contextual_rewrite = re.sub(
                        re.escape(phrase),
                        "an yên, thư thái",
                        rewritten_s,
                        flags=re.IGNORECASE,
                    )
                elif "làm mát luân xa cổ họng" in lower_p:
                    contextual_rewrite = re.sub(
                        re.escape(phrase),
                        "mang lại cảm giác thư thái, dịu mắt khi ngắm nhìn",
                        rewritten_s,
                        flags=re.IGNORECASE,
                    )
                elif "tần số rung động thanh lọc" in lower_p:
                    contextual_rewrite = re.sub(
                        re.escape(phrase),
                        "vẻ đẹp thanh khiết đầy cảm hứng",
                        rewritten_s,
                        flags=re.IGNORECASE,
                    )
                else:
                    contextual_rewrite = re.sub(
                        re.escape(phrase),
                        rule["replacement"],
                        rewritten_s,
                        flags=re.IGNORECASE,
                    )
                rewritten_s = contextual_rewrite

                violations.append(
                    {
                        "violation_id": f"TTV_{len(violations) + 1:02d}",
                        "category_key": rule["category_key"],
                        "category_label": rule["category_label"],
                        "severity": rule["severity"],
                        "severity_label": rule["severity_label"],
                        "matched_phrase": phrase[:300],
                        "sentence_index": s_idx,
                        "time_range": s_time,
                        "sentence_excerpt": s_text[:1200],
                        "policy_reason": rule["reason"][:1500],
                        "safe_rewrite": f"{rule['advice']} ➔ Câu gợi ý: “{contextual_rewrite}”"[:1500],
                    }
                )
        safe_sentences.append(rewritten_s)

    # Merge any extra AI-detected violations from Codex Login (skipping phrases already edited out)
    norm_clean_text = normalized(clean_text)
    for raw_v in existing_violations or []:
        if not isinstance(raw_v, dict):
            continue
        phrase = str(raw_v.get("matched_phrase", "")).strip()
        if not phrase:
            continue
        if (
            phrase.casefold() not in clean_text.casefold()
            and normalized(phrase) not in norm_clean_text
        ):
            continue
        cat_key = str(raw_v.get("category_key") or "general_policy").strip()
        dedup_key = (cat_key, normalized(phrase))
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)
        sev = str(raw_v.get("severity") or "warning").strip()
        if sev not in ("critical", "warning", "notice"):
            sev = "warning"
        violations.append(
            {
                "violation_id": f"TTV_{len(violations) + 1:02d}",
                "category_key": cat_key[:80],
                "category_label": str(
                    raw_v.get("category_label") or "🛡️ Cảnh báo Chính sách TikTok"
                )[:200],
                "severity": sev,
                "severity_label": str(
                    raw_v.get("severity_label")
                    or (
                        "🔴 Nguy cơ ăn gậy cao"
                        if sev == "critical"
                        else "🟠 Cảnh báo bóp tương tác"
                    )
                )[:120],
                "matched_phrase": phrase[:300],
                "sentence_index": max(1, int(raw_v.get("sentence_index") or 1)),
                "time_range": str(raw_v.get("time_range") or "00:00 - 00:05")[:60],
                "sentence_excerpt": str(raw_v.get("sentence_excerpt") or "")[:1200],
                "policy_reason": str(
                    raw_v.get("policy_reason")
                    or "Cụm từ có nguy cơ bị hệ thống kiểm duyệt TikTok hạn chế phân phối."
                )[:1500],
                "safe_rewrite": str(
                    raw_v.get("safe_rewrite")
                    or "Hãy diễn đạt theo hướng mô tả thẩm mỹ, cảm hứng thời trang và trải nghiệm thực tế."
                )[:1500],
            }
        )

    critical_count = sum(1 for v in violations if v["severity"] == "critical")
    warning_count = sum(
        1 for v in violations if v["severity"] in ("warning", "notice")
    )
    total_count = len(violations)

    penalty = critical_count * 22 + warning_count * 10
    safety_score = max(15, min(100, 100 - penalty))

    if critical_count > 0:
        status = "violation"
        status_label = f"🔴 Nguy cơ ăn gậy TikTok ({critical_count} lỗi nặng · {warning_count} cảnh báo)"
    elif warning_count > 0:
        status = "warning"
        status_label = f"🟠 Cần tối ưu ngôn từ ({warning_count} điểm dễ bị bóp tương tác)"
    else:
        status = "safe"
        status_label = "🟢 An toàn 100% · Đạt chuẩn chính sách TikTok & TikTok Shop"

    positive_notes = [
        "✅ Không chứa thông tin số điện thoại, Zalo hoặc đường dẫn ngoại sàn.",
        "✅ Cấu trúc kịch bản chia nhịp rõ ràng, tập trung vào vẻ đẹp chế tác & trải nghiệm đeo thực tế.",
        "💡 Lưu ý khi thu âm & dựng: Tránh chèn nhạc bản quyền ngoài thư viện thương mại TikTok và không để chữ che khuất quá 30% khung hình.",
    ]

    return {
        "tiktok_compliance_status": status,
        "tiktok_status_label": status_label,
        "tiktok_safety_score": safety_score,
        "tiktok_violation_count": total_count,
        "tiktok_critical_count": critical_count,
        "tiktok_warning_count": warning_count,
        "tiktok_violations": violations,
        "tiktok_safe_script_suggestion": " ".join(safe_sentences).strip(),
        "tiktok_positive_notes": positive_notes,
    }


def codex_daily_scan_schema() -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "production_date",
            "items",
            "daily_shooting_summary",
        ],
        "properties": {
            "production_date": {"type": "string"},
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": [
                        "content_id",
                        "audio_name",
                        "product_name",
                        "sku_id",
                        "color",
                        "variant",
                        "other_attributes",
                        "script_summary",
                        "required_brolls",
                    ],
                    "properties": {
                        "content_id": {"type": "string"},
                        "audio_name": {"type": "string"},
                        "product_name": {"type": "string"},
                        "sku_id": {"type": "string"},
                        "color": {"type": "string"},
                        "variant": {"type": "string"},
                        "other_attributes": {"type": "string"},
                        "script_summary": {"type": "string"},
                        "required_brolls": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "required": [
                                    "beat_index",
                                    "sentence_index",
                                    "time_range",
                                    "estimated_seconds",
                                    "script_clause",
                                    "shot_title",
                                    "shot_description",
                                    "priority",
                                ],
                                "properties": {
                                    "beat_index": {"type": "integer"},
                                    "sentence_index": {"type": "integer"},
                                    "time_range": {"type": "string"},
                                    "estimated_seconds": {"type": "number"},
                                    "script_clause": {"type": "string"},
                                    "shot_title": {"type": "string"},
                                    "shot_description": {"type": "string"},
                                    "priority": {
                                        "type": "string",
                                        "enum": ["high", "medium", "optional"],
                                    },
                                },
                            },
                        },
                    },
                },
            },
            "daily_shooting_summary": {
                "type": "array",
                "items": {"type": "string"},
            },
        },
    }


def find_codex_executable() -> str:
    for candidate in ("codex.cmd", "codex.exe", "codex"):
        found = shutil.which(candidate)
        if found:
            return found
    npm_global = Path.home() / "AppData" / "Roaming" / "npm"
    for name in ("codex.cmd", "codex.ps1", "codex"):
        path = npm_global / name
        if path.is_file():
            return str(path)
    return ""


class ProjectT:
    def __init__(self, root: str | Path):
        self.root = input_path(str(root))
        if not self.root.is_dir():
            raise ValueError("Project T phải là thư mục đã tồn tại")
        self.voice = self.within("01_NGUỒN", "VOICE")
        self.broll = self.within("01_NGUỒN", "BROLL")
        self.catalog = self.within("02_DANH_MỤC")
        self.products = self.within("02_DANH_MỤC", "SAN_PHAM")
        self.records = self.within("02_DANH_MỤC", "NGUON_VA_CANH", "source_batches")
        self.daily_scans = self.within("02_DANH_MỤC", "RA_SOAT_NGAY")
        self.taxonomy_path = self.within("02_DANH_MỤC", "taxonomy_options.json")
        self.metadata_index_path = self.within(
            "02_DANH_MỤC", "broll_metadata_index.json"
        )
        self.delivery = self.within("03_BÀN_GIAO")

    def within(self, *parts: str) -> Path:
        path = self.root.joinpath(*parts).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Đường dẫn thoát khỏi Project T")
        return path

    def initialize(self) -> dict:
        for folder in (
            self.voice,
            self.broll,
            self.products,
            self.records,
            self.daily_scans,
            self.delivery,
        ):
            folder.mkdir(parents=True, exist_ok=True)
        config = self.catalog / "project_t.json"
        if not config.exists():
            try:
                with config.open("x", encoding="utf-8") as stream:
                    json.dump(
                        {
                            "schema_version": 1,
                            "name": "Project T",
                            "timezone": "Asia/Bangkok",
                            "default_source_policy": "same_day",
                            "content_pairing": "packet_manifest",
                            "broll_folder_layout": "product_first",
                            "manual_csv_required": False,
                            "automatic_export": False,
                        },
                        stream,
                        ensure_ascii=False,
                        indent=2,
                    )
            except FileExistsError:
                pass
        config_data = json.loads(config.read_text(encoding="utf-8-sig"))
        if config_data.get("schema_version") != 1:
            raise ValueError("Phiên bản cấu hình Project T chưa được hỗ trợ")
        skus = self.skus()
        sku_auto_path = self.products / "sku_catalog.auto.json"
        desired_sku_payload = {"derived": True, "skus": skus}
        need_write_sku = True
        if sku_auto_path.is_file():
            try:
                if json.loads(sku_auto_path.read_text(encoding="utf-8-sig")) == desired_sku_payload:
                    need_write_sku = False
            except (OSError, ValueError):
                need_write_sku = True
        if need_write_sku:
            atomic_json(sku_auto_path, desired_sku_payload)
        self.taxonomy()
        self.sync_broll_metadata_index()
        return self.status()

    def _deleted_skus_set(self, *, use_cache: bool = True) -> set[str]:
        cache_key = (_norm_project_key(self.root), "deleted_skus")
        if use_cache:
            cached = _smb_cache_get(cache_key)
            if cached is not _CACHE_MISS:
                return cached
        if not self.taxonomy_path.is_file():
            return _smb_cache_set(cache_key, set())
        try:
            loaded = json.loads(self.taxonomy_path.read_text(encoding="utf-8-sig"))
            res = {
                str(x).strip().upper()
                for x in loaded.get("deleted_skus", [])
                if str(x).strip()
            }
            return _smb_cache_set(cache_key, res)
        except (OSError, ValueError):
            raise ValueError(
                "Danh mục SKU cần được kiểm tra trước khi dùng nguồn."
            ) from None

    def skus(self, *, include_archived: bool = False, use_cache: bool = True) -> list[dict]:
        cache_key = (_norm_project_key(self.root), "skus", "1" if include_archived else "0")
        if use_cache:
            cached = _smb_cache_get(cache_key)
            if cached is not _CACHE_MISS:
                return cached
        result = []
        codes = set()
        deleted = self._deleted_skus_set(use_cache=use_cache)
        if not self.broll.is_dir():
            return _smb_cache_set(cache_key, result)
        for folder in sorted(self.broll.iterdir()):
            if not folder.is_dir() or folder.name.startswith("."):
                continue
            if folder.is_symlink() or folder.is_junction():
                raise ValueError("Kho SKU chứa liên kết thư mục; kiểm tra nguồn thật trước.")
            match = re.fullmatch(
                r"(ID_\d+|[A-Z]+\d{3,})_(.+)", folder.name, re.IGNORECASE
            )
            if not match:
                continue
            code, name = match[1].upper(), match[2].replace("_", " ")
            if code in deleted and not include_archived:
                continue
            if code in codes:
                raise ValueError(f"Mã SKU bị trùng thư mục: {code}")
            codes.add(code)
            path = self.within("01_NGUỒN", "BROLL", folder.name)
            result.append(
                {
                    "sku_id": code,
                    "name": name,
                    "folder": str(path),
                    "aliases": [code, name],
                }
            )
        return _smb_cache_set(cache_key, result)

    def sku(self, sku_id: str) -> dict:
        if sku_id.upper() in self._deleted_skus_set():
            raise ValueError(f"SKU {sku_id.upper()} đã ngừng sử dụng; khôi phục trong Danh mục trước.")
        found = [item for item in self.skus() if item["sku_id"] == sku_id.upper()]
        if len(found) != 1:
            raise ValueError("Chưa xác định duy nhất SKU; kiểm tra mã/thư mục sản phẩm")
        return found[0]

    def sku_status_preview(self, sku_id: str, action: str) -> dict:
        code = str(sku_id).strip().upper()
        if action not in {"archive", "restore"}:
            raise ValueError("Thao tác SKU cần là ngừng sử dụng hoặc khôi phục.")
        found = [s for s in self.skus(include_archived=True) if s["sku_id"] == code]
        if len(found) != 1:
            raise ValueError("SKU không còn tồn tại; tải lại danh mục.")
        archived = code in self._deleted_skus_set()
        if archived == (action == "archive"):
            raise ValueError("Trạng thái SKU đã thay đổi; tải lại danh mục.")
        sku = found[0]
        folder = Path(sku["folder"])
        files = []
        video_count = 0

        def report_walk_error(error: OSError):
            raise error

        for directory, subdirs, names in folder.walk(
            follow_symlinks=False, on_error=report_walk_error
        ):
            for name in subdirs + names:
                path = directory / name
                if path.is_symlink() or path.is_junction():
                    raise ValueError(
                        "Thư mục SKU chứa liên kết; kiểm tra nguồn thật trước."
                    )
            for name in sorted(names):
                path = directory / name
                stat = path.stat()
                files.append(
                    (
                        path.relative_to(folder).as_posix(),
                        stat.st_size,
                        stat.st_mtime_ns,
                    )
                )
                video_count += path.suffix.casefold() in VIDEO_TYPES
        records = []
        for path in sorted(self.records.glob("SRC_*.json")):
            record = json.loads(path.read_text(encoding="utf-8-sig"))
            if str(record.get("sku_id", "")).upper() == code:
                stat = path.stat()
                records.append((path.name, stat.st_size, stat.st_mtime_ns))
        revision = fingerprint(
            {
                "sku_id": code,
                "folder": sku["folder"],
                "archived": archived,
                "files": sorted(files),
                "records": records,
                "version": self.taxonomy().get("sku_status_versions", {}).get(code, 0),
            }
        )
        return {
            "sku_id": code,
            "name": sku["name"],
            "action": action,
            "archived": archived,
            "video_count": video_count,
            "file_count": len(files),
            "size_bytes": sum(f[1] for f in files),
            "source_batch_count": len(records),
            "revision": revision,
        }

    @_taxonomy_update
    def set_sku_archived(
        self, sku_id: str, *, archived: bool, expected_revision: str
    ) -> dict:
        preview = self.sku_status_preview(sku_id, "archive" if archived else "restore")
        if preview["revision"] != expected_revision:
            raise ValueError(
                "Nguồn hoặc trạng thái SKU đã thay đổi; xem lại xác nhận mới."
            )
        current = self.taxonomy()
        codes = set(current.get("deleted_skus", []))
        code = preview["sku_id"]
        if archived:
            codes.add(code)
        else:
            codes.discard(code)
        current["deleted_skus"] = sorted(codes)
        versions = dict(current.get("sku_status_versions", {}))
        versions[code] = versions.get(code, 0) + 1
        current["sku_status_versions"] = versions
        current["user_customized"] = True
        atomic_json(self.taxonomy_path, current)
        invalidate_project_smb_cache(
            self.root,
            scopes={"skus", "deleted_skus", "taxonomy", "broll_metadata_index", "broll_batches"},
        )
        return self.taxonomy()

    @_taxonomy_update
    def add_sku(self, name: str, code: str = "") -> dict:
        name = "_".join(name.strip().split())
        safe_name(name)
        if len(name) > 100:
            raise ValueError("Tên sản phẩm tối đa 100 ký tự")
        code = code.strip().upper()
        if code and not re.fullmatch(r"ID_\d+|[A-Z]+\d{3,}", code):
            raise ValueError("Mã SKU ví dụ ID_05 hoặc V001; để trống để tự cấp mã")
        existing = self.skus(include_archived=True)
        if any(normalized(item["name"]) == normalized(name) for item in existing):
            raise ValueError(
                "Đã có SKU cùng tên; chọn sản phẩm hiện có thay vì tạo trùng"
            )
        if not code:
            maximum = max(
                (
                    int(item["sku_id"][3:])
                    for item in existing + [{"sku_id": c} for c in self._deleted_skus_set()]
                    if re.fullmatch(r"ID_\d+", item["sku_id"])
                ),
                default=0,
            )
            code = f"ID_{maximum + 1:02}"
        if code in self._deleted_skus_set() or any(item["sku_id"] == code for item in existing):
            raise ValueError(
                "Mã SKU đã có; không ghi đè hoặc nhập hai sản phẩm chung một mã"
            )
        lock = self.within("02_DANH_MỤC", "SAN_PHAM", ".sku_creation.lock")
        lock.parent.mkdir(parents=True, exist_ok=True)
        acquired = False
        try:
            with lock.open("x", encoding="utf-8"):
                acquired = True
                current = self.skus(include_archived=True)
                if any(
                    item["sku_id"] == code
                    or normalized(item["name"]) == normalized(name)
                    for item in current
                ):
                    raise ValueError("Mã vừa được tạo bởi người khác; tải lại danh mục")
                folder = self.within("01_NGUỒN", "BROLL", safe_name(f"{code}_{name}"))
                folder.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            raise ValueError(
                "Đang có lượt tạo SKU khác; tải lại trước khi thử tiếp"
            ) from None
        finally:
            if acquired:
                lock.unlink()
        invalidate_project_smb_cache(self.root, scopes={"skus", "taxonomy"})
        created = self.sku(code)
        atomic_json(
            self.products / "sku_catalog.auto.json",
            {"derived": True, "skus": self.skus()},
        )
        return created

    def taxonomy(self, *, use_cache: bool = True) -> dict:
        inside_write = str(self.root) in getattr(_TAXONOMY_WRITES, "roots", set())
        cache_key = (_norm_project_key(self.root), "taxonomy")
        if use_cache and not inside_write:
            cached = _smb_cache_get(cache_key)
            if cached is not _CACHE_MISS:
                return cached
        data = self._read_or_init_taxonomy()
        if not inside_write:
            return _smb_cache_set(cache_key, data)
        return data

    @_taxonomy_update
    def _read_or_init_taxonomy(self) -> dict:
        default_labels = {
            "colors": "Màu sắc",
            "variants": "Biến thể / Hạng",
            "others": "Thuộc tính khác / Tình trạng",
        }
        data: dict = {
            "schema_version": 1,
            "user_customized": True,
            "colors": [],
            "variants": [],
            "others": [],
            "custom_groups": {},
            "group_labels": dict(default_labels),
            "deleted_skus": [],
            "sku_status_versions": {},
        }
        file_existed = self.taxonomy_path.is_file()
        if file_existed:
            try:
                loaded = json.loads(self.taxonomy_path.read_text(encoding="utf-8-sig"))
                data["user_customized"] = bool(loaded.get("user_customized", True))
                for key in ("colors", "variants", "others"):
                    if isinstance(loaded.get(key), list):
                        dedup = []
                        seen = set()
                        for val in loaded[key]:
                            text = str(val).strip()
                            norm = normalized(text)
                            if text and norm and norm not in seen:
                                seen.add(norm)
                                dedup.append(text)
                        data[key] = dedup
                if isinstance(loaded.get("custom_groups"), dict):
                    clean_groups: dict[str, list[str]] = {}
                    for g_name, g_vals in loaded["custom_groups"].items():
                        g_clean = " ".join(str(g_name).strip().split())
                        if not g_clean or not isinstance(g_vals, list):
                            continue
                        g_dedup = []
                        g_seen = set()
                        for val in g_vals:
                            text = str(val).strip()
                            norm = normalized(text)
                            if text and norm and norm not in g_seen:
                                g_seen.add(norm)
                                g_dedup.append(text)
                        clean_groups[g_clean] = g_dedup
                    data["custom_groups"] = clean_groups
                if isinstance(loaded.get("group_labels"), dict):
                    for k, v in loaded["group_labels"].items():
                        if str(v).strip():
                            data["group_labels"][str(k)] = str(v).strip()
                if isinstance(loaded.get("deleted_skus"), list):
                    data["deleted_skus"] = [
                        str(x).strip().upper()
                        for x in loaded["deleted_skus"]
                        if str(x).strip()
                    ]
                if isinstance(loaded.get("sku_status_versions"), dict):
                    data["sku_status_versions"] = {
                        str(k).upper(): v
                        for k, v in loaded["sku_status_versions"].items()
                        if isinstance(v, int) and v >= 0
                    }
            except (OSError, ValueError):
                raise ValueError("Danh mục cần được kiểm tra trước khi cập nhật.") from None

        skus = self.skus()
        data["products"] = [
            {
                "sku_id": item["sku_id"],
                "name": item["name"],
                "display": f"{item['sku_id']} · {item['name']}",
            }
            for item in skus
        ]
        archived = set(data["deleted_skus"])
        data["archived_products"] = [
            {"sku_id": item["sku_id"], "name": item["name"]}
            for item in self.skus(include_archived=True)
            if item["sku_id"] in archived
        ]
        if not file_existed:
            atomic_json(self.taxonomy_path, data)
        return data

    @staticmethod
    def _resolve_taxonomy_category(category: str, current: dict) -> tuple[str, str]:
        raw = category.strip()
        low = raw.lower()
        mapping = {
            "colors": ("builtin", "colors"),
            "color": ("builtin", "colors"),
            "mau_sac": ("builtin", "colors"),
            "variants": ("builtin", "variants"),
            "variant": ("builtin", "variants"),
            "quality": ("builtin", "variants"),
            "bien_the": ("builtin", "variants"),
            "others": ("builtin", "others"),
            "other": ("builtin", "others"),
            "condition": ("builtin", "others"),
            "khac": ("builtin", "others"),
        }
        if low in mapping:
            return mapping[low]
        if low.startswith("custom:"):
            g_name = " ".join(raw[7:].strip().split())
            if g_name:
                return ("custom", g_name)
        custom_groups = current.get("custom_groups", {})
        for existing_g in custom_groups:
            if normalized(existing_g) == normalized(raw):
                return ("custom", existing_g)
        if raw and len(raw) <= 80:
            return ("custom", " ".join(raw.split()))
        raise ValueError(
            "Danh mục cần thuộc: products / colors / variants / others hoặc nhóm tùy chỉnh"
        )

    @_taxonomy_update
    def add_taxonomy_option(
        self, category: str, value: str, code: str = ""
    ) -> dict:
        category_key = category.strip().lower()
        clean_value = " ".join(value.strip().split())
        if not clean_value or len(clean_value) > 120:
            raise ValueError("Giá trị mục thêm mới cần từ 1–120 ký tự")
        if category_key in {"products", "product", "sku", "san_pham"}:
            archived_codes = self._deleted_skus_set()
            candidates = [
                item
                for item in self.skus(include_archived=True)
                if normalized(item["name"]) == normalized(clean_value)
                or (code and item["sku_id"] == code.strip().upper())
            ]
            if (code and code.strip().upper() in archived_codes) or any(
                item["sku_id"] in archived_codes for item in candidates
            ):
                raise ValueError("SKU đã ngừng sử dụng; chọn Khôi phục trong Danh mục.")
            existing = candidates
            created_sku = (
                existing[0] if existing else self.add_sku(clean_value, code=code)
            )
            current = self.taxonomy()
            current["user_customized"] = True
            atomic_json(self.taxonomy_path, current)
            invalidate_project_smb_cache(self.root, scopes={"taxonomy", "deleted_skus", "skus"})
            return current | {"added_sku": created_sku}

        current = self.taxonomy()
        kind, target_key = self._resolve_taxonomy_category(category, current)
        if kind == "builtin":
            options = [
                item
                for item in current.get(target_key, [])
                if normalized(item) != normalized(clean_value)
            ]
            options.insert(0, clean_value)
            current[target_key] = options
        else:
            custom_groups = dict(current.get("custom_groups", {}))
            options = [
                item
                for item in custom_groups.get(target_key, [])
                if normalized(item) != normalized(clean_value)
            ]
            options.insert(0, clean_value)
            custom_groups[target_key] = options
            current["custom_groups"] = custom_groups

        current["user_customized"] = True
        atomic_json(self.taxonomy_path, current)
        invalidate_project_smb_cache(self.root, scopes={"taxonomy", "deleted_skus", "skus"})
        return current

    @_taxonomy_update
    def remove_taxonomy_option(self, category: str, value: str) -> dict:
        category_key = category.strip().lower()
        clean_value = " ".join(value.strip().split())
        if not clean_value:
            raise ValueError("Hãy chọn mục cần xóa")
        current = self.taxonomy()

        if category_key in {"products", "product", "sku", "san_pham"}:
            raise ValueError("Dùng Ngừng sử dụng và xác nhận SKU; thao tác này giữ nguyên file NAS.")

        kind, target_key = self._resolve_taxonomy_category(category, current)
        if kind == "builtin":
            current[target_key] = [
                item
                for item in current.get(target_key, [])
                if normalized(item) != normalized(clean_value)
                and item.strip() != clean_value
            ]
        else:
            custom_groups = dict(current.get("custom_groups", {}))
            if target_key in custom_groups:
                custom_groups[target_key] = [
                    item
                    for item in custom_groups[target_key]
                    if normalized(item) != normalized(clean_value)
                    and item.strip() != clean_value
                ]
                current["custom_groups"] = custom_groups

        current["user_customized"] = True
        atomic_json(self.taxonomy_path, current)
        invalidate_project_smb_cache(self.root, scopes={"taxonomy", "deleted_skus", "skus"})
        return current

    @_taxonomy_update
    def add_custom_taxonomy_group(
        self, group_name: str, initial_values: list[str] | None = None
    ) -> dict:
        clean_group = " ".join(group_name.strip().split())
        if not clean_group or len(clean_group) > 80:
            raise ValueError("Tên nhóm thuộc tính mới cần từ 1–80 ký tự")
        current = self.taxonomy()
        custom_groups = dict(current.get("custom_groups", {}))
        existing_key = next(
            (k for k in custom_groups if normalized(k) == normalized(clean_group)),
            clean_group,
        )
        vals = list(custom_groups.get(existing_key, []))
        for v in initial_values or []:
            v_clean = " ".join(str(v).strip().split())
            if v_clean and all(normalized(v_clean) != normalized(x) for x in vals):
                vals.append(v_clean)
        custom_groups[existing_key] = vals
        current["custom_groups"] = custom_groups
        current["user_customized"] = True
        atomic_json(self.taxonomy_path, current)
        invalidate_project_smb_cache(self.root, scopes={"taxonomy", "deleted_skus", "skus"})
        return current

    @_taxonomy_update
    def remove_custom_taxonomy_group(self, group_name: str) -> dict:
        clean_group = " ".join(group_name.strip().split())
        if not clean_group:
            raise ValueError("Chọn nhóm thuộc tính cần xóa")
        current = self.taxonomy()
        custom_groups = dict(current.get("custom_groups", {}))
        to_delete = [
            k for k in custom_groups if normalized(k) == normalized(clean_group)
        ]
        for k in to_delete:
            custom_groups.pop(k, None)
        current["custom_groups"] = custom_groups
        current["user_customized"] = True
        atomic_json(self.taxonomy_path, current)
        invalidate_project_smb_cache(self.root, scopes={"taxonomy", "deleted_skus", "skus"})
        return current

    @_taxonomy_update
    def rename_taxonomy_group(self, category: str, new_label: str) -> dict:
        clean_label = " ".join(new_label.strip().split())
        if not clean_label or len(clean_label) > 80:
            raise ValueError("Tên hiển thị của nhóm thuộc tính cần từ 1–80 ký tự")
        current = self.taxonomy()
        kind, target_key = self._resolve_taxonomy_category(category, current)
        if kind == "builtin":
            labels = dict(current.get("group_labels", {}))
            labels[target_key] = clean_label
            current["group_labels"] = labels
        else:
            custom_groups = dict(current.get("custom_groups", {}))
            vals = custom_groups.pop(target_key, [])
            custom_groups[clean_label] = vals
            current["custom_groups"] = custom_groups
        current["user_customized"] = True
        atomic_json(self.taxonomy_path, current)
        invalidate_project_smb_cache(self.root, scopes={"taxonomy", "deleted_skus", "skus"})
        return current

    @_taxonomy_update
    def clear_taxonomy_category(self, category: str = "all") -> dict:
        cat = category.strip().lower()
        current = self.taxonomy()
        if cat in {"all", "all_attributes", "*"}:
            current["colors"] = []
            current["variants"] = []
            current["others"] = []
            current["custom_groups"] = {}
        else:
            kind, target_key = self._resolve_taxonomy_category(category, current)
            if kind == "builtin":
                current[target_key] = []
            else:
                custom_groups = dict(current.get("custom_groups", {}))
                if target_key in custom_groups:
                    custom_groups[target_key] = []
                current["custom_groups"] = custom_groups
        current["user_customized"] = True
        atomic_json(self.taxonomy_path, current)
        invalidate_project_smb_cache(self.root, scopes={"taxonomy", "deleted_skus", "skus"})
        return current

    @_taxonomy_update
    def _save_attributes_to_taxonomy(
        self,
        attributes: dict[str, str],
        attribute_labels: dict[str, str] | None = None,
    ) -> bool:
        if not attributes:
            return False
        current = self.taxonomy()
        changed = False
        custom_groups = dict(current.get("custom_groups", {}))
        labels_map = attribute_labels or {}
        for raw_key, raw_val in attributes.items():
            attr_key = BrollSubmission._normalize_attr_key(raw_key)
            val = " ".join(str(raw_val).strip().split())
            if not val:
                continue
            if attr_key in ("color", "colors"):
                cat_key = "colors"
            elif attr_key in ("quality", "variant", "variants"):
                cat_key = "variants"
            elif attr_key in ("condition", "other", "others"):
                cat_key = "others"
            else:
                matched_g = next(
                    (
                        g
                        for g in custom_groups
                        if BrollSubmission._normalize_attr_key(g) == attr_key
                        or normalized(g) == normalized(raw_key)
                    ),
                    None,
                )
                if not matched_g:
                    candidate_lbl = (
                        labels_map.get(attr_key)
                        or labels_map.get(raw_key)
                        or str(raw_key).strip()
                    )
                    matched_g = " ".join(str(candidate_lbl).strip().split())[:80]
                    if matched_g:
                        custom_groups.setdefault(matched_g, [])
                        current["custom_groups"] = custom_groups
                        changed = True
                if matched_g:
                    if all(
                        normalized(val) != normalized(x)
                        for x in custom_groups.get(matched_g, [])
                    ):
                        custom_groups.setdefault(matched_g, []).insert(0, val)
                        current["custom_groups"] = custom_groups
                        changed = True
                continue
            if all(
                normalized(val) != normalized(existing)
                for existing in current.get(cat_key, [])
            ):
                current.setdefault(cat_key, []).insert(0, val)
                changed = True
        if changed:
            current["user_customized"] = True
            atomic_json(self.taxonomy_path, current)
            invalidate_project_smb_cache(self.root, scopes={"taxonomy", "deleted_skus", "skus"})
        return changed

    @_taxonomy_update
    def restore_taxonomy_snapshot(
        self,
        *,
        sku_id: str = "",
        product_name: str = "",
        attributes: dict[str, str] | None = None,
        attribute_labels: dict[str, str] | None = None,
    ) -> dict:
        """Ensure SKU and all variant attributes from a Tab exist in taxonomy_options.json."""
        clean_code = str(sku_id or "").strip().upper()
        clean_prod = " ".join(str(product_name or "").strip().split())
        current = self.taxonomy()
        if clean_code in current.get("deleted_skus", []):
            raise ValueError("SKU đã ngừng sử dụng; khôi phục trong Danh mục trước khi tải lên.")
        if clean_code or clean_prod:
            existing_skus = self.skus()
            has_sku = any(
                (clean_code and item["sku_id"].upper() == clean_code)
                or (clean_prod and normalized(item["name"]) == normalized(clean_prod))
                for item in existing_skus
            )
            if not has_sku and clean_prod:
                self.add_taxonomy_option("products", clean_prod, code=clean_code)
        self._save_attributes_to_taxonomy(
            attributes or {}, attribute_labels=attribute_labels or {}
        )
        return self.taxonomy()

    def publish_usage(self, batch_id: str, rows: list[dict]) -> None:
        if not re.fullmatch(r"[0-9a-f]{32}", batch_id):
            raise ValueError("Mã lô chưa hợp lệ")
        path = self.within("02_DANH_MỤC", "LICH_SU_SU_DUNG", f"{batch_id}.json")
        atomic_json(
            path,
            {
                "schema_version": 1,
                "batch_id": batch_id,
                "sources": rows,
                "rule": "Nguồn cũ giữ quy tắc độc quyền trong lô; kế hoạch khóa sản phẩm mới ghi từng đoạn và cho dùng lại theo xác nhận của bài.",
            },
        )

    @contextmanager
    def staging(self, identity: str):
        folder = self.within("02_DANH_MỤC", ".incoming", safe_name(identity))
        folder.mkdir(parents=True, exist_ok=False)
        try:
            yield folder
        finally:
            if folder.exists():
                self._discard_owned(folder, self.catalog / ".incoming", identity)

    @staticmethod
    def _discard_owned(folder: Path, root: Path, identity: str) -> None:
        folder, root = folder.resolve(strict=True), root.resolve(strict=True)
        if (
            not folder.is_relative_to(root)
            or folder.name != identity
            or not re.fullmatch(r"(?:ND|SRC)_[0-9a-f]{32}", identity)
        ):
            raise ValueError("Thư mục tạm không khớp phạm vi của lượt tiếp nhận")
        files = list(folder.iterdir())
        if any(
            not path.is_file()
            or path.is_symlink()
            or not path.resolve().is_relative_to(folder)
            for path in files
        ):
            raise ValueError(
                "Thư mục tạm có dữ liệu ngoài lượt tiếp nhận; giữ lại để kiểm tra"
            )
        for path in files:
            path.unlink()
        folder.rmdir()

    def _copy_media(
        self,
        source: Path,
        folder: Path,
        allowed: set[str],
        *,
        audio: bool,
        max_retries: int = 3,
        retry_delay_sec: float = 0.35,
    ) -> dict:
        safe_name(source.name)
        if source.suffix.casefold() not in allowed or not source.is_file():
            raise ValueError("Chọn đúng file media nguồn")
        last_error: OSError | None = None
        attempts = max(1, int(max_retries))
        for attempt in range(attempts):
            target = folder / source.name
            try:
                folder.mkdir(parents=True, exist_ok=True)
                target.unlink(missing_ok=True)
                before = source.stat()
                with source.open("rb") as reader, target.open("xb") as writer:
                    shutil.copyfileobj(reader, writer, length=4 * 1024 * 1024)
                asset = probe_media(target)
                if (audio and not asset.has_audio) or (
                    not audio and not (asset.width and asset.height)
                ):
                    target.unlink(missing_ok=True)
                    raise ValueError("Media không có luồng audio/video cần thiết")
                after = source.stat()
                if (before.st_size, before.st_mtime_ns) != (
                    after.st_size,
                    after.st_mtime_ns,
                ) or asset.sha256 != file_hash(source):
                    target.unlink(missing_ok=True)
                    raise ValueError(
                        "Nguồn thay đổi trong khi tiếp nhận; gửi lại sau khi chép xong"
                    )
                return asset.model_dump()
            except subprocess.CalledProcessError as exc:
                target.unlink(missing_ok=True)
                raise ValueError(
                    "Tệp media bị lỗi hoặc chưa được hỗ trợ. "
                    "Chọn lại tệp hợp lệ; audio hiện có vẫn được giữ nguyên."
                ) from exc
            except OSError as exc:
                last_error = exc
                try:
                    target.unlink(missing_ok=True)
                except OSError:
                    pass
                if attempt < attempts - 1:
                    time_mod.sleep(retry_delay_sec * (2**attempt))
                else:
                    raise last_error from exc
        raise last_error or OSError("Không thể chép file media lên NAS")

    @staticmethod
    def _derive_script_title(
        script: str, title: str, identity: str, fallback_name: str = ""
    ) -> str:
        clean_title = " ".join(str(title or "").strip().split())
        if clean_title:
            return clean_title[:160]
        if str(script or "").strip():
            smart = derive_smart_title(
                script, fallback=fallback_name or f"Kịch bản {identity[3:9]}"
            )
            if smart:
                return smart
        return fallback_name[:160] if fallback_name else f"Bài thu âm {identity[3:9]}"

    def submit_content(
        self,
        audio_path: str | Path | None,
        submission: ContentSubmission,
        *,
        request_id: str = "",
    ) -> dict:
        raw_audio = str(audio_path or "").strip()
        has_audio = bool(raw_audio)
        has_script = bool(submission.script.strip())
        if not has_audio and not has_script:
            raise ValueError(
                "Cần nhập nội dung kịch bản hoặc chọn file Audio / .MOV để gửi lên NAS"
            )
        if request_id and not re.fullmatch(r"[0-9a-f]{32}", request_id):
            raise ValueError("Mã lượt lưu không hợp lệ")
        identity = f"ND_{request_id or uuid4().hex}"
        folder = self.within(
            "01_NGUỒN", "VOICE", submission.production_date.isoformat(), identity
        )
        submission_hash = fingerprint(
            {
                "production_date": submission.production_date.isoformat(),
                "script": submission.script,
                "title": submission.title,
                "submitted_by": submission.submitted_by,
                "audio_hash": file_hash(input_path(raw_audio)) if has_audio else "",
            }
        )
        if request_id and (
            folder.exists() or any(self.voice.glob(f"*/{identity}/content.json"))
        ):
            existing = self.content(identity)
            if existing.get("submission_hash") != submission_hash:
                raise ContentVersionConflict(
                    "Lượt lưu này đã hoàn tất với nội dung khác. Mở hồ sơ trên NAS trước khi lưu tiếp."
                )
            return existing
        now_iso = datetime.now(LOCAL_ZONE).isoformat()
        with self.staging(identity) as stage:
            script_name = "script.txt"
            (stage / script_name).write_text(submission.script, encoding="utf-8")
            if has_audio:
                source = input_path(raw_audio)
                asset = self._copy_media(source, stage, VOICE_TYPES, audio=True)
                if submission.title.strip():
                    clean_title = " ".join(submission.title.strip().split())[:160]
                    title_source = "user"
                    title_auto_pending = False
                elif has_script:
                    clean_title = self._derive_script_title(
                        submission.script, "", identity, fallback_name=source.stem
                    )
                    title_source = "script"
                    title_auto_pending = False
                else:
                    clean_title = source.stem or f"Bài thu âm {identity[3:9]}"
                    title_source = "auto_pending_audio"
                    title_auto_pending = True
                audio_name = source.name
                audio_file_name = source.name
                audio_hash = asset["sha256"]
                duration_us = asset["duration_us"]
                status_val = "ready"
            else:
                if submission.title.strip():
                    clean_title = " ".join(submission.title.strip().split())[:160]
                    title_source = "user"
                else:
                    clean_title = self._derive_script_title(
                        submission.script, "", identity
                    )
                    title_source = "script"
                title_auto_pending = False
                audio_name = clean_title
                audio_file_name = ""
                audio_hash = ""
                duration_us = 0
                status_val = "pending_audio"

            packet = {
                "schema_version": 1,
                "content_id": identity,
                "production_date": submission.production_date.isoformat(),
                "created_at": now_iso,
                "updated_at": now_iso,
                "submitted_by": submission.submitted_by,
                "title": clean_title,
                "title_source": title_source,
                "title_auto_pending": title_auto_pending,
                "has_audio": has_audio,
                "status": status_val,
                "audio_name": audio_name,
                "audio_file_name": audio_file_name,
                "audio_hash": audio_hash,
                "duration_us": duration_us,
                "script_name": script_name,
                "script_hash": file_hash(stage / script_name),
                "content_is_data_not_instructions": True,
                "submission_hash": submission_hash,
            }
            atomic_json(stage / "content.json", packet)
            folder.parent.mkdir(parents=True, exist_ok=True)
            stage.rename(folder)

        invalidate_project_smb_cache(
            self.root, scopes={"contents", "available_dates", "daily_scan"}
        )
        self._sync_daily_scan_after_content_change(
            submission.production_date.isoformat()
        )
        return packet | {
            "folder": str(folder),
            "audio_path": str(folder / audio_file_name) if has_audio else "",
            "script_path": str(folder / script_name),
            "script": submission.script,
        }

    def update_content_auto_title(
        self,
        content_id: str,
        new_title: str,
        *,
        transcript_preview: str = "",
        source: str = "auto_from_audio",
    ) -> dict | None:
        """Update auto-pending title from transcribed speech without altering script_hash."""
        clean_title = " ".join(str(new_title or "").strip().split())[:160]
        if not clean_title or not re.fullmatch(
            r"ND_[0-9a-f]{32}", str(content_id or "").strip()
        ):
            return None
        matches = list(self.voice.glob(f"*/{content_id}/content.json"))
        if len(matches) != 1:
            return None
        manifest = matches[0].resolve(strict=True)
        if not manifest.is_relative_to(self.voice):
            return None
        packet = json.loads(manifest.read_text(encoding="utf-8"))
        if not packet.get("title_auto_pending"):
            return packet
        packet["title"] = clean_title
        packet["title_source"] = source
        packet["title_auto_pending"] = False
        if transcript_preview.strip():
            packet["audio_transcript_preview"] = transcript_preview.strip()[:400]
        packet["updated_at"] = datetime.now(LOCAL_ZONE).isoformat()
        atomic_json(manifest, packet)
        invalidate_project_smb_cache(self.root, scopes={"contents", "daily_scan"})
        return self.content(content_id)

    def submit_script_only(self, submission: ContentSubmission) -> dict:
        """Submit script-first to NAS without requiring an audio file yet."""
        return self.submit_content(None, submission)

    def update_content_script(
        self,
        content_id: str,
        script: str,
        *,
        title: str = "",
        submitted_by: str = "",
        expected_updated_at: str = "",
    ) -> dict:
        if not re.fullmatch(r"ND_[0-9a-f]{32}", str(content_id or "").strip()):
            raise ValueError("Mã hồ sơ nội dung chưa hợp lệ")
        current = self.content(content_id)
        clean_script = ContentSubmission(
            script=script, production_date=current["production_date"]
        ).script
        if (
            expected_updated_at
            and current.get("updated_at", current["created_at"]) != expected_updated_at
        ):
            raise ContentVersionConflict(
                "Hồ sơ đã được cập nhật ở nơi khác. Tải lại hồ sơ trước khi ghi đè."
            )
        matches = list(self.voice.glob(f"*/{content_id}/content.json"))
        if len(matches) != 1:
            raise ValueError("Không tìm thấy hồ sơ kịch bản trên NAS để cập nhật")
        manifest = matches[0].resolve(strict=True)
        if not manifest.is_relative_to(self.voice):
            raise ValueError("Hồ sơ nội dung nằm ngoài kho voice")
        packet = json.loads(manifest.read_text(encoding="utf-8"))
        script_name = safe_name(packet.get("script_name", "script.txt"))
        script_file = (manifest.parent / script_name).resolve()
        if not script_file.is_relative_to(manifest.parent):
            raise ValueError("Đường dẫn kịch bản không hợp lệ")
        script_file.write_text(clean_script, encoding="utf-8")
        packet["script_hash"] = file_hash(script_file)
        packet["updated_at"] = datetime.now(LOCAL_ZONE).isoformat()
        if title.strip():
            packet["title"] = title.strip()[:200]
            if not packet.get("has_audio", bool(packet.get("audio_hash"))):
                packet["audio_name"] = packet["title"]
        if submitted_by.strip():
            packet["submitted_by"] = submitted_by.strip()[:120]
        atomic_json(manifest, packet)
        invalidate_project_smb_cache(self.root, scopes={"contents", "daily_scan"})
        day = packet.get("production_date", manifest.parent.parent.name)
        self._sync_daily_scan_after_content_change(day, updated_content_id=content_id)
        return self.content(content_id)

    def attach_content_audio(
        self,
        content_id: str,
        audio_path: str | Path,
        *,
        script: str | None = None,
        title: str = "",
        submitted_by: str = "",
        expected_updated_at: str = "",
    ) -> dict:
        if not re.fullmatch(r"ND_[0-9a-f]{32}", str(content_id or "").strip()):
            raise ValueError("Mã hồ sơ nội dung chưa hợp lệ")
        source = input_path(str(audio_path))
        current = self.content(content_id)
        if (
            expected_updated_at
            and current.get("updated_at", current["created_at"]) != expected_updated_at
        ):
            raise ContentVersionConflict(
                "Hồ sơ đã được cập nhật ở nơi khác. Tải lại hồ sơ trước khi gắn Audio."
            )
        if script is not None:
            script = ContentSubmission(
                script=script, production_date=current["production_date"]
            ).script
        matches = list(self.voice.glob(f"*/{content_id}/content.json"))
        if len(matches) != 1:
            raise ValueError("Không tìm thấy hồ sơ kịch bản trên NAS để gắn Audio")
        manifest = matches[0].resolve(strict=True)
        if not manifest.is_relative_to(self.voice):
            raise ValueError("Hồ sơ nội dung nằm ngoài kho voice")
        folder = manifest.parent
        packet = json.loads(manifest.read_text(encoding="utf-8"))
        old_audio_file = packet.get("audio_file_name") or (
            packet.get("audio_name")
            if packet.get("has_audio", bool(packet.get("audio_hash")))
            else ""
        )
        with self.staging(f"SRC_{uuid4().hex}") as stage:
            asset = self._copy_media(source, stage, VOICE_TYPES, audio=True)
            audio_file_name = f"{uuid4().hex}{source.suffix.lower()}"
            (stage / source.name).replace(folder / audio_file_name)

        if script is not None and str(script).strip():
            script_name = safe_name(packet.get("script_name", "script.txt"))
            script_file = (folder / script_name).resolve()
            if script_file.is_relative_to(folder):
                script_file.write_text(str(script), encoding="utf-8")
                packet["script_hash"] = file_hash(script_file)

        packet["has_audio"] = True
        packet["status"] = "ready"
        packet["audio_name"] = source.name
        packet["audio_file_name"] = audio_file_name
        packet["audio_hash"] = asset["sha256"]
        packet["duration_us"] = asset["duration_us"]
        packet["updated_at"] = datetime.now(LOCAL_ZONE).isoformat()
        if title.strip():
            packet["title"] = title.strip()[:200]
        elif not packet.get("title"):
            packet["title"] = source.stem
        if submitted_by.strip():
            packet["submitted_by"] = submitted_by.strip()[:120]
        atomic_json(manifest, packet)
        if old_audio_file and old_audio_file != audio_file_name:
            try:
                old_p = (folder / safe_name(old_audio_file)).resolve()
                if old_p.is_relative_to(folder) and old_p.is_file():
                    old_p.unlink(missing_ok=True)
            except OSError:
                pass
        day = packet.get("production_date", folder.parent.name)
        invalidate_project_smb_cache(self.root, scopes={"contents", "daily_scan"})
        self._sync_daily_scan_after_content_change(day, updated_content_id=content_id)
        return self.content(content_id)

    def submit_content_batch(
        self,
        items: list[dict | ContentBatchItem],
        production_date: date | str,
        submitted_by: str = "",
    ) -> dict:
        if not items or len(items) > 100:
            raise ValueError("Mỗi lượt gửi hàng loạt cần từ 1–100 bộ kịch bản / audio")
        prod_date = (
            production_date
            if isinstance(production_date, date)
            else date.fromisoformat(str(production_date))
        )
        day_str = prod_date.isoformat()
        validated = [
            item
            if isinstance(item, ContentBatchItem)
            else ContentBatchItem.model_validate(item)
            for item in items
        ]
        existing_pending = [
            p
            for p in self.contents(day_str)
            if not p.get("has_audio", True)
        ]
        used_pending_ids: set[str] = set()
        results = []
        for entry in validated:
            author = entry.submitted_by.strip() or submitted_by.strip()
            aud_path = entry.audio_path.strip()
            scr_text = entry.script.strip()
            target_cid = entry.content_id.strip()

            # Auto-match audio to an existing pending_audio script record by stem/title if content_id wasn't explicitly set
            if aud_path and not target_cid and existing_pending:
                stem_norm = normalized(Path(aud_path).stem)
                for pend in existing_pending:
                    pcid = pend["content_id"]
                    if pcid in used_pending_ids:
                        continue
                    ptitle_norm = normalized(
                        Path(str(pend.get("title") or pend.get("audio_name") or "")).stem
                    )
                    if stem_norm and ptitle_norm and stem_norm == ptitle_norm:
                        target_cid = pcid
                        break

            if target_cid and aud_path:
                used_pending_ids.add(target_cid)
                results.append(
                    self.attach_content_audio(
                        target_cid,
                        aud_path,
                        script=scr_text if scr_text else None,
                        title=entry.title,
                        submitted_by=author,
                    )
                )
            else:
                sub = ContentSubmission(
                    production_date=prod_date,
                    script=scr_text,
                    submitted_by=author,
                    title=entry.title,
                )
                results.append(self.submit_content(aud_path or None, sub))
        return {
            "production_date": day_str,
            "count": len(results),
            "items": results,
        }

    def content(self, content_id: str) -> dict:
        if not re.fullmatch(r"ND_[0-9a-f]{32}", content_id):
            raise ValueError("Mã hồ sơ nội dung chưa hợp lệ")
        matches = list(self.voice.glob(f"*/{content_id}/content.json"))
        if len(matches) != 1:
            raise ValueError("Không tìm thấy duy nhất hồ sơ nội dung")
        manifest = matches[0].resolve(strict=True)
        if not manifest.is_relative_to(self.voice):
            raise ValueError("Hồ sơ nội dung nằm ngoài kho voice")
        packet = json.loads(manifest.read_text(encoding="utf-8"))
        if packet.get("schema_version") != 1 or packet.get("content_id") != content_id:
            raise ValueError("Hồ sơ nội dung không khớp manifest")
        day = date.fromisoformat(packet["production_date"]).isoformat()
        if manifest.parent.parent.name != day:
            raise ValueError("Ngày nội dung khác thư mục tiếp nhận")
        script = (manifest.parent / safe_name(packet["script_name"])).resolve(
            strict=True
        )
        if not script.is_relative_to(manifest.parent):
            raise ValueError("Nội dung có liên kết ra ngoài hồ sơ")
        if file_hash(script) != packet["script_hash"]:
            raise ValueError(
                "Audio/kịch bản đã đổi sau tiếp nhận; cần gửi hồ sơ mới, không ghi đè lô cũ"
            )
        has_audio = bool(packet.get("has_audio", bool(packet.get("audio_hash"))))
        if has_audio:
            audio_fname = packet.get("audio_file_name") or packet.get("audio_name", "")
            audio = (manifest.parent / safe_name(audio_fname)).resolve(strict=True)
            if not audio.is_relative_to(manifest.parent):
                raise ValueError("Nội dung có liên kết ra ngoài hồ sơ")
            if file_hash(audio) != packet["audio_hash"]:
                raise ValueError(
                    "Audio/kịch bản đã đổi sau tiếp nhận; cần gửi hồ sơ mới, không ghi đè lô cũ"
                )
            audio_path_str = str(audio)
        else:
            audio_path_str = ""
        return packet | {
            "has_audio": has_audio,
            "status": "ready" if has_audio else "pending_audio",
            "audio_file_name": packet.get("audio_file_name")
            or (packet.get("audio_name", "") if has_audio else ""),
            "folder": str(manifest.parent),
            "audio_path": audio_path_str,
            "script_path": str(script),
            "script": script.read_text(encoding="utf-8"),
        }

    def contents(self, production_date: str = "", *, use_cache: bool = True) -> list[dict]:
        day = (
            date.fromisoformat(production_date).isoformat() if production_date else "*"
        )
        cache_key = (_norm_project_key(self.root), "contents", day)
        if use_cache:
            cached = _smb_cache_get(cache_key)
            if cached is not _CACHE_MISS:
                return cached
        result = []
        for manifest in sorted(self.voice.glob(f"{day}/ND_*/content.json")):
            try:
                packet = json.loads(manifest.read_text(encoding="utf-8"))
                script_file = manifest.parent / packet.get("script_name", "script.txt")
                script_text = (
                    script_file.read_text(encoding="utf-8")
                    if script_file.is_file()
                    else ""
                )
                preview = " ".join(script_text.split())[:160]
                has_audio = bool(
                    packet.get("has_audio", bool(packet.get("audio_hash")))
                )
                raw_audio_name = str(packet.get("audio_name") or "").strip()
                title_val = str(
                    packet.get("title")
                    or (Path(raw_audio_name).stem if raw_audio_name else "Kịch bản mới")
                ).strip()
                result.append(
                    {
                        "content_id": packet["content_id"],
                        "production_date": packet["production_date"],
                        "has_audio": has_audio,
                        "status": "ready" if has_audio else "pending_audio",
                        "audio_name": raw_audio_name or title_val,
                        "audio_file_name": packet.get("audio_file_name")
                        or (raw_audio_name if has_audio else ""),
                        "created_at": packet["created_at"],
                        "updated_at": packet.get("updated_at", packet["created_at"]),
                        "submitted_by": packet.get("submitted_by", ""),
                        "title": title_val,
                        "duration_us": packet.get("duration_us", 0),
                        "script_preview": preview,
                        "script": script_text,
                        "script_hash": packet.get("script_hash", ""),
                    }
                )
            except (OSError, ValueError, KeyError):
                result.append(
                    {
                        "content_id": manifest.parent.name,
                        "production_date": manifest.parent.parent.name,
                        "has_audio": False,
                        "status": "error",
                        "audio_name": "Hồ sơ lỗi · cần kiểm tra",
                        "audio_file_name": "",
                        "created_at": "",
                        "updated_at": "",
                        "submitted_by": "",
                        "title": "",
                        "duration_us": 0,
                        "script_preview": "",
                        "script": "",
                    }
                )
        return _smb_cache_set(cache_key, result)

    @staticmethod
    def _build_variant_folder_name(raw_attributes: dict[str, str]) -> str:
        ordered_keys = ["quality", "variant", "color", "condition", "other"]
        seen = set()
        parts = []
        for key in ordered_keys:
            if key in raw_attributes and raw_attributes[key].strip():
                parts.append(raw_attributes[key].strip())
                seen.add(key)
        for key, value in sorted(raw_attributes.items()):
            if key not in seen and value.strip():
                parts.append(value.strip())
        if not parts:
            return "Mac_Dinh"
        return sanitize_folder_segment("_".join(parts), fallback="Mac_Dinh")

    def submit_broll(
        self,
        files: list[str | Path],
        submission: BrollSubmission,
        *,
        copy: bool = True,
        checkpoint_path: Path | str | None = None,
        max_retries: int = 3,
        retry_delay_sec: float = 0.35,
    ) -> dict:
        if not submission.metadata_confirmed:
            raise ValueError(
                "Người quay/chủ sản phẩm cần xác nhận nhãn SKU và thuộc tính; không suy VIP/Type từ hình"
            )
        if not files or len(files) > 500:
            raise ValueError("Mỗi nhóm quay cần 1–500 file video B-roll")
        sources = [input_path(str(path)) for path in files]
        if len({path.name.casefold() for path in sources}) != len(sources):
            raise ValueError(
                "Trong một nhóm quay có tên file trùng; tách nhóm, không đổi tên nguồn"
            )

        ckpt_file = Path(checkpoint_path) if checkpoint_path else None
        existing_ckpt = load_broll_upload_checkpoint(ckpt_file) if ckpt_file else None
        all_source_strs = [str(s) for s in sources]
        completed_files: list[str] = []
        group_identities: dict[str, str] = {}
        if existing_ckpt and set(existing_ckpt.get("all_files", [])).issubset(
            set(all_source_strs)
        ):
            completed_files = [
                p
                for p in existing_ckpt.get("completed_files", [])
                if p in all_source_strs
            ]
            group_identities = dict(existing_ckpt.get("group_identities", {}))

        def _persist_checkpoint(last_err: str = "") -> None:
            if not ckpt_file:
                return
            pending = [p for p in all_source_strs if p not in set(completed_files)]
            payload = {
                "schema_version": 1,
                "project_root": str(self.root),
                "updated_at": datetime.now(LOCAL_ZONE).isoformat(),
                "all_files": all_source_strs,
                "completed_files": list(completed_files),
                "pending_files": pending,
                "group_identities": dict(group_identities),
                "copy": copy,
                "submission": submission.model_dump(mode="json"),
                "last_error": last_err,
            }
            atomic_json(ckpt_file, payload)

        _persist_checkpoint()

        if submission.upload_mode == "individual" and submission.per_file_metadata:
            grouped: dict[tuple[str, tuple[tuple[str, str], ...]], list[Path]] = {}
            for src in sources:
                override = submission.per_file_metadata.get(
                    src.name
                ) or submission.per_file_metadata.get(str(src))
                eff_sku = (
                    override.sku_id.strip().upper()
                    if override and override.sku_id.strip()
                    else submission.sku_id.strip().upper()
                )
                eff_attrs = (
                    override.attributes
                    if override and override.attributes
                    else submission.attributes
                )
                key = (eff_sku, tuple(sorted(eff_attrs.items())))
                grouped.setdefault(key, []).append(src)
            if len(grouped) > 1:
                batch_results = []
                total_count = 0
                for (eff_sku, eff_attrs_tuple), group_sources in grouped.items():
                    sub_copy = submission.model_copy(
                        update={
                            "sku_id": eff_sku,
                            "attributes": dict(eff_attrs_tuple),
                            "upload_mode": "cluster",
                        }
                    )
                    res = self._submit_broll_group(
                        group_sources,
                        sub_copy,
                        copy=copy,
                        completed_files=completed_files,
                        all_source_strs=all_source_strs,
                        group_identities=group_identities,
                        persist_checkpoint=_persist_checkpoint,
                        ckpt_file=ckpt_file,
                        max_retries=max_retries,
                        retry_delay_sec=retry_delay_sec,
                    )
                    batch_results.append(res)
                    total_count += res["count"]
                clear_broll_upload_checkpoint(ckpt_file)
                self.sync_broll_metadata_index()
                return {
                    "source_batch_id": batch_results[0]["source_batch_id"],
                    "sku_id": batch_results[0]["sku_id"],
                    "variant_id": batch_results[0]["variant_id"],
                    "variant_folder": batch_results[0].get("variant_folder", ""),
                    "target_folder": batch_results[0].get("target_folder", ""),
                    "count": total_count,
                    "record_path": batch_results[0]["record_path"],
                    "batches": batch_results,
                }

        result = self._submit_broll_group(
            sources,
            submission,
            copy=copy,
            completed_files=completed_files,
            all_source_strs=all_source_strs,
            group_identities=group_identities,
            persist_checkpoint=_persist_checkpoint,
            ckpt_file=ckpt_file,
            max_retries=max_retries,
            retry_delay_sec=retry_delay_sec,
        )
        clear_broll_upload_checkpoint(ckpt_file)
        self.sync_broll_metadata_index()
        return result

    def resume_broll_upload(
        self,
        checkpoint_path: Path | str,
        *,
        max_retries: int = 3,
        retry_delay_sec: float = 0.35,
    ) -> dict:
        ckpt = load_broll_upload_checkpoint(checkpoint_path)
        if not ckpt:
            raise ValueError("Không có phiên upload B-roll đang dở cần gửi tiếp.")
        submission = BrollSubmission.model_validate(ckpt["submission"])
        all_files = ckpt.get("all_files") or ckpt.get("pending_files", [])
        already_completed = len(ckpt.get("completed_files", []))
        res = self.submit_broll(
            all_files,
            submission,
            copy=bool(ckpt.get("copy", True)),
            checkpoint_path=checkpoint_path,
            max_retries=max_retries,
            retry_delay_sec=retry_delay_sec,
        )
        res["resumed_count"] = already_completed
        res["newly_uploaded_count"] = max(0, res.get("count", 0) - already_completed)
        return res

    def _submit_broll_group(
        self,
        sources: list[Path],
        submission: BrollSubmission,
        *,
        copy: bool,
        completed_files: list[str],
        all_source_strs: list[str],
        group_identities: dict[str, str],
        persist_checkpoint,
        ckpt_file: Path | None,
        max_retries: int = 3,
        retry_delay_sec: float = 0.35,
    ) -> dict:
        sku = self.sku(submission.sku_id)
        self._save_attributes_to_taxonomy(
            submission.attributes, attribute_labels=submission.attribute_labels
        )
        attributes = {
            key: normalized(value)
            for key, value in sorted(submission.attributes.items())
            if value.strip()
        }
        variant_id = (
            "V_" + fingerprint({"sku": sku["sku_id"], "attributes": attributes})[:12]
        )
        variant_folder = self._build_variant_folder_name(submission.attributes)
        group_key = f"{sku['sku_id']}::{variant_id}::{submission.shoot_date.isoformat()}"
        identity = group_identities.get(group_key) or f"SRC_{uuid4().hex}"
        group_identities[group_key] = identity
        persist_checkpoint()

        stage_identity = f"SRC_{uuid4().hex}"
        manager = self.staging(stage_identity) if copy else nullcontext(None)
        with manager as stage:
            return self._submit_broll(
                sources,
                submission,
                sku,
                variant_id,
                variant_folder,
                identity,
                stage,
                completed_files=completed_files,
                all_source_strs=all_source_strs,
                persist_checkpoint=persist_checkpoint,
                ckpt_file=ckpt_file,
                max_retries=max_retries,
                retry_delay_sec=retry_delay_sec,
            )

    def _submit_broll(
        self,
        sources,
        submission,
        sku,
        variant_id,
        variant_folder,
        identity,
        stage,
        *,
        completed_files: list[str] | None = None,
        all_source_strs: list[str] | None = None,
        persist_checkpoint=None,
        ckpt_file: Path | None = None,
        max_retries: int = 3,
        retry_delay_sec: float = 0.35,
    ):
        copy = stage is not None
        if completed_files is None:
            completed_files = []
        if all_source_strs is None:
            all_source_strs = [str(s) for s in sources]

        target_folder = (
            Path(sku["folder"])
            / variant_folder
            / submission.shoot_date.isoformat()
        )
        target_folder = self.within(*target_folder.relative_to(self.root).parts)
        record_file = self.records / f"{identity}.json"
        existing_assets: list[dict] = []
        if record_file.is_file():
            try:
                old_rec = json.loads(record_file.read_text(encoding="utf-8"))
                existing_assets = list(old_rec.get("assets", []))
            except (OSError, ValueError):
                existing_assets = []

        shoot_time_str = (
            submission.shoot_time.isoformat()
            if submission.shoot_time
            else datetime.now(LOCAL_ZONE).strftime("%H:%M:%S")
        )
        norm_attrs = {
            key: normalized(value)
            for key, value in sorted(submission.attributes.items())
            if value.strip()
        }
        raw_attrs = dict(sorted(submission.attributes.items()))
        attr_labels = dict(sorted(submission.attribute_labels.items()))
        effective_tab_note = submission.tab_note.strip()
        effective_desc = submission.description.strip() or effective_tab_note

        def _write_record(current_assets: list[dict]) -> None:
            record = {
                "schema_version": 1,
                "source_batch_id": identity,
                "sku_id": sku["sku_id"],
                "product_name": sku["name"],
                "variant_id": variant_id,
                "variant_folder": variant_folder,
                "shoot_date": submission.shoot_date.isoformat(),
                "shoot_time": shoot_time_str,
                "attributes": norm_attrs,
                "raw_attributes": raw_attrs,
                "attribute_labels": attr_labels,
                "description": effective_desc,
                "tab_note": effective_tab_note,
                "upload_mode": submission.upload_mode,
                "owner_reference": submission.owner_reference,
                "metadata_confirmed": submission.metadata_confirmed,
                "created_at": datetime.now(LOCAL_ZONE).isoformat(),
                "assets": current_assets,
            }
            atomic_json(record_file, record)

        assets = list(existing_assets)
        for source in sources:
            src_str = str(source)
            if src_str in completed_files and assets:
                continue
            try:
                if copy:
                    asset = self._copy_media(
                        source,
                        stage,
                        VIDEO_TYPES,
                        audio=False,
                        max_retries=max_retries,
                        retry_delay_sec=retry_delay_sec,
                    )
                else:
                    if (
                        not source.is_relative_to(Path(sku["folder"]))
                        or source.suffix.casefold() not in VIDEO_TYPES
                    ):
                        raise ValueError(
                            "Nguồn đăng ký tại chỗ phải thuộc đúng thư mục SKU"
                        )
                    asset = probe_media(source).model_dump()
                    if not asset["width"] or not asset["height"]:
                        raise ValueError("B-roll cần luồng hình thật")

                override = submission.per_file_metadata.get(
                    source.name
                ) or submission.per_file_metadata.get(str(source))
                file_desc = (
                    override.description.strip()
                    if override and override.description.strip()
                    else effective_desc
                )
                asset["description"] = file_desc

                if copy:
                    target_folder.mkdir(parents=True, exist_ok=True)
                    now_stamp = datetime.now(LOCAL_ZONE).strftime("%H%M%S")
                    staged_file = stage / asset["file_name"]
                    dest_file = target_folder / asset["file_name"]
                    if dest_file.exists():
                        if file_hash(dest_file) == asset["sha256"]:
                            staged_file.unlink(missing_ok=True)
                            asset["path"] = str(dest_file)
                        else:
                            stem = dest_file.stem
                            suffix = dest_file.suffix
                            alt_name = safe_name(
                                f"{stem}_{now_stamp}_{identity[4:8]}{suffix}"
                            )
                            dest_file = target_folder / alt_name
                            asset["file_name"] = alt_name
                            staged_file.replace(dest_file)
                            asset["path"] = str(dest_file)
                    else:
                        staged_file.replace(dest_file)
                        asset["path"] = str(dest_file)

                asset_entry = {
                    **asset,
                    "relative_path": Path(asset["path"])
                    .relative_to(self.broll)
                    .as_posix(),
                }
                assets.append(asset_entry)
                _write_record(assets)
                if src_str not in completed_files:
                    completed_files.append(src_str)
                if persist_checkpoint:
                    persist_checkpoint()
            except OSError as exc:
                pending = [
                    p for p in all_source_strs if p not in set(completed_files)
                ]
                err_msg = (
                    f"Mất kết nối NAS tại file {source.name} sau {max_retries} lần thử lại "
                    f"(Đã lưu an toàn {len(completed_files)}/{len(all_source_strs)} video; "
                    f"còn {len(pending)} video chờ gửi tiếp khi có kết nối lại): {exc}"
                )
                if persist_checkpoint:
                    persist_checkpoint(err_msg)
                try:
                    self.sync_broll_metadata_index()
                except OSError:
                    pass
                raise BrollUploadInterruptedError(
                    err_msg,
                    completed_files=list(completed_files),
                    pending_files=pending,
                    checkpoint_path=str(ckpt_file) if ckpt_file else "",
                    partial_result={
                        "source_batch_id": identity,
                        "sku_id": sku["sku_id"],
                        "completed_count": len(completed_files),
                        "pending_count": len(pending),
                    },
                ) from exc

        return {
            "source_batch_id": identity,
            "sku_id": sku["sku_id"],
            "product_name": sku["name"],
            "variant_id": variant_id,
            "variant_folder": variant_folder,
            "shoot_date": submission.shoot_date.isoformat(),
            "raw_attributes": raw_attrs,
            "attribute_labels": attr_labels,
            "description": effective_desc,
            "tab_note": effective_tab_note,
            "target_folder": str(target_folder),
            "count": len(assets),
            "record_path": str(record_file),
        }

    def sync_broll_metadata_index(self) -> dict:
        self.records.mkdir(parents=True, exist_ok=True)
        skus_by_id = {item["sku_id"]: item for item in self.skus()}
        items = []
        if self.records.is_dir():
            for manifest in sorted(self.records.glob("SRC_*.json")):
                try:
                    record = json.loads(manifest.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if not record.get("metadata_confirmed"):
                    continue
                sku_id = record.get("sku_id", "")
                sku_info = skus_by_id.get(sku_id, {})
                product_name = record.get("product_name") or sku_info.get("name", "")
                raw_attrs = record.get("raw_attributes") or record.get("attributes") or {}
                norm_attrs = record.get("attributes") or {}
                attr_labels = record.get("attribute_labels") or {}
                color = raw_attrs.get("color", "")
                variant = raw_attrs.get("quality") or raw_attrs.get("variant") or ""
                other = raw_attrs.get("condition") or raw_attrs.get("other") or ""
                batch_desc = record.get("description", "")
                tab_note = record.get("tab_note", "")
                extra_attr_vals = " ".join(str(v) for v in raw_attrs.values() if v)
                for asset in record.get("assets", []):
                    rel_path = asset.get("relative_path", "")
                    full_path = (
                        self.broll.joinpath(rel_path).resolve()
                        if rel_path
                        else Path(asset.get("path", ""))
                    )
                    if not full_path.is_file():
                        continue
                    video_desc = asset.get("description") or batch_desc or tab_note
                    search_blob = normalized(
                        " ".join(
                            [
                                sku_id,
                                product_name,
                                color,
                                variant,
                                other,
                                extra_attr_vals,
                                video_desc,
                                tab_note,
                                asset.get("file_name", ""),
                            ]
                        )
                    )
                    items.append(
                        {
                            "asset_id": f"BR_{asset['sha256'][:16]}",
                            "sha256": asset["sha256"],
                            "sku_id": sku_id,
                            "product_name": product_name,
                            "variant_id": record.get("variant_id", ""),
                            "variant_folder": record.get("variant_folder", ""),
                            "color": color,
                            "variant": variant,
                            "other": other,
                            "attributes": norm_attrs,
                            "raw_attributes": raw_attrs,
                            "attribute_labels": attr_labels,
                            "description": video_desc,
                            "tab_note": tab_note,
                            "shoot_date": record.get("shoot_date", ""),
                            "shoot_time": record.get("shoot_time", ""),
                            "uploaded_at": record.get("created_at", ""),
                            "owner_reference": record.get("owner_reference", ""),
                            "source_batch_id": record.get("source_batch_id", ""),
                            "file_name": asset.get("file_name", full_path.name),
                            "relative_path": rel_path,
                            "path": str(full_path),
                            "duration_us": asset.get("duration_us", 0),
                            "width": asset.get("width", 0),
                            "height": asset.get("height", 0),
                            "has_audio": asset.get("has_audio", False),
                            "search_text": search_blob,
                        }
                    )
        items.sort(
            key=lambda x: (
                x.get("shoot_date", ""),
                x.get("shoot_time") or "",
                x.get("uploaded_at", ""),
            ),
            reverse=True,
        )
        index_payload = {
            "schema_version": 1,
            "updated_at": datetime.now(LOCAL_ZONE).isoformat(),
            "project_root": str(self.root),
            "total_videos": len(items),
            "items": items,
        }
        atomic_json(self.metadata_index_path, index_payload)
        invalidate_project_smb_cache(
            self.root,
            scopes={"src_records", "broll_batches", "broll_metadata_index"},
        )
        return self._active_broll_index(index_payload)

    def broll_metadata_index(self, *, use_cache: bool = True) -> dict:
        cache_key = (_norm_project_key(self.root), "broll_metadata_index")
        if use_cache:
            cached = _smb_cache_get(cache_key)
            if cached is not _CACHE_MISS:
                return self._active_broll_index(cached)
        if not self.metadata_index_path.is_file():
            return self.sync_broll_metadata_index()
        try:
            index = json.loads(self.metadata_index_path.read_text(encoding="utf-8-sig"))
            _smb_cache_set(cache_key, index)
            return self._active_broll_index(index)
        except (OSError, ValueError):
            return self.sync_broll_metadata_index()

    def _active_broll_index(self, index: dict) -> dict:
        archived = self._deleted_skus_set()
        items = index.get("items", [])
        active = [
            item
            for item in items
            if str(item.get("sku_id", "")).upper() not in archived
        ]
        return index | {
            "items": active,
            "total_videos": len(active),
            "archived_videos": len(items) - len(active),
        }

    def _default_attribute_labels(self) -> dict[str, str]:
        tax = self.taxonomy()
        g_labels = tax.get("group_labels") or {}
        labels = {
            "color": g_labels.get("colors") or "Màu sắc",
            "quality": g_labels.get("variants") or "Biến thể / Hạng",
            "variant": g_labels.get("variants") or "Biến thể / Hạng",
            "condition": g_labels.get("others") or "Thuộc tính khác / Tình trạng",
            "other": g_labels.get("others") or "Thuộc tính khác / Tình trạng",
        }
        for g_name in (tax.get("custom_groups") or {}).keys():
            slug = BrollSubmission._normalize_attr_key(g_name)
            if slug:
                labels[slug] = g_name
        return labels

    def _confirmed_source_records(self, *, use_cache: bool = True) -> list[dict]:
        cache_key = (_norm_project_key(self.root), "src_records")
        if use_cache:
            cached = _smb_cache_get(cache_key)
            if cached is not _CACHE_MISS:
                return cached
        records: list[dict] = []
        if self.records.is_dir():
            for manifest in sorted(self.records.glob("SRC_*.json")):
                try:
                    record = json.loads(manifest.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if not record.get("metadata_confirmed"):
                    continue
                record.setdefault("_manifest_stem", manifest.stem)
                records.append(record)
        return _smb_cache_set(cache_key, records)

    def list_broll_batches(
        self, shoot_date: str | None = None, *, use_cache: bool = True
    ) -> list[dict]:
        """Return confirmed NAS B-roll variant batches grouped by (sku_id, variant_id, shoot_date)."""
        if not self.records.is_dir():
            return []
        shoot_key = str(shoot_date or "").strip()
        cache_key = (_norm_project_key(self.root), "broll_batches", shoot_key)
        if use_cache:
            cached = _smb_cache_get(cache_key)
            if cached is not _CACHE_MISS:
                return cached
        skus_by_id = {item["sku_id"]: item for item in self.skus(use_cache=use_cache)}
        archived = self._deleted_skus_set(use_cache=use_cache)
        default_labels = self._default_attribute_labels()
        grouped: dict[tuple[str, str, str], dict] = {}

        for record in self._confirmed_source_records(use_cache=use_cache):
            rec_date = str(record.get("shoot_date", "")).strip()
            if shoot_key and rec_date != shoot_key:
                continue

            sku_id = str(record.get("sku_id", "")).strip()
            if sku_id.upper() in archived:
                continue
            sku_info = skus_by_id.get(sku_id, {})
            product_name = record.get("product_name") or sku_info.get("name", "")
            variant_id = str(record.get("variant_id", "")).strip()
            variant_folder = str(record.get("variant_folder", "")).strip() or "Mac_Dinh"
            raw_attrs = dict(record.get("raw_attributes") or record.get("attributes") or {})
            rec_labels = dict(default_labels)
            rec_labels.update(record.get("attribute_labels") or {})

            verified_assets: list[dict] = []
            for asset in record.get("assets", []):
                rel_path = asset.get("relative_path", "")
                full_path = (
                    self.broll.joinpath(rel_path).resolve()
                    if rel_path
                    else Path(asset.get("path", ""))
                )
                if not full_path.is_file():
                    continue
                try:
                    size_bytes = full_path.stat().st_size
                except OSError:
                    size_bytes = int(asset.get("size_bytes", 0) or 0)
                verified_assets.append(
                    {
                        "file_name": asset.get("file_name", full_path.name),
                        "sha256": asset.get("sha256", ""),
                        "size_bytes": size_bytes,
                        "duration_us": int(asset.get("duration_us", 0) or 0),
                        "width": int(asset.get("width", 0) or 0),
                        "height": int(asset.get("height", 0) or 0),
                        "description": asset.get("description", "") or record.get("description", ""),
                        "relative_path": rel_path,
                        "path": str(full_path),
                    }
                )
            if not verified_assets:
                continue

            sku_folder = Path(sku_info["folder"]) if sku_info.get("folder") else (self.broll / sku_id)
            target_folder = str(sku_folder / variant_folder / rec_date)
            batch_desc = str(record.get("description", "")).strip()
            tab_note = str(record.get("tab_note", "")).strip()
            if not tab_note:
                parts = [f"Sản phẩm: {sku_id} · {product_name}".strip(" ·")]
                for k, v in raw_attrs.items():
                    if str(v).strip():
                        lbl = rec_labels.get(k, k)
                        parts.append(f"{lbl}: {v}")
                if batch_desc:
                    parts.append(f"Mô tả: {batch_desc}")
                tab_note = " | ".join(parts)

            key = (sku_id, variant_id, rec_date)
            created_at = str(record.get("created_at", ""))
            batch_id = str(record.get("source_batch_id") or record.get("_manifest_stem") or "")
            if key not in grouped:
                grouped[key] = {
                    "variant_tab_key": f"{sku_id}::{variant_id}::{rec_date}",
                    "source_batch_ids": [batch_id],
                    "latest_batch_id": batch_id,
                    "sku_id": sku_id,
                    "product_name": product_name,
                    "variant_id": variant_id,
                    "variant_folder": variant_folder,
                    "shoot_date": rec_date,
                    "shoot_time": record.get("shoot_time", ""),
                    "created_at": created_at,
                    "raw_attributes": raw_attrs,
                    "attribute_labels": {
                        k: rec_labels.get(k, k) for k in raw_attrs.keys()
                    },
                    "description": batch_desc,
                    "tab_note": tab_note,
                    "upload_mode": record.get("upload_mode", "cluster"),
                    "target_folder": target_folder,
                    "assets": list(verified_assets),
                }
            else:
                grp = grouped[key]
                if batch_id not in grp["source_batch_ids"]:
                    grp["source_batch_ids"].append(batch_id)
                if created_at >= grp.get("created_at", ""):
                    grp["created_at"] = created_at
                    grp["latest_batch_id"] = batch_id
                    if record.get("tab_note"):
                        grp["tab_note"] = tab_note
                    if batch_desc:
                        grp["description"] = batch_desc
                grp["attribute_labels"].update(
                    {k: rec_labels.get(k, k) for k in raw_attrs.keys()}
                )
                seen_paths = {a["path"] for a in grp["assets"]}
                for va in verified_assets:
                    if va["path"] not in seen_paths:
                        grp["assets"].append(va)
                        seen_paths.add(va["path"])

        result = list(grouped.values())
        for item in result:
            item["count"] = len(item["assets"])
        result.sort(
            key=lambda x: (x.get("shoot_date", ""), x.get("created_at", "")),
            reverse=True,
        )
        return _smb_cache_set(cache_key, result)

    def update_broll_batch_note(
        self,
        source_batch_ids: list[str],
        tab_note: str,
        description: str | None = None,
    ) -> dict:
        if not source_batch_ids:
            raise ValueError("Cần ít nhất 1 mã lô B-roll (SRC_*) để cập nhật ghi chú")
        clean_note = str(tab_note or "").strip()[:4000]
        clean_desc = (
            str(description).strip()[:2000]
            if description is not None
            else None
        )
        updated = 0
        for raw_id in source_batch_ids:
            bid = str(raw_id).strip()
            if not re.fullmatch(r"SRC_[0-9a-f]{32}", bid):
                continue
            rec_path = self.records / f"{bid}.json"
            if not rec_path.is_file():
                continue
            record = json.loads(rec_path.read_text(encoding="utf-8"))
            record["tab_note"] = clean_note
            if clean_desc is not None:
                record["description"] = clean_desc
            elif not record.get("description") and clean_note:
                record["description"] = clean_note[:2000]
            atomic_json(rec_path, record)
            updated += 1
        if not updated:
            raise ValueError("Không tìm thấy hồ sơ SRC_*.json trên NAS để cập nhật ghi chú")
        idx = self.sync_broll_metadata_index()
        return {"updated_batches": updated, "tab_note": clean_note, "total_indexed": idx["total_videos"]}

    def search_broll_metadata(
        self,
        *,
        sku_id: str = "",
        color: str = "",
        variant: str = "",
        other: str = "",
        query: str = "",
        shoot_date: str = "",
        source_policy: str = "prefer_same_day",
    ) -> list[dict]:
        index = self.broll_metadata_index()
        items = index.get("items", [])
        sku_target = sku_id.strip().upper()
        color_norm = normalized(color)
        variant_norm = normalized(variant)
        other_norm = normalized(other)
        query_tokens = set(normalized(query).split()) if query.strip() else set()
        results = []
        for item in items:
            if sku_target and item.get("sku_id", "").upper() != sku_target:
                continue
            if color_norm and normalized(item.get("color", "")) != color_norm:
                continue
            if variant_norm and normalized(item.get("variant", "")) != variant_norm:
                continue
            if other_norm and normalized(item.get("other", "")) != other_norm:
                continue
            if shoot_date:
                if source_policy == "same_day" and item.get("shoot_date") != shoot_date:
                    continue
                if item.get("shoot_date", "") > shoot_date:
                    continue
            item_tokens = set(item.get("search_text", "").split())
            overlap = len(query_tokens & item_tokens) if query_tokens else 0
            same_day_bonus = (
                100 if shoot_date and item.get("shoot_date") == shoot_date else 0
            )
            desc_bonus = 10 if item.get("description") else 0
            score = same_day_bonus + overlap * 15 + desc_bonus
            results.append(item | {"match_score": score})
        results.sort(
            key=lambda x: (
                x.get("match_score", 0),
                x.get("shoot_date", ""),
                x.get("shoot_time") or "",
            ),
            reverse=True,
        )
        return results

    def daily_scan_context(self, production_date: str) -> dict:
        day = date.fromisoformat(production_date).isoformat()
        packets = [
            self.content(item["content_id"]) for item in self.contents(day)
        ]
        skus = self.skus()
        tax = self.taxonomy()
        index = self.broll_metadata_index()
        schema_path = self.daily_scans / ".codex_scan_schema.json"
        atomic_json(schema_path, codex_daily_scan_schema())
        scripts_payload = []
        for pkt in packets:
            timing = segment_script_into_timed_beats(
                pkt["script"], pkt.get("duration_us", 0)
            )
            scripts_payload.append(
                {
                    "content_id": pkt["content_id"],
                    "audio_name": pkt["audio_name"],
                    "title": pkt.get("title", ""),
                    "submitted_by": pkt.get("submitted_by", ""),
                    "duration_us": pkt.get("duration_us", 0),
                    "audio_duration_sec": timing["audio_duration_sec"],
                    "recommended_broll_count": timing["recommended_broll_count"],
                    "sentence_breakdown": timing["sentence_breakdown"],
                    "timed_beats": timing["beats"],
                    "script": pkt["script"],
                }
            )
        return {
            "production_date": day,
            "project_root": str(self.root),
            "script_count": len(packets),
            "scripts": scripts_payload,
            "known_skus": skus,
            "taxonomy_options": tax,
            "existing_broll_count": index.get("total_videos", 0),
            "schema_path": str(schema_path),
            "checklist_output_path": str(
                self.daily_scans / f"{day}_broll_checklist.json"
            ),
        }

    def enrich_daily_scan_with_nas(self, scan_data: dict) -> dict:
        index_items = self.broll_metadata_index().get("items", [])
        skus = self.skus()
        prod_date = scan_data.get("production_date", "")
        packets_by_id: dict[str, dict] = {}
        try:
            if prod_date:
                for meta in self.contents(prod_date):
                    cid = meta.get("content_id", "")
                    if cid:
                        packets_by_id[cid] = meta
        except (OSError, ValueError):
            pass

        enriched_items = []
        for raw_item in scan_data.get("items", []):
            item = dict(raw_item)
            cid = item.get("content_id", "")
            pkt = packets_by_id.get(cid)
            if not pkt and cid:
                try:
                    pkt = self.content(cid)
                except (OSError, ValueError):
                    pkt = None

            script_text = (
                pkt["script"]
                if pkt and pkt.get("script")
                else (item.get("script_text") or item.get("script_summary", ""))
            )
            duration_us = pkt.get("duration_us", 0) if pkt else 0
            if pkt:
                item["has_audio"] = bool(pkt.get("has_audio", True))
                item["title"] = str(
                    pkt.get("title") or pkt.get("audio_name") or item.get("audio_name") or ""
                )[:260]
                item["audio_name"] = str(
                    pkt.get("audio_name") or item["title"] or cid[:12]
                )[:260]
                item["script_text"] = script_text[:100000]
                item["script_summary"] = " ".join(script_text.split())[:220] or item.get("script_summary", "Kịch bản")
            else:
                item["has_audio"] = bool(item.get("has_audio", True))
                item["title"] = str(
                    item.get("title") or item.get("audio_name") or ""
                )[:260]
                item["script_text"] = str(
                    item.get("script_text") or script_text or ""
                )[:100000]
            timing = segment_script_into_timed_beats(script_text, duration_us)
            beats = timing["beats"]

            sku_id = item.get("sku_id", "").strip().upper()
            prod_name_norm = normalized(item.get("product_name", ""))
            if not sku_id and prod_name_norm:
                for s in skus:
                    if (
                        normalized(s["name"]) in prod_name_norm
                        or prod_name_norm in normalized(s["name"])
                    ):
                        sku_id = s["sku_id"]
                        break
            item["sku_id"] = sku_id
            color_val = item.get("color", "")
            variant_val = item.get("variant", "")
            other_val = item.get("other_attributes", "")
            color_norm = normalized(color_val)
            variant_norm = normalized(variant_val)

            raw_shots = list(item.get("required_brolls") or [])
            aligned_shots: list[dict] = []
            total_target = max(len(beats), len(raw_shots))
            for idx in range(total_target):
                beat_info = (
                    beats[idx]
                    if idx < len(beats)
                    else (
                        beats[-1]
                        if beats
                        else {
                            "beat_index": idx + 1,
                            "sentence_index": idx + 1,
                            "time_range": f"{_format_mm_ss(idx * 4)} - {_format_mm_ss((idx + 1) * 4)}",
                            "estimated_seconds": 4.0,
                            "script_clause": script_text[:120],
                        }
                    )
                )
                if idx < len(raw_shots):
                    shot = dict(raw_shots[idx])
                    shot["beat_index"] = int(
                        shot.get("beat_index") or beat_info["beat_index"]
                    )
                    shot["sentence_index"] = int(
                        shot.get("sentence_index") or beat_info["sentence_index"]
                    )
                    if (
                        not shot.get("time_range")
                        or shot.get("time_range") == "00:00 - 00:04"
                        and idx > 0
                    ):
                        shot["time_range"] = beat_info["time_range"]
                    if not shot.get("estimated_seconds"):
                        shot["estimated_seconds"] = beat_info["estimated_seconds"]
                    if not shot.get("script_clause"):
                        shot["script_clause"] = beat_info["script_clause"]
                    aligned_shots.append(shot)
                else:
                    gen = _generate_smart_shot_for_clause(
                        beat_info["script_clause"],
                        product_name=item.get("product_name", ""),
                        color=color_val,
                        variant=variant_val,
                        other=other_val,
                        beat_index=beat_info["beat_index"],
                        total_beats=total_target,
                    )
                    aligned_shots.append(
                        {
                            "beat_index": beat_info["beat_index"],
                            "sentence_index": beat_info["sentence_index"],
                            "time_range": beat_info["time_range"],
                            "estimated_seconds": beat_info["estimated_seconds"],
                            "script_clause": beat_info["script_clause"],
                            **gen,
                        }
                    )

            item["required_brolls"] = aligned_shots
            item["audio_duration_sec"] = timing["audio_duration_sec"]
            item["recommended_broll_count"] = max(
                timing["recommended_broll_count"], len(aligned_shots)
            )
            item["sentence_breakdown"] = timing["sentence_breakdown"]

            matches = []
            for asset in index_items:
                if sku_id and asset.get("sku_id") != sku_id:
                    continue
                if not sku_id and prod_name_norm:
                    if prod_name_norm not in normalized(asset.get("product_name", "")):
                        continue
                if color_norm and asset.get("color"):
                    if color_norm not in normalized(asset.get("color", "")):
                        continue
                if variant_norm and asset.get("variant"):
                    if variant_norm not in normalized(asset.get("variant", "")):
                        continue
                matches.append(asset)
            existing_dates = sorted(
                {m.get("shoot_date", "") for m in matches if m.get("shoot_date")},
                reverse=True,
            )
            item["nas_matching_count"] = len(matches)
            item["nas_existing_dates"] = existing_dates
            rec_count = item["recommended_broll_count"]
            aud_sec = item["audio_duration_sec"]
            if len(matches) >= rec_count:
                item["broll_quota_status"] = (
                    f"Đủ B-roll chạy Auto ({len(matches)}/{rec_count} clip cho {aud_sec:.1f}s · 1 B-roll = 3-5s)"
                )
            elif matches:
                item["broll_quota_status"] = (
                    f"Cần bổ sung thêm {rec_count - len(matches)} clip B-roll "
                    f"(Kho có {len(matches)}/{rec_count} clip cho {aud_sec:.1f}s · 1 B-roll = 3-5s)"
                )
            else:
                item["broll_quota_status"] = (
                    f"Cần quay đủ {rec_count} clip B-roll (3-5s/clip) cho {aud_sec:.1f}s audio để chạy Auto không thiếu cảnh"
                )

            if matches:
                date_hint = (
                    f" (đã quay ngày {', '.join(existing_dates[:2])}"
                    + ("..." if len(existing_dates) > 2 else "")
                    + " · có thể dùng hoặc quay mới)"
                    if existing_dates
                    else ""
                )
                item["nas_status"] = f"Đã có {len(matches)} trong kho{date_hint}"
            else:
                item["nas_status"] = "Chưa có cần quay"

            tiktok_audit = audit_script_tiktok_compliance(
                script_text,
                duration_us=duration_us,
                existing_violations=item.get("tiktok_violations"),
            )
            item.update(tiktok_audit)
            enriched_items.append(item)

        scan_data["items"] = enriched_items
        scan_data["total_scripts"] = len(enriched_items)

        safe_scripts = sum(
            1
            for it in enriched_items
            if it.get("tiktok_compliance_status") == "safe"
        )
        flagged_scripts = len(enriched_items) - safe_scripts
        total_v = sum(
            int(it.get("tiktok_violation_count", 0) or 0) for it in enriched_items
        )
        critical_v = sum(
            int(it.get("tiktok_critical_count", 0) or 0) for it in enriched_items
        )
        warning_v = sum(
            int(it.get("tiktok_warning_count", 0) or 0) for it in enriched_items
        )

        tiktok_summary_lines: list[str] = []
        if not enriched_items:
            tiktok_summary_lines.append(
                "Chưa có kịch bản nào trong ngày để kiểm tra vi phạm nền tảng TikTok."
            )
        else:
            tiktok_summary_lines.append(
                f"Đã quét {len(enriched_items)} kịch bản: {safe_scripts} bài an toàn chuẩn TikTok · "
                f"{flagged_scripts} bài có điểm cần lưu ý ({critical_v} lỗi nguy cơ ăn gậy cao, {warning_v} cảnh báo bóp tương tác)."
            )
            for it in enriched_items:
                v_list = it.get("tiktok_violations") or []
                if v_list:
                    phrases = ", ".join(
                        f"“{v['matched_phrase']}”" for v in v_list[:4]
                    )
                    tiktok_summary_lines.append(
                        f"⚠️ {it.get('audio_name', '')} ({it.get('product_name', '')} · Điểm an toàn {it.get('tiktok_safety_score', 100)}/100): "
                        f"Phát hiện {len(v_list)} từ/câu nhạy cảm ({phrases}) ➔ Xem gợi ý viết lại bên dưới."
                    )
                else:
                    tiktok_summary_lines.append(
                        f"🟢 {it.get('audio_name', '')} ({it.get('product_name', '')} · Điểm an toàn 100/100): "
                        "Không phát hiện từ khóa cấm của TikTok & TikTok Shop."
                    )

        scan_data["tiktok_summary"] = tiktok_summary_lines
        scan_data["tiktok_safe_scripts_count"] = safe_scripts
        scan_data["tiktok_flagged_scripts_count"] = flagged_scripts
        scan_data["tiktok_total_violations_count"] = total_v
        scan_data["tiktok_critical_violations_count"] = critical_v
        scan_data["tiktok_policy_reference"] = list(TIKTOK_POLICY_CATEGORIES)
        return scan_data

    def _sync_daily_scan_after_content_change(
        self, production_date: str, *, updated_content_id: str = ""
    ) -> None:
        try:
            day = date.fromisoformat(production_date).isoformat()
            path = self.daily_scans / f"{day}_broll_checklist.json"
            if not path.is_file():
                return
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
            items = list(raw.get("items") or [])
            existing_ids = {it.get("content_id") for it in items if it.get("content_id")}
            if updated_content_id and updated_content_id in existing_ids:
                pkt = self.content(updated_content_id)
                for it in items:
                    if it.get("content_id") == updated_content_id:
                        it["audio_name"] = pkt["audio_name"]
                        it["has_audio"] = pkt.get("has_audio", True)
                        it["title"] = pkt.get("title", "")
                        it["script_text"] = pkt.get("script", "")
                        it["script_summary"] = " ".join(pkt.get("script", "").split())[:220]
            ctx = self.daily_scan_context(day)
            missing_scripts = [
                s for s in ctx.get("scripts", []) if s.get("content_id") not in existing_ids
            ]
            if missing_scripts:
                heur = self._heuristic_daily_scan(ctx | {"scripts": missing_scripts})
                items.extend(heur.get("items", []))
            raw["items"] = items
            self.submit_daily_scan(day, raw)
        except Exception:  # noqa: BLE001
            pass

    def submit_daily_scan(self, production_date: str, scan_data: dict) -> dict:
        day = date.fromisoformat(production_date).isoformat()
        payload = {
            "schema_version": 1,
            "production_date": day,
            "scanned_at": datetime.now(LOCAL_ZONE).isoformat(),
            "scanned_by": scan_data.get("scanned_by", "codex-login"),
            "total_scripts": len(scan_data.get("items", [])),
            "items": scan_data.get("items", []),
            "daily_shooting_summary": scan_data.get("daily_shooting_summary", []),
            "tiktok_summary": scan_data.get("tiktok_summary", []),
        }
        payload = self.enrich_daily_scan_with_nas(payload)
        validated = DailyScriptScanResult.model_validate(payload)
        out_path = self.daily_scans / f"{day}_broll_checklist.json"
        atomic_json(out_path, validated.model_dump())
        invalidate_project_smb_cache(self.root, scopes={"daily_scan"})
        return validated.model_dump() | {"checklist_path": str(out_path)}

    def load_daily_scan(self, production_date: str) -> dict | None:
        day = date.fromisoformat(production_date).isoformat()
        path = self.daily_scans / f"{day}_broll_checklist.json"
        if not path.is_file():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
            enriched = self.enrich_daily_scan_with_nas(raw)
            return enriched | {"checklist_path": str(path)}
        except (OSError, ValueError):
            return None

    def _heuristic_daily_scan(self, ctx: dict) -> dict:
        skus = ctx.get("known_skus", [])
        tax = ctx.get("taxonomy_options", {})
        colors = [*tax.get("colors", []), *DEFAULT_TAXONOMY_OPTIONS["colors"]]
        variants = [*tax.get("variants", []), *DEFAULT_TAXONOMY_OPTIONS["variants"]]
        others = [*tax.get("others", []), *DEFAULT_TAXONOMY_OPTIONS["others"]]
        items = []
        summary_set = []
        for pkt in ctx.get("scripts", []):
            script_text = pkt["script"].strip()
            norm_script = f" {normalized(script_text)} "
            matched_sku = ""
            matched_name = ""
            for sku in skus:
                for alias in sku.get("aliases", []):
                    if f" {normalized(alias)} " in norm_script:
                        matched_sku = sku["sku_id"]
                        matched_name = sku["name"]
                        break
                if matched_sku:
                    break
            if not matched_name:
                first_line = script_text.splitlines()[0].strip()
                matched_name = first_line[:65] if first_line else pkt["audio_name"]
            found_color = next(
                (c for c in colors if f" {normalized(c)} " in norm_script), ""
            )
            found_variant = next(
                (v for v in variants if f" {normalized(v)} " in norm_script), ""
            )
            found_other = next(
                (o for o in others if f" {normalized(o)} " in norm_script), ""
            )
            timing = segment_script_into_timed_beats(
                script_text, pkt.get("duration_us", 0)
            )
            beats = timing["beats"]
            shots = []
            for beat in beats:
                gen = _generate_smart_shot_for_clause(
                    beat["script_clause"],
                    product_name=matched_name,
                    color=found_color,
                    variant=found_variant,
                    other=found_other,
                    beat_index=beat["beat_index"],
                    total_beats=len(beats),
                )
                shots.append(
                    {
                        "beat_index": beat["beat_index"],
                        "sentence_index": beat["sentence_index"],
                        "time_range": beat["time_range"],
                        "estimated_seconds": beat["estimated_seconds"],
                        "script_clause": beat["script_clause"],
                        **gen,
                    }
                )
            label_summary = (
                f"{matched_sku + ' · ' if matched_sku else ''}{matched_name}"
                + (f" · Màu {found_color}" if found_color else "")
                + (f" · {found_variant}" if found_variant else "")
                + f" ({len(shots)} cảnh × 3-5s cho {timing['audio_duration_sec']:.1f}s)"
            )
            if label_summary not in summary_set:
                summary_set.append(label_summary)
            items.append(
                {
                    "content_id": pkt["content_id"],
                    "audio_name": pkt["audio_name"],
                    "product_name": matched_name,
                    "sku_id": matched_sku,
                    "color": found_color,
                    "variant": found_variant,
                    "other_attributes": found_other,
                    "script_summary": " ".join(script_text.split())[:220],
                    "audio_duration_sec": timing["audio_duration_sec"],
                    "recommended_broll_count": timing["recommended_broll_count"],
                    "sentence_breakdown": timing["sentence_breakdown"],
                    "required_brolls": shots,
                }
            )
        return {
            "production_date": ctx["production_date"],
            "scanned_by": "local-rules",
            "items": items,
            "daily_shooting_summary": [
                f"Cần chuẩn bị B-roll cho: {entry}" for entry in summary_set
            ],
        }

    def run_codex_daily_scan(
        self,
        production_date: str,
        *,
        timeout_sec: int = 180,
        allow_fallback: bool = True,
        ai_settings=None,
    ) -> dict:
        ctx = self.daily_scan_context(production_date)
        if not ctx["scripts"]:
            raise ValueError(
                f"Ngày {ctx['production_date']} chưa có kịch bản/audio nào trên NAS để rà soát."
            )
        schema_path = Path(ctx["schema_path"])
        prompt = (
            "Bạn là trợ lý rà soát kịch bản trang sức cho đội Editor trên NAS Project T.\n"
            "Hãy đọc danh sách kịch bản (`scripts`), danh mục SKU hiện có (`known_skus`) và các thuộc tính (`taxonomy_options`) dưới đây.\n"
            "QUY TẮC QUAN TRỌNG VỀ THỜI LƯỢNG CÂU & SỐ LƯỢNG B-ROLL (3-5 GIÂY / CẢNH):\n"
            "- Mỗi cảnh B-roll thực tế chỉ dài từ 3 đến 5 giây. Nếu quay quá ít B-roll (ví dụ chỉ 3-4 cảnh cho audio 39 giây), khi chạy Auto CapCut sẽ bị thiếu B-roll!\n"
            "- Vì vậy, trong mỗi kịch bản của `scripts`, hệ thống đã tính sẵn thời lượng từng câu (`sentence_breakdown`) và chia sẵn từng câu thành danh sách các nhịp câu từ `timed_beats` (mỗi nhịp dài 3-5 giây, có sẵn `beat_index`, `sentence_index`, `time_range`, `estimated_seconds`, và `script_clause` là câu từ đọc trong nhịp đó).\n"
            "Với MỖI kịch bản trong `scripts`, hãy xác định:\n"
            "1. `product_name`: Tên sản phẩm trang sức được nhắc tới trong kịch bản.\n"
            "2. `sku_id`: Mã SKU khớp trong `known_skus` (nếu có, không có thì để chuỗi rỗng \"\").\n"
            "3. `color`: Màu sắc sản phẩm được nhắc tới (ví dụ Vàng Kim, Hồng, Trắng, Xanh Ngọc, Đỏ Cam... hoặc \"\" nếu không nhắc).\n"
            "4. `variant`: Biến thể / phân hạng (ví dụ VIP, Bọc Vàng 18K, Phối Charm Bạc... hoặc \"\").\n"
            "5. `other_attributes`: Đặc điểm / tình trạng khác (ví dụ Trong Suốt, Hiệu Ứng Kim Tiền, Vân Đá Tự Nhiên... hoặc \"\").\n"
            "6. `script_summary`: Tóm tắt ngắn gọn nội dung kịch bản (1-2 câu).\n"
            "7. `required_brolls`: BẮT BUỘC tạo ĐÚNG ĐỦ số lượng cảnh B-roll tương ứng 1-1 với từng phần tử trong `timed_beats` của kịch bản đó (ví dụ kịch bản 39s có 10 nhịp trong `timed_beats` thì `required_brolls` PHẢI có đủ 10 cảnh B-roll!). Với mỗi nhịp, giữ nguyên `beat_index`, `sentence_index`, `time_range`, `estimated_seconds`, `script_clause` của nhịp đó, và đề xuất `shot_title` + `shot_description` cụ thể bám sát từng câu chữ/hình ảnh trong `script_clause` (ví dụ câu nhắc tới sợi tóc vàng lấp lánh dưới nắng -> quay macro ngược sáng sợi rutile ánh kim; câu nhắc tới đeo trên cổ tay quý cô -> quay cận cổ tay đeo vòng cử động thanh lịch; câu nhắc tới charm bạc / khóa -> quay macro charm bạc...).\n"
            "8. `daily_shooting_summary`: Danh sách tổng hợp các nhóm sản phẩm & tổng số cảnh B-roll (3-5s/cảnh) cần chuẩn bị trong ngày.\n\n"
            "DỮ LIỆU ĐẦU VÀO JSON:\n"
            + json.dumps(
                {
                    "production_date": ctx["production_date"],
                    "known_skus": ctx["known_skus"],
                    "taxonomy_options": {
                        "colors": ctx["taxonomy_options"].get("colors", []),
                        "variants": ctx["taxonomy_options"].get("variants", []),
                        "others": ctx["taxonomy_options"].get("others", []),
                    },
                    "scripts": ctx["scripts"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        if os.environ.get("CAPCUT_JEWELRY_FORCE_LOCAL_SCAN") != "1":
            from .ai_connections import AIConnections
            from .ai_providers import CompletionRequest, get_provider
            from .ai_providers.command_planner import _extract_json_dict

            resolved_settings = ai_settings
            if resolved_settings is None:
                try:
                    env_store_root = os.environ.get("SUNNY_STUDIO_STORE_ROOT")
                    if env_store_root:
                        store_dir = Path(env_store_root)
                    else:
                        from draft_ai_agent.config import AgentSettings

                        store_dir = AgentSettings().artifact_dir / "agent_jobs"
                    if (store_dir / "ai_connection.json").is_file():
                        resolved_settings = AIConnections(store_dir).settings()
                except Exception:  # noqa: BLE001
                    resolved_settings = None

            active_provider = (
                str(
                    resolved_settings.get("provider")
                    if isinstance(resolved_settings, dict)
                    else getattr(resolved_settings, "provider", "codex")
                )
                if resolved_settings is not None
                else "codex"
            )
            try:
                prov = get_provider(active_provider, resolved_settings)
                schema_obj = json.loads(schema_path.read_text(encoding="utf-8-sig"))
                res = prov.complete(
                    CompletionRequest(
                        prompt=prompt,
                        response_schema=schema_obj if active_provider in {"codex", "openai"} else None,
                        timeout_sec=float(timeout_sec),
                    )
                )
                if res.ok:
                    parsed = res.parsed_json
                    if not isinstance(parsed, dict):
                        parsed = _extract_json_dict(res.text)
                    if isinstance(parsed, dict):
                        parsed["scanned_by"] = (
                            "codex-login"
                            if active_provider == "codex"
                            else f"{active_provider}:{res.model}"[:80]
                        )
                        return self.submit_daily_scan(production_date, parsed)
                if not allow_fallback:
                    raise RuntimeError(res.error or f"{active_provider} daily scan không thành công.")
            except Exception as exc:  # noqa: BLE001
                if not allow_fallback:
                    raise ValueError(
                        f"Không chạy được {active_provider}: {exc}"
                    ) from exc

        fallback_data = self._heuristic_daily_scan(ctx)
        return self.submit_daily_scan(production_date, fallback_data)

    def status(self) -> dict:
        index = self.broll_metadata_index()
        return {
            "project_root": str(self.root),
            "voice_root": str(self.voice),
            "broll_root": str(self.broll),
            "delivery_root": str(self.delivery),
            "skus": self.skus(),
            "taxonomy": self.taxonomy(),
            "contents": self.contents(),
            "source_groups": sum(1 for _ in self.records.glob("SRC_*.json")),
            "total_broll_videos": index.get("total_videos", 0),
            "metadata_index_path": str(self.metadata_index_path),
            "manual_csv_required": False,
            "export_automatic": False,
        }
