"""Tier 2 Opaque-Box E2E Boundary & Corner-Case Tests: AI, Open Skills, 8-Step Skills, UX/UI & Safety (F7-F10, F12).

Covers >= 26 distinct boundary & negative test cases across Features F7, F8, F9, F10, and F12.
Uses Python stdlib unittest + tests.e2e.helpers ONLY (zero top-level core.* imports before harness init).
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from uuid import uuid4

from tests.e2e.helpers import (
    REPO_ROOT,
    E2EClient,
    EnvSafetyGuard,
    MediaFixtureFactory,
    SunnyE2EServerHarness,
    UIAuditHelper,
)

_HARNESS: SunnyE2EServerHarness | None = None
_FACTORY: MediaFixtureFactory | None = None


def setUpModule() -> None:
    global _HARNESS, _FACTORY
    harness = SunnyE2EServerHarness(client_timeout=15.0)
    harness.start()
    try:
        assert harness.fixtures_dir is not None
        factory = MediaFixtureFactory(harness.fixtures_dir)
    except Exception:
        harness.stop()
        raise
    _HARNESS = harness
    _FACTORY = factory


def tearDownModule() -> None:
    global _HARNESS, _FACTORY
    if _HARNESS is not None:
        _HARNESS.stop()
    _HARNESS = None
    _FACTORY = None


def _require_harness() -> tuple[SunnyE2EServerHarness, E2EClient, MediaFixtureFactory]:
    if _HARNESS is None or _HARNESS.client is None or _FACTORY is None:
        raise RuntimeError("Tier 2 module harness is not initialized")
    return _HARNESS, _HARNESS.client, _FACTORY


def _cleanup_registered_skill(client: E2EClient, skill_id: str) -> None:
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


class _TagBalanceParser(HTMLParser):
    VOID_TAGS = frozenset(
        {
            "area",
            "base",
            "br",
            "col",
            "embed",
            "hr",
            "img",
            "input",
            "link",
            "meta",
            "param",
            "source",
            "track",
            "wbr",
        }
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.empty_script_srcs: list[dict[str, str]] = []
        self.unclosed_mismatches: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v if v is not None else "") for k, v in attrs}
        if t == "script" and "src" in attr_map and not attr_map["src"].strip():
            self.empty_script_srcs.append(attr_map)
        if t not in self.VOID_TAGS:
            self.stack.append(t)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self.VOID_TAGS:
            return
        if t in self.stack:
            while self.stack:
                popped = self.stack.pop()
                if popped == t:
                    break
        else:
            self.unclosed_mismatches.append(f"unexpected </{t}>")


# ===========================================================================
# F7 Boundary Tests (6)
# ===========================================================================


class TestF7MultiModelAIBoundaries(unittest.TestCase):
    def test_f7_ai_connection_settings_rejects_unsupported_provider(self) -> None:
        _, client, _ = _require_harness()
        st, _, body = client.post_json(
            "/api/editor/ai-connection/settings",
            {"provider": "unknown_llm"},
        )
        self.assertIn(st, (400, 422), f"Unsupported provider must be rejected 400/422, got {st}: {body!r}")
        self.assertEqual(body.get("ok"), False)

        st_status, _, status_body = client.get_json("/api/editor/ai-connection/status")
        self.assertEqual(st_status, 200)
        cur_provider = (
            status_body.get("provider")
            or (status_body.get("settings") or {}).get("provider")
            or ""
        )
        self.assertNotEqual(cur_provider, "unknown_llm")

    def test_f7_ai_connection_check_codex_rejects_extra_keys(self) -> None:
        _, client, _ = _require_harness()
        st, _, body = client.post_json(
            "/api/editor/ai-connection/check-codex",
            {"extra_forbidden_field": True},
        )
        self.assertIn(st, (400, 422), f"EmptyRequest must reject extra keys, got {st}: {body!r}")
        self.assertEqual(body.get("ok"), False)

    def test_f7_ai_connection_probe_model_invalid_model_returns_error_without_500(self) -> None:
        _, client, _ = _require_harness()
        st, _, body = client.post_json(
            "/api/editor/ai-connection/probe-model",
            {
                "provider": "codex",
                "model": "nonexistent-invalid-model-xyz-999",
                "codex_model": "nonexistent-invalid-model-xyz-999",
            },
        )
        self.assertNotEqual(st, 500)
        self.assertIsInstance(body, dict)
        self.assertEqual(
            body.get("ok"),
            False,
            f"probe-model on invalid model must report ok=False per M3 contract, got {body!r}",
        )
        self.assertTrue(
            str(body.get("error") or "").strip(),
            f"probe-model failure must include non-empty error field: {body!r}",
        )

    def test_f7_ai_connection_command_empty_prompt_returns_400(self) -> None:
        _, client, _ = _require_harness()
        for payload in ({"command": ""}, {"command": "   "}, {}):
            st, _, body = client.post_json("/api/editor/ai-connection/command", payload)
            self.assertIn(
                st,
                (400, 422),
                f"Empty command on /api/editor/ai-connection/command must return 400/422, got {st}: {body!r}",
            )
            self.assertIsInstance(body, dict)
            self.assertEqual(body.get("ok"), False)

    def test_f7_ai_connection_command_deterministic_fallback_when_offline(self) -> None:
        _, client, _ = _require_harness()
        st, _, body = client.post_json(
            "/api/editor/ai-connection/command",
            {
                "command": "cắt khoảng lặng, thêm phụ đề và thêm SFX",
                "offline": True,
                "context": {"mode": "test_offline"},
            },
        )
        self.assertEqual(
            st,
            200,
            f"AI command deterministic offline fallback must return 200 per M3 contract, got {st}: {body!r}",
        )
        self.assertIsInstance(body, dict)
        self.assertTrue(body.get("ok"))

    def test_f7_ai_connection_settings_rejects_invalid_reasoning_effort(self) -> None:
        _, client, _ = _require_harness()
        st, _, body = client.post_json(
            "/api/editor/ai-connection/settings",
            {
                "codex_reasoning_effort": "invalid_effort_999",
                "reasoning_effort": "invalid_effort_999",
            },
        )
        self.assertIn(st, (400, 422), f"Invalid reasoning_effort must be rejected 400/422, got {st}: {body!r}")
        self.assertEqual(body.get("ok"), False)


# ===========================================================================
# F8 Boundary Tests (6)
# ===========================================================================


class TestF8OpenSkillRegistryBoundaries(unittest.TestCase):
    def test_f8_skills_register_nonexistent_directory_rejected(self) -> None:
        harness, client, _ = _require_harness()
        assert harness.fixtures_dir is not None
        missing_dir = harness.fixtures_dir / f"missing_skill_{uuid4().hex}"
        st, _, body = client.post_json(
            "/api/editor/skills/register",
            {"path": str(missing_dir)},
        )
        self.assertIn(st, (400, 404, 422))
        self.assertIsInstance(body, dict)
        self.assertNotIn("Không hỗ trợ API", str(body.get("error") or ""))
        self.assertEqual(body.get("ok"), False)

    def test_f8_skills_register_malformed_skill_json_rejected_400_or_422(self) -> None:
        _, client, _ = _require_harness()
        with tempfile.TemporaryDirectory(prefix="sunny_f8_bad_skill_") as tmp:
            tmp_path = Path(tmp)
            # Case 1: Invalid JSON syntax
            bad_json_dir = MediaFixtureFactory.create_temp_skill_dir(
                tmp_path, skill_id="bad_json_skill", valid=False
            )
            st1, _, b1 = client.post_json(
                "/api/editor/skills/register", {"path": str(bad_json_dir)}
            )
            self.assertIn(st1, (400, 422), f"Malformed JSON skill must return 400/422, got {st1}: {b1!r}")
            self.assertEqual(b1.get("ok"), False)

            # Case 2: Missing required 'id' field
            no_id_dir = tmp_path / "missing_id_skill"
            no_id_dir.mkdir(parents=True, exist_ok=True)
            (no_id_dir / "skill.json").write_text(
                json.dumps({"name": "No ID", "version": "1.0.0", "hooks": ["workbench_action"], "entrypoint": "a.py:run"}),
                encoding="utf-8",
            )
            st2, _, b2 = client.post_json(
                "/api/editor/skills/register", {"path": str(no_id_dir)}
            )
            self.assertIn(st2, (400, 422), f"Missing skill id must return 400/422, got {st2}: {b2!r}")

            # Case 3: Invalid hook name in manifest
            bad_hook_dir = MediaFixtureFactory.create_temp_skill_dir(
                tmp_path,
                skill_id="bad_hook_manifest_skill",
                hooks=["nonexistent_lifecycle_hook"],
                valid=True,
            )
            st3, _, b3 = client.post_json(
                "/api/editor/skills/register", {"path": str(bad_hook_dir)}
            )
            self.assertIn(st3, (400, 422), f"Invalid hook in skill.json must return 400/422, got {st3}: {b3!r}")

    def test_f8_skills_toggle_unknown_skill_id_returns_404_or_400(self) -> None:
        _, client, _ = _require_harness()
        st, _, body = client.post_json(
            "/api/editor/skills/toggle",
            {"skill_id": f"unknown_skill_{uuid4().hex}", "enabled": False},
        )
        self.assertIn(st, (400, 404))
        self.assertIsInstance(body, dict)
        self.assertNotIn("Không hỗ trợ API", str(body.get("error") or ""))
        self.assertEqual(body.get("ok"), False)

    def test_f8_skills_run_disabled_skill_rejected(self) -> None:
        _, client, _ = _require_harness()
        tmp_dir = Path(tempfile.mkdtemp(prefix="sunny_f8_disabled_"))
        self.addCleanup(lambda p=tmp_dir: shutil.rmtree(p, ignore_errors=True))
        skill_id = f"e2e_disabled_{uuid4().hex[:8]}"
        self.addCleanup(_cleanup_registered_skill, client, skill_id)
        skill_dir = MediaFixtureFactory.create_temp_skill_dir(
            tmp_dir, skill_id=skill_id, hooks=["workbench_action"], valid=True
        )
        st_reg, _, b_reg = client.post_json(
            "/api/editor/skills/register",
            {"path": str(skill_dir), "enable": False},
        )
        self.assertEqual(st_reg, 200, f"Skill registration failed: {b_reg!r}")
        client.post_json(
            "/api/editor/skills/toggle",
            {"skill_id": skill_id, "enabled": False},
        )
        st_run, _, b_run = client.post_json(
            "/api/editor/skills/run",
            {"skill_id": skill_id, "hook": "workbench_action", "plan": {}},
        )
        self.assertIn(st_run, (400, 403, 409, 422))
        self.assertEqual(b_run.get("ok"), False)
        self.assertTrue(b_run.get("error"))

    def test_f8_skills_run_invalid_hook_name_returns_400(self) -> None:
        _, client, _ = _require_harness()
        tmp_dir = Path(tempfile.mkdtemp(prefix="sunny_f8_badhook_"))
        self.addCleanup(lambda p=tmp_dir: shutil.rmtree(p, ignore_errors=True))
        skill_id = f"e2e_badhook_{uuid4().hex[:8]}"
        self.addCleanup(_cleanup_registered_skill, client, skill_id)
        skill_dir = MediaFixtureFactory.create_temp_skill_dir(
            tmp_dir, skill_id=skill_id, hooks=["workbench_action"], valid=True
        )
        st_reg, _, b_reg = client.post_json(
            "/api/editor/skills/register",
            {"path": str(skill_dir), "enable": True},
        )
        self.assertEqual(st_reg, 200, f"Skill registration failed: {b_reg!r}")

        st_run, _, b_run = client.post_json(
            "/api/editor/skills/run",
            {"skill_id": skill_id, "hook": "invalid_hook_xyz", "plan": {}},
        )
        self.assertIn(st_run, (400, 422))
        self.assertEqual(b_run.get("ok"), False)

    def test_f8_skills_run_external_exception_returns_clean_error_without_crash(self) -> None:
        _, client, _ = _require_harness()
        tmp_dir = Path(tempfile.mkdtemp(prefix="sunny_f8_boom_"))
        self.addCleanup(lambda p=tmp_dir: shutil.rmtree(p, ignore_errors=True))
        skill_id = f"e2e_boom_{uuid4().hex[:8]}"
        self.addCleanup(_cleanup_registered_skill, client, skill_id)
        skill_dir = MediaFixtureFactory.create_temp_skill_dir(
            tmp_dir, skill_id=skill_id, hooks=["workbench_action"], valid=True
        )
        (skill_dir / "skill_entry.py").write_text(
            'def run_skill(context, params=None):\n    raise RuntimeError("Simulated external skill failure")\n',
            encoding="utf-8",
        )
        st_reg, _, b_reg = client.post_json(
            "/api/editor/skills/register",
            {"path": str(skill_dir), "enable": True},
        )
        self.assertEqual(st_reg, 200, f"Skill registration failed: {b_reg!r}")

        st_run, _, b_run = client.post_json(
            "/api/editor/skills/run",
            {"skill_id": skill_id, "hook": "workbench_action", "plan": {}},
        )
        self.assertIn(st_run, (200, 400, 422, 500))
        self.assertIsInstance(b_run, dict)
        self.assertNotIn("Không hỗ trợ API", str(b_run.get("error") or ""))
        self.assertNotIn("Traceback", json.dumps(b_run))
        self.assertEqual(b_run.get("ok"), False)
        self.assertTrue(b_run.get("error"))

        st_h, _, health = client.get_json("/api/health")
        self.assertEqual(st_h, 200)
        self.assertTrue(health.get("ok"))


# ===========================================================================
# F9 Boundary Tests (5)
# ===========================================================================


class TestF9BuiltIn8StepSkillsBoundaries(unittest.TestCase):
    def test_f9_auto_sfx_empty_caption_and_beat_list_handles_zero_beats(self) -> None:
        _, client, _ = _require_harness()
        st, _, body = client.post_json(
            "/api/editor/skills/run",
            {
                "skill_id": "auto_sfx",
                "hook": "apply_draft",
                "plan": {"captions": [], "beats": [], "shots": [], "duration_us": 0},
            },
        )
        self.assertEqual(
            st,
            200,
            f"auto_sfx must handle empty captions/beats gracefully via skill API, got {st}: {body!r}",
        )
        self.assertTrue(body.get("ok"))

    def test_f9_text_effect_pack_vietnamese_diacritics_and_long_lines_styles_offsets(self) -> None:
        _, client, _ = _require_harness()
        long_vi_text = (
            "Ngọc bích Phỉ Thúy thiên nhiên chuẩn kiểm định quốc tế tại Sunny Gems\n"
            "Ánh sáng trong veo, độ cứng cao, từng đường cắt tỉ mỉ cho vòng tay sang trọng."
        )
        st, _, body = client.post_json(
            "/api/editor/skills/run",
            {
                "skill_id": "text_effect_pack",
                "hook": "apply_draft",
                "plan": {
                    "captions": [
                        {
                            "text": long_vi_text,
                            "start_us": 0,
                            "duration_us": 2_500_000,
                            "keywords": ["Phỉ Thúy", "Sunny Gems"],
                        }
                    ]
                },
            },
        )
        self.assertEqual(
            st,
            200,
            f"text_effect_pack skill failed on Vietnamese diacritics, got {st}: {body!r}",
        )
        self.assertTrue(body.get("ok"))
        # Verify style offsets on returned captions or draft text segments
        serialized = json.dumps(body, ensure_ascii=False)
        self.assertNotIn("UnicodeDecodeError", serialized)
        result_obj = body.get("result") if isinstance(body.get("result"), dict) else body
        captions_out = (
            result_obj.get("captions")
            or body.get("captions")
            or (result_obj.get("plan") or {}).get("captions")
            or (result_obj.get("draft") or {}).get("captions")
            or []
        )
        if not captions_out:
            draft_obj = result_obj.get("draft") or body.get("draft") or {}
            if isinstance(draft_obj, dict):
                captions_out = (draft_obj.get("materials") or {}).get("texts") or []
        self.assertTrue(
            isinstance(captions_out, list) and len(captions_out) > 0,
            f"text_effect_pack must return non-empty captions or draft text segments: {body!r}",
        )
        checked_styles = 0
        for cap in captions_out:
            self.assertIsInstance(
                cap,
                dict,
                f"text_effect_pack caption item must be a dict: {cap!r}",
            )
            raw_content = cap.get("content")
            cap_payload: dict[str, Any] = cap
            if isinstance(raw_content, dict):
                cap_payload = raw_content
            elif isinstance(raw_content, str) and raw_content.lstrip().startswith("{"):
                try:
                    parsed = json.loads(raw_content)
                    if isinstance(parsed, dict):
                        cap_payload = parsed
                except json.JSONDecodeError:
                    cap_payload = cap

            txt_candidate = cap_payload.get("text")
            if not isinstance(txt_candidate, str) or not txt_candidate.strip():
                txt_candidate = cap.get("text")
            if (
                (not isinstance(txt_candidate, str) or not txt_candidate.strip())
                and isinstance(raw_content, str)
                and not raw_content.lstrip().startswith("{")
            ):
                txt_candidate = raw_content
            self.assertTrue(
                isinstance(txt_candidate, str) and bool(txt_candidate.strip()),
                f"text_effect_pack must return non-empty caption text directly (no fallback): {cap!r}",
            )
            txt = txt_candidate

            styles_list = cap_payload.get("styles") or cap.get("styles") or []
            self.assertIsInstance(styles_list, list)
            for st_item in styles_list:
                if not isinstance(st_item, dict):
                    continue
                if "range" in st_item:
                    rng = st_item.get("range")
                    self.assertIsInstance(rng, list)
                    self.assertEqual(len(rng), 2)
                    self.assertIsInstance(rng[0], int)
                    self.assertIsInstance(rng[1], int)
                    self.assertNotIsInstance(rng[0], bool)
                    self.assertNotIsInstance(rng[1], bool)
                    self.assertGreaterEqual(rng[0], 0)
                    self.assertLessEqual(rng[1], len(txt))
                    self.assertLessEqual(rng[0], rng[1])
                    checked_styles += 1
                elif st_item:
                    checked_styles += 1

        self.assertGreater(
            checked_styles,
            0,
            f"text_effect_pack must return at least one non-empty style/range entry: {body!r}",
        )

    def test_f9_animation_pack_rejects_unknown_preset_gracefully(self) -> None:
        _, client, _ = _require_harness()
        st, _, body = client.post_json(
            "/api/editor/skills/run",
            {
                "skill_id": "animation_pack",
                "hook": "apply_draft",
                "params": {"preset": "nonexistent_animation_preset_999", "intro_id": "0000000000"},
                "plan": {"shots": [{"duration_us": 1_500_000}]},
            },
        )
        self.assertIn(st, (200, 400, 422))
        self.assertIsInstance(body, dict)
        self.assertNotIn("Không hỗ trợ API", str(body.get("error") or ""))
        self.assertEqual(body.get("ok"), False)
        self.assertTrue(body.get("error"))

    def test_f9_adaptive_color_skin_clamps_out_of_range_slider_targets(self) -> None:
        _, client, _ = _require_harness()
        st, _, body = client.post_json(
            "/api/editor/skills/run",
            {
                "skill_id": "adaptive_color_skin",
                "hook": "apply_draft",
                "params": {
                    "brightness": 9999.0,
                    "saturation": -9999.0,
                    "temperature": 500.0,
                    "skin_smooth": 250.0,
                    "skin_whiten": -40.0,
                },
                "plan": {"shots": [{"duration_us": 2_000_000}]},
            },
        )
        self.assertEqual(
            st,
            200,
            f"adaptive_color_skin should clamp out-of-range targets safely, got {st}: {body!r}",
        )
        self.assertTrue(body.get("ok"))
        # Inspect numeric color/skin values in result (top-level or under plan/applied) to ensure bounded clamping
        result_obj = body.get("result") if isinstance(body.get("result"), dict) else body
        candidates: list[dict[str, Any]] = [result_obj]
        for nested_key in ("plan", "applied", "output"):
            nested = result_obj.get(nested_key)
            if isinstance(nested, dict):
                candidates.append(nested)

        color_vals: dict[str, Any] = {}
        skin_vals: dict[str, Any] = {}
        for cand in candidates:
            if not color_vals:
                for ck in ("basic_color", "color", "color_params"):
                    val = cand.get(ck)
                    if isinstance(val, dict) and val:
                        color_vals = val
                        break
            if not skin_vals:
                for sk in ("skin", "skin_params"):
                    val = cand.get(sk)
                    if isinstance(val, dict) and val:
                        skin_vals = val
                        break

        self.assertTrue(
            bool(color_vals) or bool(skin_vals),
            f"adaptive_color_skin must return non-empty clamped color or skin dict: {body!r}",
        )
        checked_numeric = 0
        for k, v in color_vals.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                checked_numeric += 1
                self.assertGreaterEqual(float(v), -50.0, f"Unclamped low value {k}={v}")
                self.assertLessEqual(float(v), 100.0, f"Unclamped high value {k}={v}")
        for k, v in skin_vals.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                checked_numeric += 1
                self.assertGreaterEqual(float(v), 0.0, f"Unclamped negative skin {k}={v}")
                self.assertLessEqual(float(v), 100.0, f"Unclamped high skin {k}={v}")
        self.assertGreater(
            checked_numeric,
            0,
            f"adaptive_color_skin must return numeric clamped color/skin fields: {body!r}",
        )

    def test_f9_workbench_to_capcut_preserves_existing_tracks_on_partial_edits(self) -> None:
        _require_harness()
        from pyJianYingDraft import color_adjustment

        from core.jewelry.capcut_workbench import (
            capcut_to_workbench,
            workbench_to_capcut,
        )

        with tempfile.TemporaryDirectory(prefix="sunny_f9_wb_") as tmp:
            draft_dir = Path(tmp) / "wb_partial_draft"
            draft_dir.mkdir(parents=True, exist_ok=True)
            voice_id = uuid4().hex
            sfx_id = uuid4().hex
            vid_id = uuid4().hex
            txt_id = uuid4().hex
            native = {
                "id": uuid4().hex.upper(),
                "duration": 3_000_000,
                "fps": 30,
                "canvas_config": {"width": 1080, "height": 1920},
                "tracks": [
                    {
                        "id": "trk_vid",
                        "name": "B-roll",
                        "type": "video",
                        "flag": 0,
                        "attribute": 0,
                        "segments": [
                            {
                                "id": "seg_v1",
                                "material_id": vid_id,
                                "source_timerange": {"start": 0, "duration": 3_000_000},
                                "target_timerange": {"start": 0, "duration": 3_000_000},
                                "volume": 0.0,
                                "extra_material_refs": [],
                            }
                        ],
                    },
                    {
                        "id": "trk_voice",
                        "name": "Voice-over",
                        "type": "audio",
                        "flag": 0,
                        "attribute": 0,
                        "segments": [
                            {
                                "id": "seg_a1",
                                "material_id": voice_id,
                                "source_timerange": {"start": 0, "duration": 3_000_000},
                                "target_timerange": {"start": 0, "duration": 3_000_000},
                                "volume": 1.0,
                                "extra_material_refs": [],
                            }
                        ],
                    },
                    {
                        "id": "trk_sfx",
                        "name": "SFX",
                        "type": "audio",
                        "flag": 0,
                        "attribute": 0,
                        "segments": [
                            {
                                "id": "seg_sfx1",
                                "material_id": sfx_id,
                                "source_timerange": {"start": 0, "duration": 400_000},
                                "target_timerange": {"start": 500_000, "duration": 400_000},
                                "volume": 0.8,
                                "extra_material_refs": [],
                            }
                        ],
                    },
                    {
                        "id": "trk_txt",
                        "name": "Captions",
                        "type": "text",
                        "flag": 1,
                        "attribute": 0,
                        "segments": [
                            {
                                "id": "seg_t1",
                                "material_id": txt_id,
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "extra_material_refs": [],
                            }
                        ],
                    },
                ],
                "materials": {
                    "videos": [
                        {
                            "id": vid_id,
                            "path": str(draft_dir / "v.mp4"),
                            "width": 1080,
                            "height": 1920,
                            "duration": 4_000_000,
                        }
                    ],
                    "audios": [
                        {
                            "id": voice_id,
                            "name": "voice.mp3",
                            "path": str(draft_dir / "voice.mp3"),
                            "duration": 3_000_000,
                            "type": "extract_music",
                        },
                        {
                            "id": sfx_id,
                            "name": "sfx_pop.mp3",
                            "path": str(draft_dir / "sfx.mp3"),
                            "duration": 400_000,
                            "type": "sound",
                        },
                    ],
                    "texts": [
                        {
                            "id": txt_id,
                            "type": "subtitle",
                            "font_size": 10.0,
                            "content": json.dumps({"text": "Ngọc tự nhiên", "styles": [{"range": [0, 13], "size": 10.0}]}),
                        }
                    ],
                    "effects": [],
                    "transitions": [],
                    "material_animations": [],
                    "speeds": [],
                    "audio_fades": [],
                },
            }
            wb = capcut_to_workbench(
                draft_key="f9_partial_test",
                draft_dir=draft_dir,
                native=native,
                meta={"draft_id": "F9TEST", "draft_name": "f9"},
                source_kind="local_capcut",
            )
            # Apply partial color + skin edit to video segment
            vid_trk = next(t for t in wb["tracks"] if t["id"] == "trk_vid")
            vid_trk["segments"][0]["color"] = {"brightness": 12.0, "contrast": 8.0, "sat": 10.0}
            vid_trk["segments"][0]["skin"] = {"smooth": 45.0, "whiten": 30.0}

            patched = workbench_to_capcut(native, wb)
            patched_tracks = {t["id"]: t for t in patched.get("tracks") or []}
            for req_id in ("trk_vid", "trk_voice", "trk_sfx", "trk_txt"):
                self.assertIn(req_id, patched_tracks)
                self.assertEqual(len(patched_tracks[req_id]["segments"]), 1)

            readback = color_adjustment.read_color_adjustments(patched)
            active_color = [
                item
                for item in (readback.get("segments") or [])
                if any(
                    abs(float(v.get("ui_slider_value") or 0.0)) > 1e-6
                    for v in (item.get("basic_color") or {}).values()
                )
            ]
            self.assertGreater(
                len(active_color),
                0,
                "workbench_to_capcut must write back partial color adjustments per M3 contract",
            )


# ===========================================================================
# F10 Boundary Tests (5)
# ===========================================================================


class TestF10UXUIAndAssetBoundaries(unittest.TestCase):
    def test_f10_unknown_ui_asset_returns_404_not_200_or_500(self) -> None:
        _, client, _ = _require_harness()
        st, _, raw = client.get_raw(f"/ui/nonexistent_asset_{uuid4().hex}.js")
        self.assertEqual(st, 404, f"Missing /ui asset must return 404, got {st}")
        text = raw.decode("utf-8", errors="replace")
        self.assertNotIn("Traceback", text)

    def test_f10_unknown_api_endpoint_returns_404_json_no_traceback(self) -> None:
        _, client, _ = _require_harness()
        route = f"/api/nonexistent_endpoint_{uuid4().hex}"
        st_get, _, b_get = client.get_json(route)
        self.assertEqual(st_get, 404)
        self.assertIsInstance(b_get, dict)
        self.assertTrue(b_get.get("error"))
        self.assertNotIn("Traceback", json.dumps(b_get))

        st_post, _, b_post = client.post_json(route, {"test": 1})
        self.assertEqual(st_post, 404)
        self.assertIsInstance(b_post, dict)
        self.assertTrue(b_post.get("error"))
        self.assertNotIn("Traceback", json.dumps(b_post))

    def test_f10_editor_html_no_empty_script_src_and_balanced_tags(self) -> None:
        _, client, _ = _require_harness()
        st, _, html_raw = client.get_raw("/editor")
        self.assertEqual(st, 200)
        html_text = html_raw.decode("utf-8", errors="replace")
        parser = _TagBalanceParser()
        parser.feed(html_text)
        parser.close()

        self.assertEqual(
            parser.empty_script_srcs,
            [],
            f"Found empty <script src=''> tags in /editor: {parser.empty_script_srcs!r}",
        )
        self.assertEqual(
            parser.unclosed_mismatches,
            [],
            f"Found tag mismatches in /editor HTML: {parser.unclosed_mismatches!r}",
        )
        self.assertEqual(
            parser.stack,
            [],
            f"Found unclosed HTML tags in /editor: {parser.stack!r}",
        )
        assets = UIAuditHelper.parse_editor_assets(html_text)
        self.assertGreater(len(assets["scripts"]), 0)

    def test_f10_ui_js_files_no_alert_debugger_or_mock_fallbacks(self) -> None:
        _require_harness()
        ui_dir = REPO_ROOT / "ui"
        target_js = sorted(ui_dir.glob("*.js"))
        self.assertGreater(len(target_js), 0)
        violations: list[str] = []
        for js_file in target_js:
            text = js_file.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"\bdebugger\s*;", text):
                violations.append(f"{js_file.name}: contains debugger;")
            if re.search(r"(?<![.\w])alert\s*\(", text):
                violations.append(f"{js_file.name}: contains alert()")
            if "Sắp mở" in text or "sắp mở" in text.lower():
                violations.append(f"{js_file.name}: contains 'Sắp mở' stub")
            for mock_tok in ("buildInitialDrafts", "m3ExistingRef", "12,480"):
                if mock_tok in text:
                    violations.append(f"{js_file.name}: contains mock token {mock_tok!r}")
        self.assertEqual(violations, [], f"UI JS violations detected: {violations}")

    def test_f10_editor_invalid_or_missing_query_params_renders_without_500(self) -> None:
        _, client, _ = _require_harness()
        for params in (None, {"date": "not-a-valid-date"}, {"project_root": ""}):
            st, _, raw = client.get_raw("/editor", params=params)
            self.assertEqual(st, 200, f"GET /editor params={params!r} returned {st}")
            text = raw.decode("utf-8", errors="replace")
            self.assertIn("<html", text.lower())
            self.assertNotIn("Traceback", text)


# ===========================================================================
# F12 Boundary Tests (5)
# ===========================================================================


class TestF12EnvSafetyAndComparisonBoundaries(unittest.TestCase):
    def test_f12_capcut_rv_stat_manifest_invariant_after_4xx_error_wave(self) -> None:
        harness, client, _ = _require_harness()
        before = EnvSafetyGuard.snapshot_dir(EnvSafetyGuard.DEFAULT_CAPCUT_RV)

        # Fire a wave of 4xx/error requests against our isolated test server
        assert harness.fixtures_dir is not None
        empty_f = harness.fixtures_dir / f"wave_empty_{uuid4().hex[:6]}.mp3"
        empty_f.write_bytes(b"")
        client.upload_file(empty_f)
        client.post_json("/api/content/submit-single", {"script": ""})
        client.post_json("/api/settings/save", {"configuration": {}}, omit_origin=True)
        client.get_json("/api/editor/workbench/draft", params={"draft_key": "missing_999"})
        client.get_json(f"/api/unknown_{uuid4().hex}")

        EnvSafetyGuard.assert_snapshot_unchanged(before)

    def test_f12_port_8782_health_and_pid_invariant_under_invalid_requests(self) -> None:
        _, client, _ = _require_harness()
        before = EnvSafetyGuard.check_port_8782(require_running=False)

        client.post_json("/api/editor/build/start", {"confirmation_key": "bad"})
        client.post_json("/api/editor/ai-connection/settings", {"provider": "invalid"})
        client.post_json("/api/editor/workbench/action", {"action": "unknown", "draft": {}})

        EnvSafetyGuard.assert_port_8782_invariant(
            before,
            test_server_pid=os.getpid(),
            test_server_instance="sunny_e2e_test",
        )

    def test_f12_reference_capcut_draft_untouched_after_negative_builds(self) -> None:
        harness, client, _ = _require_harness()
        before = EnvSafetyGuard.snapshot_dir(EnvSafetyGuard.DEFAULT_REFERENCE_DRAFT)

        client.post_json(
            "/api/editor/build/preflight",
            {
                "project_root": str(harness.project_root),
                "production_date": "2099-01-01",
                "content_ids": [f"ND_{uuid4().hex}"],
            },
        )
        client.post_json(
            "/api/editor/build/start",
            {
                "project_root": str(harness.project_root),
                "production_date": "2099-01-01",
                "content_ids": [f"ND_{uuid4().hex}"],
                "request_id": uuid4().hex,
                "confirmation_key": "0" * 32,
            },
        )

        EnvSafetyGuard.assert_snapshot_unchanged(before)

    def test_f12_optimization_comparison_report_valid_numeric_metrics(self) -> None:
        comp_path = REPO_ROOT / "reports" / "optimization_comparison.md"
        self.assertTrue(
            comp_path.is_file(),
            f"Optimization comparison report missing: {comp_path}",
        )
        text = comp_path.read_text(encoding="utf-8-sig")
        self.assertGreater(len(text.strip()), 150)
        for bad in ("NaN", "ZeroDivisionError", "TODO", "TBD", "FIXME"):
            self.assertNotIn(bad, text)
        # Must include numeric before/after latencies and delta/speedup metrics
        numeric_metrics = re.findall(
            r"\b\d+(?:\.\d+)?\s*(?:ms|s|sec|%|x)\b", text, flags=re.IGNORECASE
        )
        self.assertGreaterEqual(
            len(numeric_metrics),
            4,
            f"Expected >= 4 numeric before/after/delta timing metrics in {comp_path}, found {numeric_metrics!r}",
        )

    def test_f12_api_state_rejects_path_traversal_project_root(self) -> None:
        harness, client, _ = _require_harness()
        assert harness.project_root is not None
        escape_name = f"sunny_escape_probe_{uuid4().hex[:8]}"
        escape_path = (harness.project_root / ".." / escape_name).resolve()
        self.assertFalse(escape_path.exists())

        for bad_root in (
            str(harness.project_root / ".." / escape_name),
            "../../../../nonexistent_escape_root_xyz",
            r"..\..\..\..\nonexistent_escape_root_xyz",
        ):
            st, _, body = client.get_json("/api/state", params={"project_root": bad_root})
            self.assertIn(
                st,
                (400, 403, 404),
                f"Path traversal/nonexistent project_root {bad_root!r} must be rejected, got {st}: {body!r}",
            )
            self.assertIsInstance(body, dict)
            self.assertTrue(body.get("error"))
            self.assertFalse(
                escape_path.exists(),
                f"Traversal probe must never create directory outside project_root: {escape_path}",
            )


if __name__ == "__main__":
    unittest.main()
