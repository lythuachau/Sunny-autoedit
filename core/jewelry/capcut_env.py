from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def default_capcut_local_appdata() -> Path:
    override = os.environ.get("CAPCUT_JEWELRY_LOCALAPPDATA", "").strip()
    if override:
        return Path(override).expanduser().resolve() / "CapCut"
    local_appdata = os.environ.get("LOCALAPPDATA", "").strip()
    if local_appdata:
        return Path(local_appdata).expanduser().resolve() / "CapCut"
    return (Path.home() / "AppData" / "Local" / "CapCut").resolve()


def default_capcut_drafts_dir(*, create: bool = True) -> Path:
    override = os.environ.get("CAPCUT_JEWELRY_DRAFTS_DIR", "").strip()
    if override:
        drafts_dir = Path(override).expanduser().resolve()
    else:
        drafts_dir = (
            default_capcut_local_appdata()
            / "User Data"
            / "Projects"
            / "com.lveditor.draft"
        )
    if create:
        try:
            drafts_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    return drafts_dir


def find_capcut_executable() -> Path | None:
    override = os.environ.get("CAPCUT_JEWELRY_EXE_PATH", "").strip()
    if override:
        p = Path(override).expanduser()
        if p.is_file():
            return p.resolve()
        if override == "__NONE__":
            return None

    capcut_root = default_capcut_local_appdata()
    candidates: list[Path] = [
        capcut_root / "Apps" / "CapCut.exe",
        capcut_root / "CapCut.exe",
    ]
    apps_dir = capcut_root / "Apps"
    if apps_dir.is_dir():
        try:
            version_exes = sorted(
                apps_dir.glob("*/CapCut.exe"),
                key=lambda item: item.stat().st_mtime,
                reverse=True,
            )
            candidates.extend(version_exes)
        except OSError:
            pass

    for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
        prog = os.environ.get(env_key, "").strip()
        if prog:
            candidates.append(Path(prog) / "CapCut" / "CapCut.exe")
            candidates.append(Path(prog) / "CapCut" / "Apps" / "CapCut.exe")

    for cand in candidates:
        try:
            if cand.is_file():
                return cand.resolve()
        except OSError:
            continue
    return None


def find_capcut_installer(project_root: str | Path = "") -> Path | None:
    search_dirs: list[Path] = []
    if str(project_root).strip():
        nas_root = Path(str(project_root).strip())
        search_dirs.extend(
            [
                nas_root / "02_DANH_MỤC" / "CAPCUT_SETUP",
                nas_root / "02_DANH_MUC" / "CAPCUT_SETUP",
                nas_root,
            ]
        )
    tool_root = Path(__file__).resolve().parents[2]
    search_dirs.extend(
        [
            tool_root,
            tool_root.parent,
            Path("E:/capcut rv"),
            Path.home() / "Downloads",
        ]
    )
    for folder in search_dirs:
        try:
            if not folder.is_dir():
                continue
            for pattern in ("*CapCut*installer*.exe", "*CapCut*Setup*.exe", "CapCut*.exe"):
                matches = sorted(
                    folder.glob(pattern),
                    key=lambda p: p.stat().st_mtime,
                    reverse=True,
                )
                for m in matches:
                    if m.is_file() and m.name.lower() != "capcut.exe":
                        return m.resolve()
        except OSError:
            continue
    return None


def check_capcut_environment(project_root: str | Path = "") -> dict:
    drafts_dir = default_capcut_drafts_dir(create=True)
    exe = find_capcut_executable()
    installer = find_capcut_installer(project_root)
    installed = exe is not None
    return {
        "installed": installed,
        "executable_path": str(exe) if exe else "",
        "drafts_dir": str(drafts_dir),
        "drafts_dir_exists": drafts_dir.is_dir(),
        "installer_path": str(installer) if installer else "",
        "status_text": (
            f"🟢 CapCut PC sẵn sàng · com.lveditor.draft: {drafts_dir}"
            if installed
            else f"🟠 Chưa có CapCut PC trên máy này (Đã tạo sẵn {drafts_dir} · Bấm Cài CapCut PC để cài)"
        ),
    }


def ensure_or_install_capcut(
    project_root: str | Path = "", *, auto_launch_installer: bool = True
) -> dict:
    status = check_capcut_environment(project_root)
    if status["installed"]:
        return status | {
            "installer_launched": False,
            "message": f"Máy này đã cài sẵn CapCut PC ({status['executable_path']}) và sẵn sàng thư mục {status['drafts_dir']}.",
        }
    if not auto_launch_installer:
        return status | {
            "installer_launched": False,
            "message": f"Chưa phát hiện CapCut.exe; đã khởi tạo sẵn thư mục {status['drafts_dir']} để tool vẫn dựng độc lập bình thường.",
        }
    installer_path = status.get("installer_path", "")
    if installer_path and Path(installer_path).is_file():
        subprocess.Popen([installer_path], close_fds=True)
        return status | {
            "installer_launched": True,
            "message": f"Đã khởi chạy bộ cài CapCut PC ({Path(installer_path).name}). Trong lúc chờ cài, thư mục {status['drafts_dir']} đã sẵn sàng để dựng độc lập!",
        }
    winget = shutil.which("winget")
    if winget:
        subprocess.Popen(
            [
                winget,
                "install",
                "--id",
                "ByteDance.CapCut",
                "-e",
                "--accept-source-agreements",
                "--accept-package-agreements",
            ],
            close_fds=True,
        )
        return status | {
            "installer_launched": True,
            "message": f"Đang tự động cài đặt CapCut PC qua Windows Winget. Thư mục {status['drafts_dir']} đã được tạo sẵn!",
        }
    return status | {
        "installer_launched": False,
        "message": (
            f"Đã tạo sẵn thư mục nháp {status['drafts_dir']} để tool chạy độc lập. "
            "Để cài tự động 1-Click, hãy đặt file bộ cài CapCut_installer.exe vào thư mục NAS 02_DANH_MỤC/CAPCUT_SETUP hoặc thư mục Tool."
        ),
    }


DRAFTPATH_PLACEHOLDER = (
    "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##"
)


def _portabilize_internal_bundle_paths(value, draft_dir: Path):
    if isinstance(value, dict):
        return {
            k: _portabilize_internal_bundle_paths(v, draft_dir)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_portabilize_internal_bundle_paths(v, draft_dir) for v in value]
    if isinstance(value, str):
        norm = value.replace("\\", "/")
        prefixes = {
            draft_dir.as_posix().rstrip("/"),
            str(draft_dir).replace("\\", "/").rstrip("/"),
        }
        for pfx in prefixes:
            if not pfx:
                continue
            for rel_folder in ("Resources/", "subdraft/"):
                needle = f"{pfx}/{rel_folder}"
                if needle in norm:
                    tail = norm.split(needle, 1)[1]
                    return f"{DRAFTPATH_PLACEHOLDER}/{rel_folder}{tail}"
    return value


def _rewrite_copied_draft_internal_paths(
    src_dir: Path, dst_dir: Path, *, portable_bundle_refs: bool = False
) -> None:
    try:
        import json

        from draft_ai_agent.draft_store import DraftStore

        store = DraftStore()
        store._rewrite_internal_paths(dst_dir, src_dir, dst_dir)
        if portable_bundle_refs:
            for json_path in dst_dir.rglob("*.json"):
                if not json_path.is_file() or json_path.stat().st_size > 30_000_000:
                    continue
                try:
                    raw_val = store.read_json(json_path)
                    port_val = _portabilize_internal_bundle_paths(raw_val, dst_dir)
                    if port_val != raw_val:
                        store.write_json_atomic(json_path, port_val)
                except (OSError, json.JSONDecodeError, ValueError):
                    continue
        _, content = store.load(dst_dir)
        content["path"] = str(dst_dir)
        store.synchronize_after_edit(dst_dir, content)
    except Exception:
        pass


def sync_draft_between_local_and_nas(
    built_draft_dir: Path,
    *,
    nas_delivery_dir: Path | None = None,
    local_drafts_dir: Path | None = None,
    local_first: bool = False,
) -> dict:
    """Ensure the finished CapCut draft folder exists in BOTH:
    1) Local machine's `%LOCALAPPDATA%\\CapCut\\User Data\\Projects\\com.lveditor.draft\\<Draft_Name>`
    2) NAS delivery folder `03_BÀN_GIAO\\<YYYY-MM-DD>\\<Draft_Name>`
    so the local machine sees it immediately in CapCut PC and Editors on other PCs can drag it from NAS into their `com.lveditor.draft`.
    """
    from .handoff_storage import publish_draft_copy

    built_draft_dir = built_draft_dir.resolve()
    draft_name = built_draft_dir.name
    nas_draft_path = (Path(nas_delivery_dir).resolve() / draft_name) if nas_delivery_dir is not None else None
    if local_first:
        target_local_root = (local_drafts_dir or default_capcut_drafts_dir(create=True)).resolve()
        local_path = target_local_root / draft_name
        local_result = publish_draft_copy(built_draft_dir, local_path, portable=False)
        result = {
            "draft_name": draft_name,
            "local_draft_path": str(local_path),
            "local_revision": local_result["revision"],
            "local_draft_fingerprint": local_result.get("draft_fingerprint", ""),
            "local_sync_status": "ready",
            "nas_draft_path": str(nas_draft_path) if nas_draft_path else "",
            "nas_revision": "",
            "local_base_nas_revision": "",
            "nas_draft_fingerprint": "",
            "nas_sync_status": "not_requested",
        }
        if nas_draft_path is not None:
            try:
                nas_result = publish_draft_copy(local_path, nas_draft_path, portable=True)
                result.update(
                    nas_revision=nas_result["revision"],
                    local_base_nas_revision=nas_result["revision"],
                    nas_draft_fingerprint=nas_result.get("draft_fingerprint", ""),
                    nas_backup_path=nas_result.get("backup_path", ""),
                    nas_sync_status="ready",
                )
            except (OSError, ValueError) as error:
                result.update(nas_sync_status="pending", nas_sync_error=str(error))
        return result
    nas_result = {}
    if nas_draft_path is not None:
        nas_result = publish_draft_copy(built_draft_dir, nas_draft_path, portable=True)
        built_draft_dir = nas_draft_path
    target_local_root = (local_drafts_dir or default_capcut_drafts_dir(create=True)).resolve()
    local_draft_path = target_local_root / draft_name
    try:
        local_result = publish_draft_copy(built_draft_dir, local_draft_path, portable=False)
    except (OSError, ValueError) as error:
        if nas_draft_path is None:
            raise
        return {
            "draft_name": draft_name, "local_draft_path": "",
            "nas_draft_path": str(nas_draft_path), "nas_revision": nas_result["revision"],
            "nas_draft_fingerprint": nas_result.get("draft_fingerprint", ""),
            "nas_sync_status": "ready", "local_sync_status": "failed",
            "local_sync_error": str(error), "nas_backup_path": nas_result.get("backup_path", ""),
        }
    return {
        "draft_name": draft_name,
        "local_draft_path": str(local_draft_path),
        "nas_draft_path": str(nas_draft_path) if nas_draft_path else "",
        "nas_revision": nas_result.get("revision", ""),
        "local_base_nas_revision": nas_result.get("revision", ""),
        "nas_draft_fingerprint": nas_result.get("draft_fingerprint", ""),
        "local_draft_fingerprint": local_result.get("draft_fingerprint", ""),
        "local_revision": local_result["revision"],
        "nas_backup_path": nas_result.get("backup_path", ""),
        "nas_sync_status": "ready" if nas_draft_path else "not_requested",
        "local_sync_status": "ready",
    }


def sync_local_pc_draft_to_nas(local_draft_dir: Path, nas_draft_dir: Path, *, expected_revision: str | None = None) -> dict:
    from .editor_operations import tree_revision
    from .handoff_storage import publish_draft_copy

    src, dst = Path(local_draft_dir).resolve(), Path(nas_draft_dir).resolve()
    revision = expected_revision if expected_revision is not None else (tree_revision(dst) if dst.exists() else "")
    result = publish_draft_copy(src, dst, expected_revision=revision, portable=True)
    return result | {"local_draft_path": str(src), "nas_draft_path": str(dst), "nas_revision": result["revision"]}


def archive_superseded_draft(draft_dir: Path, archive_root: Path) -> str:
    """Move an unedited superseded draft folder into `archive_root` so CapCut PC home screen stays clean."""
    target = Path(draft_dir)
    if not target.exists() or not target.is_dir():
        return ""
    archive_root = Path(archive_root).resolve()
    archive_root.mkdir(parents=True, exist_ok=True)
    dest = archive_root / target.name
    if dest.exists():
        from uuid import uuid4

        dest = archive_root / f"{target.name}_{uuid4().hex[:8]}"
    try:
        shutil.move(str(target), str(dest))
        return str(dest)
    except OSError:
        return ""
