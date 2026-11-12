from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from . import PROTOCOL
from .common import atomic_json, digest, extract_archive, read_json, safe_files


def validate_release(folder: Path, *, kind="workstation", version=""):
    folder = folder.resolve(strict=True)
    manifest = read_json(folder / "release.json")
    if (
        manifest.get("kind") != kind
        or manifest.get("protocol") != PROTOCOL
        or not re.fullmatch(r"\d+\.\d+\.\d+", manifest.get("version", ""))
        or (version and manifest["version"] != version)
    ):
        raise ValueError("Gói phát hành không tương thích.")
    expected = manifest.get("files")
    if not isinstance(expected, dict) or not expected or len(expected) > 5000:
        raise ValueError("Gói chưa có bảng kiểm tra mã nguồn hợp lệ.")
    actual = {
        p.relative_to(folder).as_posix()
        for p in safe_files(folder)
        if p.name != "release.json" and "__pycache__" not in p.relative_to(folder).parts
    }
    if actual != set(expected):
        raise ValueError("Danh sách tệp phát hành không khớp.")
    for name, checksum in expected.items():
        path = folder / name
        if (
            not path.resolve().is_relative_to(folder.resolve())
            or not re.fullmatch(r"[a-f0-9]{64}", str(checksum))
            or digest(path) != checksum
        ):
            raise ValueError("Tính toàn vẹn mã nguồn không khớp: " + str(name)[:100])
    if not (folder / "sunny_workstation/agent.py").is_file():
        raise ValueError("Thiếu bộ chạy máy trạm trong release.")
    return manifest


def prepare_update(home: Path, archive: Path, release: dict):
    home = home.resolve(strict=True)
    if digest(archive) != release["sha256"]:
        raise ValueError("SHA-256 gói cập nhật không khớp; giữ nguyên bản đang chạy.")
    versions = home / "versions"
    versions.mkdir(exist_ok=True)
    stage = versions / (".incoming-" + uuid4().hex)
    destination = versions / (release["version"] + "-" + release["sha256"][:12])
    try:
        extract_archive(archive, stage, code=True)
        validate_release(stage, version=release["version"])
        subprocess.run(
            [sys.executable, "-B", "-m", "sunny_workstation.agent", "--self-check"],
            cwd=stage,
            check=True,
            timeout=45,
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if destination.exists():
            validate_release(destination, version=release["version"])
        else:
            stage.rename(destination)
        return {
            "version": release["version"],
            "directory": destination.name,
            "python": sys.executable,
        }
    finally:
        if stage.exists() and stage.resolve().parent == versions.resolve():
            shutil.rmtree(stage)


def activate(home: Path, candidate: dict):
    previous = read_json(home / "active.json", {})
    if previous.get("directory") == candidate["directory"]:
        return
    atomic_json(
        home / "active.json",
        candidate
        | {
            "previous": {
                k: previous[k]
                for k in ("version", "directory", "python")
                if k in previous
            },
            "pending_health": True,
        },
    )
