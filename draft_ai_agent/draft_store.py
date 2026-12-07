from __future__ import annotations

import json
import shutil
import time
import uuid
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any

from .utils import replace_file_atomic


class DraftStore:
    def refresh_clone_identity(self, output: Path, content: dict) -> dict:
        output = output.resolve()
        project = self.read_json(output / "Timelines/project.json")
        old_timeline, old_project = content["id"], project["id"]
        if project.get("main_timeline_id") != old_timeline or len(project.get("timelines", [])) != 1:
            raise ValueError("Cần một timeline chính để đổi định danh clone")
        new_timeline, new_project = str(uuid.uuid4()).upper(), str(uuid.uuid4()).upper()
        old_dir = (output / "Timelines" / old_timeline).resolve()
        new_dir = (output / "Timelines" / new_timeline).resolve()
        if not old_dir.is_relative_to(output) or not new_dir.is_relative_to(output) or not old_dir.is_dir() or new_dir.exists():
            raise ValueError("Đường dẫn timeline vượt clone hoặc đã tồn tại")
        paths = [p for p in output.rglob("*") if p.is_file() and p.suffix in {".json", ".bak", ".tmp"}]
        if any(not p.resolve().is_relative_to(output) for p in paths):
            raise ValueError("File liên kết ra ngoài clone; giữ nguyên để kiểm tra")
        old_dir.rename(new_dir)
        for path in paths:
            if path.is_relative_to(old_dir):
                path = new_dir / path.relative_to(old_dir)
            try:
                data = self.read_json(path)
            except (OSError, ValueError, UnicodeError):
                continue
            changed = False
            for original, replacement in ((old_timeline, new_timeline), (old_project, new_project)):
                data, updated = self._rewrite_value(data, {original}, replacement)
                changed |= updated
            if changed:
                self.write_json_atomic(path, data)
        self._rewrite_value(content, {old_timeline}, new_timeline)
        self._rewrite_value(content, {old_project}, new_project)
        return {"old_timeline_id": old_timeline, "new_timeline_id": new_timeline,
                "old_project_id": old_project, "new_project_id": new_project}

    def resolve_content_path(self, draft_path: str | Path) -> Path:
        value = Path(draft_path).expanduser().resolve()
        if value.is_file():
            if value.name != "draft_content.json":
                raise ValueError(f"Unsupported draft file: {value}")
            return value
        if not value.is_dir():
            raise FileNotFoundError(f"Draft path does not exist: {value}")

        project = value / "Timelines" / "project.json"
        if project.is_file():
            main_id = str(self.read_json(project).get("main_timeline_id", ""))
            if main_id:
                if Path(main_id).name != main_id or main_id in {".", ".."}:
                    raise ValueError("main_timeline_id không hợp lệ")
                main = value / "Timelines" / main_id / "draft_content.json"
                if main.is_file():
                    return main

        root_content = value / "draft_content.json"
        candidates: list[Path] = []
        if root_content.exists():
            candidates.append(root_content)
        candidates.extend((value / "Timelines").glob("*/draft_content.json"))
        candidates = [candidate for candidate in candidates if candidate.is_file()]
        if not candidates:
            raise FileNotFoundError(f"No draft_content.json found in: {value}")

        scored: list[tuple[int, int, float, Path]] = []
        for candidate in candidates:
            try:
                content = self.read_json(candidate)
                segment_count = sum(
                    len(track.get("segments", []))
                    for track in content.get("tracks", [])
                    if isinstance(track, dict)
                )
                scored.append(
                    (
                        1 if segment_count else 0,
                        segment_count,
                        candidate.stat().st_mtime,
                        candidate,
                    )
                )
            except (OSError, json.JSONDecodeError):
                continue
        if not scored:
            raise ValueError(f"No readable draft content found in: {value}")
        return max(scored, key=lambda item: item[:3])[3]

    def find_exact(self, root: Path, name: str) -> Path:
        matches = []
        for directory in self.iter_drafts(root):
            display = self.display_name(directory)
            if str(display).casefold() == name.casefold():
                matches.append(directory)
        if len(matches) != 1:
            raise ValueError(f"Cần đúng một draft có tên hiển thị {name!r}; tìm thấy {len(matches)}. Hãy chỉ định đường dẫn.")
        return matches[0]

    def display_name(self, directory: Path) -> str:
        meta = directory / "draft_meta_info.json"
        return str(self.read_json(meta).get("draft_name") or directory.name) if meta.is_file() else directory.name

    def load(self, draft_path: str | Path) -> tuple[Path, dict[str, Any]]:
        content_path = self.resolve_content_path(draft_path)
        content = self.read_json(content_path)
        if not isinstance(content.get("tracks"), list):
            raise ValueError(f"Invalid CapCut draft structure: {content_path}")
        return content_path, content

    @staticmethod
    def draft_dir_for_content(content_path: Path) -> Path:
        if content_path.parent.parent.name == "Timelines":
            return content_path.parents[2]
        return content_path.parent

    def iter_drafts(self, root: str | Path) -> list[Path]:
        root_path = Path(root).expanduser().resolve()
        if not root_path.is_dir():
            raise FileNotFoundError(f"Draft root does not exist: {root_path}")
        drafts: list[Path] = []
        for child in root_path.iterdir():
            if not child.is_dir():
                continue
            try:
                self.resolve_content_path(child)
            except (FileNotFoundError, ValueError):
                continue
            drafts.append(child)
        return sorted(drafts, key=lambda path: path.stat().st_mtime)

    def clone(self, source: str | Path, output: str | Path | None, suffix: str, *, exclude_locks: bool = False) -> Path:
        source_dir = Path(source).expanduser().resolve()
        if source_dir.is_file():
            source_dir = source_dir.parent
        if not source_dir.is_dir():
            raise FileNotFoundError(f"Source draft does not exist: {source_dir}")

        if output:
            target = Path(output).expanduser().resolve()
        else:
            base = source_dir.with_name(
                f"{source_dir.name}{suffix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            )
            target = base
            counter = 2
            while target.exists():
                target = base.with_name(f"{base.name}_{counter}")
                counter += 1

        if target == source_dir or source_dir in target.parents:
            raise ValueError(
                "Output draft must not be the source or a child of the source"
            )
        if target.exists():
            raise FileExistsError(f"Output draft already exists: {target}")

        shutil.copytree(source_dir, target, ignore=shutil.ignore_patterns("*.lock", "draft_lock") if exclude_locks else None)
        self._rewrite_internal_paths(target, source_dir, target)
        self._refresh_identity(target)
        return target

    def save_content(
        self,
        content_path: Path,
        content: dict[str, Any],
        draft_dir: Path,
    ) -> list[Path]:
        targets = {content_path.resolve()}
        content_id = str(content.get("id", ""))
        root_content = draft_dir / "draft_content.json"
        if root_content.exists():
            try:
                root_data = self.read_json(root_content)
                if root_data.get("tracks") and (
                    not content_id or str(root_data.get("id", "")) == content_id
                ):
                    targets.add(root_content.resolve())
            except (OSError, json.JSONDecodeError):
                pass

        if content_id:
            timeline_content = (
                draft_dir / "Timelines" / content_id / "draft_content.json"
            )
            if timeline_content.exists():
                targets.add(timeline_content.resolve())

        for target in targets:
            self.write_json_atomic(target, content)
        return sorted(targets)

    def synchronize_after_edit(
        self,
        draft_dir: Path,
        content: dict[str, Any],
        *,
        display_name: str | None = None,
    ) -> list[Path]:
        synchronized: set[Path] = set()
        duration_us = int(content.get("duration", 0) or 0)
        if duration_us > 0:
            content["export_range"] = {"start": 0, "duration": duration_us}

        project_path = draft_dir / "Timelines" / "project.json"
        main_timeline_id = ""
        if project_path.exists():
            try:
                proj_data = self.read_json(project_path)
                main_timeline_id = str(proj_data.get("main_timeline_id", "") or "")
            except (OSError, json.JSONDecodeError, ValueError):
                main_timeline_id = ""

        content_id = str(content.get("id", "") or "")
        timeline_ids = [
            tid
            for tid in dict.fromkeys((main_timeline_id, content_id))
            if tid and Path(tid).name == tid and tid not in {".", ".."}
        ]
        containers = [draft_dir]
        for tid in timeline_ids:
            timeline_dir = draft_dir / "Timelines" / tid
            if timeline_dir.is_dir():
                containers.append(timeline_dir)

        for container in containers:
            for name in (
                "draft_content.json",
                "draft_content.json.bak",
                "template.json",
                "template.tmp",
                "template-2.tmp",
            ):
                target = container / name
                if name == "draft_content.json" or target.exists():
                    self.write_json_atomic(target, content)
                    synchronized.add(target.resolve())

            patch_dir = container / "attachment" / "patch"
            if patch_dir.is_dir():
                for name in ("mini_draft.json", "patch.json"):
                    target = patch_dir / name
                    if target.exists():
                        target.unlink()

        now_us = time.time_ns() // 1_000
        if project_path.exists():
            try:
                project = self.read_json(project_path)
                project["update_time"] = now_us
                for timeline in project.get("timelines", []):
                    if str(timeline.get("id", "")) in set(timeline_ids):
                        timeline["update_time"] = now_us
                self.write_json_atomic(project_path, project)
                synchronized.add(project_path.resolve())
                project_backup = project_path.with_suffix(".json.bak")
                if project_backup.exists():
                    self.write_json_atomic(project_backup, project)
                    synchronized.add(project_backup.resolve())
            except (OSError, json.JSONDecodeError, ValueError):
                pass

        meta_path = draft_dir / "draft_meta_info.json"
        if meta_path.exists():
            try:
                meta = self.read_json(meta_path)
                meta["draft_name"] = display_name or draft_dir.name
                meta["draft_fold_path"] = draft_dir.as_posix()
                meta["draft_root_path"] = draft_dir.parent.as_posix()
                meta["tm_draft_modified"] = now_us
                meta["tm_duration"] = duration_us
                self.write_json_atomic(meta_path, meta)
                synchronized.add(meta_path.resolve())
            except (OSError, json.JSONDecodeError, ValueError):
                pass
        return sorted(synchronized)

    @staticmethod
    def read_json(path: Path) -> dict[str, Any]:
        with path.open("r", encoding="utf-8-sig") as handle:
            value = json.load(handle)
        if not isinstance(value, dict):
            raise ValueError(f"Expected a JSON object in: {path}")
        return value

    @staticmethod
    def write_json_atomic(path: Path, value: dict[str, Any]) -> None:
        temporary = path.with_suffix(path.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, separators=(",", ":"))
        replace_file_atomic(temporary, path)

    def _refresh_identity(self, draft_dir: Path) -> None:
        meta_path = draft_dir / "draft_meta_info.json"
        if meta_path.exists():
            try:
                meta = self.read_json(meta_path)
                now_us = time.time_ns() // 1_000
                meta["draft_id"] = str(uuid.uuid4()).upper()
                meta["draft_name"] = draft_dir.name
                meta["draft_fold_path"] = draft_dir.as_posix()
                meta["draft_root_path"] = str(draft_dir.parent)
                meta["draft_need_rename_folder"] = False
                meta["tm_draft_create"] = now_us
                meta["tm_draft_modified"] = now_us
                self.write_json_atomic(meta_path, meta)
            except (OSError, json.JSONDecodeError, ValueError):
                pass

        for content_path in [
            draft_dir / "draft_content.json",
            *(draft_dir / "Timelines").glob("*/draft_content.json"),
        ]:
            if not content_path.exists():
                continue
            try:
                content = self.read_json(content_path)
                if "path" in content:
                    content["path"] = str(draft_dir)
                self.write_json_atomic(content_path, content)
            except (OSError, json.JSONDecodeError, ValueError):
                continue

    def _rewrite_internal_paths(
        self,
        draft_dir: Path,
        source_dir: Path,
        target_dir: Path,
    ) -> None:
        source_values = {
            str(source_dir),
            source_dir.as_posix(),
            str(source_dir).replace("\\", "/"),
        }
        target_value = str(target_dir)
        for path in draft_dir.rglob("*.json"):
            if not path.is_file() or path.stat().st_size > 30_000_000:
                continue
            try:
                value = self.read_json(path)
            except (OSError, json.JSONDecodeError, ValueError):
                continue
            rewritten, changed = self._rewrite_value(
                deepcopy(value), source_values, target_value
            )
            if changed:
                self.write_json_atomic(path, rewritten)

    def _rewrite_value(
        self,
        value: Any,
        sources: set[str],
        target: str,
    ) -> tuple[Any, bool]:
        if isinstance(value, dict):
            changed = False
            for key, child in value.items():
                value[key], child_changed = self._rewrite_value(child, sources, target)
                changed = changed or child_changed
            return value, changed
        if isinstance(value, list):
            changed = False
            for index, child in enumerate(value):
                value[index], child_changed = self._rewrite_value(
                    child, sources, target
                )
                changed = changed or child_changed
            return value, changed
        if isinstance(value, str):
            rewritten = value
            for source in sources:
                rewritten = rewritten.replace(source, target)
            return rewritten, rewritten != value
        return value, False
