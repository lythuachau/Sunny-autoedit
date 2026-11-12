"""
core/capcut_client.py
Wrapper gọi HTTP API của capcut-mate (https://github.com/Hommy-master/capcut-mate).

Đã đối chiếu với source + chạy backend thật (2026): 
  - Base URL: http://127.0.0.1:30000, prefix "/openapi/capcut-mate/v1".
  - Danh tính draft là "draft_url" (chuỗi URL), KHÔNG phải draft_id.
  - Response bọc {code, message, ...data}; thành công khi code == 0, data ở top-level.
  - Mọi mốc thời gian tính bằng MICRO-GIÂY.
  - image_infos/audio_infos/effect_infos/keyframes là CHUỖI JSON (không phải list).
  - Media chỉ nhận URL http/https -> ảnh/audio phải qua file-server nội bộ.

Luồng: create_draft -> add_audios -> add_images -> add_effects
        -> add_keyframes -> cài draft vào CapCut desktop để xuất video.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import requests

from config.settings import Settings

LogFn = Callable[[str], None]

# Hệ số đổi giây -> micro-giây (đơn vị thời gian của capcut-mate)
US = 1_000_000


def sec_to_us(seconds: float) -> int:
    """Đổi giây (float) sang micro-giây (int) cho payload capcut-mate."""
    return int(round(seconds * US))


class CapCutAPIError(RuntimeError):
    """Lỗi khi giao tiếp với capcut-mate backend."""


@dataclass
class DraftInfo:
    """Thông tin draft trả về từ capcut-mate."""

    draft_url: str  # danh tính chính, dùng cho mọi call sau
    draft_id: str = ""  # trích từ query param của draft_url (để hiển thị)
    tip_url: str = ""
    raw: Optional[dict] = None


@dataclass
class AddImagesResult:
    """Kết quả add_images: cần segment_ids để gắn keyframe về sau."""

    track_id: str = ""
    image_ids: list[str] = field(default_factory=list)
    segment_ids: list[str] = field(default_factory=list)
    segment_infos: list[dict] = field(default_factory=list)
    raw: Optional[dict] = None


class CapCutClient:
    """Client REST bao quanh capcut-mate (đã khớp schema thật)."""

    def __init__(self, settings: Settings, log: Optional[LogFn] = None):
        self.settings = settings
        self.log = log or (lambda msg: None)
        self.base = settings.capcut_api_url  # đã gồm prefix
        self.timeout = settings.capcut_api_timeout
        self._session = requests.Session()

    # ------------------------------------------------------------------
    # Hạ tầng HTTP
    # ------------------------------------------------------------------
    def _url(self, endpoint: str) -> str:
        return f"{self.base}/{endpoint.lstrip('/')}"

    def _post(self, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        """POST 1 endpoint, kiểm tra code==0, trả nguyên dict (data ở top-level)."""
        url = self._url(endpoint)
        self.log(f"[API] POST {url}")
        try:
            resp = self._session.post(url, json=payload, timeout=self.timeout)
        except requests.RequestException as exc:
            raise CapCutAPIError(
                f"Không kết nối được capcut-mate tại {url}: {exc}. "
                f"Hãy chắc chắn backend đang chạy (python main.py trong thư mục capcut-mate)."
            ) from exc

        if resp.status_code >= 400:
            raise CapCutAPIError(
                f"capcut-mate trả HTTP {resp.status_code} tại {url}: {resp.text[:500]}"
            )

        try:
            data = resp.json()
        except ValueError as exc:
            raise CapCutAPIError(f"Phản hồi không phải JSON từ {url}: {resp.text[:300]}") from exc

        # capcut-mate luôn trả code==0 khi thành công, khác 0 là lỗi nghiệp vụ
        code = data.get("code")
        if code != 0:
            msg = data.get("message", "")
            raise CapCutAPIError(f"capcut-mate lỗi (code={code}) tại {endpoint}: {msg}")
        return data

    def _get(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        url = self._url(endpoint)
        try:
            resp = self._session.get(url, params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            raise CapCutAPIError(f"Không kết nối được capcut-mate tại {url}: {exc}") from exc
        try:
            data = resp.json()
        except ValueError as exc:
            raise CapCutAPIError(f"Phản hồi không phải JSON từ {url}: {resp.text[:300]}") from exc
        return data

    @staticmethod
    def _extract_draft_id(draft_url: str) -> str:
        """Lấy draft_id từ query param của draft_url (chỉ để hiển thị)."""
        if "draft_id=" in draft_url:
            return draft_url.split("draft_id=", 1)[1].split("&", 1)[0]
        return ""

    # ------------------------------------------------------------------
    # Các bước tạo video
    # ------------------------------------------------------------------
    def create_draft(self) -> DraftInfo:
        """Tạo draft rỗng với resolution cấu hình sẵn."""
        payload = {"width": self.settings.width, "height": self.settings.height}
        data = self._post("create_draft", payload)
        draft_url = str(data.get("draft_url") or "")
        if not draft_url:
            raise CapCutAPIError(f"Không lấy được draft_url từ phản hồi: {data}")
        draft_id = self._extract_draft_id(draft_url)
        self.log(f"[API] Tạo draft thành công: draft_id={draft_id}")
        return DraftInfo(
            draft_url=draft_url,
            draft_id=draft_id,
            tip_url=str(data.get("tip_url") or ""),
            raw=data,
        )

    def add_audio(
        self, draft_url: str, audio_url: str, duration: float, start: float = 0.0
    ) -> dict:
        """
        Thêm 1 track audio gốc vào draft.
        audio_url PHẢI là URL http/https (đã qua file-server).
        duration/start tính bằng giây -> tự đổi sang micro-giây.
        """
        dur_us = sec_to_us(duration)
        start_us = sec_to_us(start)
        audio_infos = [
            {
                "audio_url": audio_url,
                "duration": dur_us,
                "start": start_us,
                "end": start_us + dur_us,
            }
        ]
        payload = {"draft_url": draft_url, "audio_infos": json.dumps(audio_infos, ensure_ascii=False)}
        self.log(f"[API] add_audios: {audio_url} ({duration:.2f}s)")
        return self._post("add_audios", payload)

    def add_images(self, draft_url: str, image_infos: list[dict]) -> AddImagesResult:
        """
        Thêm ảnh theo timeline. image_infos là list dict đã chuẩn hóa (đơn vị micro-giây,
        đã đổi path->url) do pipeline dựng sẵn. Trả về segment_ids để gắn keyframe.
        """
        payload = {
            "draft_url": draft_url,
            "image_infos": json.dumps(image_infos, ensure_ascii=False),
            "alpha": 1.0,
            "scale_x": 1.0,
            "scale_y": 1.0,
            "transform_x": 0,
            "transform_y": 0,
        }
        self.log(f"[API] add_images: {len(image_infos)} ảnh")
        data = self._post("add_images", payload)
        return AddImagesResult(
            track_id=str(data.get("track_id") or ""),
            image_ids=list(data.get("image_ids") or []),
            segment_ids=list(data.get("segment_ids") or []),
            segment_infos=list(data.get("segment_infos") or []),
            raw=data,
        )

    def add_effects(self, draft_url: str, effect_infos: list[dict]) -> dict:
        """
        Thêm scene effect. effect_infos: [{effect_title, start, end}] (đơn vị micro-giây).
        effect_title phải khớp tên trong thư viện CapCut (tiếng Trung).
        """
        payload = {
            "draft_url": draft_url,
            "effect_infos": json.dumps(effect_infos, ensure_ascii=False),
        }
        self.log(f"[API] add_effects: {len(effect_infos)} hiệu ứng")
        return self._post("add_effects", payload)

    def add_captions(
        self,
        draft_url: str,
        captions: list[dict],
        text_color: str,
        keyword_color: str,
        border_color: Optional[str] = None,
        alignment: int = 1,
        font_size: int = 12,
        transform_y: float = -0.72,
        text_effect: Optional[str] = None,
    ) -> dict:
        """
        Them phu de dong theo timeline STT.

        captions: list dict CaptionItem da chuan hoa (start/end micro-giay, text,
        keyword highlight, in_animation/out_animation/text_effect...). Cac tham so
        style o top-level ap cho toan bo track chu; rieng highlight tu khoa dung
        keyword_color.
        """
        payload = {
            "draft_url": draft_url,
            "captions": json.dumps(captions, ensure_ascii=False),
            "text_color": text_color,
            "border_color": border_color,
            "alignment": alignment,
            "font_size": font_size,
            "transform_y": transform_y,
            "style_text": True,
        }
        if text_effect:
            payload["text_effect"] = text_effect  # hoa tu ap cho toan track
        self.log(f"[API] add_captions: {len(captions)} cum phu de")
        return self._post("add_captions", payload)

    def add_keyframes(self, draft_url: str, keyframes: list[dict]) -> dict:
        """
        Thêm keyframe. keyframes: [{segment_id, property, offset(0..1), value}].
        property: KFTypeScaleX/Y, KFTypePositionX/Y, KFTypeRotation, KFTypeAlpha.
        """
        payload = {
            "draft_url": draft_url,
            "keyframes": json.dumps(keyframes, ensure_ascii=False),
        }
        self.log(f"[API] add_keyframes: {len(keyframes)} keyframe")
        return self._post("add_keyframes", payload)
