from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageFont

from .animations import (
    expected_text_animations,
    inspect_animation_records,
    validate_text_animations,
)
from .caption_display import title_case_products
from .caption_timing import DISPLAY_POLICIES, layout_captions
from .caption_timing import POLICY as CAPTION_POLICY
from .caption_timing import SUPPORTED_POLICIES as CAPTION_POLICIES
from .media import file_hash
from .stickers import add_stickers, inspect_stickers, validate_stickers
from .subtitles import correct_subtitles, spoken_words
from .text_highlights import apply_text_highlights, style_ranges

PRESENTATION_TRACKS = {"Title", "Captions", "Logo"}


def presentation_for(configuration):
    return (
        configuration.automation.presentation
        if configuration and configuration.automation
        else None
    )


_WINFONT_ID_RE = re.compile(r"^winfont_[0-9a-f]{16}$")
_ZERO_MD5 = "0" * 32
_ENUM_SUFFIX_RE = re.compile(r"_[0-9]{4}$")
_PREFERRED_FONT_KEYWORDS = (
    "montserrat",
    "be vietnam",
    "inter",
    "roboto",
    "arial",
    "playfair",
    "poppins",
    "lato",
    "nunito",
    "oswald",
    "lexend",
    "merriweather",
    "quicksand",
    "manrope",
    "plus jakarta",
    "anton",
    "bebas",
    "cabin",
    "beausans",
    "nexa",
    "utm",
    "svn",
    "dfvn",
)
_WINDOWS_FONTS_LOCK = threading.RLock()
_WINDOWS_FONTS_CACHE: dict[str, tuple[float, dict[str, LocalWindowsFont]]] = {}


@dataclass(frozen=True)
class LocalWindowsFont:
    resource_id: str
    name: str
    path: Path
    posix_path: str
    filename: str


def is_local_windows_font_id(resource_id: str) -> bool:
    return bool(_WINFONT_ID_RE.fullmatch(str(resource_id or "").strip()))


def default_windows_user_fonts_dir() -> Path | None:
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    if not local_app:
        return None
    candidate = Path(local_app) / "Microsoft" / "Windows" / "Fonts"
    return candidate if candidate.is_dir() else None


def _clean_font_stem(path: Path) -> str:
    stem = re.sub(r"[_\s]+", " ", path.stem).strip()
    return stem or path.name


def _extract_local_font_display_name(path: Path) -> str:
    fallback = _clean_font_stem(path)
    try:
        fam, sty = ImageFont.truetype(str(path), 16).getname()
    except Exception:  # noqa: BLE001
        return fallback
    fam_s = str(fam or "").strip()
    sty_s = str(sty or "").strip()
    if (
        not fam_s
        or "?" in fam_s
        or sum(1 for ch in fam_s if ch.isalnum()) < 2
    ):
        return fallback
    if (
        sty_s
        and "?" not in sty_s
        and sty_s.casefold() not in {"regular", "normal", "book"}
        and sty_s.casefold() not in fam_s.casefold()
    ):
        return f"{fam_s} {sty_s}"
    return fam_s


def list_local_windows_fonts(
    fonts_dir: Path | None = None,
) -> dict[str, LocalWindowsFont]:
    """Scan installed Windows User Fonts (.ttf/.otf) with mtime caching and zero duplicate names."""
    root = fonts_dir if fonts_dir is not None else default_windows_user_fonts_dir()
    if root is None or not root.is_dir():
        return {}
    try:
        resolved_root = root.resolve()
        dir_mtime = resolved_root.stat().st_mtime
    except OSError:
        return {}

    cache_key = str(resolved_root)
    with _WINDOWS_FONTS_LOCK:
        cached = _WINDOWS_FONTS_CACHE.get(cache_key)
        if cached is not None and cached[0] == dir_mtime:
            return dict(cached[1])

    by_name: dict[str, LocalWindowsFont] = {}
    try:
        entries = sorted(resolved_root.iterdir(), key=lambda p: p.name.casefold())
    except OSError:
        return {}

    for entry in entries:
        if entry.name.startswith("._") or entry.suffix.lower() not in {".ttf", ".otf"}:
            continue
        try:
            resolved = entry.resolve()
            if (
                not resolved.is_relative_to(resolved_root)
                or not resolved.is_file()
                or resolved.stat().st_size > 16 * 1024**2
            ):
                continue
        except OSError:
            continue
        posix_path = resolved.as_posix()
        rid = "winfont_" + hashlib.sha256(posix_path.casefold().encode("utf-8")).hexdigest()[:16]
        disp = _extract_local_font_display_name(resolved)
        norm_key = disp.casefold()
        item = LocalWindowsFont(
            resource_id=rid,
            name=disp,
            path=resolved,
            posix_path=posix_path,
            filename=resolved.name,
        )
        prev = by_name.get(norm_key)
        # Prefer .ttf over .otf if identical font family+style exists twice
        if prev is None or (prev.path.suffix.lower() == ".otf" and resolved.suffix.lower() == ".ttf"):
            by_name[norm_key] = item

    result = {item.resource_id: item for item in by_name.values()}
    with _WINDOWS_FONTS_LOCK:
        _WINDOWS_FONTS_CACHE[cache_key] = (dir_mtime, result)
    return dict(result)


def resolve_local_windows_font(
    resource_id: str,
    *,
    fonts_dir: Path | None = None,
) -> LocalWindowsFont | None:
    rid = str(resource_id or "").strip()
    if not is_local_windows_font_id(rid):
        return None
    return list_local_windows_fonts(fonts_dir=fonts_dir).get(rid)


def apply_local_font_to_text_material(
    material: dict[str, Any],
    local_font: LocalWindowsFont,
) -> None:
    """Apply a local Windows .ttf/.otf font onto a CapCut text/subtitle material (matching CapCut native schema)."""
    material["font_path"] = local_font.posix_path
    material["font_name"] = local_font.name
    material["font_title"] = local_font.name
    material["font_resource_id"] = ""
    material["font_id"] = ""
    material["fonts"] = []
    raw_content = material.get("content")
    if isinstance(raw_content, str) and raw_content.strip():
        try:
            body = json.loads(raw_content)
        except ValueError:
            body = None
        if isinstance(body, dict) and isinstance(body.get("styles"), list):
            for st in body["styles"]:
                if isinstance(st, dict):
                    st["font"] = {"path": local_font.posix_path, "id": ""}
            material["content"] = json.dumps(body, ensure_ascii=False)


def _capcut_effect_font_cached(cache_dir: Path | None, meta: Any) -> bool:
    if cache_dir is None:
        return False
    rid = str(getattr(meta, "resource_id", "") or "")
    md5 = str(getattr(meta, "md5", "") or "")
    if not (re.fullmatch(r"\d+", rid) and re.fullmatch(r"[a-f0-9]{32}", md5) and md5 != _ZERO_MD5):
        return False
    try:
        pkg = (cache_dir / rid / md5)
        if not pkg.is_dir():
            return False
        for idx, cand in enumerate(pkg.rglob("*")):
            if idx >= 64:
                break
            if (
                cand.suffix.lower() in {".ttf", ".otf", ".woff", ".woff2"}
                and not cand.name.startswith("._")
                and cand.is_file()
            ):
                return True
    except OSError:
        return False
    return False


def _is_preferred_font_name(name: str) -> bool:
    low = name.casefold()
    return any(kw in low for kw in _PREFERRED_FONT_KEYWORDS)


def font_options(library) -> dict:
    return {str(item.value.resource_id): item for item in library.FontType}


def build_deduplicated_font_catalog(
    library,
    *,
    selected_ids: set[str] | None = None,
    query: str = "",
    limit: int | None = None,
    cache_dir: Path | None = None,
    include_windows: bool = True,
    fonts_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """
    Build a 100% deduplicated font catalog combining:
      1. Installed Windows User Fonts (source='windows', cached=True, real preview + direct CapCut path)
      2. Deduplicated CapCut International fonts (source='capcut', 1 canonical ID per font name,
         filtering '[none]' placeholders and preferring selected -> locally cached -> valid MD5 -> free).
    Returns (rows, total_unique_matching_count).
    """
    sel = {str(s).strip() for s in (selected_ids or set()) if str(s or "").strip()}
    q = str(query or "").strip().casefold()
    resolved_cache = cache_dir.resolve() if (cache_dir is not None and cache_dir.is_dir()) else None

    # 1. Local Windows User Fonts (already deduplicated by name)
    win_rows_pref: list[dict[str, Any]] = []
    win_rows_other: list[dict[str, Any]] = []
    win_selected: list[dict[str, Any]] = []
    if include_windows:
        for wf in list_local_windows_fonts(fonts_dir=fonts_dir).values():
            if q and q not in wf.name.casefold() and q not in wf.filename.casefold() and q not in wf.resource_id.casefold():
                continue
            row = {
                "resource_id": wf.resource_id,
                "name": wf.name,
                "title": wf.name,
                "source": "windows",
                "cached": True,
            }
            if wf.resource_id in sel:
                win_selected.append(row)
            elif _is_preferred_font_name(wf.name):
                win_rows_pref.append(row)
            else:
                win_rows_other.append(row)
        win_selected.sort(key=lambda r: r["name"].casefold())
        win_rows_pref.sort(key=lambda r: r["name"].casefold())
        win_rows_other.sort(key=lambda r: r["name"].casefold())
    win_all = win_selected + win_rows_pref + win_rows_other

    # 2. Deduplicate CapCut FontType strictly by normalized display name
    opts = font_options(library)
    best_by_name: dict[str, tuple[tuple[int, int, int, int, int, str], dict[str, Any]]] = {}
    for rid, enum_item in opts.items():
        meta = getattr(enum_item, "value", None)
        disp = str(getattr(meta, "name", "") or enum_item.name).strip()
        low = disp.casefold()
        if not disp or low in {"[none]", "none"}:
            continue
        rid_str = str(rid)
        md5 = str(getattr(meta, "md5", "") or "")
        is_sel = 1 if rid_str in sel else 0
        is_cached = 1 if _capcut_effect_font_cached(resolved_cache, meta) else 0
        has_valid_md5 = 1 if (len(md5) == 32 and md5 != _ZERO_MD5) else 0
        is_free = 1 if not bool(getattr(meta, "is_vip", False)) else 0
        is_canonical_enum = 1 if not _ENUM_SUFFIX_RE.search(str(getattr(enum_item, "name", ""))) else 0
        rank = (is_sel, is_cached, has_valid_md5, is_free, is_canonical_enum, rid_str)
        existing = best_by_name.get(low)
        if existing is None or rank > existing[0]:
            best_by_name[low] = (
                rank,
                {
                    "resource_id": rid_str,
                    "name": disp,
                    "title": disp,
                    "source": "capcut",
                    "cached": bool(is_cached),
                },
            )

    cc_selected: list[dict[str, Any]] = []
    cc_cached: list[dict[str, Any]] = []
    cc_pref: list[dict[str, Any]] = []
    cc_other: list[dict[str, Any]] = []
    for _rank, row in best_by_name.values():
        if q and q not in row["name"].casefold() and q not in row["resource_id"].casefold():
            continue
        if row["resource_id"] in sel:
            cc_selected.append(row)
        elif row["cached"]:
            cc_cached.append(row)
        elif _is_preferred_font_name(row["name"]):
            cc_pref.append(row)
        else:
            cc_other.append(row)
    cc_selected.sort(key=lambda r: r["name"].casefold())
    cc_cached.sort(key=lambda r: r["name"].casefold())
    cc_pref.sort(key=lambda r: r["name"].casefold())
    cc_other.sort(key=lambda r: r["name"].casefold())
    cc_all = cc_selected + cc_cached + cc_pref + cc_other

    total_unique = len(win_all) + len(cc_all)
    if limit is not None and limit > 0:
        # Always include selected + Windows fonts first, plus deduplicated CapCut fonts up to limit
        capcut_quota = max(limit, 80) if include_windows else limit
        combined = win_all + cc_all[:capcut_quota]
    else:
        combined = win_all + cc_all
    return combined, total_unique


def rgb(color: str) -> tuple[float, float, float]:
    return tuple(int(color[index : index + 2], 16) / 255 for index in (1, 3, 5))


def clipped_range(
    start_seconds: float, duration_seconds: float | None, total_us: int
) -> tuple[int, int]:
    start = round(start_seconds * 1_000_000)
    end = (
        total_us
        if duration_seconds is None
        else min(total_us, start + round(duration_seconds * 1_000_000))
    )
    if start >= end:
        raise ValueError("Thời điểm bắt đầu chữ/logo nằm sau phần voice đã cắt")
    return start, end - start


def caption_rows(
    audio,
    settings,
    canonical_script: str = "",
    *,
    timing_source="recognized_words",
    policy=CAPTION_POLICY,
    products=None,
    title_case=True,
) -> list[dict]:
    return layout_captions(
        audio,
        settings,
        canonical_script,
        timing_source=timing_source,
        policy=policy,
        products=products,
        title_case=title_case,
    ).rows


def legacy_caption_rows(audio, settings, canonical_script: str = "") -> list[dict]:
    rows = []
    current = None
    words = (
        correct_subtitles(audio, canonical_script).words
        if canonical_script.strip()
        else audio.mapped_words
    )
    for word in spoken_words(words):
        text = word.text.strip()
        if not text:
            continue
        if word.start_us < 0 or word.end_us > audio.duration_us:
            raise ValueError("Mốc từ phụ đề nằm ngoài audio đã chốt")
        split = (
            current
            and word.start_us >= current["end_us"]
            and (
                current["count"] + len(text.split()) > settings.max_words
                or len(current["text"]) + len(text) + 1 > settings.max_characters
            )
        )
        if current is None or split:
            current = {
                "text": text,
                "start_us": word.start_us,
                "end_us": word.end_us,
                "count": len(text.split()),
            }
            rows.append(current)
        else:
            if rows[:-1] and word.start_us < rows[-2]["end_us"]:
                raise ValueError(
                    "Timestamp lời lùi qua nhóm phụ đề trước; cần đối chiếu, không tự sửa mốc gốc"
                )
            current["text"] += " " + text
            current["start_us"] = min(current["start_us"], word.start_us)
            current["end_us"] = max(current["end_us"], word.end_us)
            current["count"] += len(text.split())
    if not rows:
        raise ValueError(
            "Chưa có mốc từ để tạo phụ đề; không gọi ASR mới hoặc đoán thời gian"
        )
    return [
        {
            "text": row["text"],
            "start_us": row["start_us"],
            "duration_us": row["end_us"] - row["start_us"],
        }
        for row in rows
    ]


def validate_logo(path: str, expected_hash: str) -> None:
    source = Path(path)
    if (
        not source.is_absolute()
        or not source.is_file()
        or source.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}
    ):
        raise ValueError("Logo cần đường dẫn tuyệt đối tới ảnh PNG/JPG/WEBP")
    if file_hash(source) != expected_hash:
        raise ValueError("File logo đã đổi; chọn lại để chốt đúng ảnh mới")
    with Image.open(source) as image:
        if image.width * image.height > 32_000_000:
            raise ValueError("Ảnh logo quá lớn; chọn ảnh tối đa 32 megapixel")
        image.verify()


def validate_presentation_materials(configuration, library) -> None:
    presentation = presentation_for(configuration)
    if not presentation:
        return
    fonts = font_options(library)
    for settings in (presentation.title, presentation.captions):
        if settings.enabled:
            validate_text_animations(settings.appearance.animations)
        rid = settings.appearance.font_resource_id
        if (
            settings.enabled
            and rid
            and rid not in fonts
            and resolve_local_windows_font(rid) is None
        ):
            raise ValueError("Font đã chọn chưa có metadata trong repo hoặc chưa cài trên máy")
    if presentation.logo.enabled:
        validate_logo(presentation.logo.path, presentation.logo.sha256)


def validate_presentation(plan, configuration, library) -> None:
    validate_presentation_materials(configuration, library)
    presentation = presentation_for(configuration)
    if not presentation:
        return
    validate_stickers(presentation, plan.audio.duration_us)
    if presentation.title.enabled:
        clipped_range(
            presentation.title.start_seconds,
            presentation.title.duration_seconds,
            plan.audio.duration_us,
        )
    if presentation.captions.enabled:
        caption_rows(
            plan.audio,
            presentation.captions,
            plan.caption_script,
            timing_source=plan.caption_timing_source,
            products=plan.caption_products,
            title_case=presentation.product_title_case is not False,
        )
    if presentation.logo.enabled:
        clipped_range(
            presentation.logo.start_seconds,
            presentation.logo.duration_seconds,
            plan.audio.duration_us,
        )


def text_segment(
    library, text: str, start: int, duration: int, appearance, *, auto_wrapping=True
):
    font = font_options(library).get(appearance.font_resource_id)
    local_win_font = (
        resolve_local_windows_font(appearance.font_resource_id)
        if font is None and is_local_windows_font_id(appearance.font_resource_id)
        else None
    )
    background = appearance.background
    segment = library.TextSegment(
        text,
        library.Timerange(start, duration),
        font=font,
        style=library.TextStyle(
            size=appearance.size,
            bold=appearance.bold,
            color=rgb(appearance.color),
            alpha=appearance.opacity_percent / 100,
            align=1,
            auto_wrapping=auto_wrapping,
        ),
        clip_settings=library.ClipSettings(
            transform_x=appearance.x_percent / 50, transform_y=appearance.y_percent / 50
        ),
        border=library.TextBorder(
            color=rgb(appearance.border_color), width=appearance.border_width
        )
        if appearance.border_width
        else None,
        shadow=library.TextShadow(
            color=rgb(appearance.shadow_settings.color or "#000000"),
            alpha=appearance.shadow_settings.opacity_percent / 100,
            diffuse=appearance.shadow_settings.blur,
            distance=appearance.shadow_settings.distance,
            angle=appearance.shadow_settings.angle,
        )
        if appearance.shadow and appearance.shadow_settings
        else library.TextShadow()
        if appearance.shadow
        else None,
        background=library.TextBackground(
            color=background.color,
            style=background.style,
            alpha=background.opacity_percent / 100,
            round_radius=background.corner_percent / 100,
            width=background.width_percent / 100,
            height=background.height_percent / 100,
            horizontal_offset=(background.x_percent + 50) / 100,
            vertical_offset=(background.y_percent + 50) / 100,
        )
        if background and background.enabled
        else None,
    )
    apply_text_highlights(segment, appearance)
    if getattr(appearance, "text_effect_id", ""):
        segment.add_effect(appearance.text_effect_id)
    if getattr(appearance, "glow_id", ""):
        segment.add_glow(appearance.glow_id, appearance.glow_id)
    if getattr(appearance, "bubble_id", ""):
        segment.add_bubble(appearance.bubble_id, appearance.bubble_id)
    if local_win_font is not None:
        orig_export_mat = segment.export_material

        def _export_with_local_font():
            mat = orig_export_mat()
            apply_local_font_to_text_material(mat, local_win_font)
            return mat

        segment.export_material = _export_with_local_font
    return segment


def add_presentation(
    script, plan, configuration, library, assets: Path, stage_file
) -> None:
    presentation = presentation_for(configuration)
    if not presentation:
        return
    add_stickers(script, presentation, plan.audio.duration_us, library)
    if presentation.logo.enabled:
        logo = presentation.logo
        path = stage_file(Path(logo.path), logo.sha256, assets / "logo")
        start, duration = clipped_range(
            logo.start_seconds, logo.duration_seconds, plan.audio.duration_us
        )
        script.add_track(library.TrackType.video, "Logo", absolute_index=1, mute=True)
        segment = library.VideoSegment(
            library.VideoMaterial(str(path)),
            library.Timerange(start, duration),
            volume=0,
            clip_settings=library.ClipSettings(
                alpha=logo.opacity_percent / 100,
                scale_x=logo.scale_percent / 100,
                scale_y=logo.scale_percent / 100,
                transform_x=logo.x_percent / 50,
                transform_y=logo.y_percent / 50,
            ),
        )
        script.add_segment(segment, "Logo")
    if presentation.title.enabled:
        title = presentation.title
        start, duration = clipped_range(
            title.start_seconds, title.duration_seconds, plan.audio.duration_us
        )
        script.add_track(library.TrackType.text, "Title", absolute_index=2)
        script.add_segment(
            text_segment(
                library,
                title_case_products(title.text, plan.caption_products)
                if presentation.product_title_case is not False
                else title.text,
                start,
                duration,
                title.appearance,
            ),
            "Title",
        )
    if presentation.captions.enabled:
        script.add_track(library.TrackType.text, "Captions", absolute_index=3)
        for row in caption_rows(
            plan.audio,
            presentation.captions,
            plan.caption_script,
            timing_source=plan.caption_timing_source,
            products=plan.caption_products,
            title_case=presentation.product_title_case is not False,
        ):
            script.add_segment(
                text_segment(
                    library,
                    row["text"],
                    row["start_us"],
                    row["duration_us"],
                    presentation.captions.appearance,
                    auto_wrapping=False,
                ),
                "Captions",
            )


def clean_placeholder_font_paths(content: dict) -> None:
    for material in content.get("materials", {}).get("texts", []):
        if material.get("font_path") == "D:":
            material["font_path"] = ""
        body = json.loads(material.get("content", "{}"))
        for style in body.get("styles", []):
            if style.get("font", {}).get("path") == "D:":
                style["font"]["path"] = ""
        material["content"] = json.dumps(body, ensure_ascii=False)


def _near(actual, expected) -> bool:
    return isinstance(actual, (int, float)) and math.isclose(
        actual, expected, abs_tol=1e-6
    )


def _timerange_matches(segment: dict, start: int, duration: int) -> bool:
    timerange = segment.get("target_timerange", {})
    return (
        abs(timerange.get("start", -1_000_000) - start) <= 33334
        and abs(timerange.get("duration", -1_000_000) - duration) <= 33334
    )


def inspect_text_styles(text, styles, appearance) -> list[str]:
    ranges = style_ranges(text, appearance.highlight)
    if not isinstance(styles, list) or len(styles) != len(ranges):
        return ["Số vùng kiểu chữ/nhấn từ sai cấu hình"]
    issues = []
    for style, (start, end, highlighted) in zip(styles, ranges):
        if not isinstance(style, dict) or style.get("range") != [start, end]:
            issues.append("Vùng kiểu chữ/nhấn từ bị thiếu, chồng hoặc lệch ký tự")
            continue
        expected_color = appearance.highlight.color if highlighted else appearance.color
        expected_bold = appearance.highlight.bold if highlighted else appearance.bold
        color = (
            style.get("fill", {}).get("content", {}).get("solid", {}).get("color", [])
        )
        if len(color) != 3 or any(
            not _near(a, b) for a, b in zip(color, rgb(expected_color))
        ):
            issues.append("Màu vùng chữ/nhấn từ sai cấu hình")
        if bool(style.get("bold")) != expected_bold:
            issues.append("Độ đậm vùng chữ/nhấn từ sai cấu hình")
        if (
            not _near(style.get("size"), appearance.size)
            or style.get("font", {}).get("id", "") != appearance.font_resource_id
        ):
            issues.append("Font/cỡ chữ của vùng nhấn không được giữ nguyên")
        strokes = style.get("strokes", [])
        if appearance.border_width:
            stroke_color = (
                strokes[0].get("content", {}).get("solid", {}).get("color", [])
                if len(strokes) == 1
                else []
            )
            if (
                len(stroke_color) != 3
                or any(
                    not _near(a, b)
                    for a, b in zip(stroke_color, rgb(appearance.border_color))
                )
                or not _near(
                    strokes[0].get("width") if strokes else None,
                    appearance.border_width / 500,
                )
            ):
                issues.append("Viền chữ của vùng nhấn sai cấu hình")
        elif strokes:
            issues.append("Có viền chữ khi chưa bật")
    return list(dict.fromkeys(issues))


def inspect_presentation(
    plan, configuration, content: dict, *, caption_policy=CAPTION_POLICY
) -> list[str]:
    presentation = presentation_for(configuration)
    tracks = content.get("tracks", [])
    materials = content.get("materials", {})
    issues = inspect_stickers(presentation, plan.audio.duration_us, content)
    text_materials = {item["id"]: item for item in materials.get("texts", [])}
    video_materials = {item["id"]: item for item in materials.get("videos", [])}
    expected = {}
    if presentation and presentation.title.enabled:
        start, duration = clipped_range(
            presentation.title.start_seconds,
            presentation.title.duration_seconds,
            plan.audio.duration_us,
        )
        expected["Title"] = (
            [
                {
                    "text": title_case_products(
                        presentation.title.text, plan.caption_products
                    )
                    if caption_policy in DISPLAY_POLICIES
                    and presentation.product_title_case is not False
                    else presentation.title.text,
                    "start_us": start,
                    "duration_us": duration,
                }
            ],
            presentation.title.appearance,
        )
    if presentation and presentation.captions.enabled:
        try:
            rows = (
                caption_rows(
                    plan.audio,
                    presentation.captions,
                    plan.caption_script,
                    timing_source=plan.caption_timing_source,
                    policy=caption_policy,
                    products=plan.caption_products,
                    title_case=presentation.product_title_case is not False,
                )
                if caption_policy in CAPTION_POLICIES
                else legacy_caption_rows(
                    plan.audio, presentation.captions, plan.caption_script
                )
            )
        except ValueError as error:
            rows = []
            issues.append(f"Phụ đề bản cũ: {error}")
        expected["Captions"] = (
            rows,
            presentation.captions.appearance,
        )
    for name in ("Title", "Captions"):
        matching = [
            track
            for track in tracks
            if track.get("name") == name and track.get("type") == "text"
        ]
        if name not in expected:
            if matching:
                issues.append(f"Có track {name} khi chưa bật")
            continue
        rows, appearance = expected[name]
        segments = matching[0].get("segments", []) if len(matching) == 1 else []
        if len(segments) != len(rows):
            issues.append(f"Track {name} thiếu/thừa đoạn chữ")
        for segment, row in zip(segments, rows):
            try:
                expected_animations = expected_text_animations(
                    appearance.animations, row["duration_us"]
                )
                issues.extend(
                    f"{name}: {issue}"
                    for issue in inspect_animation_records(
                        segment, materials, expected_animations
                    )
                )
            except ValueError as error:
                issues.append(f"{name}: {error}")
            material = text_materials.get(segment.get("material_id"), {})
            try:
                body = json.loads(material.get("content", "{}"))
            except (TypeError, ValueError):
                body = {}
            styles = body.get("styles", [])
            issues.extend(
                f"{name}: {issue}"
                for issue in inspect_text_styles(row["text"], styles, appearance)
            )
            if body.get("text") != row["text"] or not _timerange_matches(
                segment, row["start_us"], row["duration_us"]
            ):
                issues.append(f"Nội dung hoặc mốc chữ {name} lệch cấu hình")
            if name == "Captions" and caption_policy == CAPTION_POLICY:
                lines = body.get("text", "").splitlines()
                limit = min(presentation.captions.first_line_words or 4, 4)
                if len(lines) > 2 or any(len(line.split()) > limit for line in lines):
                    issues.append("Phụ đề vượt giới hạn 2 hàng hoặc số từ mỗi hàng")
                if material.get("force_apply_line_max_width") is not False:
                    issues.append("Phụ đề còn tự xuống dòng ngoài bố cục đã chốt")
            expected_win_font = (
                resolve_local_windows_font(appearance.font_resource_id)
                if is_local_windows_font_id(appearance.font_resource_id)
                else None
            )
            font_matches = (
                (material.get("font_path", "") == expected_win_font.posix_path)
                if expected_win_font is not None
                else (material.get("font_resource_id", "") == appearance.font_resource_id)
            )
            if not font_matches or not _near(
                material.get("font_size"), appearance.size
            ):
                issues.append(f"Font/cỡ chữ {name} sai cấu hình")
            if bool(material.get("has_shadow")) != appearance.shadow:
                issues.append(f"Bóng chữ {name} sai cấu hình")
            if appearance.shadow and appearance.shadow_settings:
                shadow = appearance.shadow_settings
                expected_shadow = {
                    "shadow_alpha": shadow.opacity_percent / 100,
                    "shadow_angle": shadow.angle,
                    "shadow_distance": shadow.distance,
                    "shadow_smoothing": shadow.blur / 100 * 3,
                }
                if (
                    any(
                        not _near(material.get(key), value)
                        for key, value in expected_shadow.items()
                    )
                    or str(material.get("shadow_color", "")).lower()
                    != (shadow.color or "#000000").lower()
                ):
                    issues.append(f"Thông số bóng chữ {name} lệch cấu hình")
                for style in styles:
                    shadows = style.get("shadows", [])
                    shadow_color = (
                        shadows[0].get("content", {}).get("solid", {}).get("color", [])
                        if len(shadows) == 1
                        else []
                    )
                    if (
                        len(shadows) != 1
                        or any(
                            not _near(shadows[0].get(key), value)
                            for key, value in {
                                "alpha": shadow.opacity_percent / 100,
                                "diffuse": shadow.blur / 600,
                                "distance": shadow.distance,
                                "angle": shadow.angle,
                            }.items()
                        )
                        or len(shadow_color) != 3
                        or any(
                            not _near(actual, expected)
                            for actual, expected in zip(
                                shadow_color, rgb(shadow.color or "#000000")
                            )
                        )
                    ):
                        issues.append(f"Lớp bóng rich-text {name} lệch cấu hình")
            background = appearance.background
            if background and background.enabled:
                expected_background = {
                    "background_alpha": background.opacity_percent / 100,
                    "background_round_radius": background.corner_percent / 100,
                    "background_width": background.width_percent / 100,
                    "background_height": background.height_percent / 100,
                    "background_horizontal_offset": background.x_percent / 50,
                    "background_vertical_offset": background.y_percent / 50,
                }
                if (
                    material.get("background_style") != background.style
                    or str(material.get("background_color", "")).lower()
                    != background.color.lower()
                    or any(
                        not _near(material.get(key), value)
                        for key, value in expected_background.items()
                    )
                ):
                    issues.append(f"Nền chữ {name} lệch cấu hình")
            elif material.get("background_style", 0) != 0:
                issues.append(f"Có nền chữ {name} khi chưa bật")
            clip = segment.get("clip", {})
            if (
                not _near(clip.get("transform", {}).get("x"), appearance.x_percent / 50)
                or not _near(
                    clip.get("transform", {}).get("y"), appearance.y_percent / 50
                )
                or not _near(
                    material.get("global_alpha"), appearance.opacity_percent / 100
                )
            ):
                issues.append(f"Vị trí/độ mờ chữ {name} sai cấu hình")
    unknown_text = [
        track
        for track in tracks
        if track.get("type") == "text"
        and track.get("segments")
        and track.get("name") not in expected
    ]
    if unknown_text:
        issues.append("Có chữ/phụ đề ngoài phạm vi đã bật")
    logos = [
        track
        for track in tracks
        if track.get("name") == "Logo" and track.get("type") == "video"
    ]
    if presentation and presentation.logo.enabled:
        logo = presentation.logo
        segments = logos[0].get("segments", []) if len(logos) == 1 else []
        if any(not int(track.get("attribute") or 0) & 1 for track in logos):
            issues.append("Track logo chưa tắt tiếng")
        if len(segments) != 1:
            issues.append("Logo thiếu hoặc thừa track/đoạn")
        else:
            segment = segments[0]
            material = video_materials.get(segment.get("material_id"), {})
            path = Path(material.get("path", ""))
            if not path.is_file() or file_hash(path) != logo.sha256:
                issues.append("Ảnh logo đã đổi hoặc mất liên kết")
            start, duration = clipped_range(
                logo.start_seconds, logo.duration_seconds, plan.audio.duration_us
            )
            if not _timerange_matches(segment, start, duration):
                issues.append("Thời gian logo sai cấu hình")
            clip = segment.get("clip", {})
            expected_clip = [
                (clip.get("alpha"), logo.opacity_percent / 100),
                (clip.get("scale", {}).get("x"), logo.scale_percent / 100),
                (clip.get("scale", {}).get("y"), logo.scale_percent / 100),
                (clip.get("transform", {}).get("x"), logo.x_percent / 50),
                (clip.get("transform", {}).get("y"), logo.y_percent / 50),
            ]
            if (
                any(not _near(actual, value) for actual, value in expected_clip)
                or segment.get("volume") != 0
            ):
                issues.append("Vị trí/kích thước/độ mờ hoặc âm thanh logo sai cấu hình")
            speed_ids = {
                item["id"]
                for item in materials.get("speeds", [])
                if _near(item.get("speed"), 1)
            }
            if set(segment.get("extra_material_refs", [])) - speed_ids:
                issues.append("Logo bị gắn thêm màu/hiệu ứng ngoài cấu hình")
    elif logos:
        issues.append("Có logo khi chưa bật")
    return list(dict.fromkeys(issues))
