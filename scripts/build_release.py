from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from check_release import inspect_files


ROOT = Path(__file__).resolve().parents[1]
ROOT_FILES = ("Install_CapCut_Story_Editor.bat", "Kiem_Tra_Moi_Truong.bat", "Run_CapCut_Story_Editor_AI.bat",
              "Mo_Tool_CapCut_AI.bat", "Install_Skill.bat", "requirements.lock.txt")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    target = args.destination.expanduser().resolve()
    if target.exists():
        raise SystemExit("Destination exists; use a new empty folder. No deletion performed.")
    target.mkdir(parents=True)
    paths = list(ROOT_FILES)
    paths += [str(p.relative_to(ROOT)) for p in (ROOT / "draft_ai_agent").glob("*.py")]
    paths += [str(p.relative_to(ROOT)) for p in (ROOT / "draft_ai_agent/blueprints").glob("*.json")]
    paths += [str(p.relative_to(ROOT)) for p in (ROOT / "scripts").glob("*.py")]
    paths += [str(p.relative_to(ROOT)) for p in (ROOT / "tests").glob("test_*.py")]
    paths += [str(p.relative_to(ROOT)) for p in (ROOT / "skills/capcut-story-agent").rglob("*") if p.is_file() and p.suffix in {".md", ".yaml"} and p.name != "local-workspace.md"]
    paths += ["draft_ai_agent/requirements.txt"]
    for relative in paths:
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, destination)
    for source, destination in (("README.md", "README.md"), ("BAO_CAO_RA_SOAT.md", "BAO_CAO_RA_SOAT.md"), ("HUONG_DAN_CHUYEN_DU_LIEU.md", "HUONG_DAN_CHUYEN_DU_LIEU.md"), ("gitignore", ".gitignore"), ("gitattributes", ".gitattributes"), ("runtime.env.example", "runtime.env.example")):
        source_path = ROOT / "deployment" / source
        if not source_path.is_file():
            source_path = ROOT / destination
        shutil.copyfile(source_path, target / destination)
    (target / "requirements.txt").write_text("-r requirements.lock.txt\n", encoding="ascii")
    for path in (target / "draft_ai_agent/blueprints").glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        data.pop("source_dataset", None)
        for variant in data.get("variants", []):
            variant.pop("evidence", None)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    files = sorted(p for p in target.rglob("*") if p.is_file())
    for path in files:
        content = path.read_text(encoding="utf-8-sig")
        path.write_text(content, encoding="utf-8", newline="\n")
    report = inspect_files(target, files)
    if not report["passed"]:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        raise SystemExit("Publication blocked by release scan. Files retained for inspection.")
    manifest = {p.relative_to(target).as_posix(): {"sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": p.stat().st_size} for p in files}
    (target / "publish_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"destination": str(target), "files": len(files) + 1, "bytes": sum(x["bytes"] for x in manifest.values()), "secret_scan": report}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
