from __future__ import annotations

import base64
import json
import re
import threading
import time
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

import requests
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from . import PROTOCOL
from .common import digest

UPDATE_ORIGIN = "https://barotool.indevs.in/updates"
VERSION_PATTERN = r"(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})"
MAX_ARCHIVE = 128 * 1024**2
TRUST_FILE = Path(__file__).with_name("release_trust.json")


def verify_manifest(envelope: dict) -> dict:
    try:
        trust = json.loads(TRUST_FILE.read_text(encoding="utf-8"))
        if (
            not isinstance(envelope, dict)
            or envelope.get("schema") != 1
            or envelope.get("key_id") != trust["key_id"]
            or trust["algorithm"] != "RS256"
            or len(envelope["payload"]) > 16000
            or len(envelope["signature"]) > 1024
        ):
            raise ValueError("Unexpected release signing key or envelope.")
        payload = base64.b64decode(envelope["payload"], validate=True)
        signature = base64.b64decode(envelope["signature"], validate=True)
        public = rsa.RSAPublicNumbers(
            int.from_bytes(base64.b64decode(trust["exponent"], validate=True), "big"),
            int.from_bytes(base64.b64decode(trust["modulus"], validate=True), "big"),
        ).public_key()
        if public.key_size < 3072:
            raise ValueError("Release signing key is too small.")
        public.verify(signature, payload, padding.PKCS1v15(), hashes.SHA256())
        release = json.loads(payload)
        if (
            not isinstance(release, dict)
            or release.get("schema") != 1
            or release.get("kind") != "editor"
            or release.get("protocol") != PROTOCOL
            or not re.fullmatch(VERSION_PATTERN, str(release.get("version", "")))
            or release.get("archive") != "sunny-editor.zip"
            or type(release.get("size")) is not int
            or not 0 < release["size"] <= MAX_ARCHIVE
            or not re.fullmatch(r"[a-f0-9]{64}", str(release.get("sha256", "")))
        ):
            raise ValueError("Unsupported release manifest.")
        return release
    except (InvalidSignature, KeyError, TypeError, OSError, ValueError) as exc:
        raise ValueError(
            "Chữ ký hoặc thông tin bản cập nhật NAS chưa hợp lệ; giữ nguyên bản đang dùng."
        ) from exc


def download(path: str, *, limit: int, target: Path | None = None) -> bytes:
    if path != "stable.json" and not re.fullmatch(
        VERSION_PATTERN + r"/sunny-editor\.zip", path
    ):
        raise ValueError("Đường dẫn bản cập nhật chưa hợp lệ.")
    start = time.monotonic()
    with requests.Session() as session:
        session.trust_env = False
        with session.get(
            UPDATE_ORIGIN + "/" + path,
            timeout=(10, 30),
            stream=True,
            allow_redirects=False,
        ) as response:
            if response.status_code != 200:
                raise ValueError(
                    f"Kho cập nhật NAS trả mã {response.status_code}; kiểm tra web nội bộ."
                )
            length = response.headers.get("Content-Length")
            if length and (not length.isdecimal() or int(length) > limit):
                raise ValueError("Gói cập nhật vượt giới hạn.")
            chunks = []
            count = 0
            stream = target.open("xb") if target else None
            try:
                for chunk in response.iter_content(1024**2):
                    count += len(chunk)
                    if count > limit or time.monotonic() - start > 180:
                        raise ValueError(
                            "Gói cập nhật vượt giới hạn dung lượng/thời gian."
                        )
                    if stream:
                        stream.write(chunk)
                    else:
                        chunks.append(chunk)
            finally:
                if stream:
                    stream.close()
            return b"".join(chunks)


class NasReleases:
    def __init__(self, root: Path):
        self.cache = root / "nas_release_cache"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()

    def check(self, *, kind="editor") -> dict:
        if kind != "editor":
            raise ValueError("Kho NAS này chỉ phát hành Editor.")
        envelope = json.loads(download("stable.json", limit=24000))
        release = verify_manifest(envelope)
        return release | {
            "available": True,
            "source": "nas",
            "checked_at": time.time(),
            "signed_manifest": envelope,
            "message": "Đã xác minh chữ ký bản phát hành NAS.",
        }

    def asset_path(self, sha256: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{64}", sha256):
            raise ValueError("Mã gói cập nhật chưa hợp lệ.")
        target = self.cache / (sha256 + ".zip")
        if not target.is_file() or digest(target) != sha256:
            raise ValueError("Gói cập nhật chưa có hoặc đã đổi; tải lại từ NAS.")
        return target

    def stage(self, release: dict) -> dict:
        verified = verify_manifest(release.get("signed_manifest", {}))
        if any(release.get(key) != value for key, value in verified.items()):
            raise ValueError("Thông tin gói đã đổi sau khi xác minh.")
        target = self.cache / (verified["sha256"] + ".zip")
        with self.lock:
            if target.exists() and digest(target) != verified["sha256"]:
                target.unlink()
            if not target.exists():
                temporary = self.cache / ("." + uuid4().hex + ".zip")
                try:
                    download(
                        verified["version"] + "/sunny-editor.zip",
                        limit=verified["size"],
                        target=temporary,
                    )
                    if (
                        temporary.stat().st_size != verified["size"]
                        or digest(temporary) != verified["sha256"]
                    ):
                        raise ValueError("Gói NAS không khớp SHA-256; chưa cài đặt.")
                    temporary.replace(target)
                finally:
                    temporary.unlink(missing_ok=True)
            with ZipFile(self.asset_path(verified["sha256"])) as archive:
                info = archive.getinfo("release.json")
                if info.file_size > 2 * 1024**2:
                    raise ValueError("Danh mục gói vượt giới hạn.")
                manifest = json.loads(archive.read(info))
                if any(
                    manifest.get(key) != verified[key]
                    for key in ("kind", "version", "protocol")
                ):
                    raise ValueError("Thông tin trong ZIP không khớp bản ký.")
        return {key: verified[key] for key in ("version", "sha256", "protocol", "kind")}
