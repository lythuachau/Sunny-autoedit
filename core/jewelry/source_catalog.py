from __future__ import annotations

import json
import os
import sqlite3
import threading
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from typing import ClassVar

from .project import LOCAL_ZONE, fingerprint
from .source_catalog_sync import CatalogConflict, CatalogSync, durable_json
from .source_models import SourceMetadata, values


def now() -> str:
    return datetime.now(LOCAL_ZONE).isoformat()


def label_metadata(record: dict | None) -> dict:
    if not record:
        return {
            "sku_id": "",
            "variant_ids": [],
            "attributes": {},
            "actions": [],
            "segments": [],
            "note": "",
        }
    if record.get("metadata"):
        return SourceMetadata.model_validate(record["metadata"]).model_dump()
    segments = record.get("segments", [])
    skus = {s for row in segments for s in row.get("sku_ids", [])}
    attrs = defaultdict(list)
    for segment in segments:
        for k, v in segment.get("attributes", {}).items():
            attrs[k] = values(attrs[k] + values(v))
    return {
        "sku_id": next(iter(skus)) if len(skus) == 1 else "",
        "variant_ids": values([v for s in segments for v in s.get("variant_ids", [])]),
        "attributes": dict(attrs),
        "actions": values([v for s in segments for v in s.get("actions", [])]),
        "segments": [
            {
                "start_us": s["start_us"],
                "end_us": s["end_us"],
                "variant_ids": values(s.get("variant_ids", [])),
                "attributes": {
                    key: values(value) for key, value in s.get("attributes", {}).items()
                },
                "actions": values(s.get("actions", [])),
            }
            for s in segments
        ]
        if len(segments) > 1
        or any(
            s["start_us"] != 0 or s["end_us"] != record.get("duration_us")
            for s in segments
        )
        else [],
        "note": record.get("note", ""),
    }


class SourceCatalog:
    locations: ClassVar[dict[str, Path]] = {}
    active_connections: ClassVar[threading.local] = threading.local()

    def __init__(self, project, store_root: Path | None = None):
        self.project = project
        root = Path(
            os.environ.get("SUNNY_SOURCE_CATALOG_ROOT")
            or (
                Path(__file__).resolve().parents[2]
                / "draft_ai_agent/artifacts/agent_jobs/source_catalog"
            )
        )
        if store_root is not None:
            root = Path(store_root) / "source_catalog"
        root = root.resolve()
        key = str(project.root).casefold()
        default_path = root / (fingerprint(key)[:24] + ".sqlite3")
        self.path = (
            default_path
            if store_root is not None
            else Path(
                getattr(
                    project,
                    "source_catalog_path",
                    self.locations.get(key, default_path),
                )
            )
        )
        self.path = self.path.resolve()
        if str(self.path).startswith("\\\\"):
            raise ValueError("Cache SQLite phải nằm trên ổ cục bộ, không đặt trên NAS.")
        if os.name == "nt":
            import ctypes

            if ctypes.windll.kernel32.GetDriveTypeW(str(self.path.anchor)) == 4:
                raise ValueError(
                    "Cache SQLite phải nằm trên ổ cục bộ, không dùng ổ mạng được ánh xạ."
                )
        self.locations[key] = self.path
        project.source_catalog_path = self.path

    def _active(self):
        return getattr(self.active_connections, "connections", {}).get(str(self.path))

    def _ensure_schema(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=30)) as c, c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
                CREATE TABLE IF NOT EXISTS assets (sha TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS records (kind TEXT NOT NULL, key TEXT NOT NULL, revision INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(kind,key));
                CREATE TABLE IF NOT EXISTS history (kind TEXT NOT NULL, key TEXT NOT NULL, revision INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(kind,key,revision));
                CREATE TABLE IF NOT EXISTS imports (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """)

    def initialize(self):
        if self._active() is None:
            with self.transaction():
                pass

    @contextmanager
    def snapshot_read(self):
        if self._active() is not None:
            raise CatalogConflict("Đọc thư viện cần tách khỏi giao dịch sửa nguồn.")
        sync = CatalogSync(self.project, self.path)
        shared = sync.read_shared()
        if shared is None:
            raise CatalogConflict("Kho NAS chưa có danh mục đã xác minh.")
        sync.check_legacy(shared["legacy_fingerprints"])
        if self.path.is_file():
            with closing(
                sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=5)
            ) as local:
                meta = dict(local.execute("SELECT key,value FROM meta"))
            revision = int(meta.get("shared_revision", 0))
            if shared["shared_revision"] < revision or (
                shared["shared_revision"] == revision
                and shared["snapshot_fingerprint"] != meta.get("shared_fingerprint")
            ):
                raise CatalogConflict(
                    "Phiên bản danh mục NAS đã lùi hoặc khác cache; cần đối chiếu."
                )
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.executescript("""
                CREATE TABLE assets (sha TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE records (kind TEXT NOT NULL, key TEXT NOT NULL, revision INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(kind,key));
                CREATE TABLE history (kind TEXT NOT NULL, key TEXT NOT NULL, revision INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(kind,key,revision));
            """)
            sync.apply(connection, shared)
            connection.execute("PRAGMA query_only=ON")
            connections = getattr(self.active_connections, "connections", {})
            self.active_connections.connections = connections
            connections[str(self.path)] = connection
            try:
                yield shared
            finally:
                connections.pop(str(self.path), None)
        current = sync.read_shared()
        if current is None or (
            current["shared_revision"],
            current["snapshot_fingerprint"],
        ) != (shared["shared_revision"], shared["snapshot_fingerprint"]):
            raise CatalogConflict(
                "Danh mục NAS vừa đổi; tải lại thư viện trước khi chọn."
            )
        sync.check_legacy(shared["legacy_fingerprints"])

    @contextmanager
    def transaction(self):
        active = self._active()
        if active is not None:
            from uuid import uuid4

            savepoint = "nested_" + uuid4().hex
            active.execute(f"SAVEPOINT {savepoint}")
            try:
                yield active
                active.execute(f"RELEASE SAVEPOINT {savepoint}")
            except BaseException:
                active.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
                active.execute(f"RELEASE SAVEPOINT {savepoint}")
                raise
            return
        self._ensure_schema()
        sync = CatalogSync(self.project, self.path)
        with sync.lock(), closing(sqlite3.connect(self.path, timeout=30)) as c:
            connections = getattr(self.active_connections, "connections", {})
            self.active_connections.connections = connections
            try:
                c.execute("BEGIN IMMEDIATE")
                previous, _ = sync.refresh(c)
                connections[str(self.path)] = c
                yield c
                sync.publish(c, previous)
                c.commit()
            except BaseException:
                c.rollback()
                raise
            finally:
                connections.pop(str(self.path), None)

    @contextmanager
    def read(self):
        active = self._active()
        if active is not None:
            yield active
            return
        self.initialize()
        with closing(
            sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=15)
        ) as c:
            c.execute("BEGIN")
            connections = getattr(self.active_connections, "connections", {})
            self.active_connections.connections = connections
            connections[str(self.path)] = c
            try:
                yield c
            finally:
                connections.pop(str(self.path), None)

    def record(self, kind: str, key: str, c=None) -> dict | None:
        if c is None:
            with self.read() as connection:
                return self.record(kind, key, connection) if connection else None
        row = c.execute(
            "SELECT data FROM records WHERE kind=? AND key=?", (kind, key)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def records(self, kind: str) -> list[dict]:
        with self.read() as c:
            return (
                [
                    json.loads(r[0])
                    for r in c.execute(
                        "SELECT data FROM records WHERE kind=? ORDER BY key", (kind,)
                    )
                ]
                if c
                else []
            )

    def save_record(
        self, kind: str, key: str, expected: int, payload: dict, c=None
    ) -> dict:
        if c is None:
            with self.transaction() as connection:
                return self.save_record(kind, key, expected, payload, connection)
        current = self.record(kind, key, c)
        digest = fingerprint(payload)
        if expected != (current["revision"] if current else 0):
            raise CatalogConflict(
                "Dữ liệu đã đổi ở máy khác. Tải lại và đối chiếu trước khi lưu."
            )
        if current and current.get("payload_fingerprint") == digest:
            return current
        record = payload | {
            "policy": "confirmed_product_scope_v1",
            "revision": expected + 1,
            "confirmed_at": now(),
            "payload_fingerprint": digest,
        }
        encoded = json.dumps(record, ensure_ascii=False)
        c.execute(
            "INSERT INTO history VALUES(?,?,?,?)", (kind, key, expected + 1, encoded)
        )
        c.execute(
            "INSERT INTO records VALUES(?,?,?,?) ON CONFLICT(kind,key) DO UPDATE SET revision=excluded.revision,data=excluded.data",
            (kind, key, expected + 1, encoded),
        )
        return record

    def assets(self) -> dict[str, dict]:
        with self.read() as c:
            return (
                {
                    r[0]: json.loads(r[1])
                    for r in c.execute("SELECT sha,data FROM assets")
                }
                if c
                else {}
            )

    def preview_asset(self, sha: str, *, snapshot_only: bool = False) -> dict | None:
        if (
            not isinstance(sha, str)
            or len(sha) != 64
            or any(c not in "0123456789abcdef" for c in sha)
        ):
            raise ValueError("Mã video preview chưa hợp lệ.")
        if snapshot_only:
            with self.snapshot_read():
                row = self._active().execute(
                    "SELECT data FROM assets WHERE sha=?", (sha,)
                ).fetchone()
            return json.loads(row[0]) if row else None
        if not self.path.is_file():
            self.initialize()
        with closing(
            sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=15)
        ) as connection:
            row = connection.execute(
                "SELECT data FROM assets WHERE sha=?", (sha,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def add_asset(self, asset: dict, c):
        path = Path(asset["path"]).resolve(strict=True)
        if not path.is_relative_to(self.project.broll.resolve()):
            raise ValueError("Video phải thuộc kho của dự án.")
        c.execute(
            "INSERT INTO assets VALUES(?,?) ON CONFLICT(sha) DO UPDATE SET data=excluded.data",
            (asset["sha256"], json.dumps(asset, ensure_ascii=False)),
        )

    def snapshot_covers_index(self, shared: dict, index: dict | None) -> bool:
        if not isinstance(shared, dict) or not isinstance(index, dict):
            return False
        assets = shared.get("assets") or {}
        records = shared.get("records") or {}
        identities = {
            str(row.get("source_hash") or "")
            for row in records.get("identities", [])
            if isinstance(row, dict)
        }
        for item in index.get("items") or []:
            sha = str(item.get("sha256") or "")
            if not sha:
                continue
            if sha not in assets or sha not in identities:
                return False
        return True

    def migrate(self, stock: dict):
        self.initialize()
        with self.transaction() as c:
            existing_assets = {
                row[0]: json.loads(row[1])
                for row in c.execute("SELECT sha,data FROM assets")
            }
            existing_identities = {
                row[0]
                for row in c.execute(
                    "SELECT key FROM records WHERE kind='identities'"
                )
            }
            for item in stock["items"]:
                sha = item["sha256"]
                old_obj = existing_assets.get(sha)
                item_path = str(item.get("path") or "")
                old_path = str((old_obj or {}).get("path") or "")
                same_path = bool(
                    old_obj
                    and old_path
                    and item_path
                    and os.path.normcase(os.path.normpath(old_path))
                    == os.path.normcase(os.path.normpath(item_path))
                )
                if not same_path and (
                    not old_obj or not Path(old_path).is_file()
                ) and Path(item_path).is_file():
                    self.add_asset(
                        {
                            k: v
                            for k, v in item.items()
                            if k not in {"preview_url", "identity", "segments"}
                        },
                        c,
                    )
                if sha in existing_identities:
                    continue
                segments = item.get("segments", [])
                codes = {v for s in segments for v in s.get("sku_ids", [])}
                folder_name = item.get("variant_folder", "")
                if (
                    len(codes) == 1
                    and folder_name
                    and folder_name.casefold()
                    not in {"mac_dinh", "mặc_định", "default"}
                ):
                    sku_id = next(iter(codes))
                    variant_key = (
                        "T_" + fingerprint(["variant", sku_id, folder_name])[:20]
                    )
                    if not self.record("terms", variant_key, c):
                        self.save_record(
                            "terms",
                            variant_key,
                            0,
                            {
                                "id": variant_key,
                                "kind": "variant",
                                "group": "",
                                "sku_id": sku_id,
                                "name": folder_name.replace("_", " "),
                                "active": True,
                            },
                            c,
                        )
                    segments = [
                        s | {"variant_ids": s.get("variant_ids") or [variant_key]}
                        for s in segments
                    ]
                payload = {
                    "source_hash": sha,
                    "duration_us": item["duration_us"],
                    "segments": segments,
                    "state": (
                        "conflict"
                        if len(codes) > 1
                        else "catalog_confirmed"
                        if item["identity_state"]
                        in {"missing_file", "inactive_product"}
                        and len(codes) == 1
                        else "conflict"
                        if item["identity_state"]
                        in {"missing_file", "inactive_product"}
                        else item["identity_state"]
                    ),
                    "note": "Nhập từ kho cũ; giữ nguyên tệp và lịch sử gốc.",
                    "legacy_sku_ids": item.get("catalog_sku_ids", []),
                }
                self.save_record("identities", sha, 0, payload, c)
            folder = self.project.catalog / "PRODUCT_SCOPE/intents"
            for path in folder.glob("ND_*.json"):
                record = json.loads(path.read_text(encoding="utf-8"))
                key = path.stem
                if not self.record("intents", key, c):
                    encoded = json.dumps(record, ensure_ascii=False)
                    c.execute(
                        "INSERT INTO records VALUES(?,?,?,?)",
                        ("intents", key, record["revision"], encoded),
                    )
                    c.execute(
                        "INSERT OR IGNORE INTO history VALUES(?,?,?,?)",
                        ("intents", key, record["revision"], encoded),
                    )
            c.execute("INSERT OR REPLACE INTO meta VALUES('schema','2')")
        self._seed_terms(stock)

    def _seed_terms(self, stock):
        path = self.project.taxonomy_path
        taxonomy = (
            json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
        )
        groups = {
            "color": taxonomy.get("colors", []),
            "quality": taxonomy.get("variants", []),
            "condition": taxonomy.get("others", []),
        } | taxonomy.get("custom_groups", {})
        actions = set()
        for item in stock["items"]:
            for segment in item.get("segments", []):
                actions.update(segment.get("actions", []))
                for key, value in segment.get("attributes", {}).items():
                    groups[key] = values(groups.get(key, []) + values(value))
        with self.transaction() as c:
            for action in sorted(actions):
                action_key = "T_" + fingerprint(["action", action.casefold()])[:20]
                if not self.record("terms", action_key, c):
                    self.save_record(
                        "terms",
                        action_key,
                        0,
                        {
                            "id": action_key,
                            "kind": "action",
                            "group": "",
                            "sku_id": "",
                            "name": action,
                            "active": True,
                        },
                        c,
                    )
            for group, choices in groups.items():
                for name in values(choices):
                    key = "T_" + fingerprint(["attribute", group, name.casefold()])[:20]
                    if not self.record("terms", key, c):
                        self.save_record(
                            "terms",
                            key,
                            0,
                            {
                                "id": key,
                                "kind": "attribute",
                                "group": group,
                                "name": name,
                                "sku_id": "",
                                "active": True,
                            },
                            c,
                        )

    def validate_metadata(self, data: dict, duration_us: int) -> SourceMetadata:
        meta = SourceMetadata.model_validate(data)
        if meta.sku_id not in {s["sku_id"] for s in self.project.skus()}:
            raise ValueError("Chọn đúng một sản phẩm đang sử dụng.")
        terms = {
            r["id"]: r for r in self.records("terms") if r.get("kind") == "variant"
        }
        for variant in meta.variant_ids + [
            v for s in meta.segments for v in s.variant_ids
        ]:
            term = terms.get(variant)
            if not term or not term.get("active") or term.get("sku_id") != meta.sku_id:
                raise ValueError("Biến thể phải đang sử dụng và thuộc đúng sản phẩm.")
        ordered = sorted(meta.segments, key=lambda s: s.start_us)
        for i, segment in enumerate(ordered):
            if (
                segment.start_us >= segment.end_us
                or segment.end_us > duration_us
                or (i and ordered[i - 1].end_us > segment.start_us)
            ):
                raise ValueError(
                    "Các đoạn phải nằm trong video, có thời lượng dương và không chồng nhau."
                )
        meta.segments = ordered
        return meta

    def save_metadata(
        self, sha: str, expected: int, metadata: dict, duration_us: int, c=None
    ) -> dict:
        meta = self.validate_metadata(metadata, duration_us)
        segments = meta.segments or [
            {
                "start_us": 0,
                "end_us": duration_us,
                "variant_ids": meta.variant_ids,
                "attributes": meta.attributes,
                "actions": meta.actions,
            }
        ]
        segments = [
            (s.model_dump() if hasattr(s, "model_dump") else s)
            | {"sku_ids": [meta.sku_id], "neutral": False}
            for s in segments
        ]
        for segment in segments:
            segment["ambiguous_labels"] = len(
                segment.get("variant_ids", [])
            ) > 1 or any(len(values(v)) > 1 for v in segment["attributes"].values())
        return self.save_record(
            "identities",
            sha,
            expected,
            {
                "source_hash": sha,
                "duration_us": duration_us,
                "metadata": meta.model_dump(),
                "segments": segments,
                "state": "confirmed",
                "note": meta.note,
            },
            c,
        )

    def overlay(self, stock: dict) -> dict:
        with self.read():
            assets = self.assets()
            identities = {r["source_hash"]: r for r in self.records("identities")}
        current = {i["sha256"]: i for i in stock["items"]}
        active = {p["sku_id"] for p in self.project.skus()}
        # Single Win32 FindNextFileW scandir pass over broll gets size+mtime_ns with ZERO per-file SMB stat() round-trips!
        broll_stat_map: dict[str, list[int]] = {}
        try:
            stack = [str(self.project.broll)]
            while stack:
                cur = stack.pop()
                try:
                    with os.scandir(cur) as it:
                        for entry in it:
                            if entry.name.startswith("."):
                                continue
                            try:
                                if entry.is_dir(follow_symlinks=False):
                                    stack.append(entry.path)
                                elif entry.is_file(follow_symlinks=False):
                                    st = entry.stat(follow_symlinks=False)
                                    broll_stat_map[os.path.normcase(os.path.normpath(entry.path))] = [
                                        st.st_size,
                                        st.st_mtime_ns,
                                    ]
                            except OSError:
                                continue
                except OSError:
                    continue
        except OSError:
            broll_stat_map = {}

        def _fast_stamp(p_str: str) -> list[int] | None:
            if not p_str:
                return None
            key = os.path.normcase(os.path.normpath(p_str))
            hit = broll_stat_map.get(key)
            if hit is not None:
                return hit
            if broll_stat_map:
                # Path under broll wasn't found during full scandir; only fallback-stat if outside broll
                return None
            try:
                p = Path(p_str)
                if p.is_file():
                    st = p.stat()
                    return [st.st_size, st.st_mtime_ns]
            except OSError:
                pass
            return None

        result = []
        for sha in sorted(set(assets) | set(current)):
            item = dict(current.get(sha) or assets[sha])
            stored = assets.get(sha)
            item_stamp = _fast_stamp(str(item.get("path") or ""))
            if stored and item_stamp is None:
                stored_path = str(stored.get("path") or "")
                if os.path.normcase(os.path.normpath(stored_path)) != os.path.normcase(os.path.normpath(str(item.get("path") or ""))):
                    stored_stamp = _fast_stamp(stored_path)
                    if stored_stamp is not None:
                        item.update(stored)
                        item_stamp = stored_stamp
            record = identities.get(sha)
            if record:
                item.update(
                    identity=record,
                    identity_revision=record["revision"],
                    identity_state=record.get("state", "confirmed"),
                    segments=record.get("segments", []),
                    label_fingerprint=fingerprint(record),
                )
                item["catalog_sku_ids"] = sorted(
                    {v for s in item["segments"] for v in s["sku_ids"]}
                ) or record.get("legacy_sku_ids", [])
            else:
                item.setdefault("segments", [])
                item.setdefault("identity_revision", 0)
                item.setdefault("identity", None)
                item.setdefault("catalog_sku_ids", [])
                item.setdefault("identity_state", "conflict")
            codes = {
                v for segment in item.get("segments", []) for v in segment["sku_ids"]
            }
            if len(codes) > 1:
                item["identity_state"] = "conflict"
            elif item.get("identity_state") in {"missing_file", "inactive_product"}:
                item["identity_state"] = (
                    "catalog_confirmed" if len(codes) == 1 else "conflict"
                )
            if item_stamp is None:
                item["identity_state"] = "missing_file"
                item["file_stamp"] = None
            else:
                item["file_stamp"] = item_stamp
            if {v for s in item.get("segments", []) for v in s["sku_ids"]} - active:
                item["identity_state"] = "inactive_product"
            item.setdefault("duplicate_paths", [item["path"]])
            item.setdefault("asset_id", "BR_" + sha[:16])
            item.setdefault("label_fingerprint", fingerprint(item.get("segments", [])))
            item["metadata"] = label_metadata(record or item.get("identity"))
            result.append(item)
        return stable_inventory(
            stock
            | {
                "items": result,
                "conflict_count": sum(
                    i["identity_state"] == "conflict" for i in result
                ),
            }
        )

    def save_term(self, command: dict) -> dict:
        kind = command.get("kind")
        name = str(command.get("name", "")).strip()
        group = str(command.get("group", "")).strip()
        sku = str(command.get("sku_id", ""))
        if (
            kind not in {"variant", "attribute", "action"}
            or not 0 < len(name) <= 150
            or (kind == "attribute" and not 0 < len(group) <= 100)
        ):
            raise ValueError("Điền tên và nhóm nhãn hợp lệ.")
        if kind == "variant" and sku not in {s["sku_id"] for s in self.project.skus()}:
            raise ValueError("Biến thể cần một sản phẩm đang sử dụng.")
        key = (
            command.get("id")
            or "T_" + fingerprint([kind, group, sku, name.casefold()])[:20]
        )
        if not isinstance(key, str) or not key.startswith("T_") or len(key) > 50:
            raise ValueError("Mã nhãn chưa hợp lệ.")
        return self.save_record(
            "terms",
            key,
            int(command.get("expected_revision", 0)),
            {
                "id": key,
                "kind": kind,
                "group": group,
                "sku_id": sku,
                "name": name,
                "active": bool(command.get("active", True)),
            },
        )

    def affected(self, sha: str) -> list[str]:
        return sorted(
            {
                r["content_id"]
                for r in self.records("links")
                if sha in r["source_hashes"]
            }
            | {
                r["content_id"]
                for r in self.records("intents")
                if sha in r.get("intent", {}).get("source_hashes", [])
            }
        )

    def undo(self, sha: str, expected: int) -> dict:
        with self.transaction() as c:
            current = self.record("identities", sha, c)
            if not current or current["revision"] != expected:
                raise CatalogConflict("Nhãn đã đổi. Tải lại trước khi hoàn tác.")
            previous = c.execute(
                "SELECT data FROM history WHERE kind='identities' AND key=? AND revision<? ORDER BY revision DESC LIMIT 1",
                (sha, expected),
            ).fetchone()
            if not previous:
                raise ValueError("Chưa có phiên bản trước để hoàn tác.")
            payload = json.loads(previous[0])
            for key in ("revision", "confirmed_at", "payload_fingerprint", "policy"):
                payload.pop(key, None)
            return self.save_record("identities", sha, expected, payload, c)

    def put_import(self, data: dict, c=None):
        if c is None:
            if not self.path.is_file():
                self._ensure_schema()
            with (
                closing(sqlite3.connect(self.path, timeout=30)) as connection,
                connection,
            ):
                return self.put_import(data, connection)
        c.execute(
            "INSERT INTO imports VALUES(?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
            (data["id"], json.dumps(data, ensure_ascii=False)),
        )

    def get_import(self, key: str) -> dict:
        if len(key) != 32 or any(v not in "0123456789abcdef" for v in key):
            raise ValueError("Mã lô chưa hợp lệ.")
        if not self.path.is_file():
            raise ValueError("Lô phân loại không thuộc dự án này.")
        with closing(
            sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=15)
        ) as c:
            row = c.execute("SELECT data FROM imports WHERE id=?", (key,)).fetchone()
        if not row:
            raise ValueError("Lô phân loại không thuộc dự án này.")
        return json.loads(row[0])

    def mirror(self):
        if self._active() is not None:
            return "pending"
        try:
            sync = CatalogSync(self.project, self.path)
            with sync.lock():
                snapshot = sync.read_shared()
                if snapshot is None:
                    return "pending"
                sync.check_legacy(snapshot["legacy_fingerprints"])
                durable_json(sync.folder / "catalog_shared_backup.json", snapshot)
            return "ready"
        except OSError:
            return "pending"

    def summary(self, stock: dict) -> dict:
        terms = self.records("terms")
        names = {r["id"]: r["name"] for r in terms}
        rows = []
        for sku in self.project.skus():
            items = [
                i
                for i in stock["items"]
                if sku["sku_id"]
                in {s for seg in i.get("segments", []) for s in seg["sku_ids"]}
            ]
            variants, attrs, actions = (
                defaultdict(set),
                defaultdict(lambda: defaultdict(set)),
                defaultdict(set),
            )
            for item in items:
                sha = item["sha256"]
                for segment in item["segments"]:
                    for variant in segment.get("variant_ids", []):
                        variants[variant].add(sha)
                    for key, choices in segment.get("attributes", {}).items():
                        for choice in values(choices):
                            attrs[key][choice].add(sha)
                    for action in segment.get("actions", []):
                        actions[action].add(sha)
            rows.append(
                {
                    "sku_id": sku["sku_id"],
                    "name": sku["name"],
                    "total": len(items),
                    "variants": [
                        {"id": k, "name": names.get(k, k), "count": len(v)}
                        for k, v in variants.items()
                    ],
                    "attributes": {
                        k: [{"name": n, "count": len(v)} for n, v in group.items()]
                        for k, group in attrs.items()
                    },
                    "actions": [
                        {"name": k, "count": len(v)} for k, v in actions.items()
                    ],
                }
            )
        return {
            "total": len(stock["items"]),
            "ready": sum(
                i["identity_state"] in {"confirmed", "catalog_confirmed"}
                for i in stock["items"]
            ),
            "states": dict(Counter(i["identity_state"] for i in stock["items"])),
            "skus": rows,
        }


def stable_inventory(stock: dict) -> dict:
    snapshot = [
        {
            k: item.get(k)
            for k in (
                "sha256",
                "path",
                "file_stamp",
                "identity_state",
                "identity_revision",
                "label_fingerprint",
                "shoot_date",
            )
        }
        for item in sorted(stock["items"], key=lambda i: i["sha256"])
    ]
    return stock | {"revision": fingerprint(snapshot)}
