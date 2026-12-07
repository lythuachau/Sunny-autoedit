from __future__ import annotations

import json
import re
import shutil
import sqlite3
import stat
import unicodedata
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path, PurePosixPath
from uuid import uuid4
from zipfile import ZIP_STORED, ZipFile

from pydantic import Field, model_validator

from draft_ai_agent.draft_store import DraftStore
from sunny_workstation.common import is_empty_optional_draft_json

from .capcut_env import archive_superseded_draft, default_capcut_drafts_dir
from .editor_operations import tree_revision, workflow_lock
from .handoff_storage import PORTABLE_ROOT, prepare_draft_copy, publish_draft_copy
from .media import file_hash
from .project import LOCAL_ZONE, ProjectModel, ProjectT, atomic_json, fingerprint
from .validation import draft_fingerprint

MANIFEST = "SUNNY_HANDOFF.json"
MEDIA_SUFFIXES = {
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
UNSAFE_SUFFIXES = {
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
READY_STATES = {"pc_review", "ready_wait_export", "export_requested", "exported"}


class HandoffCommand(ProjectModel):
    project_root: str = Field(default="", max_length=1000)
    production_date: str = Field(default="", max_length=10)
    job_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")
    upload_id: str = Field(default="", pattern=r"^(?:[0-9a-f]{32})?$")
    confirmation_key: str = Field(default="", pattern=r"^(?:[0-9a-f]{32})?$")
    workspace_context: str = Field(default="", pattern=r"^(?:[0-9a-f]{64})?$")
    workspace_revision: int | None = Field(default=None, ge=0, strict=True)

    @model_validator(mode="after")
    def check_workspace(self):
        if bool(self.workspace_context) != (self.workspace_revision is not None):
            raise ValueError("Thiếu mã hoặc phiên bản Bài dựng.")
        if self.workspace_context and self.upload_id:
            raise ValueError("Chọn đúng một nguồn bàn giao.")
        return self


class HandoffService:
    def __init__(self, studio):
        self.studio = studio
        self.exports = studio.store_root / "handoff_exports"
        self.imports = studio.store_root / "handoff_imports"
        self.receipts = studio.store_root / "handoff_receipts"
        for folder in (self.exports, self.imports, self.receipts):
            folder.mkdir(exist_ok=True)

    def workbench_source(self, command: HandoffCommand):
        if not command.workspace_context:
            return nullcontext()
        revisions = getattr(self.studio, "draft_revisions", None)
        if self.studio.mode != "editor-local" or revisions is None:
            raise ValueError("Mở Bài dựng trên Editor của PC này để gửi bản đã sửa.")
        from .draft_revisions import RevisionCommand

        return revisions.handoff_source(
            command.job_id,
            RevisionCommand(
                context=command.workspace_context, revision=command.workspace_revision
            ),
        )

    def resolve_job(self, command: HandoffCommand, *, writable: bool = False):
        job = self.studio.jobs.get(command.job_id)
        request = self.studio.jobs.request(job.batch_id)
        root = command.project_root or (
            request.project_root
            if command.workspace_context
            else self.studio.default_project_root
        )
        project = ProjectT(root)
        if (
            not request.project_root
            or Path(request.project_root).resolve() != project.root
        ):
            raise ValueError("Dự án bàn giao không thuộc Project đang mở.")
        if writable and job.state not in READY_STATES:
            raise ValueError(
                "Bản dựng đã bị thay thế hoặc chưa hoàn tất; chỉ tải về để xem, không ghi đè bản NAS."
            )
        raw_path = (
            (job.verification or {}).get("nas_draft_path")
            or job.working_project_path
            or job.project_path
        )
        if not raw_path:
            raise ValueError("Chưa có thư mục draft NAS được xác nhận.")
        path = Path(raw_path).resolve()
        if not path.is_relative_to(project.delivery.resolve()) or not path.is_dir():
            raise ValueError(
                "Bản draft NAS không còn ở vị trí bàn giao. Kiểm tra phiên bản trước khi tiếp tục."
            )
        return project, job, path

    def package(self, data: dict) -> Path:
        command = HandoffCommand.model_validate(data)
        project, job, path = self.resolve_job(command)
        with workflow_lock(project.root):
            revision = tree_revision(path)
            cache_key = fingerprint([str(project.root), job.job_id, revision])
            target = self.exports / f"{cache_key}.zip"
            if target.is_file():
                return target
            _, content = DraftStore().load(path)
            manifest = {
                "version": 1,
                "download_id": uuid4().hex,
                "job_id": job.job_id,
                "project_tag": fingerprint(str(project.root)),
                "base_revision": revision,
                "draft_id": content.get("id"),
                "created_at": datetime.now(LOCAL_ZONE).isoformat(),
            }
            temporary = self.exports / f".{cache_key}_{uuid4().hex}.zip"
            stage = self.exports / f".package_{uuid4().hex}"
            try:
                shutil.copytree(
                    path,
                    stage,
                    ignore=shutil.ignore_patterns("*.lock", "draft_lock", "*.tmp"),
                )
                prepare_draft_copy(stage, path, path, portable=True)
                self._portable_media(stage, project, bundle=True)
                with ZipFile(temporary, "x", compression=ZIP_STORED) as archive:
                    for file in stage.rglob("*"):
                        if (
                            file.is_file()
                            and file.name != MANIFEST
                            and not file.name.endswith((".lock", ".tmp"))
                        ):
                            archive.write(
                                file,
                                PurePosixPath(
                                    path.name, file.relative_to(stage).as_posix()
                                ).as_posix(),
                            )
                    archive.writestr(
                        f"{path.name}/{MANIFEST}",
                        json.dumps(manifest, ensure_ascii=False),
                    )
                if tree_revision(path) != revision:
                    raise ValueError(
                        "Bản NAS đang thay đổi; thử tải lại sau khi hoàn tất bàn giao."
                    )
                atomic_json(self.exports / f"{manifest['download_id']}.json", manifest)
                temporary.replace(target)
            except (OSError, ValueError):
                temporary.unlink(missing_ok=True)
                raise
            finally:
                if (
                    stage.resolve().parent == self.exports.resolve()
                    and stage.name.startswith(".package_")
                    and stage.exists()
                ):
                    shutil.rmtree(stage)
            return target

    def _extract(self, upload_id: str) -> Path:
        source = self.studio.upload_staging / upload_id / "handoff.zip"
        if not source.is_file():
            raise ValueError("Gói tải lên không còn tồn tại; chọn lại ZIP bản sửa.")
        folder = self.imports / uuid4().hex
        folder.mkdir()
        try:
            return self._extract_into(source, folder)
        except Exception:
            if folder.resolve().parent == self.imports.resolve() and re.fullmatch(
                r"[0-9a-f]{32}", folder.name
            ):
                shutil.rmtree(folder)
            raise

    @staticmethod
    def _extract_into(source: Path, folder: Path) -> Path:
        with ZipFile(source) as archive:
            infos = archive.infolist()
            expanded = sum(info.file_size for info in infos)
            if len(infos) > 20000 or expanded > 8 * 1024**3:
                raise ValueError("Gói draft tối đa 20.000 tệp và 8 GB sau giải nén.")
            if shutil.disk_usage(folder).free < expanded * 2 + 256 * 1024**2:
                raise ValueError(
                    "Máy chủ chưa đủ dung lượng tạm để kiểm tra và giữ bản dự phòng."
                )
            names = set()
            for info in infos:
                name = unicodedata.normalize("NFC", info.filename.replace("\\", "/"))
                relative = PurePosixPath(name)
                raw_parts = name.rstrip("/").split("/")
                mode = stat.S_IFMT(info.external_attr >> 16)
                if (
                    relative.is_absolute()
                    or not relative.parts
                    or info.orig_filename != info.filename
                    or any(
                        not part
                        or part in {".", ".."}
                        or any(ord(c) < 32 for c in part)
                        or ":" in part
                        or part.endswith((".", " "))
                        or re.fullmatch(
                            r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", part
                        )
                        for part in raw_parts
                    )
                    or mode not in {0, stat.S_IFREG, stat.S_IFDIR}
                    or info.flag_bits & 1
                    or relative.suffix.casefold() in UNSAFE_SUFFIXES
                    or info.file_size > 2 * 1024**3
                    or info.file_size > max(1024**2, info.compress_size * 1000)
                ):
                    raise ValueError(
                        "ZIP có đường dẫn, liên kết, tệp thực thi hoặc dung lượng không hợp lệ."
                    )
                key = name.rstrip("/").casefold()
                if key in names:
                    raise ValueError(
                        "ZIP có đường dẫn trùng nhau; chưa nhận gói dự án."
                    )
                names.add(key)
                target = folder.joinpath(*relative.parts).resolve()
                if not target.is_relative_to(folder.resolve()):
                    raise ValueError("Tệp ZIP nằm ngoài thư mục kiểm tra.")
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as src, target.open("xb") as dst:
                    written = 0
                    while chunk := src.read(1024**2):
                        written += len(chunk)
                        if written > info.file_size:
                            raise ValueError("Dung lượng tệp ZIP không khớp chỉ mục.")
                        dst.write(chunk)
                    if written != info.file_size:
                        raise ValueError("Tệp ZIP chưa đầy đủ; gửi lại bản gốc.")
        manifests = list(folder.rglob(MANIFEST))
        if len(manifests) != 1:
            raise ValueError(
                "Giữ SUNNY_HANDOFF.json trong gói draft đã tải từ tool, rồi nén lại đúng một thư mục dự án."
            )
        return manifests[0].parent

    def _portable_media(
        self,
        folder: Path,
        project: ProjectT,
        *,
        bundle: bool = False,
        workspace_destination: Path | None = None,
    ) -> None:
        files = {
            p.relative_to(folder).as_posix().casefold(): p.relative_to(
                folder
            ).as_posix()
            for p in folder.rglob("*")
            if p.is_file()
        }
        missing = []
        aliases = {}
        destination_prefix = ""
        if workspace_destination is not None:
            destination_prefix = workspace_destination.as_posix().rstrip("/") + "/"
            _, content = DraftStore().load(folder)
            aliases = {
                (kind, item["id"]): item["path"]
                for kind in ("audios", "videos")
                for item in content.get("materials", {}).get(kind, [])
                if isinstance(item, dict)
                and isinstance(item.get("id"), str)
                and isinstance(item.get("path"), str)
                and item["path"]
            }

        def bind_template_aliases(value):
            for kind in ("audios", "videos"):
                for item in value.get("materials", {}).get(kind, []):
                    if not isinstance(item, dict) or not isinstance(
                        item.get("id"), str
                    ):
                        continue
                    alias = item.get("path")
                    source = aliases.get((kind, item["id"]))
                    if not source or not isinstance(alias, str):
                        continue
                    relative = alias.replace("\\", "/")
                    if (
                        relative.startswith("materials/")
                        and relative.casefold() not in files
                        and PurePosixPath(relative).name.casefold()
                        == PurePosixPath(source.replace("\\", "/")).name.casefold()
                    ):
                        item["path"] = source

        def rewrite(value, key=""):
            if isinstance(value, dict):
                return {k: rewrite(v, k) for k, v in value.items()}
            if isinstance(value, list):
                return [rewrite(v, key) for v in value]
            if not isinstance(value, str) or key not in {
                "path",
                "file_path",
                "source_path",
                "material_path",
            }:
                return value
            text = value.replace("\\", "/")
            if PurePosixPath(text).suffix.casefold() not in MEDIA_SUFFIXES:
                return value
            if text.startswith(("https://", "http://", "data:")):
                raise ValueError(
                    "Gói draft còn media trực tuyến; tải và gom nguồn vào gói trước khi bàn giao."
                )
            if text.startswith(PORTABLE_ROOT + "/"):
                tail = text[len(PORTABLE_ROOT) + 1 :]
                candidates = (
                    [files[tail.casefold()]] if tail.casefold() in files else []
                )
            elif destination_prefix:
                relative = (
                    text[len(destination_prefix) :]
                    if text.casefold().startswith(destination_prefix.casefold())
                    else text.removeprefix("./")
                )
                candidates = (
                    [files[relative.casefold()]] if relative.casefold() in files else []
                )
            else:
                candidates = [
                    original
                    for relative, original in files.items()
                    if text.casefold().endswith("/" + relative)
                    or text.casefold() == relative
                ]
                candidates = [r for r in candidates if "/" in r]
            if len(candidates) == 1:
                return PORTABLE_ROOT + "/" + candidates[0]
            try:
                from .capcut_env import default_capcut_local_appdata

                existing = Path(value).resolve()
                capcut_root = default_capcut_local_appdata().resolve()
                allowed = (
                    existing.is_relative_to(project.root / "01_NGUỒN")
                    or existing.is_relative_to(project.root)
                )
                portable_ok = (
                    allowed
                    or existing.is_relative_to(self.studio.store_root)
                    or existing.is_relative_to(capcut_root)
                )
                if bundle and portable_ok and existing.is_file():
                    digest = file_hash(existing)
                    target = (
                        folder / "Resources" / "portable" / digest[:16] / existing.name
                    )
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if not target.exists():
                        shutil.copy2(existing, target)
                    if file_hash(target) != digest:
                        raise ValueError(
                            "Media đã thay đổi khi đóng gói; lưu dự án và thử tải lại."
                        )
                    return PORTABLE_ROOT + "/" + target.relative_to(folder).as_posix()
                if not bundle and allowed and existing.is_file():
                    return value
            except OSError:
                pass
            missing.append(PurePosixPath(text).name)
            return value

        for path in folder.rglob("*.json"):
            if path.name == MANIFEST or is_empty_optional_draft_json(path, folder):
                continue
            if path.stat().st_size > 30_000_000:
                raise ValueError("JSON dự án vượt 30 MB.")
            value = json.loads(path.read_text(encoding="utf-8-sig"))
            if (
                destination_prefix
                and path.name == "template.json"
                and "Timelines" in path.relative_to(folder).parts
                and isinstance(value, dict)
            ):
                bind_template_aliases(value)
            changed = rewrite(value)
            if changed != value:
                atomic_json(path, changed)
        if missing:
            raise ValueError(
                "Gói còn thiếu media: "
                + ", ".join(sorted(set(missing))[:8])
                + ". Gom đủ nguồn trong thư mục draft rồi gửi lại."
            )

    def preview(self, data: dict, scope: str, *, server_copy: bool = False) -> dict:
        command = HandoffCommand.model_validate(data)
        if command.workspace_context and not server_copy:
            raise ValueError("Chọn bàn giao từ Bài dựng trên PC này.")
        project, job, path = self.resolve_job(command, writable=True)
        revisions = getattr(self.studio, "draft_revisions", None)
        if (
            server_copy
            and not command.workspace_context
            and revisions
            and revisions.has_revision_history(job.job_id)
        ):
            raise ValueError("Mở Bài dựng và gửi đúng bản nháp đã mở trong CapCut.")
        project_guard = (
            nullcontext() if command.workspace_context else workflow_lock(project.root)
        )
        with self.workbench_source(command) as workbench, project_guard:
            revision = tree_revision(path)
            if server_copy:
                if (job.verification or {}).get("local_base_nas_revision") != revision:
                    if workbench:
                        raise ValueError(
                            "NAS đang có bản khác hoặc chưa có mốc đồng bộ; chưa gửi. Đối chiếu bản NAS trước khi tiếp tục."
                        )
                    raise ValueError(
                        "Bản máy chủ chưa có mốc đồng bộ hoặc đã cũ hơn NAS. Dùng gói draft mới và gửi ZIP bản sửa để đối chiếu đúng phiên bản."
                    )
                source = (
                    workbench
                    or Path(
                        (job.verification or {}).get("local_draft_path") or ""
                    ).resolve()
                )
                local_root = default_capcut_drafts_dir(create=False).resolve()
                if not source.is_relative_to(local_root) or not source.is_dir():
                    raise ValueError("Máy chủ chưa có bản PC của dự án này.")
            else:
                source = self._extract(command.upload_id)
                manifest = json.loads((source / MANIFEST).read_text(encoding="utf-8"))
                download_id = str(manifest.get("download_id") or "")
                if not re.fullmatch(r"[0-9a-f]{32}", download_id):
                    raise ValueError("Gói draft chưa có mã bàn giao hợp lệ.")
                receipt = json.loads(
                    (self.exports / f"{download_id}.json").read_text(encoding="utf-8")
                )
                if (
                    manifest != receipt
                    or receipt["job_id"] != job.job_id
                    or receipt["project_tag"] != fingerprint(str(project.root))
                ):
                    raise ValueError(
                        "Gói không thuộc bản dựng đã chọn; chưa thay đổi NAS."
                    )
                if receipt["base_revision"] != revision:
                    raise ValueError(
                        "NAS đã có phiên bản mới hơn gói này. Tải bản mới và đối chiếu thay đổi; chưa ghi đè."
                    )
                _, content = DraftStore().load(source)
                if content.get("id") != receipt["draft_id"]:
                    raise ValueError(
                        "ID draft khác bản tải về; kiểm tra lại đúng thư mục dự án."
                    )
                self._portable_media(source, project)
            _, content = DraftStore().load(source)
            binding = {
                "root": str(project.root),
                "job_id": job.job_id,
                "job_revision": job.revision,
                "source": str(source),
                "source_revision": tree_revision(source),
                "nas_revision": revision,
                "server_copy": server_copy and workbench is None,
                "workspace_context": command.workspace_context,
                "workspace_revision": command.workspace_revision,
            }
            key = self.studio.workflow_confirmations.issue(scope, "handoff", binding)
            return {
                "ok": True,
                "confirmation_key": key,
                "draft_name": path.name,
                "file_count": sum(p.is_file() for p in source.rglob("*")),
                "duration_seconds": round(int(content.get("duration", 0)) / 1e6, 2),
                "source_label": (
                    f"{source.name} · bản nháp {command.workspace_revision}"
                    if workbench
                    else "CapCut trên máy chủ"
                    if server_copy
                    else "Gói ZIP từ PC của anh"
                ),
                "source_name": source.name,
                "workspace_revision": command.workspace_revision,
                "message": "Bản NAS hiện tại sẽ được giữ trong _VERSIONS. Chỉ cập nhật sau khi kiểm tra gói hoàn tất.",
            }

    def apply(self, data: dict, scope: str) -> dict:
        command = HandoffCommand.model_validate(data)
        receipt_path = self.receipts / f"{command.confirmation_key}.json"
        if receipt_path.is_file():
            saved = json.loads(receipt_path.read_text(encoding="utf-8"))
            selected_root = command.project_root
            if not selected_root and command.workspace_context:
                saved_job = self.studio.jobs.get(command.job_id)
                selected_root = self.studio.jobs.request(
                    saved_job.batch_id
                ).project_root
            root = str(ProjectT(selected_root or self.studio.default_project_root).root)
            if (
                saved.get("scope") != fingerprint(scope)
                or saved.get("root") != root
                or saved["job_id"] != command.job_id
                or saved.get("workspace_context", "") != command.workspace_context
                or saved.get("workspace_revision") != command.workspace_revision
            ):
                raise ValueError("Biên nhận bàn giao thuộc thao tác khác.")
            self.recover_pending(root)
            return {
                "ok": True,
                "result": saved,
                "reused": True,
                "message": "Gói này đã được nhận trước đó. Không ghi thêm phiên bản trùng.",
            }
        binding = self.studio.workflow_confirmations.read(
            command.confirmation_key, scope, "handoff"
        )
        project, job, path = self.resolve_job(command, writable=True)
        if (
            binding["root"] != str(project.root)
            or binding["job_id"] != job.job_id
            or binding.get("workspace_context", "") != command.workspace_context
            or binding.get("workspace_revision") != command.workspace_revision
        ):
            raise ValueError("Xác nhận bàn giao thuộc dự án khác.")
        with self.workbench_source(command) as workbench, workflow_lock(project.root):
            job = self.studio.jobs.get(job.job_id)
            revisions = getattr(self.studio, "draft_revisions", None)
            if (
                binding["server_copy"]
                and revisions
                and revisions.has_revision_history(job.job_id)
            ):
                raise ValueError("Đã có bản nháp mới. Quay lại Bài dựng trước khi gửi.")
            source = Path(binding["source"])
            if (
                job.revision != binding["job_revision"]
                or (workbench is not None and workbench != source)
                or tree_revision(source) != binding["source_revision"]
                or tree_revision(path) != binding["nas_revision"]
            ):
                raise ValueError(
                    "Bản sửa hoặc trạng thái đã thay đổi; xem trước lại trước khi bàn giao."
                )
            _, content = DraftStore().load(source)
            draft_summary = {
                "duration_sec": round(int(content.get("duration", 0)) / 1e6, 2),
                "video_segment_count": sum(
                    len(track.get("segments", []))
                    for track in content["tracks"]
                    if isinstance(track, dict) and track.get("type") == "video"
                ),
            }
            handoff_source = (
                "workbench"
                if workbench
                else "server"
                if binding["server_copy"]
                else "lan_zip"
            )
            job = self.studio.jobs._update(
                job,
                "pc_review",
                "Đang nhận bản sửa; yêu cầu kiểm tra lại trước khi xuất",
                verification=job.verification
                | {
                    "pc_review_verified": False,
                    "export_request": "",
                    "review": None,
                    "handoff_pending_key": command.confirmation_key,
                    "handoff_source": handoff_source,
                },
            )
            try:

                def prepare_media(stage: Path) -> None:
                    self._portable_media(
                        stage, project, bundle=True, workspace_destination=path
                    )

                result = publish_draft_copy(
                    source,
                    path,
                    expected_revision=binding["nas_revision"],
                    expected_source_revision=binding["source_revision"],
                    portable=True,
                    prepare_media=prepare_media if workbench else None,
                )
            except (OSError, ValueError):
                self.studio.jobs._update(
                    job,
                    "pc_review",
                    "Bàn giao chưa hoàn tất; giữ bản NAS trước và kiểm tra lại",
                    verification=job.verification | {"handoff_pending_key": ""},
                )
                raise
            receipt = result | {
                "job_id": job.job_id,
                "timestamp": datetime.now(LOCAL_ZONE).isoformat(),
                "source": handoff_source,
                "source_name": source.name if workbench else "",
                "workspace_context": command.workspace_context,
                "workspace_revision": command.workspace_revision,
                "scope": fingerprint(scope),
                "root": str(project.root),
                "operation_id": command.confirmation_key,
                "server_copy": binding["server_copy"],
                "draft_summary": draft_summary,
            }
            atomic_json(receipt_path, receipt)
            self.studio.workflow_confirmations.consume(command.confirmation_key)
            warning = ""
            try:
                self._finish_receipt(job, receipt)
            except (OSError, ValueError, sqlite3.Error):
                warning = "NAS đã nhận gói; trạng thái tác vụ vừa đổi. Tải lại kết quả để đối chiếu biên nhận."
            wb = getattr(self.studio, "capcut_workbench", None) or getattr(
                self.studio, "workbench", None
            )
            if wb is not None and hasattr(wb, "invalidate_discovery_cache"):
                wb.invalidate_discovery_cache(str(project.root))
            return {
                "ok": True,
                "result": receipt,
                "message": warning
                or "Đã nhận bản sửa trên NAS và giữ nguyên phiên bản trước.",
            }

    def _finish_receipt(self, job, receipt):
        path = Path(receipt["destination_path"])
        fingerprint_value = draft_fingerprint(path)
        active_path = (
            (job.verification or {}).get("local_draft_path")
            if receipt["server_copy"]
            else ""
        )
        return self.studio.jobs._update(
            job,
            "pc_review",
            "Đã nhận bản sửa và giữ bản NAS trước trong _VERSIONS; chờ kiểm tra lại",
            verification=job.verification
            | {
                "nas_revision": receipt["revision"],
                "nas_sync_status": "ready",
                "nas_draft_fingerprint": fingerprint_value,
                "draft_fingerprint": draft_fingerprint(Path(active_path))
                if active_path
                else fingerprint_value,
                "last_handoff_at": receipt["timestamp"],
                "handoff_source": receipt["source"],
                "handoff_source_name": receipt.get("source_name", ""),
                "handoff_workspace_revision": receipt.get("workspace_revision"),
                "handoff_backup_path": receipt["backup_path"],
                "handoff_pending_key": "",
                "draft_summary": receipt["draft_summary"],
                "pc_review_verified": False,
                "review": None,
                "export_request": "",
                "local_sync_status": (job.verification or {}).get(
                    "local_sync_status", "ready"
                )
                if receipt["server_copy"]
                else "stale",
                "local_base_nas_revision": receipt["revision"]
                if receipt["server_copy"]
                else (job.verification or {}).get("local_base_nas_revision", ""),
            },
        )

    def recover_pending(self, root: str):
        project = ProjectT(root or self.studio.default_project_root)
        for job in self.studio.jobs.list():
            key = (job.verification or {}).get("handoff_pending_key", "")
            if not re.fullmatch(r"[0-9a-f]{32}", key) or job.state not in READY_STATES:
                continue
            receipt_path = self.receipts / f"{key}.json"
            if not receipt_path.is_file():
                continue
            try:
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
                if (
                    receipt["root"] != str(project.root)
                    or receipt["job_id"] != job.job_id
                ):
                    continue
                with workflow_lock(project.root):
                    current = self.studio.jobs.get(job.job_id)
                    if (
                        current.verification.get("handoff_pending_key") == key
                        and tree_revision(Path(receipt["destination_path"]))
                        == receipt["revision"]
                    ):
                        self._finish_receipt(current, receipt)
            except (OSError, ValueError, sqlite3.Error):
                continue

    def cleanup_preview(self, root: str, scope: str) -> dict:
        project = ProjectT(root or self.studio.default_project_root)
        local_root = default_capcut_drafts_dir(create=False).resolve()
        candidates = []
        seen = set()
        for job in self.studio.jobs.list():
            if job.state not in {"excluded", "failed"}:
                continue
            if (
                Path(
                    self.studio.jobs.request(job.batch_id).project_root or "."
                ).resolve()
                != project.root
            ):
                continue
            verification = job.verification or {}
            raw = verification.get("local_draft_path")
            expected = verification.get("local_draft_fingerprint") or verification.get(
                "draft_fingerprint"
            )
            if not raw or not expected:
                continue
            path = Path(raw).resolve()
            if (
                path in seen
                or not path.is_relative_to(local_root)
                or path == local_root
                or not path.is_dir()
                or not (
                    path.name.startswith("JEWELRY_")
                    or path.name == f"S_{job.job_id[:12]}"
                )
            ):
                continue
            try:
                if draft_fingerprint(path) == expected:
                    candidates.append(
                        {
                            "job_id": job.job_id,
                            "name": path.name,
                            "path": str(path),
                            "revision": tree_revision(path),
                        }
                    )
                    seen.add(path)
            except (OSError, ValueError):
                continue
        binding = {"root": str(project.root), "candidates": candidates}
        key = self.studio.workflow_confirmations.issue(scope, "cleanup", binding)
        return {
            "ok": True,
            "confirmation_key": key,
            "items": [{"name": x["name"]} for x in candidates],
            "count": len(candidates),
            "message": "Chỉ cất nháp máy chủ đã bị thay thế và chưa chỉnh sửa. Giữ nguyên NAS, B-roll và các nháp đã sửa/không rõ nguồn.",
        }

    def cleanup_apply(self, root: str, key: str, scope: str) -> dict:
        project = ProjectT(root or self.studio.default_project_root)
        binding = self.studio.workflow_confirmations.read(key, scope, "cleanup")
        if binding["root"] != str(project.root):
            raise ValueError("Xác nhận dọn nháp thuộc dự án khác.")
        with workflow_lock(project.root):
            for item in binding["candidates"]:
                job = self.studio.jobs.get(item["job_id"])
                if (
                    job.state not in {"excluded", "failed"}
                    or tree_revision(Path(item["path"])) != item["revision"]
                ):
                    raise ValueError(
                        "Có nháp vừa thay đổi; xem trước danh sách mới, chưa cất thêm nháp."
                    )
            moved = []
            for item in binding["candidates"]:
                result = archive_superseded_draft(
                    Path(item["path"]), self.studio.store_root / "archived_pc_drafts"
                )
                if not result:
                    raise OSError(
                        "Một nháp chưa cất được. Các bản đã cất vẫn nằm trong archived_pc_drafts; xem trước lại để tiếp tục."
                    )
                moved.append(item["name"])
            self.studio.workflow_confirmations.consume(key)
            wb = getattr(self.studio, "capcut_workbench", None) or getattr(
                self.studio, "workbench", None
            )
            if wb is not None and hasattr(wb, "invalidate_discovery_cache"):
                wb.invalidate_discovery_cache(str(project.root))
            return {
                "ok": True,
                "archived": moved,
                "message": f"Đã cất {len(moved)} nháp chưa sửa vào kho dự phòng. Không xóa tệp NAS hoặc B-roll.",
            }
