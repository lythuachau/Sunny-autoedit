from typing import List, Dict, Any, Tuple, Optional
import asyncio

from src.utils.logger import logger
from copy import deepcopy
from src.pyJianYingDraft import ScriptFile, MaskType, Timerange
from src.pyJianYingDraft.video_segment import VideoSegment
from src.pyJianYingDraft.segment import VisualSegment
from src.utils.draft_cache import DRAFT_CACHE
from exceptions import CustomException, CustomError
from src.utils import helper
from src.utils.draft_lock_manager import DraftLockManager


def add_masks(
    draft_url: str,
    segment_ids: List[str],
    name: str = "Ngang",
    X: int = 0,
    Y: int = 0,
    width: int = 512,
    height: int = 512,
    feather: int = 0,
    rotation: int = 0,
    invert: bool = False,
    roundCorner: int = 0
) -> Tuple[str, int, List[str], List[str]]:
    """
    Apply CapCut International video masks to target segments in an existing draft.

    Supported CapCut mask names/aliases:
    - "Horizontal" / "Ngang" (6791652175668843016)
    - "Mirror" / "Phản chiếu" (6791699060140020232)
    - "Circle" / "Hình tròn" (6791700663249146381)
    - "Rectangle" / "Hình chữ nhật" (6791700809454195207)
    - "Heart" / "Tim" (7444423106988428600)
    - "Star" / "Ngôi sao" (7444421740526112055)
    """
    logger.info(f"add_masks started, draft_url: {draft_url}, segment_ids: {segment_ids}, mask_name: {name}")

    # 1. 提取草稿ID
    draft_id = helper.get_url_param(draft_url, "draft_id")
    if (not draft_id) or (draft_id not in DRAFT_CACHE):
        logger.error(f"Invalid draft_url or draft not found in cache: {draft_url}")
        raise CustomException(CustomError.INVALID_DRAFT_URL)

    # 2. 验证片段ID列表
    if not segment_ids or len(segment_ids) == 0:
        logger.error("No segment_ids provided")
        raise CustomException(CustomError.INVALID_MASK_INFO)

    logger.info(f"Processing {len(segment_ids)} segments for mask addition")

    # 3. 从缓存中获取草稿
    script: ScriptFile = DRAFT_CACHE[draft_id]

    # 4. 查找遮罩类型
    mask_type = find_mask_type_by_name(name)
    if mask_type is None:
        logger.error(f"Mask type not found for name: {name}")
        raise CustomException(CustomError.MASK_NOT_FOUND)

    # 5. 遍历片段ID，为每个片段添加遮罩
    masks_added = 0
    affected_segments: List[str] = []
    mask_ids: List[str] = []

    for i, segment_id in enumerate(segment_ids):
        try:
            logger.info(f"Processing segment {i+1}/{len(segment_ids)}, segment_id: {segment_id}")
            
            mask_id = add_mask_to_segment(
                script=script,
                segment_id=segment_id,
                mask_type=mask_type,
                center_x=X,
                center_y=Y,
                width=width,
                height=height,
                feather=feather,
                rotation=rotation,
                invert=invert,
                round_corner=roundCorner
            )
            
            masks_added += 1
            affected_segments.append(segment_id)
            mask_ids.append(mask_id)
            logger.info(f"Added mask to segment {i+1}/{len(segment_ids)}, mask_id: {mask_id}")
            
        except Exception as e:
            logger.error(f"Failed to add mask to segment {i+1}/{len(segment_ids)}, segment_id: {segment_id}, error: {str(e)}")
            raise

    # 6. 保存草稿
    script.save()
    logger.info(f"Draft saved successfully")

    logger.info(f"add_masks completed successfully - draft_id: {draft_id}, masks_added: {masks_added}")
    
    return draft_url, masks_added, affected_segments, mask_ids


async def add_masks_async(
    draft_url: str,
    segment_ids: List[str],
    name: str = "Ngang",
    X: int = 0,
    Y: int = 0,
    width: int = 512,
    height: int = 512,
    feather: int = 0,
    rotation: int = 0,
    invert: bool = False,
    roundCorner: int = 0,
    lock_timeout: float = 30.0
) -> Tuple[str, int, List[str], List[str]]:
    """
    向现有草稿中的指定片段添加遮罩效果的异步版本（带并发锁保护）
    
    功能：
    1. 使用 DraftLockManager 防止同一草稿的并发写操作
    2. 支持超时控制，避免无限等待
    3. 自动释放锁，即使发生异常
    
    Args:
        draft_url: 草稿 URL，格式：".../get_draft?draft_id=xxx"
        segment_ids: 要应用遮罩的片段 ID 数组
        name: 遮罩类型名称，默认值："线性"
        X: 遮罩中心 X 坐标（像素），默认值：0
        Y: 遮罩中心 Y 坐标（像素），默认值：0
        width: 遮罩宽度（像素），默认值：512
        height: 遮罩高度（像素），默认值：512
        feather: 羽化程度（0-100），默认值：0
        rotation: 旋转角度（度），默认值：0
        invert: 是否反转遮罩，默认值：false
        roundCorner: 圆角半径（0-100），默认值：0
        lock_timeout: 获取锁的超时时间（秒），默认 30 秒
    
    Returns:
        tuple: (draft_url, masks_added, affected_segments, mask_ids)
    
    Raises:
        CustomException: 遮罩添加失败或获取锁超时
        asyncio.TimeoutError: 等待锁超时时抛出
    
    Example:
        >>> result = await add_masks_async(
        ...     draft_url="http://.../draft_id=123",
        ...     segment_ids=["segment-uuid"],
        ...     name="线性"
        ... )
    """
    # 提取草稿 ID
    draft_id = helper.get_url_param(draft_url, "draft_id")
    if not draft_id:
        raise CustomException(CustomError.INVALID_DRAFT_URL)
    
    # 获取锁管理器
    lock_manager = DraftLockManager()
    
    # 尝试获取锁
    try:
        await lock_manager.acquire_lock(draft_id, timeout=lock_timeout)
        logger.info(f"Lock acquired for draft_id: {draft_id}")
    except asyncio.TimeoutError:
        logger.error(f"Timeout waiting for lock on draft_id: {draft_id}")
        raise CustomException(
            CustomError.DRAFT_LOCK_TIMEOUT,
            f"Failed to acquire lock for draft {draft_id} within {lock_timeout}s"
        )
    
    try:
        # 调用内部处理函数（不获取锁，由外层控制）
        return add_masks(
            draft_url=draft_url,
            segment_ids=segment_ids,
            name=name,
            X=X,
            Y=Y,
            width=width,
            height=height,
            feather=feather,
            rotation=rotation,
            invert=invert,
            roundCorner=roundCorner
        )
    finally:
        # 释放锁
        await lock_manager.release_lock(draft_id)
        logger.info(f"Lock released for draft_id: {draft_id}")


def add_mask_to_segment(
    script: ScriptFile,
    segment_id: str,
    mask_type: MaskType,
    center_x: int = 0,
    center_y: int = 0,
    width: int = 512,
    height: int = 512,
    feather: int = 0,
    rotation: int = 0,
    invert: bool = False,
    round_corner: int = 0
) -> str:
    """
    向指定片段添加遮罩
    
    Args:
        script: 草稿文件对象
        segment_id: 目标片段ID
        mask_type: 遮罩类型
        center_x: 遮罩中心X坐标（像素）
        center_y: 遮罩中心Y坐标（像素） 
        width: 遮罩宽度（像素）
        height: 遮罩高度（像素）
        feather: 羽化程度（0-100）
        rotation: 旋转角度（度）
        invert: 是否反转遮罩
        round_corner: 圆角半径（0-100）
    
    Returns:
        mask_id: 遮罩ID
    
    Raises:
        CustomException: 添加遮罩失败
    """
    try:
        # 1. 查找片段
        segment = find_segment_by_id(script, segment_id)
        if segment is None:
            logger.error(f"Segment not found: {segment_id}")
            raise CustomException(CustomError.SEGMENT_NOT_FOUND)
        
        # 2. 验证片段类型（只有VideoSegment支持遮罩）
        if not isinstance(segment, VideoSegment):
            logger.error(f"Segment {segment_id} is not a video segment, cannot add mask")
            raise CustomException(CustomError.INVALID_SEGMENT_TYPE)
        
        # 3. 检查片段是否已有遮罩
        if segment.mask is not None:
            logger.info(f"Segment {segment_id} already has a mask, returning existing mask id")
            # 如果片段已经有遮罩，直接返回现有的遮罩ID而不是抛出异常
            return segment.mask.global_id
        
        # 4. 计算遮罩尺寸参数
        material_width, material_height = segment.material_size
        size, rect_width = calculate_mask_size_params(
            mask_type=mask_type,
            width=width,
            height=height,
            material_width=material_width,
            material_height=material_height
        )
        
        logger.info(f"Adding mask to segment {segment_id}: type={mask_type.value.name}, center=({center_x}, {center_y}), size={size}")
        logger.info(f"Mask details - width: {width}, height: {height}, feather: {feather}, rotation: {rotation}, invert: {invert}, round_corner: {round_corner}")

        # 5. 添加遮罩到片段
        if mask_type.value.resource_type == "rectangle":
            # 矩形遮罩可以使用所有参数
            segment.add_mask(
                mask_type=mask_type,
                center_x=float(center_x),
                center_y=float(center_y), 
                size=size,
                rotation=float(rotation),
                feather=float(feather),
                invert=invert,
                rect_width=rect_width,
                round_corner=float(round_corner)
            )
        else:
            # 非矩形遮罩不能使用 rect_width 和 round_corner 参数
            segment.add_mask(
                mask_type=mask_type,
                center_x=float(center_x),
                center_y=float(center_y), 
                size=size,
                rotation=float(rotation),
                feather=float(feather),
                invert=invert
            )

        # ⭐⭐⭐ 关键修复：手动将蒙版添加到 script.materials.masks ⭐⭐⭐
        if segment.mask is not None:
            # 检查是否已存在（避免重复添加）
            mask_exists = False
            for existing_mask in script.materials.masks:
                if existing_mask.get("id") == segment.mask.global_id:
                    mask_exists = True
                    break
            
            if not mask_exists:
                script.materials.masks.append(segment.mask.export_json())
                logger.info(f"Registered mask to materials.masks, mask_id: {segment.mask.global_id}")

        mask_id = segment.mask.global_id if segment.mask is not None else ""
        if not mask_id:
            logger.error(f"Failed to create mask for segment {segment_id}")
            raise CustomException(CustomError.MASK_ADD_FAILED)
        
        logger.info(f"Successfully added mask to segment {segment_id}, mask_id: {mask_id}")
        
        return mask_id
        
    except CustomException:
        logger.error(f"Add mask to segment failed, segment_id: {segment_id}")
        raise
    except Exception as e:
        logger.error(f"Add mask to segment failed, error: {str(e)}")
        raise CustomException(CustomError.MASK_ADD_FAILED)


class _ImportedVideoSegmentAdapter(VideoSegment):
    """Adapts an ImportedSegment / ImportedMediaSegment loaded from disk into a VideoSegment."""

    def __init__(self, raw_data: Dict[str, Any], material_size: Tuple[int, int]):
        self.raw_data = deepcopy(raw_data)
        self.segment_id = str(raw_data.get("id", ""))
        self.material_id = str(raw_data.get("material_id", ""))
        tgt = raw_data.get("target_timerange") or {"start": 0, "duration": 0}
        src = raw_data.get("source_timerange") or tgt
        self.target_timerange = Timerange(int(tgt.get("start", 0)), int(tgt.get("duration", 0)))
        self.source_timerange = Timerange(int(src.get("start", 0)), int(src.get("duration", 0)))
        self.speed = None
        self.volume = float(raw_data.get("volume", 1.0))
        self.change_pitch = not bool(raw_data.get("is_tone_modify", False))
        self.extra_material_refs = list(raw_data.get("extra_material_refs", []))
        self.common_keyframes = []
        self.render_index = int(raw_data.get("render_index", 0))
        self.clip_settings = None
        self.uniform_scale = True
        self.animations_instance = None
        self.material_size = material_size
        self.material_instance = type(
            "_ImportedVideoMaterialRef",
            (),
            {"material_id": self.material_id, "width": material_size[0], "height": material_size[1]},
        )()
        self.effects = []
        self.filters = []
        self.mix_modes = []
        self.transition = None
        self.mask = None
        self.background_filling = None
        self.fade = None
        self.figures = []

    def export_json(self) -> Dict[str, Any]:
        ret = deepcopy(self.raw_data)
        ret["id"] = self.segment_id
        ret["material_id"] = self.material_id
        ret["target_timerange"] = self.target_timerange.export_json()
        if self.source_timerange is not None:
            ret["source_timerange"] = self.source_timerange.export_json()
        ret["extra_material_refs"] = list(self.extra_material_refs)
        existing_kfs = list(ret.get("common_keyframes") or [])
        new_kfs = [kf.export_json() for kf in self.common_keyframes]
        if new_kfs:
            new_props = {kf.get("property_type") for kf in new_kfs}
            existing_kfs = [kf for kf in existing_kfs if kf.get("property_type") not in new_props]
            ret["common_keyframes"] = existing_kfs + new_kfs
        return ret


def find_segment_by_id(script: ScriptFile, segment_id: str) -> Optional[VisualSegment]:
    """
    通过segment_id在草稿中查找对应的片段
    
    Args:
        script: 草稿文件对象
        segment_id: 片段ID
    
    Returns:
        找到的片段对象，如果未找到则返回None
    """
    logger.info(f"Searching for segment with id: {segment_id}")
    
    # 遍历所有轨道
    for track_name, track in script.tracks.items():
        logger.info(f"Searching in track: {track_name}, segments count: {len(track.segments)}")
        
        # 遍历轨道中的所有片段
        for segment in track.segments:
            if segment.segment_id == segment_id:
                logger.info(f"Found segment {segment_id} in track {track_name}")
                return segment

    # 同时遍历从磁盘导入的轨道 (imported_tracks)
    for track in getattr(script, "imported_tracks", []):
        segments = getattr(track, "segments", None)
        if not isinstance(segments, list):
            continue
        for idx, segment in enumerate(segments):
            if isinstance(segment, VisualSegment) and segment.segment_id == segment_id:
                return segment
            raw = getattr(segment, "raw_data", None)
            if isinstance(raw, dict) and str(raw.get("id", "")) == segment_id:
                mat_id = str(raw.get("material_id", ""))
                mat_size = (getattr(script, "width", 1080) or 1080, getattr(script, "height", 1920) or 1920)
                for vmat in (getattr(script, "imported_materials", {}) or {}).get("videos", []):
                    if isinstance(vmat, dict) and str(vmat.get("id", "")) == mat_id:
                        w = int(vmat.get("width") or mat_size[0])
                        h = int(vmat.get("height") or mat_size[1])
                        mat_size = (w, h)
                        break
                adapted = _ImportedVideoSegmentAdapter(raw, mat_size)
                segments[idx] = adapted
                logger.info(f"Found and adapted imported segment {segment_id} in imported track {getattr(track, 'name', '')}")
                return adapted
    
    logger.warning(f"Segment {segment_id} not found in any track")
    return None


def calculate_mask_size_params(
    mask_type: MaskType,
    width: int,
    height: int,
    material_width: int,
    material_height: int
) -> Tuple[float, Optional[float]]:
    """
    计算遮罩的尺寸参数
    
    Args:
        mask_type: 遮罩类型
        width: 遮罩宽度（像素）
        height: 遮罩高度（像素）
        material_width: 素材宽度（像素）
        material_height: 素材高度（像素）
    
    Returns:
        Tuple[float, Optional[float]]: 
        - size: 遮罩的主要尺寸比例
        - rect_width: 矩形遮罩的宽度比例（仅矩形遮罩有效）
    """
    # 计算高度比例作为主要尺寸
    size = height / material_height
    
    # 仅矩形遮罩需要计算宽度比例
    if mask_type.value.resource_type == "rectangle":
        rect_width = width / material_width
        return size, rect_width
    
    # 其他遮罩类型不需要设置 rect_width
    return size, None


def find_mask_type_by_name(mask_name: str) -> Optional[MaskType]:
    """Resolve CapCut International MaskType by English/Vietnamese name, alias, or resource_id."""
    logger.info(f"Searching for mask type with name: {mask_name}")
    try:
        found = MaskType.from_name(mask_name)
        logger.info(f"Found mask type: {found.value.name} ({found.value.resource_id})")
        return found
    except ValueError:
        logger.warning(f"Mask type not found for name: {mask_name}")
        return None