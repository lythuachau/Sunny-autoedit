"""
config/settings.py
Cấu hình trung tâm cho AutoCapSync Pro.
Tất cả tham số có thể override qua biến môi trường (.env) để dễ deploy Docker.

LƯU Ý QUAN TRỌNG (đã kiểm chứng bằng cách chạy capcut-mate thật):
  - capcut-mate chạy localhost cổng 30000, prefix "/openapi/capcut-mate/v1".
  - Mọi media (ảnh/audio) PHẢI là URL http/https; backend không đọc path local
    -> AutoCapSync Pro tự bật 1 HTTP file-server nội bộ để phục vụ file.
  - Tên effect/animation/transition chuẩn 100% CapCut Quốc tế (app_id=359289).
  - Mọi mốc thời gian gửi lên backend tính bằng micro-giây (1s = 1_000_000).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from config.effects_data import (
    FREE_ANIMATIONS_IN,
    FREE_ANIMATIONS_OUT,
    FREE_SCENE_EFFECTS,
    FREE_TRANSITIONS,
)

# Thư mục gốc của project
BASE_DIR = Path(__file__).resolve().parent.parent

# Nạp biến môi trường từ file .env nếu có (không bắt buộc cài python-dotenv)
try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except Exception:
    pass


def _get_bool(key: str, default: bool) -> bool:
    val = os.getenv(key)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "y", "on"}


def _get_int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key, str(default)))
    except (TypeError, ValueError):
        return default


def _get_float(key: str, default: float) -> float:
    try:
        return float(os.getenv(key, str(default)))
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# Danh sách effects / animations / transitions mặc định.
# Tên đã lấy trực tiếp từ backend capcut-mate (get_effects/IntroType/...),
# chỉ chọn các hiệu ứng KHÔNG phải VIP để tránh lỗi khi render bản free.
# ---------------------------------------------------------------------------
# Danh sách effect / animation / transition MẶC ĐỊNH.
# Lấy toàn bộ effect FREE (không VIP) từ metadata capcut-mate (config/effects_data.py)
# để có nhiều lựa chọn; danh sách này cũng là pool để random khi không tick effect nào.
# ---------------------------------------------------------------------------
DEFAULT_VIDEO_EFFECTS: list[str] = list(FREE_SCENE_EFFECTS)
DEFAULT_ANIMATIONS_IN: list[str] = list(FREE_ANIMATIONS_IN)
DEFAULT_ANIMATIONS_OUT: list[str] = list(FREE_ANIMATIONS_OUT)
DEFAULT_TRANSITIONS: list[str] = list(FREE_TRANSITIONS)

# Các đuôi file ảnh được chấp nhận trong thư viện
IMAGE_EXTENSIONS: set[str] = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

# Các đuôi file audio được chấp nhận
AUDIO_EXTENSIONS: set[str] = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}


# ---------------------------------------------------------------------------
# Blacklist Pro: effect/transition bị CapCut tính là PRO dù metadata ghi free.
# Đọc từ config/pro_blacklist.json (có thể chỉnh tay) để loại khỏi danh sách chọn.
# ---------------------------------------------------------------------------
PRO_BLACKLIST_PATH = BASE_DIR / "config" / "pro_blacklist.json"


def _load_pro_blacklist() -> dict[str, set[str]]:
    """Đọc blacklist Pro; trả về dict rỗng an toàn nếu thiếu/hỏng."""
    empty = {"scene_effects": set(), "transitions": set(), "animations_in": set(), "animations_out": set()}
    try:
        # utf-8-sig để chịu được cả file có BOM
        raw = json.loads(PRO_BLACKLIST_PATH.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return empty
    return {
        key: {str(x).strip() for x in raw.get(key, []) if str(x).strip()}
        for key in empty
    }


PRO_BLACKLIST = _load_pro_blacklist()


def _strip_blacklist(names: list[str], blocked: set[str]) -> list[str]:
    """Loại các tên nằm trong blacklist (giữ nguyên thứ tự)."""
    if not blocked:
        return names
    return [n for n in names if n not in blocked]


@dataclass
class Settings:
    """Gom toàn bộ cấu hình runtime vào một object duy nhất."""

    # --- CapCut-mate backend (đã xác nhận bằng cách chạy thật) ---
    capcut_api_base: str = field(
        default_factory=lambda: os.getenv("CAPCUT_API_BASE", "http://127.0.0.1:30000")
    )
    capcut_api_prefix: str = field(
        default_factory=lambda: os.getenv(
            "CAPCUT_API_PREFIX", "/openapi/capcut-mate/v1"
        )
    )
    capcut_api_timeout: int = field(default_factory=lambda: _get_int("CAPCUT_API_TIMEOUT", 120))
    # apiKey (UUID) chỉ cần cho gen_video khi backend bật ENABLE_APIKEY (mặc định bật)
    capcut_api_key: str = field(default_factory=lambda: os.getenv("CAPCUT_API_KEY", ""))

    # --- Cài draft vào CapCut để mở/xuất MIỄN PHÍ (không cần gen_video cloud) ---
    # Thư mục output/draft của capcut-mate (nơi backend lưu draft tự chứa)
    capcut_mate_draft_dir: str = field(
        default_factory=lambda: os.getenv(
            "CAPCUT_MATE_DRAFT_DIR", str(BASE_DIR / "capcut-mate" / "output" / "draft")
        )
    )
    # Thư mục Projects của CapCut; để trống = tự dò
    capcut_projects_dir: str = field(
        default_factory=lambda: os.getenv("CAPCUT_PROJECTS_DIR", "")
    )

    # --- HTTP file-server nội bộ (phục vụ ảnh/audio cho backend tải về) ---
    fileserver_host: str = field(default_factory=lambda: os.getenv("FILESERVER_HOST", "127.0.0.1"))
    # 0 = để OS tự cấp cổng trống
    fileserver_port: int = field(default_factory=lambda: _get_int("FILESERVER_PORT", 0))

    # --- Thư mục ---
    images_dir: str = field(
        default_factory=lambda: os.getenv("IMAGES_DIR", str(BASE_DIR / "Sample file"))
    )
    output_dir: str = field(
        default_factory=lambda: os.getenv("OUTPUT_DIR", str(BASE_DIR / "output"))
    )
    user_settings_path: str = field(
        default_factory=lambda: os.getenv("USER_SETTINGS_PATH", str(BASE_DIR / "config" / "user_settings.json"))
    )

    # --- Timeline / video ---
    clip_duration: float = field(
        default_factory=lambda: _get_float(
            "CLIP_DURATION", _get_float("MIN_CLIP_DURATION", 2.0)
        )
    )
    enable_transitions: bool = field(default_factory=lambda: _get_bool("ENABLE_TRANSITIONS", True))
    enable_keyframes: bool = field(default_factory=lambda: _get_bool("ENABLE_KEYFRAMES", True))
    # --- Hiệu ứng zoom (Ken Burns): zoom-in nhẹ đầu ảnh, zoom-out nhẹ trước khi chuyển cảnh ---
    zoom_base_scale: float = field(default_factory=lambda: _get_float("ZOOM_BASE_SCALE", 1.0))
    zoom_in_scale: float = field(default_factory=lambda: _get_float("ZOOM_IN_SCALE", 1.12))
    zoom_out_scale: float = field(default_factory=lambda: _get_float("ZOOM_OUT_SCALE", 1.03))
    # Mốc thời gian (tỉ lệ 0..1 trong clip): đạt đỉnh zoom-in và bắt đầu zoom-out
    zoom_in_ratio: float = field(default_factory=lambda: _get_float("ZOOM_IN_RATIO", 0.3))
    zoom_out_ratio: float = field(default_factory=lambda: _get_float("ZOOM_OUT_RATIO", 0.7))
    # Thời lượng hoạt ảnh vào/ra & chuyển cảnh (micro-giây)
    animation_duration_us: int = field(
        default_factory=lambda: _get_int("ANIMATION_DURATION_US", 500000)
    )
    transition_duration_us: int = field(
        default_factory=lambda: _get_int("TRANSITION_DURATION_US", 500000)
    )

    # --- Resolution (mặc định 9:16 dọc cho short-form) ---
    width: int = field(default_factory=lambda: _get_int("VIDEO_WIDTH", 1080))
    height: int = field(default_factory=lambda: _get_int("VIDEO_HEIGHT", 1920))
    fps: int = field(default_factory=lambda: _get_int("VIDEO_FPS", 30))

    # --- Danh sách effect (copy từ default để có thể chỉnh theo instance) ---
    video_effects: list[str] = field(default_factory=lambda: list(DEFAULT_VIDEO_EFFECTS))
    animations_in: list[str] = field(default_factory=lambda: list(DEFAULT_ANIMATIONS_IN))
    animations_out: list[str] = field(default_factory=lambda: list(DEFAULT_ANIMATIONS_OUT))
    transitions: list[str] = field(default_factory=lambda: list(DEFAULT_TRANSITIONS))

    def __post_init__(self) -> None:
        """Loại effect/transition nằm trong blacklist Pro ngay khi khởi tạo."""
        self.video_effects = _strip_blacklist(self.video_effects, PRO_BLACKLIST["scene_effects"])
        self.animations_in = _strip_blacklist(self.animations_in, PRO_BLACKLIST["animations_in"])
        self.animations_out = _strip_blacklist(self.animations_out, PRO_BLACKLIST["animations_out"])
        self.transitions = _strip_blacklist(self.transitions, PRO_BLACKLIST["transitions"])

    @property
    def capcut_api_url(self) -> str:
        """URL đầy đủ tới nhóm endpoint capcut-mate."""
        return self.capcut_api_base.rstrip("/") + "/" + self.capcut_api_prefix.strip("/")

    def _read_user_settings(self) -> dict:
        """Đọc toàn bộ file user_settings.json (rỗng nếu chưa có/hỏng)."""
        path = Path(self.user_settings_path)
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write_user_settings(self, data: dict) -> None:
        path = Path(self.user_settings_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _clean_list(value) -> list[str]:
        if not isinstance(value, list):
            return []
        return [str(x) for x in value if str(x).strip()]

    def load_selected_effects(self) -> list[str]:
        """Đọc danh sách SCENE EFFECT (hiệu ứng) đã tick ở lần mở trước (chỉ giữ mục hợp lệ trong CapCut)."""
        allowed = set(self.video_effects)
        return [x for x in self._clean_list(self._read_user_settings().get("selected_effects", [])) if x in allowed]

    def load_selected_transitions(self) -> list[str]:
        """Đọc danh sách TRANSITION (chuyển cảnh) đã tick ở lần mở trước (chỉ giữ mục hợp lệ trong CapCut)."""
        allowed = set(self.transitions)
        return [x for x in self._clean_list(self._read_user_settings().get("selected_transitions", [])) if x in allowed]

    def save_selected_effects(
        self,
        selected_effects: list[str],
        selected_transitions: list[str] | None = None,
    ) -> None:
        """
        Lưu lựa chọn cho lần sau. Ghi kèm transition nếu được truyền vào,
        vẫn giữ khóa cũ để không mất dữ liệu.
        """
        data = self._read_user_settings()
        data["selected_effects"] = selected_effects
        if selected_transitions is not None:
            data["selected_transitions"] = selected_transitions
        self._write_user_settings(data)

    def save_selected_transitions(self, selected_transitions: list[str]) -> None:
        """Lưu riêng danh sách transition đã tick."""
        data = self._read_user_settings()
        data["selected_transitions"] = selected_transitions
        self._write_user_settings(data)


    def load_ui_options(self) -> dict:
        """Doc cau hinh UI da luu: path, option generate, trang thai checkbox."""
        data = self._read_user_settings().get("ui_options", {})
        return data if isinstance(data, dict) else {}

    def save_ui_options(self, options: dict) -> None:
        """Luu cau hinh UI de lan mo sau tu khoi phuc."""
        data = self._read_user_settings()
        old = data.get("ui_options", {})
        if not isinstance(old, dict):
            old = {}
        old.update(options)
        if "clip_duration" in options:
            old.pop("min_clip_duration", None)
        old.pop("random_effect_count", None)
        old.pop("existing_effect_count", None)
        old.pop("install_to_capcut", None)
        if (
            "capcut_projects_dir_override" in options
            and not str(options["capcut_projects_dir_override"]).strip()
        ):
            old.pop("capcut_projects_dir_override", None)
        data["ui_options"] = old
        self._write_user_settings(data)

    def ensure_dirs(self) -> None:
        """Tạo các thư mục cần thiết nếu chưa tồn tại."""
        Path(self.output_dir).mkdir(parents=True, exist_ok=True)
        Path(self.images_dir).mkdir(parents=True, exist_ok=True)


# Instance dùng chung toàn app
settings = Settings()
