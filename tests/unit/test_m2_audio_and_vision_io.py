from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
from uuid import uuid4

from PIL import Image

from tests.unit._helpers import sha256_file, write_pcm_wav


class TestM2AudioAndVisionIO(unittest.TestCase):
    def test_prepare_auto_audio_plan_tier1_fallback_reuses_transcript_and_chunks(self) -> None:
        from core.jewelry import jobs as jobs_mod
        from core.jewelry import media as media_mod
        from core.jewelry import providers as providers_mod
        from core.jewelry.models import JewelryJob, Transcript, Word
        from core.jewelry.workflow import write_json

        with tempfile.TemporaryDirectory(prefix="unit_audio_t1_") as tmp:
            store = Path(tmp) / "store"
            j_mgr = jobs_mod.JewelryJobs(store)
            voice_path = write_pcm_wav(Path(tmp) / "voice.wav", duration_sec=3.0)
            asset = media_mod.probe_media(voice_path)
            job = JewelryJob(
                job_id=uuid4().hex,
                batch_id=uuid4().hex,
                source_path=str(voice_path),
                script_text="Vòng ngọc tự nhiên sáng bóng.",
            )
            folder = j_mgr.base.folder(job.job_id)
            folder.mkdir(parents=True, exist_ok=True)
            a_dir = folder / "audio" / asset.sha256
            a_dir.mkdir(parents=True, exist_ok=True)

            # Simulate Tier 1 writing analysis_0000.wav and transcript.json before AudioLab speech_regions fails
            prepare_calls = 0
            transcribe_calls = 0

            def fake_analyze_source(*args, **kwargs):
                nonlocal prepare_calls, transcribe_calls
                prepare_calls += 1
                transcribe_calls += 1
                write_pcm_wav(a_dir / "analysis_0000.wav", duration_sec=3.0)
                tr = Transcript(
                    source_hash=asset.sha256,
                    duration_us=3_000_000,
                    text="Vòng ngọc tự nhiên sáng bóng.",
                    words=[
                        Word(start_us=0, end_us=700_000, text="Vòng"),
                        Word(start_us=750_000, end_us=1_500_000, text="ngọc"),
                        Word(start_us=1_550_000, end_us=2_500_000, text="tự"),
                    ],
                )
                write_json(a_dir / "transcript.json", tr.model_dump())
                raise RuntimeError("AudioLab timeout")

            orig_prepare = media_mod.prepare_audio

            def counting_prepare(*args, **kwargs):
                nonlocal prepare_calls
                prepare_calls += 1
                return orig_prepare(*args, **kwargs)

            def counting_transcribe(*args, **kwargs):
                nonlocal transcribe_calls
                transcribe_calls += 1
                raise AssertionError("Tier 2 must reuse transcript.json without re-transcribing")

            with (
                mock.patch.dict(os.environ, {"CAPCUT_JEWELRY_OFFLINE_AUDIO": "0", "GROQ_API_KEY": "gsk_test", "AUDIOLAB_KEY": "al_test"}),
                mock.patch.object(jobs_mod, "analyze_source", side_effect=fake_analyze_source),
                mock.patch.object(media_mod, "prepare_audio", side_effect=counting_prepare),
                mock.patch.object(providers_mod.AudioProviders, "transcribe", side_effect=counting_transcribe),
            ):
                plan, out_path, meta = j_mgr._prepare_auto_audio_plan(job, smart_audio_trim=True)

            self.assertEqual(prepare_calls, 1)
            self.assertEqual(transcribe_calls, 1)
            self.assertTrue(out_path.is_file())
            self.assertEqual(meta["timing_source"], "recognized_words")
            self.assertGreater(len(plan.mapped_words), 0)

    def test_inspect_pc_defers_prepare_audio_when_no_frame_rounding(self) -> None:
        from core.jewelry import jobs as jobs_mod
        from core.jewelry import media as media_mod
        from core.jewelry.models import AudioEditPlan, JewelryJob, JewelryPlan, Shot, SourceSpan
        from core.jewelry.workflow import write_json

        with tempfile.TemporaryDirectory(prefix="unit_inspect_pc_") as tmp:
            root = Path(tmp)
            j_mgr = jobs_mod.JewelryJobs(root / "store")
            voice_path = write_pcm_wav(root / "voice.wav", duration_sec=2.0)
            voice_asset = media_mod.probe_media(voice_path)
            broll_path = root / "broll.mp4"
            broll_path.write_bytes(b"fake-broll")
            job_id = uuid4().hex
            job_dir = j_mgr.base.folder(job_id)
            job_dir.mkdir(parents=True, exist_ok=True)
            job = JewelryJob(
                job_id=job_id,
                batch_id=uuid4().hex,
                source_path=str(voice_path),
                script_text="Test",
                project_path=str(root / "draft"),
                audio_plan_path=str(job_dir / "audio_plan.json"),
            )
            folder = j_mgr._analysis_folder(job, voice_asset.sha256)
            folder.mkdir(parents=True, exist_ok=True)
            write_json(folder / "source.json", voice_asset.model_dump())

            plan = JewelryPlan(
                job_id=job_id,
                batch_id=job.batch_id,
                repo_root=tmp,
                audio=AudioEditPlan(
                    source_path=str(voice_path),
                    source_name=voice_path.name,
                    source_hash=voice_asset.sha256,
                    original_duration_us=2_000_000,
                    spans=[SourceSpan(source_start_us=0, target_start_us=0, duration_us=2_000_000)],
                    removed=[],
                    mapped_words=[],
                    sheet_status="needs_review",
                ),
                shots=[
                    Shot(
                        asset=voice_asset.model_copy(
                            update={
                                "path": str(broll_path),
                                "file_name": broll_path.name,
                                "sha256": sha256_file(broll_path),
                                "width": 1080,
                                "height": 1920,
                                "display_width": 1080,
                                "display_height": 1920,
                            }
                        ),
                        source_start_us=0,
                        target_start_us=0,
                        duration_us=2_000_000,
                        product_id="SKU_01",
                        rationale="test",
                    )
                ],
                music_mode="none",
            )

            with (
                mock.patch.object(
                    media_mod,
                    "prepare_audio",
                    side_effect=AssertionError("_inspect_pc must not eagerly call prepare_audio"),
                ),
                mock.patch.object(
                    j_mgr,
                    "effective_configuration",
                    return_value=None,
                ),
                mock.patch.object(
                    jobs_mod,
                    "inspect_native_project",
                    return_value={"structural_passed": True, "issues": [], "draft_fingerprint": "fp"},
                ),
            ):
                res = j_mgr._inspect_pc(job, plan)
            self.assertTrue(res["structural_passed"])

    def test_vision_prepare_hardlink_batched_ffmpeg_and_single_hash(self) -> None:
        from core.jewelry import vision as vision_mod
        from core.jewelry.visual_models import RegisteredMedia, VisualRange

        with tempfile.TemporaryDirectory(prefix="unit_vision_") as tmp:
            root = Path(tmp)
            src_dir = root / "sources"
            vis_dir = root / "vis_store"
            src_dir.mkdir()
            video = src_dir / "clip.mp4"
            video.write_bytes(b"synthetic-video-payload-bytes")
            v_hash = sha256_file(video)

            reg = vision_mod.SourceRegistry()
            reg.register(
                RegisteredMedia(
                    media_id="vid_01",
                    sha256=v_hash,
                    kind="video",
                    duration_us=3_000_000,
                ),
                video,
                src_dir,
            )
            svc = vision_mod.VisionService(reg, vis_dir)
            recipe = vision_mod.vision_recipe()
            req = vision_mod.VisionReadRequest(
                media_id="vid_01",
                source_hash=v_hash,
                range=VisualRange(start_us=0, end_us=3_000_000),
                image_count=3,
            )

            ffmpeg_calls = 0
            ffprobe_calls = 0
            hash_calls_on_source = 0
            orig_content_hash = vision_mod.content_hash

            def counting_hash(path: Path, deadline: float) -> str:
                nonlocal hash_calls_on_source
                if path.resolve() == video.resolve():
                    hash_calls_on_source += 1
                return orig_content_hash(path, deadline)

            def fake_run(cmd, *args, **kwargs):
                nonlocal ffmpeg_calls, ffprobe_calls
                exe = str(cmd[0]).lower()
                if "ffprobe" in exe:
                    ffprobe_calls += 1
                    probe_out = json.dumps(
                        {
                            "format": {"duration": "3.0", "start_time": "0"},
                            "streams": [
                                {
                                    "index": 0,
                                    "codec_type": "video",
                                    "width": 1080,
                                    "height": 1920,
                                    "avg_frame_rate": "30/1",
                                }
                            ],
                        }
                    ).encode("utf-8")
                    return 0, probe_out, b""
                ffmpeg_calls += 1
                # Write valid JPEG files for every output argument ending with .jpg
                stderr_lines = []
                idx = 0
                for arg in cmd:
                    if str(arg).endswith(".jpg"):
                        img = Image.new("RGB", (320, 480), color=(40 * idx, 80, 120))
                        img.save(arg, format="JPEG")
                        stderr_lines.append(
                            f"[Parsed_showinfo_{idx * 2 + 1} @ 0x1] config in time_base: 1/90000"
                        )
                        stderr_lines.append(
                            f"[Parsed_showinfo_{idx * 2 + 1} @ 0x1] n:   0 pts: {idx * 90000}"
                        )
                        idx += 1
                return 0, b"", "\n".join(stderr_lines).encode("utf-8")

            with (
                mock.patch.object(vision_mod, "run_owned_process", side_effect=fake_run),
                mock.patch.object(vision_mod, "content_hash", side_effect=counting_hash),
            ):
                prepared = svc.prepare(req, recipe)
                # Second verify call in same registry must hit stamp cache (0 extra source hashes)
                reg.verify("vid_01", v_hash, time.monotonic() + 10)

            self.assertEqual(len(prepared.frames), 3)
            self.assertEqual(ffmpeg_calls, 1, "All 3 frames must be batched into 1 ffmpeg call")
            self.assertEqual(ffprobe_calls, 1)
            self.assertEqual(hash_calls_on_source, 1, "Source video must be hashed at most once")
            sampling = json.loads((prepared.folder / "sampling.json").read_text(encoding="utf-8"))
            self.assertEqual([f["actual_us"] for f in sampling["frames"]], [0, 1_000_000, 2_000_000])

            # Mutating source size/mtime invalidates stamp cache and raises source_changed
            video.write_bytes(b"mutated-video-content-longer")
            with self.assertRaises(vision_mod.VisionExecutionError):
                reg.verify("vid_01", v_hash, time.monotonic() + 10)

    def test_vision_prepare_source_deleted_mid_extract_raises_source_changed(self) -> None:
        from core.jewelry import vision as vision_mod
        from core.jewelry.visual_models import RegisteredMedia, VisualRange

        with tempfile.TemporaryDirectory(prefix="unit_vision_del_") as tmp:
            root = Path(tmp)
            src_dir = root / "sources"
            vis_dir = root / "vis_store"
            src_dir.mkdir()
            video = src_dir / "clip.mp4"
            video.write_bytes(b"synthetic-video-payload-bytes")
            v_hash = sha256_file(video)

            reg = vision_mod.SourceRegistry()
            reg.register(
                RegisteredMedia(
                    media_id="vid_del",
                    sha256=v_hash,
                    kind="video",
                    duration_us=3_000_000,
                ),
                video,
                src_dir,
            )
            svc = vision_mod.VisionService(reg, vis_dir)
            recipe = vision_mod.vision_recipe()
            req = vision_mod.VisionReadRequest(
                media_id="vid_del",
                source_hash=v_hash,
                range=VisualRange(start_us=0, end_us=3_000_000),
                image_count=1,
            )

            def fake_run(cmd, *args, **kwargs):
                exe = str(cmd[0]).lower()
                if "ffprobe" in exe:
                    probe_out = json.dumps(
                        {
                            "format": {"duration": "3.0", "start_time": "0"},
                            "streams": [
                                {
                                    "index": 0,
                                    "codec_type": "video",
                                    "width": 1080,
                                    "height": 1920,
                                    "avg_frame_rate": "30/1",
                                }
                            ],
                        }
                    ).encode("utf-8")
                    return 0, probe_out, b""
                for arg in cmd:
                    if str(arg).endswith(".jpg"):
                        Image.new("RGB", (320, 480), color=(40, 80, 120)).save(arg, format="JPEG")
                # Simulate source deletion mid-extraction after hardlink fallback/read
                video.unlink(missing_ok=True)
                stderr = "[Parsed_showinfo_1 @ 0x1] config in time_base: 1/90000\n[Parsed_showinfo_1 @ 0x1] n: 0 pts: 90000\n"
                return 0, b"", stderr.encode("utf-8")

            with (
                mock.patch("core.jewelry.vision.os.link", side_effect=OSError("EXDEV")),
                mock.patch.object(vision_mod, "run_owned_process", side_effect=fake_run),
            ):
                with self.assertRaises(vision_mod.VisionExecutionError) as ctx:
                    svc.prepare(req, recipe)
            self.assertEqual(ctx.exception.failure.code, "source_changed")

    def test_parse_batched_showinfo_sorts_by_numeric_filter_index(self) -> None:
        from core.jewelry.vision import VisionService

        # Emit Parsed_showinfo_10 before Parsed_showinfo_2 to verify numeric suffix ordering
        log = "\n".join(
            [
                "[Parsed_showinfo_10 @ 0x1] config in time_base: 1/90000",
                "[Parsed_showinfo_10 @ 0x1] n:   0 pts: 200",
                "[Parsed_showinfo_2 @ 0x1] config in time_base: 1/90000",
                "[Parsed_showinfo_2 @ 0x1] n:   0 pts: 100",
            ]
        )
        parsed = VisionService._parse_batched_showinfo(log, 2)
        self.assertEqual(parsed, [(1, 90000, 100), (1, 90000, 200)])
