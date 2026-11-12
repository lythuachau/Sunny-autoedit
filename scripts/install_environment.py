from __future__ import annotations

import argparse
import subprocess
import sys
import venv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--venv", type=Path, default=ROOT / ".venv")
    parser.add_argument("--offline", type=Path)
    args = parser.parse_args()
    if not (3, 11) <= sys.version_info[:2] < (3, 15):
        raise SystemExit("Use Python 3.11-3.14 with Tcl/Tk from python.org; Python 3.14 is tested.")
    destination = args.venv.expanduser().resolve()
    if destination == ROOT or destination in ROOT.parents:
        raise SystemExit("Choose a dedicated virtual environment folder.")
    python = destination / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not python.exists():
        if destination.exists() and any(destination.iterdir()):
            raise SystemExit("Target folder is not an empty virtual environment. No files changed.")
        venv.EnvBuilder(with_pip=True).create(destination)
    requirements = ROOT / "requirements.lock.txt"
    if not requirements.is_file():
        requirements = ROOT / "draft_ai_agent/requirements.txt"
    command = [str(python), "-m", "pip", "--isolated", "install", "--disable-pip-version-check", "--only-binary=:all:"]
    command += ["--no-index", "--find-links", str(args.offline.resolve())] if args.offline else ["--index-url", "https://pypi.org/simple"]
    subprocess.run([*command, "-r", str(requirements)], check=True, cwd=ROOT)
    subprocess.run([str(python), "-m", "pip", "check"], check=True, cwd=ROOT)
    subprocess.run([str(python), str(ROOT / "scripts/check_environment.py"), "--gui"], check=True, cwd=ROOT)
    print("Installation complete. Run Run_CapCut_Story_Editor_AI.bat.")


if __name__ == "__main__":
    main()
