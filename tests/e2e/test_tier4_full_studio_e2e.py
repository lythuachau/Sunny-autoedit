"""Tier 4: Real-world full-studio application E2E scenarios for Sunny Editor Studio."""

from __future__ import annotations

import contextlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any
from uuid import uuid4

from tests.e2e.helpers import (
    REPO_ROOT,
    DraftInspector,
    EnvSafetyGuard,
    MediaFixtureFactory,
    SunnyE2EServerHarness,
)

_HARNESS: SunnyE2EServerHarness | None = None
_FIXTURES_TMP: tempfile.TemporaryDirectory[str] | None = None
_FIXTURES: dict[str, Path] = {}


def setUpModule() -> None:
    global _HARNESS, _FIXTURES_TMP, _FIXTURES
    harness = SunnyE2EServerHarness(client_timeout=45.0).start()
    fixtures_tmp: tempfile.TemporaryDirectory[str] | None = None
    try:
        harness.ensure_project_catalog()
        fixtures_tmp = tempfile.TemporaryDirectory(prefix="sunny_t4_fix_")
        factory = MediaFixtureFactory(fixtures_tmp.name)
        fixtures = factory.create_all_standard_fixtures()
    except Exception:
        if fixtures_tmp is not None:
            fixtures_tmp.cleanup()
        harness.stop()
        raise
    _HARNESS = harness
    _FIXTURES_TMP = fixtures_tmp
    _FIXTURES = fixtures


def tearDownModule() -> None:
    global _HARNESS, _FIXTURES_TMP, _FIXTURES
    _FIXTURES = {}
    if _HARNESS is not None:
        _HARNESS.stop()
        _HARNESS = None
    if _FIXTURES_TMP is not None:
        _FIXTURES_TMP.cleanup()
        _FIXTURES_TMP = None


def _client():
    if _HARNESS is None or _HARNESS.client is None:
        raise RuntimeError("Tier 4 E2E harness is not initialized")
    return _HARNESS.client


def _cleanup_registered_skill(client: Any, skill_id: str) -> None:
    with contextlib.suppress(OSError):
        client.post_json(
            "/api/editor/skills/toggle",
            {"skill_id": skill_id, "enabled": False},
        )
    with contextlib.suppress(OSError):
        client.post_json(
            "/api/editor/skills/unregister",
            {"skill_id": skill_id},
        )


class TestTier4FullStudioE2E(unittest.TestCase):
    """End-to-end opaque-box application scenarios covering R1-R5."""

    def test_scenario_01_full_8step_synthetic_clip_build(self) -> None:
        client = _client()
        build = client.run_full_build_flow(
            _FIXTURES["voice_with_silence"],
            "Vòng ngọc cẩm thạch tự nhiên sáng bóng sang trọng tôn da tay",
            [
                _FIXTURES["broll_portrait_1"],
                _FIXTURES["broll_rotated"],
                _FIXTURES["broll_portrait_2"],
            ],
            title="Scenario 01 Synthetic 8-Step",
            sku_name="Vong Cam Thach",
            sku_code="",
            poll_timeout=90.0,
        )
        self.assertEqual(build["task"].get("status"), "success", f"Build failed: {build['task']!r}")
        draft_dir = Path(build["draft_dir"])
        self.assertTrue(draft_dir.is_dir(), f"Draft dir missing: {draft_dir}")
        self.assertTrue((draft_dir / "draft_meta_info.json").is_file())

        goals = DraftInspector.assert_all_8_goals(
            draft_dir,
            expected_audio_name="voice_with_silence",
            raw_audio_duration_us=5_000_000,
            require_silence_trimmed=True,
            require_transitions_if_multi=True,
            require_native_text_effect=True,
        )
        self.assertGreaterEqual(goals["goal4"]["transition_count"], 1)
        self.assertGreaterEqual(goals["goal5"]["sfx_count"], 1)
        self.assertEqual(goals["goal7"]["canvas"], {"width": 1080, "height": 1920})
        self.assertGreaterEqual(goals["goal8"]["active_color_segments"], 1)

        DraftInspector.assert_reference_draft_not_hardcoded(
            draft_dir,
            repo_root=REPO_ROOT,
            check_source=True,
            check_draft=True,
        )

    def test_scenario_02_external_skill_plugin_e2e(self) -> None:
        client = _client()
        tmp_skill_root = Path(tempfile.mkdtemp(prefix="sunny_t4_ext_skill_"))
        self.addCleanup(lambda: shutil.rmtree(tmp_skill_root, ignore_errors=True))

        skill_id = f"t4_anim_plugin_{uuid4().hex[:6]}"
        skill_dir = tmp_skill_root / skill_id
        skill_dir.mkdir(parents=True, exist_ok=True)
        manifest = {
            "id": skill_id,
            "name": "Tier4 External Animation Plugin",
            "version": "1.0.0",
            "hooks": ["apply_draft", "workbench_action"],
            "entrypoint": "plugin_main.py:apply_animation_skill",
            "requires_ai": False,
            "params_schema": {
                "type": "object",
                "properties": {
                    "zoom_scale": {"type": "number", "default": 1.08},
                    "tag": {"type": "string", "default": "t4_plugin"},
                },
            },
        }
        (skill_dir / "skill.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (skill_dir / "plugin_main.py").write_text(
            f'''"""External animation/editing skill plugin for Tier 4 E2E."""

from __future__ import annotations


def apply_animation_skill(context: dict, params: dict | None = None) -> dict:
    cfg = dict(params or {{}})
    zoom_scale = float(cfg.get("zoom_scale", 1.08))
    tag = str(cfg.get("tag", "t4_plugin"))
    out = dict(context)
    draft = dict(out.get("draft") or {{}})
    op_log = list(draft.get("op_log") or [])
    op_log.append(f"[Skill:{{{skill_id!r}}}] zoom={{zoom_scale}} tag={{tag}}")
    draft["op_log"] = op_log
    for trk in draft.get("tracks") or []:
        if trk.get("type") == "video" and trk.get("segments"):
            seg0 = dict(trk["segments"][0])
            seg0["scale"] = round(zoom_scale * 100.0, 1)
            trk["segments"][0] = seg0
            break
    out["draft"] = draft
    out["external_skill_applied"] = {skill_id!r}
    out["ok"] = True
    return out
''',
            encoding="utf-8",
        )

        # Register external skill
        self.addCleanup(_cleanup_registered_skill, client, skill_id)
        reg_s, _, reg_b = client.post_json(
            "/api/editor/skills/register",
            {"path": str(skill_dir), "enable": False},
        )
        self.assertEqual(reg_s, 200, f"skills/register failed: {reg_b!r}")
        self.assertTrue(reg_b.get("ok"))

        # List skills and confirm discovered
        list_s, _, list_b = client.get_json("/api/editor/skills")
        self.assertEqual(list_s, 200, f"GET /api/editor/skills failed: {list_b!r}")
        skills = list_b.get("skills") or list_b.get("items") or []
        found = next((s for s in skills if s.get("id") == skill_id), None)
        self.assertIsNotNone(found, f"Registered skill {skill_id!r} missing from /api/editor/skills: {skills!r}")

        # Toggle enabled
        tog_s, _, tog_b = client.post_json(
            "/api/editor/skills/toggle",
            {"skill_id": skill_id, "enabled": True},
        )
        self.assertEqual(tog_s, 200, f"skills/toggle failed: {tog_b!r}")
        self.assertTrue(tog_b.get("ok"))

        # Build a draft and apply the external skill hook
        build = client.run_full_build_flow(
            _FIXTURES["voice_continuous"],
            "Nhẫn vàng trắng đính đá lấp lánh tinh tế",
            [_FIXTURES["broll_portrait_1"], _FIXTURES["broll_portrait_2"]],
            title="Scenario 02 External Skill",
            sku_name="Nhan Skill",
            sku_code="",
            poll_timeout=90.0,
        )
        self.assertEqual(build["task"].get("status"), "success")

        wb_list_s, _, wb_list = client.get_json(
            "/api/editor/workbench/drafts",
            params={"project_root": build["project_root"], "date": build["production_date"]},
        )
        self.assertEqual(wb_list_s, 200)
        entry = next(
            row
            for row in (wb_list.get("drafts") or [])
            if row.get("content_id") == build["content_id"]
            or Path(str(row.get("draft_dir") or "")).name == Path(build["draft_dir"]).name
        )
        draft_key = entry["draft_key"]
        _, _, wb_res = client.get_json(
            "/api/editor/workbench/draft",
            params={"draft_key": draft_key},
        )
        wb_draft = wb_res["draft"]

        run_s, _, run_b = client.post_json(
            "/api/editor/skills/run",
            {
                "skill_id": skill_id,
                "hook": "workbench_action",
                "draft_id": draft_key,
                "draft": wb_draft,
                "params": {"zoom_scale": 1.12, "tag": "t4_verified"},
            },
        )
        self.assertEqual(run_s, 200, f"skills/run failed: {run_b!r}")
        self.assertTrue(run_b.get("ok"), f"skills/run returned ok=False: {run_b!r}")
        serialized = json.dumps(run_b, ensure_ascii=False)
        self.assertIn(skill_id, serialized)
        mutated_draft = run_b.get("draft") or (run_b.get("result") or {}).get("draft") or {}
        self.assertTrue(mutated_draft, "Skill run response must include mutated draft")
        v_trk = next(t for t in mutated_draft.get("tracks", []) if t.get("type") == "video")
        self.assertAlmostEqual(float(v_trk["segments"][0].get("scale", 0)), 112.0, places=1)

    def test_scenario_03_multi_model_ai_switching_and_probe(self) -> None:
        client = _client()
        st0_s, _, st0 = client.get_json("/api/editor/ai-connection/status")
        self.assertEqual(st0_s, 200, f"ai-connection/status failed: {st0!r}")
        orig_provider = str(st0.get("provider") or (st0.get("settings") or {}).get("provider") or "codex")

        self.addCleanup(
            lambda: client.post_json("/api/editor/ai-connection/settings", {"provider": orig_provider})
        )

        for provider in ("codex", "claude", "gemini", "openai"):
            set_s, _, set_b = client.post_json(
                "/api/editor/ai-connection/settings",
                {"provider": provider},
            )
            self.assertEqual(set_s, 200, f"Switch provider to {provider} failed: {set_b!r}")
            get_s, _, get_b = client.get_json("/api/editor/ai-connection/status")
            self.assertEqual(get_s, 200)
            active = get_b.get("provider") or (get_b.get("settings") or {}).get("provider")
            self.assertEqual(active, provider, f"Expected provider {provider}, got {get_b!r}")
            providers_map = get_b.get("providers") or {}
            for expected_p in ("codex", "claude", "gemini", "openai"):
                self.assertIn(expected_p, providers_map, f"providers map missing {expected_p}: {get_b!r}")

        # Switch back to active Codex login and run genuine probe-model + command
        codex_s, _, _ = client.post_json(
            "/api/editor/ai-connection/settings",
            {"provider": "codex"},
        )
        self.assertEqual(codex_s, 200)

        probe_s, _, probe_b = client.post_json(
            "/api/editor/ai-connection/probe-model",
            {"provider": "codex"},
            timeout=60.0,
        )
        self.assertEqual(probe_s, 200, f"probe-model failed: {probe_b!r}")
        self.assertEqual(probe_b.get("provider"), "codex", f"probe-model missing provider='codex': {probe_b!r}")
        self.assertIn("latency_ms", probe_b, f"probe-model missing latency_ms: {probe_b!r}")
        self.assertIn("model", probe_b, f"probe-model missing model: {probe_b!r}")
        self.assertTrue(probe_b.get("ok"), f"Codex probe-model failed: {probe_b!r}")

        cmd_s, _, cmd_b = client.post_json(
            "/api/editor/ai-connection/command",
            {"command": "Đề xuất nhịp cắt B-roll 1.2s phù hợp trang sức"},
            timeout=60.0,
        )
        self.assertEqual(cmd_s, 200, f"ai-connection/command failed: {cmd_b!r}")
        self.assertTrue(cmd_b.get("ok"), f"ai-connection/command returned ok=False: {cmd_b!r}")

    def test_scenario_04_workbench_post_build_edit_and_writeback(self) -> None:
        client = _client()
        build = client.run_full_build_flow(
            _FIXTURES["voice_with_silence"],
            "Lắc tay bạc thiết kế tối giản tôn cổ tay thon gọn",
            [_FIXTURES["broll_portrait_1"], _FIXTURES["broll_portrait_2"]],
            title="Scenario 04 Workbench Edit",
            sku_name="Lac Tay Bac",
            sku_code="",
            poll_timeout=90.0,
        )
        self.assertEqual(build["task"].get("status"), "success")

        d_list_s, _, d_list = client.get_json(
            "/api/editor/workbench/drafts",
            params={"project_root": build["project_root"], "date": build["production_date"]},
        )
        self.assertEqual(d_list_s, 200)
        entry = next(
            row
            for row in (d_list.get("drafts") or [])
            if row.get("content_id") == build["content_id"]
            or Path(str(row.get("draft_dir") or "")).name == Path(build["draft_dir"]).name
        )
        draft_key = entry["draft_key"]
        _, _, d_get = client.get_json(
            "/api/editor/workbench/draft",
            params={"draft_key": draft_key},
        )
        wb_draft = d_get["draft"]

        voice_trk = next(
            t
            for t in wb_draft["tracks"]
            if t.get("type") == "audio" and any(s.get("role") == "voice" for s in t.get("segments", []))
        )
        voice_seg = next(s for s in voice_trk["segments"] if s.get("role") == "voice")

        sp_s, _, sp_b = client.post_json(
            "/api/editor/workbench/action",
            {
                "action": "speed_sync",
                "draft_key": draft_key,
                "draft": wb_draft,
                "track_id": voice_trk["id"],
                "seg_id": voice_seg["id"],
                "speed": 1.05,
                "sync_enabled": True,
            },
        )
        self.assertEqual(sp_s, 200, f"speed_sync failed: {sp_b!r}")
        wb_after_speed = sp_b["draft"]

        dk_s, _, dk_b = client.post_json(
            "/api/editor/workbench/action",
            {
                "action": "auto_ducking",
                "draft_key": draft_key,
                "draft": wb_after_speed,
            },
        )
        self.assertEqual(dk_s, 200, f"auto_ducking failed: {dk_b!r}")
        edited = dk_b["draft"]

        # Mutate color, HSL, skin, SFX, and text effect fields
        for trk in edited["tracks"]:
            if trk.get("type") == "video" and trk.get("segments"):
                seg = trk["segments"][0]
                seg["color"] = {**dict(seg.get("color") or {}), "brightness": 12.0, "contrast": 14.0, "sat": 8.0}
                seg["hsl"] = {**dict(seg.get("hsl") or {}), "red": [6, 12, 4]}
                seg["skin"] = {**dict(seg.get("skin") or {}), "smooth": 40.0, "whiten": 22.0, "brighten": 18.0}
            elif trk.get("type") == "text" and trk.get("segments"):
                tseg = trk["segments"][0]
                tseg["border_width"] = 20.0
                tseg["keywords"] = "tối giản"
                tseg["kwColor"] = "#ffd700"
            elif trk.get("type") == "audio":
                for aseg in trk.get("segments") or []:
                    if aseg.get("role") == "sfx" or "sfx" in str(trk.get("label") or "").lower():
                        aseg["volume_db"] = -2.5

        save_s, _, save_b = client.post_json(
            "/api/editor/workbench/save",
            {"draft_key": draft_key, "draft": edited, "reason": "Scenario 04 write-back verification"},
        )
        self.assertEqual(save_s, 200, f"workbench/save failed: {save_b!r}")
        self.assertTrue(save_b.get("ok"))
        self.assertEqual((save_b.get("lint") or {}).get("err_code"), 0)

        working_dir = Path(save_b["working_dir"])
        _, disk_content, _, _ = DraftInspector.resolve_draft(working_dir)
        from pyJianYingDraft import color_adjustment

        readback = color_adjustment.read_color_adjustments(disk_content)
        self.assertTrue(readback.get("segments"), "No color segments after workbench writeback")
        DraftInspector.assert_all_8_goals(
            working_dir,
            expected_audio_name="voice_with_silence",
            require_silence_trimmed=True,
            require_transitions_if_multi=True,
            require_native_text_effect=True,
        )

    def test_scenario_05_real_bao_111926_media_isolated_build(self) -> None:
        audio_src = Path(r"D:\Bao\111926\day_la_tha.mp3")
        broll_1 = Path(r"D:\Bao\111926\1\IMG_9217.MOV")
        broll_2 = Path(r"D:\Bao\111926\1\IMG_3872.MOV")
        for media_file in (audio_src, broll_1, broll_2):
            self.assertTrue(media_file.is_file(), f"Required real sample missing: {media_file}")

        before_stats = {
            str(p): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in (audio_src, broll_1, broll_2)
        }

        build = _client().run_full_build_flow(
            audio_src,
            "Dây lá thả thanh mảnh nhẹ nhàng tôn đường nét cổ thanh tú",
            [broll_1, broll_2],
            title="Scenario 05 Real Bao 111926",
            sku_name="Day La Tha",
            sku_code="",
            min_shot_sec=0.8,
            target_shot_sec=1.0,
            max_shot_sec=1.5,
            poll_timeout=90.0,
        )
        self.assertEqual(build["task"].get("status"), "success", f"Real media build failed: {build['task']!r}")

        after_stats = {
            str(p): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in (audio_src, broll_1, broll_2)
        }
        self.assertEqual(before_stats, after_stats, "Source media in D:\\Bao\\111926 was modified!")

        draft_dir = Path(build["draft_dir"]).resolve()
        if _HARNESS is not None and not _HARNESS.is_live and _HARNESS.drafts_dir is not None:
            self.assertTrue(
                draft_dir.is_relative_to(_HARNESS.drafts_dir.resolve()),
                f"Isolated build leaked outside temp drafts_dir: {draft_dir}",
            )

        goals = DraftInspector.assert_all_8_goals(
            draft_dir,
            expected_audio_name="day_la_tha",
            require_silence_trimmed=False,
            require_transitions_if_multi=True,
            require_native_text_effect=True,
        )
        self.assertEqual(goals["goal7"]["canvas"], {"width": 1080, "height": 1920})
        DraftInspector.assert_reference_draft_not_hardcoded(
            draft_dir,
            check_source=False,
            check_draft=True,
        )

    def test_scenario_06_env_safety_and_benchmark_reports(self) -> None:
        capcut_rv_snap = EnvSafetyGuard.snapshot_dir(EnvSafetyGuard.DEFAULT_CAPCUT_RV)
        ref_snap = EnvSafetyGuard.snapshot_dir(EnvSafetyGuard.DEFAULT_REFERENCE_DRAFT)
        port_8782 = EnvSafetyGuard.check_port_8782(require_running=False)

        self.assertTrue(capcut_rv_snap["exists"], f"E:\\capcut rv missing: {capcut_rv_snap!r}")
        self.assertTrue(ref_snap["exists"], f"Reference draft missing: {ref_snap!r}")

        reports_dir = REPO_ROOT / "reports"
        req_reports = (
            reports_dir / "baseline_r1_evaluation.md",
            reports_dir / "baseline_metrics.json",
            reports_dir / "optimization_comparison.md",
        )
        for rep in req_reports:
            self.assertTrue(rep.is_file(), f"Missing benchmark report: {rep}")
            self.assertGreater(rep.stat().st_size, 100, f"Benchmark report too small/empty: {rep}")

        baseline_data = json.loads((reports_dir / "baseline_metrics.json").read_text(encoding="utf-8-sig"))
        self.assertIsInstance(baseline_data, dict)
        self.assertTrue(
            any(k in baseline_data for k in ("stages", "timings_ms", "stage_timings_ms", "total_ms", "total_sec")),
            f"baseline_metrics.json missing empirical timing keys: {list(baseline_data.keys())!r}",
        )

        # Confirm protected env remained untouched throughout
        EnvSafetyGuard.assert_snapshot_unchanged(capcut_rv_snap, EnvSafetyGuard.DEFAULT_CAPCUT_RV)
        EnvSafetyGuard.assert_snapshot_unchanged(ref_snap, EnvSafetyGuard.DEFAULT_REFERENCE_DRAFT)
        EnvSafetyGuard.assert_port_8782_invariant(port_8782)


if __name__ == "__main__":
    unittest.main()
