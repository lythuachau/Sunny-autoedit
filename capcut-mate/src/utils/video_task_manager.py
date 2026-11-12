"""
CapCut International Asynchronous Video Export Task Queue Manager.
Supports task queuing, progress tracking, headless CapCut rendering, and optional cloud/local output.
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import json
import os
import queue
import shutil
import sys
import threading
from typing import Any, Dict, List, Optional, Tuple

import config
from src.utils import helper
from src.utils.deferred_delete import enqueue_path, enqueue_paths
from src.utils.logger import logger
from src.utils.video_task_store import (
    get_completed_by_draft_id,
    prune_if_needed,
    save_completed_result,
)

MIN_DRAFT_EXPORT_DURATION_US = 3 * 1_000_000
VIDEO_PRICE_PER_SECOND = 0.005
DRAFT_DOWNLOAD_MAX_CONCURRENT = 3
OBJECT_STORAGE_UPLOAD_MAX_CONCURRENT = 2


def _has_cloud_storage_configured() -> bool:
    """Return True only when COS, OSS, or TOS credentials are configured."""
    return bool(
        (config.COS_SECRET_ID and config.COS_SECRET_KEY and config.COS_BUCKET_NAME)
        or (config.OSS_ACCESS_KEY_ID and config.OSS_ACCESS_KEY_SECRET and config.OSS_BUCKET_NAME)
        or (config.TOS_ACCESS_KEY_ID and config.TOS_ACCESS_KEY_SECRET and config.TOS_BUCKET_NAME)
    )


class TaskStatus(Enum):
    """Export task lifecycle status."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class VideoGenTask:
    """Video generation task state."""
    draft_url: str
    draft_id: str
    status: TaskStatus
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    video_url: str = ""
    error_message: str = ""
    progress: int = 0
    api_key: Optional[str] = None
    outfile: str = ""
    export_outfile_history: List[str] = field(default_factory=list)
    resolved_draft_dir: str = ""
    downloaded_temp_draft: bool = True
    keep_local_outfile: bool = False


class VideoGenTaskManager:
    """Singleton CapCut International async video export manager."""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, "_initialized"):
            return
        self._initialized = True

        self.tasks: Dict[str, VideoGenTask] = {}
        self.task_queue: queue.Queue = queue.Queue()
        self._download_executor = ThreadPoolExecutor(
            max_workers=DRAFT_DOWNLOAD_MAX_CONCURRENT,
            thread_name_prefix="draft_dl",
        )
        self._upload_executor = ThreadPoolExecutor(
            max_workers=OBJECT_STORAGE_UPLOAD_MAX_CONCURRENT,
            thread_name_prefix="cos_upload",
        )
        self.export_video_lock = threading.Lock()
        self._export_metrics_lock = threading.Lock()
        self._export_phase_active = 0
        self.worker_thread: Optional[threading.Thread] = None
        self.stop_flag = threading.Event()

        logger.info(
            "VideoGenTaskManager initialized (CapCut International Headless Engine): "
            "draft_dl=%s, upload=%s",
            DRAFT_DOWNLOAD_MAX_CONCURRENT,
            OBJECT_STORAGE_UPLOAD_MAX_CONCURRENT,
        )

    def submit_task(self, draft_url: str, api_key: str = None) -> None:
        draft_id = helper.get_url_param(draft_url, "draft_id")
        if not draft_id:
            raise ValueError("Invalid draft_url: missing draft_id")

        if draft_url in self.tasks:
            existing_task = self.tasks[draft_url]
            if existing_task.status in (TaskStatus.PENDING, TaskStatus.PROCESSING):
                logger.info(f"Task already active for draft_url: {draft_url}")
                return

        task = VideoGenTask(
            draft_url=draft_url,
            draft_id=draft_id,
            status=TaskStatus.PENDING,
            created_at=datetime.now(),
            api_key=api_key,
        )
        self.tasks[draft_url] = task
        self._add_task_to_queue_sync(task)
        self._ensure_worker_running()
        logger.info(f"Task submitted for draft_url: {draft_url}")

    def _add_task_to_queue_sync(self, task: VideoGenTask) -> None:
        self.task_queue.put(task)
        logger.info(f"Task added to queue: {task.draft_url}")

    def get_task_status(self, draft_url: str) -> Optional[Dict[str, Any]]:
        task = self.tasks.get(draft_url)
        if task:
            return {
                "draft_url": task.draft_url,
                "status": task.status.value,
                "progress": task.progress,
                "video_url": task.video_url,
                "error_message": task.error_message,
                "created_at": task.created_at.isoformat(),
                "started_at": task.started_at.isoformat() if task.started_at else None,
                "completed_at": task.completed_at.isoformat() if task.completed_at else None,
            }

        prune_if_needed()
        draft_id = helper.get_url_param(draft_url, "draft_id")
        return get_completed_by_draft_id(draft_id)

    def get_active_render_count(self) -> int:
        active = (TaskStatus.PENDING, TaskStatus.PROCESSING)
        return sum(1 for t in self.tasks.values() if t.status in active)

    def _ensure_worker_running(self):
        if self.worker_thread is None or not self.worker_thread.is_alive():
            self.stop_flag.clear()
            self.worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
            self.worker_thread.start()
            logger.info("Worker thread started")

    def _worker_loop(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._async_worker_loop())
        finally:
            loop.close()

    async def _async_worker_loop(self):
        while not self.stop_flag.is_set():
            try:
                task = await asyncio.to_thread(self.task_queue.get, True, 1.0)
                t = asyncio.create_task(self._process_task(task))
                t.add_done_callback(self._log_async_task_done)
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Worker loop error: {e}")
                await asyncio.sleep(1)

    def _log_async_task_done(self, fut: asyncio.Task) -> None:
        try:
            fut.result()
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.exception(f"Async task finished with error: {e}")

    def _persist_terminal_task(self, task: VideoGenTask) -> None:
        if task.status not in (TaskStatus.COMPLETED, TaskStatus.FAILED):
            return
        task.completed_at = datetime.now()
        try:
            save_completed_result(
                draft_id=task.draft_id,
                draft_url=task.draft_url,
                status=task.status.value,
                progress=task.progress,
                video_url=task.video_url,
                error_message=task.error_message,
                created_at=task.created_at,
                started_at=task.started_at,
                completed_at=task.completed_at,
            )
        except Exception as persist_err:
            logger.exception("Failed to persist video gen task result: %s", persist_err)

    async def _run_upload_and_finalize(self, task: VideoGenTask) -> None:
        loop = asyncio.get_running_loop()
        try:
            video_url, error_message = await loop.run_in_executor(
                self._upload_executor,
                self._phase_cos_upload_finalize,
                task,
            )
            if video_url:
                task.status = TaskStatus.COMPLETED
                task.video_url = video_url
                task.progress = 100
                logger.info(f"Task completed successfully: {task.draft_url} -> {video_url}")
            else:
                task.status = TaskStatus.FAILED
                task.error_message = error_message
                task.progress = 0
                logger.error(f"Task failed: {task.draft_url}, error: {error_message}")
        except Exception as e:
            task.status = TaskStatus.FAILED
            task.error_message = str(e)
            task.progress = 0
            logger.exception(f"Upload/finalize exception: {task.draft_url}, error: {e}")
            self._cleanup_files(task)
        finally:
            self._persist_terminal_task(task)

    async def _process_task(self, task: VideoGenTask):
        logger.info(f"Processing task: {task.draft_url}")
        task.status = TaskStatus.PROCESSING
        task.started_at = datetime.now()
        task.progress = 10

        loop = asyncio.get_running_loop()
        try:
            prep_error = await loop.run_in_executor(
                self._download_executor,
                self._phase_download_and_prepare,
                task,
            )
            if prep_error:
                task.status = TaskStatus.FAILED
                task.error_message = prep_error
                task.progress = 0
                logger.error(f"Task failed: {task.draft_url}, error: {prep_error}")
                self._cleanup_files(task)
                self._persist_terminal_task(task)
                return

            export_error = await loop.run_in_executor(
                None,
                self._phase_export_only,
                task,
            )
            if export_error:
                task.status = TaskStatus.FAILED
                task.error_message = export_error
                task.progress = 0
                logger.error("Task failed: draft_id=%s, error=%s", task.draft_id, export_error)
                self._cleanup_files(task)
                self._persist_terminal_task(task)
                return

            ut = asyncio.create_task(self._run_upload_and_finalize(task))
            ut.add_done_callback(self._log_async_task_done)

        except Exception as e:
            task.status = TaskStatus.FAILED
            task.error_message = str(e)
            task.progress = 0
            logger.exception(f"Task exception: {task.draft_url}, error: {e}")
            self._cleanup_files(task)
            self._persist_terminal_task(task)

    def _resolve_draft_dir(self, task: VideoGenTask) -> str:
        if task.resolved_draft_dir and os.path.isdir(task.resolved_draft_dir):
            return task.resolved_draft_dir
        for base in (getattr(config, "DRAFT_DIR", ""), getattr(config, "DRAFT_SAVE_PATH", "")):
            if not isinstance(base, str) or not base:
                continue
            candidate = os.path.join(base, task.draft_id)
            if os.path.isfile(os.path.join(candidate, "draft_content.json")):
                task.resolved_draft_dir = candidate
                return candidate
        save_base = getattr(config, "DRAFT_SAVE_PATH", "")
        if isinstance(save_base, str) and save_base:
            return os.path.join(save_base, task.draft_id)
        return task.draft_id

    def _check_draft_duration(self, task: VideoGenTask) -> bool:
        try:
            draft_dir = self._resolve_draft_dir(task)
            draft_content_path = os.path.join(draft_dir, "draft_content.json")
            if not os.path.exists(draft_content_path):
                logger.error("draft_content.json not found: path=%s draft_id=%s", draft_content_path, task.draft_id)
                return False

            with open(draft_content_path, "r", encoding="utf-8") as f:
                draft_content = json.load(f)

            duration = int(draft_content.get("duration", 0) or 0)
            if duration < MIN_DRAFT_EXPORT_DURATION_US:
                logger.error(
                    "draft duration below minimum export length (<3s): duration_us=%s draft_id=%s",
                    duration,
                    task.draft_id,
                )
                return False
            return True
        except Exception as e:
            logger.error("draft duration check error: %s draft_id=%s", e, task.draft_id)
            return False

    def _ensure_export_balance(self, task: VideoGenTask) -> str:
        if not config.ENABLE_APIKEY or not task.api_key:
            return ""
        try:
            draft_dir = self._resolve_draft_dir(task)
            draft_content_path = os.path.join(draft_dir, "draft_content.json")
            with open(draft_content_path, "r", encoding="utf-8") as f:
                duration_us = json.load(f).get("duration", 0)
            if duration_us <= 0:
                return ""
            estimated_cost = round(duration_us / 1_000_000 * VIDEO_PRICE_PER_SECOND, 6)
            from src.utils.points import get_user_points
            balance = get_user_points(task.api_key)
            if balance < estimated_cost:
                return (
                    f"Insufficient account balance: estimated cost {estimated_cost:.2f}, "
                    f"current balance {balance:.2f}"
                )
            return ""
        except Exception as e:
            logger.warning("export balance check skipped: draft_id=%s error=%s", task.draft_id, e)
            return ""

    def _phase_download_and_prepare(self, task: VideoGenTask) -> str:
        try:
            task.progress = 20
            self._assign_export_outfile(task)
            task.progress = 30

            # Fast path: use existing local server draft directly if already present on disk
            server_base = getattr(config, "DRAFT_DIR", "")
            save_base = getattr(config, "DRAFT_SAVE_PATH", "")
            local_server_draft = os.path.join(server_base, task.draft_id) if isinstance(server_base, str) and server_base else ""
            local_capcut_draft = os.path.join(save_base, task.draft_id) if isinstance(save_base, str) and save_base else ""
            if local_server_draft and os.path.isfile(os.path.join(local_server_draft, "draft_content.json")):
                task.resolved_draft_dir = local_server_draft
                task.downloaded_temp_draft = False
            elif local_capcut_draft and os.path.isfile(os.path.join(local_capcut_draft, "draft_content.json")):
                task.resolved_draft_dir = local_capcut_draft
                task.downloaded_temp_draft = False
            else:
                download_error = self._download_draft(task)
                if download_error:
                    return download_error
                ready_error = self._ensure_local_draft_ready(task)
                if ready_error:
                    return ready_error
                task.resolved_draft_dir = local_capcut_draft
                task.downloaded_temp_draft = True

            if not self._check_draft_duration(task):
                return f"Draft duration must be at least 3 seconds: {task.draft_id}"

            balance_error = self._ensure_export_balance(task)
            if balance_error:
                return balance_error

            task.progress = 40
            return ""
        except Exception as exc:
            logger.exception("Draft prepare failed: draft_id=%s, error=%s", task.draft_id, exc)
            return f"Draft prepare failed: {exc}"

    @staticmethod
    def _assign_export_outfile(task: VideoGenTask) -> str:
        raw_export_dir = getattr(config, "EXPORT_DIR", None)
        if not isinstance(raw_export_dir, str) or not raw_export_dir:
            proj_root = getattr(config, "PROJECT_ROOT", "")
            raw_export_dir = (
                os.path.join(proj_root, "output", "exports")
                if isinstance(proj_root, str) and proj_root
                else os.path.abspath(os.path.join("output", "exports"))
            )
        os.makedirs(raw_export_dir, exist_ok=True)
        path = os.path.join(raw_export_dir, f"{task.draft_id}_{helper.gen_unique_id()}.mp4")
        task.outfile = path
        if path not in task.export_outfile_history:
            task.export_outfile_history.append(path)
        return path

    def _phase_export_only(self, task: VideoGenTask) -> str:
        with self._export_metrics_lock:
            self._export_phase_active += 1
        try:
            if not self._export_video(task, task.outfile):
                return "Export draft failed"
            return ""
        except Exception as exc:
            logger.exception("Export draft failed: draft_id=%s error=%s", task.draft_id, exc)
            return f"Export draft failed: {exc}"
        finally:
            with self._export_metrics_lock:
                self._export_phase_active -= 1

    def _phase_cos_upload_finalize(self, task: VideoGenTask) -> Tuple[str, str]:
        try:
            task.progress = 95
            if _has_cloud_storage_configured():
                upload_url, upload_failed = self._upload_video_to_cos(task.outfile)
                self._calculate_and_charge(task, task.outfile)
                return self._handle_result(upload_url, upload_failed)
            # Local self-hosted mode: retain exported MP4 in EXPORT_DIR and return local HTTP URL
            task.keep_local_outfile = True
            self._calculate_and_charge(task, task.outfile)
            base_url = str(config.DOWNLOAD_URL or "http://127.0.0.1:30000/").rstrip("/")
            local_url = f"{base_url}/output/exports/{os.path.basename(task.outfile)}"
            return local_url, ""
        except Exception as exc:
            logger.exception(f"Finalize export failed: draft_id={task.draft_id}, error={exc}")
            return "", f"Finalize export failed: {exc}"
        finally:
            self._cleanup_files(task)

    def _download_draft(self, task: VideoGenTask) -> str:
        logger.info(f"Start downloading remote draft before export: {task.draft_url}")
        from src.utils.draft_downloader import (
            download_draft_with_result,
            format_draft_download_failure_message,
        )
        try:
            result = download_draft_with_result(task.draft_url)
        except Exception as exc:
            logger.exception("Draft download raised unexpectedly: draft_url=%s error=%s", task.draft_url, exc)
            return f"草稿下载失败: {exc}"

        if result.ok:
            return ""
        return format_draft_download_failure_message(result, task.draft_url)

    def _ensure_local_draft_ready(self, task: VideoGenTask) -> str:
        from src.utils.draft_downloader import (
            format_draft_download_failure_message,
            verify_local_draft_ready,
        )
        result = verify_local_draft_ready(task.draft_id)
        if result.ok:
            return ""
        return format_draft_download_failure_message(result, task.draft_url)

    def _export_video(self, task: VideoGenTask, outfile: str) -> bool:
        """Render CapCut International draft headlessly via FFmpegDirectDraftRenderer."""
        with self.export_video_lock:
            draft_dir = self._resolve_draft_dir(task)
            logger.info(f"Begin CapCut headless export: {draft_dir} -> {outfile}")
            task.progress = 55

            from src.pyJianYingDraft.headless_renderer import FFmpegDirectDraftRenderer

            allow_approx = os.getenv("ALLOW_APPROXIMATE_EFFECTS", "false").strip().lower() in ("1", "true", "yes")
            renderer = FFmpegDirectDraftRenderer()
            task.progress = 75
            result = renderer.render_draft(
                draft_dir_or_file=draft_dir,
                output_mp4_path=outfile,
                allow_approximate_effects=allow_approx,
            )
            if result.get("status") not in ("completed", "ok") or not os.path.isfile(outfile) or os.path.getsize(outfile) <= 0:
                raise RuntimeError(result.get("error") or "CapCut headless renderer produced no output")

            task.progress = 90
            logger.info(f"CapCut headless export success: {outfile}")
            return True

    def _upload_video_to_cos(self, outfile: str) -> Tuple[str, bool]:
        upload_url = ""
        upload_failed = False
        try:
            from src.utils.upload_file import upload_file
            upload_url = upload_file(outfile, expire_days=config.VIDEO_GEN_RETENTION_DAYS)
        except Exception as upload_error:
            logger.error(f"Failed to upload video to object storage: {upload_error}")
            upload_failed = True
        return upload_url, upload_failed

    def _calculate_and_charge(self, task: VideoGenTask, outfile: str) -> None:
        if config.ENABLE_APIKEY and task.api_key:
            try:
                from src.utils.media import get_media_duration
                duration_us = get_media_duration(outfile)
                if duration_us and duration_us > 0:
                    video_duration = duration_us / 1_000_000
                    cost = video_duration * VIDEO_PRICE_PER_SECOND
                    from src.utils.points import deduct_user_points
                    deduct_user_points(
                        api_key=task.api_key,
                        points=cost,
                        desc=f"CapCut render {video_duration:.2f}s",
                    )
            except Exception as charge_error:
                logger.error(f"Error calculating or charging for video duration: {charge_error}")

    @staticmethod
    def _collect_export_outfile_paths(task: VideoGenTask) -> List[str]:
        paths: List[str] = []
        for path in [*task.export_outfile_history, task.outfile]:
            if path and path not in paths:
                paths.append(path)
        return paths

    def _cleanup_files(self, task: VideoGenTask) -> None:
        mp4_paths = self._collect_export_outfile_paths(task)
        if task.keep_local_outfile and task.outfile in mp4_paths:
            mp4_paths = [p for p in mp4_paths if p != task.outfile]
        if mp4_paths:
            enqueue_paths(mp4_paths, is_dir=False)

        if task.downloaded_temp_draft:
            save_base = getattr(config, "DRAFT_SAVE_PATH", "")
            server_base = getattr(config, "DRAFT_DIR", "")
            if isinstance(save_base, str) and save_base:
                draft_path = os.path.join(save_base, task.draft_id)
                is_server_draft = (
                    isinstance(server_base, str)
                    and bool(server_base)
                    and os.path.abspath(draft_path) == os.path.abspath(os.path.join(server_base, task.draft_id))
                )
                if not is_server_draft:
                    enqueue_path(draft_path, is_dir=True)

    def _handle_result(self, upload_url: str, upload_failed: bool) -> Tuple[str, str]:
        if upload_failed:
            return "", "Video upload failed"
        return upload_url, ""

    def stop(self):
        logger.info("Stopping VideoGenTaskManager")
        self.stop_flag.set()
        if self.worker_thread and self.worker_thread.is_alive():
            self.worker_thread.join(timeout=5)
        self._download_executor.shutdown(wait=False)
        self._upload_executor.shutdown(wait=False)


task_manager = VideoGenTaskManager()
