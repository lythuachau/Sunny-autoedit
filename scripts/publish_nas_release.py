from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from sunny_workstation.common import atomic_json, digest, extract_archive, protect
from sunny_workstation.nas_releases import TRUST_FILE, verify_manifest
from sunny_workstation.updater import validate_release

ROOT = Path(__file__).resolve().parents[1]


def initialize(key_file: Path) -> None:
    if key_file.exists() or TRUST_FILE.exists():
        raise ValueError("Signing identity already exists; it was not replaced.")
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    private = key.private_bytes(
        serialization.Encoding.DER,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    numbers = key.public_key().public_numbers()
    modulus = numbers.n.to_bytes(384, "big")
    trust = {
        "schema": 1,
        "algorithm": "RS256",
        "key_id": hashlib.sha256(modulus).hexdigest(),
        "modulus": base64.b64encode(modulus).decode("ascii"),
        "exponent": base64.b64encode(numbers.e.to_bytes(3, "big")).decode("ascii"),
    }
    key_file.parent.mkdir(parents=True, exist_ok=True)
    with key_file.open("x", encoding="ascii") as stream:
        stream.write(protect(base64.b64encode(private).decode("ascii")))
    atomic_json(TRUST_FILE, trust)
    bootstrap = ROOT / "scripts/install_editor_from_nas.ps1"
    text = bootstrap.read_text(encoding="utf-8")
    marker = "__SUNNY_RELEASE_TRUST_BASE64__"
    if text.count(marker) != 1:
        raise ValueError("Bootstrap trust marker is not unique.")
    encoded = base64.b64encode(json.dumps(trust).encode("utf-8")).decode("ascii")
    bootstrap.write_text(text.replace(marker, encoded), encoding="utf-8-sig")


def signing_key(key_file: Path):
    private = base64.b64decode(
        protect(key_file.read_text(encoding="ascii"), decrypt=True)
    )
    key = serialization.load_der_private_key(private, password=None)
    trust = json.loads(TRUST_FILE.read_text(encoding="utf-8"))
    numbers = key.public_key().public_numbers()
    if (
        base64.b64encode(numbers.n.to_bytes(384, "big")).decode("ascii")
        != trust["modulus"]
    ):
        raise ValueError("Signing key does not match the pinned public key.")
    return key, trust["key_id"]


def copy_immutable(source: Path, target: Path) -> None:
    if target.is_file():
        if digest(source) != digest(target):
            raise ValueError("Existing immutable release differs: " + str(target))
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name("." + target.name + "." + uuid4().hex + ".tmp")
    try:
        shutil.copyfile(source, temporary)
        if digest(temporary) != digest(source):
            raise ValueError("Release copy verification failed.")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def publish(args) -> dict:
    import tempfile
    from zipfile import ZipFile

    with ZipFile(args.archive) as archive:
        info = archive.getinfo("release.json")
        if info.file_size > 2 * 1024**2:
            raise ValueError("Oversized package manifest.")
        manifest = json.loads(archive.read(info))
    with tempfile.TemporaryDirectory(prefix="sunny-release-verify-") as directory:
        target = Path(directory)
        extract_archive(args.archive, target, code=True)
        validate_release(target, kind="editor", version=manifest["version"])
    payload = {
        "schema": 1,
        "kind": "editor",
        "version": manifest["version"],
        "protocol": manifest["protocol"],
        "archive": "sunny-editor.zip",
        "size": args.archive.stat().st_size,
        "sha256": digest(args.archive),
        "published_at": datetime.now(UTC).isoformat(),
    }
    key, key_id = signing_key(args.key_file)
    version_folder = args.nas_root / payload["version"]
    descriptor = version_folder / "release.json"
    if descriptor.exists():
        envelope = json.loads(descriptor.read_text(encoding="utf-8"))
        existing = verify_manifest(envelope)
        if any(
            existing[name] != payload[name]
            for name in payload
            if name != "published_at"
        ):
            raise ValueError("Version already published with different contents.")
        payload = existing
    else:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        envelope = {
            "schema": 1,
            "key_id": key_id,
            "payload": base64.b64encode(raw).decode("ascii"),
            "signature": base64.b64encode(
                key.sign(raw, padding.PKCS1v15(), hashes.SHA256())
            ).decode("ascii"),
        }
        verify_manifest(envelope)
    copy_immutable(args.archive, version_folder / "sunny-editor.zip")
    if not descriptor.exists():
        atomic_json(descriptor, envelope)
    copy_immutable(descriptor, args.mirror_root / payload["version"] / "release.json")
    copy_immutable(
        version_folder / "sunny-editor.zip",
        args.mirror_root / payload["version"] / "sunny-editor.zip",
    )
    bootstrap = ROOT / "scripts/install_editor_from_nas.ps1"
    bootstrap_target = args.mirror_root / "install-editor.ps1"
    temporary = bootstrap_target.with_suffix(".next")
    shutil.copyfile(bootstrap, temporary)
    temporary.replace(bootstrap_target)
    if args.promote:
        for root in (args.nas_root, args.mirror_root):
            stable = root / "stable.json"
            if stable.exists():
                current = verify_manifest(
                    json.loads(stable.read_text(encoding="utf-8"))
                )
                if tuple(map(int, current["version"].split("."))) > tuple(
                    map(int, payload["version"].split("."))
                ):
                    raise ValueError(
                        "Stable channel downgrade requires a separate rollback decision."
                    )
        for root in (args.nas_root, args.mirror_root):
            stable = root / "stable.json"
            if stable.exists():
                shutil.copyfile(stable, root / "previous-stable.json")
            atomic_json(stable, envelope)
    return payload | {"promoted": args.promote}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--initialize", action="store_true")
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--nas-root", type=Path)
    parser.add_argument("--mirror-root", type=Path)
    parser.add_argument("--promote", action="store_true")
    args = parser.parse_args()
    if args.key_file.resolve().is_relative_to(ROOT):
        parser.error("Keep the protected publisher key outside the source checkout.")
    if args.initialize:
        initialize(args.key_file)
        print(
            "Publisher identity initialized; private key is protected by Windows DPAPI."
        )
    else:
        if not all((args.archive, args.nas_root, args.mirror_root)):
            parser.error("Publishing requires archive, nas-root and mirror-root.")
        print(json.dumps(publish(args), ensure_ascii=False))


if __name__ == "__main__":
    main()
