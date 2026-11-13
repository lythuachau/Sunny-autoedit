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

from .project import LOCAL_ZONE, atomic_json, fingerprint
from .source_models import SourceMetadata, values


class CatalogConflict(ValueError):
    pass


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
    mirror_locks: ClassVar[dict[str, threading.RLock]] = {}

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
        self.locations[key] = self.path
        project.source_catalog_path = self.path

    def initialize(self):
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
            backup = self.project.catalog / "SOURCE_CATALOG/catalog_backup.json"
            if (
                not c.execute("SELECT 1 FROM records LIMIT 1").fetchone()
                and backup.is_file()
            ):
                snapshot = json.loads(backup.read_text(encoding="utf-8"))
                if snapshot.get("schema_version") != 2:
                    raise ValueError(
                        "Bản sao metadata cần đúng phiên bản trước khi phục hồi."
                    )
                for sha, asset in snapshot.get("assets", {}).items():
                    path = (
                        (self.project.broll / asset.get("relative_path", "")).resolve()
                        if asset.get("relative_path")
                        else Path(asset["path"]).resolve()
                    )
                    if not path.is_relative_to(self.project.broll.resolve()):
                        raise ValueError("Đường dẫn metadata phục hồi không thuộc kho.")
                    asset["path"] = str(path)
                    c.execute(
                        "INSERT OR IGNORE INTO assets VALUES(?,?)",
                        (sha, json.dumps(asset, ensure_ascii=False)),
                    )
                for kind, records in snapshot.get("records", {}).items():
                    for record in records:
                        key = (
                            record.get("source_hash")
                            if kind == "identities"
                            else record.get("content_id")
                            if kind in {"links", "intents"}
                            else record.get("id")
                        )
                        if not key:
                            raise ValueError("Thiếu mã trong bản sao metadata.")
                        encoded = json.dumps(record, ensure_ascii=False)
                        c.execute(
                            "INSERT OR IGNORE INTO records VALUES(?,?,?,?)",
                            (kind, key, record["revision"], encoded),
                        )
                        c.execute(
                            "INSERT OR IGNORE INTO history VALUES(?,?,?,?)",
                            (kind, key, record["revision"], encoded),
                        )
                for row in snapshot.get("history", []):
                    c.execute(
                        "INSERT OR IGNORE INTO history VALUES(?,?,?,?)", tuple(row)
                    )

    @contextmanager
    def transaction(self):
        self.initialize()
        c = sqlite3.connect(self.path, timeout=30)
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    @contextmanager
    def read(self):
        c = (
            sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=15)
            if self.path.is_file()
            else None
        )
        try:
            yield c
        finally:
            if c:
                c.close()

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
        if current and current.get("payload_fingerprint") == digest:
            return current
        if expected != (current["revision"] if current else 0):
            raise CatalogConflict(
                "Dữ liệu đã đổi ở máy khác. Tải lại và đối chiếu trước khi lưu."
            )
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

    def add_asset(self, asset: dict, c):
        path = Path(asset["path"]).resolve(strict=True)
        if not path.is_relative_to(self.project.broll.resolve()):
            raise ValueError("Video phải thuộc kho của dự án.")
        c.execute(
            "INSERT INTO assets VALUES(?,?) ON CONFLICT(sha) DO UPDATE SET data=excluded.data",
            (asset["sha256"], json.dumps(asset, ensure_ascii=False)),
        )

    def migrate(self, stock: dict):
        self.initialize()
        with self.transaction() as c:
            for item in stock["items"]:
                sha = item["sha256"]
                old = c.execute(
                    "SELECT data FROM assets WHERE sha=?", (sha,)
                ).fetchone()
                if (not old or not Path(json.loads(old[0])["path"]).is_file()) and Path(
                    item["path"]
                ).is_file():
                    self.add_asset(
                        {
                            k: v
                            for k, v in item.items()
                            if k not in {"preview_url", "identity", "segments"}
                        },
                        c,
                    )
                if self.record("identities", sha, c):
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
        if not self.path.is_file():
            return stable_inventory(stock)
        assets = self.assets()
        current = {i["sha256"]: i for i in stock["items"]}
        identities = {r["source_hash"]: r for r in self.records("identities")}
        active = {p["sku_id"] for p in self.project.skus()}
        result = []
        for sha in sorted(set(assets) | set(current)):
            item = dict(current.get(sha) or assets[sha])
            stored = assets.get(sha)
            if (
                stored
                and not Path(item["path"]).is_file()
                and Path(stored["path"]).is_file()
            ):
                item.update(stored)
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
            codes = {
                v for segment in item.get("segments", []) for v in segment["sku_ids"]
            }
            if len(codes) > 1:
                item["identity_state"] = "conflict"
            elif item["identity_state"] in {"missing_file", "inactive_product"}:
                item["identity_state"] = (
                    "catalog_confirmed" if len(codes) == 1 else "conflict"
                )
            path = Path(item["path"])
            if not path.is_file():
                item["identity_state"] = "missing_file"
                item["file_stamp"] = None
            else:
                stat = path.stat()
                item["file_stamp"] = [stat.st_size, stat.st_mtime_ns]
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
            with self.transaction() as connection:
                return self.put_import(data, connection)
        c.execute(
            "INSERT INTO imports VALUES(?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
            (data["id"], json.dumps(data, ensure_ascii=False)),
        )

    def get_import(self, key: str) -> dict:
        if len(key) != 32 or any(v not in "0123456789abcdef" for v in key):
            raise ValueError("Mã lô chưa hợp lệ.")
        with self.read() as c:
            row = (
                c.execute("SELECT data FROM imports WHERE id=?", (key,)).fetchone()
                if c
                else None
            )
        if not row:
            raise ValueError("Lô phân loại không thuộc dự án này.")
        return json.loads(row[0])

    def mirror(self):
        try:
            lock = self.mirror_locks.setdefault(str(self.path), threading.RLock())
            with lock:
                with self.read() as c:
                    if not c:
                        return "pending"
                    c.execute("BEGIN")
                    snapshot = {
                        "schema_version": 2,
                        "project_root": str(self.project.root),
                        "at": now(),
                        "assets": {
                            r[0]: json.loads(r[1])
                            for r in c.execute("SELECT sha,data FROM assets")
                        },
                        "history": c.execute(
                            "SELECT kind,key,revision,data FROM history ORDER BY kind,key,revision"
                        ).fetchall(),
                        "records": {
                            kind: [
                                json.loads(r[0])
                                for r in c.execute(
                                    "SELECT data FROM records WHERE kind=?", (kind,)
                                )
                            ]
                            for kind in ("identities", "intents", "links", "terms")
                        },
                    }
                atomic_json(
                    self.project.catalog / "SOURCE_CATALOG/catalog_backup.json",
                    snapshot,
                )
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
