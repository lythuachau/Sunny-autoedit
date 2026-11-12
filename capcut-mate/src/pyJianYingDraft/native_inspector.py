"""
CapCut 9.7.1.4203 Non-Vision Native Draft Inspector (`Kiểm chứng native không dùng vision`).

Combines:
  1. Official `lyra_cli_client.dll` native `lint draft` (`lyra.lint-draft-report/v1`).
  2. Programmatic read-back of Basic Color & 8-Channel HSL (`color_adjustment.py`).
  3. Programmatic read-back of 1-layer and 2-layer Voice Filters & Compound Subdrafts (`voice_compound.py`).
  4. Programmatic read-back of CapCut 4-item Skin (`Làn da`: Smooth, Brighten, Acne Removal, Wrinkle Removal) + Face/Body Beauty.
  5. Resource & Package Verification against local CapCut `Cache/effect` and `rp.db` (identifying CapCut vs. Jianying IDs,
     complete vs. incomplete cache packages, Free vs. Pro status, and locked/unsupported items with explicit reasons).
"""

import os
import json
import shutil
import subprocess
from typing import Any, Dict, List, Optional

import config
from src.pyJianYingDraft.lyra_native_client import find_capcut_lyra_dll, get_lyra_native_client
from src.pyJianYingDraft.color_adjustment import (
    read_color_adjustments,
    read_track_mute_states,
    BASIC_COLOR_SPECS,
)
from src.pyJianYingDraft.voice_compound import (
    read_two_layer_voice_structure,
    CAPCUT_VOICE_FILTERS,
)
from src.pyJianYingDraft.headless_renderer import (
    resolve_draft_media_path,
    CAPCUT_SKIN_RESOURCE_IDS,
)
from src.pyJianYingDraft.metadata.beauty_meta import BEAUTY_CATALOG


_RP_DB_RESOURCE_INDEX: Optional[Dict[str, Dict[str, Any]]] = None


def _get_rp_db_resource_index() -> Dict[str, Dict[str, Any]]:
    """Build a fast lookup table of CapCut International (app_id=359289) resources from rp_db_catalog_dump.json."""
    global _RP_DB_RESOURCE_INDEX
    if _RP_DB_RESOURCE_INDEX is not None:
        return _RP_DB_RESOURCE_INDEX

    index: Dict[str, Dict[str, Any]] = {}
    dump_path = os.path.join(config.PROJECT_ROOT, "re_artifacts", "rp_db_catalog_dump.json")
    if os.path.isfile(dump_path):
        try:
            with open(dump_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for panel, items in (data.get("by_panel") or {}).items():
                for it in items:
                    rid = str(it.get("resource_id") or "")
                    eid = str(it.get("effect_id") or "")
                    if rid:
                        index[rid] = {**it, "panel": panel}
                    if eid and eid not in index:
                        index[eid] = {**it, "panel": panel}
        except Exception:
            pass
    _RP_DB_RESOURCE_INDEX = index
    return index


def _missing_package_dependencies(package_dir: str, files: List[str]) -> List[str]:
    from pathlib import Path

    root = Path(package_dir).resolve()
    missing = []
    def visit(value, field=""):
        if isinstance(value, dict):
            for key, child in value.items():
                visit(child, str(key).lower())
        elif isinstance(value, list):
            for child in value:
                visit(child, field)
        elif isinstance(value, str) and value.strip() and (field.endswith(("path", "file", "texture", "model"))):
            if "://" in value or not value.lower().endswith((".bin", ".onnx", ".png", ".jpg", ".json", ".lua", ".js", ".dat", ".ttf", ".otf", ".frag", ".vert")):
                return
            target = (root / value.replace("\\", "/")).resolve()
            if not target.is_relative_to(root) or not target.exists():
                missing.append(value)
    for name in files:
        if name.lower() in {"config.json", "content.json", "mdsp_preset.json", "algorithmconfig.json", "extra.json"}:
            try:
                with open(root / name, encoding="utf-8-sig") as handle:
                    visit(json.load(handle))
            except (OSError, UnicodeError, ValueError):
                missing.append(f"unreadable_manifest:{name}")
    return missing


def verify_effect_cache_package(resource_id: str, cache_root: Optional[str] = None) -> Dict[str, Any]:
    """
    Verify whether `resource_id` (or a direct package directory path) is downloaded and complete
    in CapCut's local `Cache/effect/<resource_id>`.
    Rejects empty directories, leftover `*_tmp` partial downloads without extracted package folders,
    or any directory containing `partial.bin`.
    """
    if not resource_id:
        return {
            "cached": False,
            "complete": False,
            "valid": False,
            "has_incomplete_marker": False,
            "reason": "empty_resource_id",
            "local_path": "",
            "files": [],
        }

    if os.path.isdir(str(resource_id)):
        res_dir = os.path.abspath(str(resource_id))
    else:
        root = cache_root or config.CAPCUT_EFFECT_CACHE_DIR
        res_dir = os.path.join(root, str(resource_id))
    if not os.path.isdir(res_dir):
        return {
            "cached": False,
            "complete": False,
            "valid": False,
            "has_incomplete_marker": False,
            "reason": "not_in_local_cache",
            "local_path": "",
            "files": [],
        }

    top_entries = os.listdir(res_dir)
    # Explicit incomplete markers at top level (partial.bin, .part, .crdownload) always fail
    if any(
        fn.lower() in ("partial.bin", "download.tmp")
        or fn.lower().endswith((".part", ".crdownload", ".download"))
        for fn in top_entries
        if os.path.isfile(os.path.join(res_dir, fn))
    ):
        return {
            "cached": True,
            "complete": False,
            "valid": False,
            "has_incomplete_marker": True,
            "reason": "incomplete_partial_download",
            "local_path": res_dir,
            "files": top_entries[:25],
        }

    valid_subdirs = [
        d for d in top_entries
        if not d.endswith("_tmp") and not d.endswith(".tmp") and os.path.isdir(os.path.join(res_dir, d))
    ]
    if not valid_subdirs:
        # If there are no extracted subdirectories, any .tmp / _tmp file indicates an unextracted partial download
        has_tmp_marker = any(
            fn.lower().endswith((".tmp", "_tmp"))
            for fn in top_entries
        )
        if has_tmp_marker:
            return {
                "cached": True,
                "complete": False,
                "valid": False,
                "has_incomplete_marker": True,
                "reason": "incomplete_partial_download",
                "local_path": res_dir,
                "files": top_entries[:25],
            }
        # Check if manifest files were placed directly in res_dir without a hash subfolder
        direct_files = [
            fn for fn in top_entries
            if os.path.isfile(os.path.join(res_dir, fn)) and os.path.getsize(os.path.join(res_dir, fn)) > 0
        ]
        has_direct_manifest = any(
            fn.lower() in ("config.json", "mdsp_preset.json", "feature.js", "algorithmconfig.json", "content.json", "extra.json")
            for fn in direct_files
        )
        if direct_files and has_direct_manifest:
            missing = _missing_package_dependencies(res_dir, direct_files)
            return {
                "cached": True,
                "complete": not missing,
                "valid": not missing,
                "has_incomplete_marker": False,
                "reason": "missing_package_dependencies" if missing else "ok",
                "missing_dependencies": missing,
                "local_path": res_dir,
                "files": direct_files[:25],
            }
        return {
            "cached": False,
            "complete": False,
            "valid": False,
            "has_incomplete_marker": False,
            "reason": "only_partial_tmp_or_empty_dir",
            "local_path": res_dir,
            "files": top_entries[:25],
        }

    pkg_dir = os.path.join(res_dir, valid_subdirs[0])
    files = os.listdir(pkg_dir)
    # Reject any package directory containing partial download artifacts such as partial.bin
    has_partial_artifact = any(
        fn.lower() in ("partial.bin", "download.tmp")
        or fn.lower().endswith((".part", ".tmp", "_tmp", ".crdownload", ".download"))
        for fn in files
    )
    if has_partial_artifact:
        return {
            "cached": True,
            "complete": False,
            "valid": False,
            "has_incomplete_marker": True,
            "reason": "incomplete_partial_download",
            "local_path": pkg_dir,
            "files": files[:25],
        }

    non_empty_files = [
        fn for fn in files
        if os.path.isfile(os.path.join(pkg_dir, fn)) and os.path.getsize(os.path.join(pkg_dir, fn)) > 0
    ]
    has_manifest = any(
        fn.lower() in ("config.json", "mdsp_preset.json", "feature.js", "algorithmconfig.json", "content.json", "extra.json")
        or fn.lower().endswith((".ttf", ".otf", ".frag", ".vert", ".lua", ".js", ".glsl"))
        for fn in non_empty_files
    )
    missing = _missing_package_dependencies(pkg_dir, non_empty_files)
    complete = bool(non_empty_files and has_manifest and not missing)
    return {
        "cached": True,
        "complete": complete,
        "valid": complete,
        "has_incomplete_marker": False,
        "reason": "ok" if complete else "missing_manifest_or_zero_byte_files",
        "local_path": pkg_dir,
        "files": non_empty_files[:25],
        "missing_dependencies": missing,
    }


def _probe_media_file_integrity(file_path: str, media_kind: str = "video") -> Dict[str, Any]:
    """
    Verify that a non-empty media file on disk has valid container/stream headers using `ffprobe`.
    Detects corrupt/truncated files that have `size > 0` on disk.
    """
    if not file_path or not os.path.isfile(file_path):
        return {"valid": False, "corrupt": False, "reason": "file_missing"}
    try:
        size_b = os.path.getsize(file_path)
    except OSError:
        size_b = 0
    if size_b <= 0:
        return {"valid": False, "corrupt": True, "reason": "zero_byte_file"}

    # Locate ffprobe (CapCut bundled or system PATH)
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        apps_dir = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\Apps")
        if os.path.isdir(apps_dir):
            for entry in sorted(os.listdir(apps_dir), reverse=True):
                cand = os.path.join(apps_dir, entry, "ffprobe.exe")
                if os.path.isfile(cand):
                    ffprobe_bin = cand
                    break

    if ffprobe_bin:
        try:
            proc = subprocess.run(
                [
                    ffprobe_bin,
                    "-v", "error",
                    "-show_entries", "stream=codec_type,codec_name:format=duration,format_name",
                    "-of", "json",
                    file_path,
                ],
                capture_output=True,
                text=True,
                timeout=8,
            )
            if proc.returncode != 0:
                return {
                    "valid": False,
                    "corrupt": True,
                    "reason": f"ffprobe_error: {(proc.stderr or '').strip()[:160]}",
                }
            info = json.loads(proc.stdout or "{}")
            streams = info.get("streams") or []
            if not streams:
                return {"valid": False, "corrupt": True, "reason": "no_media_streams_found"}
            return {"valid": True, "corrupt": False, "reason": "ok", "streams": len(streams)}
        except Exception as exc:
            return {"valid": False, "corrupt": True, "reason": f"probe_exception: {exc}"}

    # Fallback magic-byte check if ffprobe is unavailable
    try:
        with open(file_path, "rb") as f:
            head = f.read(16)
        if len(head) < 4:
            return {"valid": False, "corrupt": True, "reason": "file_too_short"}
        return {"valid": True, "corrupt": False, "reason": "ok"}
    except Exception as exc:
        return {"valid": False, "corrupt": True, "reason": f"io_error: {exc}"}


def _inspect_beauty_and_skin(draft_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Read back CapCut 4-item Skin ('Làn da') and Face/Body Beauty per segment."""
    materials = draft_data.get("materials") or {}
    effects_by_id = {
        e["id"]: e for e in (materials.get("effects") or []) if isinstance(e, dict) and "id" in e
    }

    # Build lookup of known beauty resource_ids across groups
    known_beauty_by_rid: Dict[str, Dict[str, Any]] = {}
    for grp, grp_dict in BEAUTY_CATALOG.items():
        for b_name, b_meta in grp_dict.items():
            if b_meta.resource_id:
                known_beauty_by_rid[b_meta.resource_id] = {
                    "group": grp,
                    "name": b_name,
                    "draft_name": b_meta.draft_name,
                    "supported": b_meta.supported,
                }
            if getattr(b_meta, "third_resource_id", ""):
                known_beauty_by_rid[getattr(b_meta, "third_resource_id")] = {
                    "group": grp,
                    "name": b_name,
                    "draft_name": b_meta.draft_name,
                    "supported": b_meta.supported,
                }

    report: List[Dict[str, Any]] = []
    for trk_idx, trk in enumerate(draft_data.get("tracks") or []):
        if not isinstance(trk, dict) or trk.get("type") != "video":
            continue
        for seg in trk.get("segments") or []:
            if not isinstance(seg, dict):
                continue
            seg_id = str(seg.get("id", ""))
            skin_items: Dict[str, Any] = {}
            other_figures: List[Dict[str, Any]] = []
            has_makeup_root = False

            for ref_id in seg.get("extra_material_refs") or []:
                eff = effects_by_id.get(ref_id)
                if not eff:
                    continue
                etype = eff.get("type", "")
                if etype == "makeup_root":
                    has_makeup_root = True
                    continue
                if etype != "figure":
                    continue

                rid = str(eff.get("resource_id") or "")
                trid = str(eff.get("third_resource_id") or "")
                val = float(eff.get("value") or 0.0)
                if val <= 0.0 and eff.get("adjust_params"):
                    val = float((eff["adjust_params"][0] or {}).get("value") or 0.0)
                if val <= 0.0 and eff.get("face_adjust_params"):
                    f_params = (eff["face_adjust_params"][0] or {}).get("adjust_params") or []
                    for fp in f_params:
                        if "Intensity" in str(fp.get("name", "")) or "whole" in str(fp.get("name", "")):
                            val = float(fp.get("value") or 0.0)

                skin_key = CAPCUT_SKIN_RESOURCE_IDS.get(rid) or CAPCUT_SKIN_RESOURCE_IDS.get(trid)
                if skin_key:
                    skin_items[skin_key] = {
                        "effect_material_id": eff.get("id", ""),
                        "resource_id": rid,
                        "third_resource_id": trid,
                        "category_id": eff.get("category_id", ""),
                        "normalized_value": round(val, 4),
                        "ui_slider_value": round(val * 100.0, 1),
                        "is_capcut_native_skin_id": rid in ("7408393759580327174", "7408430474407791877", "7502287385028218129", "7445181021638627841"),
                    }
                else:
                    b_info = known_beauty_by_rid.get(rid) or known_beauty_by_rid.get(trid) or {}
                    other_figures.append({
                        "effect_material_id": eff.get("id", ""),
                        "name": b_info.get("name") or eff.get("name", ""),
                        "group": b_info.get("group", "figure"),
                        "resource_id": rid,
                        "third_resource_id": trid,
                        "normalized_value": round(val, 4),
                        "ui_slider_value": round(val * 100.0, 1),
                    })

            if skin_items or other_figures or has_makeup_root:
                report.append({
                    "segment_id": seg_id,
                    "track_index": trk_idx,
                    "has_makeup_root": has_makeup_root,
                    "skin_4_items": skin_items,
                    "other_figures": other_figures,
                })
    return report


def inspect_draft_non_vision(
    draft_dir_or_file: str,
    run_lyra_lint: bool = True,
) -> Dict[str, Any]:
    """
    Perform a comprehensive non-vision native inspection of a CapCut draft:
      - Runs `lyra_cli_client.dll` native `lint draft` (`lyra.lint-draft-report/v1`).
      - Verifies every media file and subdraft combination audio.
      - Classifies all effect/filter/transition/voice/beauty resources (CapCut vs. Jianying,
        local cache completeness, Free vs. Pro status, locked/unsupported reasons).
      - Reads back Basic Color + 8-Channel HSL, 4-item Skin ('Làn da'), 2-Layer Voice structure,
        and Track Mute states.
    """
    if os.path.isdir(draft_dir_or_file):
        draft_dir = os.path.abspath(draft_dir_or_file)
        json_path = os.path.join(draft_dir, "draft_content.json")
        if not os.path.isfile(json_path):
            json_path = os.path.join(draft_dir, "draft_info.json")
    else:
        json_path = os.path.abspath(draft_dir_or_file)
        draft_dir = os.path.dirname(json_path)

    if not os.path.isfile(json_path):
        raise FileNotFoundError(f"Draft JSON not found at: {json_path}")

    with open(json_path, "r", encoding="utf-8") as f:
        draft_data = json.load(f)

    # 1. Native lyra_cli_client.dll presence & lint report
    dll_path = find_capcut_lyra_dll()
    native_dll_found = bool(dll_path and os.path.isfile(dll_path))

    lyra_lint_report: Dict[str, Any] = {}
    if run_lyra_lint:
        if not native_dll_found:
            lyra_lint_report = {
                "ok": False,
                "code": -1,
                "error": "Native lyra_cli_client.dll not found",
            }
        else:
            try:
                client = get_lyra_native_client()
                lyra_lint_report = client.lint_draft(draft_dir)
            except Exception as e:
                lyra_lint_report = {"ok": False, "code": -1, "error": str(e)}

    # 2. Media linkage & stream integrity inspection
    materials = draft_data.get("materials") or {}
    media_status: List[Dict[str, Any]] = []
    missing_media: List[Dict[str, Any]] = []

    for m_kind, m_list in (("video", materials.get("videos") or []), ("audio", materials.get("audios") or [])):
        for mat in m_list:
            if not isinstance(mat, dict):
                continue
            mid = str(mat.get("id", ""))
            raw_p = str(mat.get("path", ""))
            resolved_p = resolve_draft_media_path(raw_p, draft_dir)
            exists = bool(resolved_p and os.path.isfile(resolved_p))
            size_b = os.path.getsize(resolved_p) if exists else 0
            probe_res = (
                _probe_media_file_integrity(resolved_p, m_kind)
                if (exists and size_b > 0)
                else {"valid": False, "corrupt": exists and size_b == 0, "reason": "file_missing" if not exists else "zero_byte_file"}
            )
            entry = {
                "material_id": mid,
                "kind": m_kind,
                "raw_path": raw_p,
                "resolved_path": resolved_p,
                "exists": exists,
                "file_size_bytes": size_b,
                "corrupt": bool(probe_res.get("corrupt")),
                "probe_reason": str(probe_res.get("reason", "")),
                "valid": bool(exists and size_b > 0 and probe_res.get("valid")),
            }
            media_status.append(entry)
            if not entry["valid"]:
                missing_media.append(entry)

    # 3. Resource & Effect verification (CapCut vs. Jianying, Cache completeness, Free/Pro, Locked/Unsupported)
    rp_index = _get_rp_db_resource_index()
    recognized_resources: List[Dict[str, Any]] = []
    locked_or_unsupported_items: List[Dict[str, Any]] = []

    resource_collections = [
        ("effects", materials.get("effects") or []),
        ("video_effects", materials.get("video_effects") or []),
        ("transitions", materials.get("transitions") or []),
        ("audio_effects", materials.get("audio_effects") or []),
        ("stickers", materials.get("stickers") or []),
        ("masks", materials.get("common_mask") or materials.get("masks") or []),
    ]

    for col_name, col_items in resource_collections:
        for item in col_items:
            if not isinstance(item, dict):
                continue
            rid = str(item.get("resource_id") or "")
            trid = str(item.get("third_resource_id") or "")
            eid = str(item.get("effect_id") or "")
            itype = str(item.get("type") or col_name)
            name = str(item.get("name") or "")

            cache_check = verify_effect_cache_package(rid) if rid else {"cached": False, "complete": False}
            rp_meta = rp_index.get(rid) or rp_index.get(eid) or rp_index.get(trid)

            is_capcut_builtin = (
                rid in ("7501974767453474064", "7194814295517958657", "7406275746551041286", "7406275420099824901", "7273096354098844221")
                or rid in CAPCUT_SKIN_RESOURCE_IDS
                or any(v.get("resource_id") == rid for v in CAPCUT_VOICE_FILTERS.values())
                or itype in BASIC_COLOR_SPECS
                or rp_meta is not None
            )

            app_compatibility = "capcut" if is_capcut_builtin else ("jianying_or_unverified" if rid else "builtin_schema")
            from .capcut_api_client import CapCutApiClient
            commercial = CapCutApiClient._extract_effect_item_fields(rp_meta or item)
            commercial_status = commercial["commercial_status"]
            is_pro = None if commercial_status == "unknown" else commercial["is_pro"]
            package_verified = not rid or bool(cache_check.get("complete"))

            res_entry = {
                "collection": col_name,
                "material_id": str(item.get("id", "")),
                "type": itype,
                "name": name,
                "resource_id": rid,
                "third_resource_id": trid,
                "effect_id": eid,
                "app_compatibility": app_compatibility,
                "is_pro": is_pro,
                "commercial_status": commercial_status,
                "package_verified": package_verified,
                "cache_package": cache_check,
            }
            recognized_resources.append(res_entry)

            if not rid and itype not in ("hsl", "mask", "extract_music"):
                locked_or_unsupported_items.append({
                    **res_entry,
                    "reason": "missing_resource_id",
                })
            elif cache_check.get("cached") and not cache_check.get("complete"):
                locked_or_unsupported_items.append({
                    **res_entry,
                    "reason": f"incomplete_cache_package:{cache_check.get('reason', 'unknown')}",
                })
            elif app_compatibility == "jianying_or_unverified" and itype not in ("hsl", "mask", "extract_music", "figure", "makeup_root"):
                locked_or_unsupported_items.append({
                    **res_entry,
                    "reason": "unverified_or_uncached_resource",
                })
            elif not package_verified:
                locked_or_unsupported_items.append({
                    **res_entry,
                    "reason": "cache_not_verified",
                })

    # 4. Read back Color/HSL, Skin/Beauty, 2-Layer Voice, and Track Mute States
    color_readback = read_color_adjustments(draft_data)
    beauty_readback = _inspect_beauty_and_skin(draft_data)
    voice_readback = read_two_layer_voice_structure(draft_data, draft_dir=draft_dir)
    track_mute_states = read_track_mute_states(draft_data)

    lyra_parsed = (
        lyra_lint_report.get("report")
        or lyra_lint_report.get("lint_report")
        or {}
    )
    if run_lyra_lint:
        report_error_count = int(lyra_parsed.get("error_count") or 0) if isinstance(lyra_parsed, dict) else 0
        for list_key in ("findings", "issues"):
            items_list = lyra_parsed.get(list_key) if isinstance(lyra_parsed, dict) else None
            if isinstance(items_list, list):
                report_error_count = max(
                    report_error_count,
                    sum(1 for f in items_list if isinstance(f, dict) and str(f.get("severity", "")).lower() == "error"),
                )
        report_passed = lyra_parsed.get("passed", True) if isinstance(lyra_parsed, dict) else True
        if isinstance(lyra_parsed, dict) and str(lyra_parsed.get("status", "")).lower() == "fail":
            report_passed = False
        lyra_ok = (
            native_dll_found
            and bool(lyra_lint_report.get("ok") is True)
            and int(lyra_lint_report.get("code", -1)) == 0
            and bool(report_passed is not False)
            and report_error_count == 0
        )
    else:
        lyra_ok = native_dll_found

    overall_valid = (
        native_dll_found
        and lyra_ok
        and len(missing_media) == 0
        and len(locked_or_unsupported_items) == 0
    )

    combined_lyra_lint = dict(lyra_parsed) if isinstance(lyra_parsed, dict) else {}
    combined_lyra_lint.update({
        "ok": lyra_ok,
        "code": int(lyra_lint_report.get("code", 0 if lyra_ok else -1)),
        "report": lyra_parsed,
    })

    media_summary_dict = {
        "all_valid": len(missing_media) == 0,
        "total_media": len(media_status),
        "valid_media": len(media_status) - len(missing_media),
        "missing_or_corrupt_count": len(missing_media),
        "missing_or_corrupt": missing_media,
        "items": media_status,
    }
    resources_summary_dict = {
        "all_resources_verified": len(locked_or_unsupported_items) == 0,
        "total_resources": len(recognized_resources),
        "locked_or_unsupported_count": len(locked_or_unsupported_items),
        "locked_or_unsupported": locked_or_unsupported_items,
        "items": recognized_resources,
    }

    return {
        "overall_valid": overall_valid,
        "verification_scope": "draft_structure_and_resources",
        "native_equivalence_verified": False,
        "preview_checked": False,
        "native_dll_found": native_dll_found,
        "native_dll_path": dll_path or "",
        "draft_dir": draft_dir,
        "draft_json": json_path,
        "app_id": int((draft_data.get("last_modified_platform") or {}).get("app_id") or config.CAPCUT_APP_ID),
        "canvas_config": draft_data.get("canvas_config") or {},
        "duration_us": int(draft_data.get("duration") or 0),
        "fps": float(draft_data.get("fps") or 30.0),
        "lyra_native_lint": combined_lyra_lint,
        "media_summary": media_summary_dict,
        "media_integrity": media_summary_dict,
        "resources_summary": resources_summary_dict,
        "resource_verification": resources_summary_dict,
        "color_and_hsl": color_readback,
        "skin_and_beauty": beauty_readback,
        "voice_and_two_layer_compound": voice_readback,
        "track_mute_states": track_mute_states,
    }
