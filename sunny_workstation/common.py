from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import os
import re
import shutil
import stat
import unicodedata
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from uuid import uuid4
from zipfile import ZipFile

PORTABLE = "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##"
MANIFEST = "SUNNY_HANDOFF.json"
MEDIA = {
    ".mp4",
    ".mov",
    ".mkv",
    ".avi",
    ".webm",
    ".m4v",
    ".wav",
    ".mp3",
    ".aac",
    ".m4a",
    ".flac",
    ".ogg",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
}
EXECUTABLE = {
    ".exe",
    ".dll",
    ".sys",
    ".bat",
    ".cmd",
    ".ps1",
    ".py",
    ".js",
    ".vbs",
    ".lnk",
    ".url",
    ".sh",
    ".com",
    ".scr",
    ".msi",
}


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_text(
            json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def read_json(path: Path, default=None):
    if not path.exists():
        return default
    if path.stat().st_size > 30_000_000:
        raise ValueError("Tệp cấu hình vượt giới hạn 30 MB.")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def is_empty_optional_draft_json(path: Path, draft_root: Path) -> bool:
    return path == draft_root / "draft_biz_config.json" and path.stat().st_size == 0


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def protect(value: str, *, decrypt=False) -> str:
    if os.name != "nt":
        raise OSError("Kho khóa máy trạm yêu cầu Windows.")

    class Blob(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("data", ctypes.POINTER(ctypes.c_ubyte))]

    raw = base64.b64decode(value, validate=True) if decrypt else value.encode("utf-8")
    buffer = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
    source, target = Blob(len(raw), buffer), Blob()
    api = ctypes.windll.crypt32
    method = api.CryptUnprotectData if decrypt else api.CryptProtectData
    if not method(
        ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)
    ):
        raise OSError("Windows chưa mở được khóa; chạy bằng tài khoản đã ghép đôi.")
    try:
        result = ctypes.string_at(target.data, target.size)
        return (
            result.decode("utf-8")
            if decrypt
            else base64.b64encode(result).decode("ascii")
        )
    finally:
        ctypes.memset(buffer, 0, len(raw))
        ctypes.windll.kernel32.LocalFree(target.data)


@contextmanager
def exclusive(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        if path.stat().st_size == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def safe_files(root: Path):
    root = root.resolve(strict=True)
    for directory, folders, files in os.walk(root, followlinks=False):
        for name in folders + files:
            path = Path(directory) / name
            if path.is_symlink() or (
                hasattr(path, "is_junction") and path.is_junction()
            ):
                raise ValueError(
                    "Thư mục chứa liên kết; giữ nguyên dữ liệu và kiểm tra lại."
                )
        for name in files:
            if not name.endswith((".lock", ".tmp")) and name != "draft_lock":
                yield Path(directory) / name


def revision(root: Path) -> str:
    root = root.resolve(strict=True)
    entries = []
    for path in safe_files(root):
        info = path.stat()
        entries.append(
            (
                path.relative_to(root).as_posix(),
                info.st_size,
                info.st_mtime_ns,
                digest(path) if path.suffix.lower() == ".json" else "",
            )
        )
    return hashlib.sha256(repr(sorted(entries)).encode()).hexdigest()


def extract_archive(source: Path, target: Path, *, code=False) -> None:
    target = target.resolve()
    if target.exists() and any(target.iterdir()):
        raise ValueError("Chỉ giải nén vào thư mục mới.")
    target.mkdir(parents=True, exist_ok=True)
    limit = 128 * 1024**2 if code else 8 * 1024**3
    seen = set()
    with ZipFile(source) as archive:
        entries = archive.infolist()
        if len(entries) > 20000 or sum(i.file_size for i in entries) > limit:
            raise ValueError("Gói vượt giới hạn dung lượng giải nén.")
        if (
            shutil.disk_usage(target).free
            < sum(i.file_size for i in entries) + 256 * 1024**2
        ):
            raise ValueError("Ổ đĩa cần thêm dung lượng trống để giải nén gói.")
        for info in entries:
            name = info.filename.replace("\\", "/")
            parts = name.rstrip("/").split("/")
            if info.orig_filename != info.filename or any(
                not p
                or p in {".", ".."}
                or p.endswith((".", " "))
                or ":" in p
                or any(ord(c) < 32 for c in p)
                or re.match(
                    r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", p, re.IGNORECASE
                )
                for p in parts
            ):
                raise ValueError("Đường dẫn trong ZIP không hợp lệ.")
            mode = info.external_attr >> 16
            if info.flag_bits & 1 or stat.S_IFMT(mode) not in {
                0,
                stat.S_IFREG,
                stat.S_IFDIR,
            }:
                raise ValueError("ZIP chứa liên kết hoặc tệp đặc biệt.")
            normalized = unicodedata.normalize("NFC", name.rstrip("/")).casefold()
            if normalized in seen:
                raise ValueError("ZIP chứa tên tệp trùng nhau.")
            seen.add(normalized)
            relative = PurePosixPath(*parts)
            if not code and relative.suffix.lower() in EXECUTABLE:
                raise ValueError("Gói draft chứa tệp thực thi.")
            if info.file_size > (
                30_000_000 if code else 2 * 1024**3
            ) or info.file_size > max(1024**2, info.compress_size * 1000):
                raise ValueError("Tệp trong ZIP vượt giới hạn.")
            destination = target.joinpath(*parts)
            if not destination.resolve().is_relative_to(target):
                raise ValueError("Đường dẫn vượt thư mục giải nén.")
            if info.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, destination.open("xb") as out:
                count = 0
                while chunk := src.read(1024**2):
                    count += len(chunk)
                    if count > info.file_size:
                        raise ValueError("Dung lượng tệp ZIP không khớp.")
                    out.write(chunk)
                if count != info.file_size:
                    raise ValueError("Gói ZIP chưa hoàn chỉnh.")
