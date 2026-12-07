from __future__ import annotations

import json
import os
import re
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from draft_ai_agent.draft_store import DraftStore

from .capcut_env import default_capcut_drafts_dir, find_capcut_executable
from .draft_broll import (
    binding_for,
    clip_index,
    current_catalog_context,
    replace_native,
    review_local_source,
    review_nas_source,
    scene_parts,
)
from .editor_operations import file_lock, tree_revision
from .handoff_storage import publish_draft_copy
from .immutable_folders import ImmutableFolders
from .models import MediaAsset
from .project import fingerprint
from .timeline import (
    TimelineError,
    Timelines,
    TimelineScope,
    read_record,
    scoped_file,
    verified_media,
)


class RevisionCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    context: str = Field(pattern=r"^[a-f0-9]{64}$")
    revision: int = Field(ge=0)


class CapCutCopy(RevisionCommand):
    open_application: bool = False


class CaptionSave(RevisionCommand):
    clip_id: str = Field(pattern=r"^subtitle_[0-9]{4,6}$")
    text: str = Field(max_length=500)

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        value = value.replace("\r\n", "\n").replace("\r", "\n")
        if not value.strip() or any(
            c not in "\n\t" and unicodedata.category(c) in {"Cc", "Cs"} for c in value
        ):
            raise ValueError("Phụ đề cần có chữ và không chứa ký tự điều khiển.")
        return value


class SceneCommand(RevisionCommand):
    clip_id: str = Field(pattern=r"^video_[0-9]{4,6}$")


class SceneReview(SceneCommand):
    keep: bool


class BrollReplace(SceneCommand):
    source_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    request_id: str = Field(pattern=r"^[a-f0-9]{32}$")


class BrollLocalReplace(SceneCommand):
    request_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    scope_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: Literal[True]
    name: str = Field(min_length=1, max_length=160)

    @field_validator("name")
    @classmethod
    def local_name(cls, value: str) -> str:
        if value != value.strip() or any(
            c in "/\\:" or unicodedata.category(c) in {"Cc", "Cs"} for c in value
        ):
            raise ValueError("Chọn tên tệp video hợp lệ.")
        return value


def change_caption(native: dict, clip_id: str, text: str) -> str:
    tracks = native["tracks"]
    captions = [
        t["segments"]
        for t in tracks
        if t["type"] == "text" and t.get("name") == "Captions"
    ]
    index = int(clip_id.split("_")[1]) - 1
    if len(captions) != 1 or not 0 <= index < len(captions[0]):
        raise TimelineError(
            "CAPTION_NOT_FOUND", "Cụm phụ đề không còn trong bài dựng.", 404
        )
    material_id = captions[0][index]["material_id"]
    references = sum(
        s.get("material_id") == material_id for t in tracks for s in t["segments"]
    )
    matches = [m for m in native["materials"]["texts"] if m["id"] == material_id]
    if references != 1 or len(matches) != 1:
        raise TimelineError(
            "CAPTION_MATERIAL",
            "Cụm phụ đề dùng chung định dạng; sửa cụm này trong CapCut.",
        )
    material = matches[0]
    content = json.loads(material["content"])
    previous = content["text"]
    if text == previous:
        return previous
    styles = content.get("styles") or []
    if len(styles) == 1 and styles[0].get("range") == [0, len(previous)]:
        styles[0]["range"] = [0, len(text)]
    elif styles:
        # Preserve base style (index 0) across the full new text and re-match any keyword highlight styles cleanly
        base_style = dict(styles[0])
        base_style["range"] = [0, len(text)]
        new_styles = [base_style]
        kw_styles = [dict(st) for st in styles[1:] if isinstance(st, dict)]
        if kw_styles:
            lower_text = text.casefold()
            for kw_st in kw_styles:
                old_rng = kw_st.get("range")
                if (
                    isinstance(old_rng, list)
                    and len(old_rng) == 2
                    and 0 <= int(old_rng[0]) < int(old_rng[1]) <= len(previous)
                ):
                    token = previous[int(old_rng[0]) : int(old_rng[1])].strip()
                    if token:
                        pos = lower_text.find(token.casefold())
                        if pos >= 0:
                            kw_st["range"] = [pos, pos + len(token)]
                            new_styles.append(kw_st)
        content["styles"] = new_styles
    content["text"] = text
    material["content"] = json.dumps(content, ensure_ascii=False)
    return previous


class DraftRevisions:
    def __init__(self, timelines: Timelines, *, reviewer=review_nas_source):
        self.timelines = timelines
        self.store = DraftStore()
        self.reviewer = reviewer

    def has_revision_history(self, job_id: str) -> bool:
        folders = ImmutableFolders(self.timelines.jobs.base.folder(job_id), "ED")
        return any(
            folders.checked_path(path).is_file()
            for path in folders.root.glob("*/head.json")
        )

    def _state(self, job_id: str, context: str):
        source = self.timelines._load(job_id)
        if source.fingerprint != context:
            raise TimelineError(
                "DRAFT_CONTEXT_CHANGED", "Bài dựng đã đổi. Tải lại trước khi lưu."
            )
        return source, *self.branch(source, context)

    def branch(self, source, context):
        job_id = source.job.job_id
        folders = ImmutableFolders(self.timelines.jobs.base.folder(job_id), "ED")
        branch = folders.checked_path(folders.root / context[:16])
        head = folders.checked_path(branch / "head.json")
        state = (
            read_record(head, branch)
            if head.exists()
            else {
                "context": context,
                "history": [],
                "draft_id": "",
                "tree": "",
            }
        )
        if state["context"] != context:
            raise TimelineError(
                "DRAFT_CONTEXT_CHANGED", "Lịch sử không khớp bản gốc đang mở."
            )
        return folders, branch, head, state

    @staticmethod
    def undo_targets(history: list[dict]) -> dict:
        undone = {
            event["undone_revision"] for event in history if event.get("kind") == "undo"
        }
        return {
            event["clip_id"]: event
            for event in history
            if event.get("kind") == "replace" and event["revision"] not in undone
        }

    @staticmethod
    def receipt(state: dict) -> dict:
        history = state["history"]
        scene_edits = {
            event["clip_id"]: event
            for event in history
            if event.get("kind") in {"keep", "unkeep", "replace", "undo"}
        }
        return {
            "ok": True,
            "revision": len(history),
            "history": history,
            "has_local_draft": bool(state["draft_id"]),
            "can_undo": list(DraftRevisions.undo_targets(history)),
            "sources": {
                clip: selection["name"]
                for clip, selection in state.get("selections", {}).items()
            },
            "kept": [
                key for key, event in scene_edits.items() if event["kind"] == "keep"
            ],
        }

    def status(self, job_id: str, context: str) -> dict:
        _, _, _, _, state = self._state(job_id, context)
        return self.receipt(state)

    def playback(self, source):
        folders, branch, _, state = self.branch(source, source.fingerprint)
        selections = state.get("selections", {})
        history = state.get("history", [])
        has_caption_edits = any(
            event.get("kind") == "caption" for event in history if isinstance(event, dict)
        )
        if not selections and not has_caption_edits:
            return source
        current, _ = self.current_draft(source, folders, branch, state)
        _, native = self.store.load(current)
        shots = list(source.plan.shots)
        bindings = {(b.media.kind, b.media.sha256): b for b in source.scope.media}
        for clip_id, selected in sorted(selections.items()):
            i = clip_index(clip_id, shots)
            _, material = scene_parts(native, i)
            binding = binding_for(source, current, material, selected, i)
            bindings.setdefault(("video", binding.media.sha256), binding)
            asset = MediaAsset.model_validate(
                selected["asset"]
                | {
                    "path": str(binding.path),
                    "file_name": selected["name"],
                }
            )
            evidence = {
                k: v
                for k, v in (shots[i].source_evidence or {}).items()
                if k in {"script_start", "script_end"}
            }
            shots[i] = shots[i].model_copy(
                update={
                    "asset": asset,
                    "source_start_us": selected["start_us"],
                    "rationale": selected["rationale"],
                    "source_evidence": evidence,
                }
            )
        return replace(
            source,
            draft=current,
            native=native,
            plan=source.plan.model_copy(update={"shots": shots}),
            scope=TimelineScope(
                source.scope.inventory_fingerprint, tuple(bindings.values())
            ),
            fingerprint=fingerprint([source.fingerprint, selections]),
        )

    def update_broll(
        self, job_id: str, command: SceneCommand, *, upload=None, size=0
    ) -> dict:
        _, folders, branch, _, _ = self._state(job_id, command.context)
        with file_lock(folders.checked_path(branch / "write.lock")):
            source, folders, branch, head, state = self._state(job_id, command.context)
            self.check_revision(state, command.revision)
            i = clip_index(command.clip_id, source.plan.shots)
            current, current_tree = self.current_draft(source, folders, branch, state)
            _, native = self.store.load(current)
            segment, material = scene_parts(native, i)
            initial, _ = scene_parts(source.native, i)
            if segment["target_timerange"] != initial["target_timerange"]:
                raise TimelineError(
                    "DRAFT_SCENE_STALE", "Mốc cảnh đã đổi, tải lại bản dựng."
                )
            selected = dict(state.get("selections", {}))
            previous = selected.get(command.clip_id)
            binding = binding_for(source, current, material, previous, i)
            with verified_media(binding)[0]:
                pass
            reviewed = None
            if isinstance(command, (BrollReplace, BrollLocalReplace)):
                operation = folders.checked_path(
                    branch / ("a" + command.request_id[:16])
                )
                try:
                    operation.mkdir()
                except FileExistsError as exc:
                    raise TimelineError(
                        "DRAFT_ALREADY_SENT",
                        "Lượt này đã được gửi; không tự phân tích lại.",
                    ) from exc
                args = (self.timelines.jobs, source, current, native, state, i)
                if isinstance(command, BrollLocalReplace):
                    if upload is None:
                        raise TimelineError(
                            "DRAFT_UPLOAD_REQUIRED", "Chưa nhận được tệp video.", 400
                        )
                    reviewed = review_local_source(
                        *args, command, upload, size, operation
                    )
                else:
                    reviewed = self.reviewer(*args, command.source_hash, operation)
                if not reviewed["changed"]:
                    return self.receipt(state) | {
                        "changed": False,
                        "message": reviewed["reason"],
                        "usage": reviewed["usage"],
                    }
            else:
                undo = self.undo_targets(state["history"]).get(command.clip_id)
                if undo is None or previous != undo["selection"]:
                    raise TimelineError(
                        "DRAFT_UNDO_MISSING", "Cảnh này không có lượt thay để hoàn tác."
                    )

            draft_id = uuid4().hex[:12]
            target = folders.checked_path(branch / draft_id)
            self.store.clone(current, target, "", exclude_locks=True)
            _, updated = self.store.load(target)
            target_segment, _ = scene_parts(updated, i)
            decision = {"clip_id": command.clip_id}
            if reviewed:
                new = replace_native(updated, target, i, reviewed)
                selected[command.clip_id] = new
                decision.update(
                    kind="replace",
                    previous_selection=previous,
                    selection=new,
                    source_name=reviewed["name"],
                    usage=reviewed["usage"],
                    source_origin="pc"
                    if isinstance(command, BrollLocalReplace)
                    else "nas",
                )
                message = f"Đã thay cảnh bằng {reviewed['name']}. {reviewed['reason']}"
            else:
                restored = undo["previous_selection"]
                if restored is None:
                    selected.pop(command.clip_id, None)
                    target_segment["material_id"] = initial["material_id"]
                    target_segment["source_timerange"] = dict(
                        initial["source_timerange"]
                    )
                else:
                    selected[command.clip_id] = restored
                    target_segment["material_id"] = restored["material_id"]
                    target_segment["source_timerange"]["start"] = restored["start_us"]
                decision.update(kind="undo", undone_revision=undo["revision"])
                message = "Đã hoàn tác đúng cảnh; các chỉnh sửa khác vẫn giữ."
            restored_segment, restored_material = scene_parts(updated, i)
            bound = binding_for(
                source, target, restored_material, selected.get(command.clip_id), i
            )
            with verified_media(bound)[0]:
                time_range = restored_segment["source_timerange"]
                if (
                    time_range["start"] + time_range["duration"]
                    > bound.media.duration_us
                ):
                    raise TimelineError(
                        "DRAFT_SCENE_RANGE", "Đoạn đã chọn vượt thời lượng video."
                    )
            if {
                k: v
                for k, v in target_segment.items()
                if k not in {"material_id", "source_timerange"}
            } != {
                k: v
                for k, v in segment.items()
                if k not in {"material_id", "source_timerange"}
            } or tree_revision(current) != current_tree:
                raise TimelineError(
                    "DRAFT_SCENE_STALE", "Cảnh hoặc bản đang giữ đã đổi; chưa áp dụng."
                )
            if (target / "Timelines/project.json").is_file():
                self.store.refresh_clone_identity(target, updated)
            self.store.synchronize_after_edit(
                target, updated, display_name=f"Sunny · B-roll · {draft_id}"
            )
            _, saved = self.store.load(target)
            if saved != updated:
                raise TimelineError(
                    "DRAFT_SAVE_CHECK",
                    "Bản mới chưa khớp kiểm tra; bản trước giữ nguyên.",
                )
            if (
                reviewed
                and current_catalog_context(self.timelines.jobs, source, i)
                != reviewed["catalog_context"]
            ):
                return self.receipt(state) | {
                    "changed": False,
                    "message": "Danh mục hoặc nhãn sản phẩm đã đổi trong lượt kiểm tra. Tải lại kho rồi chọn video.",
                    "usage": reviewed["usage"],
                }
            result = self.commit(
                job_id,
                command.context,
                head,
                state,
                decision,
                draft_id=draft_id,
                tree=tree_revision(target),
                selections=selected,
            )
            return result | {
                "changed": True,
                "message": message,
                "usage": reviewed["usage"] if reviewed else None,
            }

    @staticmethod
    def _capcut_copy_paths(job_id, folders, branch, state, tree):
        root = default_capcut_drafts_dir(create=False).resolve()
        if str(root).startswith("\\\\") or os.name != "nt":
            raise TimelineError(
                "CAPCUT_DRAFTS_LOCAL",
                "Chọn thư mục draft CapCut trên ổ đĩa của PC này.",
            )
        import ctypes

        if ctypes.windll.kernel32.GetDriveTypeW(str(root.anchor)) != 3:
            raise TimelineError(
                "CAPCUT_DRAFTS_LOCAL", "Đưa draft vào ổ đĩa cục bộ, không ghi NAS."
            )
        draft_id = state["draft_id"] or "b" + tree[:11]
        target = root / f"Sunny-{job_id[:6]}-{draft_id[:8]}"
        return target, folders.checked_path(branch / f"x{draft_id}.json")

    def _verify_capcut_copy(self, target: Path, record: Path, branch: Path, tree: str):
        receipt = read_record(record, branch)
        if receipt["root"] != str(target.parent) or receipt["tree"] != tree:
            raise TimelineError(
                "CAPCUT_COPY_CHANGED",
                "Thư mục CapCut đã đổi; kiểm tra bản đã đưa vào CapCut trước khi tiếp tục.",
            )
        scoped_file(target / "draft_content.json", target.parent)
        _, destination = self.store.load(target)
        if destination["id"] != receipt["timeline"]:
            raise TimelineError(
                "CAPCUT_COPY_CHANGED",
                "Tên này đang thuộc draft khác. Giữ nguyên draft hiện có.",
            )
        return receipt

    @contextmanager
    def handoff_source(self, job_id: str, command: RevisionCommand) -> Iterator[Path]:
        _, folders, branch, _, _ = self._state(job_id, command.context)
        with file_lock(folders.checked_path(branch / "write.lock")):
            source, folders, branch, _, state = self._state(job_id, command.context)
            self.check_revision(state, command.revision)
            _, tree = self.current_draft(source, folders, branch, state)
            target, receipt = self._capcut_copy_paths(
                job_id, folders, branch, state, tree
            )
            if not receipt.is_file():
                raise TimelineError(
                    "CAPCUT_COPY_REQUIRED",
                    "Bấm Mở CapCut và kiểm tra đúng bản đang xem trước khi bàn giao.",
                )
            self._verify_capcut_copy(target, receipt, branch, tree)
            yield target

    def prepare_capcut(self, job_id: str, command: RevisionCommand) -> dict:
        _, folders, branch, _, _ = self._state(job_id, command.context)
        with file_lock(folders.checked_path(branch / "write.lock")):
            source, folders, branch, _, state = self._state(job_id, command.context)
            self.check_revision(state, command.revision)
            current, current_tree = self.current_draft(source, folders, branch, state)
            base_copy = not state["draft_id"]
            target, receipt_path = self._capcut_copy_paths(
                job_id, folders, branch, state, current_tree
            )
            name = target.name
            if receipt_path.exists():
                receipt = self._verify_capcut_copy(
                    target, receipt_path, branch, current_tree
                )
                return {
                    "ok": True,
                    "name": name,
                    "already_prepared": True,
                    "copy_changed": tree_revision(target) != receipt["published"],
                }
            result = publish_draft_copy(
                current,
                target,
                portable=False,
                display_name=name,
                new_identity=base_copy,
            )
            _, local = self.store.load(target)
            _, original = self.store.load(current)
            identity_changed = local["id"] != original["id"]
            if (
                identity_changed != base_copy
                or local["tracks"] != original["tracks"]
                or tree_revision(current) != current_tree
                or self.timelines._load(job_id).fingerprint != command.context
            ):
                raise TimelineError(
                    "CAPCUT_COPY_UNVERIFIED",
                    "Đã tạo thư mục thử nhưng chưa xác nhận được nội dung copy.",
                )
            self.store.write_json_atomic(
                receipt_path,
                {
                    "root": str(target.parent),
                    "tree": current_tree,
                    "timeline": local["id"],
                    "published": result["revision"],
                },
            )
            return {"ok": True, "name": name, "already_prepared": False}

    def open_in_capcut(self, job_id: str, command: CapCutCopy) -> dict:
        result = self.prepare_capcut(job_id, command)
        if not command.open_application:
            return result
        try:
            executable = find_capcut_executable()
            if executable is None:
                return result | {"application_opened": False}
            os.startfile(str(executable))
        except OSError:
            return result | {"application_opened": False}
        return result | {"application_opened": True}

    @staticmethod
    def check_revision(state: dict, expected: int) -> None:
        if len(state["history"]) != expected:
            raise TimelineError(
                "DRAFT_REVISION_CONFLICT",
                "Bản nháp đã đổi. Bấm nạp nháp để tiếp tục; chữ đang nhập vẫn giữ.",
            )
        if expected >= 5000:
            raise TimelineError(
                "DRAFT_HISTORY_LIMIT", "Bản nháp đã đạt giới hạn lịch sử."
            )

    @staticmethod
    def current_draft(source, folders, branch, state):
        current = source.draft
        if state["draft_id"]:
            if not re.fullmatch(r"[a-f0-9]{12}", state["draft_id"]):
                raise ValueError("Mã thư mục draft không hợp lệ.")
            current = folders.checked_path(branch / state["draft_id"])
        scoped_file(current / "draft_content.json", folders.base)
        current_tree = tree_revision(current)
        if state["tree"] and current_tree != state["tree"]:
            raise TimelineError(
                "DRAFT_EXTERNALLY_CHANGED",
                "Draft nháp đã được chỉnh bên ngoài. Giữ nguyên các thay đổi trong CapCut.",
            )
        return current, current_tree

    def commit(self, job_id, context, head, state, event, **changes):
        if self.timelines._load(job_id).fingerprint != context:
            raise TimelineError(
                "DRAFT_CONTEXT_CHANGED",
                "Bài dựng đã đổi lúc lưu. Bản trước giữ nguyên.",
            )
        history = state["history"]
        updated = (
            state
            | changes
            | {
                "history": [
                    *history,
                    event
                    | {
                        "revision": len(history) + 1,
                        "saved_at": datetime.now(UTC).isoformat(),
                    },
                ],
            }
        )
        self.store.write_json_atomic(head, updated)
        return self.receipt(updated)

    def review_scene(self, job_id: str, command: SceneReview) -> dict:
        _, folders, branch, _, _ = self._state(job_id, command.context)
        with file_lock(folders.checked_path(branch / "write.lock")):
            source, folders, branch, head, state = self._state(job_id, command.context)
            self.check_revision(state, command.revision)
            index = clip_index(command.clip_id, source.plan.shots)
            shot = source.plan.shots[index]
            selection = state.get("selections", {}).get(command.clip_id)
            if not selection and (shot.source_evidence or {}).get("placeholder"):
                raise TimelineError("DRAFT_SCENE_EMPTY", "Cảnh chưa có video để giữ.")
            current, current_tree = self.current_draft(source, folders, branch, state)
            if (command.clip_id in self.receipt(state)["kept"]) == command.keep:
                return self.receipt(state)
            _, native = self.store.load(current)
            segment, material = scene_parts(native, index)
            start = selection["start_us"] if selection else shot.source_start_us
            if (
                max(
                    abs(segment["target_timerange"]["start"] - shot.target_start_us),
                    abs(segment["target_timerange"]["duration"] - shot.duration_us),
                    abs(segment["source_timerange"]["start"] - start),
                )
                > 1
            ):
                raise TimelineError(
                    "DRAFT_SCENE_STALE", "Cảnh trong draft không còn khớp bài đang xem."
                )
            binding = binding_for(source, current, material, selection, index)
            with verified_media(binding)[0]:
                evidence = fingerprint(
                    {
                        "sha256": binding.media.sha256,
                        "target": segment["target_timerange"],
                        "source": segment["source_timerange"],
                        "geometry": segment.get("clip"),
                        "voice": source.plan.audio.source_hash,
                    }
                )
            if tree_revision(current) != current_tree:
                raise TimelineError(
                    "DRAFT_EXTERNALLY_CHANGED",
                    "Draft vừa đổi; tải lại trước khi duyệt cảnh.",
                )
            return self.commit(
                job_id,
                command.context,
                head,
                state,
                {
                    "kind": "keep" if command.keep else "unkeep",
                    "clip_id": command.clip_id,
                    "scene_fingerprint": evidence,
                },
            )

    def save(self, job_id: str, command: CaptionSave) -> dict:
        _, folders, branch, _, _ = self._state(job_id, command.context)
        with file_lock(folders.checked_path(branch / "write.lock")):
            source, folders, branch, head, state = self._state(job_id, command.context)
            self.check_revision(state, command.revision)
            current, current_tree = self.current_draft(source, folders, branch, state)
            _, native = self.store.load(current)
            previous = change_caption(native, command.clip_id, command.text)
            if previous == command.text:
                return self.receipt(state)

            draft_id = uuid4().hex[:12]
            target = folders.checked_path(branch / draft_id)
            self.store.clone(current, target, "", exclude_locks=True)
            _, native = self.store.load(target)
            if change_caption(native, command.clip_id, command.text) != previous:
                raise TimelineError(
                    "DRAFT_EXTERNALLY_CHANGED",
                    "Draft vừa đổi trong lúc lưu. Bản trước giữ nguyên.",
                )
            if (target / "Timelines/project.json").is_file():
                self.store.refresh_clone_identity(target, native)
            self.store.synchronize_after_edit(
                target, native, display_name=f"Sunny · Phụ đề · {draft_id}"
            )
            _, saved = self.store.load(target)
            if saved != native or tree_revision(current) != current_tree:
                raise TimelineError(
                    "DRAFT_SAVE_CHECK",
                    "Bản mới chưa khớp kiểm tra; bản trước giữ nguyên.",
                )
            return self.commit(
                job_id,
                command.context,
                head,
                state,
                {
                    "kind": "caption",
                    "clip_id": command.clip_id,
                    "previous": previous,
                    "text": command.text,
                },
                draft_id=draft_id,
                tree=tree_revision(target),
            )
