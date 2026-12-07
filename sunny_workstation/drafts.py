from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_STORED, ZipFile

from .common import (
    EXECUTABLE,
    MANIFEST,
    MEDIA,
    PORTABLE,
    atomic_json,
    digest,
    extract_archive,
    is_empty_optional_draft_json,
    read_json,
    revision,
    safe_files,
)
from .environment import capcut_running, drafts_root


class DraftTransfers:
    def __init__(self, home: Path, config: dict, transport, progress):
        self.home, self.config, self.transport, self.progress = (
            home,
            config,
            transport,
            progress,
        )
        self.temp = home / "transfers"
        self.temp.mkdir(exist_ok=True)
        self.registry = home / "drafts.json"

    def receive(self, task: dict):
        if capcut_running():
            raise ValueError(
                "Lưu và đóng CapCut trên PC này trước khi nhận draft; giữ nguyên các bản đang chỉnh."
            )
        stage = self.temp / uuid4().hex
        stage.mkdir()
        try:
            archive = stage / "draft.zip"
            self.transport.download(
                f"/v1/files/{task['id']}", archive, progress=self.progress
            )
            extract_archive(archive, stage / "unpacked")
            markers = list((stage / "unpacked").rglob(MANIFEST))
            if len(markers) != 1:
                raise ValueError("Gói cần đúng một mã liên kết draft.")
            source = markers[0].parent
            marker = read_json(markers[0])
            job_id = task["payload"]["job_id"]
            if not isinstance(job_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", job_id):
                raise ValueError("Mã hồ sơ job_id không hợp lệ.")
            raw_download_id = marker.get("download_id")
            if not isinstance(raw_download_id, str) or not re.fullmatch(
                r"[A-Za-z0-9_-]+", raw_download_id
            ):
                raise ValueError("Mã download_id trong gói draft không hợp lệ.")
            if (
                marker.get("job_id") != job_id
                or not (source / "draft_content.json").is_file()
            ):
                raise ValueError("Gói draft khác hồ sơ đã chọn.")
            root = drafts_root(self.config).resolve()
            root.mkdir(parents=True, exist_ok=True)
            name = "SUNNY_" + job_id[:12] + "_" + raw_download_id[:12]
            raw_dest = root / name
            if raw_dest.is_symlink() or (
                hasattr(raw_dest, "is_junction") and raw_dest.is_junction()
            ):
                raise ValueError("Thư mục nhận draft là liên kết không hợp lệ.")
            destination = raw_dest.resolve()
            if destination.parent != root:
                raise ValueError("Đường dẫn nhận draft vượt ngoài thư mục CapCut.")
            if destination.exists():
                if (
                    read_json(destination / MANIFEST, {}).get("download_id")
                    != marker["download_id"]
                ):
                    raise ValueError("Thư mục đã có dữ liệu khác; giữ nguyên bản PC.")
            else:
                required = sum(p.stat().st_size for p in safe_files(source))
                if shutil.disk_usage(root).free < required + 256 * 1024**2:
                    raise ValueError("Ổ chứa draft CapCut cần thêm dung lượng trống.")
                self._local_paths(source, destination)
                staging = root / (".sunny-incoming-" + uuid4().hex)
                try:
                    shutil.copytree(source, staging)
                    staging.rename(destination)
                finally:
                    if staging.exists() and staging.resolve().parent == root.resolve():
                        shutil.rmtree(staging)
            registry = read_json(self.registry, {})
            registry[job_id] = {
                "path": str(destination),
                "download_id": marker["download_id"],
            }
            atomic_json(self.registry, registry)
            return {
                "message": "Đã nhận draft và media vào CapCut PC này. Bản có sẵn được giữ nguyên.",
                "path": str(destination),
            }
        finally:
            self._clean(stage)

    @staticmethod
    def _local_paths(source: Path, destination: Path):
        def rewrite(value):
            if isinstance(value, dict):
                return {k: rewrite(v) for k, v in value.items()}
            if isinstance(value, list):
                return [rewrite(v) for v in value]
            if isinstance(value, str) and value.replace("\\", "/").startswith(
                PORTABLE + "/"
            ):
                relative = value.replace("\\", "/")[len(PORTABLE) + 1 :]
                if (
                    not (source / relative).resolve().is_relative_to(source.resolve())
                    or not (source / relative).is_file()
                ):
                    raise ValueError("Draft còn thiếu media trong gói tải về.")
                return destination.as_posix() + "/" + relative
            return value

        for file in source.rglob("*.json"):
            if file.name == MANIFEST or is_empty_optional_draft_json(file, source):
                continue
            value = rewrite(read_json(file))
            if file.name == "draft_content.json":
                value["path"] = str(destination)
            if file.name == "draft_meta_info.json":
                value.update(
                    draft_fold_path=destination.as_posix(),
                    draft_root_path=destination.parent.as_posix(),
                    draft_name=destination.name,
                )
            atomic_json(file, value)

    def _selected(self, job_id):
        entry = read_json(self.registry, {}).get(job_id)
        if not entry:
            raise ValueError(
                "PC này chưa nhận hồ sơ. Nhận draft trước hoặc dùng Gửi ZIP bản sửa."
            )
        path = Path(entry["path"])
        root = drafts_root(self.config)
        if (
            path.is_symlink()
            or (hasattr(path, "is_junction") and path.is_junction())
            or not path.resolve().is_relative_to(root)
            or not path.is_dir()
        ):
            raise ValueError(
                "Thư mục draft đã đổi vị trí; kiểm tra bản PC trước khi gửi."
            )
        if read_json(path / MANIFEST, {}).get("job_id") != job_id:
            raise ValueError("Mã liên kết draft đã thay đổi; giữ nguyên NAS.")
        return path

    def send(self, task: dict):
        if capcut_running():
            raise ValueError(
                "Lưu và đóng CapCut trước khi gửi bản sửa để đảm bảo timeline và media đã ghi xong."
            )
        source = self._selected(task["payload"]["job_id"])
        before = revision(source)
        stage = self.temp / uuid4().hex
        stage.mkdir()
        try:
            snapshot = stage / source.name
            shutil.copytree(
                source,
                snapshot,
                ignore=shutil.ignore_patterns("*.lock", "*.tmp", "draft_lock"),
            )
            self._bundle(snapshot, source)
            if revision(source) != before:
                raise ValueError("Draft đang thay đổi; lưu và đóng dự án rồi gửi lại.")
            archive_path = stage / "handoff.zip"
            total = 0
            with ZipFile(archive_path, "x", compression=ZIP_STORED) as archive:
                for file in safe_files(snapshot):
                    if file.suffix.lower() in EXECUTABLE:
                        raise ValueError(
                            "Draft chứa tệp thực thi; bỏ tệp không phải media khỏi gói trước khi gửi."
                        )
                    total += file.stat().st_size
                    if total > 8 * 1024**3:
                        raise ValueError("Gói draft vượt 8 GB. Giữ nguyên NAS.")
                    archive.write(
                        file, source.name + "/" + file.relative_to(snapshot).as_posix()
                    )
            result = self.transport.upload(
                f"/v1/uploads/{task['id']}", archive_path, progress=self.progress
            )
            return {"message": result["message"], "path": str(source)}
        finally:
            self._clean(stage)

    @staticmethod
    def _bundle(snapshot: Path, source: Path):
        def rewrite(value, key=""):
            if isinstance(value, dict):
                return {k: rewrite(v, k) for k, v in value.items()}
            if isinstance(value, list):
                return [rewrite(v, key) for v in value]
            if (
                not isinstance(value, str)
                or key not in {"path", "file_path", "source_path", "material_path"}
                or Path(value).suffix.lower() not in MEDIA
            ):
                return value
            text = value.replace("\\", "/")
            if text.startswith(PORTABLE + "/"):
                relative = text[len(PORTABLE) + 1 :]
                if (
                    not (snapshot / relative)
                    .resolve()
                    .is_relative_to(snapshot.resolve())
                    or not (snapshot / relative).is_file()
                ):
                    raise ValueError("Thiếu media: " + Path(relative).name)
                return text
            path = Path(value)
            if not path.is_absolute():
                path = source / path
            path = path.resolve(strict=True)
            if path.is_relative_to(source.resolve()):
                return PORTABLE + "/" + path.relative_to(source.resolve()).as_posix()
            if not path.is_file():
                raise ValueError("Thiếu media: " + path.name)
            sha = digest(path)
            relative = Path("Resources/portable") / sha[:16] / path.name
            target = snapshot / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copy2(path, target)
            if digest(target) != sha:
                raise ValueError("Media đang thay đổi; gửi lại sau khi lưu.")
            return PORTABLE + "/" + relative.as_posix()

        for file in list(snapshot.rglob("*.json")):
            if file.name != MANIFEST and not is_empty_optional_draft_json(
                file, snapshot
            ):
                atomic_json(file, rewrite(read_json(file)))

    def accept_receipt(self, receipt: dict):
        try:
            path = self._selected(receipt["manifest"]["job_id"])
            current = read_json(path / MANIFEST)
            if current.get("download_id") == receipt["previous_download_id"]:
                atomic_json(path / MANIFEST, receipt["manifest"])
        except (ValueError, OSError, KeyError, json.JSONDecodeError):
            return False
        return True

    def _clean(self, path: Path):
        if (
            path.exists()
            and path.resolve().parent == self.temp.resolve()
            and len(path.name) == 32
        ):
            shutil.rmtree(path)
