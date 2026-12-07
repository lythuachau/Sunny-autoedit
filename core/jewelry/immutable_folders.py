from __future__ import annotations

import os
import re
from pathlib import Path
from uuid import uuid4


class FolderConflict(ValueError):
    pass


class FolderInvalid(ValueError):
    pass


class FolderUnavailable(OSError):
    pass


class ImmutableFolders:
    def __init__(self, base: Path, namespace: str):
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,39}", namespace):
            raise FolderInvalid("Namespace lưu trữ chưa hợp lệ.")
        self.base = base.absolute()
        self.root = self.base / namespace

    def checked_path(self, path: Path) -> Path:
        if not path.is_relative_to(self.base):
            raise FolderInvalid("Đường dẫn nằm ngoài vùng đã chọn.")
        current = self.base
        for part in path.relative_to(self.base).parts:
            current = current / part
            if current.is_symlink() or current.is_junction():
                raise FolderInvalid("Kho thử không nhận liên kết thư mục/tệp.")
        if not path.resolve().is_relative_to(self.base.resolve(strict=True)):
            raise FolderInvalid("Đường dẫn đã đổi vùng lưu.")
        return path

    def _publish_directory(
        self, target: Path, payload: list[tuple[str, bytes]]
    ) -> None:
        if not payload or len({name for name, _ in payload}) != len(payload):
            raise FolderInvalid("Gói công bố cần tên tệp duy nhất.")
        if any(
            not name or Path(name).name != name or name in {".", ".."}
            for name, _ in payload
        ):
            raise FolderInvalid("Tên tệp công bố chưa hợp lệ.")
        stage = None
        created = []
        try:
            self.base.mkdir(parents=True, exist_ok=True)
            self.checked_path(target.parent).mkdir(parents=True, exist_ok=True)
            pending = self.checked_path(self.root / ".pending")
            pending.mkdir(parents=True, exist_ok=True)
            stage = self.checked_path(pending / uuid4().hex[:16])
            stage.mkdir()
            for name, data in payload:
                path = stage / name
                created.append(path)
                with path.open("xb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
            self.checked_path(target)
            if target.exists():
                raise FolderConflict("Phiên bản đã có; cần đọc lại trước khi ghi.")
            try:
                # Non-empty committed directories are never overwritten by rename.
                os.rename(stage, target)
            except OSError:
                if target.exists():
                    raise FolderConflict(
                        "Phiên bản đã có; cần đọc lại trước khi ghi."
                    ) from None
                raise
        except OSError:
            raise FolderUnavailable(
                "Chưa xác minh được công bố; không tự thực hiện lại."
            ) from None
        finally:
            if stage is not None:
                for path in created:
                    try:
                        self.checked_path(path).unlink(missing_ok=True)
                    except OSError:
                        pass
                try:
                    self.checked_path(stage).rmdir()
                except OSError:
                    pass
