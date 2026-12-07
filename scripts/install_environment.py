from __future__ import annotations

import argparse
import os
import subprocess
import sys
import venv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _is_headless() -> bool:
    return any(
        bool(os.environ.get(var))
        for var in (
            "SSH_CONNECTION",
            "SSH_CLIENT",
            "SSH_TTY",
            "CAPCUT_NONINTERACTIVE",
            "SUNNY_NONINTERACTIVE",
            "CI",
        )
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--venv", type=Path, default=ROOT / ".venv")
    parser.add_argument("--offline", type=Path)
    parser.add_argument("--no-gui", action="store_true")
    parser.add_argument("--skip-env-check", action="store_true")
    args = parser.parse_args()
    if not (3, 12) <= sys.version_info[:2] < (3, 15):
        raise SystemExit(
            "Yêu cầu Python 3.12, 3.13 hoặc 3.14 (64-bit) từ python.org; hệ thống đã kiểm thử chuẩn trên Python 3.12-3.14."
        )
    destination = args.venv.expanduser().resolve()
    if destination == ROOT or destination in ROOT.parents:
        raise SystemExit("Hãy chọn thư mục .venv tách biệt với thư mục gốc dự án.")
    python = destination / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not python.exists():
        if destination.exists() and any(destination.iterdir()):
            raise SystemExit("Thư mục .venv đích không trống và chưa có môi trường ảo hợp lệ. Đã giữ nguyên dữ liệu.")
        venv.EnvBuilder(with_pip=True).create(destination)
    requirements = ROOT / "requirements.lock.txt"
    if not requirements.is_file():
        requirements = ROOT / "requirements.txt"
    command = [
        str(python),
        "-m",
        "pip",
        "--isolated",
        "install",
        "--disable-pip-version-check",
        "--only-binary=:all:",
    ]
    command += (
        ["--no-index", "--find-links", str(args.offline.resolve())]
        if args.offline
        else ["--index-url", "https://pypi.org/simple"]
    )
    subprocess.run([*command, "-r", str(requirements)], check=True, cwd=ROOT)
    subprocess.run([str(python), "-m", "pip", "check"], check=True, cwd=ROOT)
    if not args.skip_env_check:
        check_cmd = [str(python), str(ROOT / "scripts/check_environment.py")]
        if not args.no_gui and not _is_headless():
            check_cmd.append("--gui")
        else:
            check_cmd.append("--no-gui")
        subprocess.run(check_cmd, check=True, cwd=ROOT)
    print("Cài đặt thư viện hoàn tất. Chạy Chay_Sunny_Editor.bat để mở Sunny Editor Studio.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
