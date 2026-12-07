from __future__ import annotations

import json
import re
import subprocess
from contextvars import ContextVar
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator

from .media import file_hash, input_path, probe_media
from .project import (
    LOCAL_ZONE,
    VIDEO_TYPES,
    BrollSubmission,
    ProjectModel,
    ProjectT,
    atomic_json,
    fingerprint,
    normalized,
)

_CATALOG_SESSION = ContextVar("editor_catalog_session", default=None)


def catalog_session(method):
    @wraps(method)
    def run(*args, **kwargs):
        token = _CATALOG_SESSION.set({})
        try:
            return method(*args, **kwargs)
        finally:
            _CATALOG_SESSION.reset(token)

    return run


class AttributeAssessment(ProjectModel):
    status: Literal["constrained", "not_mentioned", "ambiguous"]
    value: str = Field(default="", max_length=120)
    script_quote: str = Field(default="", max_length=4000)
    rationale: str = Field(min_length=1, max_length=4000)

    @model_validator(mode="after")
    def validate_assessment(self):
        if not self.rationale.strip():
            raise ValueError("Đánh giá thuộc tính cần lý do cụ thể")
        if self.status == "ambiguous":
            raise ValueError(
                "Thuộc tính còn mơ hồ; hỏi người dùng rồi chốt lại trước khi chọn nguồn"
            )
        if self.status == "constrained" and (
            not self.value.strip() or not self.script_quote.strip()
        ):
            raise ValueError("Thuộc tính cần giá trị và trích câu đang mô tả sản phẩm")
        if self.status == "not_mentioned" and self.value:
            raise ValueError("Thuộc tính không được mô tả phải để trống giá trị")
        return self


class ProductSelection(ProjectModel):
    expected_revision: int = Field(ge=0)
    script_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    sku_id: str = Field(min_length=1)
    attribute_assessments: dict[str, AttributeAssessment]
    required_attributes: dict[str, str] = Field(default_factory=dict)
    script_quotes: list[str] = Field(min_length=1)
    evidence: str = Field(min_length=1, max_length=4000)
    user_approval: str = Field(default="", max_length=4000)

    @field_validator("required_attributes")
    @classmethod
    def clean_attributes(cls, value):
        return BrollSubmission.clean_attributes(value)

    @field_validator("user_approval")
    @classmethod
    def trim_approval(cls, value):
        return value.strip()

    @model_validator(mode="after")
    def derive_constraints(self):
        if not {"color", "quality", "condition"}.issubset(self.attribute_assessments):
            raise ValueError(
                "Đọc đủ ba chiều color/quality/condition; không bỏ qua chiều chưa thấy"
            )
        derived = BrollSubmission.clean_attributes(
            {
                key: item.value
                for key, item in self.attribute_assessments.items()
                if item.status == "constrained"
            }
        )
        if self.required_attributes and self.required_attributes != derived:
            raise ValueError(
                "required_attributes phải được suy từ đầy đủ đánh giá kịch bản"
            )
        self.required_attributes = derived
        return self


class SourceVisualReview(ProjectModel):
    source_path: str = Field(min_length=1)
    source_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    inspection_path: str = Field(min_length=1)
    frame_hashes: dict[str, str] = Field(min_length=1)
    sku_id: str = Field(min_length=1)
    matches_product: bool | None = None
    review_method: Literal["metadata", "human", "vision_model", "unverified"] = (
        "unverified"
    )
    observation_reference: str = Field(min_length=1, max_length=4000)
    notes: str = Field(min_length=1, max_length=4000)

    @model_validator(mode="after")
    def validate_review_method(self):
        if self.review_method == "metadata" and self.matches_product is not None:
            raise ValueError("Kiểm tra metadata không phải kết luận nội dung hình ảnh.")
        if (
            self.review_method in {"human", "vision_model"}
            and self.matches_product is None
        ):
            raise ValueError("Duyệt hình cần kết luận rõ có khớp sản phẩm hay không.")
        return self


class ProjectLibrary:
    def __init__(self, project: ProjectT, store: Path):
        self.project = project
        self.folder = store / "project_t" / fingerprint(str(project.root))[:20]
        self.catalog_path = self.folder / "catalog.json"
        self.review_folder = self.folder / "visual_reviews"

    def catalog(self) -> dict:
        session = _CATALOG_SESSION.get()
        key = (
            tuple(
                (p.name, p.stat().st_size, p.stat().st_mtime_ns)
                for p in sorted(self.project.records.glob("SRC_*.json"))
            ),
            tuple(sorted(self.project._deleted_skus_set())),
        )
        root_key = str(self.project.root)
        if session is not None and root_key in session and session[root_key][0] == key:
            return session[root_key][1]
        old = {}
        if self.catalog_path.is_file():
            old = {
                item["relative_path"]: item
                for item in json.loads(
                    self.catalog_path.read_text(encoding="utf-8")
                ).get("assets", [])
            }
        records: dict[str, list[dict]] = {}
        issues = []
        skus = {sku["sku_id"]: sku for sku in self.project.skus()}
        archived_codes = self.project._deleted_skus_set()
        archived_folders = {
            Path(sku["folder"])
            for sku in self.project.skus(include_archived=True)
            if sku["sku_id"] not in skus
        }
        for manifest in sorted(self.project.records.glob("SRC_*.json")):
            record = json.loads(manifest.read_text(encoding="utf-8"))
            if record.get("schema_version") != 1 or not record.get(
                "metadata_confirmed"
            ):
                issues.append(f"Nhãn nguồn chưa xác nhận: {manifest.name}")
                continue
            if str(record.get("sku_id", "")).upper() in archived_codes:
                continue
            if record["sku_id"] not in skus:
                issues.append(
                    f"SKU trong manifest không còn trong thư viện: {manifest.name}"
                )
                continue
            sku = skus[record["sku_id"]]
            for asset in record["assets"]:
                path = self.project.broll.joinpath(asset["relative_path"]).resolve()
                if not path.is_relative_to(Path(sku["folder"])):
                    raise ValueError("Manifest nguồn trỏ ra ngoài SKU")
                records.setdefault(str(path), []).append(record | {"asset": asset})
        assets = []
        if self.project.broll.is_dir():
            for directory, subdirs, files in self.project.broll.walk(
                follow_symlinks=False
            ):
                subdirs[:] = [
                    name for name in subdirs if directory / name not in archived_folders
                ]
                for name in subdirs:
                    target = (directory / name).resolve()
                    if (
                        not target.is_relative_to(self.project.broll)
                        or (directory / name).is_symlink()
                        or (directory / name).is_junction()
                    ):
                        raise ValueError(
                            "Kho B-roll chứa liên kết thư mục; cần nguồn thật nằm trong kho"
                        )
                for name in sorted(files):
                    path = directory / name
                    if path.suffix.casefold() not in VIDEO_TYPES:
                        continue
                    path = input_path(str(path))
                    if not path.is_relative_to(self.project.broll):
                        raise ValueError("B-roll trỏ ra ngoài thư viện")
                    relative = path.relative_to(self.project.broll).as_posix()
                    stat = path.stat()
                    cached = old.get(relative, {})
                    stable = (cached.get("size_bytes"), cached.get("mtime_ns")) == (
                        stat.st_size,
                        stat.st_mtime_ns,
                    )
                    asset = (
                        {
                            key: cached[key]
                            for key in (
                                "sha256",
                                "duration_us",
                                "width",
                                "height",
                                "display_width",
                                "display_height",
                                "rotation",
                                "has_audio",
                            )
                            if key in cached
                        }
                        if stable
                        else {}
                    )
                    try:
                        if (
                            not asset
                            or "display_width" not in asset
                            or "display_height" not in asset
                            or "rotation" not in asset
                        ):
                            media = probe_media(path)
                            if not media.width or not media.height:
                                raise ValueError("Thiếu luồng video")
                            asset = media.model_dump(exclude={"path", "file_name"})
                        after = path.stat()
                        if (stat.st_size, stat.st_mtime_ns) != (
                            after.st_size,
                            after.st_mtime_ns,
                        ):
                            raise ValueError("Nguồn đang được chép/chỉnh")
                    except (
                        OSError,
                        ValueError,
                        RuntimeError,
                        subprocess.SubprocessError,
                    ) as error:
                        issues.append(
                            f"Không đọc được media: {relative} ({type(error).__name__})"
                        )
                        continue
                    matches = [
                        record
                        for record in records.get(str(path), [])
                        if record["asset"]["sha256"] == asset["sha256"]
                    ]
                    definitions = {
                        fingerprint(
                            {
                                key: record[key]
                                for key in (
                                    "sku_id",
                                    "attributes",
                                    "shoot_date",
                                    "variant_id",
                                )
                            }
                        )
                        for record in matches
                    }
                    metadata = matches[-1] if len(definitions) == 1 else None
                    if len(definitions) > 1:
                        issues.append(f"Nhãn nguồn xung đột: {relative}")
                    matched_asset_meta = (
                        metadata["asset"] if metadata and "asset" in metadata else {}
                    )
                    item = {
                        **asset,
                        "path": str(path),
                        "file_name": path.name,
                        "relative_path": relative,
                        "size_bytes": stat.st_size,
                        "mtime_ns": stat.st_mtime_ns,
                        "metadata_confirmed": metadata is not None,
                        "sku_id": metadata["sku_id"] if metadata else "",
                        "variant_id": metadata["variant_id"] if metadata else "",
                        "attributes": metadata["attributes"] if metadata else {},
                        "raw_attributes": metadata.get("raw_attributes", {})
                        if metadata
                        else {},
                        "description": matched_asset_meta.get("description")
                        or (metadata.get("description", "") if metadata else ""),
                        "shoot_date": metadata["shoot_date"] if metadata else "",
                        "shoot_time": metadata.get("shoot_time") if metadata else None,
                        "source_batch_id": metadata["source_batch_id"]
                        if metadata
                        else "",
                        "owner_reference": metadata["owner_reference"]
                        if metadata
                        else "",
                    }
                    assets.append(item)
        self.project.sync_broll_metadata_index()
        result = {
            "schema_version": 1,
            "project_root": str(self.project.root),
            "metadata_index_path": str(self.project.metadata_index_path),
            "count": len(assets),
            "assets": assets,
            "unconfirmed_count": sum(not item["metadata_confirmed"] for item in assets),
            "issues": issues,
            "note": "Tên thư mục/mtime không xác nhận biến thể hoặc ngày quay. Nguồn cũ giữ nguyên; đăng ký nhãn tại chỗ trước khi dùng.",
        }
        atomic_json(self.catalog_path, result)
        if session is not None:
            session[root_key] = (key, result)
        return result

    def snapshot(self) -> dict:
        if not self.catalog_path.is_file():
            raise ValueError("Đọc catalog-job trước khi ghi kiểm tra hình")
        return json.loads(self.catalog_path.read_text(encoding="utf-8"))

    def selection(self, job, request) -> dict | None:
        path = job.verification.get("product_selection_path", "")
        if not path:
            return None
        selection = ProductSelection.model_validate_json(
            Path(path).read_text(encoding="utf-8")
        )
        self.project.sku(selection.sku_id)
        packet = self.project.content(job.content_id)
        if (
            selection.script_hash != packet["script_hash"]
            or packet["script"] != job.script_text
        ):
            raise ValueError("Ràng buộc sản phẩm không còn khớp kịch bản nguồn")
        scope = {
            "selection": selection.model_dump(),
            "source_policy": request.source_policy,
            "production_date": request.production_date,
            "content_id": job.content_id,
            "audio_hash": packet["audio_hash"],
        }
        return {
            "selection": selection.model_dump(),
            "source_scope_fingerprint": fingerprint(scope),
        }

    def match(self, job, request) -> dict:
        catalog = self.catalog()
        selection = self.selection(job, request)
        script = normalized(job.script_text)
        suggestions = [
            item
            for item in self.project.skus()
            if any(
                f" {normalized(alias)} " in f" {script} " for alias in item["aliases"]
            )
        ]
        candidates = []
        if selection:
            target = selection["selection"]
            for asset in catalog["assets"]:
                if (
                    not asset["metadata_confirmed"]
                    or asset["sku_id"] != target["sku_id"]
                ):
                    continue
                if any(
                    normalized(asset["attributes"].get(key, "")) != normalized(value)
                    for key, value in target["required_attributes"].items()
                ):
                    continue
                if (
                    request.source_policy == "same_day"
                    and asset["shoot_date"] != request.production_date
                ):
                    continue
                if asset["shoot_date"] > request.production_date:
                    continue
                candidates.append(asset)
            candidates.sort(
                key=lambda asset: (
                    asset["shoot_date"],
                    asset["shoot_time"] or "",
                    asset["relative_path"],
                ),
                reverse=True,
            )
        return {
            "catalog_path": str(self.catalog_path),
            "selection": selection,
            "sku_candidates": suggestions,
            "candidate_count": len(candidates),
            "candidates": candidates,
            "unconfirmed_count": catalog["unconfirmed_count"],
            "issues": catalog["issues"],
            "exception": "Chốt SKU và thuộc tính theo kịch bản trước"
            if not selection
            else "Thiếu nguồn đúng sản phẩm/ngày; hỏi người dùng, không lấy gần giống"
            if not candidates
            else "",
            "product_selection_schema": ProductSelection.model_json_schema(),
            "source_review_schema": SourceVisualReview.model_json_schema(),
        }

    def review_source(self, review: SourceVisualReview, inspection_root: Path) -> dict:
        source = input_path(review.source_path)
        inspection_path = input_path(review.inspection_path)
        if not source.is_relative_to(
            self.project.broll
        ) or not inspection_path.is_relative_to(inspection_root.resolve()):
            raise ValueError("Bằng chứng phải do inspect-source của kho tác vụ tạo")
        inspection = json.loads(inspection_path.read_text(encoding="utf-8"))
        asset = inspection["asset"]
        if (
            Path(asset["path"]).resolve() != source
            or asset["sha256"] != review.source_hash
            or file_hash(source) != review.source_hash
        ):
            raise ValueError("Bằng chứng xem hình không khớp source/hash hiện tại")
        frames = {}
        for frame_name in inspection["frames"]:
            frame = input_path(frame_name)
            if not frame.is_relative_to(inspection_path.parent):
                raise ValueError("Ảnh bằng chứng thoát khỏi lượt kiểm tra nguồn")
            frames[str(frame)] = file_hash(frame)
        if review.frame_hashes != frames:
            raise ValueError("Chưa gắn đủ hash ảnh thật đã xem")
        item = next(
            (
                item
                for item in self.snapshot()["assets"]
                if Path(item["path"]) == source
            ),
            None,
        )
        if (
            not item
            or not item["metadata_confirmed"]
            or item["sku_id"] != review.sku_id
            or item["sha256"] != review.source_hash
        ):
            raise ValueError(
                "Nhãn SKU/thuộc tính nguồn cần người sở hữu xác nhận trước khi kiểm tra hình"
            )
        if not re.fullmatch(r"SRC_[0-9a-f]{32}", item["source_batch_id"]):
            raise ValueError("Manifest nhóm nguồn chưa hợp lệ")
        record = json.loads(
            (self.project.records / f"{item['source_batch_id']}.json").read_text(
                encoding="utf-8"
            )
        )
        keys = ("sku_id", "variant_id", "attributes", "shoot_date")
        if (
            not record.get("metadata_confirmed")
            or any(record[key] != item[key] for key in keys)
            or not any(
                asset["relative_path"] == item["relative_path"]
                and asset["sha256"] == item["sha256"]
                for asset in record["assets"]
            )
        ):
            raise ValueError(
                "Nhãn nguồn đã thay đổi; đọc lại catalog-job trước khi kiểm tra hình"
            )
        result = review.model_dump() | {
            "reviewed_at": datetime.now(LOCAL_ZONE).isoformat(),
            "inspection_hash": file_hash(inspection_path),
            "start_us": inspection["start_us"],
            "duration_us": inspection["duration_us"],
            "metadata_fingerprint": fingerprint(
                {
                    key: item[key]
                    for key in ("sku_id", "variant_id", "attributes", "shoot_date")
                }
            ),
        }
        path = self.review_folder / review.source_hash / f"{fingerprint(result)}.json"
        atomic_json(path, result)
        return {"review_path": str(path), "matches_product": review.matches_product}

    def validate_plan(self, job, request, plan) -> None:
        if plan.product_scope is not None:
            from .product_planning import validate_product_plan

            validate_product_plan(self.project, job, request, plan, self.folder.parents[1])
            return
        matched = self.match(job, request)
        selection = matched["selection"]
        if (
            not selection
            or plan.source_scope_fingerprint != selection["source_scope_fingerprint"]
        ):
            raise ValueError(
                "Kế hoạch cần fingerprint đúng sản phẩm và chính sách nguồn của hồ sơ nội dung"
            )
        available = {
            str(Path(item["path"]).resolve()): item for item in matched["candidates"]
        }
        assessments = selection["selection"]["attribute_assessments"]
        for index, shot in enumerate(plan.shots):
            item = available.get(str(input_path(shot.asset.path)))
            if (
                not item
                or item["sha256"] != shot.asset.sha256
                or shot.product_id != item["sku_id"]
            ):
                raise ValueError(
                    "B-roll không đúng SKU/thuộc tính/ngày quay hoặc đã đổi hash; không tự thay sản phẩm"
                )
            if set(item["attributes"]) - set(assessments):
                raise ValueError(
                    "SKU có chiều thuộc tính mới; bổ sung đánh giá kịch bản trước khi dùng nguồn"
                )
            metadata = fingerprint(
                {
                    key: item[key]
                    for key in ("sku_id", "variant_id", "attributes", "shoot_date")
                }
            )
            reviews = [
                json.loads(path.read_text(encoding="utf-8"))
                for path in (self.review_folder / item["sha256"]).glob("*.json")
            ]
            incoming = (
                (plan.shots[index - 1].transition_duration_us + 1) // 2 if index else 0
            )
            outgoing = (shot.transition_duration_us + 1) // 2
            applicable = [
                review
                for review in reviews
                if (
                    review["metadata_fingerprint"] == metadata
                    and review["start_us"] <= shot.source_start_us - incoming
                    and review["start_us"] + review["duration_us"]
                    >= shot.source_start_us + shot.duration_us + outgoing
                    and self._evidence_current(review)
                )
            ]
            if not applicable:
                raise ValueError(
                    "Khoảng B-roll chưa có bằng chứng frame và metadata đúng phạm vi nguồn."
                )
            visual = sorted(
                (
                    review
                    for review in applicable
                    if review.get("review_method") in {"human", "vision_model"}
                    or review.get("matches_product") is False
                ),
                key=lambda review: review.get("reviewed_at", ""),
            )
            if visual and visual[-1].get("matches_product") is False:
                raise ValueError(
                    f"Cảnh {index + 1} đã bị từ chối khi duyệt hình; cần chọn lại nguồn hoặc duyệt lại bằng chứng."
                )

    @staticmethod
    def _evidence_current(review: dict) -> bool:
        try:
            return (
                file_hash(Path(review["inspection_path"])) == review["inspection_hash"]
                and (
                    not review.get("contact_path")
                    or file_hash(Path(review["contact_path"]))
                    == review.get("contact_hash")
                )
                and all(
                    file_hash(Path(path)) == digest
                    for path, digest in review["frame_hashes"].items()
                )
            )
        except (OSError, KeyError):
            return False
