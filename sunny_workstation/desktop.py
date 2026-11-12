from __future__ import annotations

import socket
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import PROTOCOL, VERSION
from .common import atomic_json, protect, read_json
from .transport import Transport


def main(home: Path):
    current = read_json(home / "connection.json", {})
    context = read_json(home / "install-context.json", current)
    window = tk.Tk()
    window.title("Sunny Gems · Máy trạm")
    window.geometry("640x540")
    window.minsize(560, 480)
    frame = ttk.Frame(window, padding=22)
    frame.pack(fill="both", expand=True)
    ttk.Label(
        frame, text="Sunny Gems · Máy trạm " + VERSION, font=("Segoe UI", 17, "bold")
    ).pack(anchor="w")
    ttk.Label(frame, text="PC: " + socket.gethostname()).pack(anchor="w", pady=5)
    ttk.Label(
        frame,
        text="Máy chủ: " + context.get("server_url", "Chưa cấu hình"),
        wraplength=570,
    ).pack(anchor="w")
    ttk.Label(frame, text="Mã ghép đôi từ Editor (hết hạn sau 10 phút)").pack(
        anchor="w", pady=(20, 5)
    )
    code = ttk.Entry(frame)
    code.pack(fill="x")
    code.insert(0, context.get("pairing_code", ""))
    status = tk.StringVar(
        value="Xác nhận ghép đôi trên PC này, sau đó duyệt đúng tên PC trong Editor."
    )
    ttk.Label(frame, textvariable=status, wraplength=570).pack(anchor="w", pady=12)

    def start():
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        subprocess.Popen(
            [str(pythonw), str(home / "launch.py"), str(home)],
            cwd=home,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        status.set("Đã khởi động kết nối. Editor sẽ hiển thị trạng thái của PC này.")

    def pair():
        value = code.get().strip()
        if not messagebox.askyesno(
            "Liên kết PC",
            f"Cho phép Editor tại {context.get('server_url')} kiểm tra PC này, nhận/gửi draft và cập nhật bộ chạy khi anh xác nhận thao tác trên web?",
        ):
            return
        button.configure(state="disabled")
        status.set("Đang ghép đôi qua HTTPS…")

        def work():
            try:
                result = Transport(context).post(
                    "/v1/enroll",
                    {
                        "code": value,
                        "name": socket.gethostname(),
                        "version": VERSION,
                        "protocol": PROTOCOL,
                    },
                )
                saved = {
                    key: context[key] for key in ("server_url", "server_certificate")
                }
                saved.update(
                    {
                        key: current[key]
                        for key in ("drafts_root", "capcut_executable")
                        if key in current
                    }
                )
                saved.update(
                    device_id=result["device_id"], credential=protect(result["token"])
                )
                atomic_json(home / "connection.json", saved)
                current.clear()
                current.update(saved)
                (home / "install-context.json").unlink(missing_ok=True)
                window.after(0, start)
                window.after(
                    0,
                    lambda: status.set(
                        "PC đã gửi yêu cầu. Quay lại Editor và xác nhận đúng tên máy để hoàn tất."
                    ),
                )
            except Exception as exc:  # noqa: BLE001
                window.after(0, status.set, str(exc))
            finally:
                window.after(0, lambda: button.configure(state="normal"))

        threading.Thread(target=work, daemon=True).start()

    button = ttk.Button(frame, text="Xác nhận ghép đôi PC này", command=pair)
    button.pack(anchor="w")
    ttk.Button(frame, text="Khởi động / kết nối lại", command=start).pack(
        anchor="w", pady=8
    )

    def choose(kind):
        if not current.get("credential"):
            status.set("Ghép đôi PC trước khi chọn thư mục.")
            return
        path = (
            filedialog.askdirectory(title="Thư mục com.lveditor.draft")
            if kind == "drafts_root"
            else filedialog.askopenfilename(
                title="Chọn CapCut.exe", filetypes=[("CapCut", "CapCut.exe")]
            )
        )
        if path:
            current[kind] = path
            atomic_json(home / "connection.json", current)
            status.set("Đã lưu. Bộ chạy sẽ kết nối lại với đường dẫn mới.")

    settings = ttk.Frame(frame)
    settings.pack(fill="x", pady=12)
    ttk.Button(
        settings, text="Chọn CapCut.exe", command=lambda: choose("capcut_executable")
    ).pack(side="left")
    ttk.Button(
        settings, text="Chọn thư mục draft", command=lambda: choose("drafts_root")
    ).pack(side="left", padx=8)
    ttk.Button(
        settings,
        text="Tải CapCut",
        command=lambda: webbrowser.open(
            "https://www.capcut.com/tools/desktop-video-editor"
        ),
    ).pack(side="left")
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"
        ) as key:
            startup_enabled = bool(winreg.QueryValueEx(key, "SunnyGemsWorkstation")[0])
    except OSError:
        startup_enabled = False
    startup = tk.BooleanVar(value=startup_enabled)

    def autostart():
        with winreg.CreateKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"
        ) as key:
            if startup.get():
                pythonw = Path(sys.executable).with_name("pythonw.exe")
                winreg.SetValueEx(
                    key,
                    "SunnyGemsWorkstation",
                    0,
                    winreg.REG_SZ,
                    subprocess.list2cmdline(
                        [str(pythonw), str(home / "launch.py"), str(home)]
                    ),
                )
            else:
                try:
                    winreg.DeleteValue(key, "SunnyGemsWorkstation")
                except FileNotFoundError:
                    pass

    ttk.Checkbutton(
        frame,
        text="Tự kết nối khi đăng nhập Windows",
        variable=startup,
        command=autostart,
    ).pack(anchor="w", pady=5)
    ttk.Label(
        frame,
        text="Đóng cửa sổ này vẫn giữ kết nối máy trạm. Ngắt liên kết trong Editor để thu hồi quyền.",
        wraplength=570,
    ).pack(anchor="w", pady=12)

    def refresh():
        report = read_json(home / "status.json", {})
        if report.get("error"):
            status.set(report["error"])
        window.after(5000, refresh)

    window.after(5000, refresh)
    window.mainloop()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
