from __future__ import annotations

import hashlib
import os
from contextlib import contextmanager
from functools import wraps
from pathlib import Path


@contextmanager
def file_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        if path.stat().st_size == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError(
                "Máy chủ đang xử lý thao tác khác trên cùng dự án. Hãy chờ hoàn tất."
            ) from None
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def workflow_lock(root: Path):
    return file_lock(root / "02_DANH_MỤC" / ".editor-workflow.lock")


def project_operation(method):
    @wraps(method)
    def run(self, data, *args, **kwargs):
        from .project import ProjectT

        project = ProjectT(data.get("project_root") or self.default_project_root)
        with workflow_lock(project.root):
            return method(self, data, *args, **kwargs)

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
