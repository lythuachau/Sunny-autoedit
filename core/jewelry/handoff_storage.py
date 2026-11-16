from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from draft_ai_agent.draft_store import DraftStore
from sunny_workstation.common import is_empty_optional_draft_json

from .editor_operations import file_lock, tree_revision
from .project import LOCAL_ZONE

PORTABLE_ROOT = "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##"


def prepare_draft_copy(
    stage: Path, source: Path, destination: Path, *, portable: bool
) -> None:
    store = DraftStore()
    store._rewrite_internal_paths(stage, source, destination)

    def rewrite(value):
        if isinstance(value, dict):
            return {key: rewrite(item) for key, item in value.items()}
        if isinstance(value, list):
            return [rewrite(item) for item in value]
        if not isinstance(value, str):
            return value
        text = value.replace("\\", "/")
        if not portable and text.startswith(PORTABLE_ROOT + "/"):
            return destination.as_posix() + text[len(PORTABLE_ROOT) :]
        if portable:
            prefix = destination.as_posix().rstrip("/") + "/"
            if text.startswith(prefix) and text[len(prefix) :].startswith(
                ("Resources/", "subdraft/")
            ):
                return PORTABLE_ROOT + "/" + text[len(prefix) :]
        return value

    for path in stage.rglob("*.json"):
        if is_empty_optional_draft_json(path, stage):
            continue
        if path.stat().st_size > 30_000_000:
            raise ValueError(
                "Tệp JSON trong gói draft vượt 30 MB; kiểm tra lại gói dự án."
            )
        value = store.read_json(path)
        changed = rewrite(value)
        if changed != value:
            store.write_json_atomic(path, changed)
    _, content = store.load(stage)
    content["path"] = str(destination)
    store.synchronize_after_edit(stage, content)
    meta_path = stage / "draft_meta_info.json"
    if meta_path.is_file():
        meta = store.read_json(meta_path)
        meta.update(
            draft_fold_path=destination.as_posix(),
            draft_root_path=str(destination.parent),
            draft_name=str(content.get("name") or destination.name),
        )
        store.write_json_atomic(meta_path, meta)


def _remove_owned_stage(stage: Path, parent: Path) -> None:
    target = stage.resolve()
    if not target.is_relative_to(parent.resolve()) or ".incoming_" not in target.name:
        raise ValueError("Thư mục tạm nằm ngoài phạm vi bàn giao.")
    if target.exists():
        shutil.rmtree(target)


def publish_draft_copy(
    source: Path,
    destination: Path,
    *,
    expected_revision: str | None = None,
    portable: bool = True,
) -> dict:
    if (
        source.is_symlink()
        or source.is_junction()
        or destination.is_symlink()
        or destination.is_junction()
    ):
        raise ValueError("Bàn giao cần thư mục thật, không dùng liên kết.")
    source = source.resolve(strict=True)
    destination = destination.resolve()
    if source != destination and destination.is_relative_to(source):
        raise ValueError("Thư mục bàn giao không được nằm bên trong thư mục nguồn.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with file_lock(destination.parent / f".{destination.name}.handoff.lock"):
        source_revision = tree_revision(source)
        previous_revision = tree_revision(destination) if destination.exists() else ""
        expected = (
            source_revision
            if source == destination and expected_revision is None
            else expected_revision
        )
        if expected is None and previous_revision:
            raise ValueError(
                "Đích đã có bản dựng; cần xem trước và xác nhận phiên bản trước khi thay thế."
            )
        if expected is not None and expected != previous_revision:
            raise ValueError(
                "Bản NAS đã thay đổi. Tải lại thông tin bàn giao trước khi gửi bản sửa."
            )
        stage = destination.parent / f".{destination.name}.incoming_{uuid4().hex}"
        backup = None
        published = False
        try:
            shutil.copytree(
                source,
                stage,
                ignore=shutil.ignore_patterns("*.lock", "draft_lock", "*.tmp"),
            )
            if tree_revision(source) != source_revision:
                raise ValueError(
                    "CapCut đang thay đổi dự án. Lưu và đóng dự án rồi thử lại."
                )
            prepare_draft_copy(stage, source, destination, portable=portable)
            if (
                tree_revision(destination) if destination.exists() else ""
            ) != previous_revision:
                raise ValueError(
                    "Bản NAS vừa thay đổi; giữ nguyên bản hiện tại, chưa ghi đè."
                )
            if destination.exists():
                versions = destination.parent / "_VERSIONS"
                versions.mkdir(exist_ok=True)
                stamp = datetime.now(LOCAL_ZONE).strftime("%Y%m%d_%H%M%S")
                backup = versions / f"{destination.name}_{stamp}_{uuid4().hex[:8]}"
                destination.rename(backup)
            stage.replace(destination)
            published = True
            revision = tree_revision(destination)
        except (OSError, ValueError, shutil.Error, json.JSONDecodeError) as error:
            if backup is not None:
                try:
                    if destination.exists():
                        destination.rename(
                            destination.parent
                            / f".{destination.name}.interrupted_{uuid4().hex}"
                        )
                    backup.replace(destination)
                except OSError:
                    raise OSError(
                        f"Bàn giao bị gián đoạn. Bản trước vẫn được giữ tại {backup}; chưa xác nhận thành công."
                    ) from error
            elif published and destination.exists():
                destination.rename(
                    destination.parent
                    / f".{destination.name}.interrupted_{uuid4().hex}"
                )
            _remove_owned_stage(stage, destination.parent)
            raise
        return {
            "draft_name": destination.name,
            "source_path": str(source),
            "destination_path": str(destination),
            "revision": revision,
            "previous_revision": previous_revision,
            "backup_path": str(backup) if backup else "",
        }
