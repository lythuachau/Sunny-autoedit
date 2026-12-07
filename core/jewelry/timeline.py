from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import BinaryIO

from .models import JewelryJob, JewelryPlan
from .project import fingerprint
from .settings import StudioConfiguration
from .validation import (
    _resolve_draft_media_path,
    content_fingerprint,
    plan_fingerprint,
)
from .visual_models import (
    RegisteredMedia,
    TimelineManifest,
)

JOB_ID = re.compile(r"[a-f0-9]{32}")
CONTENT_TYPES = {
    "video": {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"},
    "audio": {
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".m4a": "audio/mp4",
        ".ogg": "audio/ogg",
    },
    "image": {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    },
}


def scoped_file(path: Path, root: Path) -> Path:
    if (
        not path.is_absolute()
        or ".." in path.parts
        or any(":" in p for p in path.parts[1:])
    ):
        raise ValueError("Đường dẫn media chưa được đăng ký.")
    for part in (path, *path.parents):
        if part.is_symlink() or (hasattr(part, "is_junction") and part.is_junction()):
            raise ValueError("Media có liên kết chuyển hướng ngoài phạm vi.")
    resolved, boundary = path.resolve(strict=True), root.resolve(strict=True)
    if not resolved.is_relative_to(boundary) or not resolved.is_file():
        raise ValueError("Media nằm ngoài phạm vi được cấp.")
    return resolved


def verified_media(binding: TimelineMedia) -> tuple[BinaryIO, str]:
    path = scoped_file(binding.path, binding.root)
    content_type = CONTENT_TYPES[binding.media.kind].get(path.suffix.lower())
    if content_type is None:
        raise ValueError("Định dạng media chưa được hỗ trợ trong preview.")
    stream = path.open("rb")
    try:
        before = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or before.st_size <= 0
        ):
            raise ValueError("Media cần là một tệp thường đã đăng ký.")
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        after = os.fstat(stream.fileno())

        def stamp(value):
            return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns)

        if (
            digest != binding.media.sha256
            or stamp(before) != stamp(after)
            or before.st_ctime_ns != after.st_ctime_ns
            or stamp(path.stat()) != stamp(after)
        ):
            raise ValueError("Nội dung media đã đổi; tải lại bài dựng.")
        scoped_file(path, binding.root)
        stream.seek(0)
        return stream, content_type
    except BaseException:
        stream.close()
        raise


def read_record(path: Path, root: Path) -> dict:
    path = scoped_file(path, root)
    with path.open("rb") as stream:
        content = stream.read(16 * 1024**2 + 1)
    if len(content) > 16 * 1024**2:
        raise ValueError("Dữ liệu timeline vượt giới hạn.")
    value = json.loads(content.decode("utf-8-sig"))
    if not isinstance(value, dict):
        raise TypeError("Dữ liệu timeline chưa hợp lệ.")
    return value


def caption_review(job: JewelryJob, manifest: TimelineManifest) -> dict:
    saved = job.verification.get("caption_timing") or {}
    captions = next((t.clips for t in manifest.tracks if t.kind == "subtitle"), [])
    items = []
    for part in saved.get("review_items", []):
        index = part.get("caption_index")
        if (
            type(index) is not int
            or not 0 <= index < len(captions)
            or part.get("text") != captions[index].text
        ):
            return {"state": "unverified", "items": []}
        items.append({"clip_id": captions[index].clip_id, "reasons": part["reasons"]})
    if saved.get("manual_count", 0) != len(items):
        return {"state": "unverified", "items": []}
    return {"state": "needs_review" if items else "not_flagged", "items": items}


class TimelineError(ValueError):
    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code = code
        self.status = status


@dataclass(frozen=True)
class TimelineMedia:
    media: RegisteredMedia
    path: Path
    root: Path


@dataclass(frozen=True)
class TimelineScope:
    inventory_fingerprint: str
    media: tuple[TimelineMedia, ...]


@dataclass(frozen=True)
class TimelineSnapshot:
    manifest: TimelineManifest
    context_fingerprint: str
    media: dict[str, TimelineMedia]
    expires_at: float


@dataclass(frozen=True)
class TimelineInput:
    job: JewelryJob
    plan: JewelryPlan
    configuration: StudioConfiguration
    scope: TimelineScope
    draft: Path
    native: dict
    fingerprint: str


class Timelines:
    def __init__(
        self,
        jobs,
        scope_for: Callable[[JewelryJob, JewelryPlan], TimelineScope],
        *,
        device_id: str,
        instance: str,
    ):
        self.jobs = jobs
        self.scope_for = scope_for
        self.playback_for: Callable[[TimelineInput], TimelineInput] | None = None
        self.device_id = device_id
        self.instance = instance
        self.lock = RLock()
        self.snapshots: OrderedDict[str, TimelineSnapshot] = OrderedDict()

        if not JOB_ID.fullmatch(device_id) or not JOB_ID.fullmatch(instance):
            raise ValueError("Timeline cần đúng định danh PC và phiên Editor.")

    def _load(self, job_id: str) -> TimelineInput:
        if not JOB_ID.fullmatch(job_id):
            raise TimelineError("TIMELINE_NOT_FOUND", "Không có bài dựng này.", 404)
        job = self.jobs.get(job_id)
        if job.job_id != job_id or job.state not in {
            "pc_review",
            "ready_wait_export",
            "export_requested",
            "exported",
        }:
            raise TimelineError(
                "TIMELINE_NOT_READY", "Bài chưa có draft sẵn sàng để xem."
            )
        root = self.jobs.base.folder(job_id)
        plan = JewelryPlan.model_validate(read_record(Path(job.plan_path), root))
        if plan.job_id != job_id or plan.batch_id != job.batch_id:
            raise ValueError("Kế hoạch không thuộc bài dựng.")
        configuration = self.jobs.effective_configuration(job)
        if (
            configuration is None
            or configuration.fingerprint() != plan.configuration_fingerprint
        ):
            raise ValueError("Snapshot cấu hình của bài đã thay đổi.")
        self.jobs._validate_visual_plan(job, plan)
        scope = self.scope_for(job, plan)
        if not re.fullmatch(r"[a-f0-9]{64}", scope.inventory_fingerprint):
            raise ValueError("Kho nguồn cần fingerprint hiện hành.")
        if (
            not plan.product_scope
            or fingerprint(plan.product_scope) != plan.source_scope_fingerprint
            or plan.product_scope.get("inventory_revision")
            != scope.inventory_fingerprint
        ):
            raise ValueError("Phạm vi hoặc kho nguồn đã thay đổi.")
        draft = Path(job.working_project_path or job.project_path)
        scoped_file(draft / "draft_content.json", root)
        project_file = draft / "Timelines" / "project.json"
        native_path = draft / "draft_content.json"
        if project_file.is_file():
            project = read_record(project_file, draft)
            main_id = project.get("main_timeline_id", "")
            if not isinstance(main_id, str) or not re.fullmatch(
                r"[A-Za-z0-9_-]{1,80}", main_id
            ):
                raise ValueError("Định danh timeline chính chưa hợp lệ.")
            native_path = draft / "Timelines" / main_id / "draft_content.json"
        native = read_record(native_path, draft)
        context = fingerprint(
            {
                "job": job.model_dump(mode="json"),
                "plan": plan_fingerprint(plan),
                "draft": content_fingerprint(native),
                "inventory": scope.inventory_fingerprint,
                "media": [
                    [b.media.model_dump(mode="json"), str(b.path), str(b.root)]
                    for b in scope.media
                ],
            }
        )
        return TimelineInput(job, plan, configuration, scope, draft, native, context)

    def _playback(self, job_id: str) -> tuple[TimelineInput, str]:
        source = self._load(job_id)
        return (
            self.playback_for(source) if self.playback_for else source,
            source.fingerprint,
        )

    def capture(self, job_id: str, *, expected_manifest: str = "") -> dict:
        from .timeline_native import native_manifest, preview_voice_source
        from .timeline_preview import preview_description

        source, base_context = self._playback(job_id)
        draft_hash = content_fingerprint(source.native)
        source, omits_voice_filters = preview_voice_source(source)
        registrations, media_paths = {}, {}
        if len(source.scope.media) > 6000:
            raise ValueError("Phạm vi media vượt giới hạn.")
        for binding in source.scope.media:
            media = RegisteredMedia.model_validate(binding.media)
            key = (media.kind, media.sha256)
            if key in registrations or media.media_id in {
                b.media.media_id for b in registrations.values()
            }:
                raise ValueError("Media đăng ký trùng hoặc mâu thuẫn.")
            with verified_media(binding)[0]:
                registrations[key] = binding

        def media_for(kind, material_id, index):
            expected_kind = (
                "audio"
                if kind in {"voice", "music"}
                else "image"
                if kind == "logo"
                else "video"
            )
            digest = (
                source.plan.shots[index].asset.sha256
                if kind == "video"
                else source.plan.audio.source_hash
                if kind == "voice"
                else source.plan.music_hash
                if kind == "music"
                else None
            )
            if kind == "music" and source.plan.music_mode == "none":
                raise ValueError("Nhạc đã tắt trong kế hoạch.")
            if kind == "logo":
                presentation = (
                    source.configuration.automation.presentation
                    if source.configuration.automation
                    else None
                )
                if presentation is None or not presentation.logo.enabled:
                    raise ValueError("Logo đã tắt trong cấu hình.")
                digest = presentation.logo.sha256
            candidates = [
                b
                for (k, h), b in registrations.items()
                if k == expected_kind and (digest is None or h == digest)
            ]
            if len(candidates) != 1:
                raise ValueError("Media của lớp chưa được đăng ký đúng phạm vi.")
            binding = candidates[0]
            group = "audios" if expected_kind == "audio" else "videos"
            materials = [
                m
                for m in source.native["materials"].get(group, [])
                if m.get("id") == material_id
            ]
            if len(materials) != 1:
                raise ValueError("Media native bị thiếu hoặc trùng ID.")
            path = _resolve_draft_media_path(materials[0].get("path", ""), source.draft)
            if path == binding.path:
                resolved = binding
            else:
                resolved = TimelineMedia(binding.media, path, source.draft / "assets")
            with verified_media(resolved)[0]:
                media_paths[binding.media.media_id] = resolved
            return binding.media

        manifest = native_manifest(
            source.job,
            source.plan,
            source.native,
            media_for,
            draft_hash=draft_hash,
            inventory_hash=source.scope.inventory_fingerprint,
        )
        manifest_hash = manifest.fingerprint()
        if expected_manifest and expected_manifest != manifest_hash:
            raise TimelineError("TIMELINE_STALE", "Bài dựng đã đổi; tải lại timeline.")
        if self._playback(job_id)[0].fingerprint != source.fingerprint:
            raise TimelineError(
                "TIMELINE_STALE", "Bài vừa thay đổi; chờ lưu rồi tải lại."
            )
        capability = secrets.token_hex(16)
        with self.lock:
            now = time.monotonic()
            self.snapshots = OrderedDict(
                (key, value)
                for key, value in self.snapshots.items()
                if value.expires_at > now
            )
            while len(self.snapshots) >= 32:
                self.snapshots.popitem(last=False)
            self.snapshots[capability] = TimelineSnapshot(
                manifest, source.fingerprint, media_paths, now + 600
            )
        return {
            "ok": True,
            "schema": 1,
            "device_id": self.device_id,
            "instance": self.instance,
            "local_execution": True,
            "manifest_fingerprint": manifest_hash,
            "context_fingerprint": base_context,
            "manifest": manifest.model_dump(mode="json"),
            "caption_review": caption_review(source.job, manifest),
            "preview": preview_description(source, manifest)
            | {"omits_voice_filters": omits_voice_filters},
            "expires_in_seconds": 600,
            "media": [
                {
                    "media_id": key,
                    "url": f"/api/editor/timeline/{capability}/media/{key}",
                    "representation": "registered_source",
                    "size_bytes": b.path.stat().st_size,
                    "content_type": CONTENT_TYPES[b.media.kind][b.path.suffix.lower()],
                }
                for key, b in media_paths.items()
            ],
        }

    def validate_snapshot(self, capability: str) -> dict:
        with self.lock:
            snapshot = (
                self.snapshots.get(capability) if JOB_ID.fullmatch(capability) else None
            )
        if snapshot is None:
            raise TimelineError("TIMELINE_NOT_FOUND", "Không có phiên xem này.", 404)
        if time.monotonic() >= snapshot.expires_at:
            raise TimelineError(
                "TIMELINE_EXPIRED", "Phiên xem đã hết hạn; tải lại timeline.", 410
            )
        if (
            self._playback(snapshot.manifest.job_id)[0].fingerprint
            != snapshot.context_fingerprint
        ):
            raise TimelineError("TIMELINE_STALE", "Bài dựng đã đổi; tải lại timeline.")
        for binding in snapshot.media.values():
            with verified_media(binding)[0]:
                pass
        if (
            self._playback(snapshot.manifest.job_id)[0].fingerprint
            != snapshot.context_fingerprint
        ):
            raise TimelineError("TIMELINE_STALE", "Bài vừa thay đổi; tải lại timeline.")
        return {
            "ok": True,
            "device_id": self.device_id,
            "instance": self.instance,
            "manifest_fingerprint": snapshot.manifest.fingerprint(),
        }

    def open_media(self, capability: str, media_id: str) -> tuple[BinaryIO, str]:
        with self.lock:
            snapshot = (
                self.snapshots.get(capability) if JOB_ID.fullmatch(capability) else None
            )
        if snapshot is None or media_id not in snapshot.media:
            raise TimelineError(
                "TIMELINE_MEDIA_NOT_FOUND", "Không có media được cấp cho bài này.", 404
            )
        if time.monotonic() >= snapshot.expires_at:
            raise TimelineError(
                "TIMELINE_EXPIRED", "Phiên xem đã hết hạn; tải lại timeline.", 410
            )
        if (
            self._playback(snapshot.manifest.job_id)[0].fingerprint
            != snapshot.context_fingerprint
        ):
            raise TimelineError("TIMELINE_STALE", "Bài dựng đã đổi; tải lại timeline.")
        opened = verified_media(snapshot.media[media_id])
        try:
            if (
                self._playback(snapshot.manifest.job_id)[0].fingerprint
                != snapshot.context_fingerprint
            ):
                raise TimelineError(
                    "TIMELINE_STALE", "Bài vừa thay đổi; chờ lưu rồi tải lại."
                )
            return opened
        except BaseException:
            opened[0].close()
            raise
