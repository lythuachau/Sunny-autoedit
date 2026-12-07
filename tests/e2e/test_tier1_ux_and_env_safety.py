"""Tier 1 E2E Tests: UX/UI Cleanup & Seamless Redesign + Environment Safety (F10, F12)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import unittest

from tests.e2e.helpers import (
    REPO_ROOT,
    EnvSafetyGuard,
    SunnyE2EServerHarness,
    UIAuditHelper,
)

_HARNESS: SunnyE2EServerHarness | None = None
_EDITOR_HTML: str = ""
_EDITOR_ASSETS: dict = {}
_SERVED_JS_MAP: dict[str, str] = {}


def setUpModule() -> None:
    global _HARNESS, _EDITOR_HTML, _EDITOR_ASSETS, _SERVED_JS_MAP
    harness = SunnyE2EServerHarness(client_timeout=20.0)
    harness.start()
    try:
        harness.ensure_project_catalog()
        status, _, html_bytes = harness.client.get_raw("/editor")
        assert status == 200, f"GET /editor returned HTTP {status}"
        editor_html = html_bytes.decode("utf-8", errors="replace")
        editor_assets = UIAuditHelper.parse_editor_assets(editor_html)
        served_js_map: dict[str, str] = {}
        for src in editor_assets.get("scripts") or []:
            if src.startswith(("http://", "https://", "//")):
                continue
            st, _, raw = harness.client.get_raw(src)
            if st == 200:
                served_js_map[src] = raw.decode("utf-8", errors="replace")
    except Exception:
        harness.stop()
        raise
    _HARNESS = harness
    _EDITOR_HTML = editor_html
    _EDITOR_ASSETS = editor_assets
    _SERVED_JS_MAP = served_js_map


def tearDownModule() -> None:
    global _HARNESS, _EDITOR_HTML, _EDITOR_ASSETS, _SERVED_JS_MAP
    _EDITOR_HTML = ""
    _EDITOR_ASSETS = {}
    _SERVED_JS_MAP = {}
    if _HARNESS is not None:
        _HARNESS.stop()
        _HARNESS = None


# ===========================================================================
# F10: UX/UI Cleanup & Seamless Redesign (6 tests)
# ===========================================================================


class TestF10UXUIAndRedesign(unittest.TestCase):
    def test_f10_editor_html_and_all_linked_assets_return_200(self) -> None:
        st, _, raw = _HARNESS.client.get_raw("/editor")
        self.assertEqual(st, 200)
        self.assertGreater(len(raw), 1000)

        scripts = _EDITOR_ASSETS.get("scripts") or []
        stylesheets = _EDITOR_ASSETS.get("stylesheets") or []
        self.assertGreater(len(scripts), 0, "Expected <script src> assets on /editor")
        self.assertGreater(len(stylesheets), 0, "Expected <link rel='stylesheet'> assets on /editor")

        for asset_url in [*scripts, *stylesheets]:
            if asset_url.startswith(("http://", "https://", "//")):
                continue
            a_st, _, a_raw = _HARNESS.client.get_raw(asset_url)
            self.assertEqual(
                a_st, 200, f"Asset {asset_url!r} returned HTTP {a_st}"
            )
            self.assertGreater(len(a_raw), 0, f"Asset {asset_url!r} is empty")

    def test_f10_node_check_passes_on_all_served_js_and_inline_scripts(self) -> None:
        js_items: list[str] = list(_SERVED_JS_MAP.values()) + list(
            _EDITOR_ASSETS.get("inline_scripts") or []
        )
        self.assertGreater(len(js_items), 0, "No JS assets or inline scripts found")
        chk = UIAuditHelper.check_js_syntax(js_items)
        self.assertTrue(
            chk["ok"],
            f"node --check reported JS syntax error(s): {chk['errors']!r}",
        )
        self.assertGreaterEqual(chk["checked"], 5)

    def test_f10_zero_sap_mo_stubs_in_served_html_and_active_js(self) -> None:
        self.assertFalse(
            "sắp mở" in _EDITOR_HTML.casefold(),
            "Found dead 'Sắp mở' placeholder in served /editor HTML",
        )
        for src, body in _SERVED_JS_MAP.items():
            self.assertFalse(
                "sắp mở" in body.casefold(),
                f"Found dead 'Sắp mở' stub/toast in served JS {src!r}",
            )

    def test_f10_zero_mock_ids_drafts_or_badges_in_ui_and_js(self) -> None:
        mock_literals = (
            "cnt_bnq_01",
            "cnt_manao_02",
            "local_trnas_tri_980",
            "12,480",
            "BNQ_VIP_14ly_DeoTay_NangSom_01.mp4",
        )
        for lit in mock_literals:
            self.assertFalse(
                lit in _EDITOR_HTML,
                f"Mock literal {lit!r} found in served /editor HTML",
            )
            for src, body in _SERVED_JS_MAP.items():
                self.assertFalse(
                    lit in body,
                    f"Mock literal {lit!r} found in served JS {src!r}",
                )

    def test_f10_dead_legacy_clutter_removed_and_portal_anchors_intact(self) -> None:
        id_set = _EDITOR_ASSETS.get("id_set") or set()
        self.assertNotIn(
            "editorTab3",
            id_set,
            "Dead legacy #editorTab3 DOM still present in served /editor HTML",
        )
        self.assertNotIn(
            "swLegacyLibrary",
            id_set,
            "Dead legacy #swLegacyLibrary DOM still present in served /editor HTML",
        )
        for src, body in _SERVED_JS_MAP.items():
            self.assertFalse(
                "swLegacyLibrary" in body,
                f"Dead swLegacyLibrary reference still present in {src!r}",
            )
            self.assertFalse(
                "editorTab3" in body,
                f"Dead editorTab3 reference still present in {src!r}",
            )
        # Essential layout & portal anchors must remain valid
        self.assertIn(
            "sharedSourceCanvasPod",
            id_set,
            "#sharedSourceCanvasPod anchor missing from /editor HTML",
        )
        self.assertIn(
            "topSettingsBtn",
            id_set,
            "#topSettingsBtn missing from /editor HTML",
        )

    def test_f10_skill_manager_and_multi_model_ai_ui_bindings_present(self) -> None:
        combined = (_EDITOR_HTML + "\n" + "\n".join(_SERVED_JS_MAP.values())).casefold()
        self.assertTrue(
            "/api/editor/skills" in combined,
            "Skill Manager UI must bind to /api/editor/skills",
        )
        self.assertTrue(
            "/api/editor/ai-connection/" in combined,
            "AI Connection UI must bind to /api/editor/ai-connection/*",
        )
        for provider in ("codex", "claude", "gemini", "openai"):
            self.assertTrue(
                provider in combined,
                f"Multi-Model AI provider {provider!r} missing from served UI/JS",
            )


# ===========================================================================
# F12: Final Cutover, Optimization Comparison & Env Safety (6 tests)
# ===========================================================================


class TestF12EnvSafetyAndOptimizationComparison(unittest.TestCase):
    COMPARISON_MD = REPO_ROOT / "reports" / "optimization_comparison.md"

    def test_f12_capcut_rv_sha256_manifest_unchanged_across_server_ops(self) -> None:
        self.assertTrue(
            EnvSafetyGuard.DEFAULT_CAPCUT_RV.exists(),
            f"Protected folder missing: {EnvSafetyGuard.DEFAULT_CAPCUT_RV}",
        )
        before = EnvSafetyGuard.snapshot_dir(EnvSafetyGuard.DEFAULT_CAPCUT_RV)
        self.assertGreater(before["file_count"], 0)

        for path in ("/api/health", "/api/runtime", "/api/settings/full"):
            st, _, _ = _HARNESS.client.get_json(path)
            self.assertEqual(st, 200)
        _HARNESS.client.get_json(
            "/api/editor/workbench/drafts",
            params={"project_root": str(_HARNESS.project_root)},
        )
        EnvSafetyGuard.assert_snapshot_unchanged(before)

    def test_f12_port_8782_sunny_1314_healthy_and_independent_pid(self) -> None:
        before = EnvSafetyGuard.check_port_8782(require_running=True)
        self.assertTrue(before["ok"])
        self.assertEqual(before["version"], "1.3.14")

        st, _, health = _HARNESS.client.get_json("/api/health")
        self.assertEqual(st, 200)
        srv_pid = int(health.get("pid") or os.getpid())
        srv_instance = str(health.get("instance") or "")

        EnvSafetyGuard.assert_port_8782_invariant(
            before,
            test_server_pid=srv_pid,
            test_server_instance=srv_instance,
        )

    def test_f12_reference_capcut_draft_143203_untouched(self) -> None:
        self.assertTrue(
            EnvSafetyGuard.DEFAULT_REFERENCE_DRAFT.is_dir(),
            f"Reference draft missing: {EnvSafetyGuard.DEFAULT_REFERENCE_DRAFT}",
        )
        before = EnvSafetyGuard.snapshot_dir(EnvSafetyGuard.DEFAULT_REFERENCE_DRAFT)
        self.assertGreater(before["file_count"], 0)
        _HARNESS.client.get_json(
            "/api/state", params={"project_root": str(_HARNESS.project_root)}
        )
        EnvSafetyGuard.assert_snapshot_unchanged(before)

    def test_f12_optimization_comparison_report_exists_and_documents_metrics(self) -> None:
        self.assertTrue(
            self.COMPARISON_MD.is_file(),
            f"Missing post-optimization comparison report: {self.COMPARISON_MD}",
        )
        text = self.COMPARISON_MD.read_text(encoding="utf-8")
        self.assertGreater(len(text.strip()), 200)
        low = text.casefold()
        self.assertTrue(
            any(k in low for k in ("before", "trước", "baseline"))
            and any(k in low for k in ("after", "sau", "optimized", "tối ưu")),
            "optimization_comparison.md must compare before (baseline) vs after (optimized)",
        )

    def test_f12_optimization_comparison_shows_speedup_or_coverage_improvement(self) -> None:
        self.assertTrue(self.COMPARISON_MD.is_file(), f"Missing {self.COMPARISON_MD}")
        text = self.COMPARISON_MD.read_text(encoding="utf-8")
        has_numbers = bool(re.search(r"\d+(?:\.\d+)?\s*(?:ms|s|%|x|/)", text, re.IGNORECASE))
        self.assertTrue(
            has_numbers,
            "optimization_comparison.md must include quantitative timing/speedup/coverage metrics",
        )
        self.assertTrue(
            any(tok in text.casefold() for tok in ("8/8", "100%", "speedup", "nhanh hơn", "giảm")),
            "optimization_comparison.md must document speedup or 8/8 goal completion improvement",
        )

    def test_f12_sunny_workstation_agent_self_check_exits_zero(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-m", "sunny_workstation.agent", "--self-check"],
            cwd=str(REPO_ROOT),
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"sunny_workstation.agent --self-check failed (rc={proc.returncode}): {proc.stderr}",
        )
        payload = json.loads(proc.stdout.strip())
        self.assertTrue(payload.get("ok"))


if __name__ == "__main__":
    unittest.main()
