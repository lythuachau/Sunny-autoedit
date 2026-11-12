from __future__ import annotations

import argparse
import shutil
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", type=Path, default=Path.home() / ".codex/skills/capcut-story-agent")
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    source = ROOT / "skills/capcut-story-agent"
    target = args.destination.expanduser().resolve()
    if target == source.resolve() or target in source.resolve().parents or source.resolve() in target.parents:
        raise SystemExit("Skill source and destination must be separate.")
    if target.exists():
        if not args.replace:
            raise SystemExit("Skill already exists. Use --replace to back it up and install this version.")
        backup = ROOT / "work/skill_backups" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        shutil.copytree(target, backup)
        print(f"Backup: {backup}")
    shutil.copytree(source, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "local-workspace.md"))
    reference = target / "references/local-workspace.md"
    reference.parent.mkdir(parents=True, exist_ok=True)
    reference.write_text(f"# Local workspace\n\nPROJECT_ROOT: `{ROOT}`\n\nPython: `{ROOT / '.venv/Scripts/python.exe'}`\n\nUse this working directory for all local commands.\n", encoding="utf-8")
    print(f"Skill installed: {target}")


if __name__ == "__main__":
    main()
