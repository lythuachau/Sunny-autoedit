"""Unit tests for M3 Multi-Model AI Provider architecture & wiring."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.jewelry import ai_connections, codex_vision
from core.jewelry.ai_providers import (
    CompletionRequest,
    CompletionResult,
    all_provider_statuses,
    discover_codex_models,
    get_provider,
    redact_object,
    redact_secrets,
    resolve_command,
)
from core.jewelry.ai_connections import AIConnectionSettings, AIConnections
from core.jewelry.visual_models import VisionRecipe


class TestM3AIProviders(unittest.TestCase):
    def test_redact_secrets_masks_api_keys_and_tokens(self) -> None:
        fake_sk = "sk-" + "1234567890abcdef123456"
        fake_ant = "sk-ant-" + "abc123456789"
        fake_gsk = "gsk_" + "abcdef1234567890"
        fake_al = "al_" + "abcdef1234567890"
        fake_aiza = "AIza" + "SyD1234567890abcdefghi"
        sample = (
            f"Error with {fake_sk}, {fake_ant}, "
            f"{fake_gsk}, {fake_al}, {fake_aiza}, "
            "Bearer secret_token_1234567890"
        )
        redacted = redact_secrets(sample)
        for leaked in (
            fake_sk,
            fake_ant,
            fake_gsk,
            fake_al,
            fake_aiza,
            "secret_token_1234567890",
        ):
            self.assertNotIn(leaked, redacted)

        nested = redact_object({"err": "Authorization: Bearer my_secret_token_99999"})
        self.assertNotIn("my_secret_token_99999", nested["err"])

    def test_codex_models_cache_discovery_and_codex_vision_unlocked(self) -> None:
        discovered = discover_codex_models()
        self.assertGreater(len(discovered), 2)
        self.assertGreater(len(codex_vision.SUPPORTED_MODELS), 2)
        for m in discovered:
            self.assertIn(m, codex_vision.SUPPORTED_MODELS)

    def test_registry_supports_all_four_providers_and_rejects_unknown(self) -> None:
        for pname in ("codex", "claude", "gemini", "openai"):
            prov = get_provider(pname)
            self.assertEqual(prov.name, pname)
            self.assertTrue(prov.default_model())
            self.assertGreater(len(prov.available_models()), 0)
            probe = prov.probe_model(model="nonexistent-invalid-model-xyz-999")
            self.assertFalse(probe.ok)
            self.assertTrue(probe.error)

        with self.assertRaises(ValueError):
            get_provider("unknown_llm")

        statuses = all_provider_statuses()
        self.assertEqual(set(statuses.keys()), {"codex", "claude", "gemini", "openai"})

    def test_vision_recipe_widened_to_four_providers(self) -> None:
        for pname in ("codex", "claude", "gemini", "openai"):
            rec = VisionRecipe(
                provider=pname,  # type: ignore[arg-type]
                model="test-model",
                recipe_revision=1,
                sampling_revision=1,
                prompt_hash="a" * 64,
                response_schema_hash="b" * 64,
            )
            self.assertEqual(rec.provider, pname)

    def test_ai_connections_status_settings_and_probe_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = AIConnections(Path(tmp))
            st = mgr.status()
            self.assertTrue(st["ok"])
            self.assertIn("settings", st)
            self.assertIn("codex", st)
            self.assertIn("api", st)
            self.assertEqual(st["provider"], "codex")
            self.assertEqual(set(st["providers"].keys()), {"codex", "claude", "gemini", "openai"})
            self.assertGreater(len(st["available_models"]), 0)

            for pname in ("claude", "gemini", "openai", "codex"):
                saved = mgr.save_settings(AIConnectionSettings(provider=pname))  # type: ignore[arg-type]
                self.assertEqual(saved["provider"], pname)
                self.assertEqual(mgr.settings().provider, pname)

            bad_probe = mgr.probe_model(provider="codex", model="nonexistent-invalid-model-xyz-999")
            self.assertFalse(bad_probe["ok"])
            self.assertTrue(bad_probe["error"])
            self.assertIn("latency_ms", bad_probe)
            self.assertIn("response_preview", bad_probe)

    def test_command_planner_offline_fallback_and_empty_rejection(self) -> None:
        with self.assertRaises(ValueError):
            resolve_command("   ", offline=True)

        res = resolve_command(
            "cắt khoảng lặng, bật phụ đề vàng nhấn mạnh từ khóa, thêm SFX và tăng tốc 1.15x",
            offline=True,
            draft_key="dk_test",
        )
        self.assertTrue(res["ok"])
        self.assertTrue(res["fallback_used"])
        types = {a["type"] for a in res["actions"]}
        self.assertIn("silence_cut", types)
        self.assertIn("text_effect_pack", types)
        self.assertIn("auto_sfx", types)
        self.assertIn("speed_sync", types)

    def test_claude_gemini_openai_http_error_redacts_secrets(self) -> None:
        fake_gem = "AIza" + "SyFakeSecretKey1234567890"
        with patch.dict(os.environ, {"GEMINI_API_KEY": fake_gem}):
            gem = get_provider("gemini")
            with patch("core.jewelry.ai_providers.gemini.requests.post") as mock_post:
                mock_post.side_effect = RuntimeError(f"Failed with {fake_gem}")
                res = gem.complete(CompletionRequest(prompt="hi"))
                self.assertFalse(res.ok)
                self.assertNotIn(fake_gem, res.error)

        fake_cla = "sk-ant-" + "FakeSecret123456"
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": fake_cla}):
            cla = get_provider("claude")
            with patch("core.jewelry.ai_providers.claude.requests.post") as mock_post:
                mock_post.side_effect = RuntimeError(f"Failed with {fake_cla}")
                res = cla.complete(CompletionRequest(prompt="hi"))
                self.assertFalse(res.ok)
                self.assertNotIn(fake_cla, res.error)

    def test_ai_provider_complete_success_mock(self) -> None:
        prov = get_provider("codex")
        with patch.object(
            prov,
            "complete",
            return_value=CompletionResult(
                ok=True, provider="codex", model="gpt-6.2-sol", text="OK", latency_ms=12.5
            ),
        ):
            probe = prov.probe_model("gpt-6.2-sol")
            self.assertTrue(probe.ok)
            self.assertEqual(probe.response_preview, "OK")
            self.assertEqual(probe.provider, "codex")

    def test_cross_provider_model_bleed_prevented_in_http_settings_and_providers(self) -> None:
        from core.jewelry.ai_connection_http import DeleteKeyRequest, handle_ai_connection
        from core.jewelry.ai_providers.claude import ClaudeProvider
        from core.jewelry.ai_providers.gemini import GeminiProvider
        from core.jewelry.ai_providers.openai_api import OpenAIProvider

        # Direct provider family rejection
        self.assertFalse(GeminiProvider(active_model="claude-3-5-haiku-latest").supports_model("claude-3-5-haiku-latest"))
        self.assertNotIn("claude-3-5-haiku-latest", GeminiProvider(active_model="claude-3-5-haiku-latest").available_models())
        self.assertFalse(ClaudeProvider(active_model="gemini-2.5-flash").supports_model("gemini-2.5-flash"))
        self.assertNotIn("gemini-2.5-flash", ClaudeProvider(active_model="gemini-2.5-flash").available_models())
        self.assertFalse(OpenAIProvider(active_model="claude-3-5-haiku-latest").supports_model("claude-3-5-haiku-latest"))
        self.assertNotIn("claude-3-5-haiku-latest", OpenAIProvider(active_model="claude-3-5-haiku-latest").available_models())

        # HTTP settings switch from claude (with model) -> gemini (without model)
        with tempfile.TemporaryDirectory() as tmp:
            mgr = AIConnections(Path(tmp))

            class _Headers:
                def get_all(self, name: str, default=None):
                    if name == "Host":
                        return ["127.0.0.1:8795"]
                    if name == "Content-Length":
                        return [str(self._length)]
                    return []

                def get(self, name: str, default=None):
                    if name == "Content-Length":
                        return str(self._length)
                    return default

                def get_content_type(self):
                    return "application/json"

            class _FakeConn:
                def settimeout(self, _t):
                    pass

            class _FakeStudio:
                ai_connections = mgr

            def _call_http(path: str, payload: dict) -> tuple[int, dict]:
                import io

                raw = json.dumps(payload).encode("utf-8")
                hdrs = _Headers()
                hdrs._length = len(raw)  # type: ignore[attr-defined]
                sent: list[tuple[int, dict]] = []

                class _Handler:
                    def __init__(self):
                        self.path = path
                        self.headers = hdrs
                        self.connection = _FakeConn()
                        self.rfile = io.BytesIO(raw)

                    def _check_editor_origin(self, *, navigation=False, local_only=True):
                        return None

                    def _send_json(self, code: int, body: dict):
                        sent.append((code, body))

                handled = handle_ai_connection(_FakeStudio(), _Handler(), post=True)
                self.assertTrue(handled)
                return sent[0]

            c1, r1 = _call_http(
                "/api/editor/ai-connection/settings",
                {"provider": "claude", "model": "claude-3-5-haiku-latest"},
            )
            self.assertEqual(c1, 200)
            self.assertEqual(r1["active_model"], "claude-3-5-haiku-latest")

            c2, r2 = _call_http(
                "/api/editor/ai-connection/settings",
                {"provider": "gemini"},
            )
            self.assertEqual(c2, 200)
            self.assertEqual(r2["provider"], "gemini")
            self.assertEqual(r2["settings"]["model"], "")
            self.assertEqual(r2["settings"]["claude_model"], "claude-3-5-haiku-latest")
            self.assertNotEqual(r2["active_model"], "claude-3-5-haiku-latest")
            self.assertTrue(r2["active_model"].startswith("gemini-"))

            c3, r3 = _call_http(
                "/api/editor/ai-connection/probe-model",
                {"provider": "gemini", "model": "claude-3-5-haiku-latest"},
            )
            self.assertEqual(c3, 200)
            self.assertFalse(r3["ok"])
            self.assertIn("không", r3["error"].lower())

            # delete-key optional key_name validation
            self.assertEqual(DeleteKeyRequest.model_validate({}).key_name, "OPENAI_API_KEY")
            self.assertEqual(
                DeleteKeyRequest.model_validate({"key_name": "GEMINI_API_KEY"}).key_name,
                "GEMINI_API_KEY",
            )

    def test_gemini_cli_ps1_wrapped_with_powershell(self) -> None:
        from subprocess import CompletedProcess

        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}):
            with patch("core.jewelry.ai_providers.gemini.CredentialStore.read", return_value=""):
                with patch("core.jewelry.ai_providers.gemini._find_gemini_cli", return_value=r"C:\npm\gemini.ps1"):
                    with patch("core.jewelry.ai_providers.gemini.subprocess.run") as mock_run:
                        mock_run.return_value = CompletedProcess(args=[], returncode=0, stdout=b"OK", stderr=b"")
                        res = get_provider("gemini").complete(CompletionRequest(prompt="ping"))
                        self.assertTrue(res.ok)
                        cmd = mock_run.call_args[0][0]
                        self.assertEqual(cmd[:4], ["powershell.exe", "-NoProfile", "-NonInteractive", "-File"])
                        self.assertEqual(cmd[4], r"C:\npm\gemini.ps1")


if __name__ == "__main__":
    unittest.main()
