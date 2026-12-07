from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {
    ".git",
    ".venv",
    "__pycache__",
    "artifacts",
    "work",
    "output",
    "logs",
    "temp",
    "db",
    "re_artifacts",
}
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".wav", ".woff", ".woff2", ".ttf"}
SECRET = re.compile(
    r"(?:sk-|fe_oa_|ghp_|gho_|github_pat_)[A-Za-z0-9_=-]{20,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
)


def release_files(root: Path, kind: str):
    if kind == "portal":
        names = {
            "__init__.py",
            "server.py",
            "content_proxy.py",
            "index.html",
            "editor.html",
            "editor_shell.py",
            "editor_web.js",
            "editor_web.css",
            "app.js",
            "styles.css",
            "config.json",
            "prompts.json",
            "logo.png",
            ".replit",
            "neko.js",
            "studio_neko.js",
            "studio_neko.css",
            "neko_LICENSE.txt",
            "neko_GPL-3.0.txt",
        }
        return (
            [root / "sunny_portal" / name for name in sorted(names)]
            + sorted((root / "sunny_portal/editor-assets").rglob("*.css"))
            + sorted((root / "sunny_portal/editor-assets").rglob("*.png"))
        )
    sources = [root / "sunny_workstation"]
    if kind in {"server", "editor"}:
        sources += [
            root / "core",
            root / "draft_ai_agent",
            root / "ui",
            root / "scripts",
            root / "capcut-mate/src",
            root / "sunny_portal",
        ]
    suffixes = (
        {".py"}
        if kind == "workstation"
        else {".py", ".json", ".html", ".js", ".css", ".ps1", ".cmd", ".bat", ".png", ".jpg", ".jpeg", ".webp", ".wav"}
    )
    files = []
    for source in sources:
        for path in source.rglob("*"):
            if (
                not path.is_file()
                or any(part in EXCLUDED for part in path.relative_to(root).parts)
                or (
                    path.suffix.lower() not in suffixes
                    and path.name not in {"neko_LICENSE.txt", "neko_GPL-3.0.txt", "LICENSE"}
                )
            ):
                continue
            if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                raise ValueError("Source chứa liên kết: " + str(path.relative_to(root)))
            if path.stat().st_size > 10 * 1024**2:
                raise ValueError("Source vượt giới hạn: " + str(path.relative_to(root)))
            if path.suffix.lower() not in BINARY_SUFFIXES and SECRET.search(
                path.read_text(encoding="utf-8-sig")
            ):
                raise ValueError(
                    "Dừng đóng gói vì phát hiện mẫu khóa tại "
                    + str(path.relative_to(root))
                )
            files.append(path)
    if kind in {"server", "editor"}:
        files += [
            root / name
            for name in (
                "requirements.lock.txt",
                "requirements.txt",
                "Cai_Moi_Truong.bat",
                "Kiem_Tra_Moi_Truong.bat",
                "Chay_Sunny_Editor.bat",
                "capcut-mate/LICENSE",
                "capcut-mate/NOTICE",
                "config/__init__.py",
                "config/settings.py",
                "config/effects_data.py",
                "config/pro_blacklist.json",
            )
            if (root / name).is_file()
        ]
    return sorted(set(files))


def package(root: Path, target: Path, kind="workstation"):
    tree = ast.parse(
        (root / "sunny_workstation/__init__.py").read_text(encoding="utf-8")
    )
    namespace = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }
    files = release_files(root, kind)
    contents = {
        (p.name if kind == "portal" else p.relative_to(root).as_posix()): source_bytes(
            p
        )
        for p in files
    }
    manifest = {
        "kind": kind,
        "version": namespace["VERSION"],
        "protocol": namespace["PROTOCOL"],
        "python_min": "3.12" if kind in {"server", "editor", "portal"} else "3.11",
        "python_max_exclusive": "3.15",
        "files": {
            name: hashlib.sha256(data).hexdigest() for name, data in contents.items()
        },
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for name, data in contents.items():
            archive.writestr(name, data)
        archive.writestr(
            "release.json", json.dumps(manifest, ensure_ascii=False, indent=2)
        )
    return manifest


def source_bytes(path: Path) -> bytes:
    if path.parent.name == "blueprints" and path.suffix == ".json":
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        value.pop("source_dataset", None)
        for variant in value.get("variants", []):
            variant.pop("evidence", None)
        return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return path.read_bytes()


def package_workstation(root: Path, target: Path):
    return package(root, target)


def prepare_portal(root: Path):
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from core.jewelry.support_prompts import support_prompt
    from sunny_workstation import VERSION

    folder = root / "sunny_portal"
    configuration = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    configuration["version"] = VERSION
    configuration["editor_release"]["version"] = VERSION
    (folder / "config.json").write_text(
        json.dumps(configuration, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    prompts = {kind: support_prompt(kind) for kind in ("install", "repair", "update")}
    (folder / "prompts.json").write_text(
        json.dumps(prompts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (folder / "logo.png").write_bytes((root / "ui/sunny_gems_logo.png").read_bytes())
    from sunny_portal.editor_shell import build

    build(root / "ui", folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    prepare_portal(ROOT)
    for kind in ("workstation", "server", "editor", "portal"):
        result = package(ROOT, args.output / f"sunny-{kind}.zip", kind)
        print(f"{kind}: {result['version']} · {len(result['files'])} files")
