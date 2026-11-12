from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import json
import platform
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check_environment(gui: bool = False) -> dict:
    checks = []

    def record(name, status, detail):
        checks.append({"name": name, "status": status, "detail": detail})

    record("python", "ok" if (3, 11) <= sys.version_info[:2] < (3, 15) else "error", platform.python_version())
    record("windows", "ok" if sys.platform == "win32" else "warning", platform.system())
    for module, package in (("customtkinter", "customtkinter"), ("pydantic", "pydantic"), ("fastapi", "fastapi"), ("uvicorn", "uvicorn"), ("imageio_ffmpeg", "imageio-ffmpeg")):
        try:
            importlib.import_module(module)
            record(package, "ok", importlib.metadata.version(package))
        except Exception as exc:
            record(package, "error", f"{type(exc).__name__}: chạy Install_CapCut_Story_Editor.bat")
    try:
        import tkinter
        if gui:
            window = tkinter.Tk()
            window.withdraw()
            window.update_idletasks()
            window.destroy()
        record("tkinter", "ok", "Tk đã kiểm tra" if gui else "Import thành công")
    except Exception as exc:
        record("tkinter", "error", type(exc).__name__)
    try:
        from draft_ai_agent.media_runtime import ffmpeg_executable
        result = subprocess.run([ffmpeg_executable(), "-version"], capture_output=True, text=True, timeout=15,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        record("ffmpeg", "ok" if result.returncode == 0 else "error", result.stdout.splitlines()[0] if result.stdout else "Không chạy được")
    except Exception as exc:
        record("ffmpeg", "error", type(exc).__name__)
    if not any(x["status"] == "error" for x in checks):
        from draft_ai_agent.config import AgentSettings
        from draft_ai_agent.blueprint_loader import ChannelBlueprintLoader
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
        record("trained_model", "ok" if status.ready else "warning", "Model đã nạp" if status.ready else "Chưa có dữ liệu cá nhân; UI chạy được, cần nạp/học mẫu trước khi dựng")
        record("capcut_drafts", "ok" if settings.draft_root.is_dir() else "warning", str(settings.draft_root))
        if status.ready:
            from draft_ai_agent.training import StyleTrainer
            model = StyleTrainer.load_model(settings.model_path)
            paths = set()
            def walk(value):
                if isinstance(value, dict):
                    for key, item in value.items():
                        if key in {"path", "font_path"} and isinstance(item, str) and item and not "://" in item:
                            paths.add(item)
                        walk(item)
                elif isinstance(value, list):
                    for item in value:
                        walk(item)
            walk(model.get("profiles", {}))
            missing = [p for p in paths if not Path(p).is_file()]
            record("model_assets", "warning" if missing else "ok", f"{len(paths)} đường dẫn, {len(missing)} file thiếu; không tự thay bằng tài nguyên khác")
    return {"schema_version": 1, "ready_to_start": not any(c["status"] == "error" for c in checks), "checks": checks}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    report = check_environment(args.gui)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for check in report["checks"]:
            print(f"[{check['status'].upper()}] {check['name']}: {check['detail']}")
    return 0 if report["ready_to_start"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
