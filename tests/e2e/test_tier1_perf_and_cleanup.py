"""Tier 1 E2E Tests: Planning/Probe Cache, Single-Pass Audio/Vision I/O, Workbench Discovery, Dead-Code Cleanup (F3, F4, F5, F6)."""

from __future__ import annotations

import copy
import inspect
import os
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from uuid import uuid4

from tests.e2e.helpers import (
    LOCAL_TZ,
    REPO_ROOT,
    DraftInspector,
    MediaFixtureFactory,
    SunnyE2EServerHarness,
    _sha256_file,
    mutate_pacing_target_within_bounds,
)

_HARNESS: SunnyE2EServerHarness | None = None
_FIXTURES: dict[str, Path] = {}
_SHARED_BUILD: dict | None = None
_SHARED_BUILD_ELAPSED: float = 0.0


def setUpModule() -> None:
    global _HARNESS, _FIXTURES, _SHARED_BUILD, _SHARED_BUILD_ELAPSED
    harness = SunnyE2EServerHarness(client_timeout=30.0)
    harness.start()
    try:
        harness.ensure_project_catalog()
        factory = MediaFixtureFactory(harness.fixtures_dir)
        fixtures = {
            "voice_continuous": factory.create_voice_continuous("voice_perf.mp3", duration=3.0),
            "voice_with_silence": factory.create_voice_with_silence(
                wav_name="voice_sil.wav", mp3_name="voice_sil.mp3"
            ),
            "broll_portrait_1": factory.create_broll_portrait("broll_1.mp4", color="navy", duration=3.0),
            "broll_portrait_2": factory.create_broll_portrait("broll_2.mp4", color="maroon", duration=3.0),
            "broll_rotated": factory.create_broll_rotated("broll_rot.mov", color="teal", duration=3.0),
        }
        t0 = time.perf_counter()
        shared_build = harness.client.run_full_build_flow(
            audio_path=fixtures["voice_continuous"],
            script_text="Vòng tay ngọc bích tự nhiên bóng mượt tinh tế từng đường nét.",
            broll_paths=[
                fixtures["broll_portrait_1"],
                fixtures["broll_portrait_2"],
                fixtures["broll_rotated"],
            ],
            title="Tier1 Perf 3-Clip Build",
            sku_name="Vong Ngoc Bich",
            sku_code="ID_02",
            poll_timeout=90.0,
        )
        elapsed = time.perf_counter() - t0
    except Exception:
        harness.stop()
        raise
    _HARNESS = harness
    _FIXTURES = fixtures
    _SHARED_BUILD = shared_build
    _SHARED_BUILD_ELAPSED = elapsed


def tearDownModule() -> None:
    global _HARNESS, _FIXTURES, _SHARED_BUILD
    _SHARED_BUILD = None
    _FIXTURES = {}
    if _HARNESS is not None:
        _HARNESS.stop()
        _HARNESS = None


def _get_or_open_workbench_draft_key() -> tuple[str, Path]:
    assert _SHARED_BUILD is not None
    draft_dir = Path(str(_SHARED_BUILD.get("draft_dir") or "")).resolve()
    assert draft_dir.is_dir(), f"Expected built draft_dir, got {draft_dir}"
    client = _HARNESS.client
    st_list, _, list_body = client.get_json(
        "/api/editor/workbench/drafts",
        params={"project_root": str(_HARNESS.project_root)},
    )
    assert st_list == 200, f"workbench/drafts HTTP {st_list}: {list_body!r}"
    for d in list_body.get("drafts") or []:
        if Path(str(d.get("draft_dir") or "")).resolve() == draft_dir:
            key = str(d.get("draft_key") or d.get("job_id") or "")
            if key:
                return key, draft_dir
    st_open, _, open_body = client.post_json(
        "/api/editor/workbench/open-external", {"path": str(draft_dir)}
    )
    assert st_open == 200, f"open-external HTTP {st_open}: {open_body!r}"
    key = str((open_body.get("draft") or {}).get("job_id") or open_body.get("draft_key") or "")
    assert key, f"Could not resolve workbench draft_key from {open_body!r}"
    return key, draft_dir


# ===========================================================================
# F3: Lazy/Batched Planning & Rotation-Aware Probe Cache (5 tests)
# ===========================================================================


class TestF3PlanningAndProbeCache(unittest.TestCase):
    def test_f3_auto_plan_defaults_to_lazy_inspect_frames_false(self) -> None:
        from core.jewelry import product_planning

        sig = inspect.signature(product_planning.auto_plan)
        self.assertIn(
            "inspect_frames",
            sig.parameters,
            "product_planning.auto_plan must expose inspect_frames parameter",
        )
        self.assertIs(
            sig.parameters["inspect_frames"].default,
            False,
            "product_planning.auto_plan must default inspect_frames=False for lazy planning",
        )

    def test_f3_probe_media_returns_rotation_compensated_metadata(self) -> None:
        from core.jewelry.media import probe_media

        asset = probe_media(_FIXTURES["broll_rotated"])
        dumped = asset.model_dump() if hasattr(asset, "model_dump") else vars(asset)
        self.assertIn(
            "display_width",
            dumped,
            f"probe_media() must return rotation-compensated display_width; got keys={list(dumped.keys())}",
        )
        self.assertIn("display_height", dumped)
        self.assertIn("rotation", dumped)
        self.assertEqual(dumped["display_width"], 1080)
        self.assertEqual(dumped["display_height"], 1920)
        self.assertIn(abs(int(dumped["rotation"])), {90, 270})
        self.assertGreater(asset.duration_us, 0)
        self.assertIsInstance(asset.has_audio, bool)

    def test_f3_probe_media_cache_hits_on_repeated_calls(self) -> None:
        from core.jewelry import media

        target = _FIXTURES["broll_portrait_1"]
        first = media.probe_media(target)
        with mock.patch.object(
            media.subprocess,
            "run",
            side_effect=AssertionError("probe_media spawned ffprobe on cached file"),
        ):
            for _ in range(5):
                again = media.probe_media(target)
                self.assertEqual(again.sha256, first.sha256)
                self.assertEqual(again.duration_us, first.duration_us)

    def test_f3_rotated_mov_classified_as_portrait_1080x1920(self) -> None:
        from core.jewelry.media import probe_media

        rot = probe_media(_FIXTURES["broll_rotated"])
        portrait = probe_media(_FIXTURES["broll_portrait_1"])
        rot_w = getattr(rot, "display_width", None)
        rot_h = getattr(rot, "display_height", None)
        self.assertEqual((rot_w, rot_h), (1080, 1920))
        self.assertLess(rot_w, rot_h, "Rotated -90 deg MOV must be classified as portrait (w < h)")

        p_w = getattr(portrait, "display_width", portrait.width)
        p_h = getattr(portrait, "display_height", portrait.height)
        self.assertEqual((p_w, p_h), (1080, 1920))

    def test_f3_validate_framing_sources_accepts_rotated_portrait_using_cached_metadata(self) -> None:
        from core.jewelry import creative
        from core.jewelry.creative_models import CreativeSettings, FramingSettings
        from core.jewelry.media import probe_media
        from core.jewelry.models import AudioEditPlan, JewelryPlan, Shot, SourceSpan
        from core.jewelry.settings import AutomationSettings, StudioConfiguration

        rot_asset = probe_media(_FIXTURES["broll_rotated"])
        voice_path = _FIXTURES["voice_continuous"]
        plan = JewelryPlan(
            job_id=uuid4().hex,
            batch_id=uuid4().hex,
            repo_root=str(_HARNESS.project_root),
            audio=AudioEditPlan(
                source_path=str(voice_path),
                source_name=voice_path.name,
                source_hash=_sha256_file(voice_path),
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
                    product_id="E2E_ROT",
                    rationale="Verify rotated portrait framing",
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
        rot_w = getattr(rot_asset, "display_width", None)
        rot_h = getattr(rot_asset, "display_height", None)
        self.assertEqual(
            (rot_w, rot_h),
            (1080, 1920),
            f"probe_media() must expose 1080x1920 display dimensions for rotated portrait; got {(rot_w, rot_h)!r}",
        )
        with mock.patch.object(
            creative.subprocess,
            "run",
            side_effect=AssertionError("validate_framing_sources should reuse cached probe_media metadata without spawning ffprobe"),
        ) as mock_run:
            validation_result = creative.validate_framing_sources(plan, cfg)
        self.assertIsNone(validation_result)
        self.assertEqual(mock_run.call_count, 0)
        self.assertAlmostEqual(
            creative.framing_scale(
                cfg.automation.creative.framing,
                (rot_w, rot_h),
                (1080, 1920),
            ),
            1.0,
            places=3,
        )


# ===========================================================================
# F4: Single-Pass Audio & Vision I/O (5 tests)
# ===========================================================================


class TestF4SinglePassAudioAndVisionIO(unittest.TestCase):
    def test_f4_prepare_auto_audio_plan_no_duplicate_prepare_audio_or_groq_fallback(self) -> None:
        from core.jewelry import jobs as jobs_mod
        from core.jewelry import media as media_mod
        from core.jewelry.models import JewelryJob

        with tempfile.TemporaryDirectory(prefix="f4_audio_") as tmp:
            store = Path(tmp) / "store"
            j_mgr = jobs_mod.JewelryJobs(store)
            voice_info = _FIXTURES["voice_with_silence"]
            voice_path = voice_info.get("mp3") or voice_info["wav"]
            job = JewelryJob(
                job_id=uuid4().hex,
                batch_id=uuid4().hex,
                source_path=str(voice_path),
                script_text="Vòng ngọc cẩm thạch sáng bóng tự nhiên.",
            )
            j_mgr.base.folder(job.job_id).mkdir(parents=True, exist_ok=True)

            orig_prepare = media_mod.prepare_audio
            call_count = 0

            def counting_prepare(*args, **kwargs):
                nonlocal call_count
                call_count += 1
                return orig_prepare(*args, **kwargs)

            with (
                mock.patch.dict(os.environ, {"CAPCUT_JEWELRY_OFFLINE_AUDIO": "1"}),
                mock.patch.object(media_mod, "prepare_audio", side_effect=counting_prepare),
            ):
                plan, out_path, meta = j_mgr._prepare_auto_audio_plan(
                    job, smart_audio_trim=True
                )
            self.assertLessEqual(
                call_count, 1, f"prepare_audio called {call_count} times in single-pass mode"
            )
            self.assertTrue(out_path.is_file())
            self.assertGreater(plan.duration_us, 0)
            self.assertIn("audio_engine", meta)

    def test_f4_audio_plan_succeeds_in_offline_single_pass_mode(self) -> None:
        from core.jewelry.jobs import JewelryJobs
        from core.jewelry.models import JewelryJob

        with tempfile.TemporaryDirectory(prefix="f4_offline_") as tmp:
            j_mgr = JewelryJobs(Path(tmp) / "store")
            voice_info = _FIXTURES["voice_with_silence"]
            voice_path = voice_info.get("mp3") or voice_info["wav"]
            job = JewelryJob(
                job_id=uuid4().hex,
                batch_id=uuid4().hex,
                source_path=str(voice_path),
                script_text="Vòng ngọc tự nhiên cao cấp tôn da tay.",
            )
            j_mgr.base.folder(job.job_id).mkdir(parents=True, exist_ok=True)
            with mock.patch.dict(os.environ, {"CAPCUT_JEWELRY_OFFLINE_AUDIO": "1"}):
                plan, out_path, meta = j_mgr._prepare_auto_audio_plan(
                    job, smart_audio_trim=True
                )
            self.assertTrue(out_path.is_file())
            self.assertLess(plan.duration_us, plan.original_duration_us)
            self.assertGreaterEqual(len(plan.spans), 2)
            self.assertIn("ffmpeg", str(meta.get("audio_engine") or "").casefold())

    def test_f4_vision_prepare_avoids_redundant_full_copies_and_excess_ffmpeg(self) -> None:
        from core.jewelry import vision as vision_mod
        from core.jewelry.media import probe_media
        from core.jewelry.visual_models import RegisteredMedia, VisualRange

        with tempfile.TemporaryDirectory(prefix="f4_vision_") as tmp:
            tmp_root = Path(tmp)
            src_dir = tmp_root / "sources"
            vis_dir = tmp_root / "vision_store"
            src_dir.mkdir(parents=True, exist_ok=True)
            local_vid = src_dir / "clip.mp4"
            local_vid.write_bytes(_FIXTURES["broll_portrait_1"].read_bytes())

            asset = probe_media(local_vid)
            reg = vision_mod.SourceRegistry()
            reg.register(
                RegisteredMedia(
                    media_id="vid_f4_01",
                    sha256=asset.sha256,
                    kind="video",
                    duration_us=asset.duration_us,
                ),
                local_vid,
                src_dir,
            )
            svc = vision_mod.VisionService(reg, vis_dir)
            recipe = vision_mod.vision_recipe()
            req = vision_mod.VisionReadRequest(
                media_id="vid_f4_01",
                source_hash=asset.sha256,
                range=VisualRange(start_us=0, end_us=min(asset.duration_us, 2_000_000)),
                image_count=3,
            )

            orig_run = vision_mod.run_owned_process
            ffmpeg_calls = 0

            def counting_run(cmd, *args, **kwargs):
                nonlocal ffmpeg_calls
                if cmd and "ffmpeg" in str(cmd[0]).lower():
                    ffmpeg_calls += 1
                return orig_run(cmd, *args, **kwargs)

            with mock.patch.object(vision_mod, "run_owned_process", side_effect=counting_run):
                prepared = svc.prepare(req, recipe)

            self.assertEqual(len(prepared.frames), 3)
            for fp in prepared.frames:
                self.assertTrue(fp.is_file() and fp.stat().st_size > 0)

            snapshot = prepared.folder / "source.mov"
            # Must not make an unlinked redundant full-video copy on local disk
            if snapshot.exists():
                self.assertEqual(
                    snapshot.stat().st_ino,
                    local_vid.stat().st_ino,
                    "VisionService.prepare made a full redundant copy instead of hardlink/direct read",
                )
            # Must batch or minimize ffmpeg extractions (not 2x per frame = 6 sequential calls)
            self.assertLessEqual(
                ffmpeg_calls,
                3,
                f"VisionService.prepare spawned {ffmpeg_calls} ffmpeg processes (expected batched <= 3)",
            )

    def test_f4_synthetic_3clip_build_completes_within_e2e_budget(self) -> None:
        self.assertIsNotNone(_SHARED_BUILD)
        self.assertIn(
            (_SHARED_BUILD["task"] or {}).get("status"),
            {"success", "partial"},
            f"3-clip build failed: {_SHARED_BUILD.get('task')!r}",
        )
        self.assertLess(
            _SHARED_BUILD_ELAPSED,
            45.0,
            f"Synthetic 3-clip E2E build took {_SHARED_BUILD_ELAPSED:.2f}s (budget < 45.0s)",
        )

    def test_f4_build_logs_endpoint_returns_valid_history_json(self) -> None:
        status, _, body = _HARNESS.client.get_json(
            "/api/editor/build-logs",
            params={"project_root": str(_HARNESS.project_root)},
        )
        self.assertEqual(status, 200, f"/api/editor/build-logs failed: {body!r}")
        self.assertTrue(body.get("ok"))
        self.assertIsInstance(body.get("history"), list)
        self.assertIsInstance(body.get("log_tail"), str)
        self.assertGreaterEqual(len(body["history"]), 1)


# ===========================================================================
# F5: Fast Draft Staging & Workbench Discovery (5 tests)
# ===========================================================================


class TestF5WorkbenchAndDiscovery(unittest.TestCase):
    def test_f5_workbench_drafts_returns_exact_contract_schema(self) -> None:
        status, _, body = _HARNESS.client.get_json(
            "/api/editor/workbench/drafts",
            params={"project_root": str(_HARNESS.project_root)},
        )
        self.assertEqual(status, 200, f"workbench/drafts failed: {body!r}")
        for key in ("ok", "drafts", "lyra_available", "capcut_drafts_dir"):
            self.assertIn(key, body, f"workbench/drafts missing contract key {key!r}")
        self.assertTrue(body["ok"])
        self.assertIsInstance(body["drafts"], list)
        self.assertIsInstance(body["lyra_available"], bool)
        self.assertIsInstance(body["capcut_drafts_dir"], str)

    def test_f5_workbench_drafts_responds_under_500ms_on_isolated_store(self) -> None:
        # Warm once, then assert fast response
        _HARNESS.client.get_json(
            "/api/editor/workbench/drafts",
            params={"project_root": str(_HARNESS.project_root)},
        )
        t0 = time.perf_counter()
        status, _, body = _HARNESS.client.get_json(
            "/api/editor/workbench/drafts",
            params={"project_root": str(_HARNESS.project_root)},
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertEqual(status, 200)
        self.assertTrue(body.get("ok"))
        self.assertLess(
            elapsed_ms,
            500.0,
            f"GET /api/editor/workbench/drafts took {elapsed_ms:.1f}ms (budget < 500ms)",
        )

    def test_f5_workbench_get_draft_returns_editable_tracks_and_segments(self) -> None:
        draft_key, _ = _get_or_open_workbench_draft_key()
        status, _, body = _HARNESS.client.get_json(
            "/api/editor/workbench/draft",
            params={"draft_key": draft_key, "project_root": str(_HARNESS.project_root)},
        )
        self.assertEqual(status, 200, f"workbench/draft failed: {body!r}")
        self.assertTrue(body.get("ok"))
        draft = body.get("draft") or {}
        tracks = draft.get("tracks") or []
        self.assertGreaterEqual(len(tracks), 2)
        track_types = {t.get("type") for t in tracks}
        self.assertIn("video", track_types)
        self.assertIn("audio", track_types)
        for trk in tracks:
            for seg in trk.get("segments") or []:
                self.assertTrue(seg.get("id"))
                self.assertGreater(float(seg.get("end", 0)), float(seg.get("start", 0)))

    def test_f5_workbench_save_synchronizes_draft_content_and_passes_lint(self) -> None:
        draft_key, draft_dir = _get_or_open_workbench_draft_key()
        _, _, get_body = _HARNESS.client.get_json(
            "/api/editor/workbench/draft",
            params={"draft_key": draft_key, "project_root": str(_HARNESS.project_root)},
        )
        wb_draft = get_body["draft"]
        vid_trk = next((t for t in wb_draft["tracks"] if t.get("type") == "video" and t.get("segments")), None)
        self.assertIsNotNone(vid_trk)
        vid_trk["segments"][0]["opacity"] = 92

        st_save, _, save_body = _HARNESS.client.post_json(
            "/api/editor/workbench/save",
            {"draft_key": draft_key, "draft": wb_draft, "reason": "F5 save test"},
        )
        self.assertEqual(st_save, 200, f"workbench/save failed: {save_body!r}")
        self.assertTrue(save_body.get("ok"))

        target_dir = Path(str(save_body.get("working_dir") or draft_dir))
        _, content, _, _ = DraftInspector.resolve_draft(target_dir)
        main_trk = next(
            (t for t in content.get("tracks") or [] if t.get("type") == "video" and t.get("segments")),
            {},
        )
        alpha = float(((main_trk.get("segments") or [{}])[0].get("clip") or {}).get("alpha", 1.0))
        self.assertAlmostEqual(alpha, 0.92, places=2)

        st_lint, _, lint_body = _HARNESS.client.post_json(
            "/api/editor/workbench/action",
            {"action": "lint", "draft_key": draft_key, "draft": wb_draft},
        )
        self.assertEqual(st_lint, 200, f"workbench lint failed: {lint_body!r}")
        self.assertTrue(lint_body.get("ok"))

    def test_f5_workbench_action_speed_sync_auto_ducking_and_lint(self) -> None:
        draft_key, _ = _get_or_open_workbench_draft_key()
        _, _, get_body = _HARNESS.client.get_json(
            "/api/editor/workbench/draft",
            params={"draft_key": draft_key, "project_root": str(_HARNESS.project_root)},
        )
        wb_draft = get_body["draft"]
        aud_trk = next((t for t in wb_draft["tracks"] if t.get("type") == "audio" and t.get("segments")), None)
        self.assertIsNotNone(aud_trk)
        aud_seg = aud_trk["segments"][0]

        st_sp, _, sp_body = _HARNESS.client.post_json(
            "/api/editor/workbench/action",
            {
                "action": "speed_sync",
                "draft_key": draft_key,
                "draft": wb_draft,
                "track_id": aud_trk["id"],
                "seg_id": aud_seg["id"],
                "speed": 1.1,
            },
        )
        self.assertEqual(st_sp, 200, f"speed_sync failed: {sp_body!r}")
        self.assertTrue(sp_body.get("ok"))
        self.assertIn("draft", sp_body)

        st_dk, _, dk_body = _HARNESS.client.post_json(
            "/api/editor/workbench/action",
            {"action": "auto_ducking", "draft_key": draft_key, "draft": sp_body["draft"]},
        )
        self.assertEqual(st_dk, 200, f"auto_ducking failed: {dk_body!r}")
        self.assertTrue(dk_body.get("ok"))

        st_ln, _, ln_body = _HARNESS.client.post_json(
            "/api/editor/workbench/action",
            {"action": "lint", "draft_key": draft_key, "draft": dk_body["draft"]},
        )
        self.assertEqual(st_ln, 200, f"lint failed: {ln_body!r}")
        self.assertIn("ok", ln_body)


# ===========================================================================
# F6: Dead Backend Code & Pilot Hardcode Cleanup (5 tests)
# ===========================================================================


class TestF6DeadCodeAndPilotCleanup(unittest.TestCase):
    DEAD_MODULES = (
        REPO_ROOT / "core" / "jewelry" / "broll_cluster.py",
        REPO_ROOT / "core" / "jewelry" / "broll_composition.py",
        REPO_ROOT / "core" / "jewelry" / "scene_library.py",
    )

    def test_f6_dead_orphaned_modules_removed(self) -> None:
        remaining = [str(p.relative_to(REPO_ROOT)) for p in self.DEAD_MODULES if p.exists()]
        self.assertEqual(
            remaining,
            [],
            f"Dead orphaned modules still exist in core/jewelry: {remaining}",
        )

    def test_f6_health_runtime_state_and_settings_full_work_without_regression(self) -> None:
        client = _HARNESS.client
        for path in ("/api/health", "/api/runtime", "/api/settings/full"):
            st, _, body = client.get_json(path)
            self.assertEqual(st, 200, f"GET {path} returned {st}: {body!r}")
            self.assertTrue(body.get("ok"), f"GET {path} ok != True: {body!r}")

        st_state, _, state_body = client.get_json(
            "/api/state", params={"project_root": str(_HARNESS.project_root)}
        )
        self.assertEqual(st_state, 200, f"GET /api/state failed: {state_body!r}")
        self.assertTrue(state_body.get("ok"))

    def test_f6_settings_save_persists_clean_configuration(self) -> None:
        client = _HARNESS.client
        st_full, _, full_body = client.get_json("/api/settings/full")
        self.assertEqual(st_full, 200)
        orig_cfg = copy.deepcopy(full_body["configuration"])
        orig_ver = int(orig_cfg.get("version") or 0)

        def _restore_settings() -> None:
            st_cur, _, cur_body = client.get_json("/api/settings/full")
            if st_cur != 200 or not isinstance(cur_body, dict) or "configuration" not in cur_body:
                return
            cur_ver = int(cur_body["configuration"].get("version") or 0)
            if cur_ver == orig_ver:
                return
            restore_cfg = copy.deepcopy(orig_cfg)
            restore_cfg["version"] = cur_ver
            client.post_json(
                "/api/settings/save",
                {"configuration": restore_cfg, "expected_version": cur_ver},
            )

        self.addCleanup(_restore_settings)

        cfg = copy.deepcopy(orig_cfg)
        prev_target, new_target = mutate_pacing_target_within_bounds(cfg)
        self.assertNotAlmostEqual(new_target, prev_target, places=2)

        st_save, _, save_body = client.post_json(
            "/api/settings/save",
            {"configuration": cfg, "expected_version": orig_ver},
        )
        self.assertEqual(st_save, 200, f"settings/save failed: {save_body!r}")
        self.assertTrue(save_body.get("ok"))

        _, _, after = client.get_json("/api/settings/full")
        self.assertAlmostEqual(
            float(after["configuration"]["automation"]["pacing"]["target_seconds"]),
            new_target,
            places=2,
        )

    def test_f6_build_preflight_returns_confirmation_key(self) -> None:
        client = _HARNESS.client
        voice_path = _FIXTURES["voice_continuous"]
        _, _, up_aud = client.upload_file(voice_path)
        _, _, sub = client.post_json(
            "/api/content/submit-single",
            {
                "project_root": str(_HARNESS.project_root),
                "script": "Kịch bản kiểm tra preflight sau tối ưu.",
                "title": "F6 Preflight Test",
                "audio_path": up_aud["staged_path"],
                "request_id": uuid4().hex,
            },
        )
        cid = sub["result"]["content_id"]
        shash = sub["result"]["script_hash"]
        _, _, sku = client.post_json(
            "/api/editor/quick-create-sku",
            {
                "project_root": str(_HARNESS.project_root),
                "product_name": "F6 Ring",
                "sku_code": "ID_06",
                "content_id": cid,
            },
        )
        sku_id = sku["created_sku"]["sku_id"]
        bp = _FIXTURES["broll_portrait_1"]
        _, _, up_vid = client.upload_file(bp)
        client.post_json(
            "/api/editor/submit-broll",
            {
                "project_root": str(_HARNESS.project_root),
                "sku_id": sku_id,
                "files": [up_vid["staged_path"]],
                "upload_mode": "cluster",
            },
        )
        client.post_json(
            "/api/editor/product-scope/intent",
            {
                "project_root": str(_HARNESS.project_root),
                "content_id": cid,
                "script_hash": shash,
                "expected_revision": 0,
                "confirmed": True,
                "intent": {
                    "mode": "single",
                    "primary_sku_id": sku_id,
                    "allowed_sku_ids": [sku_id],
                    "source_hashes": [_sha256_file(bp)],
                },
            },
        )
        day_str = datetime.now(LOCAL_TZ).date().isoformat()
        st_pre, _, pre_body = client.post_json(
            "/api/editor/build/preflight",
            {
                "project_root": str(_HARNESS.project_root),
                "production_date": day_str,
                "content_ids": [cid],
                "strict_sku_match": True,
            },
        )
        self.assertEqual(st_pre, 200, f"preflight failed: {pre_body!r}")
        self.assertTrue(pre_body.get("ok"))
        self.assertTrue(pre_body.get("confirmation_key"))

    def test_f6_api_responses_free_of_pilot_lockin_strings(self) -> None:
        client = _HARNESS.client
        forbidden = ("local_trnas_tri_980", "cnt_bnq_01", "cnt_manao_02", "143203")
        endpoints = (
            ("/api/health", None),
            ("/api/runtime", None),
            ("/api/settings/full", None),
            ("/api/state", {"project_root": str(_HARNESS.project_root)}),
            ("/api/editor/workbench/drafts", {"project_root": str(_HARNESS.project_root)}),
        )
        for path, params in endpoints:
            st, _, body = client.get_json(path, params=params)
            self.assertEqual(st, 200, f"{path} failed: {body!r}")
            serialized = str(body)
            for needle in forbidden:
                self.assertNotIn(
                    needle,
                    serialized,
                    f"Pilot lock-in string {needle!r} leaked in {path}",
                )


if __name__ == "__main__":
    unittest.main()
