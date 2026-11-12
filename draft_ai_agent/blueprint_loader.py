from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from .schemas import StyleId


class ChannelBlueprintLoader:
    def __init__(self, blueprint_dir: str | Path | None = None):
        self.blueprint_dir = Path(blueprint_dir or Path(__file__).parent / "blueprints")

    def load_style(self, style_id: StyleId) -> tuple[str, dict[str, Any]]:
        channel = self._channel_for_style(style_id)
        path = self.blueprint_dir / f"channel_{channel.lower()}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        for variant in data.get("variants", []):
            if variant.get("style_id") == style_id.value:
                self._validate(data, variant, path)
                return str(data["blueprint_id"]), self._with_shared_text(variant)
        raise ValueError(f"Blueprint has no variant for {style_id.value}: {path}")

    def _with_shared_text(self, variant: dict[str, Any]) -> dict[str, Any]:
        path = self.blueprint_dir / "shared_text_rules.json"
        shared = json.loads(path.read_text(encoding="utf-8"))
        if shared.get("schema_version") != 1:
            raise ValueError(f"Unsupported shared text schema: {path}")
        resolved = deepcopy(variant)
        text = resolved.setdefault("text", {})
        local_highlight = text.get("highlight", {})
        text["highlight"] = deepcopy(shared.get("highlight", {}))
        for key in ("color", "enabled"):
            if key in local_highlight:
                text["highlight"][key] = deepcopy(local_highlight[key])
        text["capitalization"] = deepcopy(shared.get("capitalization", {}))
        return resolved

    @staticmethod
    def _channel_for_style(style_id: StyleId) -> str:
        mapping = {
            StyleId.channel_a_vanitosa: "A",
            StyleId.channel_a_tiso_montserrat: "A",
            StyleId.channel_b_little_things: "B",
            StyleId.channel_c_tiso_linotte: "C",
        }
        return mapping[style_id]

    @staticmethod
    def _validate(data: dict[str, Any], variant: dict[str, Any], path: Path) -> None:
        if data.get("schema_version") != 1:
            raise ValueError(f"Unsupported blueprint schema: {path}")
        if not data.get("blueprint_id"):
            raise ValueError(f"Missing blueprint_id: {path}")
        constraints = variant.get("constraints", {})
        if constraints.get("deterministic") is not True:
            raise ValueError(f"Blueprint must be deterministic: {path}")
        if constraints.get("allow_api_structure_decisions") is not False:
            raise ValueError(f"API structure decisions must be disabled: {path}")
