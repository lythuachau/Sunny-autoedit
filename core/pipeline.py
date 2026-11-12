"""
core/pipeline.py
Orchestrator: nối IntelligenceEngine + LocalFileServer + CapCutClient thành 1 quy
trình hoàn chỉnh, chạy trên thread nền và bắn tiến độ/log về UI qua callback.

Luồng (đã khớp API capcut-mate thật):
  đọc thời lượng audio (ffprobe) -> chia timeline -> rải ảnh tuần tự
      -> bật file-server nội bộ (đưa media thành URL http)
      -> create_draft -> add_audios -> add_images (kèm animation/transition)
      -> add_effects (scene effect trên toàn bộ ảnh) -> add_keyframes (Ken Burns zoom)
      -> cài draft vào CapCut desktop
"""
from __future__ import annotations

import os
import random
import threading
import traceback
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Optional

from config.settings import Settings
from core.capcut_client import CapCutClient, DraftInfo, sec_to_us
from core.draft_installer import DraftInstaller
from core.file_server import LocalFileServer
from core.intelligence import (
    ImageLibrary,
    IntelligenceEngine,
    TimelineClip,
    Transcript,
)
from core.keyframe_presets import build_keyframe_tracks, select_keyframe_preset

LogFn = Callable[[str], None]
# progress callback: (giá trị 0.0..1.0, nhãn mô tả)
ProgressFn = Callable[[float, str], None]


@dataclass
class GenerateOptions:
    """Tùy chọn do người dùng chọn trên UI cho 1 lần generate."""

    audio_path: str
    images_dir: str
    clip_duration: float = 2.0
    width: int = 1080
    height: int = 1920
    enable_transitions: bool = True
    enable_keyframes: bool = True
    enable_draft_enhance: bool = True
    # Effect ưu tiên do người dùng tick; rỗng = random từ danh sách mặc định.
    preferred_effects: list[str] = field(default_factory=list)      # scene effect (hiệu ứng)
    preferred_transitions: list[str] = field(default_factory=list)  # transition (chuyển cảnh)
    preferred_keyframes: list[str] = field(default_factory=list)


@dataclass
class GenerateResult:
    """Kết quả trả về sau khi generate xong."""

    draft: DraftInfo
    transcript: Transcript
    clips: list[TimelineClip]
    video_url: str = ""
    installed_path: str = ""


class EffectRandomizer:
    """Sinh effect/animation/transition/keyframe ngẫu nhiên cho timeline."""

    def __init__(self, settings: Settings, options: GenerateOptions):
        self.settings = settings
        self.options = options

    def _effect_pool(self) -> list[str]:
        if self.options.preferred_effects:
            return self.options.preferred_effects
        return self.settings.video_effects

    def build_scene_effects(self, clips: list[TimelineClip]) -> list[dict]:
        """
        Áp một scene effect lên toàn bộ clip hình ảnh.
        Trả về effect_infos: [{effect_title, start, end}] đơn vị micro-giây.
        """
        if not clips:
            return []

        pool = self._effect_pool()
        if not pool:
            return []

        effects: list[dict] = []
        for clip in clips:
            effects.append(
                {
                    "effect_title": random.choice(pool),
                    "start": sec_to_us(clip.start),
                    "end": sec_to_us(clip.end),
                }
            )
        return effects

    def build_keyframes(
        self, segment_ids: list[str], clips: list[TimelineClip]
    ) -> list[dict]:
        """Sinh keyframe hình ảnh từ các preset người dùng chọn."""
        if not self.options.enable_keyframes:
            return []

        s = self.settings
        keyframes: list[dict] = []
        previous_preset = ""
        for seg_id, clip in zip(segment_ids, clips):
            if not seg_id:
                continue
            dur_us = sec_to_us(clip.duration)
            if dur_us <= 0:
                continue
            preset = select_keyframe_preset(
                self.options.preferred_keyframes,
                previous_preset,
            )
            tracks = build_keyframe_tracks(
                preset,
                dur_us,
                base_scale=s.zoom_base_scale,
                zoom_in_scale=s.zoom_in_scale,
                zoom_out_scale=s.zoom_out_scale,
                zoom_in_ratio=s.zoom_in_ratio,
                zoom_out_ratio=s.zoom_out_ratio,
            )
            for prop, points in tracks.items():
                for offset_us, value in points:
                    keyframes.append(
                        {
                            "segment_id": seg_id,
                            "property": prop,
                            "offset": float(offset_us),
                            "value": value,
                        }
                    )
            previous_preset = preset
        return keyframes


class VideoPipeline:
    """Điều phối toàn bộ quy trình, hỗ trợ chạy nền + callback."""

    def __init__(
        self,
        settings: Settings,
        log: Optional[LogFn] = None,
        progress: Optional[ProgressFn] = None,
    ):
        self.settings = settings
        self.log = log or (lambda msg: None)
        self.progress = progress or (lambda value, label: None)

    def _settings_for_run(self, options: GenerateOptions) -> Settings:
        """Tạo bản sao Settings riêng cho từng lần chạy (thread-safe, không làm bẩn global settings)."""
        return replace(
            self.settings,
            images_dir=options.images_dir,
            clip_duration=max(0.1, options.clip_duration),
            width=options.width,
            height=options.height,
            enable_transitions=options.enable_transitions,
            enable_keyframes=options.enable_keyframes,
        )

    def _install_draft(self, draft_id: str, progress_label: str, run_settings: Optional[Settings] = None) -> str:
        self.progress(0.93, progress_label)
        s = run_settings or self.settings
        recovery_path = Path(s.capcut_mate_draft_dir) / draft_id
        try:
            installer = DraftInstaller(
                s.capcut_mate_draft_dir,
                s.capcut_projects_dir or None,
                log=self.log,
            )
            return str(installer.install(draft_id))
        except Exception as exc:
            recovery_hint = (
                f"Draft tạm được giữ tại: {recovery_path}"
                if recovery_path.exists()
                else f"Đường dẫn draft tạm dự kiến: {recovery_path}"
            )
            message = f"Không cài được draft vào CapCut. {recovery_hint}. Lỗi: {exc}"
            self.log(f"[ERROR] {message}")
            raise RuntimeError(message) from exc

    def _common_root(self, audio_path: str, images_dir: str) -> Path:
        """
        Tìm thư mục gốc chung để file-server phục vụ cả audio lẫn ảnh.
        Ưu tiên ổ đĩa chung; nếu khác ổ đĩa sẽ dùng anchor.
        """
        audio_parent = Path(audio_path).resolve().parent
        images_root = Path(images_dir).resolve()
        try:
            return Path(os.path.commonpath([str(audio_parent), str(images_root)]))
        except ValueError:
            # Khác ổ đĩa -> không có commonpath, fallback về root của ảnh
            return images_root

    def _build_image_infos(
        self, clips: list[TimelineClip], fs: LocalFileServer, options: GenerateOptions, run_settings: Optional[Settings] = None
    ) -> list[dict]:
        """
        Dựng image_infos cho add_images: đổi path->url, giây->micro-giây,
        gắn animation vào/ra + transition ngẫu nhiên.
        """
        infos: list[dict] = []
        n = len(clips)
        for idx, clip in enumerate(clips):
            start_us = sec_to_us(clip.start)
            end_us = sec_to_us(clip.end)
            info: dict = {
                "image_url": fs.url_for(clip.image_path),
                "width": options.width,
                "height": options.height,
                "start": start_us,
                "end": end_us,
                "duration": end_us - start_us,
            }
            s = run_settings or self.settings
            if options.enable_draft_enhance and s.animations_in:
                info["in_animation"] = random.choice(s.animations_in)
                info["in_animation_duration"] = s.animation_duration_us
            transition_pool = options.preferred_transitions or s.transitions
            if options.enable_draft_enhance and options.enable_transitions and idx < n - 1 and transition_pool:
                info["transition"] = random.choice(transition_pool)
                info["transition_duration"] = s.transition_duration_us
            infos.append(info)
        return infos

    def run(self, options: GenerateOptions) -> GenerateResult:
        """Chạy đồng bộ (blocking). Dùng run_async để không chặn UI."""
        run_settings = self._settings_for_run(options)
        run_settings.ensure_dirs()

        if not Path(options.audio_path).exists():
            raise FileNotFoundError(f"File audio không tồn tại: {options.audio_path}")

        # 1) Lấy thời lượng audio + dựng timeline
        self.progress(0.05, "Phân tích thời lượng audio + dựng timeline...")
        engine = IntelligenceEngine(run_settings, self.log)
        transcript, clips = engine.process(options.audio_path, options.images_dir)
        self.progress(0.4, f"Đã dựng {len(clips)} clip từ timeline.")

        # 2) Bật file-server nội bộ (backend chỉ tải qua http/https)
        root = self._common_root(options.audio_path, options.images_dir)
        fs = LocalFileServer(
            str(root),
            host=run_settings.fileserver_host,
            port=run_settings.fileserver_port,
            log=self.log,
        )
        fs.start()

        try:
            client = CapCutClient(run_settings, self.log)

            # 3) create_draft
            self.progress(0.5, "Tạo draft CapCut...")
            draft = client.create_draft()

            # 4) add_audios
            self.progress(0.6, "Thêm audio...")
            audio_url = fs.url_for(options.audio_path)
            client.add_audio(draft.draft_url, audio_url, transcript.duration)

            # 5) add_images (kèm animation + transition)
            self.progress(0.7, "Thêm ảnh theo timeline...")
            image_infos = self._build_image_infos(clips, fs, options, run_settings)
            img_result = client.add_images(draft.draft_url, image_infos)

            randomizer = EffectRandomizer(run_settings, options)

            if not options.enable_draft_enhance:
                self.log("[FX] Bo qua goi tu dong them hieu ung/chuyen canh/zoom.")

            # 6) scene effects trên toàn bộ ảnh
            self.progress(0.8, "Áp dụng hiệu ứng cho toàn bộ ảnh...")
            effects = randomizer.build_scene_effects(clips) if options.enable_draft_enhance else []
            if effects:
                client.add_effects(draft.draft_url, effects)

            # 7) keyframes hình ảnh dùng segment_id thật
            if options.enable_draft_enhance and options.enable_keyframes and img_result.segment_ids:
                self.progress(0.88, "Thêm keyframe hình ảnh...")
                keyframes = randomizer.build_keyframes(img_result.segment_ids, clips)
                if keyframes:
                    client.add_keyframes(draft.draft_url, keyframes)

            # 8a) Cài draft vào CapCut - bắt buộc để người dùng tiếp tục chỉnh sửa
            installed_path = self._install_draft(draft.draft_id, "Cài draft vào CapCut...", run_settings)

            video_url = ""

            self.progress(1.0, "Hoàn tất!")
            return GenerateResult(
                draft=draft,
                transcript=transcript,
                clips=clips,
                video_url=video_url,
                installed_path=installed_path,
            )
        finally:
            fs.stop()

    # ------------------------------------------------------------------
    # PREVIEW EFFECTS: tao draft demo de nguoi dung xem effect + transition
    # ------------------------------------------------------------------
    def _build_preview_data(
        self,
        effects: list[str],
        transitions: list[str],
        images: list[str],
        fs: LocalFileServer,
        options: GenerateOptions,
        scene_dur: float = 2.5,
        trans_dur: float = 2.0,
    ) -> tuple[list[dict], list[dict], list[dict]]:
        """
        Dung du lieu cho draft demo:
          - Phan 1: moi scene effect -> 1 clip, kem nhan ten effect.
          - Phan 2: moi transition -> 2 clip lien tiep, transition dat o clip dau.
        Tra ve (image_infos, effect_infos, caption_items) da o don vi micro-giay.
        """
        image_infos: list[dict] = []
        effect_infos: list[dict] = []
        captions: list[dict] = []
        cursor = 0.0
        img_i = 0

        def next_image() -> str:
            nonlocal img_i
            path = images[img_i % len(images)]
            img_i += 1
            return path

        def add_clip(dur: float, transition: str = "") -> tuple[int, int]:
            nonlocal cursor
            start_us = sec_to_us(cursor)
            end_us = sec_to_us(cursor + dur)
            info: dict = {
                "image_url": fs.url_for(next_image()),
                "width": options.width,
                "height": options.height,
                "start": start_us,
                "end": end_us,
                "duration": end_us - start_us,
                **(
                    {
                        "in_animation": "Rõ dần" if "Rõ dần" in self.settings.animations_in else self.settings.animations_in[0],
                        "in_animation_duration": self.settings.animation_duration_us,
                    }
                    if self.settings.animations_in
                    else {}
                ),
            }
            if transition:
                info["transition"] = transition
                info["transition_duration"] = self.settings.transition_duration_us
            image_infos.append(info)
            cursor += dur
            return start_us, end_us

        # Phan 1: scene effects
        for name in effects:
            s_us, e_us = add_clip(scene_dur)
            effect_infos.append({"effect_title": name, "start": s_us, "end": e_us})
            captions.append({"start": s_us, "end": e_us, "text": f"Hiệu ứng: {name}"})

        # Phan 2: transitions (can 2 clip lien tiep de thay chuyen canh)
        for name in transitions:
            s1, e1 = add_clip(trans_dur, transition=name)
            captions.append({"start": s1, "end": e1, "text": f"Chuyển cảnh: {name}"})
            s2, e2 = add_clip(trans_dur)
            captions.append({"start": s2, "end": e2, "text": f"Chuyển cảnh: {name}"})

        return image_infos, effect_infos, captions

    def preview_effects(self, options: GenerateOptions) -> GenerateResult:
        """
        Tao 1 draft DEMO (khong can audio) de xem truoc effect va transition.
        Dung anh mau trong thu vien; moi effect/transition co nhan ten de doi chieu.
        """
        run_settings = self._settings_for_run(options)
        run_settings.ensure_dirs()

        # Danh sach effect can xem: uu tien effect da chon; neu chua tick gi thi
        # lay tu danh sach mac dinh NHUNG gioi han so luong de video khong qua dai.
        preview_cap = 40  # tran so luong khi preview mac dinh (khong tick effect)
        has_pick = bool(options.preferred_effects or options.preferred_transitions)
        if has_pick:
            effects = list(options.preferred_effects)
            transitions = (
                list(options.preferred_transitions) if options.enable_transitions else []
            )
        else:
            effects = list(run_settings.video_effects[:preview_cap])
            transitions = (
                list(run_settings.transitions[:preview_cap])
                if options.enable_transitions
                else []
            )
            self.log(
                f"[PREVIEW] Chưa tick gì -> preview {len(effects)} hiệu ứng + "
                f"{len(transitions)} chuyển cảnh đầu danh sách (mẫu). "
                f"Tick cụ thể để preview đúng cái bạn muốn."
            )
        if not effects and not transitions:
            raise RuntimeError("Không có effect/transition nào để preview.")

        self.progress(0.05, "Quét ảnh mẫu để dựng preview...")
        library = ImageLibrary(options.images_dir, self.log)
        if library.is_empty:
            raise RuntimeError("Thư viện ảnh trống, không thể dựng preview.")
        images = library.all_images

        root = Path(options.images_dir).resolve()
        fs = LocalFileServer(
            str(root),
            host=run_settings.fileserver_host,
            port=run_settings.fileserver_port,
            log=self.log,
        )
        fs.start()

        try:
            client = CapCutClient(run_settings, self.log)

            self.progress(0.3, "Tạo draft preview...")
            draft = client.create_draft()

            image_infos, effect_infos, captions = self._build_preview_data(
                effects, transitions, images, fs, options
            )

            self.progress(0.5, f"Thêm {len(image_infos)} cảnh demo...")
            client.add_images(draft.draft_url, image_infos)

            if effect_infos:
                self.progress(0.7, f"Áp {len(effect_infos)} hiệu ứng...")
                client.add_effects(draft.draft_url, effect_infos)

            if captions:
                self.progress(0.8, "Gắn nhãn tên effect...")
                try:
                    client.add_captions(
                        draft.draft_url,
                        captions,
                        text_color="#ffffff",
                        keyword_color="#ff7100",
                        alignment=1,
                        font_size=10,
                        transform_y=0.72,
                    )
                except Exception as exc:  # noqa: BLE001 - nhan la phu, khong chan preview
                    self.log(f"[WARN] Không gắn được nhãn tên effect: {exc}")

            installed_path = self._install_draft(
                draft.draft_id,
                "Cài draft preview vào CapCut...",
                run_settings,
            )

            self.progress(1.0, "Preview sẵn sàng!")
            return GenerateResult(
                draft=draft,
                transcript=Transcript(duration=0.0),
                clips=[],
                installed_path=installed_path,
            )
        finally:
            fs.stop()

    def preview_async(
        self,
        options: GenerateOptions,
        on_done: Callable[[GenerateResult], None],
        on_error: Callable[[Exception], None],
    ) -> threading.Thread:
        """Chay preview_effects tren thread nen de UI khong bi treo."""

        def _worker() -> None:
            try:
                on_done(self.preview_effects(options))
            except Exception as exc:  # noqa: BLE001
                self.log(
                    "[ERROR] "
                    + "".join(traceback.format_exception_only(type(exc), exc)).strip()
                )
                on_error(exc)

        thread = threading.Thread(target=_worker, daemon=True)
        thread.start()
        return thread

    def run_async(
        self,
        options: GenerateOptions,
        on_done: Callable[[GenerateResult], None],
        on_error: Callable[[Exception], None],
    ) -> threading.Thread:
        """Chạy pipeline trên thread nền để UI không bị treo."""

        def _worker() -> None:
            try:
                result = self.run(options)
                on_done(result)
            except Exception as exc:  # noqa: BLE001 - báo lỗi về UI
                self.log(
                    "[ERROR] "
                    + "".join(traceback.format_exception_only(type(exc), exc)).strip()
                )
                on_error(exc)

        thread = threading.Thread(target=_worker, daemon=True)
        thread.start()
        return thread
