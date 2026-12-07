"""Tier 1 E2E Tests: 8-Goal Pipeline, Baseline Report, Built-in Skills, and Ref-Draft Non-Hardcoding (F1, F2, F9, F11)."""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path
from uuid import uuid4

from tests.e2e.helpers import (
    REPO_ROOT,
    DraftInspector,
    MediaFixtureFactory,
    SunnyE2EServerHarness,
    _find_ffprobe,
)

_HARNESS: SunnyE2EServerHarness | None = None
_FIXTURES: dict[str, Path] = {}
_SHARED_BUILD: dict | None = None


def setUpModule() -> None:
    global _HARNESS, _FIXTURES, _SHARED_BUILD
    harness = SunnyE2EServerHarness(client_timeout=30.0)
    harness.start()
    try:
        harness.ensure_project_catalog()
        factory = MediaFixtureFactory(harness.fixtures_dir)
        fixtures = {
            "voice_with_silence": factory.create_voice_with_silence(),
            "broll_portrait_1": factory.create_broll_portrait("broll_p1.mp4", color="navy", duration=3.0),
            "broll_portrait_2": factory.create_broll_portrait("broll_p2.mp4", color="darkgreen", duration=3.0),
            "broll_rotated": factory.create_broll_rotated("broll_rot.mov", color="teal", duration=3.0),
            "sfx_pop": factory.create_sfx_pop("sfx_pop.mp3", duration=0.4),
        }
        voice_info = fixtures["voice_with_silence"]
        voice_path = voice_info.get("mp3") or voice_info["wav"]
        shared_build = harness.client.run_full_build_flow(
            audio_path=voice_path,
            script_text=(
                "Vòng ngọc cẩm thạch tự nhiên sáng bóng sang trọng. "
                "Thiết kế tinh xảo tôn da tay quý phái mỗi ngày."
            ),
            broll_paths=[
                fixtures["broll_portrait_1"],
                fixtures["broll_portrait_2"],
                fixtures["broll_rotated"],
            ],
            title="Tier1 E2E Jewelry 8-Goal Build",
            sku_name="Vong Cam Thach E2E",
            sku_code="ID_01",
            poll_timeout=120.0,
        )
    except Exception:
        harness.stop()
        raise
    _HARNESS = harness
    _FIXTURES = fixtures
    _SHARED_BUILD = shared_build


def tearDownModule() -> None:
    global _HARNESS, _FIXTURES, _SHARED_BUILD
    _SHARED_BUILD = None
    _FIXTURES = {}
    if _HARNESS is not None:
        _HARNESS.stop()
        _HARNESS = None


def _require_draft_dir() -> Path:
    assert _SHARED_BUILD is not None, "Shared E2E build did not run"
    draft_dir = str(_SHARED_BUILD.get("draft_dir") or "").strip()
    assert draft_dir, f"Build did not produce a draft_dir; task={_SHARED_BUILD.get('task')!r}"
    p = Path(draft_dir)
    assert p.is_dir(), f"Draft directory missing on disk: {p}"
    return p


# ===========================================================================
# F1: R1 Clip Build & Core 8-Step Flow (6 tests)
# ===========================================================================


class TestF1PipelineCoreBuild(unittest.TestCase):
    def test_f1_upload_audio_and_submit_single(self) -> None:
        client = _HARNESS.client
        voice_info = _FIXTURES["voice_with_silence"]
        voice_path = voice_info.get("mp3") or voice_info["wav"]

        up_status, _, up_body = client.upload_file(voice_path)
        self.assertEqual(up_status, 200, f"upload-file failed: {up_body!r}")
        self.assertTrue(up_body.get("ok"))
        staged = up_body.get("staged_path") or ""
        self.assertTrue(staged, "staged_path missing from /api/upload-file response")

        sub_status, _, sub_body = client.post_json(
            "/api/content/submit-single",
            {
                "project_root": str(_HARNESS.project_root),
                "script": "Kịch bản kiểm thử upload audio đơn lẻ cho vòng ngọc.",
                "title": "F1 Upload Single Audio",
                "audio_path": staged,
                "request_id": uuid4().hex,
            },
        )
        self.assertEqual(sub_status, 200, f"submit-single failed: {sub_body!r}")
        self.assertTrue(sub_body.get("ok"))
        result = sub_body.get("result") or {}
        self.assertTrue(result.get("content_id"))
        self.assertTrue(result.get("script_hash"))

    def test_f1_attach_audio_to_existing_content(self) -> None:
        client = _HARNESS.client
        sub_status, _, sub_body = client.post_json(
            "/api/content/submit-single",
            {
                "project_root": str(_HARNESS.project_root),
                "script": "Kịch bản gắn audio sau khi đã tạo nội dung.",
                "title": "F1 Script Before Audio",
                "request_id": uuid4().hex,
            },
        )
        self.assertEqual(sub_status, 200, f"submit-single without audio failed: {sub_body!r}")
        content_id = (sub_body.get("result") or {}).get("content_id")
        self.assertTrue(content_id)

        voice_info = _FIXTURES["voice_with_silence"]
        voice_path = voice_info.get("mp3") or voice_info["wav"]
        up_status, _, up_body = client.upload_file(voice_path)
        self.assertEqual(up_status, 200)

        att_status, _, att_body = client.post_json(
            "/api/content/attach-audio",
            {
                "project_root": str(_HARNESS.project_root),
                "content_id": content_id,
                "audio_path": up_body["staged_path"],
            },
        )
        self.assertEqual(att_status, 200, f"attach-audio failed: {att_body!r}")
        self.assertTrue(att_body.get("ok"))

    def test_f1_full_build_creates_draft_content_meta_and_project_json(self) -> None:
        self.assertIn(
            (_SHARED_BUILD["task"] or {}).get("status"),
            {"success", "partial"},
            f"Build failed: {_SHARED_BUILD['task']!r}",
        )
        draft_dir = _require_draft_dir()
        content_path, content, meta, project_json = DraftInspector.resolve_draft(draft_dir)
        self.assertTrue(content_path.is_file())
        self.assertIsInstance(content.get("tracks"), list)
        self.assertGreater(len(content.get("tracks") or []), 0)
        self.assertTrue((draft_dir / "draft_meta_info.json").is_file())
        self.assertTrue(meta.get("draft_id"))
        self.assertTrue((draft_dir / "Timelines" / "project.json").is_file())
        self.assertTrue(project_json.get("main_timeline_id"))

    def test_f1_goal1_voice_audio_linked_on_disk(self) -> None:
        draft_dir = _require_draft_dir()
        res = DraftInspector.assert_goal1_audio_linked(draft_dir, min_segments=1)
        self.assertGreater(res["duration_us"], 0)
        self.assertGreaterEqual(res["voice_segments"], 1)
        self.assertGreaterEqual(len(res["linked_files"]), 1)

    def test_f1_goal2_silence_cut_trims_voice_with_silence(self) -> None:
        draft_dir = _require_draft_dir()
        # Synthetic voice_with_silence has ~5.0s total (2.0s spoken + 1.8s silence + 1.2s spoken -> ~3.2s active)
        res = DraftInspector.assert_goal2_silence_cut(
            draft_dir,
            raw_audio_duration_us=5_000_000,
            require_silence_trimmed=True,
        )
        self.assertLess(res["total_source_us"], 4_800_000)

    def test_f1_goal3_subtitles_non_empty_and_styled(self) -> None:
        draft_dir = _require_draft_dir()
        g3 = DraftInspector.assert_goal3_subtitles(draft_dir)
        self.assertGreaterEqual(g3["subtitle_count"], 1)

    def test_f1_goal4_transitions_and_goal7_broll_portrait(self) -> None:
        draft_dir = _require_draft_dir()
        g4 = DraftInspector.assert_goal4_transitions(draft_dir, require_if_multi_clip=True)
        self.assertGreaterEqual(g4["transition_count"], 1)

        g7 = DraftInspector.assert_goal7_broll_portrait(draft_dir, check_media_exists=True)
        self.assertEqual(g7["canvas"], {"width": 1080, "height": 1920})
        self.assertEqual(g7["fps"], 30.0)
        self.assertGreaterEqual(g7["broll_segments"], 2)


# ===========================================================================
# F2: R1 Baseline Evaluation Report (5 tests)
# ===========================================================================


class TestF2BaselineEvaluationReport(unittest.TestCase):
    EVAL_MD = REPO_ROOT / "reports" / "baseline_r1_evaluation.md"
    METRICS_JSON = REPO_ROOT / "reports" / "baseline_metrics.json"

    def test_f2_baseline_evaluation_markdown_exists_and_nonempty(self) -> None:
        self.assertTrue(
            self.EVAL_MD.is_file(),
            f"Missing baseline evaluation report: {self.EVAL_MD}",
        )
        text = self.EVAL_MD.read_text(encoding="utf-8")
        self.assertGreater(len(text.strip()), 200, "baseline_r1_evaluation.md is unexpectedly sparse")

    def test_f2_baseline_metrics_json_valid_schema(self) -> None:
        self.assertTrue(
            self.METRICS_JSON.is_file(),
            f"Missing baseline metrics JSON: {self.METRICS_JSON}",
        )
        data = json.loads(self.METRICS_JSON.read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict)
        self.assertTrue(
            any(k in data for k in ("stages", "timings_ms", "stage_timings_ms", "stages_ms")),
            f"baseline_metrics.json missing stage timing object; keys={list(data.keys())}",
        )

    def test_f2_baseline_metrics_contains_per_stage_ms_timings(self) -> None:
        self.assertTrue(self.METRICS_JSON.is_file(), f"Missing {self.METRICS_JSON}")
        data = json.loads(self.METRICS_JSON.read_text(encoding="utf-8"))
        stages = (
            data.get("stages")
            or data.get("timings_ms")
            or data.get("stage_timings_ms")
            or data.get("stages_ms")
        )
        self.assertTrue(isinstance(stages, (dict, list)) and len(stages) >= 3)
        if isinstance(stages, dict):
            values = list(stages.values())
            numeric = [
                v.get("duration_ms", v.get("ms", 0)) if isinstance(v, dict) else v
                for v in values
            ]
        else:
            numeric = [
                s.get("duration_ms", s.get("ms", 0))
                for s in stages
                if isinstance(s, dict)
            ]
        self.assertTrue(
            any(isinstance(x, (int, float)) and x > 0 for x in numeric),
            f"Expected positive millisecond timings in {stages!r}",
        )

    def test_f2_baseline_evaluation_documents_bottleneck_analysis(self) -> None:
        self.assertTrue(self.EVAL_MD.is_file(), f"Missing {self.EVAL_MD}")
        text = self.EVAL_MD.read_text(encoding="utf-8").casefold()
        self.assertTrue(
            any(kw in text for kw in ("bottleneck", "điểm nghẽn", "chậm", "latency", "ffmpeg", "ffprobe")),
            "baseline_r1_evaluation.md must document empirical bottleneck analysis",
        )

    def test_f2_baseline_evaluation_documents_8goal_gap_summary(self) -> None:
        self.assertTrue(self.EVAL_MD.is_file(), f"Missing {self.EVAL_MD}")
        text = self.EVAL_MD.read_text(encoding="utf-8").casefold()
        required_topics = (
            ("sfx", "âm thanh"),
            ("text", "phụ đề", "caption"),
            ("color", "màu", "skin", "da"),
            ("transition", "chuyển cảnh"),
        )
        matched = sum(1 for group in required_topics if any(tok in text for tok in group))
        self.assertGreaterEqual(
            matched,
            3,
            "baseline_r1_evaluation.md must summarize the 8-goal baseline gaps (SFX, text effects, color/skin, transitions)",
        )


# ===========================================================================
# F9: Complete 8-Step Built-in Skills & Workbench Write-back (5 tests)
# ===========================================================================


class TestF9BuiltinSkillsAndWriteback(unittest.TestCase):
    EXPECTED_BUILTIN_SKILLS = (
        "auto_sfx",
        "text_effect_pack",
        "animation_pack",
        "adaptive_color_skin",
    )

    def test_f9_builtin_skills_active_in_skills_api(self) -> None:
        status, _, body = _HARNESS.client.get_json("/api/editor/skills")
        self.assertEqual(status, 200, f"/api/editor/skills returned HTTP {status}: {body!r}")
        skills = body.get("skills") if isinstance(body, dict) else body
        self.assertIsInstance(skills, list)
        by_id = {str(s.get("id")): s for s in skills if isinstance(s, dict)}
        for sid in self.EXPECTED_BUILTIN_SKILLS:
            self.assertIn(sid, by_id, f"Built-in skill {sid!r} missing from /api/editor/skills")
            self.assertTrue(by_id[sid].get("enabled"), f"Built-in skill {sid!r} is not enabled")

    def test_f9_goal5_sfx_track_and_disk_media_valid(self) -> None:
        draft_dir = _require_draft_dir()
        res = DraftInspector.assert_goal5_sfx(draft_dir)
        self.assertGreaterEqual(res["sfx_count"], 1)

    def test_f9_goal6_rich_text_effects_and_keyword_highlights(self) -> None:
        draft_dir = _require_draft_dir()
        res = DraftInspector.assert_goal6_text_effects(
            draft_dir, require_native_effect_or_anim=True
        )
        native_hits = (
            res["text_effect"]
            + res["text_glow"]
            + res["text_bubble"]
            + res["text_animation"]
        )
        self.assertGreaterEqual(native_hits, 1)

    def test_f9_goal8_auto_skin_beauty_and_color_grading(self) -> None:
        draft_dir = _require_draft_dir()
        res = DraftInspector.assert_goal8_auto_skin_color(draft_dir)
        self.assertGreaterEqual(res["skin_figure_count"], 1)
        self.assertGreaterEqual(res["makeup_root_count"], 1)
        self.assertGreaterEqual(res["beauty_mat_flagged"], 1)
        self.assertGreaterEqual(res["active_color_segments"], 1)

    def test_f9_workbench_to_capcut_writes_back_color_hsl_skin_sfx_and_text_effects(self) -> None:
        # Exercise workbench_to_capcut via /api/editor/workbench/save on a copy/draft
        draft_dir = _require_draft_dir()
        client = _HARNESS.client

        # Ensure draft is accessible in workbench (either discovered or opened externally)
        st_list, _, list_body = client.get_json(
            "/api/editor/workbench/drafts",
            params={"project_root": str(_HARNESS.project_root)},
        )
        self.assertEqual(st_list, 200, f"workbench/drafts failed: {list_body!r}")
        draft_key = ""
        for d in list_body.get("drafts") or []:
            if Path(str(d.get("draft_dir") or "")).resolve() == draft_dir.resolve():
                draft_key = str(d.get("draft_key") or d.get("job_id") or "")
                break
        if not draft_key:
            st_open, _, open_body = client.post_json(
                "/api/editor/workbench/open-external",
                {"path": str(draft_dir)},
            )
            self.assertEqual(st_open, 200, f"open-external failed: {open_body!r}")
            draft_key = str((open_body.get("draft") or {}).get("job_id") or open_body.get("draft_key") or "")
        self.assertTrue(draft_key, "Could not resolve workbench draft_key")

        st_get, _, get_body = client.get_json(
            "/api/editor/workbench/draft",
            params={"draft_key": draft_key, "project_root": str(_HARNESS.project_root)},
        )
        self.assertEqual(st_get, 200, f"workbench/draft failed: {get_body!r}")
        wb_draft = get_body["draft"]

        # Mutate video segment color/HSL/skin, text segment effect/glow/bubble, and ensure SFX track segment exists
        vid_trk = next((t for t in wb_draft["tracks"] if t.get("type") == "video" and t.get("segments")), None)
        self.assertIsNotNone(vid_trk)
        vseg = vid_trk["segments"][0]
        vseg["color"] = {**dict(vseg.get("color") or {}), "brightness": 12.0, "contrast": 14.0, "sat": 10.0}
        vseg["hsl"] = {**dict(vseg.get("hsl") or {}), "orange": [4, 15, 8]}
        vseg["skin"] = {**dict(vseg.get("skin") or {}), "smooth": 45.0, "whiten": 22.0, "brighten": 18.0}

        txt_trk = next((t for t in wb_draft["tracks"] if t.get("type") == "text" and t.get("segments")), None)
        self.assertIsNotNone(txt_trk)
        tseg = txt_trk["segments"][0]
        tseg["text_effect"] = {"enabled": True, "effect_id": "7077867948011719937", "resource_id": "7077867948011719937"}
        tseg["glow"] = {"enabled": True, "color": "#ffd700", "intensity": 0.6}

        st_save, _, save_body = client.post_json(
            "/api/editor/workbench/save",
            {"draft_key": draft_key, "draft": wb_draft, "reason": "F9 writeback verification"},
        )
        self.assertEqual(st_save, 200, f"workbench/save failed: {save_body!r}")
        self.assertTrue(save_body.get("ok"))

        saved_dir = Path(str(wb_draft.get("draft_dir") or draft_dir))
        if (save_body.get("working_dir")):
            saved_dir = Path(save_body["working_dir"])
        _, saved_content, _, _ = DraftInspector.resolve_draft(saved_dir)

        from pyJianYingDraft import color_adjustment

        readback = color_adjustment.read_color_adjustments(saved_content)
        has_written_color = any(
            abs(float((item.get("basic_color") or {}).get("brightness", {}).get("ui_slider_value") or 0.0) - 12.0) < 2.0
            or any(bool(ch.get("is_active")) for ch in (item.get("hsl_channels") or {}).values())
            for item in (readback.get("segments") or [])
        )
        self.assertTrue(
            has_written_color,
            f"workbench_to_capcut did not persist Basic Color / HSL back to draft_content.json: {readback!r}",
        )
        DraftInspector.assert_goal8_auto_skin_color(saved_dir)
        DraftInspector.assert_goal6_text_effects(saved_dir, require_native_effect_or_anim=True)
        DraftInspector.assert_goal5_sfx(saved_dir)


# ===========================================================================
# F11: E2E Suite Self-Integrity & Non-Hardcoding Guards (5 tests)
# ===========================================================================


class TestF11NonHardcodingAndIntegrity(unittest.TestCase):
    def test_f11_source_scan_has_zero_reference_draft_hardcoding(self) -> None:
        res = DraftInspector.assert_reference_draft_not_hardcoded(
            repo_root=REPO_ROOT, check_source=True, check_draft=False
        )
        self.assertEqual(res["source_hits"], [])

    def test_f11_preferences_native_template_not_reference_draft(self) -> None:
        status, _, body = _HARNESS.client.get_json("/api/settings/full")
        self.assertEqual(status, 200, f"/api/settings/full failed: {body!r}")
        prefs = body.get("preferences") or {}
        tpl = str(prefs.get("native_template") or "")
        self.assertNotIn("143203", tpl)
        self.assertNotIn("độ cứng của vòng đá", tpl.casefold())

    def test_f11_generated_draft_independent_of_reference_draft(self) -> None:
        draft_dir = _require_draft_dir()
        res = DraftInspector.assert_reference_draft_not_hardcoded(
            draft_dir=draft_dir, check_source=False, check_draft=True
        )
        self.assertEqual(res["draft_hits"], [])
        _, _, meta, _ = DraftInspector.resolve_draft(draft_dir)
        self.assertNotEqual(
            str(meta.get("draft_id") or ""),
            "A385B3CF-9821-40ae-8C79-AF41BEED9AD9",
        )
        self.assertNotIn("143203", draft_dir.name)

    def test_f11_build_duration_is_input_sensitive_not_63s_fixed(self) -> None:
        draft_dir = _require_draft_dir()
        _, content, _, _ = DraftInspector.resolve_draft(draft_dir)
        dur_us = int(content.get("duration") or 0)
        # 5s synthetic voice with silence should build to ~3.0s-5.5s, never hardcoded ~63s
        self.assertGreater(dur_us, 1_000_000)
        self.assertLess(dur_us, 10_000_000, f"Draft duration {dur_us}us looks hardcoded/bloated")
        self.assertNotAlmostEqual(dur_us / 1_000_000.0, 63.0, delta=3.0)

    def test_f11_media_fixture_factory_produces_rotated_mov_and_silence_mp3(self) -> None:
        rot_mov = _FIXTURES["broll_rotated"]
        self.assertTrue(rot_mov.is_file() and rot_mov.stat().st_size > 0)
        ffprobe = _find_ffprobe()
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_streams",
                "-of",
                "json",
                str(rot_mov),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=20,
        )
        streams = json.loads(proc.stdout).get("streams") or []
        self.assertEqual(len(streams), 1)
        s0 = streams[0]
        self.assertEqual(int(s0.get("width") or 0), 1920)
        self.assertEqual(int(s0.get("height") or 0), 1080)
        rotations = [s0.get("tags", {}).get("rotate")] + [
            sd.get("rotation") for sd in (s0.get("side_data_list") or [])
        ]
        self.assertTrue(
            any(r is not None and abs(abs(float(r)) - 90.0) < 1.0 for r in rotations),
            f"Expected +-90 deg rotation metadata in {rotations!r}",
        )

        voice_info = _FIXTURES["voice_with_silence"]
        voice_file = voice_info.get("mp3") or voice_info["wav"]
        self.assertTrue(voice_file.is_file() and voice_file.stat().st_size > 0)
        aprobe = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_format",
                "-of",
                "json",
                str(voice_file),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=20,
        )
        adur = float((json.loads(aprobe.stdout).get("format") or {}).get("duration") or 0)
        self.assertGreater(adur, 4.5)
        self.assertLess(adur, 5.5)


if __name__ == "__main__":
    unittest.main()
