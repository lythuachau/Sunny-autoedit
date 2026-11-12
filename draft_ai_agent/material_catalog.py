from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path
from typing import Any
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .utils import json_fingerprint


class MaterialType(StrEnum):
    music = "music"
    sound_effect = "sound_effect"
    font = "font"
    text_effect = "text_effect"
    text_template = "text_template"
    video_effect = "video_effect"
    face_effect = "face_effect"
    transition = "transition"
    filter = "filter"


class MaterialSearchItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    resource_id: str = Field(pattern=r"^[1-9][0-9]{0,39}$")
    stdraft_uri: str = Field(max_length=64)
    title: str = Field(default="", max_length=1000)
    author: str = Field(default="", max_length=500)
    caption: str = Field(default="", max_length=10000)
    description: str = Field(default="", max_length=10000)
    duration_ms: int | None = Field(default=None, strict=True, gt=0)


class MaterialImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: MaterialType
    prompt: str = Field(default="", max_length=2000)
    items: list[MaterialSearchItem] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def validate_uris(self) -> MaterialImportRequest:
        scheme = "sid" if self.type in {MaterialType.music, MaterialType.sound_effect} else "vimo"
        ids = [item.resource_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("resource_id trùng trong cùng lượt nhập")
        for item in self.items:
            if item.stdraft_uri != f"{scheme}://{item.resource_id}":
                raise ValueError("stdraft_uri phải khớp loại tài nguyên và resource_id")
        return self


class MaterialReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: str = Field(pattern=r"^(approved|rejected|unreviewed)$")
    note: str = Field(default="", max_length=1000)
    tags: list[str] = Field(default_factory=list, max_length=16)

    @model_validator(mode="after")
    def validate_tags(self) -> MaterialReviewRequest:
        if any(not re.fullmatch(r"[a-z0-9_]{1,40}", tag) for tag in self.tags):
            raise ValueError("Nhãn chỉ gồm chữ thường a-z, số và dấu gạch dưới")
        return self


class CatalogMaterial(BaseModel):
    type: MaterialType
    resource_id: str
    stdraft_uri: str
    title: str
    author: str
    caption: str
    duration_ms: int | None
    tags: list[str]
    role_hint: str
    cautions: list[str]
    evidence: str = "capcut_metadata_only"
    review: MaterialReviewRequest = Field(default_factory=lambda: MaterialReviewRequest(decision="unreviewed"))


class MaterialImportResponse(BaseModel):
    inserted: int
    updated: int
    unchanged: int
    total: int


class MaterialCatalogView(BaseModel):
    total: int
    matched: int
    truncated: bool
    items: list[CatalogMaterial]


def load_import_file(path: Path, kind: MaterialType | None = None) -> MaterialImportRequest:
    if path.stat().st_size > 8_000_000:
        raise ValueError("File danh mục vượt 8 MB; hãy chia thành các lượt nhập nhỏ hơn")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(data, dict) and "type" not in data and kind is not None:
        data = {"type": kind.value, "items": data.get("items", [])}
    return MaterialImportRequest.model_validate(data)


TAG_PATTERNS = {
    "pop": r"\b(pop|bubble|bong bong)\b",
    "whoosh": r"\b(whoosh|swoosh|swish)\b",
    "ding": r"\b(ding|bell|notification|chuong)\b",
    "impact": r"\b(impact|punch|boom|va dap)\b",
    "human_voice": r"\b(voice|speech|laugh|laughter|giggle|giong noi|tieng cuoi)\b",
    "music_like": r"\b(jingle|music|melody|song|nhac)\b",
    "cute": r"\b(cute|kawaii|de thuong)\b",
    "romantic": r"\b(romantic|wedding|lang man)\b",
    "hearts": r"\b(hearts?|trai tim)\b",
    "sparkle": r"\b(sparkles?|glitter|lap lanh)\b",
    "glitch": r"\b(glitch|vhs|scan lines)\b",
    "color_change": r"\b(desaturated|color channel separation|monochromatic|doi mau)\b",
    "swirl": r"\b(swirling|vortex|spiraling|xoay)\b",
    "slide": r"\b(wipe|panning|slide|quet ngang)\b",
    "zoom": r"\b(zoom|phong to|thu nho)\b",
    "shake": r"\b(shake|shaking|rung)\b",
}


def _normalize(value: str) -> str:
    return "".join(
        char for char in unicodedata.normalize("NFKD", value.casefold().replace("đ", "d"))
        if not unicodedata.combining(char)
    )


def describe_material(kind: MaterialType, item: MaterialSearchItem) -> CatalogMaterial:
    caption = item.caption or item.description
    text = _normalize(f"{item.title} {caption}")
    positive_text = re.sub(
        r"\b(?:no|without|khong co|khong)\s+(?:human\s+)?(?:voice|speech|music|vocals?|nhac|giong noi)\b",
        "", text,
    )
    tags = sorted(tag for tag, pattern in TAG_PATTERNS.items() if re.search(pattern, positive_text))
    cautions = ["metadata_only", "desktop_preview_unverified"]
    role = "reference"
    if kind == MaterialType.sound_effect:
        cautions.extend(["audio_semantics_unverified", "audible_onset_unmeasured"])
        if "human_voice" in tags:
            role = "background_reaction_candidate"
        elif "music_like" in tags:
            role = "music_or_jingle_candidate"
        elif set(tags) & {"pop", "whoosh", "ding"}:
            role = "text_popup_candidate"
        elif "impact" in tags:
            role = "accent_candidate"
        if item.duration_ms is None:
            cautions.append("duration_unknown")
        elif item.duration_ms > 5000:
            cautions.append("long_sfx")
    elif kind == MaterialType.transition:
        role = "scene_boundary_candidate"
        cautions.append("curated_not_query_ranked")
    elif kind in {MaterialType.video_effect, MaterialType.face_effect}:
        role = "visual_overlay_candidate"
    if "color_change" in tags or kind == MaterialType.filter:
        cautions.append("may_change_original_colors")
    if kind == MaterialType.text_effect:
        cautions.append("word_art_not_popup_animation")
    return CatalogMaterial(
        type=kind, resource_id=item.resource_id, stdraft_uri=item.stdraft_uri,
        title=item.title, author=item.author, caption=caption, duration_ms=item.duration_ms,
        tags=tags, role_hint=role, cautions=cautions,
    )


class MaterialCatalog:
    def __init__(self, path: Path):
        self.path = path

    def import_results(self, request: MaterialImportRequest) -> MaterialImportResponse:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        counts = {"inserted": 0, "updated": 0, "unchanged": 0}
        with closing(sqlite3.connect(self.path, timeout=10)) as connection, connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS materials (
                type TEXT NOT NULL, resource_id TEXT NOT NULL, data TEXT NOT NULL,
                fingerprint TEXT NOT NULL, review TEXT NOT NULL,
                PRIMARY KEY (type, resource_id))""")
            for item in request.items:
                key = (request.type.value, item.resource_id)
                previous = connection.execute(
                    "SELECT fingerprint, review, data FROM materials WHERE type=? AND resource_id=?", key
                ).fetchone()
                values = item.model_dump()
                if previous:
                    prior = json.loads(previous[2])
                    for field in ("title", "author", "duration_ms"):
                        if field not in item.model_fields_set:
                            values[field] = prior[field]
                    if not {"caption", "description"}.intersection(item.model_fields_set):
                        values["caption"] = prior["caption"]
                material = describe_material(request.type, MaterialSearchItem.model_validate(values))
                data = material.model_dump(mode="json", exclude={"review"})
                fingerprint = json_fingerprint(data)
                if previous and previous[0] == fingerprint:
                    counts["unchanged"] += 1
                    continue
                review = material.review
                if previous:
                    prior_review = MaterialReviewRequest.model_validate_json(previous[1])
                    if prior_review.decision == "rejected":
                        review = prior_review
                    counts["updated"] += 1
                else:
                    counts["inserted"] += 1
                connection.execute(
                    "INSERT OR REPLACE INTO materials VALUES (?, ?, ?, ?, ?)",
                    (*key, json.dumps(data, ensure_ascii=False), fingerprint, review.model_dump_json()),
                )
            total = connection.execute("SELECT COUNT(*) FROM materials").fetchone()[0]
        return MaterialImportResponse(**counts, total=total)

    def list_materials(
        self, kind: MaterialType | None = None, query: str = "", limit: int = 100,
        include_rejected: bool = True,
    ) -> MaterialCatalogView:
        if not 1 <= limit <= 500:
            raise ValueError("limit phải từ 1 đến 500")
        items = self._read_items()
        words = _normalize(query).split()
        matches = []
        for item in items:
            if (kind and item.type != kind) or (not include_rejected and item.review.decision == "rejected"):
                continue
            searchable = _normalize(" ".join([item.title, item.caption, item.resource_id, *item.tags, *item.review.tags]))
            if all(word in searchable for word in words):
                matches.append(item)
        matches.sort(key=lambda item: (item.review.decision != "approved", item.type, item.resource_id))
        return MaterialCatalogView(total=len(items), matched=len(matches), truncated=len(matches) > limit, items=matches[:limit])

    def _read_items(self) -> list[CatalogMaterial]:
        if not self.path.is_file():
            return []
        with closing(sqlite3.connect(self.path, timeout=10)) as connection:
            rows = connection.execute("SELECT data, review FROM materials ORDER BY type, resource_id").fetchall()
        return [CatalogMaterial.model_validate({**json.loads(data), "review": json.loads(review)}) for data, review in rows]

    def sound_metadata(self) -> dict[str, CatalogMaterial]:
        return {item.resource_id: item for item in self._read_items() if item.type == MaterialType.sound_effect}

    def review(self, kind: MaterialType, resource_id: str, request: MaterialReviewRequest) -> CatalogMaterial:
        if not self.path.is_file():
            raise FileNotFoundError("Chưa nhập thư viện tài nguyên CapCut")
        with closing(sqlite3.connect(self.path, timeout=10)) as connection, connection:
            row = connection.execute(
                "SELECT data FROM materials WHERE type=? AND resource_id=?", (kind.value, resource_id)
            ).fetchone()
            if row is None:
                raise ValueError("Tài nguyên chưa có trong thư viện")
            connection.execute(
                "UPDATE materials SET review=? WHERE type=? AND resource_id=?",
                (request.model_dump_json(), kind.value, resource_id),
            )
        return CatalogMaterial.model_validate({**json.loads(row[0]), "review": request.model_dump()})


def local_sfx_candidates(
    library: dict[str, Any], metadata: dict[str, CatalogMaterial], profile: dict[str, Any],
) -> list[dict[str, Any]]:
    from .capcut_sfx_catalog import instantiate_catalog_bundle

    candidates = []
    for key, item in sorted(library.items()):
        bundle = instantiate_catalog_bundle(profile, item) if item.get("catalog_asset") else item.get("template", {})
        audio = bundle.get("audio_material", {})
        path = str(audio.get("path", ""))
        if not path or not bundle.get("segment_template") or not Path(path).is_file():
            continue
        ids = sorted({str(audio.get(name, "")).strip() for name in ("effect_id", "resource_id", "music_id")} - {""})
        matches = [metadata[resource_id] for resource_id in ids if resource_id in metadata]
        if any(match.review.decision == "rejected" for match in matches):
            continue
        candidates.append({
            "template_key": key, "category": str(item.get("category", "other")),
            "title": str(audio.get("name", "")), "resource_ids": ids,
            "duration_us": int(item.get("duration_us", 0) or 0),
            "audible_onset_us": item.get("audible_onset_us"),
            "desktop_status": "existing_local_template", "preview_verified": False,
            "metadata": [match.model_dump(mode="json") for match in matches],
        })
    return candidates


def filter_rejected_sfx(library: dict[str, Any], metadata: dict[str, CatalogMaterial]) -> dict[str, Any]:
    rejected = {key for key, item in metadata.items() if item.review.decision == "rejected"}
    result = {}
    for key, item in library.items():
        material = item.get("template", {}).get("audio_material", {})
        asset = item.get("catalog_asset", {})
        ids = {str(source.get(field, "")) for source in (material, asset) for field in ("effect_id", "resource_id", "music_id")}
        if not ids.intersection(rejected):
            result[key] = item
    return result
