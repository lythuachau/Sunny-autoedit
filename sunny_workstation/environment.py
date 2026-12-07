from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import PROTOCOL, VERSION


def drafts_root(config: dict) -> Path:
    default = (
        Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        / "CapCut/User Data/Projects/com.lveditor.draft"
    )
    return Path(config.get("drafts_root") or default).expanduser().resolve()


def capcut_executable(config: dict) -> Path | None:
    candidates = []
    if config.get("capcut_executable"):
        candidates.append(Path(config["capcut_executable"]))
    root = (
        Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "CapCut"
    )
    candidates.extend([root / "Apps/CapCut.exe", root / "CapCut.exe"])
    if (root / "Apps").is_dir():
        candidates.extend(
            sorted(
                (root / "Apps").glob("*/CapCut.exe"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
        )
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        if os.environ.get(variable):
            candidates.append(Path(os.environ[variable]) / "CapCut/CapCut.exe")
    return next(
        (
            p.resolve()
            for p in candidates
            if p.is_file() and p.name.casefold() == "capcut.exe"
        ),
        None,
    )


def capcut_running() -> bool:
    if os.name != "nt":
        return False
    result = subprocess.run(
        ["tasklist.exe", "/FI", "IMAGENAME eq CapCut.exe", "/FO", "CSV", "/NH"],
        capture_output=True,
        timeout=15,
        creationflags=subprocess.CREATE_NO_WINDOW,
        check=True,
    )
    return b'"capcut.exe"' in result.stdout.lower()


def ffmpeg_path() -> str:
    if shutil.which("ffmpeg"):
        return shutil.which("ffmpeg")
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return ""


def inspect_environment(home: Path, config: dict, project_root=""):
    checks = []

    def check(name, label, ok, detail, *, optional=False):
        checks.append(
            {
                "name": name,
                "label": label,
                "status": "ok" if ok else "warning" if optional else "error",
                "detail": str(detail),
            }
        )

    check(
        "runtime", "Editor Studio máy trạm", True, f"{VERSION} · giao tiếp v{PROTOCOL}"
    )
    check(
        "python",
        "Python",
        (3, 11) <= sys.version_info[:2] < (3, 15),
        platform.python_version(),
    )
    check("windows", "Windows", os.name == "nt", platform.platform())
    executable = capcut_executable(config)
    check(
        "capcut",
        "CapCut trên PC này",
        bool(executable),
        executable
        or "Chưa tìm thấy. Cài CapCut hoặc chọn đường dẫn trong ứng dụng Máy trạm.",
    )
    root = drafts_root(config)
    try:
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=root) as stream:
            stream.write(b"sunny-write-check")
        check("drafts", "Thư mục draft", True, root)
    except OSError:
        check("drafts", "Thư mục draft", False, "Chưa có quyền ghi: " + str(root))
    ffmpeg = ffmpeg_path()
    check(
        "ffmpeg",
        "FFmpeg",
        bool(ffmpeg),
        ffmpeg or "Chưa cài · vẫn nhận/gửi draft được; bấm Bổ sung thành phần.",
        optional=True,
    )
    ffprobe = shutil.which("ffprobe") or ""
    check(
        "ffprobe",
        "FFprobe",
        bool(ffprobe),
        ffprobe or "Chưa có ffprobe trong PATH · cần bổ sung FFmpeg đầy đủ (gồm ffprobe.exe) để phân tích video & tạo SRT.",
        optional=True,
    )
    free = shutil.disk_usage(home).free
    check(
        "disk",
        "Dung lượng trống",
        free >= 2 * 1024**3,
        f"{free / 1024**3:.1f} GB",
        optional=True,
    )
    if project_root:
        try:
            accessible = Path(project_root).is_dir()
        except OSError:
            accessible = False
        check(
            "nas",
            "NAS",
            accessible,
            project_root
            if accessible
            else "Chưa truy cập trực tiếp. Draft vẫn được tải qua máy chủ cùng media.",
            optional=True,
        )
    return {
        "checks": checks,
        "ready": not any(c["status"] == "error" for c in checks),
        "capcut_executable": str(executable or ""),
        "drafts_root": str(root),
        "free_bytes": free,
    }


def repair_components(home: Path):
    log = home / "repair.log"
    with log.open("w", encoding="utf-8") as stream:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "--isolated",
                "install",
                "--only-binary=:all:",
                "--index-url",
                "https://pypi.org/simple",
                "--disable-pip-version-check",
                "imageio-ffmpeg==0.8.1",
            ],
            stdout=stream,
            stderr=subprocess.STDOUT,
            timeout=600,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        subprocess.run(
            [sys.executable, "-m", "pip", "check"],
            stdout=stream,
            stderr=subprocess.STDOUT,
            timeout=60,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    return {"message": "Đã bổ sung FFmpeg trong môi trường máy trạm riêng."}
