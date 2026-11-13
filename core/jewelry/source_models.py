from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SHA = r"^[a-f0-9]{64}$"
ShortText = Annotated[str, Field(min_length=1, max_length=200)]


def values(value) -> list[str]:
    return list(
        dict.fromkeys(
            str(v).strip()
            for v in (value if isinstance(value, list) else [value])
            if str(v or "").strip()
        )
    )


class SourceModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class SourceLabels(SourceModel):
    variant_ids: list[ShortText] = Field(default_factory=list, max_length=30)
    attributes: dict[str, list[ShortText]] = Field(default_factory=dict, max_length=30)
    actions: list[ShortText] = Field(default_factory=list, max_length=30)

    @field_validator("attributes", mode="before")
    @classmethod
    def attribute_lists(cls, value):
        if not isinstance(value, dict):
            raise ValueError("Thuộc tính cần có nhóm và danh sách giá trị.")  # noqa: TRY004
        return {str(k).strip(): values(v) for k, v in value.items() if values(v)}

    @model_validator(mode="after")
    def clean_labels(self):
        if any(not re.fullmatch(r"[\w .\-]{1,100}", k) for k in self.attributes):
            raise ValueError("Tên nhóm thuộc tính chưa hợp lệ.")
        self.variant_ids = values(self.variant_ids)
        self.actions = values(self.actions)
        return self


class SourceInterval(SourceLabels):
    start_us: int = Field(ge=0, strict=True)
    end_us: int = Field(gt=0, strict=True)


class SourceMetadata(SourceLabels):
    sku_id: str = Field(pattern=r"^(?:ID_\d+|[A-Z]+\d{3,})$")
    segments: list[SourceInterval] = Field(default_factory=list, max_length=100)
    note: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def aggregate_segments(self):
        if self.segments:
            self.variant_ids = values([v for s in self.segments for v in s.variant_ids])
            self.actions = values([v for s in self.segments for v in s.actions])
            attributes = {}
            for segment in self.segments:
                for key, choices in segment.attributes.items():
                    attributes[key] = values(attributes.get(key, []) + choices)
            self.attributes = attributes
        return self


class ImportItem(SourceModel):
    sha256: str = Field(pattern=SHA)
    file_name: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(gt=0, le=8 * 1024**3, strict=True)
    expected_revision: int = Field(ge=0, strict=True)
    decision: Literal["keep", "update", "new"]
    metadata: SourceMetadata
    confirm_update: bool = False


class ImportCommand(SourceModel):
    project_root: str = ""
    content_id: str = Field(pattern=r"^ND_[a-f0-9]{32}$")
    script_hash: str = Field(pattern=SHA)
    primary_sku_id: str = Field(pattern=r"^(?:ID_\d+|[A-Z]+\d{3,})$")
    expected_intent_revision: int = Field(ge=0, strict=True)
    expected_links_revision: int = Field(ge=0, strict=True)
    allow_library: bool = False
    confirmed: Literal[True]
    items: list[ImportItem] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def distinct_files(self):
        if len({i.sha256 for i in self.items}) != len(self.items):
            raise ValueError("Một lô chỉ cần mỗi video một lần.")
        return self
