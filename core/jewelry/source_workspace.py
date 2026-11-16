from __future__ import annotations

import json
import mimetypes
import re
import shutil
import sqlite3
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4

from .editor_operations import workflow_lock
from .media import file_hash, probe_media
from .product_scope import ProductIntent, legacy_inventory
from .project import ProjectT
from .source_catalog import CatalogConflict, SourceCatalog, label_metadata, now
from .source_models import ImportCommand
from .source_previews import SourcePreviews, stream_preview

VIDEO_TYPES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


class SourceUploadInterrupted(ValueError):
    pass


class SourceWorkspace:
    def __init__(self, studio):
        self.studio = studio
        self.folder = studio.store_root / "source_imports"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.diagnostic_lock = threading.Lock()
        self.running: set[str] = set()
        self.import_progress: dict[str, str] = {}
        self.thumbnail_slots = threading.BoundedSemaphore(2)
        self.previews = SourcePreviews.shared(studio.store_root)

    def project(self, root=""):
        project = ProjectT(root or self.studio.default_project_root)
        SourceCatalog(project, self.studio.store_root)
        return project

    def ensure(self, project, index=None):
        catalog = SourceCatalog(project, self.studio.store_root)
        if index is None:
            index = (
                json.loads(project.metadata_index_path.read_text(encoding="utf-8"))
                if project.metadata_index_path.is_file()
                else {"items": []}
            )
        with catalog.transaction():
            stock = legacy_inventory(project, index)
            catalog.migrate(stock)
            return catalog, catalog.overlay(stock)

    def view(self, project, item, catalog):
        query = urlencode(
            {"project_root": str(project.root), "source_hash": item["sha256"]}
        )
        return {
            "sha256": item["sha256"],
            "file_name": item["file_name"],
            "size_bytes": (item.get("file_stamp") or [0])[0],
            "duration_us": item["duration_us"],
            "width": item.get("width", 0),
            "height": item.get("height", 0),
            "revision": item.get("identity_revision", 0),
            "state": item["identity_state"],
            "metadata": item.get("metadata") or label_metadata(item.get("identity")),
            "suggested_sku_ids": item.get("catalog_sku_ids", []),
            "thumbnail_url": "/api/editor/sources/thumbnail?" + query,
            "media_url": "/api/editor/product-scope/media?" + query,
            "affected_contents": catalog.affected(item["sha256"]),
        }

    def state(self, project, stock=None):
        catalog = SourceCatalog(project, self.studio.store_root)
        if stock is None:
            catalog, stock = self.ensure(project)
        with catalog.read():
            return {
                "schema_version": 2,
                "revision": stock["revision"],
                "items": [self.view(project, i, catalog) for i in stock["items"]],
                "summary": catalog.summary(stock),
                "terms": catalog.records("terms"),
                "products": project.skus(include_archived=True),
                "links": {r["content_id"]: r for r in catalog.records("links")},
            }

    def lookup(self, project, hashes):
        if (
            not isinstance(hashes, list)
            or len(hashes) > 500
            or any(
                not isinstance(h, str) or not re.fullmatch(r"[a-f0-9]{64}", h)
                for h in hashes
            )
        ):
            raise ValueError("Danh sách mã video chưa hợp lệ.")
        catalog, stock = self.ensure(project)
        wanted = set(hashes)
        with catalog.read():
            return {
                "ok": True,
                "items": [
                    self.view(project, i, catalog)
                    for i in stock["items"]
                    if i["sha256"] in wanted
                ],
            }

    def prepare(self, project, raw):
        command = ImportCommand.model_validate(raw)
        catalog, stock = self.ensure(project)
        with catalog.read():
            packet = project.content(command.content_id)
            if packet["script_hash"] != command.script_hash:
                raise CatalogConflict(
                    "Kịch bản đã đổi; mở lại bài trước khi gửi nguồn."
                )
            if command.primary_sku_id not in {s["sku_id"] for s in project.skus()}:
                raise ValueError("Chọn sản phẩm chính đang sử dụng của bài.")
            intent = catalog.record("intents", command.content_id)
            links = catalog.record("links", command.content_id)
            if (intent or {}).get(
                "revision", 0
            ) != command.expected_intent_revision or (links or {}).get(
                "revision", 0
            ) != command.expected_links_revision:
                raise CatalogConflict(
                    "Sản phẩm hoặc giỏ nguồn của bài đã đổi ở máy khác."
                )
            existing = {i["sha256"]: i for i in stock["items"]}
            for item in command.items:
                if (
                    Path(item.file_name).name != item.file_name
                    or Path(item.file_name).suffix.lower() not in VIDEO_TYPES
                    or any(c in item.file_name for c in '<>:"/\\|?*\x00')
                ):
                    raise ValueError("Tên và định dạng video chưa hợp lệ.")
                previous = existing.get(item.sha256)
                if previous:
                    if previous["identity_state"] == "missing_file":
                        raise ValueError(
                            "Tệp đã đăng ký nhưng thiếu trên NAS; cần phục hồi tệp trước khi dùng lại."
                        )
                    if previous["identity_revision"] != item.expected_revision:
                        raise CatalogConflict(
                            "Nhãn video đã đổi; kiểm tra lại bản hiện tại."
                        )
                    if item.decision == "new":
                        raise CatalogConflict(
                            "Video vừa được thêm từ máy khác. Dùng lại bản hiện có."
                        )
                    if (
                        previous.get("file_stamp")
                        and previous["file_stamp"][0] != item.size_bytes
                    ):
                        raise ValueError("Kích thước video không khớp bản đã đăng ký.")
                    old = label_metadata(previous.get("identity"))
                    incoming = item.metadata.model_dump()
                    if item.decision == "keep" and (
                        previous["identity_state"]
                        not in {"confirmed", "catalog_confirmed"}
                        or incoming != old
                    ):
                        raise ValueError(
                            "Video chưa có nhãn xác nhận hoặc nhãn đã sửa: chọn cập nhật và xác nhận thay đổi."
                        )
                    if item.decision == "update" and not item.confirm_update:
                        raise ValueError(
                            "Xác nhận trước khi sửa nhãn video trong kho chung."
                        )
                    if item.decision != "keep":
                        catalog.validate_metadata(incoming, previous["duration_us"])
                elif item.decision != "new" or item.expected_revision:
                    raise CatalogConflict(
                        "Chưa có video này trong kho. Chọn tệp gốc để gửi lên."
                    )
                else:
                    end = max((s.end_us for s in item.metadata.segments), default=1)
                    catalog.validate_metadata(item.metadata.model_dump(), end)
        data = {
            "id": uuid4().hex,
            "created_at": now(),
            "updated_at": now(),
            "status": "prepared",
            "phase": "Đã phân loại · chờ chuyển tệp",
            "command": command.model_dump(),
            "existing_hashes": list(set(existing) & {i.sha256 for i in command.items}),
            "result": None,
            "error": "",
        }
        catalog.put_import(data)
        return self.import_state(project, data["id"])

    def part(self, key, sha):
        if not re.fullmatch(r"[a-f0-9]{32}", key) or not re.fullmatch(
            r"[a-f0-9]{64}", sha
        ):
            raise ValueError("Mã tải lên chưa hợp lệ.")
        folder = self.folder / key
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / (sha + ".part")
        if not target.resolve().is_relative_to(self.folder.resolve()):
            raise ValueError("Đường dẫn tải lên chưa hợp lệ.")
        return target

    def import_state(self, project, key):
        catalog = SourceCatalog(project, self.studio.store_root)
        with self.lock:
            data = catalog.get_import(key)
            if data["status"] == "committing" and key not in self.running:
                data.update(
                    status="failed",
                    error="Máy chủ đã khởi động lại; bấm tiếp tục để kiểm tra và hoàn tất lô.",
                )
                catalog.put_import(data)
            if data["status"] == "committing" and key in self.import_progress:
                data["phase"] = self.import_progress[key]
        return {
            "ok": True,
            **{
                k: data.get(k)
                for k in ("id", "status", "phase", "result", "error", "timings")
            },
            "files": [
                {
                    "sha256": i["sha256"],
                    "size_bytes": i["size_bytes"],
                    "existing": i["sha256"] in data["existing_hashes"],
                    "received": self.part(key, i["sha256"]).stat().st_size
                    if self.part(key, i["sha256"]).is_file()
                    else 0,
                }
                for i in data["command"]["items"]
            ],
        }

    def receive(self, handler, project, key, sha, offset):
        length = int(handler.headers.get("Content-Length", "0"))
        with self.lock:
            data = SourceCatalog(project, self.studio.store_root).get_import(key)
            item = next(
                (i for i in data["command"]["items"] if i["sha256"] == sha), None
            )
            if (
                not item
                or sha in data["existing_hashes"]
                or data["status"] not in {"prepared", "failed"}
                or not 0 < length <= 4 * 1024**2
            ):
                raise ValueError("Phần tải lên không thuộc lô đang chờ hoặc vượt 4 MB.")
            target = self.part(key, sha)
            current = target.stat().st_size if target.is_file() else 0
            if current != offset or current + length > item["size_bytes"]:
                raise CatalogConflict(
                    "Vị trí tải đã thay đổi; lấy lại tiến độ để tiếp tục."
                )
            handler.connection.settimeout(30)
            left = length
            with target.open("ab") as stream:
                while left:
                    block = handler.rfile.read(min(1024**2, left))
                    if not block:
                        raise SourceUploadInterrupted(
                            "Kết nối tải bị gián đoạn; phần đã nhận được giữ lại."
                        )
                    stream.write(block)
                    left -= len(block)
        return {"ok": True, "received": current + length}

    def start_commit(self, project, key):
        catalog = SourceCatalog(project, self.studio.store_root)
        with self.lock:
            data = catalog.get_import(key)
            if data["status"] == "committed" or key in self.running:
                return self.import_state(project, key)
            for item in data["command"]["items"]:
                if item["sha256"] not in data["existing_hashes"]:
                    target = self.part(key, item["sha256"])
                    if (
                        not target.is_file()
                        or target.stat().st_size != item["size_bytes"]
                    ):
                        raise ValueError(
                            "Chưa chuyển đủ các tệp mới. Tiếp tục tải trước khi ghi NAS."
                        )
            data.update(
                status="committing",
                error="",
                phase="Đang xác minh nội dung và ghi NAS",
                updated_at=now(),
            )
            catalog.put_import(data)
            self.running.add(key)
            threading.Thread(
                target=self._commit, args=(project, key), daemon=True
            ).start()
        return self.import_state(project, key)

    def _set_import_phase(self, data: dict, phase: str) -> None:
        data.update(phase=phase, updated_at=now())
        with self.lock:
            self.import_progress[data["id"]] = phase

    def _finish_import_backup(self, catalog, data: dict) -> None:
        started = time.monotonic()
        error = ""
        for attempt in range(1, 4):
            try:
                state = catalog.mirror()
            except CatalogConflict as exc:
                error = str(exc)
                break
            except (OSError, ValueError, sqlite3.Error) as exc:
                error = str(exc)
            else:
                if state == "ready":
                    data["result"]["nas_metadata_backup"] = "ready"
                    break
                error = "Bản sao metadata đang chờ kết nối hoặc khóa NAS."
            if attempt < 3:
                time.sleep(0.5 * 2 ** (attempt - 1))
        timings = data.setdefault("timings", {})
        timings["backup_seconds"] = round(time.monotonic() - started, 3)
        timings["backup_attempts"] = attempt
        if data["result"]["nas_metadata_backup"] == "ready":
            data["result"].pop("nas_metadata_backup_error", None)
        else:
            data["result"]["nas_metadata_backup_error"] = error
        try:
            catalog.put_import(data)
        except (OSError, sqlite3.Error):
            pass

    def _commit(self, project, key):
        catalog = SourceCatalog(project, self.studio.store_root)
        data = catalog.get_import(key)
        started = time.monotonic()
        timings = {"files": []}
        data["timings"] = timings
        try:
            command = ImportCommand.model_validate(data["command"])
            lock_started = time.monotonic()
            with workflow_lock(project.root):
                timings["workflow_wait_seconds"] = round(
                    time.monotonic() - lock_started, 3
                )
                packet = project.content(command.content_id)
                if packet["script_hash"] != command.script_hash:
                    raise CatalogConflict(
                        "Kịch bản đã đổi. Giữ tệp đã chuyển và phân loại lại theo bản mới."
                    )
                catalog_started = time.monotonic()
                with catalog.read():
                    timings["catalog_load_seconds"] = round(
                        time.monotonic() - catalog_started, 3
                    )
                    assets = catalog.assets()
                    prepared = []
                    for index, item in enumerate(command.items):
                        self._set_import_phase(
                            data,
                            f"Đang xác minh và ghi nguồn {index + 1}/{len(command.items)}",
                        )
                        item_started = time.monotonic()
                        item_timings = {
                            "file_name": item.file_name,
                            "bytes": item.size_bytes,
                            "probe_seconds": 0,
                            "copy_seconds": 0,
                            "verify_seconds": 0,
                        }
                        if item.sha256 in assets:
                            asset = assets[item.sha256]
                            verify_started = time.monotonic()
                            if file_hash(Path(asset["path"])) != item.sha256:
                                raise ValueError(
                                    "Nội dung tệp NAS đã đổi; không dùng nhầm bản khác."
                                )
                            item_timings["verify_seconds"] = round(
                                time.monotonic() - verify_started, 3
                            )
                        else:
                            source = self.part(key, item.sha256)
                            probe_started = time.monotonic()
                            media = probe_media(source)
                            item_timings["probe_seconds"] = round(
                                time.monotonic() - probe_started, 3
                            )
                            if media.sha256 != item.sha256:
                                source.unlink()
                                raise ValueError(
                                    "Mã nội dung không khớp. Phần tải hỏng đã được bỏ; chọn lại tệp để tiếp tục."
                                )
                            if (
                                not media.width
                                or not media.height
                                or media.duration_us <= 0
                            ):
                                raise ValueError(
                                    "Video nhận được không khớp mã nội dung hoặc thiếu luồng hình hợp lệ."
                                )
                            catalog.validate_metadata(
                                item.metadata.model_dump(), media.duration_us
                            )
                            folder = project.within(
                                "01_NGUỒN", "BROLL", "_ASSETS", item.sha256[:2]
                            )
                            folder.mkdir(parents=True, exist_ok=True)
                            target = folder / (
                                item.sha256 + Path(item.file_name).suffix.lower()
                            )
                            if target.exists():
                                verify_started = time.monotonic()
                                if file_hash(target) != item.sha256:
                                    raise ValueError(
                                        "Tệp đích có nội dung khác; giữ nguyên tệp để đối soát."
                                    )
                                item_timings["verify_seconds"] = round(
                                    time.monotonic() - verify_started, 3
                                )
                            else:
                                temporary = folder / (
                                    item.sha256 + "." + key + ".incoming"
                                )
                                copy_started = time.monotonic()
                                shutil.copyfile(source, temporary)
                                item_timings["copy_seconds"] = round(
                                    time.monotonic() - copy_started, 3
                                )
                                verify_started = time.monotonic()
                                if file_hash(temporary) != item.sha256:
                                    raise ValueError(
                                        "Bản sao NAS chưa khớp; lô chưa được công bố."
                                    )
                                item_timings["verify_seconds"] = round(
                                    time.monotonic() - verify_started, 3
                                )
                                temporary.replace(target)
                            asset = media.model_dump() | {
                                "path": str(target),
                                "file_name": item.file_name,
                                "relative_path": str(target.relative_to(project.broll)),
                                "asset_id": "BR_" + item.sha256[:16],
                                "shoot_date": packet["production_date"],
                                "uploaded_at": now(),
                            }
                        if item.sha256 in assets and item.decision != "keep":
                            catalog.validate_metadata(
                                item.metadata.model_dump(), asset["duration_us"]
                            )
                        prepared.append((item, asset))
                        item_timings["total_seconds"] = round(
                            time.monotonic() - item_started, 3
                        )
                        timings["files"].append(item_timings)
                changed = []
                self._set_import_phase(
                    data, "Đã xác minh video · đang lưu phân loại và giỏ nguồn lên NAS"
                )
                metadata_started = time.monotonic()
                with catalog.transaction() as c:
                    current_intent = catalog.record("intents", command.content_id, c)
                    current_links = catalog.record("links", command.content_id, c)
                    if (current_intent or {}).get(
                        "revision", 0
                    ) != command.expected_intent_revision or (current_links or {}).get(
                        "revision", 0
                    ) != command.expected_links_revision:
                        raise CatalogConflict(
                            "Bài đã được sửa ở máy khác; tệp vẫn được giữ, cần đối chiếu lại trước khi áp dụng."
                        )
                    for item, asset in prepared:
                        previous = catalog.record("identities", item.sha256, c)
                        if (previous or {}).get(
                            "revision", 0
                        ) != item.expected_revision:
                            raise CatalogConflict(
                                "Có nhãn video vừa đổi. Không ghi đè; tải lại để đối chiếu."
                            )
                        catalog.add_asset(asset, c)
                        if item.decision != "keep":
                            record = catalog.save_metadata(
                                item.sha256,
                                item.expected_revision,
                                item.metadata.model_dump(),
                                asset["duration_us"],
                                c,
                            )
                            changed.append(
                                {"sha256": item.sha256, "revision": record["revision"]}
                            )
                    if command.primary_sku_id not in {
                        s["sku_id"] for s in project.skus()
                    }:
                        raise CatalogConflict(
                            "Sản phẩm chính đã ngừng sử dụng. Chọn lại trước khi gửi nguồn."
                        )
                    hashes = [i.sha256 for i in command.items]
                    previous_settings = (current_intent or {}).get("intent", {})
                    preserve = (
                        previous_settings.get("primary_sku_id")
                        == command.primary_sku_id
                        and (current_intent or {}).get("script_hash")
                        == packet["script_hash"]
                    )
                    intent = ProductIntent.model_validate(
                        (previous_settings if preserve else {})
                        | {
                            "mode": previous_settings.get("mode", "single")
                            if preserve
                            else "single",
                            "primary_sku_id": command.primary_sku_id,
                            "allowed_sku_ids": previous_settings.get(
                                "allowed_sku_ids", [command.primary_sku_id]
                            )
                            if preserve
                            else [command.primary_sku_id],
                            "source_hashes": [] if command.allow_library else hashes,
                            "note": "Đã xác nhận sản phẩm và giỏ nguồn tại Kịch bản & nguồn hình.",
                        }
                    )
                    catalog.save_record(
                        "intents",
                        command.content_id,
                        command.expected_intent_revision,
                        {
                            "content_id": command.content_id,
                            "script_hash": packet["script_hash"],
                            "intent": intent.model_dump(),
                        },
                        c,
                    )
                    catalog.save_record(
                        "links",
                        command.content_id,
                        command.expected_links_revision,
                        {
                            "content_id": command.content_id,
                            "script_hash": packet["script_hash"],
                            "source_hashes": hashes,
                            "allow_library": command.allow_library,
                        },
                        c,
                    )
                    data.update(
                        status="committed",
                        phase="Đã lưu nguồn và gắn vào bài",
                        result={
                            "new_count": sum(
                                i.sha256 not in data["existing_hashes"]
                                for i in command.items
                            ),
                            "reused_count": len(data["existing_hashes"]),
                            "changed": changed,
                            "content_id": command.content_id,
                            "nas_metadata_backup": "pending",
                        },
                        updated_at=now(),
                    )
                    catalog.put_import(data, c)
                timings["metadata_seconds"] = round(
                    time.monotonic() - metadata_started, 3
                )
                timings["commit_seconds"] = round(time.monotonic() - started, 3)
        except Exception as exc:  # noqa: BLE001
            data.update(status="failed", error=str(exc), updated_at=now())
            catalog.put_import(data)
        else:
            self._finish_import_backup(catalog, data)
        finally:
            with self.lock:
                self.running.discard(key)
                self.import_progress.pop(key, None)

    def update_metadata(self, project, raw):
        catalog, stock = self.ensure(project)
        item = next(
            (i for i in stock["items"] if i["sha256"] == raw.get("source_hash")), None
        )
        if not item or raw.get("confirmed") is not True:
            raise ValueError("Chọn video và xác nhận thay đổi nhãn trong kho.")
        with workflow_lock(project.root):
            record = catalog.save_metadata(
                item["sha256"],
                int(raw["expected_revision"]),
                raw["metadata"],
                item["duration_us"],
            )
            mirror = catalog.mirror()
        return {
            "ok": True,
            "revision": record["revision"],
            "affected_contents": catalog.affected(item["sha256"]),
            "nas_metadata_backup": mirror,
        }

    def record_transfer_diagnostic(self, raw, request_origin):
        if not isinstance(raw, dict):
            raise TypeError("Thông tin chẩn đoán cần JSON.")
        entry = {"recorded_at": now(), "request_origin": request_origin}
        for key, limit in {
            "build": 48,
            "phase": 32,
            "name": 64,
            "message": 300,
            "client_origin": 160,
            "client_path": 96,
            "browser": 180,
        }.items():
            value = raw.get(key, "")
            if not isinstance(value, str):
                raise TypeError("Thông tin chẩn đoán chưa hợp lệ.")
            entry[key] = value[:limit]
        for key, length in (("import_id", 32), ("source_hash", 64)):
            value = raw.get(key, "")
            if not isinstance(value, str) or (
                value and not re.fullmatch(rf"[a-f0-9]{{{length}}}", value)
            ):
                raise ValueError("Mã chẩn đoán chưa hợp lệ.")
            entry[key] = value
        for key in ("offset", "bytes"):
            value = raw.get(key, 0)
            if type(value) is not int or not 0 <= value <= 8 * 1024**3:
                raise ValueError("Số byte chẩn đoán chưa hợp lệ.")
            entry[key] = value
        path = self.folder / "transfer-diagnostic.jsonl"
        with self.diagnostic_lock:
            if path.is_file() and path.stat().st_size >= 512 * 1024:
                return {"ok": True, "recorded": False}
            with path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return {"ok": True, "recorded": True}

    def handle(self, handler, *, post=False):
        parsed = urlsplit(handler.path)
        prefix = "/api/editor/sources/"
        if not parsed.path.startswith(prefix):
            return False
        try:
            handler._check_editor_origin(navigation=not post)
            query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            action = parsed.path[len(prefix) :]
            if post and action == "diagnostic":
                length = int(handler.headers.get("Content-Length", "0"))
                if (
                    not 0 < length <= 4096
                    or handler.headers.get("Content-Type", "").split(";")[0]
                    != "application/json"
                ):
                    raise ValueError("Chẩn đoán cần JSON và tối đa 4 KB.")
                result = self.record_transfer_diagnostic(
                    json.loads(handler.rfile.read(length).decode("utf-8")),
                    handler.headers.get("Origin", ""),
                )
            elif post and action == "chunk":
                project = self.project(query.get("project_root", ""))
                result = self.receive(
                    handler,
                    project,
                    query.get("import_id", ""),
                    query.get("source_hash", ""),
                    int(query.get("offset", "-1")),
                )
            else:
                if post:
                    length = int(handler.headers.get("Content-Length", "0"))
                    if (
                        not 0 < length <= 2 * 1024**2
                        or handler.headers.get("Content-Type", "").split(";")[0]
                        != "application/json"
                    ):
                        raise ValueError("Yêu cầu cần JSON và tối đa 2 MB.")
                    raw = json.loads(handler.rfile.read(length).decode("utf-8"))
                    if not isinstance(raw, dict):
                        raise ValueError("Yêu cầu cần một đối tượng JSON.")
                else:
                    raw = query
                project = self.project(raw.get("project_root", ""))
                if not post and action == "state":
                    result = {"ok": True, **self.state(project)}
                elif not post and action == "import":
                    result = self.import_state(project, raw.get("import_id", ""))
                elif action == "content-audio":
                    if post:
                        raise ValueError("Nghe audio cần yêu cầu đọc.")
                    packet = project.content(raw.get("content_id", ""))
                    if not packet.get("has_audio") or not packet.get("audio_path"):
                        raise ValueError("Hồ sơ này chưa có audio.")
                    path = Path(packet["audio_path"]).resolve(strict=True)
                    if not path.is_relative_to(project.voice.resolve()):
                        raise ValueError("Audio không thuộc kho hồ sơ.")
                    stream_preview(
                        handler,
                        path,
                        content_type=mimetypes.guess_type(path.name)[0]
                        or "application/octet-stream",
                        cache_control="private, no-store",
                    )
                    return True
                elif action in {"preview", "preview-media"}:
                    catalog = SourceCatalog(project, self.studio.store_root)
                    asset = catalog.preview_asset(raw.get("source_hash"))
                    if not asset:
                        raise ValueError("Video không thuộc kho.")
                    if action == "preview-media":
                        if post:
                            raise ValueError("Phát preview cần yêu cầu đọc.")
                        stream_preview(
                            handler,
                            self.previews.media_path(
                                project, asset, raw.get("key", "")
                            ),
                        )
                        return True
                    result = {
                        "ok": True,
                        **self.previews.request(project, asset, enqueue=post),
                    }
                    if result["status"] == "ready":
                        result["preview_url"] = (
                            "/api/editor/sources/preview-media?"
                            + urlencode(
                                {
                                    "project_root": str(project.root),
                                    "source_hash": asset["sha256"],
                                    "key": result["key"],
                                }
                            )
                        )
                elif not post and action == "thumbnail":
                    catalog = SourceCatalog(project, self.studio.store_root)
                    item = catalog.preview_asset(raw.get("source_hash"))
                    if not item:
                        raise ValueError("Video không thuộc kho.")
                    path = Path(item["path"]).resolve(strict=True)
                    if not path.is_relative_to(project.broll.resolve()):
                        raise ValueError("Nguồn ảnh không thuộc kho.")
                    stat = path.stat()
                    with self.thumbnail_slots:
                        body = self.studio.presentation_preview._image(
                            str(path), "video", stat.st_size, stat.st_mtime_ns
                        )
                    handler.send_response(200)
                    handler.send_header("Content-Type", "image/png")
                    handler.send_header("Content-Length", str(len(body)))
                    handler.send_header("Cache-Control", "private, max-age=300")
                    handler.end_headers()
                    handler.wfile.write(body)
                    return True
                elif post and action == "lookup":
                    result = self.lookup(project, raw.get("hashes"))
                elif post and action == "prepare":
                    result = self.prepare(project, raw)
                elif post and action == "commit":
                    result = self.start_commit(project, raw.get("import_id", ""))
                elif post and action == "metadata":
                    result = self.update_metadata(project, raw)
                elif post and action in {"term", "undo"}:
                    catalog, _ = self.ensure(project)
                    with workflow_lock(project.root):
                        if action == "term":
                            record = catalog.save_term(raw)
                        else:
                            if raw.get("confirmed") is not True:
                                raise ValueError("Xác nhận trước khi hoàn tác nhãn.")
                            record = catalog.undo(
                                raw.get("source_hash", ""),
                                int(raw["expected_revision"]),
                            )
                        result = {
                            "ok": True,
                            "record": record,
                            "nas_metadata_backup": catalog.mirror(),
                        }
                else:
                    handler._send_json(404, {"error": "Chưa có thao tác nguồn này."})
                    return True
            handler._send_json(200, result)
        except CatalogConflict as exc:
            handler._send_json(
                409, {"error": str(exc), "code": "SOURCE_VERSION_CONFLICT"}
            )
        except SourceUploadInterrupted as exc:
            handler._send_json(408, {"error": str(exc), "code": "UPLOAD_INTERRUPTED"})
        except (ValueError, KeyError, TypeError) as exc:
            handler._send_json(400, {"error": str(exc)})
        except OSError:
            handler._send_json(
                503,
                {
                    "error": "Kết nối kho đang gián đoạn; bản phân loại được giữ để tiếp tục."
                },
            )
        return True
