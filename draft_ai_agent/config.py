from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


PACKAGE_DIR = Path(__file__).resolve().parent
WORKSPACE_DIR = PACKAGE_DIR.parent
DEFAULT_CAPCUT_DRAFT_ROOT = (
    Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    / "CapCut"
    / "User Data"
    / "Projects"
    / "com.lveditor.draft"
)
DEFAULT_CAPCUT_CACHE_ROOT = (
    Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    / "CapCut"
    / "User Data"
    / "Cache"
)


@dataclass(slots=True)
class AgentSettings:
    draft_root: Path = field(
        default_factory=lambda: Path(
            os.environ.get("DRAFT_AI_CAPCUT_ROOT", DEFAULT_CAPCUT_DRAFT_ROOT)
        )
    )
    artifact_dir: Path = field(
        default_factory=lambda: Path(
            os.environ.get("DRAFT_AI_ARTIFACT_DIR", PACKAGE_DIR / "artifacts")
        )
    )
    capcut_cache_root: Path = field(
        default_factory=lambda: Path(
            os.environ.get("DRAFT_AI_CAPCUT_CACHE_ROOT", DEFAULT_CAPCUT_CACHE_ROOT)
        )
    )
    custom_sfx_root: Path = field(
        default_factory=lambda: Path(
            os.environ.get("DRAFT_AI_CUSTOM_SFX_ROOT", WORKSPACE_DIR / "sfx_library")
        )
    )
    clone_suffix: str = "_ai_edited"
    random_seed: int = 20260723
    minimum_style_confidence: float = 0.8

    @property
    def model_path(self) -> Path:
        return self.artifact_dir / "style_model.json"

    @property
    def dataset_path(self) -> Path:
        return self.artifact_dir / "draft_dataset.jsonl"

    @property
    def sfx_catalog_path(self) -> Path:
        return self.artifact_dir / "capcut_sfx_catalog.json"

    @property
    def custom_sfx_catalog_path(self) -> Path:
        return self.artifact_dir / "custom_sfx_catalog.json"

    @property
    def session_settings_path(self) -> Path:
        return (
            Path(os.environ.get("SUNNY_STUDIO_CONFIG_ROOT", WORKSPACE_DIR / "config"))
            / "story_editor_session.json"
        )

    @property
    def agent_exchange_dir(self) -> Path:
        return self.artifact_dir / "agent_exchange"

    @property
    def material_catalog_path(self) -> Path:
        return self.artifact_dir / "capcut_materials.sqlite3"

    @property
    def human_approvals_path(self) -> Path:
        return (
            Path(os.environ.get("SUNNY_STUDIO_CONFIG_ROOT", WORKSPACE_DIR / "config"))
            / "human_approved_drafts.json"
        )

    @property
    def human_corrections_path(self) -> Path:
        return self.artifact_dir / "human_corrections.jsonl"

    @property
    def context_cache_dir(self) -> Path:
        return self.artifact_dir / "context_cache"

    def ensure_directories(self) -> None:
        self.artifact_dir.mkdir(parents=True, exist_ok=True)
