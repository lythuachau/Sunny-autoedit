from __future__ import annotations

import importlib

from .settings import BASIC_ALIASES, ParameterTarget

HSL_CHANNELS = {
    "red": "Đỏ",
    "orange": "Cam",
    "yellow": "Vàng",
    "green": "Xanh lá",
    "cyan": "Xanh ngọc",
    "blue": "Xanh dương",
    "purple": "Tím",
    "magenta": "Hồng tím",
}


def color_parameters() -> list[ParameterTarget]:
    from .draft import mate_library

    library = mate_library()
    colors = importlib.import_module(f"{library.__name__}.color_adjustment")
    result = [
        ParameterTarget(
            key=f"basic.{BASIC_ALIASES.get(key, key)}",
            label=spec.vi_name,
            value=spec.ui_default,
            panel=f"Điều chỉnh → Cơ bản → {spec.panel_section}",
            minimum=spec.ui_min,
            maximum=spec.ui_max,
            control_reference="capcut-mate/color_adjustment.BASIC_COLOR_SPECS; draft readback, chưa xác minh UI native",
        )
        for key, spec in colors.BASIC_COLOR_SPECS.items()
    ]
    for channel, name in HSL_CHANNELS.items():
        for field, title in [
            ("hue", "Tông màu"),
            ("saturation", "Độ bão hòa"),
            ("lightness", "Độ sáng"),
        ]:
            result.append(
                ParameterTarget(
                    key=f"hsl.{channel}.{field}",
                    label=f"HSL {name.lower()} · {title}",
                    value=0.0,
                    panel="Điều chỉnh → HSL",
                    channel=channel,
                    minimum=-100,
                    maximum=100,
                    control_reference="capcut-mate/color_adjustment.HSL; draft readback, chưa xác minh UI native",
                )
            )
    return result
