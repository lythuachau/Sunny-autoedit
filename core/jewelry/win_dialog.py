"""Foreground-elevated native Windows file/folder picker with UTF-8 JSON I/O."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

_DIALOG_TITLE_DEFAULT = "Sunny Studio — Chọn tệp trên ổ đĩa"
_REPO_ROOT = Path(__file__).resolve().parents[2]
_PICKER_LOCK = threading.Lock()


class DialogTimeoutError(ValueError):
    """Raised when a native file/folder dialog stays open past its timeout."""


def resolve_initial_dir(initial: str = "") -> str:
    cleaned = str(initial or "").strip().strip('"').strip("'")
    if cleaned and Path(cleaned).is_dir():
        return str(Path(cleaned).resolve())
    default_dir = Path(r"D:\Bao")
    if default_dir.is_dir():
        return str(default_dir)
    return str(Path.home())


def _focus_existing_dialog(window_title: str = _DIALOG_TITLE_DEFAULT) -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, window_title)
        if not hwnd:
            return
        last_popup = user32.GetLastActivePopup(hwnd) or hwnd
        fg = user32.GetForegroundWindow()
        cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
        fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        attached = False
        if fg_tid and fg_tid != cur_tid:
            attached = bool(user32.AttachThreadInput(fg_tid, cur_tid, True))
        try:
            user32.ShowWindow(last_popup, 9)  # SW_RESTORE
            user32.BringWindowToTop(last_popup)
            user32.SetForegroundWindow(last_popup)
            user32.SwitchToThisWindow(last_popup, True)
        finally:
            if attached:
                user32.AttachThreadInput(fg_tid, cur_tid, False)
    except Exception:
        pass


def is_interactive_default_desktop() -> bool:
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        u = ctypes.windll.user32
        k = ctypes.windll.kernel32
        hd = u.GetThreadDesktop(k.GetCurrentThreadId())
        if not hd:
            return False
        buf = ctypes.create_unicode_buffer(256)
        needed = wintypes.DWORD()
        if not u.GetUserObjectInformationW(hd, 2, buf, 512, ctypes.byref(needed)):
            return False
        return buf.value.strip().lower() == "default"
    except Exception:
        return False


def _run_tk_dialog_process(payload: dict, *, timeout_sec: int = 600) -> dict:
    if os.name != "nt":
        raise ValueError("Hộp thoại chọn tệp trực tiếp chỉ hỗ trợ Windows.")
    if not is_interactive_default_desktop():
        raise ValueError(
            "Máy chủ đang chạy ở chế độ nền (isolated desktop) nên không bật cửa sổ Windows rời; hãy chọn trực tiếp trên trình duyệt ổ đĩa ngay trong trang web."
        )
    if not _PICKER_LOCK.acquire(blocking=False):
        _focus_existing_dialog(payload.get("owner_title", _DIALOG_TITLE_DEFAULT))
        raise ValueError(
            "Hộp thoại chọn tệp đang mở sẵn trên màn hình (kiểm tra thanh Taskbar hoặc cửa sổ vừa bật lên)."
        )

    req_file = None
    out_file = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix="_picker_req.json",
            encoding="utf-8",
            delete=False,
        ) as rf:
            json.dump(payload, rf, ensure_ascii=False)
            req_file = Path(rf.name)
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix="_picker_out.json",
            encoding="utf-8",
            delete=False,
        ) as of:
            out_file = Path(of.name)

        env = os.environ.copy()
        repo_str = str(_REPO_ROOT)
        existing_pp = env.get("PYTHONPATH", "")
        if repo_str not in existing_pp.split(os.pathsep):
            env["PYTHONPATH"] = (
                f"{repo_str}{os.pathsep}{existing_pp}" if existing_pp else repo_str
            )

        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "core.jewelry.win_dialog",
                str(req_file),
                str(out_file),
            ],
            cwd=repo_str,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            _stdout, stderr = proc.communicate(timeout=timeout_sec)
        except subprocess.TimeoutExpired as exc:
            proc.kill()
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
            raise DialogTimeoutError(
                f"Hộp thoại chọn tệp đã tự đóng sau {max(1, timeout_sec // 60)} phút chờ. "
                "Anh bấm chọn lại hoặc dùng nút Dán đường dẫn ngay bên cạnh để quét tức thì."
            ) from exc

        if proc.returncode != 0:
            detail = (stderr or "").strip().splitlines()[-1] if (stderr or "").strip() else ""
            raise ValueError(
                f"Không mở được hộp thoại chọn tệp Windows{(': ' + detail) if detail else '.'}"
            )
        if not out_file.is_file():
            return {"cancelled": True, "paths": []}
        raw_out = out_file.read_text(encoding="utf-8").strip()
        if not raw_out:
            return {"cancelled": True, "paths": []}
        data = json.loads(raw_out)
        if isinstance(data, dict) and data.get("error"):
            raise ValueError(str(data["error"]))
        return {
            "cancelled": bool(data.get("cancelled", True)),
            "paths": [str(p) for p in (data.get("paths") or []) if str(p).strip()],
        }
    finally:
        _PICKER_LOCK.release()
        if req_file is not None:
            req_file.unlink(missing_ok=True)
        if out_file is not None:
            out_file.unlink(missing_ok=True)


def pick_files_windows(
    *,
    title: str = "Chọn video B-roll",
    filetypes: list[tuple[str, str]] | None = None,
    initial_dir: str = "",
    timeout_sec: int = 600,
) -> list[str]:
    result = _run_tk_dialog_process(
        {
            "mode": "files",
            "title": title,
            "filetypes": filetypes
            or [
                ("Video B-roll", "*.mp4 *.mov *.mkv *.webm *.avi *.m4v"),
                ("Tất cả tệp", "*.*"),
            ],
            "initial_dir": resolve_initial_dir(initial_dir),
            "owner_title": _DIALOG_TITLE_DEFAULT,
        },
        timeout_sec=timeout_sec,
    )
    if result.get("cancelled"):
        return []
    return list(result.get("paths") or [])


def pick_folder_windows(
    *,
    title: str = "Chọn thư mục chứa video B-roll",
    initial_dir: str = "",
    timeout_sec: int = 600,
) -> str:
    result = _run_tk_dialog_process(
        {
            "mode": "folder",
            "title": title,
            "initial_dir": resolve_initial_dir(initial_dir),
            "owner_title": _DIALOG_TITLE_DEFAULT,
        },
        timeout_sec=timeout_sec,
    )
    if result.get("cancelled") or not result.get("paths"):
        return ""
    return str(result["paths"][0])


def _child_elevate_and_run(req_path: Path, out_path: Path) -> int:
    payload = json.loads(req_path.read_text(encoding="utf-8"))
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

    import tkinter as tk
    from tkinter import filedialog

    cursor_x, cursor_y = 200, 160
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        pt = wintypes.POINT()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            cursor_x, cursor_y = int(pt.x), int(pt.y)

    root = tk.Tk()
    root.title(str(payload.get("owner_title") or _DIALOG_TITLE_DEFAULT))
    root.geometry(f"1x1+{cursor_x}+{cursor_y}")
    root.attributes("-alpha", 0.01)
    root.attributes("-topmost", True)
    root.update_idletasks()
    root.deiconify()
    root.update()

    if os.name == "nt":
        import ctypes

        user32 = ctypes.windll.user32
        cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
        fg = user32.GetForegroundWindow()
        fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        top_hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        attached = False
        if fg_tid and fg_tid != cur_tid:
            attached = bool(user32.AttachThreadInput(fg_tid, cur_tid, True))
        try:
            HWND_TOPMOST = -1
            SWP_SHOWWINDOW = 0x0040
            user32.SetWindowPos(
                top_hwnd, HWND_TOPMOST, cursor_x, cursor_y, 1, 1, SWP_SHOWWINDOW
            )
            user32.BringWindowToTop(top_hwnd)
            user32.SetForegroundWindow(top_hwnd)
            user32.SwitchToThisWindow(top_hwnd, True)
        finally:
            if attached:
                user32.AttachThreadInput(fg_tid, cur_tid, False)
        root.focus_force()
        root.update()

    mode = str(payload.get("mode") or "files")
    init_dir = str(payload.get("initial_dir") or str(Path.home()))
    title = str(payload.get("title") or "Chọn tệp")
    paths: list[str] = []
    if mode == "folder":
        chosen = filedialog.askdirectory(
            parent=root,
            title=title,
            initialdir=init_dir,
            mustexist=True,
        )
        if chosen:
            paths = [str(Path(chosen))]
    else:
        raw_ft = payload.get("filetypes") or [("Tất cả tệp", "*.*")]
        filetypes = [(str(a), str(b)) for a, b in raw_ft]
        chosen_files = filedialog.askopenfilenames(
            parent=root,
            title=title,
            initialdir=init_dir,
            filetypes=filetypes,
        )
        if chosen_files:
            paths = [str(Path(p)) for p in chosen_files]

    out_path.write_text(
        json.dumps({"cancelled": not bool(paths), "paths": paths}, ensure_ascii=False),
        encoding="utf-8",
    )
    root.destroy()
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(2)
    raise SystemExit(_child_elevate_and_run(Path(sys.argv[1]), Path(sys.argv[2])))
