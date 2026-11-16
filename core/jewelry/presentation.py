from __future__ import annotations

import json
import math
from pathlib import Path

from PIL import Image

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


def font_options(library) -> dict:
    return {str(item.value.resource_id): item for item in library.FontType}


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
        if (
            settings.enabled
            and settings.appearance.font_resource_id
            and settings.appearance.font_resource_id not in fonts
        ):
            raise ValueError("Font đã chọn chưa có metadata trong repo")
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
            if material.get(
                "font_resource_id", ""
            ) != appearance.font_resource_id or not _near(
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
