from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path


PATTERNS = {
    "secret_key": re.compile(r"(?:sk-|fe_oa_|ghp_|gho_|github_pat_)[A-Za-z0-9_=-]{20,}"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "old_machine_path": re.compile(r"[A-Za-z]:[/\\]+(?:Users[/\\]+Administrator|AIfullll|Temp)[/\\]", re.I),
}
EXCLUDED = {".git", ".venv", "venv", "work", "artifacts", "__pycache__", ".ruff_cache", "sfx_library", "config", "data", "output"}
TEXT_SUFFIXES = {".py", ".md", ".json", ".yaml", ".yml", ".txt", ".bat", ".ps1", ".toml", ".example", ".html", ""}
PRIVATE_SUFFIXES = {".sqlite", ".sqlite3", ".db", ".log", ".mp3", ".mp4", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".mov", ".mkv", ".webm", ".png", ".jpg", ".jpeg", ".webp", ".zip", ".ttf", ".otf", ".ttc"}
ALLOWED_BINARY_ASSETS = {"ui/sunny_gems_logo.png"}


def inspect_files(root: Path, paths: list[Path]) -> dict:
    findings = []
    for path in paths:
        relative = path.relative_to(root)
        rel_posix = relative.as_posix()
        if rel_posix in ALLOWED_BINARY_ASSETS:
            if path.stat().st_size > 5_000_000:
                findings.append({"file": rel_posix, "kind": "oversized_source"})
            continue
        if any(part.casefold() in EXCLUDED for part in relative.parts) or path.suffix.lower() in PRIVATE_SUFFIXES or path.name == ".env" or (path.name.startswith(".env.") and path.name != ".env.example"):
            findings.append({"file": rel_posix, "kind": "private_or_generated_file"})
            continue
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            findings.append({"file": relative.as_posix(), "kind": "external_link"})
            continue
        if path.stat().st_size > 5_000_000:
            findings.append({"file": relative.as_posix(), "kind": "oversized_source"})
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            findings.append({"file": relative.as_posix(), "kind": "unexpected_file_type"})
            continue
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        except (UnicodeError, OSError):
            findings.append({"file": relative.as_posix(), "kind": "unreadable_source"})
            continue
        for line_number, line in enumerate(lines, 1):
            for kind, pattern in PATTERNS.items():
                if pattern.search(line):
                    findings.append({"file": relative.as_posix(), "line": line_number, "kind": kind})
    return {"passed": not findings, "file_count": len(paths), "findings": findings,
            "scope": "Pattern and allow-list checks; not proof that all secrets or vulnerabilities are absent."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--tracked", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.tracked:
        output = subprocess.check_output(["git", "-C", str(root), "ls-files", "-z"]).decode("utf-8")
        paths = [root / name for name in output.split("\0") if name]
    else:
        paths = [p for p in root.rglob("*") if p.is_file() and not any(part in EXCLUDED for part in p.relative_to(root).parts)]
    report = inspect_files(root, paths)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
