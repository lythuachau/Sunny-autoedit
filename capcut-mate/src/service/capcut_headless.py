"""
Service layer for CapCut International Headless Export & API Operations.
"""

import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4
from typing import Dict, Any, Optional, List

import config
from src.utils import helper
from src.pyJianYingDraft.capcut_api_client import CapCutApiClient, generate_capcut_sign
from src.pyJianYingDraft.headless_renderer import FFmpegDirectDraftRenderer


_api_client = CapCutApiClient()
_headless_renderer = FFmpegDirectDraftRenderer()


def headless_export_draft(
    draft_url: str,
    output_path: Optional[str] = None,
    resolution: Optional[str] = "1080P",
    framerate: Optional[str] = "30fps",
    allow_approximate_effects: bool = False,
) -> Dict[str, Any]:
    """Render a draft directly to MP4 without opening the CapCut GUI."""
    draft_id = helper.get_url_param(draft_url, "draft_id") or draft_url.strip()
    draft_dir = os.path.join(config.DRAFT_DIR, draft_id)
    if not os.path.isdir(draft_dir) and os.path.exists(draft_url):
        draft_dir = draft_url

    if not output_path:
        out_dir = os.path.join(config.PROJECT_ROOT, "output", "video")
        os.makedirs(out_dir, exist_ok=True)
        output_path = os.path.join(out_dir, f"{draft_id}.mp4")

    res = _headless_renderer.render_draft(
        draft_dir_or_file=draft_dir,
        output_mp4_path=output_path,
        resolution=resolution,
        framerate=framerate,
        allow_approximate_effects=allow_approximate_effects,
    )
    res["draft_id"] = draft_id
    return res


def sign_capcut_url(
    url: str,
    pf: str = "7",
    appvr: str = config.CAPCUT_APP_VERSION,
    device_time: Optional[str] = None,
    tdid: str = config.CAPCUT_DEFAULT_DID,
) -> Dict[str, str]:
    return generate_capcut_sign(url=url, pf=pf, appvr=appvr, device_time=device_time, tdid=tdid)


def search_capcut_effects(
    query: str = "",
    panel: str = "effects2",
    effect_type: Optional[int] = None,
    count: int = 20,
    offset: int = 0,
) -> Dict[str, Any]:
    return _api_client.search_effects(
        query=query,
        panel=panel,
        effect_type=effect_type,
        count=count,
        offset=offset,
    )


def download_capcut_effect(
    resource_id: str,
    effect_type: int = 7,
    panel: str = "effects2",
) -> Dict[str, Any]:
    details = _api_client.download_effect_package(
        resource_id=resource_id,
        effect_type=effect_type,
        panel=panel,
    )
    return {
        "status": details.get("status", "completed"),
        "resource_id": str(resource_id),
        "local_path": details.get("local_path", ""),
        "details": details,
    }


def generate_capcut_asr(
    audio_path: str,
    language: str = "vi-VN",
    fallback_text: Optional[List[str]] = None,
) -> Dict[str, Any]:
    return _api_client.submit_asr_subtitles(
        audio_path=audio_path,
        language=language,
        fallback_text=fallback_text,
    )


def generate_capcut_tts(
    text: str,
    speaker_id: str = "7657806066100571399",
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    return _api_client.text_to_speech(
        text=text,
        speaker_id=speaker_id,
        output_path=output_path,
    )


def get_capcut_re_summary() -> Dict[str, Any]:
    return _api_client.get_re_summary()


def _resolve_and_sync_draft_dir(draft_url: str) -> tuple[str, str, Dict[str, Any], str]:
    """
    Read the current draft from disk and retain its version hash for conflict detection.
    """
    from exceptions import CustomException, CustomError

    draft_id = helper.get_url_param(draft_url, "draft_id") or draft_url.strip()
    draft_dir = os.path.join(config.DRAFT_DIR, draft_id)
    if not os.path.isdir(draft_dir) and os.path.exists(draft_url):
        if os.path.isfile(draft_url):
            draft_dir = os.path.dirname(os.path.abspath(draft_url))
        else:
            draft_dir = os.path.abspath(draft_url)
        draft_id = os.path.basename(draft_dir)

    content_path = os.path.join(draft_dir, "draft_content.json")
    info_path = os.path.join(draft_dir, "draft_info.json")
    target_path = content_path if os.path.isfile(content_path) else info_path
    if not os.path.isfile(target_path):
        raise CustomException(CustomError.INVALID_DRAFT_URL, f"Draft not found: {draft_url}")

    if os.path.isfile(os.path.join(draft_dir, "Timelines", "project.json")):
        raise ValueError("Native timeline containers must use the synchronized Jewelry draft adapter")
    original = Path(target_path).read_bytes()
    draft_json = json.loads(original.decode("utf-8-sig"))
    return draft_id, draft_dir, draft_json, hashlib.sha256(original).hexdigest()


def _persist_and_reload_draft_json(draft_id: str, draft_dir: str, draft_json: Dict[str, Any], baseline_hash: str) -> None:
    """
    Write updated draft_json to draft_content.json & draft_info.json and refresh DRAFT_CACHE.
    """
    from src.utils.draft_cache import DRAFT_CACHE
    from src.pyJianYingDraft import ScriptFile

    payload = json.dumps(draft_json, ensure_ascii=False, indent=4).encode("utf-8")
    content_path = Path(draft_dir) / "draft_content.json"
    info_path = Path(draft_dir) / "draft_info.json"
    baseline_path = content_path if content_path.is_file() else info_path
    if hashlib.sha256(baseline_path.read_bytes()).hexdigest() != baseline_hash:
        raise ValueError("Draft changed outside this request; reload before applying changes")
    targets = [content_path, info_path]
    originals = {path: path.read_bytes() if path.is_file() else None for path in targets}
    staged = {}
    committed = []
    try:
        for path in targets:
            temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
            temporary.write_bytes(payload)
            staged[path] = temporary
        if hashlib.sha256(baseline_path.read_bytes()).hexdigest() != baseline_hash:
            raise ValueError("Draft changed while preparing this request")
        for path, temporary in staged.items():
            temporary.replace(path)
            committed.append(path)
    except OSError:
        for path in committed:
            if path.read_bytes() == payload:
                original = originals[path]
                if original is None:
                    path.unlink()
                else:
                    recovery = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
                    recovery.write_bytes(original)
                    recovery.replace(path)
        raise
    finally:
        for temporary in staged.values():
            temporary.unlink(missing_ok=True)

    try:
        reloaded = ScriptFile.load_template(str(content_path))
        DRAFT_CACHE[draft_id] = reloaded
        if hasattr(DRAFT_CACHE, "bump_revision"):
            DRAFT_CACHE.bump_revision(draft_id)
    except Exception:
        DRAFT_CACHE.pop(draft_id, None)


def lyra_execute_command(
    command_line: Optional[str] = None,
    args: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Execute a command via native CapCut lyra_cli_client.dll."""
    from src.pyJianYingDraft.lyra_native_client import get_lyra_native_client

    client = get_lyra_native_client()
    if args:
        return client.execute_args(args).to_dict()
    if command_line:
        return client.execute_command_line(command_line).to_dict()
    return client.version()


def adjust_draft_color(
    draft_url: str,
    segment_id: Optional[str] = None,
    basic: Optional[Dict[str, Optional[float]]] = None,
    hsl: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Apply basic color adjustments and 8-channel HSL to a draft segment and read back."""
    from src.pyJianYingDraft.color_adjustment import apply_color_adjustment

    draft_id, draft_dir, draft_json, baseline_hash = _resolve_and_sync_draft_dir(draft_url)
    res = apply_color_adjustment(
        draft_data=draft_json,
        segment_ids=[segment_id] if segment_id else None,
        basic=basic,
        hsl=hsl,
    )
    _persist_and_reload_draft_json(draft_id, draft_dir, draft_json, baseline_hash)
    return {
        "draft_url": draft_url,
        "updated_segments": res.get("affected_segments", []),
        "readback": res.get("segments", []),
    }


def apply_draft_voice_filter(
    draft_url: str,
    segment_id: str,
    preset_or_resource_id: Optional[str] = None,
    intensity: float = 1.0,
    pitch: Optional[float] = None,
    timbre: Optional[float] = None,
) -> Dict[str, Any]:
    """Apply, update, or disable a voice filter on an audio or compound segment."""
    from src.pyJianYingDraft.voice_compound import apply_or_update_voice_filter

    draft_id, draft_dir, draft_json, baseline_hash = _resolve_and_sync_draft_dir(draft_url)
    enabled = bool(intensity > 0.0 and preset_or_resource_id is not None)
    res = apply_or_update_voice_filter(
        draft_data=draft_json,
        filter_name_or_id=preset_or_resource_id,
        strength=intensity,
        segment_id=segment_id,
        enabled=enabled,
        pitch=pitch,
        timbre=timbre,
    )
    _persist_and_reload_draft_json(draft_id, draft_dir, draft_json, baseline_hash)
    return {
        "draft_url": draft_url,
        "result": res,
    }


def compound_draft_audio(
    draft_url: str,
    action: str = "create",
    segment_ids: Optional[List[str]] = None,
    compound_segment_id: Optional[str] = None,
    compound_name: str = "Compound Voice Over",
    render_combination_audio: bool = True,
) -> Dict[str, Any]:
    """Create or break apart an audio compound clip preserving voice-over timing without pulling B-roll/BGM."""
    from src.pyJianYingDraft.voice_compound import (
        create_audio_compound_clip,
        break_apart_audio_compound_clip,
    )

    draft_id, draft_dir, draft_json, baseline_hash = _resolve_and_sync_draft_dir(draft_url)
    if action == "break_apart":
        res = break_apart_audio_compound_clip(
            draft_data=draft_json,
            compound_segment_id=compound_segment_id,
        )
    else:
        res = create_audio_compound_clip(
            draft_data=draft_json,
            draft_dir=draft_dir if render_combination_audio else None,
            segment_ids=segment_ids,
            compound_name=compound_name,
            render_combination_audio=render_combination_audio,
        )
    _persist_and_reload_draft_json(draft_id, draft_dir, draft_json, baseline_hash)
    return {
        "draft_url": draft_url,
        "result": res,
    }


def apply_draft_two_layer_voice(
    draft_url: str,
    segment_ids: List[str],
    filter_layer1: str = "Mic trầm",
    filter_layer2: str = "Ngọt ngào",
    compound_name: str = "TwoLayerVoice_VO",
    layer1_strength: float = 1.0,
    layer2_strength: float = 1.0,
    layer1_pitch: Optional[float] = None,
    layer1_timbre: Optional[float] = None,
    layer2_pitch: Optional[float] = None,
    layer2_timbre: Optional[float] = None,
) -> Dict[str, Any]:
    """Apply 2-layer voice filter (Filter Layer 1 -> Compound VO -> Filter Layer 2) and read back structure."""
    from src.pyJianYingDraft.voice_compound import apply_two_layer_voice

    draft_id, draft_dir, draft_json, baseline_hash = _resolve_and_sync_draft_dir(draft_url)
    res = apply_two_layer_voice(
        draft_data=draft_json,
        draft_dir=draft_dir,
        segment_ids=segment_ids,
        layer1_filter=filter_layer1,
        layer1_strength=layer1_strength,
        layer2_filter=filter_layer2,
        layer2_strength=layer2_strength,
        compound_name=compound_name,
        layer1_pitch=layer1_pitch,
        layer1_timbre=layer1_timbre,
        layer2_pitch=layer2_pitch,
        layer2_timbre=layer2_timbre,
    )
    _persist_and_reload_draft_json(draft_id, draft_dir, draft_json, baseline_hash)
    return {
        "draft_url": draft_url,
        "result": res,
        "structure_readback": res.get("readback", {}),
    }


def mute_draft_track(
    draft_url: str,
    muted: bool = True,
    track_id: Optional[str] = None,
    track_type: Optional[str] = None,
    track_index: Optional[int] = None,
) -> Dict[str, Any]:
    """Mute or unmute a draft track and return updated track states."""
    from src.pyJianYingDraft.color_adjustment import set_track_mute

    draft_id, draft_dir, draft_json, baseline_hash = _resolve_and_sync_draft_dir(draft_url)
    res = set_track_mute(
        draft_data=draft_json,
        muted=muted,
        track_id=track_id,
        track_type=track_type,
        track_index=track_index,
    )
    _persist_and_reload_draft_json(draft_id, draft_dir, draft_json, baseline_hash)
    return {
        "draft_url": draft_url,
        "updated_tracks": res.get("updated_tracks", []),
        "all_tracks": res.get("all_tracks", []),
    }


def inspect_draft_native(
    draft_url: str,
    run_lyra_lint: bool = True,
) -> Dict[str, Any]:
    """Perform non-vision native inspection of a CapCut draft."""
    from src.pyJianYingDraft.native_inspector import inspect_draft_non_vision

    _, draft_dir, _, _ = _resolve_and_sync_draft_dir(draft_url)
    return inspect_draft_non_vision(
        draft_dir_or_file=draft_dir,
        run_lyra_lint=run_lyra_lint,
    )


async def _run_with_draft_write_lock(lock_draft_url: str, lock_timeout: float, fn, *args, **kwargs):
    """Acquire per-draft write lock via `DraftLockManager` before mutating `draft_content.json`."""
    import asyncio
    from exceptions import CustomException, CustomError
    from src.utils.draft_lock_manager import DraftLockManager
    from src.utils.logger import logger

    draft_id = helper.get_url_param(lock_draft_url, "draft_id") or lock_draft_url.strip()
    lock_manager = DraftLockManager()
    try:
        await lock_manager.acquire_lock(draft_id, timeout=lock_timeout)
        logger.info(f"[CapCutHeadless] Lock acquired for draft_id: {draft_id}")
    except asyncio.TimeoutError:
        logger.error(f"[CapCutHeadless] Timeout waiting for lock on draft_id: {draft_id}")
        raise CustomException(
            CustomError.DRAFT_LOCK_TIMEOUT,
            f"Failed to acquire lock for draft {draft_id} within {lock_timeout}s",
        )
    try:
        operation = asyncio.create_task(asyncio.to_thread(fn, *args, **kwargs))
        try:
            return await asyncio.shield(operation)
        except asyncio.CancelledError:
            await operation
            raise
    finally:
        await lock_manager.release_lock(draft_id)
        logger.info(f"[CapCutHeadless] Lock released for draft_id: {draft_id}")


async def adjust_draft_color_async(
    draft_url: str,
    segment_id: Optional[str] = None,
    basic: Optional[Dict[str, Optional[float]]] = None,
    hsl: Optional[List[Dict[str, Any]]] = None,
    lock_timeout: float = 30.0,
) -> Dict[str, Any]:
    return await _run_with_draft_write_lock(
        draft_url,
        lock_timeout,
        adjust_draft_color,
        draft_url=draft_url,
        segment_id=segment_id,
        basic=basic,
        hsl=hsl,
    )


async def apply_draft_voice_filter_async(
    draft_url: str,
    segment_id: str,
    preset_or_resource_id: Optional[str] = None,
    intensity: float = 1.0,
    pitch: Optional[float] = None,
    timbre: Optional[float] = None,
    lock_timeout: float = 30.0,
) -> Dict[str, Any]:
    return await _run_with_draft_write_lock(
        draft_url,
        lock_timeout,
        apply_draft_voice_filter,
        draft_url=draft_url,
        segment_id=segment_id,
        preset_or_resource_id=preset_or_resource_id,
        intensity=intensity,
        pitch=pitch,
        timbre=timbre,
    )


async def compound_draft_audio_async(
    draft_url: str,
    action: str = "create",
    segment_ids: Optional[List[str]] = None,
    compound_segment_id: Optional[str] = None,
    compound_name: str = "Compound Voice Over",
    render_combination_audio: bool = True,
    lock_timeout: float = 30.0,
) -> Dict[str, Any]:
    return await _run_with_draft_write_lock(
        draft_url,
        lock_timeout,
        compound_draft_audio,
        draft_url=draft_url,
        action=action,
        segment_ids=segment_ids,
        compound_segment_id=compound_segment_id,
        compound_name=compound_name,
        render_combination_audio=render_combination_audio,
    )


async def apply_draft_two_layer_voice_async(
    draft_url: str,
    segment_ids: List[str],
    filter_layer1: str = "Mic trầm",
    filter_layer2: str = "Ngọt ngào",
    compound_name: str = "TwoLayerVoice_VO",
    layer1_strength: float = 1.0,
    layer2_strength: float = 1.0,
    layer1_pitch: Optional[float] = None,
    layer1_timbre: Optional[float] = None,
    layer2_pitch: Optional[float] = None,
    layer2_timbre: Optional[float] = None,
    lock_timeout: float = 30.0,
) -> Dict[str, Any]:
    return await _run_with_draft_write_lock(
        draft_url,
        lock_timeout,
        apply_draft_two_layer_voice,
        draft_url=draft_url,
        segment_ids=segment_ids,
        filter_layer1=filter_layer1,
        filter_layer2=filter_layer2,
        compound_name=compound_name,
        layer1_strength=layer1_strength,
        layer2_strength=layer2_strength,
        layer1_pitch=layer1_pitch,
        layer1_timbre=layer1_timbre,
        layer2_pitch=layer2_pitch,
        layer2_timbre=layer2_timbre,
    )


async def mute_draft_track_async(
    draft_url: str,
    muted: bool = True,
    track_id: Optional[str] = None,
    track_type: Optional[str] = None,
    track_index: Optional[int] = None,
    lock_timeout: float = 30.0,
) -> Dict[str, Any]:
    return await _run_with_draft_write_lock(
        draft_url,
        lock_timeout,
        mute_draft_track,
        draft_url=draft_url,
        muted=muted,
        track_id=track_id,
        track_type=track_type,
        track_index=track_index,
    )

