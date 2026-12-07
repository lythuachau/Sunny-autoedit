from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4

from .editor_operations import workflow_lock
from .media import file_hash, probe_media
from .product_scope import ProductIntent, legacy_inventory
from .project import ProjectT
from .source_catalog import CatalogConflict, SourceCatalog, label_metadata, now
from .source_models import ImportCommand
from .source_previews import SourcePreviews, stream_preview

VIDEO_TYPES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
_JUNK_SUFFIXES = {
    ".part",
    ".tmp",
    ".temp",
    ".crdownload",
    ".sendanywhere",
    ".ds_store",
    ".db",
}
_MAX_LOCAL_FILES = 500
_MAX_FILE_BYTES = 8 * 1024**3
_COPY_BUFFER_BYTES = 8 * 1024**2
_SAMPLE_CHUNK_BYTES = 32768
_SKIP_INDEX_DIRS = {
    "windows",
    "program files",
    "program files (x86)",
    "programdata",
    "appdata",
    "node_modules",
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "$recycle.bin",
    "system volume information",
    "$winreagent",
    "perflogs",
    "recovery",
    "msocache",
    "nvidia",
    "intel",
    "amd",
    "capcut drafts",
}


def _sample_head_tail_hash(path: Path) -> str:
    st = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        if st.st_size <= _SAMPLE_CHUNK_BYTES * 2:
            digest.update(stream.read())
        else:
            digest.update(stream.read(_SAMPLE_CHUNK_BYTES))
            stream.seek(st.st_size - _SAMPLE_CHUNK_BYTES)
            digest.update(stream.read(_SAMPLE_CHUNK_BYTES))
    return digest.hexdigest()


def _build_lightweight_preview_gif(
    path: Path, cache_root: Path, duration_us: int = 0
) -> bytes:
    """Build or serve an ultra-lightweight 4-frame animated GIF preview (160px wide)."""
    resolved = path.resolve(strict=True)
    st = resolved.stat()
    cache_key = hashlib.sha256(
        f"gif_v1|{os.path.normcase(str(resolved))}|{st.st_size}|{st.st_mtime_ns}".encode(
            "utf-8"
        )
    ).hexdigest()[:32]
    cache_dir = cache_root / "gif_v1"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{cache_key}.gif"
    if cache_file.is_file():
        try:
            cached = cache_file.read_bytes()
            if cached.startswith(b"GIF8") and len(cached) > 128:
                return cached
        except OSError:
            pass

    dur_s = float(duration_us or 0) / 1_000_000.0
    if dur_s <= 0.0:
        try:
            dur_s = float(probe_media(resolved).duration_us or 0) / 1_000_000.0
        except Exception:
            dur_s = 4.0
    if dur_s <= 0.0:
        dur_s = 4.0

    if dur_s >= 2.0:
        raw_times = [dur_s * 0.08, dur_s * 0.36, dur_s * 0.64, dur_s * 0.88]
    elif dur_s >= 0.6:
        raw_times = [0.05, dur_s * 0.5, max(0.08, dur_s - 0.15)]
    else:
        raw_times = [0.0]

    max_seek = max(0.0, dur_s - 0.12)
    timestamps = [round(min(max(0.0, t), max_seek), 3) for t in raw_times]

    data = b""
    try:
        cmd: list[str] = ["ffmpeg", "-v", "error", "-nostdin"]
        for ts in timestamps:
            cmd.extend(
                [
                    "-ss",
                    f"{ts:.3f}",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-i",
                    str(resolved),
                ]
            )
        n = len(timestamps)
        scale_nodes = "".join(
            f"[{i}:v]trim=end_frame=1,setpts=PTS-STARTPTS,"
            f"scale=160:284:force_original_aspect_ratio=decrease:flags=fast_bilinear,setsar=1[v{i}];"
            for i in range(n)
        )
        concat_in = "".join(f"[v{i}]" for i in range(n))
        filter_complex = (
            f"{scale_nodes}"
            f"{concat_in}concat=n={n}:v=1:a=0,setpts=N/1.5/TB,split[s0][s1];"
            f"[s0]palettegen=max_colors=48:stats_mode=diff[p];"
            f"[s1][p]paletteuse=dither=bayer:bayer_scale=3[out]"
        )
        cmd.extend(
            [
                "-filter_complex",
                filter_complex,
                "-map",
                "[out]",
                "-r",
                "1.5",
                "-loop",
                "0",
                "-f",
                "gif",
                "-threads",
                "1",
                "pipe:1",
            ]
        )
        res = subprocess.run(cmd, capture_output=True, timeout=20, check=True)
        if res.stdout.startswith(b"GIF8") and len(res.stdout) > 128:
            data = res.stdout
    except (subprocess.SubprocessError, OSError):
        data = b""

    if not data:
        import io
        from PIL import Image

        png_res = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-threads",
                "1",
                "-ss",
                "0",
                "-protocol_whitelist",
                "file,pipe",
                "-i",
                str(resolved),
                "-frames:v",
                "1",
                "-vf",
                "scale=160:284:force_original_aspect_ratio=decrease:flags=fast_bilinear",
                "-f",
                "image2pipe",
                "-vcodec",
                "png",
                "pipe:1",
            ],
            capture_output=True,
            timeout=15,
            check=True,
        )
        with Image.open(io.BytesIO(png_res.stdout)) as im:
            pal = im.convert("RGB").convert("P", palette=Image.ADAPTIVE, colors=48)
            buf = io.BytesIO()
            pal.save(buf, format="GIF", optimize=True)
            data = buf.getvalue()

    tmp = cache_dir / f"{cache_key}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        tmp.write_bytes(data)
        os.replace(tmp, cache_file)
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    return data


def _is_local_client(handler) -> bool:
    try:
        client_ip = handler.client_address[0]
        if ip_address(client_ip).is_loopback:
            return True
        return client_ip == handler.connection.getsockname()[0]
    except Exception:
        return False


def _pick_broll_files_windows(initial: str = "") -> list[str]:
    from .win_dialog import pick_files_windows

    return pick_files_windows(
        title="Chọn video B-roll (.MP4, .MOV, .MKV, .WEBM, .AVI, .M4V)",
        filetypes=[
            ("Video B-roll", "*.mp4 *.mov *.mkv *.webm *.avi *.m4v"),
            ("Tất cả tệp", "*.*"),
        ],
        initial_dir=initial,
        timeout_sec=600,
    )


def _pick_broll_folder_windows(initial: str = "") -> str:
    from .win_dialog import pick_folder_windows

    return pick_folder_windows(
        title="Chọn thư mục chứa video B-roll",
        initial_dir=initial,
        timeout_sec=600,
    )


def _expand_explicit_local_paths(raw_paths: list[str]) -> list[str]:
    expanded: list[str] = []
    for raw in raw_paths:
        cleaned = str(raw or "").strip().strip('"').strip("'")
        if not cleaned:
            continue
        cand = Path(cleaned).expanduser()
        if cand.is_dir():
            expanded.extend(str(p) for p in _collect_videos_in_folder(cand))
            if len(expanded) > _MAX_LOCAL_FILES:
                raise ValueError(
                    f"Danh sách mở rộng vượt quá {_MAX_LOCAL_FILES} video; hãy chọn thư mục con nhỏ hơn."
                )
        else:
            expanded.append(str(cand))
    return expanded


def _collect_videos_in_folder(
    folder_path: Path, limit: int = _MAX_LOCAL_FILES
) -> list[Path]:
    root = folder_path.expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Thư mục B-roll không tồn tại.")
    collected: list[Path] = []
    stack: list[Path] = [root]
    while stack:
        current = stack.pop(0)
        try:
            entries = sorted(current.iterdir(), key=lambda p: p.name.casefold())
        except OSError:
            continue
        dirs: list[Path] = []
        for entry in entries:
            name = entry.name
            if name.startswith("."):
                continue
            try:
                if entry.is_dir():
                    dirs.append(entry)
                elif entry.is_file():
                    suffix = entry.suffix.lower()
                    if suffix in _JUNK_SUFFIXES or suffix not in VIDEO_TYPES:
                        continue
                    if entry.stat().st_size > 0:
                        collected.append(entry)
                        if len(collected) > limit:
                            raise ValueError(
                                f"Thư mục có quá {limit} video; hãy chọn thư mục con hoặc chọn theo nhóm file."
                            )
            except OSError:
                continue
        stack = dirs + stack
    if not collected:
        raise ValueError(
            "Không tìm thấy video hợp lệ (.mp4, .mov, .mkv, .webm, .avi, .m4v) trong thư mục đã chọn."
        )
    return collected


def _copy_and_verify_single_pass(
    source: Path, temporary: Path, expected_sha: str, expected_size: int
) -> tuple[float, str, os.stat_result]:
    """Copy source to temporary in 8 MB chunks while computing SHA-256 in a single read pass."""
    copy_started = time.monotonic()
    digest = hashlib.sha256()
    with source.open("rb") as src_stream, temporary.open("wb") as dst_stream:
        while True:
            chunk = src_stream.read(_COPY_BUFFER_BYTES)
            if not chunk:
                break
            digest.update(chunk)
            dst_stream.write(chunk)
        dst_stream.flush()
        os.fsync(dst_stream.fileno())
    copy_seconds = round(time.monotonic() - copy_started, 3)
    return copy_seconds, digest.hexdigest(), temporary.stat()


def _list_local_drives_and_bookmarks(
    last_dir: str = "",
) -> tuple[list[dict], list[dict]]:
    drives: list[dict] = []
    if os.name == "nt":
        import ctypes

        try:
            bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        except Exception:
            bitmask = 0
        for idx in range(26):
            if bitmask & (1 << idx):
                letter = chr(65 + idx)
                root_path = f"{letter}:\\"
                try:
                    if Path(root_path).is_dir():
                        drives.append({"label": f"Ổ {letter}:", "path": root_path})
                except OSError:
                    continue
        if not drives:
            drives = [{"label": "Ổ D:", "path": "D:\\"}, {"label": "Ổ C:", "path": "C:\\"}]
    else:
        drives = [{"label": "Thư mục gốc", "path": "/"}]

    candidates = [
        ("Gần đây", last_dir),
        ("D:\\Bao", r"D:\Bao"),
        ("Videos", str(Path.home() / "Videos")),
        ("Downloads", str(Path.home() / "Downloads")),
        ("Desktop", str(Path.home() / "Desktop")),
    ]
    bookmarks: list[dict] = []
    seen: set[str] = set()
    for label, raw_p in candidates:
        if not raw_p:
            continue
        try:
            p = Path(raw_p).expanduser().resolve(strict=True)
            if not p.is_dir():
                continue
            norm = os.path.normcase(str(p))
            if norm in seen:
                continue
            seen.add(norm)
            bookmarks.append({"label": label, "path": str(p)})
        except OSError:
            continue
    return drives, bookmarks


class SourceUploadInterrupted(ValueError):
    pass


class SourceWorkspace:
    def __init__(self, studio):
        self.studio = studio
        self.folder = studio.store_root / "source_imports"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.diagnostic_lock = threading.Lock()
        self.running: set[str] = set()
        self.import_progress: dict[str, str] = {}
        self.thumbnail_slots = threading.BoundedSemaphore(4)
        self.previews = SourcePreviews.shared(studio.store_root)
        self.local_sources_lock = threading.RLock()
        self.local_registry_path = self.folder / "local_sources_registry.json"
        self.local_sources: dict[str, dict] = self._load_local_registry()
        self.last_local_dir: str = ""
        self.chunk_locks: dict[tuple[str, str], threading.Lock] = {}
        self._video_index_lock = threading.Lock()
        self._video_index: dict[tuple[str, int], list[str]] = {}
        self._video_index_built_at: float = 0.0
        self._video_index_building: bool = False
        self._extra_search_roots: list[str] = []
        if (
            getattr(studio, "mode", "") == "editor-local"
            and "temp" not in str(self.studio.store_root).casefold()
            and not os.environ.get("SUNNY_DISABLE_LOCAL_INDEX_WARMUP")
        ):
            self._start_local_index_warmup()

    def _default_local_search_roots(self) -> list[Path]:
        candidates: list[str] = [
            *self._extra_search_roots,
            self.last_local_dir,
            r"D:\Bao",
            str(Path.home() / "Videos"),
            str(Path.home() / "Downloads"),
            str(Path.home() / "Desktop"),
        ]
        if os.name == "nt":
            import ctypes

            try:
                bitmask = ctypes.windll.kernel32.GetLogicalDrives()
            except Exception:
                bitmask = 0
            sys_drive = (os.environ.get("SystemDrive") or "C:").rstrip("\\/").casefold()
            for idx in range(26):
                if bitmask & (1 << idx):
                    letter = chr(65 + idx)
                    drv = f"{letter}:"
                    if drv.casefold() != sys_drive:
                        candidates.append(f"{drv}\\")
        roots: list[Path] = []
        seen: set[str] = set()
        for raw in candidates:
            if not raw:
                continue
            try:
                p = Path(raw).expanduser().resolve(strict=True)
                if not p.is_dir():
                    continue
                norm = os.path.normcase(str(p))
                if norm not in seen:
                    seen.add(norm)
                    roots.append(p)
            except OSError:
                continue
        return roots

    def _scan_roots_into_index(
        self, roots: list[Path], *, max_dirs: int = 5000, max_seconds: float = 15.0
    ) -> dict[tuple[str, int], list[str]]:
        deadline = time.monotonic() + max_seconds
        index: dict[tuple[str, int], list[str]] = {}
        queue: deque[Path] = deque(roots)
        visited_dirs: set[str] = set()
        dirs_scanned = 0
        while queue and dirs_scanned < max_dirs and time.monotonic() < deadline:
            cur = queue.popleft()
            norm_cur = os.path.normcase(str(cur))
            if norm_cur in visited_dirs:
                continue
            visited_dirs.add(norm_cur)
            dirs_scanned += 1
            try:
                with os.scandir(cur) as it:
                    for entry in it:
                        name = entry.name
                        if name.startswith("."):
                            continue
                        low_name = name.casefold()
                        try:
                            if entry.is_dir(follow_symlinks=False):
                                if low_name not in _SKIP_INDEX_DIRS:
                                    queue.append(Path(entry.path))
                            elif entry.is_file(follow_symlinks=False):
                                suffix = Path(name).suffix.lower()
                                if suffix in _JUNK_SUFFIXES or suffix not in VIDEO_TYPES:
                                    continue
                                st = entry.stat(follow_symlinks=False)
                                if 0 < st.st_size <= _MAX_FILE_BYTES:
                                    index.setdefault((low_name, st.st_size), []).append(
                                        entry.path
                                    )
                        except OSError:
                            continue
            except OSError:
                continue
        return index

    def _refresh_video_index(self, roots: list[Path] | None = None) -> None:
        with self._video_index_lock:
            if self._video_index_building:
                return
            self._video_index_building = True
        try:
            target_roots = roots if roots is not None else self._default_local_search_roots()
            built = self._scan_roots_into_index(target_roots)
            with self._video_index_lock:
                self._video_index = built
                self._video_index_built_at = time.monotonic()
        finally:
            with self._video_index_lock:
                self._video_index_building = False

    def _start_local_index_warmup(self) -> None:
        threading.Thread(target=self._refresh_video_index, daemon=True).start()

    def resolve_local_descriptors(
        self,
        project,
        descriptors: list[dict],
        *,
        extra_roots: list[str] | None = None,
    ) -> dict:
        if (
            not isinstance(descriptors, list)
            or not 0 < len(descriptors) <= _MAX_LOCAL_FILES
        ):
            raise ValueError(
                f"Danh sách nhận diện cần từ 1 đến {_MAX_LOCAL_FILES} video."
            )

        hot_dirs: list[Path] = []
        seen_hot: set[str] = set()

        def _push_hot(p: Path, *, front: bool = False) -> None:
            try:
                rp = p.resolve(strict=True)
                if not rp.is_dir():
                    return
                norm = os.path.normcase(str(rp))
                if norm in seen_hot:
                    if front:
                        hot_dirs[:] = [rp, *[d for d in hot_dirs if os.path.normcase(str(d)) != norm]]
                    return
                seen_hot.add(norm)
                if front:
                    hot_dirs.insert(0, rp)
                else:
                    hot_dirs.append(rp)
            except OSError:
                pass

        explicit_search_roots: list[Path] = []
        for raw_root in [*(extra_roots or []), *self._extra_search_roots]:
            if raw_root:
                try:
                    rp = Path(str(raw_root)).expanduser().resolve(strict=True)
                    if rp.is_dir():
                        explicit_search_roots.append(rp)
                        _push_hot(rp)
                except OSError:
                    continue

        if self.last_local_dir:
            _push_hot(Path(self.last_local_dir))
        with self.local_sources_lock:
            for entry in reversed(list(self.local_sources.values())[-20:]):
                p_str = entry.get("path")
                if p_str:
                    _push_hot(Path(p_str).parent)
                    if len(hot_dirs) >= 12:
                        break
        for default_dir in (
            r"D:\Bao",
            str(Path.home() / "Videos"),
            str(Path.home() / "Downloads"),
            str(Path.home() / "Desktop"),
        ):
            if default_dir:
                _push_hot(Path(default_dir))

        def _verify(cand: Path, size_bytes: int, sample_hash: str) -> bool:
            try:
                if not cand.is_file():
                    return False
                st = cand.stat()
                if st.st_size != size_bytes:
                    return False
                return _sample_head_tail_hash(cand) == sample_hash
            except OSError:
                return False

        parsed_descs: list[tuple[int, str, int, str, str]] = []
        for idx, desc in enumerate(descriptors):
            if not isinstance(desc, dict):
                raise ValueError("Thông tin nhận diện video chưa hợp lệ.")
            name = str(desc.get("name") or "").strip()
            size_bytes = desc.get("size_bytes")
            sample_hash = str(desc.get("sample_hash") or "").strip().lower()
            rel_path = str(desc.get("relative_path") or "").strip().replace("\\", "/")
            if (
                not name
                or Path(name).name != name
                or Path(name).suffix.lower() not in VIDEO_TYPES
                or type(size_bytes) is not int
                or not 0 < size_bytes <= _MAX_FILE_BYTES
                or not re.fullmatch(r"[a-f0-9]{64}", sample_hash)
            ):
                raise ValueError(f"Thông tin tệp video chưa hợp lệ: {name or idx}")
            parsed_descs.append((idx, name, size_bytes, sample_hash, rel_path))

        matched_by_idx: dict[int, str] = {}

        def _try_match_batch(indices: list[int], *, use_index: bool) -> list[int]:
            still_missing: list[int] = []
            if use_index:
                with self._video_index_lock:
                    idx_snapshot = self._video_index
            else:
                idx_snapshot = {}
            for idx in indices:
                _, name, size_bytes, sample_hash, rel_path = parsed_descs[idx]
                found_path: Path | None = None
                # Tier 1: hot_dirs (includes sibling dir of earlier matched files in same batch!)
                for hdir in hot_dirs:
                    cand = hdir / name
                    if _verify(cand, size_bytes, sample_hash):
                        found_path = cand
                        break
                    if rel_path:
                        rel_parts = [p for p in rel_path.split("/") if p and p not in {".", ".."}]
                        if rel_parts:
                            cand2 = hdir.joinpath(*rel_parts)
                            if _verify(cand2, size_bytes, sample_hash):
                                found_path = cand2
                                break
                            cand3 = hdir.parent.joinpath(*rel_parts)
                            if _verify(cand3, size_bytes, sample_hash):
                                found_path = cand3
                                break
                # Tier 2: in-memory video index by (filename, size_bytes) + 64KB SHA-256 verify
                if found_path is None and use_index:
                    for raw_cand in idx_snapshot.get((name.casefold(), size_bytes), ()):
                        cand = Path(raw_cand)
                        if _verify(cand, size_bytes, sample_hash):
                            found_path = cand
                            break
                if found_path is not None:
                    matched_by_idx[idx] = str(found_path.resolve())
                    _push_hot(found_path.parent, front=True)
                else:
                    still_missing.append(idx)
            return still_missing

        pending = _try_match_batch(list(range(len(parsed_descs))), use_index=True)
        if pending:
            # Refresh targeted roots once on miss
            if explicit_search_roots:
                extra_idx = self._scan_roots_into_index(explicit_search_roots)
                for idx in list(pending):
                    _, name, size_bytes, sample_hash, _ = parsed_descs[idx]
                    for raw_cand in extra_idx.get((name.casefold(), size_bytes), ()):
                        cand = Path(raw_cand)
                        if _verify(cand, size_bytes, sample_hash):
                            matched_by_idx[idx] = str(cand.resolve())
                            _push_hot(cand.parent, front=True)
                            pending.remove(idx)
                            break
            elif time.monotonic() - self._video_index_built_at > 5.0:
                self._refresh_video_index()
                pending = _try_match_batch(pending, use_index=True)

        matched_paths = [
            matched_by_idx[idx] for idx in sorted(matched_by_idx.keys())
        ]
        unmatched_indices = sorted(pending)
        if matched_paths:
            scanned = self.scan_local_paths(project, matched_paths)
        else:
            scanned = {
                "items": [],
                "scan_seconds": 0.0,
                "total_bytes": 0,
                "reused_count": 0,
                "new_count": 0,
            }
        return {
            "ok": True,
            "matched_count": len(matched_paths),
            "unmatched_indices": unmatched_indices,
            **scanned,
        }

    def _load_local_registry(self) -> dict[str, dict]:
        try:
            if self.local_registry_path.is_file():
                raw = json.loads(self.local_registry_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    valid: dict[str, dict] = {}
                    for k, v in raw.items():
                        if (
                            isinstance(k, str)
                            and re.fullmatch(r"[a-f0-9]{64}", k)
                            and isinstance(v, dict)
                            and isinstance(v.get("path"), str)
                        ):
                            valid[k] = v
                    return valid
        except (OSError, ValueError):
            pass
        return {}

    def _save_local_registry(self) -> None:
        with self.local_sources_lock:
            items = list(self.local_sources.items())
            if len(items) > 2000:
                items = items[-2000:]
                self.local_sources = dict(items)
            payload = json.dumps(self.local_sources, ensure_ascii=False)
            tmp = self.local_registry_path.with_suffix(".tmp")
            try:
                tmp.write_text(payload, encoding="utf-8")
                tmp.replace(self.local_registry_path)
            except OSError:
                tmp.unlink(missing_ok=True)

    def _local_source_entry(
        self, sha: str, expected_size: int | None = None
    ) -> dict | None:
        if not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{64}", sha):
            return None
        with self.local_sources_lock:
            entry = self.local_sources.get(sha)
            if not entry:
                return None
            entry_copy = dict(entry)
        try:
            p = Path(entry_copy["path"]).resolve(strict=True)
            if not p.is_file():
                return None
            st = p.stat()
        except OSError:
            return None
        if st.st_size != entry_copy.get("size_bytes"):
            return None
        if st.st_mtime_ns != entry_copy.get("mtime_ns"):
            return None
        if expected_size is not None and st.st_size != expected_size:
            return None
        entry_copy["resolved_path"] = p
        return entry_copy

    def scan_local_paths(self, project, raw_paths: list[str]) -> dict:
        if (
            not isinstance(raw_paths, list)
            or not 0 < len(raw_paths) <= _MAX_LOCAL_FILES
            or any(not isinstance(item, str) or not item.strip() for item in raw_paths)
        ):
            raise ValueError(
                f"Danh sách video cần từ 1 đến {_MAX_LOCAL_FILES} đường dẫn hợp lệ."
            )
        started = time.monotonic()
        resolved_targets: list[tuple[Path, os.stat_result]] = []
        seen_paths: set[str] = set()
        for raw in raw_paths:
            cleaned = raw.strip().strip('"')
            try:
                p = Path(cleaned).expanduser().resolve(strict=True)
            except OSError as exc:
                raise ValueError(f"Không đọc được tệp trên máy: {cleaned}") from exc
            if not p.is_file():
                raise ValueError(f"Đường dẫn không phải tệp video: {p.name}")
            if (
                Path(p.name).name != p.name
                or p.suffix.lower() not in VIDEO_TYPES
                or any(c in p.name for c in '<>:"/\\|?*\x00')
            ):
                raise ValueError(f"Tên hoặc định dạng video chưa hợp lệ: {p.name}")
            st = p.stat()
            if not 0 < st.st_size <= _MAX_FILE_BYTES:
                raise ValueError(f"Video cần có dung lượng dương và tối đa 8 GB: {p.name}")
            norm = os.path.normcase(str(p))
            if norm in seen_paths:
                continue
            seen_paths.add(norm)
            resolved_targets.append((p, st))

        self.last_local_dir = str(resolved_targets[0][0].parent)
        catalog, stock = self.ensure(project)
        existing_by_sha = {i["sha256"]: i for i in stock["items"]}

        with self.local_sources_lock:
            known_by_path_stamp = {
                (
                    os.path.normcase(str(entry["path"])),
                    entry.get("size_bytes"),
                    entry.get("mtime_ns"),
                ): (sha, dict(entry))
                for sha, entry in self.local_sources.items()
                if entry.get("path")
            }

        def _inspect_local(target: tuple[Path, os.stat_result]) -> dict:
            p, st = target
            stamp_key = (os.path.normcase(str(p)), st.st_size, st.st_mtime_ns)
            cached = known_by_path_stamp.get(stamp_key)
            if cached:
                sha, cached_entry = cached
                existing = existing_by_sha.get(sha)
                if existing:
                    return {
                        "path": p,
                        "st": st,
                        "sha": sha,
                        "duration_us": existing["duration_us"],
                        "width": existing.get("width", 0),
                        "height": existing.get("height", 0),
                    }
                if cached_entry.get("duration_us", 0) > 0:
                    return {
                        "path": p,
                        "st": st,
                        "sha": sha,
                        "duration_us": cached_entry["duration_us"],
                        "width": cached_entry.get("width", 0),
                        "height": cached_entry.get("height", 0),
                    }

            sha = file_hash(p)
            existing = existing_by_sha.get(sha)
            if existing:
                return {
                    "path": p,
                    "st": st,
                    "sha": sha,
                    "duration_us": existing["duration_us"],
                    "width": existing.get("width", 0),
                    "height": existing.get("height", 0),
                }
            media = probe_media(p)
            if not media.width or not media.height or media.duration_us <= 0:
                raise ValueError(
                    f"Video thiếu luồng hình hợp lệ hoặc thời lượng: {p.name}"
                )
            return {
                "path": p,
                "st": st,
                "sha": sha,
                "duration_us": media.duration_us,
                "width": media.width,
                "height": media.height,
            }

        workers = min(8, max(1, len(resolved_targets)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            inspected = list(pool.map(_inspect_local, resolved_targets))

        deduped: list[dict] = []
        seen_shas: set[str] = set()
        now_str = now()
        with self.local_sources_lock:
            for item in inspected:
                sha = item["sha"]
                if sha in seen_shas:
                    continue
                seen_shas.add(sha)
                deduped.append(item)
                self.local_sources[sha] = {
                    "path": str(item["path"]),
                    "file_name": item["path"].name,
                    "size_bytes": item["st"].st_size,
                    "mtime_ns": item["st"].st_mtime_ns,
                    "duration_us": item["duration_us"],
                    "width": item["width"],
                    "height": item["height"],
                    "updated_at": now_str,
                }
        self._save_local_registry()

        out_items: list[dict] = []
        with catalog.read():
            for item in deduped:
                sha = item["sha"]
                existing = existing_by_sha.get(sha)
                if existing and existing.get("identity_state") != "missing_file":
                    out_items.append(
                        self.view(project, existing, catalog)
                        | {"existing": True, "local_ready": True}
                    )
                else:
                    q = urlencode(
                        {"project_root": str(project.root), "source_hash": sha}
                    )
                    out_items.append(
                        {
                            "sha256": sha,
                            "file_name": item["path"].name,
                            "size_bytes": item["st"].st_size,
                            "duration_us": item["duration_us"],
                            "width": item["width"],
                            "height": item["height"],
                            "existing": False,
                            "local_ready": True,
                            "revision": existing.get("identity_revision", 0)
                            if existing
                            else 0,
                            "state": "new",
                            "metadata": {
                                "variant_ids": [],
                                "attributes": {},
                                "actions": [],
                                "sku_id": "",
                                "segments": [],
                                "note": "",
                            },
                            "suggested_sku_ids": [],
                            "path": str(item["path"]),
                            "thumbnail_url": "/api/editor/sources/local-thumbnail?" + q,
                            "preview_gif_url": "/api/editor/sources/local-preview-gif?" + q,
                            "media_url": "/api/editor/sources/local-media?" + q,
                            "affected_contents": [],
                        }
                    )

        return {
            "items": out_items,
            "scan_seconds": round(time.monotonic() - started, 3),
            "total_bytes": sum(i["size_bytes"] for i in out_items),
            "reused_count": sum(1 for i in out_items if i["existing"]),
            "new_count": sum(1 for i in out_items if not i["existing"]),
        }

    def project(self, root=""):
        project = ProjectT(root or self.studio.default_project_root)
        SourceCatalog(project, self.studio.store_root)
        return project

    def ensure(self, project, index=None):
        catalog = SourceCatalog(project, self.studio.store_root)
        if index is None:
            index = (
                json.loads(project.metadata_index_path.read_text(encoding="utf-8"))
                if project.metadata_index_path.is_file()
                else {"items": []}
            )
        with catalog.transaction():
            stock = legacy_inventory(project, index)
            catalog.migrate(stock)
            return catalog, catalog.overlay(stock)

    def view(self, project, item, catalog):
        query = urlencode(
            {"project_root": str(project.root), "source_hash": item["sha256"]}
        )
        return {
            "sha256": item["sha256"],
            "file_name": item["file_name"],
            "size_bytes": (item.get("file_stamp") or [0])[0],
            "duration_us": item["duration_us"],
            "width": item.get("width", 0),
            "height": item.get("height", 0),
            "revision": item.get("identity_revision", 0),
            "state": item["identity_state"],
            "metadata": item.get("metadata") or label_metadata(item.get("identity")),
            "suggested_sku_ids": item.get("catalog_sku_ids", []),
            "path": item.get("path", "") if self.studio.mode == "editor-local" else "",
            "thumbnail_url": "/api/editor/sources/thumbnail?" + query,
            "preview_gif_url": "/api/editor/sources/preview-gif?" + query,
            "media_url": "/api/editor/product-scope/media?" + query,
            "affected_contents": catalog.affected(item["sha256"]),
        }

    def browse_local_dir(self, raw_dir: str = "") -> dict:
        cleaned = str(raw_dir or "").strip().strip('"').strip("'")
        if not cleaned:
            for cand in (
                self.last_local_dir,
                r"D:\Bao",
                str(Path.home() / "Desktop"),
                str(Path.home()),
            ):
                if cand and Path(cand).is_dir():
                    cleaned = cand
                    break
        try:
            target = Path(cleaned).expanduser().resolve(strict=True)
        except OSError as exc:
            raise ValueError(f"Không tìm thấy đường dẫn trên máy: {cleaned}") from exc
        preselect_file = ""
        if target.is_file():
            preselect_file = str(target)
            target = target.parent
        if not target.is_dir():
            raise ValueError(f"Đường dẫn không phải thư mục hợp lệ: {cleaned}")
        self.last_local_dir = str(target)

        ignored_dirs = {"$recycle.bin", "system volume information", "$winreagent"}
        folders: list[dict] = []
        videos: list[dict] = []
        try:
            with os.scandir(target) as it:
                entries = list(it)
        except OSError as exc:
            raise ValueError(f"Không mở được thư mục {target}: {exc}") from exc

        for entry in entries:
            name = entry.name
            if name.startswith(".") or name.casefold() in ignored_dirs:
                continue
            try:
                if entry.is_dir(follow_symlinks=False):
                    st = entry.stat(follow_symlinks=False)
                    folders.append(
                        {
                            "name": name,
                            "path": entry.path,
                            "mtime_ms": int(st.st_mtime * 1000),
                        }
                    )
                elif entry.is_file(follow_symlinks=False):
                    suffix = Path(name).suffix.lower()
                    if suffix in _JUNK_SUFFIXES or suffix not in VIDEO_TYPES:
                        continue
                    st = entry.stat(follow_symlinks=False)
                    if 0 < st.st_size <= _MAX_FILE_BYTES:
                        videos.append(
                            {
                                "name": name,
                                "path": entry.path,
                                "ext": suffix.lstrip(".").upper(),
                                "size_bytes": st.st_size,
                                "mtime_ms": int(st.st_mtime * 1000),
                                "preview_gif_url": "/api/editor/sources/local-preview-gif?"
                                + urlencode({"path": entry.path}),
                            }
                        )
            except OSError:
                continue

        folders.sort(key=lambda f: f["name"].casefold())
        videos.sort(key=lambda v: v["name"].casefold())
        folders = folders[:500]
        videos = videos[:1000]

        breadcrumbs: list[dict] = []
        anchor = target.anchor
        if anchor:
            acc = Path(anchor)
            breadcrumbs.append({"label": anchor.rstrip("\\/") or anchor, "path": str(acc)})
            for part in target.parts[1:]:
                acc = acc / part
                breadcrumbs.append({"label": part, "path": str(acc)})
        else:
            breadcrumbs.append({"label": str(target), "path": str(target)})

        drives, bookmarks = _list_local_drives_and_bookmarks(self.last_local_dir)
        parent_path = str(target.parent) if target.parent != target else ""
        return {
            "ok": True,
            "current_dir": str(target),
            "parent_path": parent_path,
            "breadcrumbs": breadcrumbs,
            "drives": drives,
            "bookmarks": bookmarks,
            "folders": folders,
            "videos": videos,
            "preselect_file": preselect_file,
        }

    def state(self, project, stock=None):
        catalog = SourceCatalog(project, self.studio.store_root)
        if stock is None:
            catalog, stock = self.ensure(project)
        with catalog.read():
            return {
                "schema_version": 2,
                "revision": stock["revision"],
                "items": [self.view(project, i, catalog) for i in stock["items"]],
                "summary": catalog.summary(stock),
                "terms": catalog.records("terms"),
                "products": project.skus(include_archived=True),
                "links": {r["content_id"]: r for r in catalog.records("links")},
            }

    def lookup(self, project, hashes):
        if (
            not isinstance(hashes, list)
            or len(hashes) > 500
            or any(
                not isinstance(h, str) or not re.fullmatch(r"[a-f0-9]{64}", h)
                for h in hashes
            )
        ):
            raise ValueError("Danh sách mã video chưa hợp lệ.")
        catalog, stock = self.ensure(project)
        wanted = set(hashes)
        with catalog.read():
            return {
                "ok": True,
                "items": [
                    self.view(project, i, catalog)
                    for i in stock["items"]
                    if i["sha256"] in wanted
                ],
            }

    def library_snapshot(self, project, content_id):
        from .product_scope import ProductScopeStore
        from .scene_candidates import ScopeSnapshot

        catalog = SourceCatalog(project, self.studio.store_root)
        with catalog.snapshot_read() as shared:
            packet = project.content(content_id)
            stock = catalog.overlay({"items": []})
            stock.update(
                catalog_revision=shared["shared_revision"],
                catalog_fingerprint=shared["snapshot_fingerprint"],
                content_id=content_id,
                content_audio_hash=packet.get("audio_hash", ""),
                content_duration_us=packet.get("duration_us", 0),
            )
            status = ProductScopeStore(project).intent(
                content_id, packet["script_hash"]
            )
            snapshot = ScopeSnapshot(
                stock, status, packet["script"], packet["script_hash"]
            )
            if project.content(content_id)["script_hash"] != snapshot.script_hash:
                raise CatalogConflict(
                    "Kịch bản vừa đổi; tải lại bài trước khi chọn video."
                )
            return snapshot

    def prepare(self, project, raw):
        command = ImportCommand.model_validate(raw)
        catalog, stock = self.ensure(project)
        with catalog.read():
            packet = project.content(command.content_id)
            if packet["script_hash"] != command.script_hash:
                raise CatalogConflict(
                    "Kịch bản đã đổi; mở lại bài trước khi gửi nguồn."
                )
            if command.primary_sku_id not in {s["sku_id"] for s in project.skus()}:
                raise ValueError("Chọn sản phẩm chính đang sử dụng của bài.")
            intent = catalog.record("intents", command.content_id)
            links = catalog.record("links", command.content_id)
            if (intent or {}).get(
                "revision", 0
            ) != command.expected_intent_revision or (links or {}).get(
                "revision", 0
            ) != command.expected_links_revision:
                raise CatalogConflict(
                    "Sản phẩm hoặc giỏ nguồn của bài đã đổi ở máy khác."
                )
            existing = {i["sha256"]: i for i in stock["items"]}
            for item in command.items:
                if (
                    Path(item.file_name).name != item.file_name
                    or Path(item.file_name).suffix.lower() not in VIDEO_TYPES
                    or any(c in item.file_name for c in '<>:"/\\|?*\x00')
                ):
                    raise ValueError("Tên và định dạng video chưa hợp lệ.")
                previous = existing.get(item.sha256)
                if previous:
                    if previous["identity_state"] == "missing_file":
                        raise ValueError(
                            "Tệp đã đăng ký nhưng thiếu trên NAS; cần phục hồi tệp trước khi dùng lại."
                        )
                    if previous["identity_revision"] != item.expected_revision:
                        raise CatalogConflict(
                            "Nhãn video đã đổi; kiểm tra lại bản hiện tại."
                        )
                    if item.decision == "new":
                        raise CatalogConflict(
                            "Video vừa được thêm từ máy khác. Dùng lại bản hiện có."
                        )
                    if (
                        previous.get("file_stamp")
                        and previous["file_stamp"][0] != item.size_bytes
                    ):
                        raise ValueError("Kích thước video không khớp bản đã đăng ký.")
                    old = label_metadata(previous.get("identity"))
                    incoming = item.metadata.model_dump()
                    if item.decision == "keep" and (
                        previous["identity_state"]
                        not in {"confirmed", "catalog_confirmed"}
                        or incoming != old
                    ):
                        raise ValueError(
                            "Video chưa có nhãn xác nhận hoặc nhãn đã sửa: chọn cập nhật và xác nhận thay đổi."
                        )
                    if item.decision == "update" and not item.confirm_update:
                        raise ValueError(
                            "Xác nhận trước khi sửa nhãn video trong kho chung."
                        )
                    if item.decision != "keep":
                        catalog.validate_metadata(incoming, previous["duration_us"])
                elif item.decision != "new" or item.expected_revision:
                    raise CatalogConflict(
                        "Chưa có video này trong kho. Chọn tệp gốc để gửi lên."
                    )
                else:
                    end = max((s.end_us for s in item.metadata.segments), default=1)
                    catalog.validate_metadata(item.metadata.model_dump(), end)
        data = {
            "id": uuid4().hex,
            "created_at": now(),
            "updated_at": now(),
            "status": "prepared",
            "phase": "Đã phân loại · chờ chuyển tệp",
            "command": command.model_dump(),
            "existing_hashes": list(set(existing) & {i.sha256 for i in command.items}),
            "result": None,
            "error": "",
        }
        catalog.put_import(data)
        return self.import_state(project, data["id"])

    def part(self, key, sha):
        if not re.fullmatch(r"[a-f0-9]{32}", key) or not re.fullmatch(
            r"[a-f0-9]{64}", sha
        ):
            raise ValueError("Mã tải lên chưa hợp lệ.")
        folder = self.folder / key
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / (sha + ".part")
        if not target.resolve().is_relative_to(self.folder.resolve()):
            raise ValueError("Đường dẫn tải lên chưa hợp lệ.")
        return target

    def import_state(self, project, key):
        catalog = SourceCatalog(project, self.studio.store_root)
        with self.lock:
            data = catalog.get_import(key)
            if data["status"] == "committing" and key not in self.running:
                data.update(
                    status="failed",
                    error="Máy chủ đã khởi động lại; bấm tiếp tục để kiểm tra và hoàn tất lô.",
                )
                catalog.put_import(data)
            if data["status"] == "committing" and key in self.import_progress:
                data["phase"] = self.import_progress[key]
        files_state = []
        existing_hashes = set(data.get("existing_hashes") or [])
        for i in data["command"]["items"]:
            sha = i["sha256"]
            is_existing = sha in existing_hashes
            local_entry = (
                None if is_existing else self._local_source_entry(sha, i["size_bytes"])
            )
            part_file = self.part(key, sha)
            received = (
                i["size_bytes"]
                if (is_existing or local_entry is not None)
                else (part_file.stat().st_size if part_file.is_file() else 0)
            )
            files_state.append(
                {
                    "sha256": sha,
                    "size_bytes": i["size_bytes"],
                    "existing": is_existing,
                    "local_staged": bool(local_entry is not None),
                    "received": received,
                }
            )
        return {
            "ok": True,
            **{
                k: data.get(k)
                for k in ("id", "status", "phase", "result", "error", "timings")
            },
            "files": files_state,
        }

    def receive(self, handler, project, key, sha, offset):
        length = int(handler.headers.get("Content-Length", "0"))
        with self.lock:
            data = SourceCatalog(project, self.studio.store_root).get_import(key)
            item = next(
                (i for i in data["command"]["items"] if i["sha256"] == sha), None
            )
            if (
                not item
                or sha in data["existing_hashes"]
                or data["status"] not in {"prepared", "failed"}
                or not 0 < length <= 4 * 1024**2
            ):
                raise ValueError("Phần tải lên không thuộc lô đang chờ hoặc vượt 4 MB.")
            target = self.part(key, sha)
            file_lock = self.chunk_locks.setdefault((key, sha), threading.Lock())
        with file_lock:
            current = target.stat().st_size if target.is_file() else 0
            if current != offset or current + length > item["size_bytes"]:
                raise CatalogConflict(
                    "Vị trí tải đã thay đổi; lấy lại tiến độ để tiếp tục."
                )
            handler.connection.settimeout(30)
            left = length
            with target.open("ab") as stream:
                while left:
                    block = handler.rfile.read(min(1024**2, left))
                    if not block:
                        raise SourceUploadInterrupted(
                            "Kết nối tải bị gián đoạn; phần đã nhận được giữ lại."
                        )
                    stream.write(block)
                    left -= len(block)
        return {"ok": True, "received": current + length}

    def start_commit(self, project, key):
        catalog = SourceCatalog(project, self.studio.store_root)
        with self.lock:
            data = catalog.get_import(key)
            if data["status"] == "committed" or key in self.running:
                return self.import_state(project, key)
            for item in data["command"]["items"]:
                if item["sha256"] not in data["existing_hashes"]:
                    if (
                        self._local_source_entry(item["sha256"], item["size_bytes"])
                        is not None
                    ):
                        continue
                    target = self.part(key, item["sha256"])
                    if (
                        not target.is_file()
                        or target.stat().st_size != item["size_bytes"]
                    ):
                        raise ValueError(
                            "Chưa chuyển đủ các tệp mới. Tiếp tục tải trước khi ghi NAS."
                        )
            data.update(
                status="committing",
                error="",
                phase="Đang xác minh nội dung và ghi NAS",
                updated_at=now(),
            )
            catalog.put_import(data)
            self.running.add(key)
            threading.Thread(
                target=self._commit, args=(project, key), daemon=True
            ).start()
        return self.import_state(project, key)

    def _set_import_phase(self, data: dict, phase: str) -> None:
        data.update(phase=phase, updated_at=now())
        with self.lock:
            self.import_progress[data["id"]] = phase

    def _finish_import_backup(self, catalog, data: dict) -> None:
        started = time.monotonic()
        error = ""
        for attempt in range(1, 4):
            try:
                state = catalog.mirror()
            except CatalogConflict as exc:
                error = str(exc)
                break
            except (OSError, ValueError, sqlite3.Error) as exc:
                error = str(exc)
            else:
                if state == "ready":
                    data["result"]["nas_metadata_backup"] = "ready"
                    break
                error = "Bản sao metadata đang chờ kết nối hoặc khóa NAS."
            if attempt < 3:
                time.sleep(0.5 * 2 ** (attempt - 1))
        timings = data.setdefault("timings", {})
        timings["backup_seconds"] = round(time.monotonic() - started, 3)
        timings["backup_attempts"] = attempt
        if data["result"]["nas_metadata_backup"] == "ready":
            data["result"].pop("nas_metadata_backup_error", None)
        else:
            data["result"]["nas_metadata_backup_error"] = error
        try:
            catalog.put_import(data)
        except (OSError, sqlite3.Error):
            pass

    def _commit(self, project, key):
        catalog = SourceCatalog(project, self.studio.store_root)
        data = catalog.get_import(key)
        started = time.monotonic()
        timings = {"files": []}
        data["timings"] = timings
        try:
            command = ImportCommand.model_validate(data["command"])
            lock_started = time.monotonic()
            with workflow_lock(project.root):
                timings["workflow_wait_seconds"] = round(
                    time.monotonic() - lock_started, 3
                )
                packet = project.content(command.content_id)
                if packet["script_hash"] != command.script_hash:
                    raise CatalogConflict(
                        "Kịch bản đã đổi. Giữ tệp đã chuyển và phân loại lại theo bản mới."
                    )
                catalog_started = time.monotonic()
                with catalog.read():
                    timings["catalog_load_seconds"] = round(
                        time.monotonic() - catalog_started, 3
                    )
                    assets = catalog.assets()
                from concurrent.futures import ThreadPoolExecutor

                total_items = len(command.items)
                done_counter = [0]
                counter_lock = threading.Lock()

                def _prepare_one(item):
                    item_started = time.monotonic()
                    item_timings = {
                        "file_name": item.file_name,
                        "bytes": item.size_bytes,
                        "probe_seconds": 0,
                        "copy_seconds": 0,
                        "verify_seconds": 0,
                        "local_zero_upload": False,
                    }
                    if item.sha256 in assets:
                        asset = dict(assets[item.sha256])
                        asset_path = Path(asset["path"])
                        verify_started = time.monotonic()
                        try:
                            st = asset_path.stat()
                        except OSError as exc:
                            raise ValueError(
                                "Tệp đã đăng ký nhưng thiếu trên NAS; cần phục hồi tệp trước khi dùng lại."
                            ) from exc
                        stamp = asset.get("file_stamp")
                        stamp_ok = (
                            isinstance(stamp, list)
                            and len(stamp) == 2
                            and stamp[0] == st.st_size == item.size_bytes
                            and stamp[1] == st.st_mtime_ns
                        )
                        stem_ok = (
                            stamp is None
                            and asset_path.stem.lower() == item.sha256
                            and st.st_size == item.size_bytes
                        )
                        if not (stamp_ok or stem_ok):
                            if file_hash(asset_path) != item.sha256:
                                raise ValueError(
                                    "Nội dung tệp NAS đã đổi; không dùng nhầm bản khác."
                                )
                        asset["file_stamp"] = [st.st_size, st.st_mtime_ns]
                        item_timings["verify_seconds"] = round(
                            time.monotonic() - verify_started, 3
                        )
                    else:
                        local_entry = self._local_source_entry(
                            item.sha256, item.size_bytes
                        )
                        from_local = local_entry is not None
                        item_timings["local_zero_upload"] = from_local
                        source = (
                            local_entry["resolved_path"]
                            if from_local
                            else self.part(key, item.sha256)
                        )
                        probe_started = time.monotonic()
                        media = probe_media(source)
                        item_timings["probe_seconds"] = round(
                            time.monotonic() - probe_started, 3
                        )
                        if media.sha256 != item.sha256:
                            if not from_local:
                                source.unlink(missing_ok=True)
                            raise ValueError(
                                "Mã nội dung không khớp. Phần tải hỏng đã được bỏ; chọn lại tệp để tiếp tục."
                            )
                        if (
                            not media.width
                            or not media.height
                            or media.duration_us <= 0
                        ):
                            raise ValueError(
                                "Video nhận được không khớp mã nội dung hoặc thiếu luồng hình hợp lệ."
                            )
                        catalog.validate_metadata(
                            item.metadata.model_dump(), media.duration_us
                        )
                        folder = project.within(
                            "01_NGUỒN", "BROLL", "_ASSETS", item.sha256[:2]
                        )
                        folder.mkdir(parents=True, exist_ok=True)
                        target = folder / (
                            item.sha256 + Path(item.file_name).suffix.lower()
                        )
                        if target.exists():
                            verify_started = time.monotonic()
                            t_st = target.stat()
                            if (
                                t_st.st_size != item.size_bytes
                                or file_hash(target) != item.sha256
                            ):
                                raise ValueError(
                                    "Tệp đích có nội dung khác; giữ nguyên tệp để đối soát."
                                )
                            item_timings["verify_seconds"] = round(
                                time.monotonic() - verify_started, 3
                            )
                        else:
                            if source.resolve() != target.resolve():
                                temporary = folder / (
                                    item.sha256 + "." + key + ".incoming"
                                )
                                (
                                    copy_seconds,
                                    actual_sha,
                                    dest_stat,
                                ) = _copy_and_verify_single_pass(
                                    source, temporary, item.sha256, item.size_bytes
                                )
                                item_timings["copy_seconds"] = copy_seconds
                                if actual_sha != item.sha256:
                                    temporary.unlink(missing_ok=True)
                                    if not from_local:
                                        source.unlink(missing_ok=True)
                                    raise ValueError(
                                        "Mã nội dung không khớp. Phần tải hỏng đã được bỏ; chọn lại tệp để tiếp tục."
                                    )
                                if dest_stat.st_size != item.size_bytes:
                                    temporary.unlink(missing_ok=True)
                                    raise ValueError(
                                        "Bản sao NAS chưa khớp; lô chưa được công bố."
                                    )
                                temporary.replace(target)
                        final_st = target.stat()
                        asset = media.model_dump() | {
                            "path": str(target),
                            "file_name": item.file_name,
                            "relative_path": str(target.relative_to(project.broll)),
                            "asset_id": "BR_" + item.sha256[:16],
                            "shoot_date": packet["production_date"],
                            "uploaded_at": now(),
                            "file_stamp": [final_st.st_size, final_st.st_mtime_ns],
                        }
                    if item.sha256 in assets and item.decision != "keep":
                        catalog.validate_metadata(
                            item.metadata.model_dump(), asset["duration_us"]
                        )
                    item_timings["total_seconds"] = round(
                        time.monotonic() - item_started, 3
                    )
                    with counter_lock:
                        done_counter[0] += 1
                        cur_done = done_counter[0]
                    self._set_import_phase(
                        data,
                        f"Đang xác minh và ghi nguồn {cur_done}/{total_items}",
                    )
                    return item, asset, item_timings

                workers = min(4, max(1, total_items))
                self._set_import_phase(
                    data,
                    f"Đang xác minh và ghi nguồn 0/{total_items} ({workers} luồng song song)",
                )
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    results = list(pool.map(_prepare_one, command.items))
                prepared = [(it, ass) for it, ass, _ in results]
                timings["files"].extend(tm for _, _, tm in results)
                changed = []
                self._set_import_phase(
                    data, "Đã xác minh video · đang lưu phân loại và giỏ nguồn lên NAS"
                )
                metadata_started = time.monotonic()
                with catalog.transaction() as c:
                    current_intent = catalog.record("intents", command.content_id, c)
                    current_links = catalog.record("links", command.content_id, c)
                    if (current_intent or {}).get(
                        "revision", 0
                    ) != command.expected_intent_revision or (current_links or {}).get(
                        "revision", 0
                    ) != command.expected_links_revision:
                        raise CatalogConflict(
                            "Bài đã được sửa ở máy khác; tệp vẫn được giữ, cần đối chiếu lại trước khi áp dụng."
                        )
                    for item, asset in prepared:
                        previous = catalog.record("identities", item.sha256, c)
                        if (previous or {}).get(
                            "revision", 0
                        ) != item.expected_revision:
                            raise CatalogConflict(
                                "Có nhãn video vừa đổi. Không ghi đè; tải lại để đối chiếu."
                            )
                        catalog.add_asset(asset, c)
                        if item.decision != "keep":
                            record = catalog.save_metadata(
                                item.sha256,
                                item.expected_revision,
                                item.metadata.model_dump(),
                                asset["duration_us"],
                                c,
                            )
                            changed.append(
                                {"sha256": item.sha256, "revision": record["revision"]}
                            )
                    if command.primary_sku_id not in {
                        s["sku_id"] for s in project.skus()
                    }:
                        raise CatalogConflict(
                            "Sản phẩm chính đã ngừng sử dụng. Chọn lại trước khi gửi nguồn."
                        )
                    hashes = [i.sha256 for i in command.items]
                    previous_settings = (current_intent or {}).get("intent", {})
                    preserve = (
                        previous_settings.get("primary_sku_id")
                        == command.primary_sku_id
                        and (current_intent or {}).get("script_hash")
                        == packet["script_hash"]
                    )
                    intent = ProductIntent.model_validate(
                        (previous_settings if preserve else {})
                        | {
                            "mode": previous_settings.get("mode", "single")
                            if preserve
                            else "single",
                            "primary_sku_id": command.primary_sku_id,
                            "allowed_sku_ids": previous_settings.get(
                                "allowed_sku_ids", [command.primary_sku_id]
                            )
                            if preserve
                            else [command.primary_sku_id],
                            "source_hashes": hashes,
                            "note": "Đã xác nhận sản phẩm và giỏ nguồn tại Kịch bản & nguồn hình.",
                        }
                    )
                    catalog.save_record(
                        "intents",
                        command.content_id,
                        command.expected_intent_revision,
                        {
                            "content_id": command.content_id,
                            "script_hash": packet["script_hash"],
                            "intent": intent.model_dump(),
                        },
                        c,
                    )
                    catalog.save_record(
                        "links",
                        command.content_id,
                        command.expected_links_revision,
                        {
                            "content_id": command.content_id,
                            "script_hash": packet["script_hash"],
                            "source_hashes": hashes,
                            "allow_library": False,
                        },
                        c,
                    )
                    data.update(
                        status="committed",
                        phase="Đã lưu nguồn và gắn vào bài",
                        result={
                            "new_count": sum(
                                i.sha256 not in data["existing_hashes"]
                                for i in command.items
                            ),
                            "reused_count": len(data["existing_hashes"]),
                            "changed": changed,
                            "content_id": command.content_id,
                            "nas_metadata_backup": "pending",
                        },
                        updated_at=now(),
                    )
                    catalog.put_import(data, c)
                timings["metadata_seconds"] = round(
                    time.monotonic() - metadata_started, 3
                )
                timings["commit_seconds"] = round(time.monotonic() - started, 3)
        except Exception as exc:  # noqa: BLE001
            data.update(status="failed", error=str(exc), updated_at=now())
            catalog.put_import(data)
        else:
            from .project import invalidate_project_smb_cache

            invalidate_project_smb_cache(
                project.root,
                scopes={"src_records", "broll_batches", "broll_metadata_index"},
            )
            self._finish_import_backup(catalog, data)
            # Reclaim local .part staging files now that all assets are verified & committed on NAS
            staging_dir = self.folder / key
            if staging_dir.is_dir():
                shutil.rmtree(staging_dir, ignore_errors=True)
        finally:
            with self.lock:
                self.running.discard(key)
                self.import_progress.pop(key, None)
                stale_locks = [k for k in self.chunk_locks if k[0] == key]
                for lk in stale_locks:
                    self.chunk_locks.pop(lk, None)

    def update_metadata(self, project, raw):
        catalog, stock = self.ensure(project)
        item = next(
            (i for i in stock["items"] if i["sha256"] == raw.get("source_hash")), None
        )
        if not item or raw.get("confirmed") is not True:
            raise ValueError("Chọn video và xác nhận thay đổi nhãn trong kho.")
        with workflow_lock(project.root):
            record = catalog.save_metadata(
                item["sha256"],
                int(raw["expected_revision"]),
                raw["metadata"],
                item["duration_us"],
            )
            mirror = catalog.mirror()
        from .project import invalidate_project_smb_cache

        invalidate_project_smb_cache(
            project.root,
            scopes={"src_records", "broll_batches", "broll_metadata_index"},
        )
        return {
            "ok": True,
            "revision": record["revision"],
            "affected_contents": catalog.affected(item["sha256"]),
            "nas_metadata_backup": mirror,
        }

    def record_transfer_diagnostic(self, raw, request_origin):
        if not isinstance(raw, dict):
            raise TypeError("Thông tin chẩn đoán cần JSON.")
        entry = {"recorded_at": now(), "request_origin": request_origin}
        for key, limit in {
            "build": 48,
            "phase": 32,
            "name": 64,
            "message": 300,
            "client_origin": 160,
            "client_path": 96,
            "browser": 180,
        }.items():
            value = raw.get(key, "")
            if not isinstance(value, str):
                raise TypeError("Thông tin chẩn đoán chưa hợp lệ.")
            entry[key] = value[:limit]
        for key, length in (("import_id", 32), ("source_hash", 64)):
            value = raw.get(key, "")
            if not isinstance(value, str) or (
                value and not re.fullmatch(rf"[a-f0-9]{{{length}}}", value)
            ):
                raise ValueError("Mã chẩn đoán chưa hợp lệ.")
            entry[key] = value
        for key in ("offset", "bytes"):
            value = raw.get(key, 0)
            if type(value) is not int or not 0 <= value <= 8 * 1024**3:
                raise ValueError("Số byte chẩn đoán chưa hợp lệ.")
            entry[key] = value
        path = self.folder / "transfer-diagnostic.jsonl"
        with self.diagnostic_lock:
            if path.is_file() and path.stat().st_size >= 512 * 1024:
                return {"ok": True, "recorded": False}
            with path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return {"ok": True, "recorded": True}

    def handle(self, handler, *, post=False):
        parsed = urlsplit(handler.path)
        prefix = "/api/editor/sources/"
        if not parsed.path.startswith(prefix):
            return False
        try:
            handler._check_editor_origin(navigation=not post)
            query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            action = parsed.path[len(prefix) :]
            if post and action == "diagnostic":
                length = int(handler.headers.get("Content-Length", "0"))
                if (
                    not 0 < length <= 4096
                    or handler.headers.get("Content-Type", "").split(";")[0]
                    != "application/json"
                ):
                    raise ValueError("Chẩn đoán cần JSON và tối đa 4 KB.")
                result = self.record_transfer_diagnostic(
                    json.loads(handler.rfile.read(length).decode("utf-8")),
                    handler.headers.get("Origin", ""),
                )
            elif post and action == "chunk":
                project = self.project(query.get("project_root", ""))
                result = self.receive(
                    handler,
                    project,
                    query.get("import_id", ""),
                    query.get("source_hash", ""),
                    int(query.get("offset", "-1")),
                )
            else:
                if post:
                    length = int(handler.headers.get("Content-Length", "0"))
                    if (
                        not 0 < length <= 2 * 1024**2
                        or handler.headers.get("Content-Type", "").split(";")[0]
                        != "application/json"
                    ):
                        raise ValueError("Yêu cầu cần JSON và tối đa 2 MB.")
                    raw = json.loads(handler.rfile.read(length).decode("utf-8"))
                    if not isinstance(raw, dict):
                        raise ValueError("Yêu cầu cần một đối tượng JSON.")
                else:
                    raw = query
                project = self.project(raw.get("project_root", ""))
                if not post and action == "state":
                    result = {"ok": True, **self.state(project)}
                elif not post and action == "import":
                    result = self.import_state(project, raw.get("import_id", ""))
                elif action == "content-audio":
                    if post:
                        raise ValueError("Nghe audio cần yêu cầu đọc.")
                    packet = project.content(raw.get("content_id", ""))
                    if not packet.get("has_audio") or not packet.get("audio_path"):
                        raise ValueError("Hồ sơ này chưa có audio.")
                    path = Path(packet["audio_path"]).resolve(strict=True)
                    if not path.is_relative_to(project.voice.resolve()):
                        raise ValueError("Audio không thuộc kho hồ sơ.")
                    stream_preview(
                        handler,
                        path,
                        content_type=mimetypes.guess_type(path.name)[0]
                        or "application/octet-stream",
                        cache_control="private, no-store",
                    )
                    return True
                elif action in {"preview", "preview-media"}:
                    catalog = SourceCatalog(project, self.studio.store_root)
                    asset = catalog.preview_asset(
                        raw.get("source_hash"), snapshot_only=self.studio.mode=="editor-local"
                    )
                    if not asset:
                        raise ValueError("Video không thuộc kho.")
                    if action == "preview-media":
                        if post:
                            raise ValueError("Phát preview cần yêu cầu đọc.")
                        stream_preview(
                            handler,
                            self.previews.media_path(
                                project, asset, raw.get("key", "")
                            ),
                        )
                        return True
                    result = {
                        "ok": True,
                        **self.previews.request(project, asset, enqueue=post),
                    }
                    if result["status"] == "ready":
                        result["preview_url"] = (
                            "/api/editor/sources/preview-media?"
                            + urlencode(
                                {
                                    "project_root": str(project.root),
                                    "source_hash": asset["sha256"],
                                    "key": result["key"],
                                }
                            )
                        )
                elif not post and action == "thumbnail":
                    catalog = SourceCatalog(project, self.studio.store_root)
                    item = catalog.preview_asset(
                        raw.get("source_hash"), snapshot_only=self.studio.mode=="editor-local"
                    )
                    if not item:
                        raise ValueError("Video không thuộc kho.")
                    path = Path(item["path"]).resolve(strict=True)
                    if not path.is_relative_to(project.broll.resolve()):
                        raise ValueError("Nguồn ảnh không thuộc kho.")
                    stat = path.stat()
                    with self.thumbnail_slots:
                        body = self.studio.presentation_preview._image(
                            str(path), "video", stat.st_size, stat.st_mtime_ns
                        )
                    handler.send_response(200)
                    handler.send_header("Content-Type", "image/png")
                    handler.send_header("Content-Length", str(len(body)))
                    handler.send_header("Cache-Control", "private, max-age=300")
                    handler.end_headers()
                    handler.wfile.write(body)
                    return True
                elif not post and action == "preview-gif":
                    catalog = SourceCatalog(project, self.studio.store_root)
                    item = catalog.preview_asset(
                        raw.get("source_hash"),
                        snapshot_only=self.studio.mode == "editor-local",
                    )
                    if not item:
                        raise ValueError("Video không thuộc kho.")
                    path = Path(item["path"]).resolve(strict=True)
                    if not path.is_relative_to(project.broll.resolve()):
                        raise ValueError("Nguồn ảnh GIF không thuộc kho.")
                    with self.thumbnail_slots:
                        body = _build_lightweight_preview_gif(
                            path,
                            self.studio.store_root / "source_previews",
                            duration_us=int(item.get("duration_us") or 0),
                        )
                    handler.send_response(200)
                    handler.send_header("Content-Type", "image/gif")
                    handler.send_header("Content-Length", str(len(body)))
                    handler.send_header("Cache-Control", "private, max-age=86400")
                    handler.send_header("X-Content-Type-Options", "nosniff")
                    handler.end_headers()
                    handler.wfile.write(body)
                    return True
                elif action in {
                    "pick-local",
                    "browse-local",
                    "resolve-local",
                    "local-thumbnail",
                    "local-media",
                    "local-preview-gif",
                }:
                    if not _is_local_client(handler):
                        handler._send_json(
                            403,
                            {
                                "ok": False,
                                "error": "Tính năng đọc trực tiếp ổ đĩa chỉ khả dụng ngay trên máy chủ Editor Local (127.0.0.1).",
                            },
                        )
                        return True
                    if action == "browse-local":
                        result = self.browse_local_dir(str(raw.get("dir") or ""))
                    elif post and action == "resolve-local":
                        result = self.resolve_local_descriptors(
                            project,
                            raw.get("files") or [],
                            extra_roots=raw.get("search_roots"),
                        )
                    elif post and action == "pick-local":
                        mode = str(raw.get("mode") or "files").strip().lower()
                        explicit_paths = raw.get("paths")
                        initial_dir = str(
                            raw.get("initial_dir") or self.last_local_dir or ""
                        )
                        if isinstance(explicit_paths, list):
                            chosen = _expand_explicit_local_paths(
                                [str(x) for x in explicit_paths]
                            )
                            if not chosen:
                                raise ValueError("Danh sách đường dẫn video trống.")
                            result = {
                                "ok": True,
                                "cancelled": False,
                                **self.scan_local_paths(project, chosen),
                            }
                        elif mode == "folder":
                            folder_str = _pick_broll_folder_windows(initial_dir)
                            if not folder_str:
                                result = {"ok": True, "cancelled": True, "items": []}
                            else:
                                chosen = [
                                    str(p)
                                    for p in _collect_videos_in_folder(Path(folder_str))
                                ]
                                result = {
                                    "ok": True,
                                    "cancelled": False,
                                    **self.scan_local_paths(project, chosen),
                                }
                        else:
                            chosen = _pick_broll_files_windows(initial_dir)
                            if not chosen:
                                result = {"ok": True, "cancelled": True, "items": []}
                            else:
                                result = {
                                    "ok": True,
                                    "cancelled": False,
                                    **self.scan_local_paths(project, chosen),
                                }
                    elif not post and action == "local-thumbnail":
                        sha = str(raw.get("source_hash") or "")
                        entry = self._local_source_entry(sha)
                        path = entry["resolved_path"] if entry else None
                        if path is None:
                            catalog = SourceCatalog(project, self.studio.store_root)
                            item = catalog.preview_asset(
                                sha, snapshot_only=self.studio.mode == "editor-local"
                            )
                            if item:
                                cand = Path(item["path"]).resolve(strict=True)
                                if cand.is_relative_to(project.broll.resolve()):
                                    path = cand
                        if path is None:
                            handler._send_json(
                                404, {"error": "Không tìm thấy video tạm trên máy."}
                            )
                            return True
                        stat = path.stat()
                        with self.thumbnail_slots:
                            body = self.studio.presentation_preview._image(
                                str(path), "video", stat.st_size, stat.st_mtime_ns
                            )
                        handler.send_response(200)
                        handler.send_header("Content-Type", "image/png")
                        handler.send_header("Content-Length", str(len(body)))
                        handler.send_header("Cache-Control", "private, max-age=300")
                        handler.end_headers()
                        handler.wfile.write(body)
                        return True
                    elif not post and action == "local-preview-gif":
                        sha = str(raw.get("source_hash") or "").strip()
                        raw_p = str(raw.get("path") or "").strip()
                        path = None
                        duration_us = 0
                        if sha:
                            entry = self._local_source_entry(sha)
                            if entry:
                                path = entry["resolved_path"]
                                duration_us = int(entry.get("duration_us") or 0)
                            else:
                                catalog = SourceCatalog(project, self.studio.store_root)
                                item = catalog.preview_asset(
                                    sha, snapshot_only=self.studio.mode == "editor-local"
                                )
                                if item:
                                    cand = Path(item["path"]).resolve(strict=True)
                                    if cand.is_relative_to(project.broll.resolve()):
                                        path = cand
                                        duration_us = int(item.get("duration_us") or 0)
                        elif raw_p:
                            try:
                                cand = Path(raw_p).expanduser().resolve(strict=True)
                            except OSError:
                                cand = None
                            if (
                                cand is not None
                                and cand.is_file()
                                and cand.suffix.lower() in VIDEO_TYPES
                            ):
                                path = cand
                        if path is None:
                            handler._send_json(
                                404,
                                {"error": "Không tìm thấy video trên máy để tạo GIF xem trước."},
                            )
                            return True
                        with self.thumbnail_slots:
                            body = _build_lightweight_preview_gif(
                                path,
                                self.studio.store_root / "source_previews",
                                duration_us=duration_us,
                            )
                        handler.send_response(200)
                        handler.send_header("Content-Type", "image/gif")
                        handler.send_header("Content-Length", str(len(body)))
                        handler.send_header("Cache-Control", "private, max-age=86400")
                        handler.send_header("X-Content-Type-Options", "nosniff")
                        handler.end_headers()
                        handler.wfile.write(body)
                        return True
                    elif not post and action == "local-media":
                        sha = str(raw.get("source_hash") or "")
                        entry = self._local_source_entry(sha)
                        if not entry:
                            handler._send_json(
                                404,
                                {"error": "Không tìm thấy tệp video trên ổ đĩa máy này."},
                            )
                            return True
                        stream_preview(
                            handler,
                            entry["resolved_path"],
                            content_type=mimetypes.guess_type(entry["file_name"])[0]
                            or "video/mp4",
                            cache_control="private, max-age=300",
                        )
                        return True
                    else:
                        handler._send_json(
                            404, {"error": "Chưa có thao tác nguồn cục bộ này."}
                        )
                        return True
                elif post and action == "lookup":
                    result = self.lookup(project, raw.get("hashes"))
                elif post and action == "prepare":
                    result = self.prepare(project, raw)
                elif post and action == "commit":
                    result = self.start_commit(project, raw.get("import_id", ""))
                elif post and action == "metadata":
                    result = self.update_metadata(project, raw)
                elif post and action in {"term", "undo"}:
                    catalog, _ = self.ensure(project)
                    with workflow_lock(project.root):
                        if action == "term":
                            record = catalog.save_term(raw)
                        else:
                            if raw.get("confirmed") is not True:
                                raise ValueError("Xác nhận trước khi hoàn tác nhãn.")
                            record = catalog.undo(
                                raw.get("source_hash", ""),
                                int(raw["expected_revision"]),
                            )
                        result = {
                            "ok": True,
                            "record": record,
                            "nas_metadata_backup": catalog.mirror(),
                        }
                    from .project import invalidate_project_smb_cache

                    invalidate_project_smb_cache(
                        project.root,
                        scopes={"src_records", "broll_batches", "broll_metadata_index"},
                    )
                else:
                    handler._send_json(404, {"error": "Chưa có thao tác nguồn này."})
                    return True
            handler._send_json(200, result)
        except CatalogConflict as exc:
            handler._send_json(
                409, {"error": str(exc), "code": "SOURCE_VERSION_CONFLICT"}
            )
        except SourceUploadInterrupted as exc:
            handler._send_json(408, {"error": str(exc), "code": "UPLOAD_INTERRUPTED"})
        except (ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            handler._send_json(400, {"error": str(exc)})
        except OSError:
            handler._send_json(
                503,
                {
                    "error": "Kết nối kho đang gián đoạn; bản phân loại được giữ để tiếp tục."
                },
            )
        return True
