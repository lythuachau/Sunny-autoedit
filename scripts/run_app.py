from __future__ import annotations

import ctypes
import hashlib
import os
import sys
import traceback
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    mutex = None
    if sys.platform == "win32":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        kernel.CreateMutexW.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        name = "Local\\CapCutStoryEditor_" + hashlib.sha256(str(ROOT).casefold().encode()).hexdigest()[:24]
        mutex = kernel.CreateMutexW(None, False, name)
        if not mutex:
            raise OSError(ctypes.get_last_error(), "CreateMutexW")
        if ctypes.get_last_error() == 183:
            kernel.CloseHandle(mutex)
            return
    try:
        os.chdir(ROOT)
        from draft_ai_agent.professional_ui import run
        run()
    except Exception:
        from draft_ai_agent.config import AgentSettings
        folder = AgentSettings().artifact_dir
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "startup_error.log").write_text(traceback.format_exc(), encoding="utf-8")
        from tkinter import messagebox
        messagebox.showerror("CapCut Story Editor", "Lỗi khởi động. Chạy Kiem_Tra_Moi_Truong.bat và xem startup_error.log trong artifacts.")
        raise
    finally:
        if mutex:
            kernel.CloseHandle(mutex)


if __name__ == "__main__":
    main()
