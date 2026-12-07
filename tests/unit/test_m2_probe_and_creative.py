from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from uuid import uuid4

from tests.unit._helpers import has_ffmpeg, make_synthetic_mp3, make_synthetic_mp4, sha256_file


class TestM2ProbeAndCreative(unittest.TestCase):
    def setUp(self) -> None:
        from core.jewelry import media as media_mod

        media_mod._cached_probe_media.cache_clear()
        media_mod._cached_file_hash.cache_clear()

    def test_cached_probe_media_lru_hit_and_mtime_invalidation(self) -> None:
        from core.jewelry import media as media_mod

        with tempfile.TemporaryDirectory(prefix="unit_probe_") as tmp:
            clip = Path(tmp) / "sample.mp4"
            clip.write_bytes(b"fake-mp4-bytes-v1")
            payload = json.dumps(
                {
                    "format": {"duration": "2.500"},
                    "streams": [
                        {"codec_type": "video", "width": 1080, "height": 1920},
                        {"codec_type": "audio"},
                    ],
                }
            ).encode("utf-8")

            with mock.patch.object(
                media_mod.subprocess,
                "run",
                return_value=SimpleNamespace(stdout=payload),
            ) as run_mock:
                first = media_mod.probe_media(clip)
                info1 = media_mod._cached_probe_media.cache_info()
                second = media_mod.probe_media(clip)
                info2 = media_mod._cached_probe_media.cache_info()

                self.assertEqual(run_mock.call_count, 1)
                self.assertGreater(info2.hits, info1.hits)
                self.assertEqual(first.sha256, second.sha256)
                self.assertEqual((first.display_width, first.display_height), (1080, 1920))

                # Mutate file content/size -> invalidates LRU cache key
                clip.write_bytes(b"fake-mp4-bytes-v2-changed")
                third = media_mod.probe_media(clip)
                self.assertEqual(run_mock.call_count, 2)
                self.assertNotEqual(third.sha256, first.sha256)

    def test_probe_media_rotation_90_270_display_dims_and_audio_only(self) -> None:
        from core.jewelry import media as media_mod

        with tempfile.TemporaryDirectory(prefix="unit_rot_") as tmp:
            mov_neg90 = Path(tmp) / "rot_neg90.mov"
            mov_neg90.write_bytes(b"mov-neg90")
            payload_neg90 = json.dumps(
                {
                    "format": {"duration": "3.0"},
                    "streams": [
                        {
                            "codec_type": "video",
                            "width": 1920,
                            "height": 1080,
                            "side_data_list": [{"rotation": -90}],
                            "sample_aspect_ratio": "1:1",
                        }
                    ],
                }
            ).encode("utf-8")

            mp3 = Path(tmp) / "voice.mp3"
            mp3.write_bytes(b"mp3-bytes")
            payload_audio = json.dumps(
                {
                    "format": {"duration": "2.0"},
                    "streams": [{"codec_type": "audio"}],
                }
            ).encode("utf-8")

            def fake_run(cmd, *args, **kwargs):
                target = str(cmd[-1])
                if target.endswith("rot_neg90.mov"):
                    return SimpleNamespace(stdout=payload_neg90)
                return SimpleNamespace(stdout=payload_audio)

            with mock.patch.object(media_mod.subprocess, "run", side_effect=fake_run):
                rot_asset = media_mod.probe_media(mov_neg90)
                self.assertEqual((rot_asset.width, rot_asset.height), (1920, 1080))
                self.assertEqual((rot_asset.display_width, rot_asset.display_height), (1080, 1920))
                self.assertEqual(rot_asset.rotation, -90)
                self.assertEqual(abs(int(rot_asset.rotation)), 90)
                self.assertIn("display_width", rot_asset.model_dump())

                aud_asset = media_mod.probe_media(mp3)
                self.assertTrue(aud_asset.has_audio)
                self.assertEqual(aud_asset.width, 0)
                self.assertEqual(aud_asset.height, 0)
                self.assertEqual(aud_asset.display_width, 0)
                self.assertEqual(aud_asset.display_height, 0)
                self.assertEqual(aud_asset.rotation, 0)

    def test_probe_media_real_rotated_mov_if_ffmpeg_available(self) -> None:
        if not has_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not available")
        from core.jewelry import media as media_mod

        with tempfile.TemporaryDirectory(prefix="unit_real_rot_") as tmp:
            mov = make_synthetic_mp4(
                Path(tmp) / "rot_real.mov",
                width=640,
                height=360,
                duration_sec=0.3,
                display_rotation=-90,
            )
            mp3 = make_synthetic_mp3(Path(tmp) / "audio.mp3", duration_sec=0.5)

            asset = media_mod.probe_media(mov)
            self.assertEqual((asset.width, asset.height), (640, 360))
            self.assertEqual((asset.display_width, asset.display_height), (360, 640))
            self.assertEqual(abs(int(asset.rotation)), 90)

            audio_asset = media_mod.probe_media(mp3)
            self.assertTrue(audio_asset.has_audio)
            self.assertEqual((audio_asset.width, audio_asset.height), (0, 0))
            self.assertEqual((audio_asset.display_width, audio_asset.display_height), (0, 0))

    def test_validate_framing_sources_zero_ffprobe_calls(self) -> None:
        from core.jewelry import creative
        from core.jewelry import media as media_mod
        from core.jewelry.creative_models import CreativeSettings, FramingSettings
        from core.jewelry.models import AudioEditPlan, JewelryPlan, Shot, SourceSpan
        from core.jewelry.settings import AutomationSettings, StudioConfiguration

        with tempfile.TemporaryDirectory(prefix="unit_framing_") as tmp:
            mov = Path(tmp) / "rot_1920x1080.mov"
            mov.write_bytes(b"rot-video")
            voice = Path(tmp) / "voice.wav"
            voice.write_bytes(b"voice-wav")
            payload = json.dumps(
                {
                    "format": {"duration": "4.0"},
                    "streams": [
                        {
                            "codec_type": "video",
                            "width": 1920,
                            "height": 1080,
                            "side_data_list": [{"rotation": -90}],
                            "sample_aspect_ratio": "1:1",
                        }
                    ],
                }
            ).encode("utf-8")

            with mock.patch.object(
                media_mod.subprocess,
                "run",
                return_value=SimpleNamespace(stdout=payload),
            ):
                rot_asset = media_mod.probe_media(mov)

            plan = JewelryPlan(
                job_id=uuid4().hex,
                batch_id=uuid4().hex,
                repo_root=tmp,
                audio=AudioEditPlan(
                    source_path=str(voice),
                    source_name=voice.name,
                    source_hash=sha256_file(voice),
                    original_duration_us=2_000_000,
                    spans=[SourceSpan(source_start_us=0, target_start_us=0, duration_us=2_000_000)],
                    removed=[],
                    mapped_words=[],
                    sheet_status="needs_review",
                ),
                shots=[
                    Shot(
                        asset=rot_asset,
                        source_start_us=0,
                        target_start_us=0,
                        duration_us=2_000_000,
                        product_id="SKU_01",
                        rationale="Rotated portrait framing",
                    )
                ],
                music_mode="none",
            )
            cfg = StudioConfiguration(
                automation=AutomationSettings(
                    creative=CreativeSettings(
                        framing=FramingSettings(enabled=True, mode="fill")
                    )
                )
            )
            with (
                mock.patch.object(
                    creative.subprocess,
                    "run",
                    side_effect=AssertionError("creative must not spawn ffprobe"),
                ),
                mock.patch.object(
                    media_mod.subprocess,
                    "run",
                    side_effect=AssertionError("media probe cache must hit"),
                ),
            ):
                creative.validate_framing_sources(plan, cfg)

    def test_validate_framing_sources_rejects_bad_rotation_and_non_square_sar(self) -> None:
        from core.jewelry import creative
        from core.jewelry import media as media_mod
        from core.jewelry.creative_models import CreativeSettings, FramingSettings
        from core.jewelry.models import AudioEditPlan, JewelryPlan, Shot, SourceSpan
        from core.jewelry.settings import AutomationSettings, StudioConfiguration

        with tempfile.TemporaryDirectory(prefix="unit_bad_framing_") as tmp:
            voice = Path(tmp) / "voice.wav"
            voice.write_bytes(b"voice")
            cfg = StudioConfiguration(
                automation=AutomationSettings(
                    creative=CreativeSettings(
                        framing=FramingSettings(enabled=True, mode="fill")
                    )
                )
            )

            for name, stream in (
                ("bad_rot.mov", {"codec_type": "video", "width": 1080, "height": 1920, "tags": {"rotate": "45"}}),
                ("bad_sar.mov", {"codec_type": "video", "width": 1080, "height": 1920, "sample_aspect_ratio": "4:3"}),
            ):
                media_mod._cached_probe_media.cache_clear()
                vid = Path(tmp) / name
                vid.write_bytes(name.encode())
                payload = json.dumps({"format": {"duration": "3.0"}, "streams": [stream]}).encode()
                with mock.patch.object(
                    media_mod.subprocess,
                    "run",
                    return_value=SimpleNamespace(stdout=payload),
                ):
                    asset = media_mod.probe_media(vid)
                plan = JewelryPlan(
                    job_id=uuid4().hex,
                    batch_id=uuid4().hex,
                    repo_root=tmp,
                    audio=AudioEditPlan(
                        source_path=str(voice),
                        source_name=voice.name,
                        source_hash=sha256_file(voice),
                        original_duration_us=2_000_000,
                        spans=[SourceSpan(source_start_us=0, target_start_us=0, duration_us=2_000_000)],
                        removed=[],
                        mapped_words=[],
                        sheet_status="needs_review",
                    ),
                    shots=[
                        Shot(
                            asset=asset,
                            source_start_us=0,
                            target_start_us=0,
                            duration_us=2_000_000,
                            product_id="SKU_01",
                            rationale="Invalid framing check",
                        )
                    ],
                    music_mode="none",
                )
                with self.assertRaises(ValueError):
                    creative.validate_framing_sources(plan, cfg)

    def test_validate_framing_sources_rejects_zero_sar_and_fractional_rotation(self) -> None:
        from core.jewelry import creative
        from core.jewelry import media as media_mod
        from core.jewelry.creative_models import CreativeSettings, FramingSettings
        from core.jewelry.models import AudioEditPlan, JewelryPlan, Shot, SourceSpan
        from core.jewelry.settings import AutomationSettings, StudioConfiguration

        with tempfile.TemporaryDirectory(prefix="unit_edge_framing_") as tmp:
            voice = Path(tmp) / "voice.wav"
            voice.write_bytes(b"voice")
            cfg = StudioConfiguration(
                automation=AutomationSettings(
                    creative=CreativeSettings(
                        framing=FramingSettings(enabled=True, mode="fill")
                    )
                )
            )

            for name, stream in (
                ("zero_sar.mov", {"codec_type": "video", "width": 1080, "height": 1920, "sample_aspect_ratio": "0:0"}),
                ("frac_rot.mov", {"codec_type": "video", "width": 1080, "height": 1920, "tags": {"rotate": "90.4"}}),
            ):
                media_mod._cached_probe_media.cache_clear()
                vid = Path(tmp) / name
                vid.write_bytes(name.encode())
                payload = json.dumps({"format": {"duration": "3.0"}, "streams": [stream]}).encode()
                with mock.patch.object(
                    media_mod.subprocess,
                    "run",
                    return_value=SimpleNamespace(stdout=payload),
                ):
                    asset = media_mod.probe_media(vid)
                plan = JewelryPlan(
                    job_id=uuid4().hex,
                    batch_id=uuid4().hex,
                    repo_root=tmp,
                    audio=AudioEditPlan(
                        source_path=str(voice),
                        source_name=voice.name,
                        source_hash=sha256_file(voice),
                        original_duration_us=2_000_000,
                        spans=[SourceSpan(source_start_us=0, target_start_us=0, duration_us=2_000_000)],
                        removed=[],
                        mapped_words=[],
                        sheet_status="needs_review",
                    ),
                    shots=[
                        Shot(
                            asset=asset,
                            source_start_us=0,
                            target_start_us=0,
                            duration_us=2_000_000,
                            product_id="SKU_01",
                            rationale="Edge framing check",
                        )
                    ],
                    music_mode="none",
                )
                with self.assertRaises(ValueError):
                    creative.validate_framing_sources(plan, cfg)

    def test_probe_framing_meta_recovers_after_framing_cache_eviction(self) -> None:
        from core.jewelry import media as media_mod

        with tempfile.TemporaryDirectory(prefix="unit_meta_evict_") as tmp:
            vid = Path(tmp) / "clip.mov"
            vid.write_bytes(b"video-payload")
            payload = json.dumps(
                {
                    "format": {"duration": "2.0"},
                    "streams": [
                        {
                            "codec_type": "video",
                            "width": 1080,
                            "height": 1920,
                            "sample_aspect_ratio": "1:1",
                        }
                    ],
                }
            ).encode()
            with mock.patch.object(
                media_mod.subprocess,
                "run",
                return_value=SimpleNamespace(stdout=payload),
            ) as run_mock:
                media_mod.probe_media(vid)
                self.assertEqual(run_mock.call_count, 1)
                # Simulate >1024 eviction from _FRAMING_META_CACHE while _cached_probe_media remains hot
                with media_mod._FRAMING_META_LOCK:
                    media_mod._FRAMING_META_CACHE.clear()
                meta = media_mod.probe_framing_meta(vid)
                self.assertEqual(meta["video_stream_count"], 1)
                self.assertEqual(run_mock.call_count, 2)
