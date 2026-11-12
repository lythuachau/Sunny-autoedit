from copy import deepcopy
from dataclasses import dataclass, replace
from typing import List, Dict, Any, Tuple, Optional
import asyncio

from src.utils.logger import logger
from src.pyJianYingDraft import ScriptFile
from src.pyJianYingDraft.metadata.beauty_meta import (
    ALL_FACES,
    BEAUTY_CATALOG,
    BEAUTY_GROUPS,
    BEAUTY_KEY_ALIASES,
    GROUP_BODY,
    GROUP_MAKEUP,
    GROUP_SHAPE,
    GROUP_SKIN,
    BeautyMeta,
    build_figure_algorithm_path,
    find_beauty_type,
    find_skin_tone,
    normalize_beauty_key,
)
from src.pyJianYingDraft.video_segment import VideoSegment, FigureEffect
from src.utils.draft_cache import DRAFT_CACHE
from exceptions import CustomException, CustomError
from src.utils import helper
from src.utils.draft_lock_manager import DraftLockManager
from src.service.add_masks import find_segment_by_id

# 非滑杆字段（预设选择 / 预设参数），由 _extra_ops 单独处理
_EXTRA_FIELDS: Dict[str, Tuple[str, ...]] = {
    GROUP_SKIN: ("skin_tone", "temperature", "intensity"),
    GROUP_MAKEUP: ("look", "intensity", "face_id"),
}


@dataclass(frozen=True)
class _BeautyOp:
    """一条已解析完成、可直接写入或移除草稿的美化操作。"""

    meta: BeautyMeta
    intensity: float = 0.0
    """剪映滑杆原值 0~100。"""
    cold_warm: float = 0.0
    """肤色冷暖原值 0~99，仅肤色使用。"""
    remove: bool = False
    """当显式传入 0 时为 True，若片段已有该美化素材则将其移除。"""


def add_beauty(
    draft_url: str,
    segment_ids: List[str],
    *,
    skin: Optional[Dict[str, Any]] = None,
    shape: Optional[Dict[str, Any]] = None,
    makeup: Optional[Dict[str, Any]] = None,
    body: Optional[Dict[str, Any]] = None,
) -> Tuple[str, List[str], List[str]]:
    """向指定视频片段添加、更新或关闭（0）美颜 / 美型 / 美妆 / 美体。

    - 每个非 0 滑杆写入 materials.effects（type=figure），并挂到片段 extra_material_refs；
    - 同一片段已有同素材时只原地更新强度（保留素材 id）；任意非 0 滑杆都会补一条 makeup-root。
    - 显式传入 0 时：若片段上已有该素材则将其移除（若全部素材移除则一并移除 makeup-root）；
      若片段上原本无该素材则跳过不写入。
    - 批量处理具备原子性：先校验全部参数与全部目标片段，若中途异常则回滚缓存状态。

    Returns:
        draft_url, affected_segments, figure_ids
    """
    ops, remove_ops = _collect_ops(skin=skin, shape=shape, makeup=makeup, body=body)
    logger.info(
        f"add_beauty started, draft_url: {draft_url}, "
        f"segment_ids: {segment_ids}, active_ops: {len(ops)}, remove_ops: {len(remove_ops)}"
    )

    draft_id = helper.get_url_param(draft_url, "draft_id")
    if (not draft_id) or (draft_id not in DRAFT_CACHE):
        logger.error(f"Invalid draft_url or draft not found in cache: {draft_url}")
        raise CustomException(CustomError.INVALID_DRAFT_URL)

    if not segment_ids:
        logger.error("No segment_ids provided")
        raise CustomException(CustomError.INVALID_BEAUTY_INFO)

    script: ScriptFile = DRAFT_CACHE[draft_id]

    # Pre-validate all target segments BEFORE mutating any segment (prevents partial cache corruption)
    target_segments: List[Tuple[str, VideoSegment]] = []
    for segment_id in segment_ids:
        segment = find_segment_by_id(script, segment_id)
        if segment is None:
            if not ops:
                raise CustomException(CustomError.INVALID_BEAUTY_INFO, "no effective beauty parameters provided")
            logger.error(f"Segment not found: {segment_id}")
            raise CustomException(CustomError.SEGMENT_NOT_FOUND)
        if not isinstance(segment, VideoSegment):
            logger.error(f"Segment {segment_id} is not a video segment, cannot add beauty")
            raise CustomException(CustomError.INVALID_SEGMENT_TYPE)
        target_segments.append((segment_id, segment))

    # Check if there is any effective add/update OR any existing figure on target segments that will be removed by remove_ops
    has_effective_removal = False
    if remove_ops:
        remove_rids = {rop.meta.resource_id for rop in remove_ops}
        for _, seg in target_segments:
            if any(f.meta.resource_id in remove_rids for f in seg.figures):
                has_effective_removal = True
                break

    if not ops and not has_effective_removal:
        logger.error("No effective beauty params provided")
        raise CustomException(CustomError.INVALID_BEAUTY_INFO, "no effective beauty parameters provided")

    # Take atomic snapshot of script.materials.figures and each segment's figures/refs for rollback on batch failure
    snapshot_script_figures = list(script.materials.figures)
    snapshot_placeholder = script.materials.figure_placeholder_id
    snapshot_segments = [
        (seg, deepcopy(seg.figures), list(seg.extra_material_refs))
        for _, seg in target_segments
    ]

    affected_segments: List[str] = []
    figure_ids: List[str] = []

    try:
        for i, (segment_id, _) in enumerate(target_segments):
            logger.info(f"Processing segment {i + 1}/{len(target_segments)}, segment_id: {segment_id}")
            ids = add_beauty_to_segment(script, segment_id, ops, remove_ops=remove_ops)
            affected_segments.append(segment_id)
            figure_ids.extend(ids)
        script.save()
    except CustomException:
        # Rollback in-memory cache state on batch failure
        script.materials.figures = snapshot_script_figures
        script.materials.figure_placeholder_id = snapshot_placeholder
        for seg, orig_figs, orig_refs in snapshot_segments:
            seg.figures = orig_figs
            seg.extra_material_refs = orig_refs
        raise
    except Exception as e:
        script.materials.figures = snapshot_script_figures
        script.materials.figure_placeholder_id = snapshot_placeholder
        for seg, orig_figs, orig_refs in snapshot_segments:
            seg.figures = orig_figs
            seg.extra_material_refs = orig_refs
        logger.error(f"Failed to add beauty in batch, error: {str(e)}")
        raise CustomException(CustomError.BEAUTY_ADD_FAILED)

    logger.info(
        f"add_beauty completed, draft_id: {draft_id}, "
        f"segments: {len(affected_segments)}, figures: {len(figure_ids)}"
    )
    return draft_url, affected_segments, figure_ids


async def add_beauty_async(
    draft_url: str,
    segment_ids: List[str],
    *,
    skin: Optional[Dict[str, Any]] = None,
    shape: Optional[Dict[str, Any]] = None,
    makeup: Optional[Dict[str, Any]] = None,
    body: Optional[Dict[str, Any]] = None,
    lock_timeout: float = 30.0,
) -> Tuple[str, List[str], List[str]]:
    """add_beauty 的异步版本，带草稿写锁。"""
    draft_id = helper.get_url_param(draft_url, "draft_id")
    if not draft_id:
        raise CustomException(CustomError.INVALID_DRAFT_URL)

    lock_manager = DraftLockManager()
    try:
        await lock_manager.acquire_lock(draft_id, timeout=lock_timeout)
        logger.info(f"Lock acquired for draft_id: {draft_id}")
    except asyncio.TimeoutError:
        logger.error(f"Timeout waiting for lock on draft_id: {draft_id}")
        raise CustomException(
            CustomError.DRAFT_LOCK_TIMEOUT,
            f"Failed to acquire lock for draft {draft_id} within {lock_timeout}s",
        )

    try:
        return add_beauty(
            draft_url=draft_url,
            segment_ids=segment_ids,
            skin=skin,
            shape=shape,
            makeup=makeup,
            body=body,
        )
    finally:
        await lock_manager.release_lock(draft_id)
        logger.info(f"Lock released for draft_id: {draft_id}")


def _read_value(data: Dict[str, Any], name: str, *, default: float = 0.0, maximum: float = 100.0) -> float:
    """读取一个滑杆数值并校验范围；缺省时返回 default。"""
    value = data.get(name, default)
    if value is None:
        return default
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise CustomException(CustomError.INVALID_BEAUTY_INFO, f"{name}: {data.get(name)!r}")
    if not 0.0 <= value <= maximum:
        raise CustomException(CustomError.INVALID_BEAUTY_INFO, f"{name}: {value}")
    return value


def _read_face_id(data: Dict[str, Any]) -> str:
    """读取妆容作用的人脸：默认全部人脸（-1），也接受 0、1、2… 这样的人脸序号。"""
    value = str(data.get("face_id", ALL_FACES) or ALL_FACES).strip()
    if value != ALL_FACES and not value.isdigit():
        raise CustomException(
            CustomError.INVALID_BEAUTY_INFO,
            f"face_id: {data.get('face_id')!r}, expected {ALL_FACES} (all faces) or a non-negative face index",
        )
    return value


def _reject_unknown_keys(group: str, data: Dict[str, Any]) -> None:
    """Reject unknown beauty slider keys outside BEAUTY_CATALOG, BEAUTY_KEY_ALIASES, and _EXTRA_FIELDS."""
    known = (
        set(BEAUTY_CATALOG[group])
        | set(BEAUTY_KEY_ALIASES.get(group, ()))
        | set(_EXTRA_FIELDS.get(group, ()))
    )
    unknown = [key for key in data if key not in known]
    if unknown:
        raise CustomException(CustomError.BEAUTY_NOT_FOUND, f"unknown beauty parameters: {', '.join(unknown)}")


def _normalize_group_aliases(group: str, raw_data: Dict[str, Any]) -> Dict[str, Any]:
    """Fold CapCut aliases (e.g. blemish -> acne_removal, wrinkle -> wrinkle_removal) cleanly."""
    aliases = BEAUTY_KEY_ALIASES.get(group)
    if not aliases or not raw_data:
        return dict(raw_data)
    out: Dict[str, Any] = {}
    for k, v in raw_data.items():
        canon = aliases.get(k, k)
        if canon not in out or (v not in (None, 0, 0.0)):
            out[canon] = v
    return out


def _collect_ops(
    *,
    skin: Optional[Dict[str, Any]] = None,
    shape: Optional[Dict[str, Any]] = None,
    makeup: Optional[Dict[str, Any]] = None,
    body: Optional[Dict[str, Any]] = None,
) -> Tuple[List[_BeautyOp], List[_BeautyOp]]:
    """Convert CapCut International beauty request into active ops and explicit-zero removal ops."""
    groups = {
        GROUP_SKIN: dict(skin or {}),
        GROUP_SHAPE: dict(shape or {}),
        GROUP_MAKEUP: dict(makeup or {}),
        GROUP_BODY: dict(body or {}),
    }
    ops: List[_BeautyOp] = []
    remove_ops: List[_BeautyOp] = []
    for group in BEAUTY_GROUPS:
        raw_group = groups[group]
        if not raw_group:
            continue
        _reject_unknown_keys(group, raw_group)
        data = _normalize_group_aliases(group, raw_group)

        for meta in BEAUTY_CATALOG[group].values():
            if meta.name not in data or data[meta.name] is None:
                continue
            value = _read_value(data, meta.name)
            if not value:
                if meta.supported and meta.resource_id:
                    remove_ops.append(_BeautyOp(meta, intensity=0.0, remove=True))
                continue
            if not meta.supported:
                raise CustomException(
                    CustomError.BEAUTY_NOT_FOUND,
                    f"{meta.name} is not supported yet (no matching material in the draft), pass 0",
                )
            ops.append(_BeautyOp(meta, intensity=value))

        extra_active, extra_remove = _extra_ops(group, data)
        ops.extend(extra_active)
        remove_ops.extend(extra_remove)
    return ops, remove_ops


def _extra_ops(group: str, data: Dict[str, Any]) -> Tuple[List[_BeautyOp], List[_BeautyOp]]:
    """处理肤色 / 美妆套装这类预设选择字段。预设值沿用剪映预设名，为中文。"""
    if group == GROUP_SKIN:
        preset = str(data.get("skin_tone") or "").strip()
        if not preset:
            return [], []
        meta = find_skin_tone(preset)
        if meta is None:
            raise CustomException(
                CustomError.BEAUTY_NOT_FOUND,
                f"unsupported skin_tone preset: {preset}, expected Màu da / Cool / Warm",
            )
        intensity_val = _read_value(data, "intensity", default=60.0)
        if intensity_val == 0.0:
            return [], [_BeautyOp(meta, intensity=0.0, remove=True)]
        return [_BeautyOp(
            meta,
            intensity=intensity_val,
            cold_warm=_read_value(data, "temperature", default=0.0, maximum=meta.cold_warm_divisor),
        )], []

    if group == GROUP_MAKEUP:
        resolved_face_id = _read_face_id(data) if "face_id" in data else ALL_FACES
        preset = str(data.get("look") or "").strip()
        if not preset:
            return [], []
        meta = find_beauty_type(GROUP_MAKEUP, preset)
        if meta is None:
            raise CustomException(
                CustomError.BEAUTY_NOT_FOUND,
                f"unknown makeup look: {preset}, see MAKEUP_LOOK_MAP for supported CapCut looks",
            )
        intensity_val = _read_value(data, "intensity", default=80.0)
        if intensity_val == 0.0:
            return [], [_BeautyOp(replace(meta, face_id=resolved_face_id), intensity=0.0, remove=True)]
        return [_BeautyOp(
            replace(meta, face_id=resolved_face_id),
            intensity=intensity_val,
        )], []

    return [], []


_CATEGORY_CHECK_FLAG_MASKS: Dict[str, int] = {
    "skin_management": 0x01000010,
    "face_shape": 0x00404000,
    "facial_features": 0x00804000,
    "makeup": 0x00008000,
    "auto-beauty3": 0x00000400,
}


def _sync_video_material_beauty_flags(
    script: ScriptFile,
    segment: VideoSegment,
    video_material_id: str,
) -> None:
    """Sync CapCut PC unified beauty mode & check_flag bits on the video material for `[x] Làn da` / beauty checkboxes."""
    active_non_root = [
        f for f in getattr(segment, "figures", [])
        if getattr(getattr(f, "meta", None), "element_type", "figure") != "makeup_root"
    ]
    has_active = len(active_non_root) > 0
    active_mask = 0x03C00010 if has_active else 0
    for f in active_non_root:
        cat_id = str(getattr(getattr(f, "meta", None), "category_id", "") or "")
        active_mask |= _CATEGORY_CHECK_FLAG_MASKS.get(cat_id, 0)

    mat_inst = getattr(segment, "material_instance", None)
    if mat_inst is not None:
        try:
            mat_inst.is_unified_beauty_mode = has_active
            mat_inst.is_set_beauty_mode = has_active
            cur_cf = int(getattr(mat_inst, "check_flag", 62978047) or 62978047)
            mat_inst.check_flag = (cur_cf | active_mask) if has_active else cur_cf
        except Exception:
            pass

    for vmat in getattr(getattr(script, "materials", None), "videos", []) or []:
        if getattr(vmat, "material_id", None) == video_material_id:
            vmat.is_unified_beauty_mode = has_active
            vmat.is_set_beauty_mode = has_active
            cur_cf = int(getattr(vmat, "check_flag", 62978047) or 62978047)
            vmat.check_flag = (cur_cf | active_mask) if has_active else cur_cf

    for vdict in (getattr(script, "imported_materials", {}) or {}).get("videos", []):
        if isinstance(vdict, dict) and vdict.get("id") == video_material_id:
            vdict["is_unified_beauty_mode"] = has_active
            vdict["is_set_beauty_mode"] = has_active
            cur_cf = int(vdict.get("check_flag", 62978047) or 62978047)
            vdict["check_flag"] = (cur_cf | active_mask) if has_active else cur_cf


def add_beauty_to_segment(
    script: ScriptFile,
    segment_id: str,
    ops: List[_BeautyOp],
    *,
    remove_ops: Optional[List[_BeautyOp]] = None,
) -> List[str]:
    """向一个视频片段写入或移除美化素材，并同步更新 materials.effects。"""
    segment = find_segment_by_id(script, segment_id)
    if segment is None:
        logger.error(f"Segment not found: {segment_id}")
        raise CustomException(CustomError.SEGMENT_NOT_FOUND)

    if not isinstance(segment, VideoSegment):
        logger.error(f"Segment {segment_id} is not a video segment, cannot add beauty")
        raise CustomException(CustomError.INVALID_SEGMENT_TYPE)

    # First apply explicit 0 removals if the segment currently has those figures
    for rop in (remove_ops or []):
        removed_fig = segment.remove_beauty(rop.meta)
        if removed_fig is not None:
            _unregister_figure(script, removed_fig)
            logger.info(f"Removed beauty {rop.meta.name} (set to 0) from segment {segment_id}")

    video_material_id = (
        segment.material_instance.material_id
        if getattr(segment, "material_instance", None) is not None
        else str(getattr(segment, "material_id", ""))
    )

    figure_ids: List[str] = []
    if ops:
        algorithm_path = build_figure_algorithm_path(
            script.materials.ensure_figure_placeholder(),
            video_material_id,
        )

        for op in ops:
            figure = segment.add_beauty(
                op.meta,
                op.intensity,
                cold_warm=op.cold_warm,
                algorithm_artifact_path=algorithm_path,
            )
            _register_figure(script, figure)
            figure_ids.append(figure.global_id)
            logger.info(
                f"Applied beauty {op.meta.name}={op.intensity} to segment {segment_id}, "
                f"figure_id: {figure.global_id}"
            )

        root = segment.ensure_makeup_root(algorithm_path)
        _register_figure(script, root)
        figure_ids.append(root.global_id)
    else:
        removed_root = segment.remove_makeup_root_if_empty()
        if removed_root is not None:
            _unregister_figure(script, removed_root)

    _sync_video_material_beauty_flags(script, segment, video_material_id)
    return figure_ids


def _register_figure(script: ScriptFile, figure: FigureEffect) -> None:
    """片段已在轨道上时，补登记美颜素材。避免与 add_segment 重复追加。"""
    if figure not in script.materials:
        script.materials.figures.append(figure)


def _unregister_figure(script: ScriptFile, figure: FigureEffect) -> None:
    """从草稿素材表中移除已关闭的美颜素材。"""
    script.materials.figures = [
        f for f in script.materials.figures if f.global_id != figure.global_id
    ]
