from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from draft_ai_agent.draft_store import DraftStore
from sunny_workstation.common import is_empty_optional_draft_json

from .editor_operations import file_lock, tree_revision
from .project import LOCAL_ZONE
from .validation import content_fingerprint

PORTABLE_ROOT = "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##"
_LINKABLE_MEDIA_EXTS = {
    ".mp4",
    ".mov",
    ".mkv",
    ".avi",
    ".webm",
    ".m4v",
    ".mp3",
    ".wav",
    ".aac",
    ".m4a",
    ".flac",
    ".ogg",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".ttf",
    ".otf",
}


def _copy_or_link_file(src: str | Path, dst: str | Path) -> str:
    src_p, dst_p = Path(src), Path(dst)
    if src_p.suffix.casefold() in _LINKABLE_MEDIA_EXTS:
        try:
            os.link(src_p, dst_p)
            return str(dst_p)
        except OSError:
            pass
    shutil.copy2(src_p, dst_p)
    return str(dst_p)


def _tree_revision_with_known_json(
    folder: Path, known_json_hashes: dict[str, str] | None = None
) -> str:
    if not known_json_hashes:
        return tree_revision(folder)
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
            rel = path.relative_to(folder).as_posix()
            stat = path.stat()
            if path.suffix.lower() == ".json":
                digest = known_json_hashes.get(rel)
                if digest is None:
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
            else:
                digest = ""
            entries.append((rel, stat.st_size, stat.st_mtime_ns, digest))
    return hashlib.sha256(repr(sorted(entries)).encode()).hexdigest()


def prepare_draft_copy(
    stage: Path,
    source: Path,
    destination: Path,
    *,
    portable: bool,
    display_name: str = "",
    new_identity: bool = False,
) -> None:
    store = DraftStore()
    source_values = {
        str(source),
        source.as_posix(),
        str(source).replace("\\", "/"),
    }
    target_value = str(destination)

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
        try:
            value = store.read_json(path)
        except (OSError, json.JSONDecodeError, ValueError):
            continue
        rewritten, changed = store._rewrite_value(
            deepcopy(value), source_values, target_value
        )
        rewritten = rewrite(rewritten)
        if rewritten != value or changed:
            store.write_json_atomic(path, rewritten)
    _, content = store.load(stage)
    if new_identity:
        if (stage / "Timelines" / "project.json").is_file():
            store.refresh_clone_identity(stage, content)
        else:
            content["id"] = str(uuid4()).upper()
    content["path"] = str(destination)
    if display_name:
        content["name"] = display_name
    store.synchronize_after_edit(stage, content, display_name=display_name or None)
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
    expected_source_revision: str | None = None,
    portable: bool = True,
    display_name: str = "",
    new_identity: bool = False,
    prepare_media: Callable[[Path], None] | None = None,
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
        if (
            expected_source_revision is not None
            and source_revision != expected_source_revision
        ):
            raise ValueError("Bản nguồn đã thay đổi kể từ lúc xác nhận; xem trước lại.")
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
        known_json_hashes: dict[str, str] | None = None
        draft_fp = ""
        try:
            if portable and prepare_media is None:
                with tempfile.TemporaryDirectory(prefix="sunny_json_prep_") as tmp_dir:
                    local_json_stage = Path(tmp_dir) / "draft"
                    local_json_stage.mkdir(parents=True, exist_ok=True)
                    stage.mkdir(parents=True, exist_ok=True)
                    media_transfers: list[tuple[Path, Path]] = []
                    for directory, subdirs, files in source.walk(follow_symlinks=False):
                        rel_dir = directory.relative_to(source)
                        if rel_dir != Path("."):
                            (local_json_stage / rel_dir).mkdir(parents=True, exist_ok=True)
                        for name in files:
                            if name.endswith((".lock", ".tmp")) or name == "draft_lock":
                                continue
                            src_file = directory / name
                            rel_file = rel_dir / name if rel_dir != Path(".") else Path(name)
                            if src_file.suffix.lower() in {".json", ".bak"}:
                                shutil.copy2(src_file, local_json_stage / rel_file)
                            else:
                                media_transfers.append((src_file, stage / rel_file))
                    if tree_revision(source) != source_revision:
                        raise ValueError(
                            "CapCut đang thay đổi dự án. Lưu và đóng dự án rồi thử lại."
                        )
                    prepare_draft_copy(
                        local_json_stage,
                        source,
                        destination,
                        portable=portable,
                        display_name=display_name,
                        new_identity=new_identity,
                    )
                    _, staged_content = DraftStore().load(local_json_stage)
                    draft_fp = content_fingerprint(staged_content)
                    known_json_hashes = {}
                    json_transfers: list[tuple[Path, Path]] = []
                    for directory, _, files in local_json_stage.walk(follow_symlinks=False):
                        rel_dir = directory.relative_to(local_json_stage)
                        if rel_dir != Path("."):
                            (stage / rel_dir).mkdir(parents=True, exist_ok=True)
                        for name in files:
                            src_j = directory / name
                            rel_j = (rel_dir / name if rel_dir != Path(".") else Path(name)).as_posix()
                            if src_j.suffix.lower() == ".json":
                                known_json_hashes[rel_j] = hashlib.sha256(src_j.read_bytes()).hexdigest()
                            json_transfers.append((src_j, stage / rel_j))
                    for src_j, dst_j in json_transfers:
                        shutil.copy2(src_j, dst_j)
                    if media_transfers:
                        for _, dst_m in media_transfers:
                            dst_m.parent.mkdir(parents=True, exist_ok=True)
                        with ThreadPoolExecutor(max_workers=4) as pool:
                            list(
                                pool.map(
                                    lambda pair: _copy_or_link_file(pair[0], pair[1]),
                                    media_transfers,
                                )
                            )
            else:
                shutil.copytree(
                    source,
                    stage,
                    ignore=shutil.ignore_patterns("*.lock", "draft_lock", "*.tmp"),
                    copy_function=_copy_or_link_file,
                )
                if tree_revision(source) != source_revision:
                    raise ValueError(
                        "CapCut đang thay đổi dự án. Lưu và đóng dự án rồi thử lại."
                    )
                prepare_draft_copy(
                    stage,
                    source,
                    destination,
                    portable=portable,
                    display_name=display_name,
                    new_identity=new_identity,
                )
                if prepare_media is not None:
                    prepare_media(stage)
                _, staged_content = DraftStore().load(stage)
                draft_fp = content_fingerprint(staged_content)
            if (
                expected_source_revision is not None
                and tree_revision(source) != source_revision
            ):
                raise ValueError("Bản nguồn đã đổi lúc chuẩn bị; giữ nguyên bản NAS.")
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
            revision = _tree_revision_with_known_json(destination, known_json_hashes)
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
            "draft_fingerprint": draft_fp,
        }
