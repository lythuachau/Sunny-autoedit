from __future__ import annotations

import hashlib
import os
import time
from contextlib import ExitStack, contextmanager
from functools import wraps
from pathlib import Path


@contextmanager
def file_lock(path: Path, *, shared: bool = False, timeout: float = 0):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        if path.stat().st_size == 0:
            stream.write(b"0")
            stream.flush()
        if os.name == "nt":
            import ctypes
            import msvcrt
            from ctypes import wintypes

            class Overlapped(ctypes.Structure):
                _fields_ = [
                    ("Internal", ctypes.c_size_t),
                    ("InternalHigh", ctypes.c_size_t),
                    ("Offset", wintypes.DWORD),
                    ("OffsetHigh", wintypes.DWORD),
                    ("hEvent", wintypes.HANDLE),
                ]

            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.LockFileEx.argtypes = [
                wintypes.HANDLE,
                wintypes.DWORD,
                wintypes.DWORD,
                wintypes.DWORD,
                wintypes.DWORD,
                ctypes.POINTER(Overlapped),
            ]
            kernel.LockFileEx.restype = wintypes.BOOL
            kernel.UnlockFileEx.argtypes = [
                wintypes.HANDLE,
                wintypes.DWORD,
                wintypes.DWORD,
                wintypes.DWORD,
                ctypes.POINTER(Overlapped),
            ]
            kernel.UnlockFileEx.restype = wintypes.BOOL
            handle = msvcrt.get_osfhandle(stream.fileno())
            overlapped = Overlapped()

            def acquire():
                if not kernel.LockFileEx(
                    handle,
                    1 | (0 if shared else 2),
                    0,
                    1,
                    0,
                    ctypes.byref(overlapped),
                ):
                    error = ctypes.get_last_error()
                    if error not in {32, 33}:
                        raise ctypes.WinError(error)
                    return False
                return True

            def release():
                if not kernel.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(overlapped)):
                    raise ctypes.WinError(ctypes.get_last_error())
        else:
            import errno
            import fcntl

            def acquire():
                try:
                    fcntl.flock(
                        stream.fileno(),
                        (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB,
                    )
                    return True
                except OSError as exc:
                    if exc.errno not in {errno.EACCES, errno.EAGAIN}:
                        raise
                    return False

            def release():
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)

        deadline = time.monotonic() + timeout
        while not acquire():
            if time.monotonic() >= deadline:
                raise ValueError(
                    "Thao tác trên cùng dữ liệu đang chạy ở máy khác. Hãy thử lại sau."
                )
            time.sleep(min(0.05, max(0, deadline - time.monotonic())))
        try:
            yield
        finally:
            release()


def workflow_lock(root: Path, *, shared: bool = False):
    return file_lock(root / "02_DANH_MỤC" / ".editor-workflow.lock", shared=shared)


@contextmanager
def content_build_lock(root: Path, content_ids):
    with workflow_lock(root, shared=True), ExitStack() as locks:
        for content_id in sorted(set(content_ids)):
            key = hashlib.sha256(str(content_id).encode()).hexdigest()
            locks.enter_context(
                file_lock(root / "02_DANH_MỤC" / ".editor-build-locks" / f"{key}.lock")
            )
        yield


def project_operation(method):
    @wraps(method)
    def run(self, data, *args, **kwargs):
        from datetime import datetime

        from .project import LOCAL_ZONE, ProjectT

        project = ProjectT(data.get("project_root") or self.default_project_root)
        if method.__name__ != "auto_build_capcut":
            with workflow_lock(project.root):
                return method(self, data, *args, **kwargs)
        with workflow_lock(project.root, shared=True):
            selected = data.get("content_ids")
            if not selected:
                day = (
                    data.get("production_date")
                    or datetime.now(LOCAL_ZONE).date().isoformat()
                )
                selected = [
                    packet["content_id"]
                    for packet in project.contents()
                    if packet.get("production_date") == day
                    and packet.get("has_audio", True)
                ]
            with content_build_lock(project.root, selected):
                return method(self, data | {"content_ids": selected}, *args, **kwargs)

    return run


def tree_revision(folder: Path) -> str:
    folder = folder.resolve(strict=True)
    entries = []

    def walk_error(error):
        raise error

    for directory, subdirs, files in folder.walk(
        follow_symlinks=False, on_error=walk_error
    ):
        for name in subdirs + files:
            path = directory / name
            if path.is_symlink() or path.is_junction():
                raise ValueError(
                    "Gói dự án chứa liên kết; chỉ dùng tệp thật trong thư mục dự án."
                )
        for name in files:
            if name.endswith((".lock", ".tmp")) or name == "draft_lock":
                continue
            path = directory / name
            stat = path.stat()
            digest = (
                hashlib.sha256(path.read_bytes()).hexdigest()
                if path.suffix.lower() == ".json"
                else ""
            )
            entries.append(
                (
                    path.relative_to(folder).as_posix(),
                    stat.st_size,
                    stat.st_mtime_ns,
                    digest,
                )
            )
    return hashlib.sha256(repr(sorted(entries)).encode()).hexdigest()
