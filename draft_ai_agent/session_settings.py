from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Literal

from .utils import replace_file_atomic


@dataclass(slots=True)
class SessionSettings:
    draft_path: str = ""
    style: str = ""
    output_path: str = ""
    instruction: str = ""
    execution_mode: Literal["agent", "local"] = "agent"
    decisions_path: str = ""


class SessionSettingsStore:
    def __init__(self, path: Path):
        self.path = path

    def load(self) -> SessionSettings:
        legacy = [
            self.path.parent / "ai_provider.json",
            self.path.parent / "ai_provider.json.tmp",
        ]
        candidates = [self.path, self.path.with_suffix(self.path.suffix + ".tmp")]
        current = [path for path in candidates if path.is_file()]
        paths = sorted(
            current or [p for p in legacy if p.is_file()],
            key=lambda p: p.stat().st_mtime_ns,
            reverse=True,
        )
        settings = SessionSettings()
        names = {field.name for field in fields(settings)}
        for path in paths:
            try:
                raw = json.loads(path.read_text(encoding="utf-8-sig"))
                if not isinstance(raw, dict):
                    continue
            except (OSError, ValueError):
                continue
            values = {
                key: value
                for key, value in raw.items()
                if key in names and isinstance(value, str)
            }
            if values.get("execution_mode") not in {"agent", "local"}:
                values["execution_mode"] = "agent"
            settings = SessionSettings(**values)
            break
        self.save(settings)
        for path in legacy:
            if path.is_file():
                path.chmod(path.stat().st_mode | 0o200)
                path.unlink()
        return settings

    def save(self, settings: SessionSettings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(asdict(settings), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        replace_file_atomic(temporary, self.path)

    def clear(self) -> None:
        for path in (self.path, self.path.with_suffix(self.path.suffix + ".tmp")):
            if path.exists():
                path.chmod(path.stat().st_mode | 0o200)
                path.unlink()
