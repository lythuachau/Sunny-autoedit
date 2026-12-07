from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path
from uuid import uuid4

from .editor_operations import file_lock
from .project import fingerprint


class CatalogConflict(ValueError):
    pass


def record_key(kind: str, record: dict) -> str:
    key = record.get(
        "source_hash"
        if kind == "identities"
        else "content_id"
        if kind in {"links", "intents"}
        else "id"
    )
    if not isinstance(key, str) or not key:
        raise CatalogConflict("Thiếu mã trong bản sao metadata.")
    return key


def durable_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class CatalogSync:
    def __init__(self, project, local_path: Path):
        self.project = project
        self.local_path = local_path
        self.folder = project.catalog / "SOURCE_CATALOG"
        self.path = self.folder / "catalog_shared.json"
        self.backup = self.folder / "catalog_backup.json"
        self.legacy_baseline: dict | None = None
        self._broll_root_cache: Path | None = None

    def _broll_root(self) -> Path:
        if self._broll_root_cache is None:
            self._broll_root_cache = self.project.broll.resolve()
        return self._broll_root_cache

    @staticmethod
    def _lexical_relative_posix(broll_root: Path, raw_value: str, *, is_relative: bool) -> str | None:
        raw_str = str(raw_value or "").strip()
        if not raw_str or "\x00" in raw_str:
            return None
        root_norm = os.path.normpath(str(broll_root))
        root_cmp = os.path.normcase(root_norm)
        if is_relative:
            rel_native = raw_str.replace("/", os.sep)
            if os.path.isabs(rel_native) or rel_native.startswith("\\\\"):
                return None
            joined = os.path.normpath(os.path.join(root_norm, rel_native))
        else:
            joined = os.path.normpath(raw_str)
        joined_cmp = os.path.normcase(joined)
        if joined_cmp == root_cmp:
            return ""
        prefix = root_cmp if root_cmp.endswith(os.sep) else root_cmp + os.sep
        if not joined_cmp.startswith(prefix):
            return None
        rel_out = joined[len(root_norm) :].lstrip("\\/")
        return rel_out.replace("\\", "/")

    def lock(self):
        return file_lock(self.folder / ".catalog.lock", timeout=30)

    def normalize(self, snapshot: dict) -> dict:
        if snapshot.get("schema_version") != 2:
            raise CatalogConflict(
                "Bản sao metadata cần đúng phiên bản trước khi phục hồi."
            )
        broll_root = self._broll_root()
        assets = {}
        for sha, raw in snapshot.get("assets", {}).items():
            asset = dict(raw)
            relative = asset.get("relative_path")
            if not relative:
                rel_from_abs = self._lexical_relative_posix(
                    broll_root, str(asset.get("path", "")), is_relative=False
                )
                if rel_from_abs is None:
                    path = Path(asset["path"]).resolve()
                    if not path.is_relative_to(broll_root):
                        raise CatalogConflict(
                            "Đường dẫn metadata phục hồi không thuộc kho."
                        )
                    relative = path.relative_to(broll_root).as_posix()
                else:
                    relative = rel_from_abs
            norm_rel = self._lexical_relative_posix(
                broll_root, str(relative), is_relative=True
            )
            if norm_rel is None:
                raise CatalogConflict("Đường dẫn metadata phục hồi không thuộc kho.")
            asset["relative_path"] = norm_rel
            asset.pop("path", None)
            duplicates = asset.pop("duplicate_paths", [])
            relative_duplicates = list(asset.pop("duplicate_relative_paths", []))
            for duplicate in duplicates:
                dup_rel = self._lexical_relative_posix(
                    broll_root, str(duplicate), is_relative=False
                )
                if dup_rel is not None:
                    relative_duplicates.append(dup_rel)
                else:
                    duplicate_path = Path(duplicate).resolve()
                    if duplicate_path.is_relative_to(broll_root):
                        relative_duplicates.append(
                            duplicate_path.relative_to(broll_root).as_posix()
                        )
            if relative_duplicates:
                normalized_duplicates = []
                for rel_dup in relative_duplicates:
                    norm_dup = self._lexical_relative_posix(
                        broll_root, str(rel_dup), is_relative=True
                    )
                    if norm_dup is None:
                        raise CatalogConflict(
                            "Đường dẫn metadata phục hồi không thuộc kho."
                        )
                    normalized_duplicates.append(norm_dup)
                asset["duplicate_relative_paths"] = sorted(set(normalized_duplicates))
            assets[sha] = asset
        records = {}
        for kind, rows in snapshot.get("records", {}).items():
            keyed = {}
            for row in rows:
                key = record_key(kind, row)
                if (
                    key in keyed
                    or not isinstance(row.get("revision"), int)
                    or row["revision"] < 1
                ):
                    raise CatalogConflict("Phiên bản metadata không hợp lệ.")
                keyed[key] = row
            records[kind] = [keyed[key] for key in sorted(keyed)]
        for kind in ("identities", "intents", "links", "terms"):
            records.setdefault(kind, [])
        history = {}
        for kind, key, revision, data in snapshot.get("history", []):
            row = json.loads(data) if isinstance(data, str) else data
            identity = (kind, key, revision)
            if identity in history and history[identity] != row:
                raise CatalogConflict("Lịch sử metadata có phiên bản xung đột.")
            history[identity] = row
        for kind, rows in records.items():
            for row in rows:
                identity = (kind, record_key(kind, row), row["revision"])
                if identity in history and history[identity] != row:
                    raise CatalogConflict("Bản ghi và lịch sử metadata khác nhau.")
                history[identity] = row
        return {
            "schema_version": 2,
            "assets": assets,
            "records": records,
            "history": [
                [*identity, json.dumps(row, ensure_ascii=False, sort_keys=True)]
                for identity, row in sorted(history.items())
            ],
        }

    def snapshot(self, connection: sqlite3.Connection) -> dict:
        records = {}
        for kind, data in connection.execute(
            "SELECT kind,data FROM records ORDER BY kind,key"
        ):
            records.setdefault(kind, []).append(json.loads(data))
        return self.normalize(
            {
                "schema_version": 2,
                "assets": {
                    sha: json.loads(data)
                    for sha, data in connection.execute("SELECT sha,data FROM assets")
                },
                "records": records,
                "history": connection.execute(
                    "SELECT kind,key,revision,data FROM history"
                ).fetchall(),
            }
        )

    def read_shared(self) -> dict | None:
        if not self.path.is_file():
            if (self.folder / "catalog_shared_backup.json").is_file() or any(
                (self.folder / "revisions").glob("*.json")
            ):
                raise CatalogConflict(
                    "Metadata NAS bị thiếu; giữ nguyên các bản phục hồi và cache để đối chiếu."
                )
            if self.backup.is_file():
                backup = json.loads(self.backup.read_text(encoding="utf-8-sig"))
                if "shared_revision" in backup:
                    raise CatalogConflict(
                        "Metadata NAS bị thiếu; bản sao đã có phiên bản chia sẻ, cần phục hồi trước khi tiếp tục."
                    )
            return None
        try:
            snapshot = json.loads(self.path.read_text(encoding="utf-8-sig"))
            normalized = self.normalize(snapshot)
            if (
                not isinstance(snapshot.get("shared_revision"), int)
                or snapshot["shared_revision"] < 1
                or snapshot.get("snapshot_fingerprint") != fingerprint(normalized)
            ):
                raise ValueError("Invalid snapshot checksum or revision")
            if snapshot.get("writer_protocol") != 1 or not isinstance(
                snapshot.get("legacy_fingerprints"), dict
            ):
                raise CatalogConflict(
                    "Metadata chia sẻ chưa xác minh tương thích Content; giữ nguyên các bản để đối chiếu trước khi nâng cấp."
                )
            return normalized | {
                "shared_revision": snapshot["shared_revision"],
                "snapshot_fingerprint": snapshot["snapshot_fingerprint"],
                "writer_protocol": 1,
                "legacy_fingerprints": snapshot["legacy_fingerprints"],
            }
        except (ValueError, KeyError, TypeError) as exc:
            raise CatalogConflict(
                f"Metadata NAS hỏng; giữ nguyên cache. Đối chiếu bản phục hồi tại {self.folder / 'revisions'}."
            ) from exc

    def legacy_fingerprints(self) -> dict:
        scope = self.project.catalog / "PRODUCT_SCOPE"
        return {
            "catalog_backup": hashlib.sha256(self.backup.read_bytes()).hexdigest()
            if self.backup.is_file()
            else None,
            "product_scope": {
                path.relative_to(scope).as_posix(): hashlib.sha256(
                    path.read_bytes()
                ).hexdigest()
                for path in sorted(scope.rglob("*.json"))
                if path.is_file()
            },
        }

    def check_legacy(self, expected: dict) -> None:
        if self.legacy_fingerprints() != expected:
            raise CatalogConflict(
                "Phát hiện máy dùng bản cũ vừa sửa metadata NAS. Giữ nguyên kho chia sẻ, bản cũ và cache; cập nhật Content/Editor rồi đối chiếu trước khi tiếp tục."
            )

    def preserve_conflict(self, local: dict) -> None:
        recovery = self.local_path.with_name(
            f"{self.local_path.stem}.migration-conflict-{fingerprint(local)[:24]}.json"
        )
        durable_json(recovery, local)
        raise CatalogConflict(
            f"Metadata cục bộ khác NAS; cần đối chiếu, chưa ghi đè. Bản giữ lại: {recovery}"
        )

    def merge_legacy(self, shared: dict, local: dict) -> dict:
        merged = self.normalize(shared)
        history = {
            (kind, key, rev): json.loads(data)
            for kind, key, rev, data in merged["history"]
        }
        for kind, key, rev, data in local["history"]:
            identity = (kind, key, rev)
            row = json.loads(data)
            if identity in history and history[identity] != row:
                self.preserve_conflict(local)
            history[identity] = row
        for kind, rows in local["records"].items():
            existing = {
                record_key(kind, row): row for row in merged["records"].get(kind, [])
            }
            for row in rows:
                key = record_key(kind, row)
                previous = existing.get(key)
                if previous and previous != row:
                    newer, older = sorted(
                        [previous, row], key=lambda r: r["revision"], reverse=True
                    )
                    source_history = (
                        shared["history"] if newer is previous else local["history"]
                    )
                    if not any(
                        k == kind
                        and kkey == key
                        and rev == older["revision"]
                        and json.loads(data) == older
                        for k, kkey, rev, data in source_history
                    ):
                        self.preserve_conflict(local)
                    existing[key] = newer
                else:
                    existing[key] = row
            merged["records"][kind] = list(existing.values())
        for sha, asset in local["assets"].items():
            if sha in merged["assets"] and merged["assets"][sha] != asset:
                self.preserve_conflict(local)
            merged["assets"][sha] = asset
        merged["history"] = [[*identity, row] for identity, row in history.items()]
        return self.normalize(merged)

    def apply(self, connection: sqlite3.Connection, snapshot: dict) -> None:
        for table in ("assets", "records", "history"):
            connection.execute(f"DELETE FROM {table}")
        broll_root_str = os.path.normpath(str(self._broll_root()))
        for sha, raw in snapshot["assets"].items():
            asset = dict(raw)
            rel_path = str(asset["relative_path"]).replace("/", os.sep)
            asset["path"] = os.path.normpath(os.path.join(broll_root_str, rel_path))
            if "duplicate_relative_paths" in asset:
                asset["duplicate_paths"] = [
                    os.path.normpath(
                        os.path.join(broll_root_str, str(relative).replace("/", os.sep))
                    )
                    for relative in asset["duplicate_relative_paths"]
                ]
            connection.execute(
                "INSERT INTO assets VALUES(?,?)",
                (sha, json.dumps(asset, ensure_ascii=False)),
            )
        for kind, rows in snapshot["records"].items():
            for row in rows:
                connection.execute(
                    "INSERT INTO records VALUES(?,?,?,?)",
                    (
                        kind,
                        record_key(kind, row),
                        row["revision"],
                        json.dumps(row, ensure_ascii=False),
                    ),
                )
        connection.executemany(
            "INSERT INTO history VALUES(?,?,?,?)", snapshot["history"]
        )

    def legacy_product_scope(self) -> dict:
        folder = self.project.catalog / "PRODUCT_SCOPE"
        records = {}
        history = []
        for kind in ("identities", "intents", "links", "terms"):
            records[kind] = [
                json.loads(path.read_text(encoding="utf-8-sig"))
                for path in sorted((folder / kind).glob("*.json"))
            ]
            for path in sorted((folder / "history" / kind).glob("*/*.json")):
                row = json.loads(path.read_text(encoding="utf-8-sig"))
                history.append([kind, record_key(kind, row), row["revision"], row])
        return self.normalize(
            {"schema_version": 2, "records": records, "history": history}
        )

    def refresh(self, connection: sqlite3.Connection) -> tuple[dict | None, dict]:
        shared = self.read_shared()
        if shared is None and os.environ.get("SUNNY_STUDIO_MODE") not in {
            "content-host", "both"
        }:
            raise CatalogConflict(
                "Cần mở Content bản mới trên máy host để xác minh và khởi tạo metadata NAS trước khi dùng Editor local."
            )
        self.legacy_baseline = (
            shared["legacy_fingerprints"] if shared else self.legacy_fingerprints()
        )
        self.check_legacy(self.legacy_baseline)
        local = self.snapshot(connection)
        meta = dict(connection.execute("SELECT key,value FROM meta"))
        if "shared_revision" in meta:
            if shared is None or shared["shared_revision"] < int(
                meta["shared_revision"]
            ):
                raise CatalogConflict(
                    "Metadata NAS thiếu hoặc đã lùi phiên bản; giữ nguyên cache để đối chiếu."
                )
            if fingerprint(local) != meta.get("shared_fingerprint"):
                self.preserve_conflict(local)
            if shared["shared_revision"] == int(meta["shared_revision"]) and shared[
                "snapshot_fingerprint"
            ] != meta.get("shared_fingerprint"):
                raise CatalogConflict(
                    "Metadata NAS có cùng phiên bản nhưng khác nội dung."
                )
            target = self.normalize(shared)
        else:
            legacy = (
                self.normalize(json.loads(self.backup.read_text(encoding="utf-8-sig")))
                if shared is None and self.backup.is_file()
                else None
            )
            base = self.normalize(shared) if shared else legacy
            target = self.merge_legacy(base, local) if base else local
            if shared is None:
                target = self.merge_legacy(target, self.legacy_product_scope())
        if target != local:
            self.apply(connection, target)
        return shared, target

    def publish(self, connection: sqlite3.Connection, previous: dict | None) -> None:
        snapshot = self.snapshot(connection)
        digest = fingerprint(snapshot)
        observed = self.read_shared()
        if observed != previous:
            raise CatalogConflict("Metadata NAS đã đổi trong khi lưu; chưa ghi đè.")
        if self.legacy_baseline is None:
            raise CatalogConflict("Cần xác minh metadata cũ trước khi lưu.")
        self.check_legacy(self.legacy_baseline)
        changed = previous is None or previous["snapshot_fingerprint"] != digest
        if changed:
            revision = (previous or {}).get("shared_revision", 0) + 1
            snapshot |= {
                "shared_revision": revision,
                "snapshot_fingerprint": digest,
                "writer_protocol": 1,
                "legacy_fingerprints": self.legacy_baseline,
            }
            if previous:
                durable_json(
                    self.folder
                    / "revisions"
                    / f"{previous['shared_revision']:012d}-{previous['snapshot_fingerprint']}.json",
                    previous,
                )
            durable_json(self.path, snapshot)
        else:
            snapshot = previous
        connection.execute(
            "INSERT OR REPLACE INTO meta VALUES('shared_revision',?)",
            (str(snapshot["shared_revision"]),),
        )
        connection.execute(
            "INSERT OR REPLACE INTO meta VALUES('shared_fingerprint',?)", (digest,)
        )
