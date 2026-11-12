from __future__ import annotations

import hashlib
import json
import subprocess
import wave
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .audio_analysis import detect_audible_onset_us
from .media_runtime import audio_duration_us
from .schemas import CustomSfxLibraryScanResponse
from .utils import median, normalize_text, replace_file_atomic


CUSTOM_SFX_CATEGORIES = (
    "impact",
    "pop",
    "whoosh",
    "ding",
    "cartoon",
    "laugh",
    "awkward_pause",
    "cash",
    "eating",
    "other",
)
SUPPORTED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}
CATEGORY_ALIASES = {
    "swhoosh": "whoosh",
    "swoosh": "whoosh",
    "swish": "whoosh",
    "awkward": "awkward_pause",
    "pause": "awkward_pause",
    "money": "cash",
    "coin": "cash",
    "comedy": "cartoon",
}


class CustomSfxLibraryScanner:
    def __init__(self, library_root: str | Path):
        self.library_root = Path(library_root).expanduser().resolve()

    def scan(self, output_path: str | Path) -> CustomSfxLibraryScanResponse:
        output = Path(output_path).expanduser().resolve()
        warnings: list[str] = []
        self._ensure_categories()
        assets_by_hash: dict[str, dict[str, Any]] = {}
        unknown_folders: set[str] = set()
        for path in sorted(self.library_root.rglob("*")):
            if (
                not path.is_file()
                or path.suffix.casefold() not in SUPPORTED_AUDIO_EXTENSIONS
            ):
                continue
            relative = path.relative_to(self.library_root)
            folder = relative.parts[0] if len(relative.parts) > 1 else "other"
            category = self._canonical_category(folder)
            if category == "other" and normalize_text(folder) != "other":
                unknown_folders.add(folder)
            try:
                content_hash = self._file_hash(path)
                duration_us = self._audio_duration_us(path)
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                warnings.append(f"Bỏ qua file SFX {path.name}: {exc}")
                continue
            asset = {
                "custom_id": content_hash,
                "title": path.stem,
                "duration_us": duration_us,
                "path": str(path.resolve()),
                "category": category,
                "source": "custom_sfx",
            }
            audible_onset_us = detect_audible_onset_us(str(path), duration_us)
            if audible_onset_us is not None:
                asset["audible_onset_us"] = audible_onset_us
            assets_by_hash.setdefault(content_hash, asset)
        if unknown_folders:
            warnings.append(
                "Các thư mục không nhận diện được đã chuyển vào nhóm other: "
                + ", ".join(sorted(unknown_folders))
            )
        assets = sorted(
            assets_by_hash.values(),
            key=lambda value: (
                str(value["category"]),
                normalize_text(value["title"]),
                str(value["custom_id"]),
            ),
        )
        category_counts = dict(
            sorted(Counter(str(asset["category"]) for asset in assets).items())
        )
        artifact = {
            "schema_version": 1,
            "created_at": datetime.now(UTC).isoformat(),
            "library_root": str(self.library_root),
            "local_assets": len(assets),
            "category_counts": category_counts,
            "assets": assets,
            "warnings": warnings,
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_suffix(output.suffix + ".tmp")
        temporary.write_text(
            json.dumps(artifact, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        replace_file_atomic(temporary, output)
        return CustomSfxLibraryScanResponse(
            output_path=str(output),
            library_root=str(self.library_root),
            local_assets=len(assets),
            category_counts=category_counts,
            warnings=warnings,
        )

    @staticmethod
    def load(path: str | Path) -> dict[str, Any]:
        catalog_path = Path(path).expanduser().resolve()
        if not catalog_path.is_file():
            raise FileNotFoundError(f"Custom SFX catalog not found: {catalog_path}")
        value = json.loads(catalog_path.read_text(encoding="utf-8"))
        if not isinstance(value.get("assets"), list):
            raise ValueError(f"Invalid custom SFX catalog: {catalog_path}")
        return value

    def _ensure_categories(self) -> None:
        self.library_root.mkdir(parents=True, exist_ok=True)
        for category in CUSTOM_SFX_CATEGORIES:
            (self.library_root / category).mkdir(exist_ok=True)

    @staticmethod
    def _canonical_category(folder: str) -> str:
        normalized = normalize_text(folder).replace(" ", "_")
        normalized = CATEGORY_ALIASES.get(normalized, normalized)
        return normalized if normalized in CUSTOM_SFX_CATEGORIES else "other"

    @staticmethod
    def _file_hash(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _audio_duration_us(path: Path) -> int:
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            process = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(path),
                ],
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
                creationflags=creation_flags,
            )
            duration = float(process.stdout.strip())
            return max(int(duration * 1_000_000), 50_000)
        except (
            FileNotFoundError,
            subprocess.CalledProcessError,
            subprocess.TimeoutExpired,
            ValueError,
        ):
            if path.suffix.casefold() == ".wav":
                try:
                    with wave.open(str(path), "rb") as audio:
                        duration = audio.getnframes() / max(audio.getframerate(), 1)
                        return max(int(duration * 1_000_000), 50_000)
                except (wave.Error, EOFError):
                    pass
            return audio_duration_us(path)


def build_custom_sfx_profile(
    assets: list[dict[str, Any]],
    learned_library: dict[str, Any],
) -> dict[str, Any]:
    existing_paths = {
        str(item.get("template", {}).get("audio_material", {}).get("path", ""))
        .replace("\\", "/")
        .casefold()
        for item in learned_library.values()
    }
    category_volumes: dict[str, list[float]] = defaultdict(list)
    global_volumes: list[float] = []
    for item in learned_library.values():
        category = str(item.get("category", "other"))
        volume = float(item.get("volume", 0.5) or 0.5)
        category_volumes[category].append(volume)
        global_volumes.append(volume)
    default_volume = median(global_volumes, 0.5)

    library: dict[str, Any] = {}
    for asset in assets:
        path = str(asset.get("path", "")).strip()
        normalized_path = path.replace("\\", "/").casefold()
        if not path or normalized_path in existing_paths or not Path(path).is_file():
            continue
        category = str(asset.get("category", "other"))
        audible_onset_us = asset.get("audible_onset_us")
        if audible_onset_us is None:
            audible_onset_us = detect_audible_onset_us(
                path,
                int(asset.get("duration_us", 0) or 0) or None,
            )
        custom_id = str(asset.get("custom_id", "")).strip()
        if not custom_id:
            continue
        key = f"custom_sfx:{custom_id[:20]}:{category}"
        library[key] = {
            "count": 6,
            "duration_us": max(int(asset.get("duration_us", 1_000_000)), 50_000),
            "volume": median(
                category_volumes.get(category, []),
                default_volume,
            ),
            "category": category,
            "catalog_asset": asset,
        }
        if audible_onset_us is not None:
            library[key]["audible_onset_us"] = max(
                int(audible_onset_us or 0),
                0,
            )
    return library
