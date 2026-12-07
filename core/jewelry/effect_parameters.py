from __future__ import annotations

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

from .material_catalog import CATALOG_PATH


@lru_cache(maxsize=1)
def parameter_options() -> dict:
    path = Path(__file__).parent / "data/effect_parameters.json"
    return {
        row["resource_id"]: row
        for row in json.loads(path.read_text(encoding="utf-8"))["items"]
    }


def parameter_fingerprint(resource_id: str) -> str:
    return hashlib.sha256(
        json.dumps(
            parameter_options()[resource_id], sort_keys=True, ensure_ascii=False
        ).encode()
    ).hexdigest()


def expected_parameters(settings, resource_id: str) -> list[dict] | None:
    override = (settings.parameter_overrides or {}).get(resource_id)
    if not override:
        return None
    specification = parameter_options().get(resource_id)
    if specification is None:
        raise ValueError("Hiệu ứng chưa có giới hạn tham số đã đối chiếu")
    if (settings.parameter_schema_bindings or {}).get(
        resource_id
    ) != parameter_fingerprint(resource_id):
        raise ValueError(
            "Bộ thông số hiệu ứng đã đổi hoặc chưa được chốt; chọn lại tùy chỉnh cho lô mới"
        )
    known = {p["name"] for p in specification["parameters"]}
    if set(override) - known:
        raise ValueError("Tên tham số không thuộc hiệu ứng đã chọn")
    result = []
    for parameter in specification["parameters"]:
        value = override.get(parameter["name"], parameter["default"])
        if (
            not math.isfinite(value)
            or not parameter["minimum"] <= value <= parameter["maximum"]
        ):
            raise ValueError(
                f"{parameter['label']}: giá trị ngoài giới hạn đã đối chiếu"
            )
        result.append(
            {
                "name": parameter["name"],
                "default_value": parameter["default"],
                "value": value,
            }
        )
    return result


@lru_cache(maxsize=2)
def _catalog_effect_hashes(catalog_path: str, mtime_ns: int) -> dict[str, str | None]:
    catalog = json.loads(Path(catalog_path).read_text(encoding="utf-8-sig"))
    return {
        row["resource_id"]: row.get("md5")
        for row in catalog.get("by_panel", {}).get("effects2", [])
        if row.get("app_target") == "capcut" and row.get("app_id") == 359289
    }


def validate_effect_parameters(settings) -> None:
    if not settings.enabled or not settings.parameter_overrides:
        return
    if not CATALOG_PATH.is_file():
        return
    hashes = _catalog_effect_hashes(str(CATALOG_PATH), CATALOG_PATH.stat().st_mtime_ns)
    for resource_id in settings.resource_ids:
        if (
            expected_parameters(settings, resource_id) is not None
            and hashes.get(resource_id)
            != parameter_options()[resource_id]["package_hash"]
        ):
            raise ValueError(
                "Phiên bản gói hiệu ứng đã đổi; cần đối chiếu lại giới hạn tham số"
            )


def apply_effect_parameters(content, configuration) -> None:
    creative = (
        configuration.automation.creative
        if configuration and configuration.automation
        else None
    )
    if not creative or not creative.effects.enabled:
        return
    references = {
        ref
        for track in content["tracks"]
        if track.get("name") == "B-roll" and track.get("type") == "video"
        for segment in track["segments"]
        for ref in segment.get("extra_material_refs", [])
    }
    for material in content["materials"].get("video_effects", []):
        if (
            material.get("id") not in references
            or material.get("type") != "video_effect"
        ):
            continue
        material["source_platform"] = 1
        expected = expected_parameters(
            creative.effects, str(material.get("resource_id"))
        )
        if expected is not None:
            material["adjust_params"] = expected


def inspect_effect_parameters(settings, resource_id, linked) -> list[str]:
    try:
        expected = expected_parameters(settings, resource_id)
    except ValueError as error:
        return [str(error)]
    materials = [
        m
        for m in linked
        if m.get("type") == "video_effect" and str(m.get("resource_id")) == resource_id
    ]
    if len(materials) != 1:
        return ["Thiếu/thừa hiệu ứng cần tinh chỉnh tham số"]
    material = materials[0]
    if material.get("source_platform") != 1:
        return ["Nguồn tài nguyên hiệu ứng không khớp CapCut PC"]
    if expected is None:
        return []
    if material.get("adjust_params") != expected:
        return ["Tham số hiệu ứng lệch cấu hình đã chốt"]
    return []
