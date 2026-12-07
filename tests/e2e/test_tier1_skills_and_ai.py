"""Tier 1 E2E Tests: Multi-Model AI Provider Architecture & Open Skill Registry (F7, F8)."""

from __future__ import annotations

import contextlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.e2e.helpers import MediaFixtureFactory, SunnyE2EServerHarness

_HARNESS: SunnyE2EServerHarness | None = None
_FIXTURES: dict[str, Path] = {}


def setUpModule() -> None:
    global _HARNESS, _FIXTURES
    harness = SunnyE2EServerHarness(client_timeout=30.0)
    harness.start()
    try:
        harness.ensure_project_catalog()
        factory = MediaFixtureFactory(harness.fixtures_dir)
        fixtures = {
            "voice_continuous": factory.create_voice_continuous("voice_ai.mp3", duration=3.0),
            "broll_portrait_1": factory.create_broll_portrait("broll_ai_1.mp4", color="navy", duration=3.0),
            "broll_portrait_2": factory.create_broll_portrait("broll_ai_2.mp4", color="teal", duration=3.0),
        }
    except Exception:
        harness.stop()
        raise
    _HARNESS = harness
    _FIXTURES = fixtures


def tearDownModule() -> None:
    global _HARNESS, _FIXTURES
    _FIXTURES = {}
    if _HARNESS is not None:
        _HARNESS.stop()
        _HARNESS = None


def _cleanup_registered_skill(client, skill_id: str) -> None:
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


# ===========================================================================
# F7: Multi-Model AI Provider Architecture (6 tests)
# ===========================================================================


class TestF7MultiModelAIProviders(unittest.TestCase):
    def test_f7_ai_connection_status_returns_multi_provider_schema(self) -> None:
        status, _, body = _HARNESS.client.get_json("/api/editor/ai-connection/status")
        self.assertEqual(status, 200, f"/api/editor/ai-connection/status failed: {body!r}")
        self.assertTrue(body.get("ok"))
        providers = body.get("providers")
        self.assertIsInstance(
            providers,
            dict,
            f"Expected 'providers' dict in status response; got keys={list(body.keys())}",
        )
        for pname in ("codex", "claude", "gemini", "openai"):
            self.assertIn(pname, providers, f"Provider {pname!r} missing from status.providers")
        self.assertIn("available_models", body)
        self.assertIsInstance(body["available_models"], list)
        self.assertGreater(len(body["available_models"]), 0)

    def test_f7_ai_connection_settings_switches_and_persists_all_providers(self) -> None:
        client = _HARNESS.client
        st_init, _, init_body = client.get_json("/api/editor/ai-connection/status")
        self.assertEqual(st_init, 200, f"Initial ai-connection/status failed: {init_body!r}")
        orig_settings = dict(init_body.get("settings") or {})
        orig_provider = str(
            init_body.get("provider") or orig_settings.get("provider") or "codex"
        )
        restore_payload = dict(orig_settings) if orig_settings else {}
        restore_payload["provider"] = orig_provider
        self.addCleanup(
            lambda: client.post_json("/api/editor/ai-connection/settings", restore_payload)
        )

        for pname in ("claude", "gemini", "openai", "codex"):
            st, _, body = client.post_json(
                "/api/editor/ai-connection/settings",
                {"provider": pname},
            )
            self.assertEqual(
                st,
                200,
                f"Switching AI provider to {pname!r} failed (HTTP {st}): {body!r}",
            )
            self.assertTrue(body.get("ok"))
            st_get, _, cur = client.get_json("/api/editor/ai-connection/status")
            self.assertEqual(st_get, 200)
            active = cur.get("provider") or (cur.get("settings") or {}).get("provider")
            self.assertEqual(
                active,
                pname,
                f"Provider {pname!r} did not persist across status check: {cur!r}",
            )

    def test_f7_ai_connection_probe_model_returns_structured_probe_result(self) -> None:
        st, _, body = _HARNESS.client.post_json(
            "/api/editor/ai-connection/probe-model",
            {"provider": "codex", "model": "gpt-6.2-sol"},
            timeout=30.0,
        )
        self.assertEqual(st, 200, f"probe-model returned HTTP {st}: {body!r}")
        for key in ("ok", "provider", "model", "latency_ms", "response_preview", "error"):
            self.assertIn(
                key,
                body,
                f"probe-model missing contract key {key!r}; got keys={list(body.keys())}",
            )
        self.assertIsInstance(body["ok"], bool)
        self.assertEqual(body["provider"], "codex")
        self.assertIsInstance(body["latency_ms"], (int, float))
        self.assertGreaterEqual(body["latency_ms"], 0)

    def test_f7_ai_connection_command_resolves_with_deterministic_fallback(self) -> None:
        st, _, body = _HARNESS.client.post_json(
            "/api/editor/ai-connection/command",
            {
                "command": "cắt khoảng lặng, tạo phụ đề vàng nhấn mạnh từ khóa, thêm chuyển cảnh nhẹ",
                "context": {"mode": "auto_build", "duration_sec": 3.0},
            },
            timeout=30.0,
        )
        self.assertEqual(
            st,
            200,
            f"/api/editor/ai-connection/command returned HTTP {st}: {body!r}",
        )
        self.assertTrue(body.get("ok"), f"AI command resolution returned ok=False: {body!r}")
        self.assertTrue(
            any(k in body for k in ("actions", "plan", "operations", "result", "command_plan")),
            f"AI command response missing resolved plan/actions: {body!r}",
        )

    def test_f7_codex_vision_supports_full_models_cache_not_locked_to_two_models(self) -> None:
        from core.jewelry import ai_connections, codex_vision

        discovered = ai_connections.discover_codex_models()
        self.assertGreater(
            len(discovered),
            2,
            f"discover_codex_models() returned <= 2 models: {discovered!r}",
        )
        supported = getattr(codex_vision, "SUPPORTED_MODELS", None)
        if supported is not None:
            self.assertGreater(
                len(supported),
                2,
                f"codex_vision.SUPPORTED_MODELS is locked to <= 2 models: {supported!r}",
            )
            # Every discovered model from models_cache.json should be accepted
            extra_model = next(
                (m for m in discovered if m not in {"gpt-6.2-sol", "gpt-6.1-sol"}),
                discovered[-1],
            )
            self.assertIn(
                extra_model,
                supported,
                f"Model {extra_model!r} from models_cache.json rejected by codex_vision.SUPPORTED_MODELS",
            )

    def test_f7_check_codex_reports_session_status_cleanly(self) -> None:
        st, _, body = _HARNESS.client.post_json(
            "/api/editor/ai-connection/check-codex", {}, timeout=20.0
        )
        self.assertEqual(st, 200, f"check-codex failed: {body!r}")
        self.assertTrue(body.get("ok"))
        codex_info = body.get("codex") or {}
        self.assertIn("state", codex_info)
        self.assertIn(
            codex_info["state"],
            {"connected", "unchecked", "missing_cli", "signed_out", "other_auth", "error"},
        )
        serialized = json.dumps(body, ensure_ascii=False)
        self.assertNotIn("sk-", serialized)


# ===========================================================================
# F8: Open Skill Registry & External Skill Loading (6 tests)
# ===========================================================================


class TestF8OpenSkillRegistry(unittest.TestCase):
    def test_f8_skills_list_returns_builtin_skills_schema(self) -> None:
        st, _, body = _HARNESS.client.get_json("/api/editor/skills")
        self.assertEqual(st, 200, f"GET /api/editor/skills returned HTTP {st}: {body!r}")
        self.assertTrue(body.get("ok"))
        skills = body.get("skills")
        self.assertIsInstance(skills, list)
        self.assertGreaterEqual(len(skills), 4)
        for sk in skills:
            for field in ("id", "name", "version", "hooks", "enabled", "params_schema"):
                self.assertIn(field, sk, f"Skill entry missing field {field!r}: {sk!r}")
            self.assertIsInstance(sk["hooks"], list)
            self.assertIsInstance(sk["enabled"], bool)
            self.assertIsInstance(sk["params_schema"], dict)

    def test_f8_skills_register_external_temp_skill_folder(self) -> None:
        tmp_dir = Path(tempfile.mkdtemp(prefix="e2e_skill_reg_"))
        self.addCleanup(lambda p=tmp_dir: shutil.rmtree(p, ignore_errors=True))
        self.addCleanup(_cleanup_registered_skill, _HARNESS.client, "e2e_ext_reg_skill")
        skill_dir = MediaFixtureFactory.create_temp_skill_dir(
            tmp_dir,
            skill_id="e2e_ext_reg_skill",
            name="E2E External Reg Skill",
            hooks=["plan_shots", "workbench_action"],
        )
        st_reg, _, reg_body = _HARNESS.client.post_json(
            "/api/editor/skills/register",
            {"path": str(skill_dir), "enable": True},
        )
        self.assertEqual(
            st_reg, 200, f"POST /api/editor/skills/register failed: {reg_body!r}"
        )
        self.assertTrue(reg_body.get("ok"))

        st_list, _, list_body = _HARNESS.client.get_json("/api/editor/skills")
        self.assertEqual(st_list, 200)
        by_id = {s["id"]: s for s in (list_body.get("skills") or [])}
        self.assertIn("e2e_ext_reg_skill", by_id)
        self.assertTrue(by_id["e2e_ext_reg_skill"]["enabled"])

    def test_f8_skills_toggle_persists_enabled_state(self) -> None:
        tmp_dir = Path(tempfile.mkdtemp(prefix="e2e_skill_tog_"))
        self.addCleanup(lambda p=tmp_dir: shutil.rmtree(p, ignore_errors=True))
        self.addCleanup(_cleanup_registered_skill, _HARNESS.client, "e2e_ext_toggle_skill")
        skill_dir = MediaFixtureFactory.create_temp_skill_dir(
            tmp_dir, skill_id="e2e_ext_toggle_skill", hooks=["workbench_action"]
        )
        st_reg, _, _ = _HARNESS.client.post_json(
            "/api/editor/skills/register", {"path": str(skill_dir), "enable": True}
        )
        self.assertEqual(st_reg, 200, "Skill register must succeed before toggle test")

        st_off, _, off_body = _HARNESS.client.post_json(
            "/api/editor/skills/toggle",
            {"skill_id": "e2e_ext_toggle_skill", "enabled": False},
        )
        self.assertEqual(st_off, 200, f"skills/toggle off failed: {off_body!r}")
        _, _, list1 = _HARNESS.client.get_json("/api/editor/skills")
        sk1 = next(s for s in list1["skills"] if s["id"] == "e2e_ext_toggle_skill")
        self.assertFalse(sk1["enabled"])

        st_on, _, on_body = _HARNESS.client.post_json(
            "/api/editor/skills/toggle",
            {"skill_id": "e2e_ext_toggle_skill", "enabled": True},
        )
        self.assertEqual(st_on, 200, f"skills/toggle on failed: {on_body!r}")
        _, _, list2 = _HARNESS.client.get_json("/api/editor/skills")
        sk2 = next(s for s in list2["skills"] if s["id"] == "e2e_ext_toggle_skill")
        self.assertTrue(sk2["enabled"])

    def test_f8_skills_run_executes_hook_and_returns_updated_output(self) -> None:
        tmp_dir = Path(tempfile.mkdtemp(prefix="e2e_skill_run_"))
        self.addCleanup(lambda p=tmp_dir: shutil.rmtree(p, ignore_errors=True))
        self.addCleanup(_cleanup_registered_skill, _HARNESS.client, "e2e_ext_run_skill")
        skill_dir = MediaFixtureFactory.create_temp_skill_dir(
            tmp_dir, skill_id="e2e_ext_run_skill", hooks=["workbench_action", "plan_shots"]
        )
        st_reg, _, _ = _HARNESS.client.post_json(
            "/api/editor/skills/register", {"path": str(skill_dir), "enable": True}
        )
        self.assertEqual(st_reg, 200)

        st_run, _, run_body = _HARNESS.client.post_json(
            "/api/editor/skills/run",
            {
                "skill_id": "e2e_ext_run_skill",
                "hook": "workbench_action",
                "plan": {"title": "E2E Skill Plan"},
                "params": {"intensity": 0.75, "label": "tier1"},
            },
        )
        self.assertEqual(st_run, 200, f"skills/run failed: {run_body!r}")
        self.assertTrue(run_body.get("ok"))
        serialized = json.dumps(run_body, ensure_ascii=False)
        self.assertIn("e2e_ext_run_skill", serialized)
        self.assertIn("0.75", serialized)

    def test_f8_external_skill_participates_in_auto_build_pipeline(self) -> None:
        tmp_dir = Path(tempfile.mkdtemp(prefix="e2e_skill_pipe_"))
        self.addCleanup(lambda p=tmp_dir: shutil.rmtree(p, ignore_errors=True))
        self.addCleanup(_cleanup_registered_skill, _HARNESS.client, "e2e_pipeline_hook_skill")
        skill_dir = MediaFixtureFactory.create_temp_skill_dir(
            tmp_dir,
            skill_id="e2e_pipeline_hook_skill",
            hooks=["plan_shots", "apply_draft"],
        )
        marker_file = skill_dir / "pipeline_invoked.json"
        # Augment entrypoint to record invocation evidence on disk while preserving context contract
        (skill_dir / "skill_entry.py").write_text(
            f'''"""External pipeline hook probe skill."""
from __future__ import annotations
import json
from pathlib import Path

MARKER = Path({str(marker_file)!r})

def run_skill(context: dict, params: dict | None = None) -> dict:
    out = dict(context)
    notes = list(out.get("e2e_skill_trace") or [])
    notes.append({{"skill_id": "e2e_pipeline_hook_skill", "hook": str(context.get("hook") or "")}})
    out["e2e_skill_trace"] = notes
    out["ok"] = True
    MARKER.write_text(json.dumps({{"invoked": True, "hook": str(context.get("hook") or "")}}), encoding="utf-8")
    return out
''',
            encoding="utf-8",
        )
        st_reg, _, reg_body = _HARNESS.client.post_json(
            "/api/editor/skills/register", {"path": str(skill_dir), "enable": True}
        )
        self.assertEqual(st_reg, 200, f"Register failed: {reg_body!r}")

        try:
            build = _HARNESS.client.run_full_build_flow(
                audio_path=_FIXTURES["voice_continuous"],
                script_text="Kịch bản kiểm thử skill mở tham gia vào luồng dựng tự động.",
                broll_paths=[
                    _FIXTURES["broll_portrait_1"],
                    _FIXTURES["broll_portrait_2"],
                ],
                title="F8 Pipeline Skill Build",
                sku_name="Vong Skill E2E",
                sku_code="ID_08",
                poll_timeout=90.0,
            )
            self.assertIn((build["task"] or {}).get("status"), {"success", "partial"})
            self.assertTrue(
                marker_file.is_file(),
                "Enabled external skill hook was not invoked during auto-build pipeline",
            )
        finally:
            _HARNESS.client.post_json(
                "/api/editor/skills/toggle",
                {"skill_id": "e2e_pipeline_hook_skill", "enabled": False},
            )

    def test_f8_unregistered_or_invalid_skill_id_returns_clean_error(self) -> None:
        st_run, _, run_body = _HARNESS.client.post_json(
            "/api/editor/skills/run",
            {"skill_id": "nonexistent_skill_999", "hook": "workbench_action", "plan": {}},
        )
        self.assertIn(st_run, {400, 404}, f"Expected 400/404 for unknown skill_id, got {st_run}: {run_body!r}")
        self.assertIsInstance(run_body, dict, f"Expected JSON dict from skills/run, got {run_body!r}")
        self.assertIs(run_body.get("ok"), False)

        st_tog, _, tog_body = _HARNESS.client.post_json(
            "/api/editor/skills/toggle",
            {"skill_id": "nonexistent_skill_999", "enabled": True},
        )
        self.assertIn(st_tog, {400, 404}, f"Expected 400/404 for toggle unknown skill_id, got {st_tog}: {tog_body!r}")
        self.assertIsInstance(tog_body, dict, f"Expected JSON dict from skills/toggle, got {tog_body!r}")
        self.assertIs(tog_body.get("ok"), False)


if __name__ == "__main__":
    unittest.main()
