from __future__ import annotations

import json
import mimetypes
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .editor_operations import workflow_lock
from .media import file_hash
from .project import LOCAL_ZONE, atomic_json, fingerprint
from .source_models import values

POLICY = "confirmed_product_scope_v1"
SKU = r"^(?:ID_\d+|[A-Z]+\d{3,})$"
HASH = r"^[0-9a-f]{64}$"


class ScopeModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class SceneRule(ScopeModel):
    quote: str = Field(min_length=1, max_length=4000)
    occurrence: int = Field(default=1, ge=1, le=100)
    kind: Literal["product", "comparison", "neutral", "metaphor", "negated"] = "product"
    sku_ids: list[str] = Field(default_factory=list, max_length=20)
    required_attributes: dict[str, list[str]] = Field(default_factory=dict)
    preferred_attributes: dict[str, list[str]] = Field(default_factory=dict)
    action: str = Field(default="", max_length=150)
    require_action: bool = False


class ProductIntent(ScopeModel):
    mode: Literal["single", "multi", "brand"] = "single"
    primary_sku_id: str = ""
    allowed_sku_ids: list[str] = Field(default_factory=list, max_length=50)
    required_attributes: dict[str, list[str]] = Field(default_factory=dict)
    preferred_attributes: dict[str, list[str]] = Field(default_factory=dict)
    source_hashes: list[str] = Field(default_factory=list, max_length=500)
    reuse_sources: bool = True
    scene_rules: list[SceneRule] = Field(default_factory=list, max_length=100)
    note: str = Field(min_length=1, max_length=4000)

    @model_validator(mode="after")
    def valid_scope(self):
        self.note = self.note.strip()
        if not self.note:
            raise ValueError("Điền ghi nhận xác nhận sản phẩm.")
        self.allowed_sku_ids = list(dict.fromkeys(self.allowed_sku_ids))
        if self.mode != "brand" and self.primary_sku_id not in self.allowed_sku_ids:
            raise ValueError("Chọn sản phẩm chính trong danh sách được phép.")
        if self.mode == "single" and self.allowed_sku_ids != [self.primary_sku_id]:
            raise ValueError("Bài một sản phẩm chỉ cho phép đúng một mã.")
        if self.mode == "brand" and self.primary_sku_id:
            raise ValueError(
                "Bài thương hiệu dùng danh sách sản phẩm cho phép, không gán sản phẩm chính."
            )
        if any(not re.fullmatch(SKU, sku) for sku in self.allowed_sku_ids):
            raise ValueError("Mã sản phẩm chưa hợp lệ.")
        if any(not re.fullmatch(HASH, sha) for sha in self.source_hashes):
            raise ValueError("Giỏ nguồn cần mã băm đầy đủ của video.")
        for group in (self.required_attributes, self.preferred_attributes):
            if len(group) > 20 or any(
                not k.strip()
                or len(k) > 100
                or not values
                or len(values) > 30
                or any(not v.strip() or len(v) > 200 for v in values)
                for k, values in group.items()
            ):
                raise ValueError("Thuộc tính cần tên và ít nhất một giá trị hợp lệ.")
        for rule in self.scene_rules:
            if (
                not rule.quote.strip()
                or len(rule.required_attributes) > 20
                or any(
                    not k.strip()
                    or len(k) > 100
                    or not values
                    or len(values) > 30
                    or any(not v.strip() or len(v) > 200 for v in values)
                    for k, values in (
                        rule.required_attributes | rule.preferred_attributes
                    ).items()
                )
            ):
                raise ValueError("Quy tắc cảnh cần câu và thuộc tính hợp lệ.")
            if set(rule.sku_ids) - set(self.allowed_sku_ids):
                raise ValueError("Quy tắc cảnh nhắc sản phẩm ngoài phạm vi bài.")
            if rule.kind in {"product", "comparison"} and not rule.sku_ids:
                raise ValueError(
                    "Cảnh sản phẩm/so sánh cần chọn sản phẩm được xuất hiện."
                )
            if rule.kind in {"metaphor", "negated"} and rule.sku_ids:
                raise ValueError(
                    "Ẩn dụ/phủ định không chuyển sang sản phẩm được nhắc tới."
                )
            if rule.require_action and not rule.action.strip():
                raise ValueError("Cảnh bắt buộc hành động cần tên hành động.")
        return self


class IntentCommand(ScopeModel):
    project_root: str = ""
    content_id: str = Field(pattern=r"^ND_[0-9a-f]{32}$")
    script_hash: str = Field(pattern=HASH)
    expected_revision: int = Field(ge=0, strict=True)
    confirmed: Literal[True]
    intent: ProductIntent


class SourceSegment(ScopeModel):
    start_us: int = Field(ge=0, strict=True)
    end_us: int = Field(gt=0, strict=True)
    sku_ids: list[str] = Field(default_factory=list, max_length=1)
    neutral: bool = False
    attributes: dict[str, str | list[str]] = Field(default_factory=dict)
    actions: list[str] = Field(default_factory=list, max_length=30)
    variant_ids: list[str] = Field(default_factory=list, max_length=30)
    ambiguous_labels: bool = False

    @model_validator(mode="after")
    def valid_segment(self):
        self.sku_ids = list(dict.fromkeys(self.sku_ids))
        if self.end_us <= self.start_us or self.neutral == bool(self.sku_ids):
            raise ValueError(
                "Đoạn nguồn cần khoảng thời gian và sản phẩm, hoặc xác nhận cảnh trung tính."
            )
        if any(not re.fullmatch(SKU, sku) for sku in self.sku_ids):
            raise ValueError("Mã sản phẩm nguồn chưa hợp lệ.")
        if (
            len(self.attributes) > 20
            or any(
                not k.strip()
                or not values(v)
                or len(k) > 100
                or any(len(x) > 200 for x in values(v))
                for k, v in self.attributes.items()
            )
            or any(not v.strip() or len(v) > 150 for v in self.actions)
        ):
            raise ValueError("Nhãn nguồn cần nội dung ngắn, rõ ràng.")
        self.ambiguous_labels = len(self.variant_ids) > 1 or any(
            len(values(v)) > 1 for v in self.attributes.values()
        )
        return self


class IdentityCommand(ScopeModel):
    project_root: str = ""
    source_hash: str = Field(pattern=HASH)
    expected_revision: int = Field(ge=0, strict=True)
    confirmed: Literal[True]
    segments: list[SourceSegment] = Field(min_length=1, max_length=100)
    note: str = Field(min_length=1, max_length=4000)


def text_key(value: str) -> str:
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", value).casefold()))


def quote_span(script: str, quote: str, occurrence: int = 1) -> tuple[int, int]:
    start = -1
    for _ in range(occurrence):
        start = script.find(quote, start + 1)
        if start < 0:
            raise ValueError(
                "Trích câu không còn khớp kịch bản; mở lại bài để xác nhận."
            )
    return start, start + len(quote)


class ProductScopeStore:
    def __init__(self, project):
        self.project = project
        self.folder = project.catalog / "PRODUCT_SCOPE"

    def _read(self, kind: str, key: str) -> dict | None:
        from .source_catalog import SourceCatalog

        current = SourceCatalog(self.project).record(kind, key)
        if current:
            return current
        path = self.folder / kind / f"{key}.json"
        if not path.is_file():
            return None
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("policy") != POLICY:
            raise ValueError("Phiên bản xác nhận sản phẩm chưa được hỗ trợ.")
        return record

    def intent(self, content_id: str, script_hash: str) -> dict:
        if not re.fullmatch(r"ND_[0-9a-f]{32}", content_id):
            raise ValueError("Mã hồ sơ chưa hợp lệ.")
        record = self._read("intents", content_id)
        active = {p["sku_id"] for p in self.project.skus()}
        current = bool(
            record
            and record["script_hash"] == script_hash
            and not (set(record["intent"]["allowed_sku_ids"]) - active)
        )
        return {
            "state": "confirmed" if current else "stale" if record else "unconfirmed",
            "revision": record["revision"] if record else 0,
            "record": record,
        }

    def identity(self, source_hash: str) -> dict | None:
        if not re.fullmatch(HASH, source_hash):
            raise ValueError("Mã băm nguồn chưa hợp lệ.")
        return self._read("identities", source_hash)

    def _save(self, kind: str, key: str, expected: int, payload: dict) -> dict:
        from .source_catalog import SourceCatalog

        catalog = SourceCatalog(self.project)
        catalog.initialize()
        if catalog.path.is_file():
            with catalog.transaction() as connection:
                record = catalog.save_record(kind, key, expected, payload, connection)
                if kind == "intents":
                    links = catalog.record("links", key, connection) or {}
                    hashes = payload["intent"].get("source_hashes", [])
                    catalog.save_record(
                        "links",
                        key,
                        links.get("revision", 0),
                        {
                            "content_id": key,
                            "script_hash": payload["script_hash"],
                            "source_hashes": hashes or links.get("source_hashes", []),
                            "allow_library": not bool(hashes),
                        },
                        connection,
                    )
            catalog.mirror()
            return record
        current = self._read(kind, key)
        digest = fingerprint(payload)
        if current and current.get("payload_fingerprint") == digest:
            return current
        if expected != (current["revision"] if current else 0):
            raise ValueError(
                "Nhãn đã được thay đổi ở máy khác; tải lại trước khi xác nhận."
            )
        record = payload | {
            "policy": POLICY,
            "revision": expected + 1,
            "confirmed_at": datetime.now(LOCAL_ZONE).isoformat(),
            "payload_fingerprint": digest,
        }
        atomic_json(
            self.folder / "history" / kind / key / f"{expected + 1}.json", record
        )
        atomic_json(self.folder / kind / f"{key}.json", record)
        return record

    def save_intent(self, command: IntentCommand) -> dict:
        with workflow_lock(self.project.root):
            packet = self.project.content(command.content_id)
            if packet["script_hash"] != command.script_hash:
                raise ValueError("Kịch bản đã đổi; xác nhận lại sản phẩm theo bản mới.")
            valid_skus = {p["sku_id"] for p in self.project.skus()}
            if set(command.intent.allowed_sku_ids) - valid_skus:
                raise ValueError(
                    "Có sản phẩm đã ngừng sử dụng hoặc chưa có trong danh mục."
                )
            spans = sorted(
                quote_span(packet["script"], r.quote, r.occurrence)
                for r in command.intent.scene_rules
            )
            if any(a[1] > b[0] for a, b in pairwise(spans)):
                raise ValueError(
                    "Các quy tắc cảnh chồng câu; chia thành từng đoạn rõ ràng."
                )
            return self._save(
                "intents",
                command.content_id,
                command.expected_revision,
                {
                    "content_id": command.content_id,
                    "script_hash": command.script_hash,
                    "intent": command.intent.model_dump(),
                },
            )

    def save_identity(self, command: IdentityCommand) -> dict:
        from .media import probe_media

        with workflow_lock(self.project.root):
            rows = [
                i
                for i in inventory(self.project).get("items", [])
                if i.get("sha256") == command.source_hash
            ]
            path = next(
                (
                    Path(i["path"]).resolve()
                    for i in rows
                    if Path(i.get("path", "")).is_file()
                ),
                None,
            )
            if (
                not path
                or not path.is_relative_to(self.project.broll.resolve())
                or file_hash(path) != command.source_hash
            ):
                raise ValueError(
                    "Nguồn đã đổi hoặc tệp thật chưa sẵn sàng; quét lại kho trước."
                )
            media = probe_media(path)
            valid_skus = {p["sku_id"] for p in self.project.skus()}
            segments = sorted(command.segments, key=lambda s: s.start_us)
            if len({sku for segment in segments for sku in segment.sku_ids}) > 1:
                raise ValueError(
                    "Mỗi video chỉ thuộc một sản phẩm; các đoạn chỉ phân biệt biến thể, thuộc tính và hành động."
                )
            if any(
                set(s.sku_ids) - valid_skus or s.end_us > media.duration_us
                for s in segments
            ) or any(a.end_us > b.start_us for a, b in pairwise(segments)):
                raise ValueError(
                    "Nhãn đoạn vượt thời lượng, chồng nhau hoặc có mã chưa hợp lệ."
                )
            return self._save(
                "identities",
                command.source_hash,
                command.expected_revision,
                {
                    "source_hash": command.source_hash,
                    "duration_us": media.duration_us,
                    "segments": [s.model_dump() for s in segments],
                    "note": command.note,
                },
            )


def legacy_inventory(project, index: dict | None = None) -> dict:
    index = index if index is not None else project.broll_metadata_index()
    groups = defaultdict(list)
    for item in index.get("items", []):
        if re.fullmatch(HASH, item.get("sha256", "")):
            groups[item["sha256"]].append(item)
    missing = []
    for path in sorted(project.records.glob("SRC_*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if not record.get("metadata_confirmed"):
            continue
        for asset in record.get("assets", []):
            digest = asset.get("sha256", "")
            rel = asset.get("relative_path", "")
            target = (
                (project.broll / rel).resolve() if rel else Path(asset.get("path", ""))
            )
            if not target.is_file():
                missing.append(
                    {
                        "source_hash": digest,
                        "relative_path": rel,
                        "source_batch_id": record.get("source_batch_id", ""),
                    }
                )
                if digest in groups:
                    groups[digest].append(
                        asset
                        | {
                            "sku_id": record.get("sku_id", ""),
                            "path": str(target),
                            "raw_attributes": record.get("raw_attributes")
                            or record.get("attributes")
                            or {},
                            "description": record.get("description", ""),
                            "shoot_date": record.get("shoot_date", ""),
                        }
                    )
    from .source_catalog import SourceCatalog
    identities = {row["source_hash"]: row for row in SourceCatalog(project).records("identities")}
    result = []
    active = {p["sku_id"] for p in project.skus()}
    for digest, rows in sorted(groups.items()):
        live = []
        for row in rows:
            path = Path(row.get("path", "")).resolve()
            if path.is_relative_to(project.broll.resolve()) and path.is_file():
                live.append(row)
        row = (live or rows)[0]
        attrs = defaultdict(set)
        for source in rows:
            for key, value in (
                source.get("raw_attributes") or source.get("attributes") or {}
            ).items():
                if value:
                    attrs[key].update(text_key(v) for v in values(value))
        skus = sorted({r["sku_id"] for r in rows if r.get("sku_id")})
        identity = identities.get(digest)
        conflict = len(skus) != 1 or any(len(v) > 1 for v in attrs.values())
        state = (
            identity.get("state", "confirmed")
            if identity
            else "conflict"
            if conflict
            else "catalog_confirmed"
        )
        path = Path(row.get("path", "")).resolve()
        stat = path.stat() if live else None
        duration = int(row.get("duration_us", 0))
        segments = (
            identity["segments"]
            if identity
            else []
            if conflict
            else [
                {
                    "start_us": 0,
                    "end_us": duration,
                    "sku_ids": skus,
                    "neutral": False,
                    "attributes": row.get("raw_attributes")
                    or row.get("attributes")
                    or {},
                    "actions": [],
                }
            ]
        )
        if not live:
            state = "missing_file"
        elif {s for segment in segments for s in segment["sku_ids"]} - active:
            state = "inactive_product"
        result.append(
            {
                **row,
                "sha256": digest,
                "path": str(path),
                "file_name": path.name,
                "duration_us": duration,
                "identity_state": state,
                "identity_revision": identity["revision"] if identity else 0,
                "identity": identity,
                "segments": segments,
                "catalog_sku_ids": skus,
                "duplicate_paths": sorted(
                    {str(Path(r["path"]).resolve()) for r in live}
                ),
                "file_stamp": [stat.st_size, stat.st_mtime_ns] if stat else None,
                "label_fingerprint": fingerprint(
                    {
                        "identity": identity,
                        "skus": skus,
                        "labels": sorted((k, sorted(v)) for k, v in attrs.items()),
                        "segments": segments,
                    }
                ),
            }
        )
    return {
        "items": result,
        "missing_references": missing,
        "conflict_count": sum(i["identity_state"] == "conflict" for i in result),
        "revision": fingerprint(result),
    }


def inventory(project, index: dict | None = None) -> dict:
    from .source_catalog import SourceCatalog

    catalog = SourceCatalog(project)
    with catalog.read():
        return catalog.overlay(legacy_inventory(project, index))


def scene_scope(intent: ProductIntent, script: str, start: int, end: int) -> dict:
    rules = []
    for rule in intent.scene_rules:
        left, right = quote_span(script, rule.quote, rule.occurrence)
        if start < right and end > left:
            rules.append(rule)
    requirements = dict(intent.required_attributes)
    preferences = dict(intent.preferred_attributes)
    default = (
        [intent.primary_sku_id] if intent.primary_sku_id else intent.allowed_sku_ids
    )
    result = {
        "sku_ids": default,
        "neutral": intent.mode == "brand",
        "required_attributes": requirements,
        "preferred_attributes": preferences,
        "action": "",
        "require_action": False,
        "kind": "primary" if default else "neutral",
        "ambiguous": False,
    }
    if rules:
        signatures = {
            (
                tuple(r.sku_ids),
                r.kind,
                r.action,
                r.require_action,
                fingerprint(r.required_attributes),
                fingerprint(r.preferred_attributes),
            )
            for r in rules
        }
        if len(signatures) > 1:
            return result | {"ambiguous": True}
        rule = rules[0]
        left, right = quote_span(script, rule.quote, rule.occurrence)
        if rule.kind in {"product", "comparison", "neutral"} and (
            start < left or end > right
        ):
            return result | {"ambiguous": True}
        if rule.kind in {"product", "comparison"}:
            result.update(sku_ids=rule.sku_ids, neutral=False)
        elif rule.kind == "neutral":
            result.update(sku_ids=[], neutral=True)
        result.update(
            kind=rule.kind, action=rule.action, require_action=rule.require_action
        )
        requirements.update(rule.required_attributes)
        preferences.update(rule.preferred_attributes)
    return result


def evaluate_sources(
    stock: dict,
    intent_status: dict,
    *,
    script: str,
    day: str,
    source_policy: str = "prefer_same_day",
    script_start: int = 0,
    script_end: int | None = None,
) -> dict:
    confirmed = intent_status["state"] == "confirmed"
    intent = (
        ProductIntent.model_validate(intent_status["record"]["intent"])
        if confirmed
        else None
    )
    scope = (
        scene_scope(
            intent,
            script,
            script_start,
            len(script) if script_end is None else script_end,
        )
        if intent
        else {}
    )
    accepted, rejected = [], []
    for item in stock["items"]:
        reason = ""
        if not confirmed:
            reason = (
                "Chờ xác nhận sản phẩm của bài"
                if intent_status["state"] == "unconfirmed"
                else "Kịch bản đã đổi, cần xác nhận lại sản phẩm"
            )
        elif scope.get("ambiguous"):
            reason = "Nhịp cảnh giao nhiều quy tắc sản phẩm, cần chia cảnh rõ hơn"
        elif item["identity_state"] not in {"confirmed", "catalog_confirmed"}:
            reason = {
                "conflict": "Cùng video mang nhãn sản phẩm/thuộc tính xung đột",
                "missing_file": "Tệp nguồn chưa sẵn sàng",
                "inactive_product": "Sản phẩm nguồn đã ngừng sử dụng",
            }.get(item["identity_state"], "Chưa xác nhận nhãn nguồn")
        elif intent.source_hashes and item["sha256"] not in intent.source_hashes:
            reason = "Ngoài giỏ nguồn đã cho phép"
        elif source_policy == "same_day" and item.get("shoot_date") != day:
            reason = "Ngoài chính sách ngày quay"
        if reason:
            rejected.append(
                {
                    "source_hash": item["sha256"],
                    "file_name": item["file_name"],
                    "reason": reason,
                }
            )
            continue
        matched = []
        for segment in item["segments"]:
            visible = set(segment["sku_ids"])
            if segment["neutral"]:
                if not scope["neutral"]:
                    continue
            elif not visible or not visible.issubset(set(scope["sku_ids"])):
                continue
            if segment.get("ambiguous_labels") and (
                scope["required_attributes"] or scope["require_action"]
            ):
                continue
            if any(
                not (
                    {text_key(v) for v in values(segment["attributes"].get(k, []))}
                    & {text_key(v) for v in allowed}
                )
                for k, allowed in scope["required_attributes"].items()
            ):
                continue
            if scope["require_action"] and text_key(scope["action"]) not in {
                text_key(a) for a in segment["actions"]
            }:
                continue
            matched.append(
                item
                | {
                    "segment": segment,
                    "effective_sku_ids": segment["sku_ids"],
                    "attributes": segment["attributes"],
                    "actions": segment["actions"],
                }
            )
        accepted.extend(matched)
        if not matched:
            rejected.append(
                {
                    "source_hash": item["sha256"],
                    "file_name": item["file_name"],
                    "reason": "Khác sản phẩm, thiếu thuộc tính bắt buộc hoặc hành động chưa xác nhận",
                }
            )
    counts = dict(Counter(r["reason"] for r in rejected))
    return {
        "scope": scope,
        "candidates": accepted,
        "rejected": rejected,
        "rejected_counts": counts,
        "intent_state": intent_status["state"],
    }


def content_readiness(project, content: dict, stock: dict | None = None) -> dict:
    stock = stock if stock is not None else inventory(project)
    status = ProductScopeStore(project).intent(
        content["content_id"], content["script_hash"]
    )
    intent = (
        ProductIntent.model_validate(status["record"]["intent"])
        if status["state"] == "confirmed"
        else None
    )
    script = content.get("script", "")
    cuts = {0, len(script)}
    if intent:
        for rule in intent.scene_rules:
            cuts.update(quote_span(script, rule.quote, rule.occurrence))
    spans = sorted(cuts)
    evaluations = [
        evaluate_sources(
            stock,
            status,
            script=script,
            day=content["production_date"],
            script_start=a,
            script_end=b,
        )
        for a, b in pairwise(spans)
        if script[a:b].strip()
    ]
    available = {i["sha256"]: i for ev in evaluations for i in ev["candidates"]}
    intervals = defaultdict(set)
    for evaluation in evaluations:
        for candidate in evaluation["candidates"]:
            segment = candidate["segment"]
            intervals[candidate["sha256"]].add((segment["start_us"], segment["end_us"]))
    usable_us = 0
    for ranges in intervals.values():
        end = 0
        for start, stop in sorted(ranges):
            usable_us += max(0, stop - max(start, end))
            end = max(end, stop)
    missing = sum(not ev["candidates"] for ev in evaluations)
    state = (
        "needs_confirmation"
        if status["state"] != "confirmed"
        else "review_draft"
        if missing
        else "ready"
    )
    return {
        "state": state,
        "count": len(available),
        "missing_sections": missing,
        "intent_state": status["state"],
        "intent_revision": status["revision"],
        "sku_id": intent.primary_sku_id if intent else "",
        "required_attributes": intent.required_attributes if intent else {},
        "pool_seconds": round(usable_us / 1e6, 1),
        "detail": "Chờ xác nhận sản phẩm. Dựng bản nháp dùng khung chờ, không mượn SKU khác."
        if state == "needs_confirmation"
        else f"{missing} đoạn chưa có nguồn đúng. Dựng khung chờ có marker để bổ sung."
        if missing
        else f"{len(available)} video đúng phạm vi; độ dài từng cảnh kiểm tra khi lập kế hoạch.",
        "rejected_counts": dict(
            Counter(r["reason"] for ev in evaluations for r in ev["rejected"])
        ),
        "scope_revision": fingerprint({"intent": status, "stock": stock["revision"]}),
    }


def scope_state(project, packets: list[dict], index: dict | None = None) -> dict:
    from .source_catalog import SourceCatalog
    store = ProductScopeStore(project)
    with SourceCatalog(project).read():
        stock = inventory(project, index)
        return {
            "policy": POLICY,
            "inventory": stock,
            "intents": {
                p["content_id"]: store.intent(p["content_id"], p["script_hash"])
                for p in packets
                if p.get("script_hash")
            },
        }


def library_index(project, original: dict, scope_data: dict) -> dict:
    names = {s["sku_id"]: s["name"] for s in project.skus()}
    rows = []
    for item in scope_data["inventory"]["items"]:
        segments = item["segments"]
        codes = sorted({s for segment in segments for s in segment["sku_ids"]})
        common = {
            k: v
            for k, v in (segments[0]["attributes"] if segments else {}).items()
            if all(
                set(values(segment["attributes"].get(k, []))) == set(values(v))
                for segment in segments
            )
        }
        rows.append(
            item
            | {
                "sku_ids": codes or item["catalog_sku_ids"],
                "sku_id": codes[0] if len(codes) == 1 else "",
                "product_name": " / ".join(names.get(s, s) for s in codes)
                or ("Cảnh trung tính" if segments else "Chờ xác nhận nhãn nguồn"),
                "raw_attributes": {k: " | ".join(values(v)) for k, v in common.items()},
                "attributes": {k: " | ".join(values(v)) for k, v in common.items()},
                "color": " | ".join(values(common.get("color", []))),
                "variant": " | ".join(values(common.get("quality", []))),
                "other": " | ".join(values(common.get("condition", []))),
            }
        )
    return original | {"items": rows, "total_videos": len(rows)}


def apply_scope_to_scan(
    project, scan: dict | None, packets: list[dict], scope_data: dict
) -> dict | None:
    if not scan:
        return scan
    from .project import (
        _generate_smart_shot_for_clause,
        segment_script_into_timed_beats,
    )

    by_id = {p["content_id"]: p for p in packets}
    names = {s["sku_id"]: s["name"] for s in project.skus()}
    for item in scan.get("items", []):
        packet = by_id.get(item.get("content_id"))
        if not packet or not packet.get("script_hash"):
            continue
        ready = content_readiness(project, packet, scope_data["inventory"])
        status = scope_data["intents"][packet["content_id"]]
        intent = status["record"]["intent"] if status["state"] == "confirmed" else {}
        item["product_intent_state"] = status["state"]
        item["sku_id"] = intent.get("primary_sku_id", "")
        item["product_name"] = (
            " / ".join(names.get(s, s) for s in intent.get("allowed_sku_ids", []))
            or "Chờ xác nhận sản phẩm"
        )
        attrs = intent.get("required_attributes", {})
        item["color"] = " | ".join(attrs.get("color", []))
        item["variant"] = " | ".join(attrs.get("quality", []))
        item["other_attributes"] = " · ".join(
            f"{k}: {' | '.join(v)}"
            for k, v in attrs.items()
            if k not in {"color", "quality"}
        )
        item["nas_matching_count"] = ready["count"]
        item["nas_status"] = ready["detail"]
        item["broll_quota_status"] = ready["detail"]
        timing = segment_script_into_timed_beats(
            packet["script"], packet.get("duration_us", 0)
        )
        beats = timing["beats"]
        item["required_brolls"] = [
            beat
            | _generate_smart_shot_for_clause(
                beat["script_clause"],
                product_name=item["product_name"],
                color=item["color"],
                variant=item["variant"],
                other=item["other_attributes"],
                beat_index=beat["beat_index"],
                total_beats=len(beats),
            )
            for beat in beats
        ]
        item["recommended_broll_count"] = len(beats)
        item["sentence_breakdown"] = timing["sentence_breakdown"]
    return scan


def stream_source(handler, project, source_hash: str) -> None:
    if not re.fullmatch(HASH, source_hash):
        raise ValueError("Mã nguồn chưa hợp lệ.")
    row = next(
        (
            i
            for i in inventory(project).get("items", [])
            if i.get("sha256") == source_hash and Path(i.get("path", "")).is_file()
        ),
        None,
    )
    if not row:
        raise ValueError("Video chưa sẵn sàng trong thư viện hiện tại.")
    path = Path(row["path"]).resolve(strict=True)
    if not path.is_relative_to(project.broll.resolve()):
        raise ValueError("Video không thuộc kho B-roll này.")
    size = path.stat().st_size
    start, end = 0, size - 1
    byte_range = handler.headers.get("Range", "")
    if byte_range:
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", byte_range)
        if not match or not any(match.groups()):
            handler.send_response(416)
            handler.send_header("Content-Range", f"bytes */{size}")
            handler.send_header("Content-Length", "0")
            handler.end_headers()
            return
        a, b = match.groups()
        start = int(a) if a else max(0, size - int(b))
        end = min(size - 1, int(b)) if a and b else size - 1
        if start > end or start >= size:
            handler.send_response(416)
            handler.send_header("Content-Range", f"bytes */{size}")
            handler.send_header("Content-Length", "0")
            handler.end_headers()
            return
    handler.send_response(206 if byte_range else 200)
    handler.send_header(
        "Content-Type", mimetypes.guess_type(path.name)[0] or "video/mp4"
    )
    handler.send_header("Content-Length", str(end - start + 1))
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    if byte_range:
        handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    handler.end_headers()
    with path.open("rb") as stream:
        stream.seek(start)
        left = end - start + 1
        try:
            while left:
                data = stream.read(min(left, 1024 * 1024))
                if not data:
                    break
                handler.wfile.write(data)
                left -= len(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
