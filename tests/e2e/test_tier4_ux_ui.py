"""Tier 4: UX/UI, static asset, JS syntax, and live Playwright DOM/layout E2E tests."""

from __future__ import annotations

import unittest
import urllib.parse

from tests.e2e.helpers import SunnyE2EServerHarness, UIAuditHelper

_HARNESS: SunnyE2EServerHarness | None = None


def setUpModule() -> None:
    global _HARNESS
    harness = SunnyE2EServerHarness(client_timeout=30.0).start()
    try:
        harness.ensure_project_catalog()
    except Exception:
        harness.stop()
        raise
    _HARNESS = harness


def tearDownModule() -> None:
    global _HARNESS
    if _HARNESS is not None:
        _HARNESS.stop()
        _HARNESS = None


def _client():
    if _HARNESS is None or _HARNESS.client is None:
        raise RuntimeError("Tier 4 UX/UI E2E harness is not initialized")
    return _HARNESS.client


def _fetch_editor_html_and_assets(testcase: unittest.TestCase) -> tuple[str, dict, dict[str, str]]:
    client = _client()
    status, _, raw_html = client.get_raw("/editor")
    testcase.assertEqual(status, 200, f"GET /editor returned HTTP {status}")
    html_text = raw_html.decode("utf-8", errors="replace")
    assets = UIAuditHelper.parse_editor_assets(html_text)

    js_texts: dict[str, str] = {}
    for script_src in assets["scripts"]:
        if script_src.startswith(("http://", "https://", "data:")):
            continue
        parsed_path = urllib.parse.urlsplit(script_src).path
        s_status, _, s_bytes = client.get_raw(script_src)
        testcase.assertEqual(s_status, 200, f"Script {script_src!r} returned HTTP {s_status}")
        testcase.assertGreater(len(s_bytes), 0, f"Script {script_src!r} returned empty content")
        js_texts[parsed_path or script_src] = s_bytes.decode("utf-8", errors="replace")

    for css_href in assets["stylesheets"]:
        if css_href.startswith(("http://", "https://", "data:")):
            continue
        c_status, _, c_bytes = client.get_raw(css_href)
        testcase.assertEqual(c_status, 200, f"Stylesheet {css_href!r} returned HTTP {c_status}")
        testcase.assertGreater(len(c_bytes), 0, f"Stylesheet {css_href!r} returned empty content")

    return html_text, assets, js_texts


class TestTier4UXUI(unittest.TestCase):
    """Live UX/UI verification for Sunny Editor Studio /editor."""

    def test_ui_01_editor_assets_and_js_syntax(self) -> None:
        _, assets, js_texts = _fetch_editor_html_and_assets(self)
        self.assertGreater(len(assets["scripts"]), 0, "Expected external <script src> tags in /editor")
        self.assertGreater(len(assets["stylesheets"]), 0, "Expected <link rel='stylesheet'> tags in /editor")

        all_js_sources: list[str] = list(js_texts.values()) + list(assets["inline_scripts"])
        self.assertGreater(len(all_js_sources), 0, "No JS scripts extracted from /editor")

        syntax = UIAuditHelper.check_js_syntax(all_js_sources)
        self.assertTrue(
            syntax["ok"],
            f"node --check reported JS syntax error(s): {syntax['errors']!r}",
        )
        self.assertEqual(syntax["checked"], len(all_js_sources))

    def test_ui_02_no_dead_stubs_mocks_and_has_8step_skill_ai_bindings(self) -> None:
        html_text, _, js_texts = _fetch_editor_html_and_assets(self)
        corpus = "\n".join([html_text, *js_texts.values()])
        corpus_low = corpus.casefold()

        self.assertFalse(
            "sắp mở" in corpus_low,
            "Found forbidden 'Sắp mở' stub placeholder in served /editor HTML/JS",
        )

        forbidden_mocks = (
            "cnt_bnq_01",
            "cnt_manao_02",
            "local_trnas_tri_980",
            "12,480",
            "BNQ_VIP_14ly_DeoTay_NangSom_01.mp4",
        )
        for token in forbidden_mocks:
            self.assertFalse(
                token in corpus,
                f"Found hardcoded mock token {token!r} in served /editor HTML/JS",
            )

        forbidden_legacy_dom = ("swLegacyLibrary", "editorTab3", "editorCodexQuickBar")
        for legacy_id in forbidden_legacy_dom:
            self.assertFalse(
                legacy_id in corpus,
                f"Found dead legacy DOM/tab identifier {legacy_id!r} in served /editor HTML/JS",
            )

        forbidden_jargon = (
            "ghi nguyên tử nas",
            "lyra_cli_client.dll",
            "baselinesnapshot s5",
            "kéo là tự lưu",
        )
        for phrase in forbidden_jargon:
            self.assertFalse(
                phrase in corpus_low,
                f"Found exposed developer jargon {phrase!r} in served /editor HTML/JS",
            )

        # Verify 8-step workflow controls + Skill Manager + Multi-Model AI bindings exist
        for workflow_marker in ("product-scope", "build/preflight", "build/start"):
            self.assertTrue(
                workflow_marker in corpus,
                f"Missing 8-step workflow API binding {workflow_marker!r} in active UI",
            )
        self.assertTrue(
            "/api/editor/skills" in corpus,
            "Missing Skill Manager binding '/api/editor/skills' in active UI",
        )
        for provider in ("codex", "claude", "gemini", "openai"):
            self.assertTrue(
                provider in corpus_low,
                f"Missing Multi-Model AI provider control/binding {provider!r} in active UI",
            )

    def test_ui_03_playwright_live_dom_layout_and_zero_errors(self) -> None:
        assert _HARNESS is not None
        audit = UIAuditHelper.run_playwright_audit(_HARNESS.base_url, timeout=45)

        self.assertEqual(audit.get("status"), 200, f"Playwright /editor status != 200: {audit!r}")
        self.assertEqual(audit.get("console_errors"), [], f"Browser console errors: {audit.get('console_errors')!r}")
        self.assertEqual(audit.get("page_errors"), [], f"Browser uncaught page errors: {audit.get('page_errors')!r}")
        self.assertEqual(audit.get("http_errors"), [], f"Browser HTTP 4xx/5xx responses: {audit.get('http_errors')!r}")
        self.assertEqual(audit.get("sap_mo_count"), 0, "Playwright found 'Sắp mở' in document.body.innerText")

        layout = audit.get("layout") or {}
        self.assertFalse(
            layout.get("horizontalOverflow"),
            f"Horizontal overflow detected: scrollWidth={layout.get('scrollWidth')} > innerWidth={layout.get('innerWidth')}",
        )
        self.assertLessEqual(
            int(layout.get("scrollWidth", 0)),
            int(layout.get("innerWidth", 0)) + 2,
        )

        visible_tabs = int(layout.get("visibleModeTabCount") or 0)
        grid_cols = int(layout.get("modeBarGridCols") or 0)
        self.assertEqual(visible_tabs, 2, f"Expected 2 main mode tabs, got {visible_tabs}")
        self.assertEqual(
            grid_cols,
            visible_tabs,
            f"Unbalanced .atelier-mode-bar grid: gridCols={grid_cols} vs visibleTabs={visible_tabs}",
        )
        for tab_rect in layout.get("modeTabRects") or []:
            self.assertGreater(float(tab_rect.get("width") or 0), 0.0, f"Zero-width mode tab: {tab_rect!r}")
            self.assertGreater(float(tab_rect.get("height") or 0), 0.0, f"Zero-height mode tab: {tab_rect!r}")

        clicked_tabs = audit.get("mode_tabs_audit") or []
        self.assertGreaterEqual(len(clicked_tabs), visible_tabs)
        for item in clicked_tabs:
            box = item.get("box") or {}
            self.assertGreater(float(box.get("width") or 0), 0.0, f"Mode tab has no box after click: {item!r}")

        settings_audit = audit.get("settings_audit") or {}
        self.assertTrue(settings_audit.get("opened"), "Settings modal did not open when clicking #topSettingsBtn")

        pillar_clicks = settings_audit.get("pillar_tabs_clicked") or []
        self.assertGreaterEqual(len(pillar_clicks), 4, f"Expected 4 settings tabs clicked, got {pillar_clicks!r}")


if __name__ == "__main__":
    unittest.main()
