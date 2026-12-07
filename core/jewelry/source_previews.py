from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from collections import OrderedDict
from contextlib import contextmanager
from pathlib import Path
from typing import ClassVar
from uuid import uuid4

from .media import file_hash, probe_media
from .project import atomic_json, fingerprint

RECIPE_VERSION = "quick-mp4-v1"
CACHE_LIMIT = 256 * 1024**2
MAX_PREVIEW_BYTES = 8 * 1024**2


class PreviewDeferred(Exception):
    pass


def preview_recipe(duration_us: int) -> dict:
    seconds = max(0.05, duration_us / 1e6)
    if seconds <= 32:
        speed = max(1.0, seconds / 6)
        return {
            "mode": "fast",
            "speed": speed,
            "parts": [(0.0, seconds)],
            "duration": seconds / speed,
        }
    window = 3.0
    return {
        "mode": "sampled",
        "speed": 2.0,
        "parts": [((seconds - window) * i / 3, window) for i in range(4)],
        "duration": 6.0,
    }


@contextmanager
def child_process_guard():
    if os.name != "nt":
        yield lambda pid: None
        return
    import ctypes
    from ctypes import wintypes

    class Limits(ctypes.Structure):
        _fields_ = [
            ("process_time", ctypes.c_int64),
            ("job_time", ctypes.c_int64),
            ("flags", wintypes.DWORD),
            ("min_working_set", ctypes.c_size_t),
            ("max_working_set", ctypes.c_size_t),
            ("active_processes", wintypes.DWORD),
            ("affinity", ctypes.c_size_t),
            ("priority", wintypes.DWORD),
            ("scheduling", wintypes.DWORD),
        ]

    class Counters(ctypes.Structure):
        _fields_ = [
            (name, ctypes.c_uint64)
            for name in (
                "read_ops",
                "write_ops",
                "other_ops",
                "read_bytes",
                "write_bytes",
                "other_bytes",
            )
        ]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("basic", Limits),
            ("io", Counters),
            ("process_memory", ctypes.c_size_t),
            ("job_memory", ctypes.c_size_t),
            ("peak_process", ctypes.c_size_t),
            ("peak_job", ctypes.c_size_t),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    kernel.SetInformationJobObject.restype = wintypes.BOOL
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.CreateJobObjectW(None, None)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        info = ExtendedLimits()
        info.basic.flags = 0x2000
        if not kernel.SetInformationJobObject(
            handle, 9, ctypes.byref(info), ctypes.sizeof(info)
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        def attach(pid):
            process_handle = kernel.OpenProcess(0x0101, False, pid)
            if not process_handle:
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                if not kernel.AssignProcessToJobObject(handle, process_handle):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                kernel.CloseHandle(process_handle)

        yield attach
    finally:
        kernel.CloseHandle(handle)


class SourcePreviews:
    instances: ClassVar[dict[str, SourcePreviews]] = {}
    instances_lock: ClassVar[threading.Lock] = threading.Lock()

    @classmethod
    def shared(cls, store_root: Path):
        key = str(store_root.resolve()).casefold()
        with cls.instances_lock:
            if key not in cls.instances:
                cls.instances[key] = cls(store_root)
            return cls.instances[key]

    def __init__(self, store_root: Path):
        self.store_root = store_root.resolve()
        self.root = self.store_root / "source_previews"
        self.root.mkdir(parents=True, exist_ok=True)
        self.scavenge()
        self.lock = threading.RLock()
        self.jobs: OrderedDict[str, dict] = OrderedDict()
        self.worker: threading.Thread | None = None

    def descriptor(self, project, asset: dict) -> dict:
        sha = asset.get("sha256", "")
        if not re.fullmatch(r"[a-f0-9]{64}", sha):
            raise ValueError("Mã nguồn preview chưa hợp lệ.")
        path = Path(asset["path"]).resolve(strict=True)
        if not path.is_relative_to(project.broll.resolve()) or not path.is_file():
            raise ValueError("Video preview phải thuộc kho của dự án.")
        stat = path.stat()
        stamp = [stat.st_size, stat.st_mtime_ns]
        project_key = fingerprint(str(project.root).casefold())[:24]
        key = fingerprint([RECIPE_VERSION, project_key, sha, stamp])
        folder = self.root / project_key
        return {
            "key": key,
            "path": path,
            "stamp": stamp,
            "sha256": sha,
            "duration_us": int(asset["duration_us"]),
            "target": folder / (key + ".mp4"),
        }

    def cached(self, descriptor: dict) -> dict | None:
        target = descriptor["target"]
        manifest = target.with_suffix(".json")
        if not target.resolve().is_relative_to(self.root.resolve()):
            raise ValueError("Cache preview không thuộc thư mục được quản lý.")
        if not target.is_file() or not manifest.is_file():
            return None
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return None
            if (
                data.get("key") != descriptor["key"]
                or data.get("size_bytes") != target.stat().st_size
            ):
                return None
            os.utime(target, None)
            return data | {"status": "ready"}
        except (OSError, ValueError):
            return None

    def request(self, project, asset: dict, *, enqueue: bool) -> dict:
        descriptor = self.descriptor(project, asset)
        with self.lock:
            cached = self.cached(descriptor)
            if cached:
                return cached
            key = descriptor["key"]
            job = self.jobs.get(key)
            if job and job["status"] == "ready":
                self.jobs.pop(key)
                job = None
            if (
                job
                and job["status"] == "failed"
                and time.monotonic() - job["updated"] > 30
            ):
                self.jobs.pop(key)
                job = None
            if enqueue and not job:
                pending = sum(
                    j["status"] in {"queued", "waiting", "encoding"}
                    for j in self.jobs.values()
                )
                if pending >= 32:
                    return {
                        "status": "busy",
                        "message": "Hàng đợi xem nhanh đang đầy; vẫn xem được video gốc.",
                        "retry_after_ms": 2000,
                    }
                self.jobs[key] = descriptor | {
                    "status": "queued",
                    "updated": time.monotonic(),
                }
                if self.worker is None or not self.worker.is_alive():
                    self.worker = threading.Thread(
                        target=self._run, name="source-preview", daemon=True
                    )
                    self.worker.start()
                job = self.jobs[key]
            if enqueue and job and job["status"] in {"queued", "waiting"}:
                self.jobs.move_to_end(key, last=False)
            state = (job or {}).get("status", "idle")
            messages = {
                "queued": "Đang xếp hàng xem nhanh…",
                "waiting": "Ưu tiên tác vụ dựng · xem nhanh sẽ tiếp tục sau.",
                "encoding": "Đang tạo bản xem nhanh…",
                "failed": "Chưa tạo được xem nhanh; ảnh tĩnh và video gốc vẫn dùng được.",
                "idle": "Xem nhanh chưa được tạo.",
            }
            return {
                "status": state,
                "message": messages.get(state, "Đang chuẩn bị xem nhanh…"),
                "retry_after_ms": {
                    "queued": 600,
                    "encoding": 400,
                    "waiting": 2000,
                }.get(state, 1200),
            }

    def building(self) -> bool:
        for path in (self.store_root / "build_tasks").glob("*.json"):
            try:
                if json.loads(path.read_text(encoding="utf-8")).get("status") in {
                    "queued",
                    "running",
                }:
                    return True
            except (OSError, ValueError):
                continue
        return False

    def _run(self):
        while True:
            with self.lock:
                job = next(
                    (
                        j
                        for j in self.jobs.values()
                        if j["status"] in {"queued", "waiting"}
                    ),
                    None,
                )
                if job is None:
                    self.worker = None
                    return
                if self.building():
                    job.update(status="waiting", updated=time.monotonic())
                    wait = True
                else:
                    job.update(status="encoding", updated=time.monotonic())
                    wait = False
            if wait:
                time.sleep(2)
                continue
            try:
                self.encode(job)
                state = "ready"
            except PreviewDeferred:
                state = "waiting"
            except (OSError, ValueError, subprocess.SubprocessError):
                state = "failed"
            with self.lock:
                job.update(status=state, updated=time.monotonic())
                for key in list(self.jobs):
                    if len(self.jobs) <= 128:
                        break
                    if self.jobs[key]["status"] in {"ready", "failed"}:
                        self.jobs.pop(key)

    def _unchanged(self, job):
        stat = job["path"].stat()
        if [stat.st_size, stat.st_mtime_ns] != job["stamp"]:
            raise ValueError("Nguồn đã thay đổi trong khi tạo preview.")

    def encode(self, job):
        self._unchanged(job)
        if self.building():
            raise PreviewDeferred
        if file_hash(job["path"]) != job["sha256"]:
            raise ValueError("Video gốc đã đổi nội dung; cần quét lại kho.")
        if self.building():
            raise PreviewDeferred
        recipe = preview_recipe(job["duration_us"])
        target = job["target"]
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.stem + "." + uuid4().hex + ".tmp.mp4")
        command = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
        decoder_threads = (
            min(2, os.cpu_count() or 1) if len(recipe["parts"]) == 1 else 1
        )
        for start, duration in recipe["parts"]:
            command += [
                "-threads",
                str(decoder_threads),
                "-ss",
                f"{start:.6f}",
                "-t",
                f"{duration:.6f}",
                "-i",
                str(job["path"]),
            ]
        filters = [
            f"[{i}:v:0]setpts=(PTS-STARTPTS)/{recipe['speed']:.6f},scale=320:320:force_original_aspect_ratio=decrease:force_divisible_by=2,fps=12,setsar=1[v{i}]"
            for i in range(len(recipe["parts"]))
        ]
        filters.append(
            "".join(f"[v{i}]" for i in range(len(recipe["parts"])))
            + f"concat=n={len(recipe['parts'])}:v=1:a=0[out]"
        )
        command += [
            "-filter_complex_threads",
            "1",
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[out]",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "29",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "1",
            "-movflags",
            "+faststart",
            "-t",
            "8",
            str(temporary),
        ]
        with child_process_guard() as attach:
            process = None
            try:
                process = subprocess.Popen(
                    command,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0),
                )
                attach(process.pid)
                started = time.monotonic()
                while process.poll() is None:
                    if self.building():
                        raise PreviewDeferred
                    if time.monotonic() - started > 90:
                        raise ValueError("Tạo preview quá thời gian.")
                    try:
                        process.communicate(timeout=0.4)
                    except subprocess.TimeoutExpired:
                        continue
                process.communicate()
                if process.returncode:
                    raise ValueError("FFmpeg chưa tạo được preview.")
                self._unchanged(job)
                media = probe_media(temporary)
                if (
                    not 0 < media.duration_us <= 8_100_000
                    or max(media.width, media.height) > 320
                    or temporary.stat().st_size > MAX_PREVIEW_BYTES
                ):
                    raise ValueError("Preview chưa đạt giới hạn nhẹ cho web.")
                temporary.replace(target)
                atomic_json(
                    target.with_suffix(".json"),
                    {
                        "key": job["key"],
                        "recipe": RECIPE_VERSION,
                        "mode": recipe["mode"],
                        "speed": recipe["speed"],
                        "duration_us": media.duration_us,
                        "size_bytes": target.stat().st_size,
                        "label": "Xem nhanh · trích đoạn"
                        if recipe["mode"] == "sampled"
                        else f"Xem nhanh · {recipe['speed']:.1f}×",
                        "fps": 12,
                    },
                )
                self.evict(keep=target)
            finally:
                if process is not None and process.poll() is None:
                    process.kill()
                    process.communicate()
                if temporary.is_file():
                    temporary.unlink()

    def scavenge(self):
        for path in self.root.glob("*/*.tmp.mp4"):
            if not re.fullmatch(
                r"[a-f0-9]{64}\.[a-f0-9]{32}\.tmp\.mp4", path.name
            ) or not path.resolve().is_relative_to(self.root.resolve()):
                continue
            try:
                if time.time() - path.stat().st_mtime > 3600:
                    path.unlink()
            except OSError:
                continue

    def evict(self, *, keep: Path):
        files = [
            p
            for p in self.root.glob("*/*.mp4")
            if re.fullmatch(r"[a-f0-9]{64}\.mp4", p.name)
            and p.resolve().is_relative_to(self.root.resolve())
        ]
        total = sum(p.stat().st_size for p in files)
        for path in sorted(files, key=lambda p: p.stat().st_mtime):
            if total <= CACHE_LIMIT:
                break
            if path == keep or time.time() - path.stat().st_mtime < 120:
                continue
            try:
                size = path.stat().st_size
                path.unlink()
                path.with_suffix(".json").unlink(missing_ok=True)
                total -= size
            except OSError:
                continue

    def media_path(self, project, asset, key: str) -> Path:
        descriptor = self.descriptor(project, asset)
        if key != descriptor["key"] or not self.cached(descriptor):
            raise ValueError(
                "Preview đã đổi hoặc chưa sẵn sàng; dùng ảnh tĩnh và thử lại."
            )
        return descriptor["target"]


def stream_preview(
    handler,
    path: Path,
    *,
    content_type: str = "video/mp4",
    cache_control: str = "private, max-age=86400, immutable",
):
    with path.open("rb") as stream:
        stream_preview_file(
            handler, stream, content_type=content_type, cache_control=cache_control
        )


def stream_preview_file(
    handler,
    stream,
    *,
    content_type: str,
    cache_control: str = "private, no-store",
):
    size = os.fstat(stream.fileno()).st_size
    start, end = 0, size - 1
    head = getattr(handler, "command", "GET") == "HEAD"
    value = (
        ""
        if head or handler.headers.get("If-Range")
        else handler.headers.get("Range", "")
    )
    if value:
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", value) if len(value) <= 128 else None
        if not match or not any(match.groups()):
            handler.send_response(416)
            handler.send_header("Content-Range", f"bytes */{size}")
            handler.send_header("Content-Length", "0")
            handler.send_header("Cache-Control", cache_control)
            handler.send_header("X-Content-Type-Options", "nosniff")
            handler.end_headers()
            return
        a, b = match.groups()
        start = int(a) if a else max(0, size - int(b))
        end = min(int(b), size - 1) if a and b else size - 1
        if start > end or start >= size:
            handler.send_response(416)
            handler.send_header("Content-Range", f"bytes */{size}")
            handler.send_header("Content-Length", "0")
            handler.send_header("Cache-Control", cache_control)
            handler.send_header("X-Content-Type-Options", "nosniff")
            handler.end_headers()
            return
    handler.send_response(206 if value else 200)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Cache-Control", cache_control)
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Cross-Origin-Resource-Policy", "same-origin")
    handler.send_header("Referrer-Policy", "no-referrer")
    handler.send_header("Content-Length", str(end - start + 1))
    if value:
        handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    handler.end_headers()
    if head:
        return
    stream.seek(start)
    remaining = end - start + 1
    try:
        while remaining:
            block = stream.read(min(64 * 1024, remaining))
            if not block:
                handler.close_connection = True
                return
            handler.wfile.write(block)
            remaining -= len(block)
    except (BrokenPipeError, ConnectionResetError):
        handler.close_connection = True
        return
