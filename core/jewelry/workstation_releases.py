from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

import requests

from sunny_workstation import PROTOCOL, VERSION
from sunny_workstation.common import atomic_json, digest, read_json


class WorkstationReleases:
    def __init__(self, hub):
        self.hub = hub
        self.path = hub.root / "releases.json"
        self.cache = hub.root / "release_cache"
        self.cache.mkdir(exist_ok=True)
        self.lock = threading.Lock()
        self.latest = {
            "available": False,
            "message": "Bấm Kiểm tra phiên bản để đối chiếu GitHub.",
        }

    def configuration(self):
        return read_json(self.path, {"repository": "lythuachau/Sunny-autoedit"})

    def configure(self, repository: str):
        repository = (
            repository.strip()
            .removeprefix("https://github.com/")
            .removesuffix("/")
            .removesuffix(".git")
        )
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise ValueError("Nhập repository theo dạng owner/Sunny-autoedit.")
        atomic_json(self.path, {"repository": repository})
        self.latest = {
            "available": False,
            "message": "Đã đổi nguồn; kiểm tra lại phiên bản.",
        }
        return self.public_status()

    def public_status(self):
        return {
            **{
                key: value
                for key, value in self.latest.items()
                if key not in {"asset_id", "size"}
            },
            "repository": self.configuration()["repository"],
            "installed_server": VERSION,
        }

    def _github(self, endpoint: str, target: Path | None = None):
        token = os.environ.get("SUNNY_GITHUB_TOKEN", "")
        accept = "application/octet-stream" if target else "application/vnd.github+json"
        if token:
            url = "https://api.github.com/" + endpoint
            with requests.get(
                url,
                headers={"Authorization": "Bearer " + token, "Accept": accept},
                timeout=(15, 120),
                stream=True,
            ) as response:
                if response.status_code != 200:
                    raise ValueError(
                        f"GitHub trả mã {response.status_code}. Kiểm tra quyền đọc repository trên máy chủ."
                    )
                if target:
                    with target.open("xb") as out:
                        count = 0
                        for chunk in response.iter_content(1024**2):
                            count += len(chunk)
                            if count > 128 * 1024**2:
                                raise ValueError("Gói phát hành vượt 128 MB.")
                            out.write(chunk)
                    return None
                body = response.raw.read(5_000_001)
                if len(body) > 5_000_000:
                    raise ValueError("Phản hồi GitHub vượt giới hạn.")
                return json.loads(body)
        executable = shutil.which("gh")
        if not executable:
            raise ValueError(
                "Máy chủ cần đăng nhập GitHub CLI hoặc cấu hình SUNNY_GITHUB_TOKEN để đọc repository private."
            )
        command = [executable, "api", endpoint, "-H", "Accept: " + accept]
        if target:
            with target.open("xb") as out:
                result = subprocess.run(
                    command,
                    stdout=out,
                    stderr=subprocess.PIPE,
                    timeout=180,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    check=False,
                )
            if target.stat().st_size > 128 * 1024**2:
                target.unlink(missing_ok=True)
                raise ValueError("Gói phát hành vượt 128 MB.")
        else:
            result = subprocess.run(
                command,
                capture_output=True,
                timeout=30,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                check=False,
            )
        if result.returncode:
            raise ValueError(
                "Chưa đọc được bản phát hành GitHub. Kiểm tra đăng nhập gh trên máy chủ và Release đã xuất bản."
            )
        if target is None:
            if len(result.stdout) > 5_000_000:
                raise ValueError("Phản hồi GitHub vượt giới hạn.")
            return json.loads(result.stdout)
        return None

    def check(self, *, kind="workstation"):
        if kind not in {"workstation", "server", "editor"}:
            raise ValueError("Loại phát hành chưa hợp lệ.")
        repository = self.configuration()["repository"]
        release = self._github(f"repos/{repository}/releases/latest")
        if release.get("draft") or release.get("prerelease"):
            raise ValueError("Chỉ nhận bản Release ổn định đã phát hành.")
        version = str(release.get("tag_name", "")).removeprefix("v")
        if not re.fullmatch(r"\d+\.\d+\.\d+", version):
            raise ValueError("Tag phát hành phải theo dạng v1.0.0.")
        asset = next(
            (a for a in release.get("assets", []) if a["name"] == f"sunny-{kind}.zip"),
            None,
        )
        if (
            not asset
            or not re.fullmatch(r"sha256:[a-f0-9]{64}", asset.get("digest") or "")
            or not 0 < asset["size"] <= 128 * 1024**2
        ):
            raise ValueError(
                "Release cần gói sunny-" + kind + ".zip có SHA-256 do GitHub xác nhận."
            )
        result = {
            "available": True,
            "version": version,
            "protocol": PROTOCOL,
            "kind": kind,
            "asset_id": int(asset["id"]),
            "size": asset["size"],
            "sha256": asset["digest"][7:],
            "repository": repository,
            "notes": str(release.get("body") or "")[:3000],
            "checked_at": time.time(),
            "message": "Đã đối chiếu bản phát hành GitHub.",
        }
        if kind == "workstation":
            self.latest = result
        return result

    def asset_path(self, sha256: str):
        if not re.fullmatch(r"[a-f0-9]{64}", sha256):
            raise ValueError("Mã gói phát hành chưa hợp lệ.")
        path = self.cache / f"{sha256}.zip"
        if not path.is_file() or digest(path) != sha256:
            raise ValueError(
                "Gói phát hành chưa có hoặc đã thay đổi. Kiểm tra lại GitHub."
            )
        return path

    def stage(self, release: dict):
        if release["repository"] != self.configuration()["repository"]:
            raise ValueError("Nguồn phát hành vừa thay đổi; kiểm tra lại.")
        target = self.cache / f"{release['sha256']}.zip"
        with self.lock:
            if not target.exists():
                temporary = self.cache / f".{uuid4().hex}.zip"
                try:
                    self._github(
                        f"repos/{release['repository']}/releases/assets/{release['asset_id']}",
                        temporary,
                    )
                    if (
                        temporary.stat().st_size != release["size"]
                        or digest(temporary) != release["sha256"]
                    ):
                        raise ValueError(
                            "Gói GitHub không khớp SHA-256. Giữ nguyên phiên bản hiện tại."
                        )
                    temporary.replace(target)
                finally:
                    temporary.unlink(missing_ok=True)
            self.asset_path(release["sha256"])
            with ZipFile(target) as archive:
                info = archive.getinfo("release.json")
                if info.file_size > 1_000_000:
                    raise ValueError("Thông tin release vượt giới hạn.")
                manifest = json.loads(archive.read(info))
                if (
                    manifest.get("version") != release["version"]
                    or manifest.get("protocol") != PROTOCOL
                    or manifest.get("kind") != release["kind"]
                ):
                    raise ValueError("Phiên bản trong ZIP không tương thích máy chủ.")
        return {key: release[key] for key in ("version", "sha256", "protocol", "kind")}
