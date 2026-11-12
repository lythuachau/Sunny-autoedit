from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from datetime import UTC, datetime
from pathlib import Path

from .material_catalog import CATALOG_PATH

MANIFESTS = {
    "config.json",
    "content.json",
    "mdsp_preset.json",
    "algorithmconfig.json",
    "extra.json",
}
DEPENDENCY_SUFFIXES = {
    ".bin",
    ".onnx",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".json",
    ".lua",
    ".js",
    ".dat",
    ".ttf",
    ".otf",
    ".frag",
    ".vert",
    ".glsl",
}


def default_effect_cache() -> Path | None:
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) / "CapCut/User Data/Cache/effect" if local else None


def _dependency_paths(value, field="", depth=0):
    if depth > 60:
        raise ValueError("manifest_nesting_limit")
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _dependency_paths(child, str(key).lower(), depth + 1)
    elif isinstance(value, list):
        for child in value:
            yield from _dependency_paths(child, field, depth + 1)
    elif (
        isinstance(value, str)
        and value.strip()
        and field.endswith(("path", "file", "texture", "model"))
        and Path(value).suffix.lower() in DEPENDENCY_SUFFIXES
    ):
        yield value


def inspect_package(cache_root: Path, resource_id: str, expected_md5: str) -> dict:
    result = {"status": "needs_review", "issues": [], "files": 0, "references": 0}
    if not re.fullmatch(r"[0-9]+", resource_id) or not re.fullmatch(
        r"[a-f0-9]{32}", expected_md5
    ):
        return result | {"issues": ["missing_package_identity"]}
    try:
        root = cache_root.resolve()
        package = root / resource_id / expected_md5
        if not package.resolve().is_relative_to(root):
            return result | {"issues": ["package_outside_cache"]}
        try:
            package_stat = package.stat()
        except FileNotFoundError:
            return result | {
                "status": "missing",
                "issues": ["expected_package_missing"],
            }
        if not stat.S_ISDIR(package_stat.st_mode):
            return result | {"issues": ["package_not_directory"]}
        manifests = []
        files = []
        pending = [package]
        entries = 0
        while pending:
            for path in pending.pop().iterdir():
                entries += 1
                if entries > 5000:
                    return result | {"issues": ["package_entry_limit"]}
                if path.is_symlink() or not path.resolve().is_relative_to(
                    package.resolve()
                ):
                    return result | {"issues": ["package_link_requires_review"]}
                if path.name.lower() == "partial.bin" or path.name.lower().endswith(
                    (".tmp", "_tmp", ".part", ".crdownload", ".download")
                ):
                    return result | {
                        "status": "partial",
                        "issues": ["partial_download"],
                    }
                mode = path.stat().st_mode
                if stat.S_ISDIR(mode):
                    pending.append(path)
                elif stat.S_ISREG(mode):
                    files.append(path)
                    if path.name.lower() in MANIFESTS:
                        manifests.append(path)
        result["files"] = len(files)
        if not manifests or len(manifests) > 100:
            return result | {"issues": ["manifest_missing_or_limit"]}
        if sum(path.stat().st_size for path in manifests) > 8_000_000:
            return result | {"issues": ["manifest_total_size_limit"]}
        issues = []
        for manifest in manifests:
            if manifest.stat().st_size > 2_000_000:
                issues.append("manifest_size_limit")
                continue
            try:
                data = json.loads(manifest.read_text(encoding="utf-8-sig"))
                if not isinstance(data, (dict, list)) or not data:
                    raise ValueError("empty_or_scalar_manifest")
                dependencies = list(_dependency_paths(data))
            except (ValueError, UnicodeError, RecursionError):
                issues.append("manifest_unreadable")
                continue
            for dependency in dependencies:
                result["references"] += 1
                if "://" in dependency or Path(dependency).is_absolute():
                    issues.append("external_dependency_requires_review")
                    continue
                target = (package / dependency.replace("\\", "/")).resolve()
                if not target.is_relative_to(package.resolve()):
                    issues.append("dependency_outside_package")
                else:
                    try:
                        target_stat = target.stat()
                    except FileNotFoundError:
                        issues.append("dependency_missing_or_empty")
                        continue
                    if (
                        not stat.S_ISREG(target_stat.st_mode)
                        or target_stat.st_size == 0
                    ):
                        issues.append("dependency_missing_or_empty")
        result["issues"] = sorted(set(issues))
        result["status"] = "needs_review" if issues else "files_checked"
        return result
    except PermissionError:
        return result | {"status": "unreadable", "issues": ["package_access_denied"]}
    except (OSError, RuntimeError):
        return result | {"status": "unreadable", "issues": ["package_read_error"]}


def audit_transitions(resource_ids: list[str], cache_root: Path) -> dict:
    source = CATALOG_PATH.read_bytes()
    data = json.loads(source.decode("utf-8-sig"))
    catalog = {
        str(row.get("resource_id")): row
        for row in data.get("by_panel", {}).get("transitions", [])
        if row.get("app_target") == "capcut" and row.get("app_id") == 359289
    }
    rows = []
    for resource_id in sorted(set(resource_ids)):
        item = catalog.get(resource_id)
        package = (
            inspect_package(cache_root, resource_id, str(item.get("md5", "")).lower())
            if item
            else {"status": "needs_review", "issues": ["missing_capcut_catalog"]}
        )
        rows.append(
            {
                "resource_id": resource_id,
                "title": item.get("title", resource_id) if item else resource_id,
                "package": package,
                "preview_url_available": bool(item and item.get("video_preview_url")),
                "commercial_status": item.get("commercial_status", "unknown")
                if item
                else "unknown",
                "entitlement_verified": False,
                "archive_hash_verified": False,
                "native_preview_verified": False,
            }
        )
    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "cache_root": str(cache_root.resolve()),
        "catalog_sha256": hashlib.sha256(source).hexdigest(),
        "items": rows,
        "scope": "Local files and recognized manifest references only; not package authenticity, entitlement or native playback",
        "network_used": False,
    }
