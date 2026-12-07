"""Tier 5 Adversarial Regression Tests — Domain A (G1–G10, G12–G21).

Self-contained deterministic unittest suite using isolated temp directories,
mocked CredentialStore / HTTP / CLI transports, and SunnyE2EServerHarness
(supporting both Isolated mode and Live :8795 mode with 0 skips).
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from tests.e2e.helpers import E2EClient, SunnyE2EServerHarness


class _MemoryCredStore:
    def __init__(self, *args, **kwargs) -> None:
        self.data: dict[str, str] = {}

    def read(self, key: str) -> str:
        return self.data.get(key, "")

    def has(self, key: str) -> bool:
        return bool(self.data.get(key))

    def write(self, key: str, value: str) -> None:
        self.data[key] = value

    def delete(self, key: str) -> None:
        self.data.pop(key, None)


_HARNESS: SunnyE2EServerHarness | None = None


def setUpModule() -> None:
    global _HARNESS
    harness = SunnyE2EServerHarness(client_timeout=15.0)
    harness.start()
    _HARNESS = harness


def tearDownModule() -> None:
    global _HARNESS
    if _HARNESS is not None:
        _HARNESS.stop()
    _HARNESS = None


def _require_client() -> E2EClient:
    if _HARNESS is None or _HARNESS.client is None:
        raise RuntimeError("Tier 5 Domain A server harness is not initialized")
    return _HARNESS.client


class TestTier5DomainA(unittest.TestCase):
    """Adversarial regression coverage for Domain A gaps G1–G10 and G12–G21."""

    def test_g1_gemini_model_rejects_path_traversal_and_allows_clean_models_prefix(self) -> None:
        from pydantic import ValidationError

        from core.jewelry.ai_connections import AIConnectionSettings
        from core.jewelry.ai_providers.base import CompletionRequest
        from core.jewelry.ai_providers.gemini import GeminiProvider, _is_gemini_model

        traversal_payloads = (
            "gemini-2.5-flash/../../files",
            "models/gemini-2.5-flash/../secret",
            "models/a/b",
            "gemini-2.5-flash\\..\\files",
            "gemini-2.5..flash",
            "models/",
        )
        for bad_model in traversal_payloads:
            with self.assertRaises(ValidationError, msg=f"Should reject gemini_model={bad_model!r}"):
                AIConnectionSettings(provider="gemini", gemini_model=bad_model)
            with self.assertRaises(ValidationError, msg=f"Should reject model={bad_model!r}"):
                AIConnectionSettings(provider="gemini", model=bad_model)
            self.assertFalse(_is_gemini_model(bad_model))
            prov = GeminiProvider(active_model=bad_model)
            self.assertFalse(prov.supports_model(bad_model))
            with mock.patch("core.jewelry.ai_providers.gemini.requests.post") as mock_post, \
                 mock.patch.dict(os.environ, {"GEMINI_API_KEY": "gk-test-key"}):
                res = prov.complete(CompletionRequest(prompt="hi", model=bad_model))
                self.assertFalse(res.ok)
                mock_post.assert_not_called()

        valid_prefixed = AIConnectionSettings(provider="gemini", gemini_model="models/gemini-2.5-flash")
        self.assertEqual(valid_prefixed.gemini_model, "gemini-2.5-flash")
        self.assertTrue(_is_gemini_model("models/gemini-2.5-flash"))
        self.assertTrue(GeminiProvider().supports_model("models/gemini-2.5-flash"))

    def test_g2_malformed_provider_responses_return_clean_error_without_attribute_error(self) -> None:
        from core.jewelry.ai_providers.base import CompletionRequest
        from core.jewelry.ai_providers.codex_cli import CodexCLIProvider
        from core.jewelry.ai_providers.gemini import GeminiProvider
        from core.jewelry.ai_providers.openai_api import OpenAIProvider

        class _Resp:
            status_code = 200
            text = "{}"

            def __init__(self, payload: object) -> None:
                self._p = payload

            def json(self) -> object:
                return self._p

        for bad_openai in ({"choices": ["bad"]}, {"choices": [{"message": "bad"}]}, {"choices": [None]}, ["not_a_dict"]):
            with mock.patch("core.jewelry.ai_providers.openai_api.requests.post", return_value=_Resp(bad_openai)), \
                 mock.patch("core.jewelry.ai_providers.openai_api.CredentialStore", _MemoryCredStore), \
                 mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}):
                res = OpenAIProvider().complete(CompletionRequest(prompt="hi", model="gpt-4o"))
                self.assertFalse(res.ok)
                self.assertTrue(res.error)

        for bad_gemini in (
            {"candidates": ["bad"]},
            {"candidates": [{"content": "bad"}]},
            {"candidates": [{"content": {"parts": ["bad"]}}]},
            ["not_a_dict"],
        ):
            with mock.patch("core.jewelry.ai_providers.gemini.requests.post", return_value=_Resp(bad_gemini)), \
                 mock.patch("core.jewelry.ai_providers.gemini.CredentialStore", _MemoryCredStore), \
                 mock.patch.dict(os.environ, {"GEMINI_API_KEY": "gk-test"}):
                res = GeminiProvider().complete(CompletionRequest(prompt="hi", model="gemini-2.5-flash"))
                self.assertFalse(res.ok)
                self.assertTrue(res.error)

        malformed_ndjson = (
            b'"just_a_string"\n'
            b'{"type":"turn.completed","usage":"bad"}\n'
            b'{"type":"item.completed","item":"bad"}\n'
            b'{"type":"error","error":"str"}\n'
        )
        cp = mock.Mock(returncode=1, stdout=malformed_ndjson, stderr=b"")
        with mock.patch("core.jewelry.ai_providers.codex_cli._find_native_codex_exe", return_value="codex.exe"), \
             mock.patch("core.jewelry.ai_providers.codex_cli.discover_codex_models", return_value=["gpt-6.2-sol"]), \
             mock.patch("core.jewelry.ai_providers.codex_cli.subprocess.run", return_value=cp):
            res = CodexCLIProvider().complete(CompletionRequest(prompt="hi", model="gpt-6.2-sol"))
            self.assertFalse(res.ok)
            self.assertIn("str", res.error)

    def test_g2_http_ai_connection_sanitizes_unexpected_attribute_error(self) -> None:
        from core.jewelry.web_studio import StudioWebServer

        with tempfile.TemporaryDirectory() as td, \
             mock.patch("core.jewelry.ai_connections.CredentialStore", _MemoryCredStore), \
             mock.patch("core.jewelry.credentials.CredentialStore", _MemoryCredStore):
            root = Path(td)
            (root / "drafts").mkdir()
            (root / "store").mkdir()
            (root / "proj").mkdir()
            (root / "editor_home").mkdir()
            with mock.patch.dict(
                os.environ,
                {
                    "CAPCUT_JEWELRY_DRAFTS_DIR": str(root / "drafts"),
                    "SUNNY_EDITOR_HOME": str(root / "editor_home"),
                    "SUNNY_DRAFT_WORKSPACE": "0",
                },
            ):
                srv = StudioWebServer(
                    role="editor",
                    port=0,
                    store_root=root / "store",
                    project_root=str(root / "proj"),
                    mode="editor-local",
                )
                port = srv.server.server_port
                th = threading.Thread(target=srv.server.serve_forever, daemon=True)
                th.start()
                origin = f"http://127.0.0.1:{port}"
                try:
                    with mock.patch.object(
                        srv.ai_connections,
                        "probe_model",
                        side_effect=AttributeError("'str' object has no attribute 'get'"),
                    ):
                        req = urllib.request.Request(
                            f"{origin}/api/editor/ai-connection/probe-model",
                            data=b'{"provider":"openai","model":"gpt-4o"}',
                            headers={"Origin": origin, "Content-Type": "application/json"},
                            method="POST",
                        )
                        try:
                            with urllib.request.urlopen(req, timeout=5) as resp:
                                st = resp.status
                                body = resp.read().decode("utf-8")
                        except urllib.error.HTTPError as err:
                            with err:
                                st = err.code
                                body = err.read().decode("utf-8")
                    self.assertEqual(st, 400)
                    self.assertNotIn("has no attribute", body)
                    self.assertNotIn("Traceback", body)
                finally:
                    srv.server.shutdown()
                    srv.server.server_close()

    def test_g3_adaptive_color_skin_preset_switch_prunes_and_rejects_nan_bool(self) -> None:
        from core.jewelry.skills.builtins.adaptive_color_skin import run_skill

        draft = {
            "tracks": [
                {
                    "id": "v1",
                    "type": "video",
                    "segments": [{"id": "s1", "material_id": "m1", "extra_material_refs": []}],
                }
            ],
            "materials": {"videos": [{"id": "m1", "path": "a.mp4"}], "effects": []},
        }
        r1 = run_skill({"draft": draft}, params={"preset": "jewelry_natural"})
        self.assertTrue(r1["ok"])
        r2 = run_skill({"draft": r1["draft"]}, params={"preset": "warm_luxury"})
        self.assertTrue(r2["ok"])
        effects = r2["draft"]["materials"]["effects"]
        self.assertNotIn("clear", [e.get("type") for e in effects])
        self.assertEqual(sum(1 for e in effects if e.get("type") == "figure"), 4)
        seg_refs = set(r2["draft"]["tracks"][0]["segments"][0]["extra_material_refs"])
        fig_ids = {e["id"] for e in effects if e.get("type") == "figure"}
        self.assertEqual(fig_ids, fig_ids & seg_refs)

        r_nan = run_skill(
            {"draft": draft},
            params={
                "preset": "jewelry_natural",
                "hsl": {"red": [True, float("nan"), 10], "orange": {"hue": "bad", "saturation": float("nan")}},
                "brightness": float("nan"),
                "skin_smooth": float("inf"),
            },
        )
        self.assertTrue(r_nan["ok"])
        self.assertEqual(r_nan["basic_color"]["brightness"], 5.0)
        self.assertEqual(r_nan["skin"]["smooth"], 38.0)
        self.assertEqual(r_nan["hsl"]["red"]["lightness"], 10)
        self.assertEqual(r_nan["hsl"]["red"]["saturation"], 12)
        self.assertEqual(r_nan["hsl"]["orange"]["saturation"], 8)

    def test_g4_text_effect_pack_handles_null_fill_style_without_attribute_error(self) -> None:
        from core.jewelry.skills.builtins.text_effect_pack import run_skill

        draft = {
            "tracks": [
                {
                    "id": "t1",
                    "type": "text",
                    "segments": [
                        {"id": "seg1", "material_id": "m1", "target_timerange": {"start": 0, "duration": 1_000_000}}
                    ],
                }
            ],
            "materials": {
                "texts": [
                    {
                        "id": "m1",
                        "content": json.dumps(
                            {
                                "text": "Nhan vang 18k",
                                "styles": [{"range": [0, 13], "fill": None, "effectStyle": None}],
                            }
                        ),
                    }
                ]
            },
        }
        res = run_skill({"draft": draft}, params={"keywords": ["vang"], "highlight_color": "#FFEC17"})
        self.assertTrue(res["ok"])
        content_obj = json.loads(res["draft"]["materials"]["texts"][0]["content"])
        self.assertGreaterEqual(len(content_obj["styles"]), 2)
        hl_styles = [s for s in content_obj["styles"] if s.get("bold")]
        self.assertTrue(hl_styles)
        self.assertIn("color", hl_styles[0]["fill"]["content"]["solid"])

    def test_g5_failed_codex_probe_transitions_connected_state_to_error(self) -> None:
        from core.jewelry.ai_connections import AIConnections
        from core.jewelry.ai_providers.base import ProbeResult

        with tempfile.TemporaryDirectory() as td, \
             mock.patch("core.jewelry.ai_connections.CredentialStore", _MemoryCredStore), \
             mock.patch("core.jewelry.credentials.CredentialStore", _MemoryCredStore):
            conns = AIConnections(Path(td))
            conns.codex = {"state": "connected", "message": "ok", "checked_at": "old"}
            fake_prov = mock.Mock()
            fake_prov.supports_model.return_value = True
            fake_prov.probe_model.return_value = ProbeResult(
                ok=False, provider="codex", model="gpt-6.2-sol", error="Session expired"
            )
            with mock.patch("core.jewelry.ai_connections.get_provider", return_value=fake_prov), \
                 mock.patch("core.jewelry.ai_connections.find_codex_executable", return_value="codex.exe"):
                res = conns.probe_model(provider="codex", model="gpt-6.2-sol")
            self.assertFalse(res["ok"])
            self.assertEqual(conns.codex["state"], "error")
            self.assertEqual(res["providers"]["codex"]["state"], "error")

    def test_g6_non_dict_json_rejected_cleanly_across_ai_and_settings_endpoints(self) -> None:
        client = _require_client()
        for endpoint in (
            "/api/editor/ai-connection/probe-model",
            "/api/editor/ai-connection/settings",
            "/api/editor/ai-connection/command",
            "/api/editor/ai-connection/delete-key",
            "/api/settings/save",
        ):
            for bad_payload in ([], "str", 123):
                status, _, body = client.post_json(endpoint, bad_payload)
                self.assertEqual(status, 400, f"{endpoint} with {bad_payload!r} returned {status}: {body!r}")
                self.assertIsInstance(body, dict)
                err_txt = str(body.get("error") or "")
                self.assertNotIn("has no attribute", err_txt)

    def test_g7_upload_file_rejects_traversal_and_dot_filenames_before_creating_uuid_dir(self) -> None:
        client = _require_client()
        for bad_name in ("foo/..", "foo/.", "..", ".", ""):
            status, _, body = client.request(
                "POST",
                "/api/upload-file",
                raw_body=b"RIFF0000WAVE",
                headers={
                    "X-File-Name": bad_name,
                    "Content-Type": "application/octet-stream",
                },
            )
            self.assertEqual(status, 400, f"X-File-Name={bad_name!r} returned {status}: {body!r}")
            self.assertIsInstance(body, dict)
            err_txt = str(body.get("error") or "")
            self.assertNotIn("web_studio_uploads", err_txt)
            self.assertNotIn("Errno", err_txt)

        if _HARNESS is not None and not _HARNESS.is_live and _HARNESS.store_root is not None:
            staging = _HARNESS.store_root / "upload_staging"
            if staging.exists():
                self.assertEqual(list(staging.iterdir()), [], "No orphaned UUID staging directories should remain")

    def test_g8_animation_pack_and_auto_sfx_validate_ids_and_numeric_params(self) -> None:
        from core.jewelry.skills.builtins.animation_pack import animation_options
        from core.jewelry.skills.builtins.animation_pack import run_skill as run_anim
        from core.jewelry.skills.builtins.auto_sfx import run_skill as run_sfx

        draft = {
            "tracks": [
                {
                    "id": "v1",
                    "type": "video",
                    "segments": [
                        {
                            "id": "vs1",
                            "material_id": "vm1",
                            "target_timerange": {"start": 0, "duration": 2_000_000},
                            "extra_material_refs": [],
                        }
                    ],
                },
                {
                    "id": "t1",
                    "type": "text",
                    "segments": [
                        {
                            "id": "ts1",
                            "material_id": "tm1",
                            "target_timerange": {"start": 0, "duration": 2_000_000},
                            "extra_material_refs": [],
                        }
                    ],
                },
            ],
            "materials": {"videos": [{"id": "vm1", "path": "a.mp4"}], "texts": [{"id": "tm1", "content": "{}"}], "effects": []},
        }
        txt_in_id = next(iter(animation_options("in", media="text").keys()))
        txt_loop_id = next(iter(animation_options("loop", media="text").keys()))
        self.assertFalse(run_anim({"draft": draft}, params={"intro_id": txt_in_id})["ok"])
        self.assertFalse(run_anim({"draft": draft}, params={"outro_id": txt_loop_id})["ok"])
        self.assertFalse(run_anim({"draft": draft}, params={"duration_ms": "bad"})["ok"])
        self.assertFalse(run_anim({"draft": draft}, params={"duration_ms": True})["ok"])

        dur0 = run_anim({"draft": draft}, params={"preset": "luxury_subtle", "duration_ms": 0})
        self.assertTrue(dur0["ok"])
        self.assertEqual(dur0["draft"]["materials"]["material_animations"][0]["animations"][0]["duration"], 100_000)

        self.assertFalse(run_sfx({"draft": draft}, params={"min_gap_ms": "bad"})["ok"])
        self.assertFalse(run_sfx({"draft": draft}, params={"volume": "bad"})["ok"])
        self.assertFalse(run_sfx({"draft": draft}, params={"max_cues": True})["ok"])

    def test_g9_auto_sfx_reuses_empty_sfx_track_instead_of_duplicating(self) -> None:
        from core.jewelry.skills.builtins.auto_sfx import run_skill as run_sfx

        d_sfx = {
            "tracks": [
                {
                    "id": "v1",
                    "type": "video",
                    "segments": [
                        {"id": "vs1", "target_timerange": {"start": 0, "duration": 2_000_000}},
                        {"id": "vs2", "target_timerange": {"start": 2_000_000, "duration": 2_000_000}},
                    ],
                },
                {
                    "id": "t1",
                    "type": "text",
                    "segments": [
                        {"id": "ts1", "material_id": "tm1", "target_timerange": {"start": 0, "duration": 2_000_000}}
                    ],
                },
                {"id": "old_sfx", "type": "audio", "name": "SFX", "segments": []},
                {"id": "extra_empty_sfx", "type": "audio", "name": "SFX", "segments": []},
            ],
            "materials": {
                "texts": [{"id": "tm1", "content": json.dumps({"text": "Nhan kim cuong sang trong!"})}],
                "audios": [],
            },
        }
        res_sfx = run_sfx({"draft": d_sfx})
        self.assertTrue(res_sfx["ok"])
        self.assertGreaterEqual(res_sfx["sfx_count"], 1)
        sfx_tracks = [
            t
            for t in res_sfx["draft"]["tracks"]
            if t.get("type") == "audio" and str(t.get("name") or "").strip().casefold() == "sfx"
        ]
        self.assertEqual(len(sfx_tracks), 1)
        self.assertEqual(sfx_tracks[0]["id"], "old_sfx")
        self.assertGreaterEqual(len(sfx_tracks[0]["segments"]), 1)

    def test_g10_skills_run_returns_404_when_draft_key_missing(self) -> None:
        client = _require_client()
        for hook in ("apply_draft", "workbench_action"):
            status, _, body = client.post_json(
                "/api/editor/skills/run",
                {
                    "skill_id": "auto_sfx",
                    "hook": hook,
                    "draft_key": "nonexistent_draft_key_tier5_999",
                },
            )
            self.assertEqual(status, 404, f"skills/run hook={hook} returned {status}: {body!r}")
            self.assertIsInstance(body, dict)
            self.assertIs(body.get("ok"), False)

    def test_g12_command_planner_strict_schema_and_fenced_json_parsing(self) -> None:
        from core.jewelry.ai_providers.base import CompletionResult
        from core.jewelry.ai_providers.command_planner import (
            _COMMAND_SCHEMA,
            resolve_command,
        )
        from core.jewelry.ai_providers.openai_api import _schema_supports_strict

        params_schema = _COMMAND_SCHEMA["properties"]["actions"]["items"]["properties"]["params"]
        self.assertIs(params_schema.get("additionalProperties"), False)
        self.assertTrue(_schema_supports_strict(_COMMAND_SCHEMA))

        fenced_reply = (
            "```json\n"
            '{"summary": "Áp dụng màu và SFX", "actions": ['
            '{"type": "auto_sfx", "label": "Chèn SFX", "params": {"volume": 0.6, "preset": null}}]}\n'
            "```"
        )
        fake_provider = mock.Mock()
        fake_provider.default_model.return_value = "gpt-4o"
        fake_provider.complete.return_value = CompletionResult(
            ok=True,
            provider="openai",
            model="gpt-4o",
            text=fenced_reply,
            parsed_json=None,
            latency_ms=42.0,
        )
        with mock.patch("core.jewelry.ai_providers.command_planner.get_provider", return_value=fake_provider):
            res = resolve_command("thêm SFX", provider_override="openai")
        self.assertTrue(res["ok"])
        self.assertFalse(res["fallback_used"])
        self.assertEqual(res["summary"], "Áp dụng màu và SFX")
        self.assertEqual(res["actions"][0]["params"], {"volume": 0.6})

    def test_g13_build_weighted_words_handles_zero_and_dense_durations_safely(self) -> None:
        from core.jewelry.jobs import JewelryJobs

        self.assertEqual(JewelryJobs._build_weighted_words(["mot", "hai"], 0), [])
        self.assertEqual(JewelryJobs._build_weighted_words(["mot", "hai"], -5), [])

        dense = JewelryJobs._build_weighted_words(["mot", "hai", "ba", "bon", "nam"], 3)
        self.assertEqual(len(dense), 3)
        prev_end = 0
        for w in dense:
            self.assertGreaterEqual(w.start_us, prev_end)
            self.assertGreater(w.end_us, w.start_us)
            self.assertLessEqual(w.end_us, 3)
            prev_end = w.end_us
        self.assertEqual(prev_end, 3)
        self.assertEqual(" ".join(w.text for w in dense), "mot hai ba bon nam")

    def test_g14_daily_scan_works_without_store_env_and_parses_fenced_ai_json(self) -> None:
        from core.jewelry.ai_connections import AIConnectionSettings
        from core.jewelry.ai_providers.base import CompletionResult
        from core.jewelry.project import ContentSubmission, ProjectT
        from core.jewelry.web_studio import StudioWebServer

        with tempfile.TemporaryDirectory() as td, \
             mock.patch("core.jewelry.ai_connections.CredentialStore", _MemoryCredStore), \
             mock.patch("core.jewelry.credentials.CredentialStore", _MemoryCredStore):
            root = Path(td)
            proj_dir = root / "proj"
            proj_dir.mkdir()
            (root / "drafts").mkdir()
            (root / "store").mkdir()
            (root / "editor_home").mkdir()
            (root / "artifacts").mkdir()

            proj = ProjectT(proj_dir)
            proj.initialize()
            day = "2026-11-20"
            sub = proj.submit_script_only(
                ContentSubmission(
                    script="Vòng thạch anh tóc vàng lấp lánh dưới nắng nhẹ nhàng trên cổ tay.",
                    production_date=day,
                    title="Vong thach anh",
                )
            )
            cid = sub["content_id"]
            fenced_scan = (
                "```json\n"
                + json.dumps(
                    {
                        "production_date": day,
                        "items": [
                            {
                                "content_id": cid,
                                "audio_name": sub["audio_name"],
                                "product_name": "Vòng thạch anh tóc vàng",
                                "sku_id": "",
                                "color": "Vàng Kim",
                                "variant": "",
                                "other_attributes": "",
                                "script_summary": "Giới thiệu vòng thạch anh tóc vàng.",
                                "required_brolls": [
                                    {
                                        "beat_index": 1,
                                        "sentence_index": 1,
                                        "time_range": "00:00 - 00:04",
                                        "estimated_seconds": 4.0,
                                        "script_clause": "Vòng thạch anh tóc vàng lấp lánh dưới nắng.",
                                        "shot_title": "Macro vòng dưới nắng",
                                        "shot_description": "Quay cận sợi rutile ánh kim dưới nắng.",
                                        "priority": "high",
                                    }
                                ],
                            }
                        ],
                        "daily_shooting_summary": ["Quay macro vòng thạch anh tóc vàng"],
                    },
                    ensure_ascii=False,
                )
                + "\n```"
            )
            fake_claude = mock.Mock()
            fake_claude.complete.return_value = CompletionResult(
                ok=True,
                provider="claude",
                model="claude-sonnet-4-5",
                text=fenced_scan,
                parsed_json=None,
                latency_ms=25.0,
            )

            clean_env = {
                k: v
                for k, v in os.environ.items()
                if k not in {"SUNNY_STUDIO_STORE_ROOT", "CAPCUT_JEWELRY_FORCE_LOCAL_SCAN"}
            }
            clean_env["DRAFT_AI_ARTIFACT_DIR"] = str(root / "artifacts")
            clean_env["CAPCUT_JEWELRY_DRAFTS_DIR"] = str(root / "drafts")
            clean_env["SUNNY_EDITOR_HOME"] = str(root / "editor_home")
            clean_env["SUNNY_DRAFT_WORKSPACE"] = "0"
            clean_env["SUNNY_STUDIO_MODE"] = "both"

            with mock.patch.dict(os.environ, clean_env, clear=True):
                with mock.patch("core.jewelry.ai_providers.get_provider", return_value=fake_claude):
                    scan_res = proj.run_codex_daily_scan(
                        day,
                        ai_settings=AIConnectionSettings(provider="claude", claude_model="claude-sonnet-4-5"),
                    )
                self.assertEqual(scan_res["scanned_by"], "claude:claude-sonnet-4-5")

                with mock.patch(
                    "core.jewelry.ai_providers.get_provider",
                    side_effect=RuntimeError("unexpected provider crash"),
                ):
                    fb_res = proj.run_codex_daily_scan(day, allow_fallback=True)
                self.assertEqual(fb_res["scanned_by"], "local-rules")

                srv = StudioWebServer(
                    role="content",
                    port=0,
                    store_root=root / "store",
                    project_root=str(proj_dir),
                    mode="both",
                )
                srv.ai_connections.save_settings(
                    AIConnectionSettings(provider="claude", claude_model="claude-sonnet-4-5")
                )
                port = srv.server.server_port
                th = threading.Thread(target=srv.server.serve_forever, daemon=True)
                th.start()
                origin = f"http://127.0.0.1:{port}"
                try:
                    with mock.patch("core.jewelry.ai_providers.get_provider", return_value=fake_claude):
                        req = urllib.request.Request(
                            f"{origin}/api/content/run-daily-scan",
                            data=json.dumps({"project_root": str(proj_dir), "production_date": day}).encode("utf-8"),
                            headers={"Origin": origin, "Content-Type": "application/json"},
                            method="POST",
                        )
                        with urllib.request.urlopen(req, timeout=10) as resp:
                            status = resp.status
                            body = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(status, 200)
                    self.assertTrue(body["ok"])
                    self.assertEqual(body["result"]["scanned_by"], "claude:claude-sonnet-4-5")
                finally:
                    srv.server.shutdown()
                    srv.server.server_close()

    def test_g15_all_studio_post_routes_reject_non_dict_json_without_attribute_error(self) -> None:
        client = _require_client()
        routes = (
            "/api/content/check-tiktok-draft",
            "/api/content/set-production-mode",
            "/api/content/run-daily-scan",
            "/api/content/submit-single",
            "/api/content/update-script",
            "/api/content/attach-audio",
            "/api/content/submit-batch",
            "/api/content/delete",
            "/api/settings/preset/save",
            "/api/settings/preset/load",
            "/api/settings/queue",
            "/api/settings/preferences",
            "/api/settings/logo/verify",
            "/api/settings/credentials/save",
            "/api/settings/credentials/delete",
            "/api/settings/credentials/test",
            "/api/settings/import/create",
            "/api/settings/import/get",
            "/api/settings/import/remove-image",
            "/api/settings/import/apply",
            "/api/editor/quick-create-sku",
            "/api/editor/add-taxonomy",
            "/api/editor/submit-broll",
            "/api/editor/cleanup/preview",
            "/api/editor/cleanup-old-builds",
        )
        for endpoint in routes:
            for bad_payload in ([], "str", 123):
                status, _, body = client.post_json(endpoint, bad_payload)
                self.assertEqual(status, 400, f"{endpoint} with {bad_payload!r} returned {status}: {body!r}")
                self.assertIsInstance(body, dict)
                err_txt = str(body.get("error") or "")
                self.assertNotIn("has no attribute", err_txt)
                self.assertNotIn("NoneType", err_txt)
                self.assertNotIn("Traceback", err_txt)
            status, _, body = client.request(
                "POST",
                endpoint,
                raw_body=b"null",
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(status, 400, f"{endpoint} with JSON null returned {status}: {body!r}")
            self.assertIsInstance(body, dict)
            err_txt = str(body.get("error") or "")
            self.assertNotIn("has no attribute", err_txt)
            self.assertNotIn("NoneType", err_txt)
            self.assertNotIn("Traceback", err_txt)

        for endpoint in ("/api/settings/preferences", "/api/content/check-tiktok-draft"):
            status, _, body = client.request(
                "POST",
                endpoint,
                raw_body=b'{"bad": NaN}',
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(status, 400, f"{endpoint} with NaN JSON returned {status}: {body!r}")
            self.assertIsInstance(body, dict)

    def test_g16_upload_file_rejects_windows_reserved_and_trailing_dot_names(self) -> None:
        client = _require_client()
        bad_names = (
            "NUL",
            "CON.txt",
            "con.mp4",
            "AUX",
            "PRN",
            "COM1",
            "LPT9",
            "test.",
            "test ",
            "test%20",
            "a%0db.txt",
            "foo/",
        )
        for bad_name in bad_names:
            status, _, body = client.request(
                "POST",
                "/api/upload-file",
                raw_body=b"RIFF0000WAVE",
                headers={
                    "X-File-Name": bad_name,
                    "Content-Type": "application/octet-stream",
                },
            )
            self.assertEqual(status, 400, f"X-File-Name={bad_name!r} returned {status}: {body!r}")
            self.assertIsInstance(body, dict)
            err_txt = str(body.get("error") or "")
            self.assertNotIn("web_studio_uploads", err_txt)
            self.assertNotIn("Errno", err_txt)

        if _HARNESS is not None and not _HARNESS.is_live and _HARNESS.store_root is not None:
            staging = _HARNESS.store_root / "web_studio_uploads"
            if staging.exists():
                self.assertEqual(list(staging.iterdir()), [], "No orphaned UUID staging directories should remain")

    def test_g17_skills_reject_infinity_nan_and_handle_null_extra_material_refs(self) -> None:
        from core.jewelry.skills.builtins.adaptive_color_skin import (
            run_skill as run_color,
        )
        from core.jewelry.skills.builtins.animation_pack import run_skill as run_anim
        from core.jewelry.skills.builtins.auto_sfx import run_skill as run_sfx
        from core.jewelry.skills.builtins.text_effect_pack import run_skill as run_text
        from core.jewelry.web_studio import StudioWebServer

        null_refs_draft = {
            "duration": 3_000_000,
            "tracks": [
                {
                    "id": "v1",
                    "type": "video",
                    "segments": [
                        {
                            "id": "vs1",
                            "material_id": "vm1",
                            "target_timerange": {"start": 0, "duration": 2_000_000},
                            "extra_material_refs": None,
                        }
                    ],
                },
                {
                    "id": "t1",
                    "type": "text",
                    "segments": [
                        {
                            "id": "ts1",
                            "material_id": "tm1",
                            "target_timerange": {"start": 0, "duration": 2_000_000},
                            "extra_material_refs": None,
                        }
                    ],
                },
            ],
            "materials": {
                "videos": [{"id": "vm1", "path": "a.mp4"}],
                "texts": [{"id": "tm1", "content": json.dumps({"text": "Nhan vang 18k", "styles": 123})}],
                "audios": [],
                "effects": [],
            },
        }

        self.assertFalse(run_anim({"draft": null_refs_draft}, params={"duration_ms": float("inf")})["ok"])
        self.assertFalse(run_anim({"draft": null_refs_draft}, params={"duration_ms": float("nan")})["ok"])
        self.assertFalse(run_sfx({"draft": null_refs_draft}, params={"min_gap_ms": float("inf")})["ok"])
        self.assertFalse(run_sfx({"draft": null_refs_draft}, params={"max_cues": float("inf")})["ok"])
        self.assertFalse(run_sfx({"draft": null_refs_draft}, params={"volume": float("nan")})["ok"])

        sfx_nan_beats = run_sfx(
            {"draft": null_refs_draft, "beats": [float("nan"), float("inf"), 0.5]}
        )
        self.assertTrue(sfx_nan_beats["ok"])

        self.assertTrue(run_anim({"draft": null_refs_draft})["ok"])
        self.assertTrue(run_text({"draft": null_refs_draft}, params={"keywords": ["vang"]})["ok"])
        self.assertTrue(run_color({"draft": null_refs_draft})["ok"])

        with tempfile.TemporaryDirectory() as td, \
             mock.patch("core.jewelry.ai_connections.CredentialStore", _MemoryCredStore), \
             mock.patch("core.jewelry.credentials.CredentialStore", _MemoryCredStore):
            root = Path(td)
            (root / "drafts").mkdir()
            (root / "store").mkdir()
            (root / "proj").mkdir()
            (root / "editor_home").mkdir()
            ext_dir = root / "ext_nan"
            ext_dir.mkdir()
            (ext_dir / "skill.json").write_text(
                json.dumps(
                    {
                        "id": "ext_nan",
                        "name": "Ext NaN Test",
                        "version": "1.0.0",
                        "hooks": ["workbench_action"],
                        "entrypoint": "entry.py:run_skill",
                    }
                ),
                encoding="utf-8",
            )
            (ext_dir / "entry.py").write_text(
                "def run_skill(context, params=None):\n"
                "    return {'ok': True, 'val': float('nan')}\n",
                encoding="utf-8",
            )
            with mock.patch.dict(
                os.environ,
                {
                    "CAPCUT_JEWELRY_DRAFTS_DIR": str(root / "drafts"),
                    "SUNNY_EDITOR_HOME": str(root / "editor_home"),
                    "SUNNY_DRAFT_WORKSPACE": "0",
                },
            ):
                srv = StudioWebServer(
                    role="editor",
                    port=0,
                    store_root=root / "store",
                    project_root=str(root / "proj"),
                    mode="editor-local",
                )
                srv.skills.register(str(ext_dir), enable=True)
                port = srv.server.server_port
                th = threading.Thread(target=srv.server.serve_forever, daemon=True)
                th.start()
                origin = f"http://127.0.0.1:{port}"
                try:
                    req = urllib.request.Request(
                        f"{origin}/api/editor/skills/run",
                        data=json.dumps(
                            {
                                "skill_id": "ext_nan",
                                "hook": "workbench_action",
                                "draft": {"tracks": []},
                            }
                        ).encode("utf-8"),
                        headers={"Origin": origin, "Content-Type": "application/json"},
                        method="POST",
                    )
                    try:
                        with urllib.request.urlopen(req, timeout=5) as resp:
                            st = resp.status
                            raw_resp = resp.read().decode("utf-8")
                    except urllib.error.HTTPError as err:
                        with err:
                            st = err.code
                            raw_resp = err.read().decode("utf-8")

                    self.assertEqual(st, 400)

                    def _reject_const(tok: str) -> None:
                        raise ValueError(f"Invalid JSON constant: {tok}")

                    parsed = json.loads(raw_resp, parse_constant=_reject_const)
                    self.assertIs(parsed.get("ok"), False)
                finally:
                    srv.server.shutdown()
                    srv.server.server_close()

    def test_g18_skills_handle_null_containers_extreme_floats_and_cli_path_context(self) -> None:
        from core.jewelry.skills.adapters import execute_external_skill
        from core.jewelry.skills.builtins.adaptive_color_skin import (
            run_skill as run_color,
        )
        from core.jewelry.skills.builtins.animation_pack import run_skill as run_anim
        from core.jewelry.skills.builtins.auto_sfx import run_skill as run_sfx
        from core.jewelry.skills.builtins.text_effect_pack import run_skill as run_text

        null_containers_draft = {
            "duration": 3_000_000,
            "tracks": None,
            "materials": None,
        }
        for skill_id, fn in (
            ("auto_sfx", run_sfx),
            ("animation_pack", run_anim),
            ("text_effect_pack", run_text),
            ("adaptive_color_skin", run_color),
        ):
            res = fn({"draft": null_containers_draft, "duration_us": 3_000_000, "beats": [0.5]})
            self.assertTrue(res["ok"], f"{skill_id} failed on null containers: {res!r}")
            self.assertIsInstance(res["draft"]["tracks"], list)
            self.assertIsInstance(res["draft"]["materials"], dict)

        client = _require_client()
        for skill_id in ("auto_sfx", "animation_pack", "text_effect_pack", "adaptive_color_skin"):
            st, _, body = client.post_json(
                "/api/editor/skills/run",
                {
                    "skill_id": skill_id,
                    "hook": "apply_draft",
                    "draft": null_containers_draft,
                },
            )
            self.assertEqual(st, 200, f"skills/run {skill_id} returned {st}: {body!r}")
            self.assertIs(body.get("ok"), True, f"skills/run {skill_id} body={body!r}")

        extreme_sfx = run_sfx(
            {
                "draft": {"duration": 4_000_000, "tracks": [], "materials": None},
                "beats": [{"time": 1e305}, {"time": 0.5}],
                "captions": [{"start": 1e305, "duration": 1.0}, {"start": 1.0, "duration": 1.0}],
            }
        )
        self.assertTrue(extreme_sfx["ok"])
        self.assertGreaterEqual(extreme_sfx["sfx_count"], 1)

        bad_flag_draft = {
            "tracks": [
                {
                    "id": "v1",
                    "type": "video",
                    "flag": "bad",
                    "segments": [
                        {
                            "id": "vs1",
                            "material_id": "vm1",
                            "target_timerange": {"start": 0, "duration": 2_000_000},
                            "extra_material_refs": [],
                        }
                    ],
                },
                {
                    "id": "t1",
                    "type": "text",
                    "segments": [
                        {
                            "id": "ts1",
                            "material_id": "tm1",
                            "target_timerange": {"start": 0, "duration": 2_000_000},
                            "extra_material_refs": [],
                        }
                    ],
                },
            ],
            "materials": {
                "videos": [{"id": "vm1", "path": "a.mp4", "check_flag": "bad"}],
                "texts": [{"id": "tm1", "content": json.dumps({"text": "Nhan vang 18k", "styles": []}), "check_flag": "bad"}],
                "effects": [],
            },
        }
        res_txt = run_text({"draft": bad_flag_draft}, params={"keywords": ["vang"]})
        self.assertTrue(res_txt["ok"])
        self.assertEqual(res_txt["draft"]["materials"]["texts"][0]["check_flag"], 7 | 64)

        res_col = run_color({"draft": bad_flag_draft})
        self.assertTrue(res_col["ok"])
        self.assertEqual(
            res_col["draft"]["materials"]["videos"][0]["check_flag"],
            62978047 | 0x01000010,
        )

        with tempfile.TemporaryDirectory() as td:
            skill_dir = Path(td)
            sample_path = skill_dir / "nested" / "clip.mp4"
            (skill_dir / "cli_echo.py").write_text(
                "import json, sys\n"
                "payload = json.load(sys.stdin)\n"
                "print(json.dumps({'ok': True, 'received_path': payload.get('sample_path')}))\n",
                encoding="utf-8",
            )
            cli_res = execute_external_skill(
                skill_dir,
                "cli_echo.py",
                {"sample_path": sample_path},
            )
            self.assertTrue(cli_res["ok"], f"CLI skill failed with Path in context: {cli_res!r}")
            self.assertEqual(cli_res["received_path"], str(sample_path))

    def test_g19_providers_ignore_non_int_usage_tokens_without_validation_error(self) -> None:
        from subprocess import CompletedProcess

        from core.jewelry.ai_providers.base import CompletionRequest
        from core.jewelry.ai_providers.claude import ClaudeProvider
        from core.jewelry.ai_providers.codex_cli import CodexCLIProvider
        from core.jewelry.ai_providers.gemini import GeminiProvider
        from core.jewelry.ai_providers.openai_api import OpenAIProvider
        from core.jewelry.web_studio import StudioWebServer

        class _Resp:
            status_code = 200
            text = "{}"

            def __init__(self, payload: object) -> None:
                self._p = payload

            def json(self) -> object:
                return self._p

        with mock.patch(
            "core.jewelry.ai_providers.openai_api.requests.post",
            return_value=_Resp(
                {
                    "choices": [{"message": {"content": "OK"}}],
                    "usage": {"prompt_tokens": "bad", "completion_tokens": True},
                }
            ),
        ), mock.patch("core.jewelry.ai_providers.openai_api.CredentialStore", _MemoryCredStore), \
           mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}):
            res_o = OpenAIProvider().complete(CompletionRequest(prompt="hi", model="gpt-4o"))
        self.assertTrue(res_o.ok)
        self.assertIsNone(res_o.input_tokens)
        self.assertIsNone(res_o.output_tokens)

        with mock.patch(
            "core.jewelry.ai_providers.claude.requests.post",
            return_value=_Resp(
                {
                    "content": [{"type": "text", "text": "OK"}],
                    "usage": {"input_tokens": "42", "output_tokens": "bad"},
                }
            ),
        ), mock.patch("core.jewelry.ai_providers.claude.CredentialStore", _MemoryCredStore), \
           mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-ant-test"}):
            res_c = ClaudeProvider().complete(
                CompletionRequest(prompt="hi", model="claude-3-5-haiku-latest")
            )
        self.assertTrue(res_c.ok)
        self.assertEqual(res_c.input_tokens, 42)
        self.assertIsNone(res_c.output_tokens)

        with mock.patch(
            "core.jewelry.ai_providers.gemini.requests.post",
            return_value=_Resp(
                {
                    "candidates": [{"content": {"parts": [{"text": "OK"}]}}],
                    "usageMetadata": {"promptTokenCount": "bad", "candidatesTokenCount": float("nan")},
                }
            ),
        ), mock.patch("core.jewelry.ai_providers.gemini.CredentialStore", _MemoryCredStore), \
           mock.patch.dict(os.environ, {"GEMINI_API_KEY": "gk-test"}):
            res_g = GeminiProvider().complete(CompletionRequest(prompt="hi", model="gemini-2.5-flash"))
        self.assertTrue(res_g.ok)
        self.assertIsNone(res_g.input_tokens)
        self.assertIsNone(res_g.output_tokens)

        ndjson = (
            b'{"type":"item.completed","item":{"type":"agent_message","text":"OK"}}\n'
            b'{"type":"turn.completed","usage":{"input_tokens":"bad","output_tokens":"17"}}\n'
        )
        cp = CompletedProcess(args=[], returncode=0, stdout=ndjson, stderr=b"")
        with mock.patch("core.jewelry.ai_providers.codex_cli._find_native_codex_exe", return_value="codex.exe"), \
             mock.patch("core.jewelry.ai_providers.codex_cli.discover_codex_models", return_value=["gpt-6.2-sol"]), \
             mock.patch("core.jewelry.ai_providers.codex_cli.subprocess.run", return_value=cp):
            res_x = CodexCLIProvider().complete(CompletionRequest(prompt="hi", model="gpt-6.2-sol"))
        self.assertTrue(res_x.ok)
        self.assertIsNone(res_x.input_tokens)
        self.assertEqual(res_x.output_tokens, 17)

        with tempfile.TemporaryDirectory() as td, \
             mock.patch("core.jewelry.ai_connections.CredentialStore", _MemoryCredStore), \
             mock.patch("core.jewelry.credentials.CredentialStore", _MemoryCredStore), \
             mock.patch("core.jewelry.ai_providers.openai_api.CredentialStore", _MemoryCredStore):
            root = Path(td)
            for sub in ("drafts", "store", "proj", "editor_home"):
                (root / sub).mkdir()
            with mock.patch.dict(
                os.environ,
                {
                    "CAPCUT_JEWELRY_DRAFTS_DIR": str(root / "drafts"),
                    "SUNNY_EDITOR_HOME": str(root / "editor_home"),
                    "SUNNY_DRAFT_WORKSPACE": "0",
                    "OPENAI_API_KEY": "sk-test",
                },
            ):
                srv = StudioWebServer(
                    role="editor",
                    port=0,
                    store_root=root / "store",
                    project_root=str(root / "proj"),
                    mode="editor-local",
                )
                port = srv.server.server_port
                th = threading.Thread(target=srv.server.serve_forever, daemon=True)
                th.start()
                origin = f"http://127.0.0.1:{port}"
                try:
                    with mock.patch(
                        "core.jewelry.ai_providers.openai_api.requests.post",
                        return_value=_Resp(
                            {
                                "choices": [{"message": {"content": "OK"}}],
                                "usage": {"prompt_tokens": "bad", "completion_tokens": "bad"},
                            }
                        ),
                    ):
                        req = urllib.request.Request(
                            f"{origin}/api/editor/ai-connection/probe-model",
                            data=b'{"provider":"openai","model":"gpt-4o"}',
                            headers={"Origin": origin, "Content-Type": "application/json"},
                            method="POST",
                        )
                        with urllib.request.urlopen(req, timeout=5) as resp:
                            st = resp.status
                            body = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(st, 200)
                    self.assertTrue(body["ok"])
                finally:
                    srv.server.shutdown()
                    srv.server.server_close()

    def test_g20_gemini_cli_handles_large_prompt_without_cmd_length_error(self) -> None:
        from subprocess import CompletedProcess

        from core.jewelry.ai_providers.base import CompletionRequest
        from core.jewelry.ai_providers.gemini import GeminiProvider

        large_prompt = "x" * 12000
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}), \
             mock.patch("core.jewelry.ai_providers.gemini.CredentialStore", _MemoryCredStore), \
             mock.patch("core.jewelry.ai_providers.gemini._find_gemini_cli", return_value=r"C:\npm\gemini.cmd"), \
             mock.patch("core.jewelry.ai_providers.gemini.subprocess.run") as mock_run:
            mock_run.return_value = CompletedProcess(args=[], returncode=0, stdout=b"OK", stderr=b"")
            res = GeminiProvider().complete(
                CompletionRequest(prompt=large_prompt, system_prompt="sys", model="gemini-2.5-flash")
            )
        self.assertTrue(res.ok, f"Gemini CLI failed: {res!r}")
        cmd = mock_run.call_args[0][0]
        self.assertLess(sum(len(str(part)) for part in cmd), 512)
        self.assertNotIn(large_prompt, cmd)
        self.assertEqual(mock_run.call_args.kwargs["input"], f"sys\n\n{large_prompt}".encode())

    def test_g21_studio_nested_field_types_audio_staging_cleanup_and_corrupt_build_task_resilience(self) -> None:
        import base64

        from core.jewelry.web_studio import StudioWebServer

        client = _require_client()
        malformed_cases = (
            ("/api/content/submit-batch", {"submitted_by": None, "items": ["not_a_dict"]}),
            ("/api/content/submit-batch", {"submitted_by": 123, "items": "not_a_list"}),
            ("/api/editor/add-taxonomy", {"category": None, "value": None, "code": None}),
            ("/api/editor/remove-taxonomy", {"category": None, "value": None}),
            ("/api/editor/add-taxonomy-group", {"group_name": None, "initial_values": "bad"}),
            ("/api/editor/remove-taxonomy-group", {"group_name": None}),
            ("/api/editor/rename-taxonomy-group", {"category": None, "new_label": None}),
            ("/api/editor/clear-taxonomy", {"category": None}),
            (
                "/api/settings/import/apply",
                {
                    "import_id": "abc",
                    "configuration": {"version": 1},
                    "values": ["bad"],
                },
            ),
            (
                "/api/settings/import/apply",
                {
                    "import_id": "abc",
                    "configuration": {"version": 1},
                    "values": {"brightness": "bad"},
                },
            ),
            ("/api/settings/queue", {"concurrency": None}),
            ("/api/settings/queue", {"concurrency": True}),
        )
        for endpoint, payload in malformed_cases:
            st, _, body = client.post_json(endpoint, payload)
            self.assertEqual(st, 400, f"{endpoint} with {payload!r} returned {st}: {body!r}")
            self.assertIsInstance(body, dict)
            err_txt = str(body.get("error") or "")
            self.assertTrue(err_txt)
            self.assertNotIn("has no attribute", err_txt)
            self.assertNotIn("NoneType", err_txt)
            self.assertNotIn("int() argument", err_txt)
            self.assertNotIn("Traceback", err_txt)

        with tempfile.TemporaryDirectory() as td, \
             mock.patch("core.jewelry.ai_connections.CredentialStore", _MemoryCredStore), \
             mock.patch("core.jewelry.credentials.CredentialStore", _MemoryCredStore):
            root = Path(td)
            store_dir = root / "store"
            for sub in ("drafts", "store", "proj", "editor_home"):
                (root / sub).mkdir()
            (store_dir / "build_tasks").mkdir()
            (store_dir / "build_tasks" / "corrupt.json").write_text("{bad json", encoding="utf-8")
            (store_dir / "build_tasks" / "non_dict.json").write_text("[]", encoding="utf-8")
            with mock.patch.dict(
                os.environ,
                {
                    "CAPCUT_JEWELRY_DRAFTS_DIR": str(root / "drafts"),
                    "SUNNY_EDITOR_HOME": str(root / "editor_home"),
                    "SUNNY_DRAFT_WORKSPACE": "0",
                },
            ):
                srv = StudioWebServer(
                    role="editor",
                    port=0,
                    store_root=store_dir,
                    project_root=str(root / "proj"),
                    mode="both",
                )
                self.assertEqual(srv.build_tasks.list(str(root / "proj")), [])
                port = srv.server.server_port
                th = threading.Thread(target=srv.server.serve_forever, daemon=True)
                th.start()
                origin = f"http://127.0.0.1:{port}"
                b64_audio = base64.b64encode(b"RIFF0000WAVE").decode("ascii")
                try:
                    for bad_audio_payload in (
                        {
                            "project_root": str(root / "proj"),
                            "script": "Kich ban test audio",
                            "audio_name": "NUL.wav",
                            "audio_base64": b64_audio,
                        },
                        {
                            "project_root": str(root / "proj"),
                            "script": "Kich ban test audio",
                            "audio_name": "test.",
                            "audio_base64": b64_audio,
                        },
                        {
                            "project_root": str(root / "proj"),
                            "production_date": "not-a-date",
                            "script": "Kich ban test audio",
                            "audio_name": "valid_voice.wav",
                            "audio_base64": b64_audio,
                        },
                    ):
                        req = urllib.request.Request(
                            f"{origin}/api/content/submit-single",
                            data=json.dumps(bad_audio_payload).encode("utf-8"),
                            headers={"Origin": origin, "Content-Type": "application/json"},
                            method="POST",
                        )
                        try:
                            with urllib.request.urlopen(req, timeout=5) as resp:
                                st = resp.status
                                raw_resp = resp.read().decode("utf-8")
                        except urllib.error.HTTPError as err:
                            with err:
                                st = err.code
                                raw_resp = err.read().decode("utf-8")
                        self.assertEqual(st, 400, f"submit-single {bad_audio_payload!r} returned {st}: {raw_resp}")
                    self.assertEqual(
                        list((store_dir / "web_studio_uploads").iterdir()),
                        [],
                        "Rejected submit-single audio_base64 requests must not leave orphan staging dirs",
                    )
                finally:
                    srv.server.shutdown()
                    srv.server.server_close()


if __name__ == "__main__":
    unittest.main()
