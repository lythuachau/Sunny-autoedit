"""Thread-safe Open Skill Registry for built-in and external skill plugins."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from ..ai_providers.redact import redact_secrets
from ..project import atomic_json
from .adapters import execute_external_skill, resolve_entrypoint_file
from .builtins import BUILTIN_SKILLS
from .models import ALLOWED_HOOKS, SkillManifest


class SkillRegistryError(ValueError):
    def __init__(self, message: str, *, status: int = 400):
        super().__init__(message)
        self.status = status


class SkillNotFoundError(SkillRegistryError):
    def __init__(self, message: str):
        super().__init__(message, status=404)


class SkillDisabledError(SkillRegistryError):
    def __init__(self, message: str):
        super().__init__(message, status=409)


class SkillValidationError(SkillRegistryError):
    def __init__(self, message: str):
        super().__init__(message, status=400)


class SkillRegistry:
    """Manifest-driven skill registry persisting toggle & external paths per store root."""

    def __init__(self, state_path: Path):
        self.state_path = Path(state_path).resolve()
        self._lock = threading.RLock()
        self._external_dirs: dict[str, Path] = {}
        self._enabled_map: dict[str, bool] = {}
        self._manifests: dict[str, SkillManifest] = {}
        self._load()

    def _load(self) -> None:
        with self._lock:
            self._manifests.clear()
            self._external_dirs.clear()
            self._enabled_map.clear()

            saved_external: list[str] = []
            if self.state_path.is_file():
                try:
                    raw = json.loads(self.state_path.read_text(encoding="utf-8-sig"))
                    if isinstance(raw, dict):
                        for k, v in (raw.get("enabled") or {}).items():
                            self._enabled_map[str(k)] = bool(v)
                        for p in raw.get("external_paths") or []:
                            if isinstance(p, str) and p.strip():
                                saved_external.append(p.strip())
                except (OSError, ValueError, TypeError):
                    pass

            for sid, (manifest_dict, _fn) in BUILTIN_SKILLS.items():
                enabled = self._enabled_map.get(sid, True)
                self._manifests[sid] = SkillManifest.model_validate(
                    {
                        **manifest_dict,
                        "enabled": enabled,
                        "builtin": True,
                        "source_path": str(Path(__file__).resolve().parent / "builtins" / f"{sid}.py"),
                    }
                )

            for raw_dir in saved_external:
                s_dir = Path(raw_dir)
                if not s_dir.is_dir() or not (s_dir / "skill.json").is_file():
                    continue
                try:
                    manifest = self._parse_skill_dir(s_dir)
                except SkillRegistryError:
                    continue
                if manifest.id in BUILTIN_SKILLS:
                    continue
                manifest = manifest.model_copy(
                    update={"enabled": self._enabled_map.get(manifest.id, True)}
                )
                self._manifests[manifest.id] = manifest
                self._external_dirs[manifest.id] = s_dir.resolve()

    def _persist(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 1,
            "enabled": dict(self._enabled_map),
            "external_paths": [str(p) for p in self._external_dirs.values()],
        }
        atomic_json(self.state_path, payload)

    @staticmethod
    def _parse_skill_dir(skill_dir: Path) -> SkillManifest:
        resolved = Path(skill_dir).expanduser().resolve()
        if not resolved.is_dir():
            raise SkillNotFoundError(f"Thư mục skill không tồn tại: {resolved}")
        manifest_file = resolved / "skill.json"
        if not manifest_file.is_file():
            raise SkillValidationError(f"Thiếu tệp skill.json trong {resolved}")
        try:
            raw = json.loads(manifest_file.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise SkillValidationError(f"skill.json không hợp lệ: {exc}") from exc
        if not isinstance(raw, dict):
            raise SkillValidationError("skill.json phải là JSON object.")
        if "entrypoint" not in raw and "entry" in raw:
            raw = {**raw, "entrypoint": raw["entry"]}
        try:
            manifest = SkillManifest.model_validate(
                {**raw, "builtin": False, "source_path": str(resolved)}
            )
            resolve_entrypoint_file(resolved, manifest.entrypoint)
        except Exception as exc:  # noqa: BLE001
            raise SkillValidationError(str(exc)) from exc
        return manifest

    def list_skills(self) -> list[dict[str, Any]]:
        with self._lock:
            return [m.model_dump() for m in self._manifests.values()]

    def get(self, skill_id: str) -> SkillManifest:
        sid = str(skill_id or "").strip()
        with self._lock:
            m = self._manifests.get(sid)
            if m is None:
                raise SkillNotFoundError(f"Không tìm thấy skill {sid!r}.")
            return m

    def is_enabled(self, skill_id: str) -> bool:
        with self._lock:
            m = self._manifests.get(str(skill_id or "").strip())
            return bool(m and m.enabled)

    def register(self, path: str | Path, *, enable: bool = True) -> dict[str, Any]:
        s_dir = Path(path)
        manifest = self._parse_skill_dir(s_dir)
        with self._lock:
            if manifest.id in BUILTIN_SKILLS:
                raise SkillValidationError(
                    f"Không thể ghi đè skill tích hợp sẵn {manifest.id!r}."
                )
            manifest = manifest.model_copy(update={"enabled": bool(enable)})
            self._manifests[manifest.id] = manifest
            self._external_dirs[manifest.id] = s_dir.resolve()
            self._enabled_map[manifest.id] = bool(enable)
            self._persist()
            return {"ok": True, "skill": manifest.model_dump()}

    def unregister(self, skill_id: str) -> dict[str, Any]:
        sid = str(skill_id or "").strip()
        with self._lock:
            m = self._manifests.get(sid)
            if m is None:
                raise SkillNotFoundError(f"Không tìm thấy skill {sid!r}.")
            if m.builtin:
                raise SkillValidationError(
                    f"Không thể gỡ bỏ skill tích hợp sẵn {sid!r}; hãy dùng toggle để tắt."
                )
            self._manifests.pop(sid, None)
            self._external_dirs.pop(sid, None)
            self._enabled_map.pop(sid, None)
            self._persist()
            return {"ok": True, "removed_skill_id": sid}

    def toggle(self, skill_id: str, enabled: bool) -> dict[str, Any]:
        sid = str(skill_id or "").strip()
        with self._lock:
            m = self._manifests.get(sid)
            if m is None:
                raise SkillNotFoundError(f"Không tìm thấy skill {sid!r}.")
            updated = m.model_copy(update={"enabled": bool(enabled)})
            self._manifests[sid] = updated
            self._enabled_map[sid] = bool(enabled)
            self._persist()
            return {"ok": True, "skill": updated.model_dump()}

    def run(
        self,
        skill_id: str,
        hook: str,
        context: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        *,
        allow_disabled: bool = False,
        allow_undeclared_hook: bool = False,
    ) -> dict[str, Any]:
        sid = str(skill_id or "").strip()
        hook_name = str(hook or "").strip()
        if hook_name not in ALLOWED_HOOKS:
            raise SkillValidationError(
                f"Hook {hook_name!r} không hợp lệ; chỉ hỗ trợ: {', '.join(ALLOWED_HOOKS)}"
            )
        with self._lock:
            m = self._manifests.get(sid)
            if m is None:
                raise SkillNotFoundError(f"Không tìm thấy skill {sid!r}.")
            if not allow_disabled and not m.enabled:
                raise SkillDisabledError(
                    f"Skill {sid!r} đang tắt; bật lại trước khi chạy."
                )
            if not allow_undeclared_hook and hook_name not in m.hooks:
                raise SkillValidationError(
                    f"Skill {sid!r} không hỗ trợ hook {hook_name!r}; chỉ khai báo: {', '.join(m.hooks)}"
                )
            ext_dir = self._external_dirs.get(sid)

        ctx = dict(context or {})
        ctx["hook"] = hook_name
        ctx["skill_id"] = sid
        cfg = dict(params or {})

        if m.builtin:
            _, fn = BUILTIN_SKILLS[sid]
            try:
                res = fn(ctx, cfg)
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "skill_id": sid, "hook": hook_name, "error": redact_secrets(str(exc))}
            out = dict(res) if isinstance(res, dict) else {"ok": True, "result": res}
            out.setdefault("ok", True)
            out.setdefault("skill_id", sid)
            out.setdefault("hook", hook_name)
            return out

        assert ext_dir is not None
        res = execute_external_skill(ext_dir, m.entrypoint, ctx, cfg)
        res.setdefault("skill_id", sid)
        res.setdefault("hook", hook_name)
        return res

    def run_hook(
        self,
        hook: str,
        context: dict[str, Any],
        *,
        params_by_skill: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        hook_name = str(hook or "").strip()
        if hook_name not in ALLOWED_HOOKS:
            raise SkillValidationError(f"Hook {hook_name!r} không hợp lệ.")
        with self._lock:
            targets = [
                m
                for m in self._manifests.values()
                if m.enabled and hook_name in m.hooks
            ]
        _reserved = frozenset({"ok", "skill_id", "hook", "error", "skills_trace", "result"})
        cur_ctx = dict(context)
        trace: list[dict[str, Any]] = []
        for m in targets:
            s_params = (params_by_skill or {}).get(m.id) or {}
            res = self.run(m.id, hook_name, cur_ctx, s_params)
            ok = bool(res.get("ok"))
            trace.append(
                {
                    "skill_id": m.id,
                    "hook": hook_name,
                    "ok": ok,
                    "error": res.get("error", ""),
                }
            )
            if ok:
                for k, v in res.items():
                    if k in _reserved:
                        continue
                    if k in {"draft", "plan", "audio_plan"}:
                        if isinstance(v, dict) and (v or not cur_ctx.get(k)):
                            cur_ctx[k] = v
                    elif k == "captions" and isinstance(v, list) and not v and cur_ctx.get("captions"):
                        continue
                    elif v is not None:
                        cur_ctx[k] = v
        cur_ctx["skills_trace"] = trace
        return cur_ctx
