"""CapCut International (app_id=359289, v9.7.1.4203) Video Mask Metadata."""

from .effect_meta import EffectEnum, MaskMeta


class MaskType(EffectEnum):
    """CapCut International native video mask shapes (effect_type=28 in rp.db)."""

    Horizontal = MaskMeta("Ngang", "line", "6791652175668843016", "6791652175668843016", "08c84b629af37ecf3a7de22bd9aac129", 0.0)
    Mirror = MaskMeta("Phản chiếu", "mirror", "6791699060140020232", "6791699060140020232", "6dc73348a61a2c153a3f09c471f3f121", 0.5)
    Circle = MaskMeta("Hình tròn", "circle", "6791700663249146381", "6791700663249146381", "b2c540015f100d7fab5bba18f5e3ff4a", 1.0)
    Rectangle = MaskMeta("Hình chữ nhật", "rectangle", "6791700809454195207", "6791700809454195207", "3da336f30b2d8b5cfe55540d50a7610a", 1.0)
    Heart = MaskMeta("Tim", "geometric_shape", "7444423106988428600", "7444423106988428600", "c1377c1563c7efa836e302bbcea8a176", 1.115)
    Star = MaskMeta("Ngôi sao", "geometric_shape", "7444421740526112055", "7444421740526112055", "5705085b6376c48ee83cd09886784e21", 1.05)

    # Enum aliases (do not add duplicate entries when iterating list(MaskType))
    Ngang = Horizontal
    Phan_chieu = Mirror
    Hinh_tron = Circle
    Hinh_chu_nhat = Rectangle
    Tim = Heart
    Ngoi_sao = Star


MaskType.__aliases__ = {
    "linear": "6791652175668843016",
    "line": "6791652175668843016",
    "split": "6791652175668843016",
    "horizontal": "6791652175668843016",
    "ngang": "6791652175668843016",
    "mirror": "6791699060140020232",
    "phản chiếu": "6791699060140020232",
    "circle": "6791700663249146381",
    "hình tròn": "6791700663249146381",
    "rectangle": "6791700809454195207",
    "hình chữ nhật": "6791700809454195207",
    "heart": "7444423106988428600",
    "tim": "7444423106988428600",
    "star": "7444421740526112055",
    "ngôi sao": "7444421740526112055",
}
