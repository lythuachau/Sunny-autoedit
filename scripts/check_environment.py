from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

REQUIRED_PACKAGES: tuple[tuple[str, str], ...] = (
    ("numpy", "numpy"),
    ("PIL", "Pillow"),
    ("pydantic", "pydantic"),
    ("cryptography", "cryptography"),
    ("requests", "requests"),
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("openpyxl", "openpyxl"),
    ("defusedxml", "defusedxml"),
    ("pymediainfo", "pymediainfo"),
    ("dotenv", "python-dotenv"),
    ("multipart", "python-multipart"),
    ("customtkinter", "customtkinter"),
    ("imageio_ffmpeg", "imageio-ffmpeg"),
)

CORE_RUNTIME_MODULES: tuple[str, ...] = (
    "sunny_workstation.local_editor",
    "core.jewelry.web_studio",
    "core.jewelry.context_cards",
    "core.jewelry.folder_intake",
    "core.jewelry.capcut_workbench",
    "core.jewelry.elevenlabs_stt",
)


def is_headless_session() -> bool:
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


def _probe_binary_version(executable: str) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            [executable, "-version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        first_line = (result.stdout or result.stderr or "").splitlines()
        summary = first_line[0].strip() if first_line else executable
        return result.returncode == 0, summary
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def check_environment(gui: bool = False) -> dict:
    checks = []

    def record(name: str, status: str, detail: str) -> None:
        checks.append({"name": name, "status": status, "detail": detail})

    py_ver = sys.version_info[:2]
    if (3, 12) <= py_ver < (3, 15):
        py_status = "ok"
    elif py_ver == (3, 11):
        py_status = "warning"
    else:
        py_status = "error"
    record("python", py_status, platform.python_version())
    record("windows", "ok" if sys.platform == "win32" else "warning", platform.system())

    for module, package in REQUIRED_PACKAGES:
        try:
            importlib.import_module(module)
            record(package, "ok", importlib.metadata.version(package))
        except Exception as exc:
            record(
                package,
                "error",
                f"{type(exc).__name__}: chạy Cai_Moi_Truong.bat hoặc pip install -r requirements.lock.txt",
            )

    run_gui_check = bool(gui and not is_headless_session())
    try:
        import tkinter

        if run_gui_check:
            window = tkinter.Tk()
            window.withdraw()
            window.update_idletasks()
            window.destroy()
            tk_detail = "Tk đã kiểm tra cửa sổ"
        elif gui and is_headless_session():
            tk_detail = "Import thành công (bỏ qua mở cửa sổ vì phiên SSH/headless)"
        else:
            tk_detail = "Import thành công"
        record("tkinter", "ok", tk_detail)
    except Exception as exc:
        record("tkinter", "warning" if is_headless_session() else "error", type(exc).__name__)

    ffmpeg_in_path = shutil.which("ffmpeg")
    if ffmpeg_in_path:
        ok_ff, ff_detail = _probe_binary_version(ffmpeg_in_path)
        record("ffmpeg", "ok" if ok_ff else "error", f"{ffmpeg_in_path} · {ff_detail}")
    else:
        try:
            from draft_ai_agent.media_runtime import ffmpeg_executable

            fallback_ff = ffmpeg_executable()
            ok_ff, ff_detail = _probe_binary_version(fallback_ff)
            record(
                "ffmpeg",
                "warning" if ok_ff else "error",
                f"Chưa có ffmpeg trong PATH (đang dùng bản nhúng {fallback_ff} · {ff_detail}); nên thêm FFmpeg vào PATH cho máy mới",
            )
        except Exception as exc:
            record(
                "ffmpeg",
                "error",
                f"Thiếu ffmpeg trong PATH ({type(exc).__name__}); hãy cài FFmpeg và thêm ffmpeg.exe vào PATH",
            )

    ffprobe_in_path = shutil.which("ffprobe")
    if ffprobe_in_path:
        ok_fp, fp_detail = _probe_binary_version(ffprobe_in_path)
        record("ffprobe", "ok" if ok_fp else "error", f"{ffprobe_in_path} · {fp_detail}")
    else:
        record(
            "ffprobe",
            "error",
            "Thiếu ffprobe trong PATH; Sunny Editor cần cả ffmpeg.exe và ffprobe.exe trong PATH để đọc metadata & xuất audio SRT",
        )

    if not any(x["status"] == "error" and x["name"] not in {"ffmpeg", "ffprobe"} for x in checks):
        for mod_name in CORE_RUNTIME_MODULES:
            try:
                importlib.import_module(mod_name)
            except Exception as exc:
                record("editor_runtime", "error", f"{mod_name}: {type(exc).__name__}: {exc}")
                break
        else:
            record("editor_runtime", "ok", f"Đủ {len(CORE_RUNTIME_MODULES)} phân hệ Sunny Editor Studio")

        from draft_ai_agent.blueprint_loader import ChannelBlueprintLoader
        from draft_ai_agent.config import AgentSettings
        from draft_ai_agent.schemas import StyleId
        from draft_ai_agent.service import DraftAIAgent

        settings = AgentSettings()
        try:
            for style in StyleId:
                ChannelBlueprintLoader().load_style(style)
            record("blueprints", "ok", "Đủ 4 style và quy tắc text")
        except Exception as exc:
            record("blueprints", "error", str(exc))
        try:
            settings.ensure_directories()
            with tempfile.TemporaryFile(dir=settings.artifact_dir) as handle:
                handle.write(b"write-check")
            record("artifact_write", "ok", str(settings.artifact_dir))
        except OSError as exc:
            record("artifact_write", "error", type(exc).__name__)
        status = DraftAIAgent(settings).status()
        record(
            "trained_model",
            "ok" if status.ready else "warning",
            "Model đã nạp"
            if status.ready
            else "Chưa có dữ liệu cá nhân; UI chạy được, cần nạp/học mẫu trước khi dựng",
        )
        record(
            "capcut_drafts",
            "ok" if settings.draft_root.is_dir() else "warning",
            str(settings.draft_root),
        )
        if status.ready:
            from draft_ai_agent.training import StyleTrainer

            model = StyleTrainer.load_model(settings.model_path)
            paths = set()

            def walk(value):
                if isinstance(value, dict):
                    for key, item in value.items():
                        if (
                            key in {"path", "font_path"}
                            and isinstance(item, str)
                            and item
                            and "://" not in item
                        ):
                            paths.add(item)
                        walk(item)
                elif isinstance(value, list):
                    for item in value:
                        walk(item)

            walk(model.get("profiles", {}))
            missing = [p for p in paths if not Path(p).is_file()]
            record(
                "model_assets",
                "warning" if missing else "ok",
                f"{len(paths)} đường dẫn, {len(missing)} file thiếu; không tự thay bằng tài nguyên khác",
            )

    return {
        "schema_version": 1,
        "ready_to_start": not any(c["status"] == "error" for c in checks),
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--no-gui", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    use_gui = bool(args.gui and not args.no_gui)
    report = check_environment(use_gui)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for check in report["checks"]:
            print(f"[{check['status'].upper()}] {check['name']}: {check['detail']}")
    return 0 if report["ready_to_start"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
