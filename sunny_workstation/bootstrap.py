from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from .common import atomic_json, read_json
from .updater import activate, prepare_update, validate_release


def install(home: Path, bundle: Path):
    home = home.resolve()
    home.mkdir(parents=True, exist_ok=True)
    bundle = bundle.resolve(strict=True)
    config = read_json(bundle / "connection.json")
    current = Path(__file__).resolve().parents[1]
    manifest = validate_release(current)
    candidate = prepare_update(
        home,
        bundle / "sunny-workstation.zip",
        {"sha256": config["package_sha256"], "version": manifest["version"]},
    )
    if not (home / "active.json").exists():
        activate(home, candidate)
    shutil.copy2(current / "sunny_workstation/launcher.py", home / "launch.py")
    (home / "desktop.py").write_text(
        'import json,runpy,sys\nsys.dont_write_bytecode=True\nfrom pathlib import Path\nhome=Path(sys.argv[1])\nactive=json.loads((home/"active.json").read_text())\nsys.path.insert(0,str(home/"versions"/active["directory"]))\nrunpy.run_module("sunny_workstation.desktop",run_name="__main__")\n',
        encoding="utf-8",
    )
    atomic_json(home / "install-context.json", config)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    install(args.home, args.bundle)
