"""
core/draft_installer.py
Cài draft do capcut-mate tạo vào thư mục Projects của CapCut để mở +
xuất video MIỄN PHÍ ngay trên máy (không cần apiKey cloud của gen_video).

capcut-mate lưu draft tự chứa (self-contained): toàn bộ ảnh/audio đã tải về
assets/ với đường dẫn tuyệt đối trong draft_content.json / draft_info.json.
Vì thế chỉ cần:
  1. Copy thư mục draft -> <CapCut Projects>/com.lveditor.draft/<draft_id>
  2. Ghi lại đường dẫn tuyệt đối cũ -> mới trong các file JSON
  3. Sửa draft_fold_path (draft_meta_info.json) trỏ về vị trí mới
Sau đó CapCut sẽ thấy draft trong mục "Dự án".
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import time
import uuid
from pathlib import Path
from typing import Callable, Optional

LogFn = Callable[[str], None]

# Các file JSON có nhúng đường dẫn tuyệt đối cần ghi lại
_PATH_JSON_FILES = (
    "draft_content.json",
    "draft_content.json.bak",
    "draft_info.json",
    "draft_info.json.bak",
    "draft_meta_info.json",
    "draft_meta_info.json.bak",
    "project.json",
    "project.json.bak",
    "template.json",
    "template.tmp",
    "template-2.tmp",
)

_TEMPLATE_UUIDS = {
    "",
    "BC69C7CD-7C5E-4185-B284-AF3E1047A664",
    "9977D3AA-CA25-4c52-B049-0D135322A1B8",
    "F8B72D13-7BB1-430B-89F1-BBECD092E08D",
}


def _force_remove_readonly(func, path, exc_info) -> None:
    os.chmod(path, stat.S_IWRITE)
    func(path)


def detect_capcut_projects_dir() -> Optional[Path]:
    """
    Tự dò thư mục Projects của CapCut PC (bản Quốc tế).
    Trả None nếu không tìm thấy thư mục dự án CapCut.
    """
    local = os.getenv("LOCALAPPDATA")
    if not local:
        return None
    candidate = Path(local) / "CapCut" / "User Data" / "Projects" / "com.lveditor.draft"
    return candidate if candidate.exists() else None


def _resolve_cached_effect_subdir(effect_cache_root: Path, *ids: str) -> Optional[str]:
    artist_cache_root = effect_cache_root.parent / "artistEffect"
    roots = [r for r in (effect_cache_root, artist_cache_root) if r.is_dir()]
    for raw_id in ids:
        cid = str(raw_id or "").strip()
        if not cid:
            continue
        for root in roots:
            folder = root / cid
            if not folder.is_dir():
                continue
            for sub in sorted(folder.iterdir()):
                if sub.is_dir() and not sub.name.endswith("_tmp") and not (sub / "partial.bin").exists():
                    return sub.as_posix()
    return None


def _enrich_local_capcut_effect_paths(draft_dir: Path) -> int:
    local = os.getenv("LOCALAPPDATA")
    if not local:
        return 0
    effect_cache_root = Path(local) / "CapCut" / "User Data" / "Cache" / "effect"
    if not effect_cache_root.is_dir():
        return 0

    enriched_count = 0
    content_files = (
        "draft_content.json",
        "draft_content.json.bak",
        "draft_info.json",
        "draft_info.json.bak",
        "template.json",
        "template.tmp",
        "template-2.tmp",
    )
    for fname in content_files:
        for fpath in draft_dir.rglob(fname):
            if not fpath.is_file():
                continue
            try:
                data = json.loads(fpath.read_text(encoding="utf-8-sig"))
            except Exception:
                continue
            materials = data.get("materials")
            if not isinstance(materials, dict):
                continue
            file_changed = False
            _MASK_CACHE_MAP = {
                "line": ("7374020197990011409", "1068046536"),
                "rectangle": ("7374021450748924432", "1068046537"),
                "geometric_shape": ("7444423106988428600", "1068046538"),
                "mirror": ("7374021024985125377", "1068046539"),
                "circle": ("7374021188315517456", "1068046540"),
            }
            for cat in ("transitions", "video_effects", "effects", "audio_effects", "common_mask", "masks", "stickers"):
                for item in materials.get(cat) or []:
                    if not isinstance(item, dict):
                        continue
                    rid = str(item.get("resource_id") or item.get("sticker_id") or "").strip()
                    eid = str(item.get("effect_id") or "").strip()
                    if cat == "stickers":
                        if item.get("source_platform") != 1:
                            item["source_platform"] = 1
                            file_changed = True
                        if "check_flag" not in item:
                            item["check_flag"] = 1
                            file_changed = True
                        if "platform" not in item:
                            item["platform"] = "all"
                            file_changed = True
                    if cat in ("transitions", "audio_effects") and rid:
                        if not item.get("third_resource_id"):
                            item["third_resource_id"] = rid
                            file_changed = True
                        if item.get("source_platform") != 1:
                            item["source_platform"] = 1
                            file_changed = True
                    if cat == "video_effects":
                        if eid and (effect_cache_root / eid).is_dir() and rid != eid:
                            item["resource_id"] = eid
                            rid = eid
                            file_changed = True
                        if item.get("source_platform") != 1:
                            item["source_platform"] = 1
                            file_changed = True
                        if "enable_mask" not in item:
                            item["enable_mask"] = True
                            file_changed = True
                        if "effect_mask" not in item:
                            item["effect_mask"] = []
                            file_changed = True
                    if cat == "effects":
                        itype = str(item.get("type") or "").strip()
                        if itype == "figure":
                            if item.get("source_platform") != 1:
                                item["source_platform"] = 1
                                file_changed = True
                            if item.get("item_effect_type") != 21:
                                item["item_effect_type"] = 21
                                file_changed = True
                            if "visible" not in item:
                                item["visible"] = True
                                file_changed = True
                            if rid == "7408430474407791877" and not (effect_cache_root / rid).is_dir():
                                eid = "7408430463921949958"
                        elif itype == "makeup_root":
                            if rid == "7273096354098844221":
                                item["resource_id"] = "7406275420099824901"
                                item["third_resource_id"] = "7280056145232794113"
                                rid = "7406275420099824901"
                                file_changed = True
                            if item.get("source_platform") != 1:
                                item["source_platform"] = 1
                                file_changed = True
                            if "item_effect_type" not in item:
                                item["item_effect_type"] = 0
                                file_changed = True
                            if "visible" not in item:
                                item["visible"] = True
                                file_changed = True
                    if cat in ("common_mask", "masks"):
                        rtype = str(item.get("resource_type") or "").strip()
                        mask_info = _MASK_CACHE_MAP.get(rtype)
                        if mask_info:
                            cc_rid, cache_id = mask_info
                            if rtype in ("line", "rectangle", "mirror", "circle") and item.get("resource_id") != cc_rid:
                                item["resource_id"] = cc_rid
                                rid = cc_rid
                                file_changed = True
                            eid = cache_id
                        if "category" not in item:
                            item["category"] = "video"
                            file_changed = True
                        if "is_old_version" not in item:
                            item["is_old_version"] = False
                            file_changed = True
                        if "constant_material_id" not in item:
                            item["constant_material_id"] = str(uuid.uuid4()).upper()
                            file_changed = True
                        if "source_platform" not in item:
                            item["source_platform"] = 0
                            file_changed = True
                    if cat == "audio_effects":
                        if "constant_material_id" not in item:
                            item["constant_material_id"] = str(uuid.uuid4()).upper()
                            file_changed = True
                        if "is_vc_clone_tone" not in item:
                            item["is_vc_clone_tone"] = False
                            file_changed = True
                        if "vc_type" not in item:
                            item["vc_type"] = "none"
                            file_changed = True
                    if not item.get("path"):
                        resolved = _resolve_cached_effect_subdir(effect_cache_root, rid, eid)
                        if resolved:
                            item["path"] = resolved
                            enriched_count += 1
                            file_changed = True
                    if rid == "7501974767453474064" and item.get("path") and not item.get("lumi_hub_path"):
                        item["lumi_hub_path"] = f"{item['path']}/lumi_hub_path"
                        file_changed = True
            for hsl_item in materials.get("hsl") or []:
                if not isinstance(hsl_item, dict):
                    continue
                if not hsl_item.get("path"):
                    resolved = _resolve_cached_effect_subdir(effect_cache_root, "7501974767453474064", "7501974767453474064")
                    if resolved:
                        hsl_item["path"] = resolved
                        enriched_count += 1
                        file_changed = True
                if hsl_item.get("path") and not hsl_item.get("lumi_hub_path"):
                    hsl_item["lumi_hub_path"] = f"{hsl_item['path']}/lumi_hub_path"
                    file_changed = True
            for grp in materials.get("material_animations") or []:
                if not isinstance(grp, dict):
                    continue
                for anim in grp.get("animations") or []:
                    if not isinstance(anim, dict):
                        continue
                    rid = str(anim.get("resource_id") or "").strip()
                    eid = str(anim.get("effect_id") or "").strip()
                    if "third_resource_id" not in anim:
                        anim["third_resource_id"] = "0"
                        file_changed = True
                    if anim.get("source_platform") != 1:
                        anim["source_platform"] = 1
                        file_changed = True
                    if "category_id" not in anim:
                        anim["category_id"] = "ruchang" if anim.get("type") == "in" else ""
                        file_changed = True
                    if "category_name" not in anim:
                        anim["category_name"] = ""
                        file_changed = True
                    if not anim.get("path"):
                        resolved = _resolve_cached_effect_subdir(effect_cache_root, rid, eid)
                        if resolved:
                            anim["path"] = resolved
                            enriched_count += 1
                            file_changed = True
            figure_eff_ids = {
                str(e.get("id"))
                for e in (materials.get("effects") or [])
                if isinstance(e, dict) and e.get("type") == "figure" and e.get("id")
            }
            beauty_vid_ids = set()
            if figure_eff_ids:
                for trk in data.get("tracks") or []:
                    if isinstance(trk, dict) and trk.get("type") == "video":
                        for seg in trk.get("segments") or []:
                            if isinstance(seg, dict) and (set(seg.get("extra_material_refs") or []) & figure_eff_ids):
                                mid = str(seg.get("material_id") or "")
                                if mid:
                                    beauty_vid_ids.add(mid)
            for vmat in materials.get("videos") or []:
                if not isinstance(vmat, dict):
                    continue
                cur_cf = int(vmat.get("check_flag", 62978047) or 62978047)
                if cur_cf == 63487:
                    vmat["check_flag"] = 62978047
                    file_changed = True
                if str(vmat.get("id") or "") in beauty_vid_ids:
                    if not vmat.get("is_unified_beauty_mode"):
                        vmat["is_unified_beauty_mode"] = True
                        file_changed = True
                    if not vmat.get("is_set_beauty_mode"):
                        vmat["is_set_beauty_mode"] = True
                        file_changed = True
                    new_cf = int(vmat.get("check_flag", 62978047) or 62978047) | 0x03C00010
                    if vmat.get("check_flag") != new_cf:
                        vmat["check_flag"] = new_cf
                        file_changed = True

            default_font = Path(local) / "Microsoft" / "Windows" / "Fonts" / "Montserrat-ExtraBold.ttf"
            default_font_posix = default_font.as_posix() if default_font.is_file() else ""
            if default_font_posix:
                for txt_item in materials.get("texts") or []:
                    if not isinstance(txt_item, dict):
                        continue
                    if txt_item.get("font_path") in ("", "D:"):
                        txt_item["font_path"] = default_font_posix
                        txt_item["font_title"] = "Montserrat ExtraBold"
                        file_changed = True
                    raw_content = txt_item.get("content")
                    if isinstance(raw_content, str) and '"D:"' in raw_content:
                        try:
                            cdata = json.loads(raw_content)
                            for st in cdata.get("styles") or []:
                                if isinstance(st, dict) and isinstance(st.get("font"), dict):
                                    if st["font"].get("path") in ("", "D:"):
                                        st["font"]["path"] = default_font_posix
                            txt_item["content"] = json.dumps(cdata, ensure_ascii=False)
                            file_changed = True
                        except Exception:
                            pass
            if file_changed:
                fpath.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
    return enriched_count


def _rewrite_paths_in_json(
    file_path: Path,
    replacements: dict[str, str],
) -> int:
    """
    Đọc JSON, thay các đường dẫn cũ -> mới trong mọi chuỗi, ghi lại.
    Trả số lần thay thế (ước lượng qua chênh lệch text).
    """
    raw = file_path.read_text(encoding="utf-8")
    data = json.loads(raw)

    counter = {"n": 0}

    def _walk(node):
        if isinstance(node, dict):
            return {k: _walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [_walk(v) for v in node]
        if isinstance(node, str):
            value = node
            for old_base, new_base in replacements.items():
                if old_base not in value:
                    continue
                counter["n"] += value.count(old_base)
                value = value.replace(old_base, new_base)
            return value
        return node

    data = _walk(data)
    file_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return counter["n"]


def rewrite_draft_paths(
    draft_dir: Path,
    old_base: Path,
    new_base: Path,
) -> dict[str, int]:
    replacements = {
        str(old_base): str(new_base),
        old_base.as_posix(): new_base.as_posix(),
    }
    replacements = {
        old_path: new_path
        for old_path, new_path in replacements.items()
        if old_path and old_path != new_path
    }
    rewritten: dict[str, int] = {}
    for file_name in _PATH_JSON_FILES:
        for file_path in draft_dir.rglob(file_name):
            relative_path = file_path.relative_to(draft_dir).as_posix()
            rewritten[relative_path] = _rewrite_paths_in_json(file_path, replacements)
    return rewritten


class DraftInstaller:
    """Cài 1 draft (theo draft_id) từ output của capcut-mate vào CapCut."""

    def __init__(
        self,
        capcut_mate_draft_dir: str,
        capcut_projects_dir: Optional[str] = None,
        log: Optional[LogFn] = None,
    ):
        self.src_root = Path(capcut_mate_draft_dir)
        self.log = log or (lambda msg: None)
        if capcut_projects_dir:
            self.projects_dir: Optional[Path] = Path(capcut_projects_dir)
        else:
            self.projects_dir = detect_capcut_projects_dir()

    def install(
        self,
        draft_id: str,
        overwrite: bool = True,
        target_name: Optional[str] = None,
    ) -> Path:
        """
        Copy + ghi lại đường dẫn cho draft. Trả về thư mục draft đã cài trong CapCut.
        Ném lỗi nếu không tìm thấy source hoặc không xác định được Projects dir.
        """
        src = self.src_root / draft_id
        if not src.exists():
            raise FileNotFoundError(
                f"Không tìm thấy draft nguồn: {src}. "
                f"Kiểm tra CAPCUT_MATE_DRAFT_DIR có trỏ đúng output/draft của capcut-mate."
            )
        if self.projects_dir is None:
            raise RuntimeError(
                "Không tìm thấy thư mục Projects của CapCut. "
                "Cài CapCut hoặc set CAPCUT_PROJECTS_DIR trong .env."
            )

        dest_folder_name = (target_name or draft_id).strip()
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        dest = self.projects_dir / dest_folder_name

        preserved_draft_id: Optional[str] = None
        preserved_create_us: Optional[int] = None
        if dest.exists():
            if not overwrite:
                raise FileExistsError(f"Draft đã tồn tại: {dest}")
            old_meta_path = dest / "draft_meta_info.json"
            if old_meta_path.is_file():
                try:
                    old_meta = json.loads(old_meta_path.read_text(encoding="utf-8-sig"))
                    old_id = str(old_meta.get("draft_id") or "").strip()
                    if old_id and old_id not in _TEMPLATE_UUIDS:
                        preserved_draft_id = old_id
                    old_create = int(old_meta.get("tm_draft_create", 0) or 0)
                    if old_create and old_create != 1715858770000000:
                        preserved_create_us = old_create
                except Exception:
                    pass
            try:
                shutil.rmtree(dest, onerror=_force_remove_readonly)
            except OSError as exc:
                self.log(f"[INSTALL] Thư mục đang mở trong CapCut ({exc}), ghi đè trực tiếp các file.")

        self.log(f"[INSTALL] Copy {src} -> {dest}")
        shutil.copytree(src, dest, dirs_exist_ok=True)
        for copied_item in dest.rglob("*"):
            if copied_item.is_file():
                try:
                    os.chmod(copied_item, stat.S_IWRITE)
                except OSError:
                    pass

        # 1) Ghi lại đường dẫn tuyệt đối trong các file chứa material path
        rewritten = rewrite_draft_paths(dest, src, dest)
        for fname, count in rewritten.items():
            self.log(f"[INSTALL] Ghi lại {count} đường dẫn trong {fname}")

        enriched = _enrich_local_capcut_effect_paths(dest)
        if enriched:
            self.log(f"[INSTALL] Đã gắn {enriched} đường dẫn Cache/effect cục bộ cho CapCut PC.")

        # 2) Sửa draft_meta_info.json chuẩn CapCut PC 9.7+ (dùng dấu '/', UUID riêng, mốc giờ mới nhất)
        now_us = time.time_ns() // 1_000
        duration_us = 0
        dc_path = dest / "draft_content.json"
        if dc_path.is_file():
            try:
                duration_us = int(json.loads(dc_path.read_text(encoding="utf-8-sig")).get("duration", 0) or 0)
            except Exception:
                pass
        meta_path = dest / "draft_meta_info.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
            if preserved_draft_id:
                meta["draft_id"] = preserved_draft_id
            elif str(meta.get("draft_id") or "") in _TEMPLATE_UUIDS:
                meta["draft_id"] = str(uuid.uuid4()).upper()
            meta["draft_name"] = dest.name
            meta["draft_fold_path"] = dest.as_posix()
            meta["draft_root_path"] = dest.parent.as_posix()
            if preserved_create_us:
                meta["tm_draft_create"] = preserved_create_us
            elif not meta.get("tm_draft_create") or int(meta.get("tm_draft_create", 0)) == 1715858770000000:
                meta["tm_draft_create"] = now_us
            meta["tm_draft_modified"] = now_us
            meta["tm_duration"] = duration_us
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=4), encoding="utf-8")
            self.log("[INSTALL] Đã cập nhật draft_meta_info.json cho CapCut PC.")

            # Đồng bộ thời lượng & mốc sửa đổi trong root_meta_info.json nếu đã có mục này
            root_meta_path = dest.parent / "root_meta_info.json"
            if root_meta_path.is_file():
                try:
                    root_meta = json.loads(root_meta_path.read_text(encoding="utf-8-sig"))
                    changed_root = False
                    for entry in root_meta.get("all_draft_store") or []:
                        if isinstance(entry, dict) and (
                            entry.get("draft_fold_path") == dest.as_posix()
                            or entry.get("draft_name") == dest.name
                        ):
                            entry["draft_id"] = meta["draft_id"]
                            entry["tm_draft_modified"] = now_us
                            entry["tm_duration"] = duration_us
                            changed_root = True
                    if changed_root:
                        root_meta_path.write_text(
                            json.dumps(root_meta, ensure_ascii=False), encoding="utf-8"
                        )
                except Exception:
                    pass

        self.log(f"[INSTALL] Xong. Mở CapCut để thấy draft trong mục Dự án: {dest}")
        return dest
