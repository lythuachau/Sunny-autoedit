from __future__ import annotations

from collections import Counter
from typing import Any

from .schemas import FontFamily, StyleId, StyleLabel
from .utils import normalize_text, path_name


class StyleLabeler:
    def detect_font_family(self, text_material: dict[str, Any]) -> FontFamily:
        from .draft_inspection import text_payload
        styles = text_payload(text_material).get("styles", [])
        paths = [s.get("font", {}).get("path", "") for s in styles if s.get("font", {}).get("path")]
        values = paths or [text_material.get("font_path") or text_material.get("font_name") or text_material.get("font_title", "")]
        normalized = normalize_text(" ".join(str(value) for value in values))
        if "montserrat" in normalized and ("linotte" in normalized or "ninotte" in normalized):
            return FontFamily.other
        if "linotte" in normalized or "ninotte" in normalized:
            return FontFamily.linotte
        if "montserrat" in normalized:
            return FontFamily.montserrat
        return FontFamily.other

    def music_keys(self, content: dict[str, Any]) -> set[str]:
        from .draft_inspection import active_content
        content = active_content(content)
        materials = content.get("materials", {})
        audios = {
            item.get("id"): item
            for item in materials.get("audios", [])
            if isinstance(item, dict)
        }
        keys: set[str] = set()
        for track in content.get("tracks", []):
            if track.get("type") != "audio":
                continue
            for segment in track.get("segments", []):
                audio = audios.get(segment.get("material_id"), {})
                value = normalize_text(
                    audio.get("name") or path_name(str(audio.get("path", "")))
                )
                if "vanitosa" in value:
                    keys.add("vanitosa")
                if "little things" in value:
                    keys.add("little_things")
                if "tiso" in value:
                    keys.add("tiso")
        return keys

    def font_counts(self, content: dict[str, Any]) -> Counter[str]:
        from .draft_inspection import active_content
        content = active_content(content)
        counts: Counter[str] = Counter()
        materials = {item.get("id"): item for item in content.get("materials", {}).get("texts", [])}
        for track in content.get("tracks", []):
            if track.get("type") == "text":
                for segment in track.get("segments", []):
                    counts[self.detect_font_family(materials.get(segment.get("material_id"), {})).value] += 1
        return counts

    def label(self, content: dict[str, Any]) -> StyleLabel | None:
        music = self.music_keys(content)
        fonts = self.font_counts(content)
        warnings: list[str] = []
        if len(music) > 1:
            warnings.append(f"Multiple style music keys found: {sorted(music)}")
            return None
        if music == {"vanitosa"}:
            return StyleLabel(
                style_id=StyleId.channel_a_vanitosa,
                public_channel="A",
                confidence=1,
                evidence=["active_music=vanitosa"],
                warnings=warnings,
            )
        if music == {"little_things"}:
            return StyleLabel(
                style_id=StyleId.channel_b_little_things,
                public_channel="B",
                confidence=1,
                evidence=["active_music=little_things"],
                warnings=warnings,
            )
        if music == {"tiso"}:
            linotte = fonts[FontFamily.linotte.value]
            montserrat = fonts[FontFamily.montserrat.value]
            if linotte > montserrat:
                return StyleLabel(
                    style_id=StyleId.channel_c_tiso_linotte,
                    public_channel="C",
                    confidence=linotte / max(linotte + montserrat, 1),
                    evidence=["active_music=tiso", f"linotte_texts={linotte}"],
                    warnings=warnings,
                )
            if montserrat > linotte:
                return StyleLabel(
                    style_id=StyleId.channel_a_tiso_montserrat,
                    public_channel="A",
                    confidence=montserrat / max(linotte + montserrat, 1),
                    evidence=["active_music=tiso", f"montserrat_texts={montserrat}"],
                    warnings=warnings,
                )
            warnings.append("TISO draft has no dominant Linotte or Montserrat font")
        return None

    def style_from_instruction(self, instruction: str) -> StyleId | None:
        value = normalize_text(instruction)
        if "vanitosa" in value:
            return StyleId.channel_a_vanitosa
        if "little things" in value or "channel b" in value or "kenh b" in value:
            return StyleId.channel_b_little_things
        if (
            "linotte" in value
            or "ninotte" in value
            or "channel c" in value
            or "kenh c" in value
        ):
            return StyleId.channel_c_tiso_linotte
        if "tiso" in value and "montserrat" in value:
            return StyleId.channel_a_tiso_montserrat
        if "channel a tiso" in value or "kenh a tiso" in value:
            return StyleId.channel_a_tiso_montserrat
        if "channel a" in value or "kenh a" in value:
            return StyleId.channel_a_vanitosa
        return None
