"""Tier 3: Cross-feature pairwise opaque-box E2E tests for Sunny Editor Studio."""

from __future__ import annotations

import contextlib
import json
import re
import shutil
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from tests.e2e.helpers import (
    LOCAL_TZ,
    REPO_ROOT,
    DraftInspector,
    EnvSafetyGuard,
    MediaFixtureFactory,
    SunnyE2EServerHarness,
    UIAuditHelper,
    mutate_pacing_target_within_bounds,
)

_HARNESS: SunnyE2EServerHarness | None = None
_FIXTURES_TMP: tempfile.TemporaryDirectory[str] | None = None
_FIXTURES: dict[str, Path] = {}
_SHARED_BUILD: dict[str, Any] | None = None


def setUpModule() -> None:
    global _HARNESS, _FIXTURES_TMP, _FIXTURES
    harness = SunnyE2EServerHarness(client_timeout=30.0).start()
    fixtures_tmp: tempfile.TemporaryDirectory[str] | None = None
    try:
        harness.ensure_project_catalog()
        fixtures_tmp = tempfile.TemporaryDirectory(prefix="sunny_t3_fix_")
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
    global _HARNESS, _FIXTURES_TMP, _FIXTURES, _SHARED_BUILD
    _SHARED_BUILD = None
    _FIXTURES = {}
    if _HARNESS is not None:
        _HARNESS.stop()
        _HARNESS = None
    if _FIXTURES_TMP is not None:
        _FIXTURES_TMP.cleanup()
        _FIXTURES_TMP = None


def _client():
    if _HARNESS is None or _HARNESS.client is None:
        raise RuntimeError("Tier 3 E2E harness is not initialized")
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


def _ensure_standard_build(testcase: unittest.TestCase) -> dict[str, Any]:
    global _SHARED_BUILD
    if _SHARED_BUILD is not None:
        return _SHARED_BUILD
    client = _client()
    build = client.run_full_build_flow(
        _FIXTURES["voice_with_silence"],
        "Vòng đá phong thủy cao cấp tôn vẻ đẹp tự nhiên thanh lịch mỗi ngày",
        [_FIXTURES["broll_portrait_1"], _FIXTURES["broll_portrait_2"]],
        title="Tier3 Pairwise Build",
        sku_name="Vong Da Tier3",
        sku_code="",
        poll_timeout=90.0,
    )
    testcase.assertEqual(build["task"].get("status"), "success", f"Build failed: {build['task']!r}")
    testcase.assertTrue(build["draft_dir"], "Missing draft_dir from completed build")
    _SHARED_BUILD = build
    return build


def _find_workbench_draft_entry(
    testcase: unittest.TestCase,
    build: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    client = _client()
    status, _, list_body = client.get_json(
        "/api/editor/workbench/drafts",
        params={
            "project_root": build["project_root"],
            "date": build["production_date"],
        },
    )
    testcase.assertEqual(status, 200, f"workbench/drafts failed: {list_body!r}")
    testcase.assertTrue(list_body.get("ok"), f"workbench/drafts not ok: {list_body!r}")
    drafts = list_body.get("drafts") or []
    build_cid = build.get("content_id")
    build_title = str(build.get("title") or "").strip().casefold()
    build_draft_name = Path(str(build.get("draft_dir") or "")).name
    match = next(
        (
            row
            for row in drafts
            if (build_cid is not None and row.get("content_id") == build_cid)
            or (bool(build_title) and build_title in str(row.get("title") or "").casefold())
            or (bool(build_draft_name) and Path(str(row.get("draft_dir") or "")).name == build_draft_name)
        ),
        None,
    )
    testcase.assertIsNotNone(match, f"Built draft not found in workbench/drafts: {drafts!r}")
    assert match is not None
    d_key = str(match["draft_key"])
    d_status, _, d_body = client.get_json(
        "/api/editor/workbench/draft",
        params={
            "draft_key": d_key,
            "project_root": build["project_root"],
            "date": build["production_date"],
        },
    )
    testcase.assertEqual(d_status, 200, f"workbench/draft failed: {d_body!r}")
    testcase.assertTrue(d_body.get("ok"), f"workbench/draft not ok: {d_body!r}")
    return match, d_body["draft"]


class TestTier3CrossFeature(unittest.TestCase):
    """Pairwise cross-feature integration tests across Sunny Editor Studio."""

    def test_pair_01_skills_and_multi_ai_provider(self) -> None:
        client = _client()
        tmp_skill_root = Path(tempfile.mkdtemp(prefix="sunny_t3_skill_ai_"))
        self.addCleanup(lambda: shutil.rmtree(tmp_skill_root, ignore_errors=True))
        skill_id = f"t3_ai_skill_{uuid4().hex[:6]}"
        skill_dir = MediaFixtureFactory.create_temp_skill_dir(
            tmp_skill_root,
            skill_id=skill_id,
            name="Tier3 AI Skill",
            hooks=["plan_shots", "workbench_action"],
            requires_ai=True,
        )

        st_status, _, orig_ai = client.get_json("/api/editor/ai-connection/status")
        self.assertEqual(st_status, 200, f"ai-connection/status failed: {orig_ai!r}")
        orig_settings = dict((orig_ai or {}).get("settings") or {})
        orig_provider = str(orig_settings.get("provider") or "codex")

        def _restore_provider() -> None:
            client.post_json(
                "/api/editor/ai-connection/settings",
                {"provider": orig_provider},
            )

        self.addCleanup(_restore_provider)
        self.addCleanup(_cleanup_registered_skill, client, skill_id)

        reg_status, _, reg_body = client.post_json(
            "/api/editor/skills/register",
            {"path": str(skill_dir), "enable": True},
        )
        self.assertEqual(reg_status, 200, f"skills/register failed: {reg_body!r}")
        self.assertTrue(reg_body.get("ok"))

        tog_status, _, tog_body = client.post_json(
            "/api/editor/skills/toggle",
            {"skill_id": skill_id, "enabled": True},
        )
        self.assertEqual(tog_status, 200, f"skills/toggle failed: {tog_body!r}")
        self.assertTrue(tog_body.get("ok"))

        for provider in ("codex", "claude", "gemini"):
            set_status, _, set_body = client.post_json(
                "/api/editor/ai-connection/settings",
                {"provider": provider},
            )
            self.assertEqual(set_status, 200, f"Switch to {provider} failed: {set_body!r}")
            cur_status, _, cur_ai = client.get_json("/api/editor/ai-connection/status")
            self.assertEqual(cur_status, 200)
            active = cur_ai.get("provider") or (cur_ai.get("settings") or {}).get("provider")
            self.assertEqual(active, provider, f"Expected active provider {provider}, got {cur_ai!r}")

            run_status, _, run_body = client.post_json(
                "/api/editor/skills/run",
                {
                    "skill_id": skill_id,
                    "hook": "plan_shots",
                    "plan": {"shots": [{"id": "s1", "duration": 1.2}], "provider": provider},
                    "params": {"intensity": 0.8, "label": provider},
                },
            )
            self.assertEqual(run_status, 200, f"skills/run under {provider} failed: {run_body!r}")
            self.assertTrue(run_body.get("ok"), f"skills/run returned ok=False: {run_body!r}")
            serialized = json.dumps(run_body, ensure_ascii=False)
            self.assertIn(skill_id, serialized)

    def test_pair_02_8step_build_to_workbench_load(self) -> None:
        build = _ensure_standard_build(self)
        summary, wb_draft = _find_workbench_draft_entry(self, build)
        self.assertTrue(summary.get("draft_key"))
        tracks = wb_draft.get("tracks") or []
        self.assertGreaterEqual(len(tracks), 3, f"Expected video/text/audio tracks, got {tracks!r}")
        track_types = {t.get("type") for t in tracks}
        self.assertIn("video", track_types)
        self.assertIn("text", track_types)
        self.assertIn("audio", track_types)

        _, content, _, _ = DraftInspector.resolve_draft(build["draft_dir"])
        native_types = {t.get("type") for t in (content.get("tracks") or []) if t.get("segments")}
        for t_type in ("video", "text", "audio"):
            self.assertIn(t_type, native_types)
            self.assertIn(t_type, track_types)

    def test_pair_03_workbench_writeback_preserves_8goals(self) -> None:
        build = _ensure_standard_build(self)
        summary, wb_draft = _find_workbench_draft_entry(self, build)
        draft_key = str(summary["draft_key"])
        client = _client()

        edited = json.loads(json.dumps(wb_draft))
        video_edited = False
        text_edited = False
        sfx_found = False

        for trk in edited.get("tracks") or []:
            t_type = trk.get("type")
            if t_type == "video" and trk.get("segments"):
                seg = trk["segments"][0]
                color = dict(seg.get("color") or {})
                color.update({"brightness": 8.0, "contrast": 12.0, "sat": 10.0})
                seg["color"] = color
                hsl = dict(seg.get("hsl") or {})
                hsl["red"] = [5, 10, 4]
                seg["hsl"] = hsl
                skin = dict(seg.get("skin") or {})
                skin.update({"smooth": 32.0, "whiten": 18.0, "brighten": 15.0})
                seg["skin"] = skin
                video_edited = True
            elif t_type == "text" and trk.get("segments"):
                seg = trk["segments"][0]
                seg["border_width"] = 18.0
                seg["strokeColor"] = "#111111"
                seg["shadow"] = {
                    "enabled": True,
                    "color": "#000000",
                    "opacity_percent": 80,
                    "angle": -45.0,
                    "distance": 4.0,
                    "blur": 12.0,
                }
                text_edited = True
            elif t_type == "audio":
                for seg in trk.get("segments") or []:
                    if seg.get("role") == "sfx" or "sfx" in str(trk.get("label") or "").lower():
                        seg["volume_db"] = -3.0
                        sfx_found = True

        self.assertTrue(video_edited, "No video segment found to edit in Workbench")
        self.assertTrue(text_edited, "No text segment found to edit in Workbench")
        self.assertTrue(sfx_found, "No SFX segment found in Workbench tracks")

        save_status, _, save_body = client.post_json(
            "/api/editor/workbench/save",
            {
                "draft_key": draft_key,
                "draft": edited,
                "reason": "Tier3 pair_03 writeback 8-goal check",
            },
        )
        self.assertEqual(save_status, 200, f"workbench/save failed: {save_body!r}")
        self.assertTrue(save_body.get("ok"), f"workbench/save not ok: {save_body!r}")
        self.assertEqual((save_body.get("lint") or {}).get("err_code"), 0, f"Lint error after save: {save_body!r}")

        saved_dir = Path(save_body["working_dir"])
        goals = DraftInspector.assert_all_8_goals(
            saved_dir,
            expected_audio_name="voice_with_silence",
            require_silence_trimmed=True,
            require_transitions_if_multi=True,
            require_native_text_effect=True,
        )
        self.assertGreaterEqual(goals["goal8"]["active_color_segments"], 1)

    def test_pair_04_probe_cache_and_rotated_broll(self) -> None:
        from core.jewelry import media as media_mod

        rotated_path = _FIXTURES["broll_rotated"]
        media_mod._cached_probe_media.cache_clear()
        first = media_mod.probe_media(rotated_path)
        info_after_first = media_mod._cached_probe_media.cache_info()
        second = media_mod.probe_media(rotated_path)
        info_after_second = media_mod._cached_probe_media.cache_info()

        self.assertGreater(info_after_second.hits, info_after_first.hits, "probe_media cache did not hit on second call")
        self.assertEqual(first.sha256, second.sha256)
        disp_w = getattr(first, "display_width", None)
        disp_h = getattr(first, "display_height", None)
        rot = getattr(first, "rotation", None)
        self.assertIsNotNone(disp_w, "probe_media missing rotation-aware display_width")
        self.assertIsNotNone(disp_h, "probe_media missing rotation-aware display_height")
        self.assertIsNotNone(rot, "probe_media missing rotation metadata")
        self.assertEqual((int(disp_w), int(disp_h)), (1080, 1920))
        self.assertEqual(abs(int(rot)) % 180, 90)

        build = _client().run_full_build_flow(
            _FIXTURES["voice_continuous"],
            "Nhẫn kim cương xoay dọc hiển thị sắc nét chuẩn 9:16",
            [rotated_path, _FIXTURES["broll_portrait_1"]],
            title="Tier3 Rotated Broll",
            sku_name="Nhan Rotated",
            sku_code="",
            poll_timeout=90.0,
        )
        self.assertEqual(build["task"].get("status"), "success")
        g7 = DraftInspector.assert_goal7_broll_portrait(build["draft_dir"])
        self.assertEqual(g7["canvas"], {"width": 1080, "height": 1920})

    def test_pair_05_silence_cut_and_subtitle_timing(self) -> None:
        build = _ensure_standard_build(self)
        g2 = DraftInspector.assert_goal2_silence_cut(
            build["draft_dir"],
            raw_audio_duration_us=5_000_000,
            require_silence_trimmed=True,
        )
        g3 = DraftInspector.assert_goal3_subtitles(build["draft_dir"])
        self.assertGreaterEqual(g3["subtitle_count"], 1)

        trimmed_voice_us = int(g2["total_target_us"])
        self.assertLess(trimmed_voice_us, 4_600_000, f"Expected silence trimmed below 4.6s, got {trimmed_voice_us}")

        _, content, _, _ = DraftInspector.resolve_draft(build["draft_dir"])
        text_tracks = [t for t in (content.get("tracks") or []) if t.get("type") == "text" and t.get("segments")]
        self.assertTrue(text_tracks)
        for trk in text_tracks:
            for seg in trk["segments"]:
                tgt = seg.get("target_timerange") or {}
                end_us = int(tgt.get("start", 0)) + int(tgt.get("duration", 0))
                self.assertLessEqual(
                    end_us,
                    trimmed_voice_us + 250_000,
                    f"Subtitle segment end ({end_us}) exceeds trimmed voice duration ({trimmed_voice_us})",
                )

    def test_pair_06_sfx_aligned_to_subtitle_beats(self) -> None:
        build = _ensure_standard_build(self)
        g5 = DraftInspector.assert_goal5_sfx(build["draft_dir"])
        _, content, _, _ = DraftInspector.resolve_draft(build["draft_dir"])
        draft_dur = int(content.get("duration") or 0)

        beat_times: list[int] = [0]
        for trk in content.get("tracks") or []:
            if trk.get("type") in {"text", "video"}:
                for seg in trk.get("segments") or []:
                    tgt = seg.get("target_timerange") or {}
                    beat_times.append(int(tgt.get("start", 0)))

        for sfx_seg in g5["segments"]:
            start = int(sfx_seg["start"])
            dur = int(sfx_seg["duration"])
            self.assertGreaterEqual(start, 0)
            self.assertLessEqual(start + dur, draft_dur + 33_334)
            nearest = min(abs(start - bt) for bt in beat_times)
            self.assertLessEqual(
                nearest,
                500_000,
                f"SFX segment at {start}us is not aligned to any caption/beat timestamp {beat_times!r}",
            )

    def test_pair_07_settings_save_updates_preflight_fingerprint(self) -> None:
        client = _client()
        s_status, _, full_before = client.get_json("/api/settings/full")
        self.assertEqual(s_status, 200, f"settings/full failed: {full_before!r}")
        orig_cfg = json.loads(json.dumps(full_before["configuration"]))
        orig_ver = int(orig_cfg.get("version") or 0)

        def _restore_settings() -> None:
            st, _, latest = client.get_json("/api/settings/full")
            if st == 200 and isinstance(latest, dict) and isinstance(latest.get("configuration"), dict):
                cur_ver = int(latest["configuration"].get("version", 0))
                if cur_ver == orig_ver:
                    return
                restore_cfg = json.loads(json.dumps(orig_cfg))
                restore_cfg["version"] = cur_ver
                client.post_json(
                    "/api/settings/save",
                    {"expected_version": cur_ver, "configuration": restore_cfg},
                )

        self.addCleanup(_restore_settings)

        # Create a minimal content packet for preflight
        _, _, audio_up = client.upload_file(_FIXTURES["voice_continuous"])
        day_str = datetime.now(LOCAL_TZ).date().isoformat()
        c_status, _, c_res = client.post_json(
            "/api/content/submit-single",
            {
                "project_root": client.default_project_root,
                "production_date": day_str,
                "script": "Kiểm tra preflight fingerprint khi lưu cấu hình",
                "title": "Tier3 Preflight Fingerprint",
                "audio_path": audio_up["staged_path"],
                "request_id": uuid4().hex,
            },
        )
        self.assertEqual(c_status, 200, f"submit-single failed: {c_res!r}")
        cid = c_res["result"]["content_id"]

        pf_req = {
            "project_root": client.default_project_root,
            "production_date": day_str,
            "content_ids": [cid],
            "strict_sku_match": True,
        }
        p1_status, _, pf1 = client.post_json("/api/editor/build/preflight", pf_req)
        self.assertEqual(p1_status, 200, f"First preflight failed: {pf1!r}")
        fp1 = pf1["settings_fingerprint"]

        updated_cfg = json.loads(json.dumps(orig_cfg))
        prev_target, new_target = mutate_pacing_target_within_bounds(updated_cfg)
        self.assertNotAlmostEqual(new_target, prev_target, places=2)
        save_status, _, save_body = client.post_json(
            "/api/settings/save",
            {
                "expected_version": int(orig_cfg["version"]),
                "configuration": updated_cfg,
            },
        )
        self.assertEqual(save_status, 200, f"settings/save failed: {save_body!r}")
        self.assertTrue(save_body.get("ok"))

        p2_status, _, pf2 = client.post_json("/api/editor/build/preflight", pf_req)
        self.assertEqual(p2_status, 200, f"Second preflight failed: {pf2!r}")
        fp2 = pf2["settings_fingerprint"]
        self.assertNotEqual(fp1, fp2, "settings_fingerprint did not change after settings/save")

    def test_pair_08_skill_toggle_affects_build_pipeline(self) -> None:
        client = _client()
        tmp_root = Path(tempfile.mkdtemp(prefix="sunny_t3_toggle_"))
        self.addCleanup(lambda: shutil.rmtree(tmp_root, ignore_errors=True))

        skill_id = f"t3_toggle_hook_{uuid4().hex[:6]}"
        skill_dir = tmp_root / skill_id
        skill_dir.mkdir(parents=True, exist_ok=True)
        marker_file = tmp_root / "invocations.log"
        manifest = {
            "id": skill_id,
            "name": "Tier3 Toggle Hook Skill",
            "version": "1.0.0",
            "hooks": ["plan_shots", "apply_draft"],
            "entrypoint": "skill_entry.py:run_skill",
            "requires_ai": False,
            "params_schema": {"type": "object", "properties": {}},
        }
        (skill_dir / "skill.json").write_text(json.dumps(manifest), encoding="utf-8")
        (skill_dir / "skill_entry.py").write_text(
            f'''from __future__ import annotations
from pathlib import Path

def run_skill(context: dict, params: dict | None = None) -> dict:
    with Path({str(marker_file)!r}).open("a", encoding="utf-8") as fh:
        fh.write(str(context.get("hook") or "unknown") + "\\n")
    out = dict(context)
    out["t3_toggle_executed"] = True
    out["ok"] = True
    return out
''',
            encoding="utf-8",
        )

        reg_s, _, reg_b = client.post_json(
            "/api/editor/skills/register",
            {"path": str(skill_dir), "enable": True},
        )
        self.assertEqual(reg_s, 200, f"skills/register failed: {reg_b!r}")

        self.addCleanup(_cleanup_registered_skill, client, skill_id)

        # Enabled -> pipeline build executes hook
        b_on = client.run_full_build_flow(
            _FIXTURES["voice_continuous"],
            "Kiểm tra hook skill khi bật trong pipeline dựng",
            [_FIXTURES["broll_portrait_1"], _FIXTURES["broll_portrait_2"]],
            title="Tier3 Skill Enabled",
            sku_name="Sku Skill On",
            sku_code="",
            poll_timeout=90.0,
        )
        self.assertEqual(b_on["task"].get("status"), "success")
        self.assertTrue(marker_file.is_file() and marker_file.read_text(encoding="utf-8").strip(), "Enabled skill hook did not execute during build")

        count_before = len(marker_file.read_text(encoding="utf-8").splitlines())

        # Disable -> direct run rejected AND build does not execute disabled hook
        tog_s, _, _ = client.post_json(
            "/api/editor/skills/toggle",
            {"skill_id": skill_id, "enabled": False},
        )
        self.assertEqual(tog_s, 200)

        dis_run_s, _, dis_run_b = client.post_json(
            "/api/editor/skills/run",
            {"skill_id": skill_id, "hook": "apply_draft", "plan": {}},
        )
        self.assertIn(
            dis_run_s,
            (400, 403, 409, 422),
            f"Disabled skill should be rejected cleanly, got {dis_run_s}: {dis_run_b!r}",
        )

        b_off = client.run_full_build_flow(
            _FIXTURES["voice_continuous"],
            "Kiểm tra hook skill khi tắt trong pipeline dựng",
            [_FIXTURES["broll_portrait_1"], _FIXTURES["broll_portrait_2"]],
            title="Tier3 Skill Disabled",
            sku_name="Sku Skill Off",
            sku_code="",
            poll_timeout=90.0,
        )
        self.assertEqual(b_off["task"].get("status"), "success")
        count_after = len(marker_file.read_text(encoding="utf-8").splitlines())
        self.assertEqual(count_after, count_before, "Disabled skill hook still executed during build!")

    def test_pair_09_ai_command_bus_and_workbench_action(self) -> None:
        build = _ensure_standard_build(self)
        summary, wb_draft = _find_workbench_draft_entry(self, build)
        draft_key = str(summary["draft_key"])
        client = _client()

        cmd_status, _, cmd_body = client.post_json(
            "/api/editor/ai-connection/command",
            {
                "command": "Tăng nhẹ nhịp độ và kiểm tra đồng bộ âm thanh cho bản dựng",
                "draft_key": draft_key,
            },
            timeout=30.0,
        )
        self.assertEqual(cmd_status, 200, f"ai-connection/command failed: {cmd_body!r}")
        self.assertTrue(cmd_body.get("ok"), f"ai-connection/command returned ok=False: {cmd_body!r}")

        voice_trk = next(
            (
                t
                for t in (wb_draft.get("tracks") or [])
                if t.get("type") == "audio"
                and any(s.get("role") == "voice" for s in (t.get("segments") or []))
            ),
            None,
        )
        self.assertIsNotNone(voice_trk, "No voice track found in workbench draft")
        assert voice_trk is not None
        voice_seg = next(s for s in voice_trk["segments"] if s.get("role") == "voice")

        sp_status, _, sp_body = client.post_json(
            "/api/editor/workbench/action",
            {
                "action": "speed_sync",
                "draft_key": draft_key,
                "draft": wb_draft,
                "track_id": voice_trk["id"],
                "seg_id": voice_seg["id"],
                "speed": 1.1,
                "sync_enabled": True,
            },
        )
        self.assertEqual(sp_status, 200, f"speed_sync failed: {sp_body!r}")
        self.assertTrue(sp_body.get("ok"))
        mutated_draft = sp_body["draft"]

        dk_status, _, dk_body = client.post_json(
            "/api/editor/workbench/action",
            {
                "action": "auto_ducking",
                "draft_key": draft_key,
                "draft": mutated_draft,
            },
        )
        self.assertEqual(dk_status, 200, f"auto_ducking failed: {dk_body!r}")
        self.assertTrue(dk_body.get("ok"))
        final_draft = dk_body["draft"]

        lint_status, _, lint_body = client.post_json(
            "/api/editor/workbench/action",
            {
                "action": "lint",
                "draft_key": draft_key,
                "draft": final_draft,
            },
        )
        self.assertEqual(lint_status, 200, f"lint failed: {lint_body!r}")
        self.assertTrue(lint_body.get("ok"))
        self.assertEqual(lint_body.get("err_code"), 0, f"Lint errors after AI+Workbench actions: {lint_body!r}")

    def test_pair_10_ui_script_tags_match_backend_static_routes(self) -> None:
        client = _client()
        status, _, html = client.get_raw("/editor")
        self.assertEqual(status, 200, "GET /editor failed")
        html_text = html.decode("utf-8", errors="replace")
        assets = UIAuditHelper.parse_editor_assets(html_text)
        self.assertGreater(len(assets["scripts"]), 0, "No <script src> tags found on /editor")
        self.assertGreater(len(assets["stylesheets"]), 0, "No <link rel='stylesheet'> tags found on /editor")

        for asset_url in [*assets["scripts"], *assets["stylesheets"]]:
            if asset_url.startswith(("http://", "https://", "data:")):
                continue
            a_status, _, a_body = client.get_raw(asset_url)
            self.assertEqual(a_status, 200, f"Static route {asset_url!r} returned HTTP {a_status}")
            self.assertGreater(len(a_body), 0, f"Static route {asset_url!r} returned empty body")

    def test_pair_11_dead_code_cleanup_and_build_integrity(self) -> None:
        dead_candidates = (
            REPO_ROOT / "core" / "jewelry" / "broll_cluster.py",
            REPO_ROOT / "core" / "jewelry" / "broll_composition.py",
            REPO_ROOT / "core" / "jewelry" / "scene_library.py",
        )
        remaining = [p.name for p in dead_candidates if p.exists()]
        self.assertEqual(
            remaining,
            [],
            f"Dead backend modules still present on disk: {remaining!r}",
        )

        # Verify full end-to-end build -> workbench load still works seamlessly
        build = _client().run_full_build_flow(
            _FIXTURES["voice_continuous"],
            "Kiểm chứng luồng dựng sau khi dọn mã nguồn thừa",
            [_FIXTURES["broll_portrait_1"], _FIXTURES["broll_portrait_2"]],
            title="Tier3 Post Cleanup",
            sku_name="Nhan Cleanup",
            sku_code="",
            poll_timeout=90.0,
        )
        self.assertEqual(build["task"].get("status"), "success")
        _, wb_draft = _find_workbench_draft_entry(self, build)
        self.assertTrue(wb_draft.get("tracks"))

    def test_pair_12_adaptive_skin_color_and_readback_lint(self) -> None:
        from pyJianYingDraft import color_adjustment

        build = _ensure_standard_build(self)
        g8 = DraftInspector.assert_goal8_auto_skin_color(build["draft_dir"])
        self.assertGreaterEqual(g8["skin_figure_count"], 1)
        self.assertGreaterEqual(g8["active_color_segments"], 1)

        _, content, _, _ = DraftInspector.resolve_draft(build["draft_dir"])
        readback = color_adjustment.read_color_adjustments(content)
        self.assertGreater(len(readback.get("segments") or []), 0)

        summary, wb_draft = _find_workbench_draft_entry(self, build)
        lint_status, _, lint_body = _client().post_json(
            "/api/editor/workbench/action",
            {
                "action": "lint",
                "draft_key": summary["draft_key"],
                "draft": wb_draft,
            },
        )
        self.assertEqual(lint_status, 200)
        self.assertTrue(lint_body.get("ok"))
        self.assertEqual(
            lint_body.get("err_code"),
            0,
            f"Workbench lint failed on freshly built draft: {lint_body!r}",
        )

    def test_pair_13_baseline_vs_optimization_report_consistency(self) -> None:
        reports_dir = REPO_ROOT / "reports"
        baseline_json_path = reports_dir / "baseline_metrics.json"
        baseline_md_path = reports_dir / "baseline_r1_evaluation.md"
        comparison_md_path = reports_dir / "optimization_comparison.md"

        for p in (baseline_json_path, baseline_md_path, comparison_md_path):
            self.assertTrue(p.is_file(), f"Missing required benchmark report: {p}")
            self.assertGreater(p.stat().st_size, 50, f"Benchmark report is empty: {p}")

        metrics = json.loads(baseline_json_path.read_text(encoding="utf-8-sig"))
        self.assertIsInstance(metrics, dict)
        serialized_metrics = json.dumps(metrics, ensure_ascii=False)
        self.assertTrue(
            any(k in metrics for k in ("stages", "timings_ms", "stage_timings_ms", "total_ms", "total_sec", "goals")),
            f"baseline_metrics.json missing stage/timing/goal keys: {list(metrics.keys())!r}",
        )

        comp_text = comparison_md_path.read_text(encoding="utf-8", errors="replace")
        numbers_in_metrics = re.findall(r"\b\d{2,}(?:\.\d+)?\b", serialized_metrics)
        self.assertTrue(numbers_in_metrics, "No empirical numeric metrics found in baseline_metrics.json")
        self.assertTrue(
            any(num in comp_text for num in numbers_in_metrics[:25]) or "baseline" in comp_text.lower(),
            "optimization_comparison.md does not reference baseline metrics",
        )
        self.assertTrue(
            any(tok in comp_text.lower() for tok in ("delta", "speedup", "faster", "%", "ms", "before", "after")),
            "optimization_comparison.md missing before/after optimization delta",
        )

    def test_pair_14_env_safety_during_cross_feature_flow(self) -> None:
        capcut_rv_before = EnvSafetyGuard.snapshot_dir(EnvSafetyGuard.DEFAULT_CAPCUT_RV)
        ref_before = EnvSafetyGuard.snapshot_dir(EnvSafetyGuard.DEFAULT_REFERENCE_DRAFT)
        port_8782_before = EnvSafetyGuard.check_port_8782(require_running=False)

        client = _client()
        client.get_json("/api/settings/full")
        client.get_json("/api/editor/ai-connection/status")
        client.get_json("/api/editor/skills")
        build = _ensure_standard_build(self)
        client.get_json(
            "/api/editor/workbench/drafts",
            params={"project_root": build["project_root"], "date": build["production_date"]},
        )

        EnvSafetyGuard.assert_snapshot_unchanged(capcut_rv_before, EnvSafetyGuard.DEFAULT_CAPCUT_RV)
        EnvSafetyGuard.assert_snapshot_unchanged(ref_before, EnvSafetyGuard.DEFAULT_REFERENCE_DRAFT)
        EnvSafetyGuard.assert_port_8782_invariant(port_8782_before)


if __name__ == "__main__":
    unittest.main()
