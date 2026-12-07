"""Python module and CLI subprocess adapters for external Open Skills."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..ai_providers.redact import redact_secrets


def resolve_entrypoint_file(skill_dir: Path, entrypoint: str) -> tuple[str, Path, str]:
    """Return (mode, file_path, func_name) where mode is 'python' or 'cli'."""
    raw = str(entrypoint or "").strip()
    if not raw:
        raise ValueError("Thiếu entrypoint trong skill.json.")
    base_dir = skill_dir.resolve()
    if ":" in raw:
        rel_mod, func_name = raw.split(":", 1)
        rel_mod = rel_mod.strip()
        func_name = func_name.strip() or "run_skill"
        if not rel_mod.endswith(".py"):
            rel_mod = rel_mod.replace(".", "/") + ".py"
        target = (base_dir / rel_mod).resolve()
        if not target.is_relative_to(base_dir) or not target.is_file():
            raise ValueError(f"Không tìm thấy tệp entrypoint Python: {rel_mod}")
        return "python", target, func_name

    target = (base_dir / raw).resolve()
    if not target.is_relative_to(base_dir) or not target.is_file():
        raise ValueError(f"Không tìm thấy tệp entrypoint CLI: {raw}")
    return "cli", target, ""


def execute_external_skill(
    skill_dir: Path,
    entrypoint: str,
    context: dict[str, Any],
    params: dict[str, Any] | None = None,
    *,
    timeout_sec: float = 30.0,
) -> dict[str, Any]:
    """Execute an external Python or CLI skill safely without leaking tracebacks."""
    try:
        mode, target, func_name = resolve_entrypoint_file(skill_dir, entrypoint)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": redact_secrets(str(exc))}

    cfg = dict(params or {})
    ctx = dict(context)
    ctx.setdefault("params", cfg)

    if mode == "python":
        mod_name = f"sunny_ext_skill_{target.stem}_{uuid4().hex[:10]}"
        spec = importlib.util.spec_from_file_location(mod_name, str(target))
        if spec is None or spec.loader is None:
            return {"ok": False, "error": f"Không thể nạp module skill: {target.name}"}
        try:
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            fn = getattr(module, func_name, None)
            if not callable(fn):
                return {
                    "ok": False,
                    "error": f"Không tìm thấy hàm {func_name!r} trong {target.name}.",
                }
            res = fn(ctx, cfg)
            if not isinstance(res, dict):
                return {
                    "ok": False,
                    "error": "Skill Python phải trả về JSON dict.",
                }
            out = dict(res)
            out.setdefault("ok", True)
            return out
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "error": redact_secrets(str(exc) or type(exc).__name__),
            }

    # CLI mode: execute python script.py passing JSON via stdin
    payload = {**ctx, "params": cfg}
    try:
        stdin_bytes = json.dumps(
            payload, ensure_ascii=False, default=str, allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        return {
            "ok": False,
            "error": redact_secrets(f"Dữ liệu đầu vào skill CLI không hợp lệ: {exc}"),
        }
    try:
        proc = subprocess.run(
            [sys.executable, str(target)],
            input=stdin_bytes,
            capture_output=True,
            cwd=str(skill_dir.resolve()),
            timeout=timeout_sec,
            check=False,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Skill CLI vượt quá thời gian chờ."}
    except OSError as exc:
        return {"ok": False, "error": redact_secrets(f"Không chạy được skill CLI: {exc}")}

    stdout_txt = (proc.stdout or b"").decode("utf-8", errors="replace").strip()
    stderr_txt = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
    if proc.returncode != 0:
        return {
            "ok": False,
            "error": redact_secrets(
                (stderr_txt or stdout_txt)[:300]
                or f"Skill CLI trả mã lỗi {proc.returncode}."
            ),
        }
    try:
        parsed = json.loads(stdout_txt)
    except ValueError:
        return {"ok": False, "error": "Skill CLI không trả JSON hợp lệ trên stdout."}
    if not isinstance(parsed, dict):
        return {"ok": False, "error": "Skill CLI phải trả JSON object."}
    parsed.setdefault("ok", True)
    return parsed
