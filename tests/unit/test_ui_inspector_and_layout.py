"""Black-box static, security, portal, layout & UI Inspector Playwright tests."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from sunny_portal import editor_shell
from tests.e2e.helpers import REPO_ROOT, SunnyE2EServerHarness, UIAuditHelper
from tests.unit._helpers import write_pcm_wav

PROTECTED_MARKERS: tuple[str, ...] = (
    "d:\\bao\\111926",
    "d:/bao/111926",
    "e:\\capcut rv",
    "e:/capcut rv",
    "mycloudpr4100",
    "com.lveditor.draft",
    ":8782",
)

EXPECTED_TARGETS: dict[str, tuple[str, ...]] = {
    "global": (
        "global.env_panel",
        "global.handoff_tasks",
        "global.workflow_progress",
        "global.nas_sync_pill",
    ),
    "tab1": (
        "tab1.batch_drawer",
        "tab1.folder_scan",
        "tab1.folder_analyzing",
        "tab1.folder_storyboard",
        "tab1.editing_vibi",
        "tab1.broll_basket",
        "tab1.nas_drawer",
        "tab1.advanced_compliance",
    ),
    "tab2": (
        "tab2.timeline_populated",
        "tab2.inspector_drawer",
        "tab2.lint_drawer",
        "tab2.popover_add",
        "tab2.inline_text_ctx",
        "tab2.swap_modal",
        "tab2.build_history",
    ),
    "tab3": (
        "tab3.quota_and_drafts",
        "tab3.tracks_lanes",
        "tab3.running_progress",
        "tab3.waveform_cues",
        "tab3.advanced_raw_srt",
    ),
    "modal": (
        "modal.settings_auto",
        "modal.source_library",
        "modal.workflow_dialog",
        "modal.sku_dialog",
        "modal.import_zoom",
    ),
}


class TestUiInspectorAndLayout(unittest.TestCase):
    def test_ui_inspector_static_routes_security_and_portal_safety(self) -> None:
        ui_dir = REPO_ROOT / "ui"
        js_path = ui_dir / "editor_ui_inspector.js"
        css_path = ui_dir / "editor_ui_inspector.css"
        html_path = ui_dir / "editor_3d_studio.html"

        self.assertTrue(js_path.is_file(), f"Missing {js_path}")
        self.assertTrue(css_path.is_file(), f"Missing {css_path}")

        for asset_path in (js_path, css_path):
            low = asset_path.read_text(encoding="utf-8").casefold()
            for marker in PROTECTED_MARKERS:
                self.assertNotIn(
                    marker,
                    low,
                    f"Protected marker {marker!r} leaked into {asset_path.name}",
                )

        # Static HTML must keep #uiInspectorTriggerHost empty and never ship a dead #uiInspectorToggleBtn
        html_text = html_path.read_text(encoding="utf-8")
        self.assertNotIn(
            'id="uiInspectorToggleBtn"',
            html_text,
            "Static HTML must not emit #uiInspectorToggleBtn (portal export safety)",
        )
        host_match = re.search(
            r'<(span|div)\b[^>]*\bid=["\']uiInspectorTriggerHost["\'][^>]*>(.*?)</\1>',
            html_text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        self.assertIsNotNone(host_match, "Missing #uiInspectorTriggerHost in editor_3d_studio.html")
        self.assertEqual(
            host_match.group(2).strip(),
            "",
            "#uiInspectorTriggerHost must remain empty in static HTML",
        )

        # Portal static export build must bundle editor_ui_inspector.css without dead toggle button
        with tempfile.TemporaryDirectory(prefix="portal_uii_test_") as tmp_str:
            out_dir = Path(tmp_str)
            portal_res = editor_shell.build(ui_dir, out_dir)
            self.assertIn("editor_ui_inspector.css", portal_res["assets"])
            self.assertTrue((out_dir / "editor-assets" / "editor_ui_inspector.css").is_file())
            exported_html = (out_dir / "editor.html").read_text(encoding="utf-8")
            self.assertIn("uiInspectorTriggerHost", exported_html)
            self.assertNotIn("uiInspectorToggleBtn", exported_html)

        # HTTP routes and path-traversal guards on SunnyE2EServerHarness
        with SunnyE2EServerHarness(client_timeout=30.0) as harness:
            client = harness.client
            for route, expected_ctype, min_bytes in (
                ("/ui/editor_ui_inspector.js", "javascript", 256),
                ("/ui/editor_ui_inspector.css", "text/css", 128),
            ):
                status, headers, body = client.request("GET", route, as_raw=True)
                self.assertEqual(status, 200, f"GET {route} failed: status={status}")
                self.assertIn(expected_ctype, headers.get("Content-Type", ""))
                self.assertGreater(len(body), min_bytes)

            for bad_route in (
                "/ui/vendor/aura-clash-ui/../../editor_ui_inspector.js",
                "/ui/../../core/jewelry/web_studio.py",
                "/ui/editor_ui_inspector.py",
                "/ui/vendor/aura-clash-ui/LICENSE",
            ):
                bad_status, _, _ = client.request("GET", bad_route, as_raw=True)
                self.assertIn(bad_status, (403, 404), f"Unsafe route allowed: {bad_route} -> {bad_status}")

    def test_playwright_layout_responsive_zero_overflow_both_themes(self) -> None:
        pw_python = UIAuditHelper.find_playwright_python()
        if not pw_python:
            self.skipTest("Playwright Python unavailable")

        with tempfile.TemporaryDirectory(prefix="uii_layout_pw_", ignore_cleanup_errors=True) as tmp_str:
            tmp_dir = Path(tmp_str)
            with SunnyE2EServerHarness(client_timeout=30.0) as harness:
                harness.ensure_project_catalog()
                client = harness.client

                voice_wav = write_pcm_wav(tmp_dir / "voice_layout.wav", duration_sec=3.0)
                _, _, up = client.upload_file(voice_wav)
                st_sub, _, sub = client.post_json(
                    "/api/content/submit-single",
                    {
                        "project_root": str(harness.project_root),
                        "title": "1205_Nhan_Kim_Cuong_Preview_Sample_Long_Title_Responsive_Audit_v2",
                        "script": "Kiểm tra bố cục responsive 1440px, 1280px và 480px trên cả hai giao diện.",
                        "audio_path": up["staged_path"],
                    },
                )
                self.assertEqual(st_sub, 200, sub)
                cid = sub["result"]["content_id"]

                script = r'''
import json
import sys
from playwright.sync_api import sync_playwright

base_url, cid = sys.argv[1], sys.argv[2]
out = {"errors": [], "overflows": [], "checks": []}

VIEWPORTS = [
    {"name": "1440x900", "width": 1440, "height": 900},
    {"name": "1280x720", "width": 1280, "height": 720},
    {"name": "480x900", "width": 480, "height": 900},
]

GLOBAL_AND_TAB1_SELECTORS = [
    ".atelier-shell",
    ".atelier-topbar",
    "#auraClashControlBar",
    ".atelier-welcome",
    ".atelier-welcome-tools",
    ".atelier-environment-compact",
    ".atelier-environment-reveal",
    ".atelier-environment-content",
    ".atelier-day",
    "#atelierEnvironmentBody",
    "#wsHandoffNotice",
    "#wsTasks",
    "#workflowTaskPanel",
    "#workflowTransfer",
    "#nasAsyncSyncPill",
    "#uiInspectorBanner",
    "#uiInspectorDrawer",
    "#acTabsShell",
    "#modePane_create",
    ".unified-mode-layout",
    ".unified-mode-sidebar",
    ".unified-mode-main",
    ".mode-step-card",
    ".m2-workspace-head",
    "#m2ActiveScriptTitle",
    ".scope-list",
    ".scope-item",
    ".scope-toolbar",
    ".codex-quick-grid",
    "#acTitleInputSlot",
    "#acModeRadioSlot",
    "#acStep3TogglesSlot",
    "#rhTabsSlot",
    "#rhTitleInputSlot",
    "#rhModeRadioSlot",
    "#rhStep3TogglesSlot",
    "#rhStep3ActionDeck",
    "#m2BatchDrawer",
    "#folderIntakeWorkspace",
    ".fi-sb-header",
    ".fi-beat-row",
    "#sourceWorkspaceRoot",
    "#swUnifiedBar",
    "#swGrid",
    "#swNasDrawer",
    "#createAdvancedDrawer",
    "#srcViolationBox",
    ".shared-strip-items",
]

TAB2_SELECTORS = [
    ".atelier-shell",
    "#nasAsyncSyncPill",
    "#uiInspectorBanner",
    "#uiInspectorDrawer",
    "#modePane_timeline",
    ".cc-wb",
    ".cc-wb-topbar",
    ".cc-wb-tl-toolbar",
    "#acTimelineZoomSliderSlot",
    "#rhTimelineZoomSliderSlot",
    "#ccWbLintDrawer",
    "#ccWbPopoverHost",
    "#ccWbContextMenu",
    "#ccWbSwapVideoModal",
    "#editorBuildHistory",
    "#buildAuditHistoryBox",
    ".audit-batch-tab",
]

TAB3_SELECTORS = [
    ".atelier-shell",
    "#nasAsyncSyncPill",
    "#uiInspectorBanner",
    "#uiInspectorDrawer",
    "#modePane_srt",
    "#elsttCreditPill",
    "#elsttQuotaPanel",
    "#elsttDraftList",
    ".elstt-draft-row",
    "#elsttTrackList",
    ".elstt-track-row",
    "#elsttCapcutPreviewBox",
    "#rhMaxLinesRadioSlot",
    "#rhSrtCommonChecksSlot",
    "#rhSrtStyleTogglesSlot",
    "#rhSrtRunActionSlot",
    "#elsttSafetyGateBar",
    ".elstt-style-preview-text",
    "#elsttProgressBox",
    "#elsttResultPaths",
    "#elsttTimelineView",
    ".elstt-cue-row",
    "#elsttRawSrtView",
]

SETTINGS_MODAL_SELECTORS = [
    "#settingsModalOverlay .settings-shell-3d",
    "#stgPane_auto",
    "#stgPane_presentation",
    "#stgPresentationPreview",
]


def measure_overflow(page, label, selectors):
    issues = page.evaluate(
        """({ label, selectors }) => {
            const bad = [];
            const vw = window.innerWidth;
            const docSw = document.documentElement.scrollWidth;
            if (docSw > vw) {
                bad.push({ label, selector: 'documentElement', kind: 'doc_scrollWidth', sw: docSw, vw });
            }
            const bodySw = document.body.scrollWidth;
            if (bodySw > vw) {
                bad.push({ label, selector: 'body', kind: 'body_scrollWidth', sw: bodySw, vw });
            }
            for (const sel of selectors) {
                const nodes = document.querySelectorAll(sel);
                for (let i = 0; i < nodes.length; i++) {
                    const el = nodes[i];
                    if (el.id === 'ccWbInspectorDrawer' && !el.classList.contains('is-open')) continue;
                    const cs = getComputedStyle(el);
                    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
                    if (el.closest('[hidden]')) continue;
                    const rect = el.getBoundingClientRect();
                    if (rect.width <= 0 || rect.height <= 0) continue;
                    if (el.scrollWidth > el.clientWidth) {
                        bad.push({
                            label,
                            selector: sel,
                            idx: i,
                            kind: 'scrollWidth',
                            sw: el.scrollWidth,
                            cw: el.clientWidth,
                            vw,
                        });
                    }
                    if (Math.round(rect.right) > vw) {
                        bad.push({
                            label,
                            selector: sel,
                            idx: i,
                            kind: 'rect_right',
                            right: Math.round(rect.right),
                            vw,
                        });
                    }
                }
            }
            return bad;
        }""",
        {"label": label, "selectors": selectors},
    )
    out["overflows"].extend(issues)


def set_theme(page, theme_name):
    current = page.get_attribute("body", "data-theme")
    if current == theme_name:
        return
    if theme_name == "atelier":
        page.click("#acBtnBackupTheme")
    elif theme_name == "rubber-hose":
        page.click("#rhBtnSelectTheme")
    else:
        page.click("#acBtnRestoreAura")
    page.wait_for_function("(t) => document.body.getAttribute('data-theme') === t", arg=theme_name, timeout=10000)
    page.wait_for_timeout(120)


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: out["errors"].append(f"pageerror: {e}"))
    page.on("console", lambda m: out["errors"].append(f"console: {m.text}") if m.type == "error" else None)
    page.on("response", lambda r: out["errors"].append(f"http {r.status}: {r.url}") if r.status >= 400 else None)

    page.goto(base_url + "/editor", wait_until="load", timeout=30000)
    page.wait_for_selector("#auraClashControlBar", timeout=15000)
    page.wait_for_selector("#uiInspectorToggleBtn", timeout=15000)
    page.wait_for_selector(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]', timeout=15000)
    page.click(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]')
    page.wait_for_selector("#swToggleNasBtn", timeout=15000)

    # Verify desktop workstation title remains 1 line in aura-clash
    out["ws_title_height_1440"] = page.evaluate("""() => {
        const el = document.querySelector('#atelierEnvironmentToggle .atelier-environment-title');
        if (!el || !el.firstChild) return 999;
        const r = document.createRange();
        r.selectNodeContents(el.firstChild);
        return Math.round(r.getBoundingClientRect().height);
    }""")

    for theme_name in ("aura-clash", "rubber-hose", "atelier"):
        set_theme(page, theme_name)
        for vp in VIEWPORTS:
            page.set_viewport_size({"width": vp["width"], "height": vp["height"]})
            page.wait_for_timeout(120)

            # 1. Default state across Tab 1, Tab 2, Tab 3 (with long-title article selected)
            page.evaluate("() => window.SunnyModes.switchMode('create')")
            page.wait_for_timeout(80)
            measure_overflow(page, f"{theme_name}/{vp['name']}/tab1_default", GLOBAL_AND_TAB1_SELECTORS)

            page.evaluate("() => window.SunnyModes.switchMode('timeline')")
            page.wait_for_timeout(80)
            measure_overflow(page, f"{theme_name}/{vp['name']}/tab2_default", TAB2_SELECTORS)

            page.evaluate("() => window.SunnyModes.switchMode('srt')")
            page.wait_for_timeout(80)
            measure_overflow(page, f"{theme_name}/{vp['name']}/tab3_default", TAB3_SELECTORS)

            # 2. Populated / Hidden-UI Inspector states + Inspector Drawer itself (incl. global.env_panel at 480px)
            page.evaluate("() => { window.SunnyUiInspector.open(); window.SunnyUiInspector.enableGroup('global'); }")
            page.wait_for_timeout(100)
            page.evaluate("() => window.SunnyUiInspector.enableGroup('tab1')")
            page.wait_for_timeout(120)
            measure_overflow(page, f"{theme_name}/{vp['name']}/tab1_populated", GLOBAL_AND_TAB1_SELECTORS)

            # Tab 2 populated: wait cleanly for CSS width transition on #ccWbInspectorDrawer
            page.evaluate("() => { window.SunnyUiInspector.disableGroup('tab1'); window.SunnyUiInspector.enableGroup('tab2'); }")
            page.wait_for_function(
                """() => {
                    const d = document.getElementById('ccWbInspectorDrawer');
                    if (!d || !d.classList.contains('is-open')) return false;
                    const cs = getComputedStyle(d);
                    const r = d.getBoundingClientRect();
                    return parseFloat(cs.opacity || '0') >= 0.99 && r.width >= 300;
                }""",
                timeout=5000,
            )
            measure_overflow(page, f"{theme_name}/{vp['name']}/tab2_populated", TAB2_SELECTORS + ["#ccWbInspectorDrawer"])

            # Measure tab2_ctx_menu clamping WITHOUT tab2.swap_modal open simultaneously
            page.evaluate("() => { window.SunnyUiInspector.disable('tab2.swap_modal'); window.SunnyUiInspector.enable('tab2.inline_text_ctx'); }")
            page.wait_for_timeout(80)
            ctx_rect = page.evaluate("""() => {
                const el = document.getElementById('ccWbContextMenu');
                if (!el || el.hidden) return null;
                const r = el.getBoundingClientRect();
                return {
                    left: r.left,
                    right: r.right,
                    top: r.top,
                    bottom: r.bottom,
                    vw: window.innerWidth,
                    vh: window.innerHeight,
                    sw: el.scrollWidth,
                    cw: el.clientWidth,
                };
            }""")
            if ctx_rect:
                if (
                    ctx_rect["left"] < 0
                    or round(ctx_rect["right"]) > ctx_rect["vw"]
                    or ctx_rect["top"] < 0
                    or round(ctx_rect["bottom"]) > ctx_rect["vh"]
                    or ctx_rect["sw"] > ctx_rect["cw"]
                ):
                    out["overflows"].append({"label": f"{theme_name}/{vp['name']}/tab2_ctx_menu", "detail": ctx_rect})

            # Tab 3 populated (includes #elsttCapcutPreviewBox, #elsttSafetyGateBar, .elstt-style-preview-text)
            page.evaluate("() => { window.SunnyUiInspector.disableGroup('tab2'); window.SunnyUiInspector.enableGroup('tab3'); }")
            page.wait_for_timeout(120)
            measure_overflow(page, f"{theme_name}/{vp['name']}/tab3_populated", TAB3_SELECTORS)

            # 3. All 5 Modals: Settings Modal + 4 <dialog>/#importZoomOverlay modals
            page.evaluate("() => { window.SunnyUiInspector.disableGroup('tab3'); window.SunnyUiInspector.enable('modal.settings_auto'); }")
            page.wait_for_selector("#settingsModalOverlay.open", timeout=10000)
            page.wait_for_timeout(120)
            measure_overflow(page, f"{theme_name}/{vp['name']}/modal_presentation", SETTINGS_MODAL_SELECTORS)

            page.evaluate("() => window.switchSettingsTab && window.switchSettingsTab('auto')")
            page.wait_for_timeout(100)
            measure_overflow(page, f"{theme_name}/{vp['name']}/modal_auto", SETTINGS_MODAL_SELECTORS)

            for modal_id, wait_sel, modal_sels in (
                ("modal.source_library", "#sourceLibraryDialog[open]", ["#sourceLibraryDialog", "#sourceLibraryRoot"]),
                ("modal.workflow_dialog", "#workflowDialog[open]", ["#workflowDialog"]),
                ("modal.sku_dialog", "#atelierSkuDialog[open]", ["#atelierSkuDialog"]),
                ("modal.import_zoom", "#importZoomOverlay.open", ["#importZoomOverlay", "#importZoomImg"]),
            ):
                page.evaluate("(id) => window.SunnyUiInspector.enable(id)", modal_id)
                page.wait_for_selector(wait_sel, timeout=10000)
                page.wait_for_timeout(80)
                measure_overflow(page, f"{theme_name}/{vp['name']}/{modal_id}", modal_sels)

            page.evaluate("() => { window.SunnyUiInspector.resetAll(); window.SunnyUiInspector.close(); }")
            page.wait_for_timeout(100)
            out["checks"].append(f"{theme_name}/{vp['name']}")

    browser.close()

print(json.dumps(out, ensure_ascii=False))
'''
                script_path = tmp_dir / "run_layout_pw.py"
                script_path.write_text(script, encoding="utf-8")
                proc = subprocess.run(
                    [pw_python, str(script_path), harness.base_url, cid],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=180,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"Playwright failed: stdout={proc.stdout!r} stderr={proc.stderr!r}")
                report = json.loads(proc.stdout.strip().splitlines()[-1])
                self.assertEqual(report["errors"], [], f"Browser errors: {report['errors']!r}")
                self.assertLessEqual(report["ws_title_height_1440"], 24, f"Title wrapped: {report['ws_title_height_1440']}")
                self.assertEqual(len(report["checks"]), 9, report["checks"])
                self.assertEqual(
                    report["overflows"],
                    [],
                    f"Horizontal overflow/clipping detected: {json.dumps(report['overflows'], ensure_ascii=False)}",
                )

    def test_playwright_ui_inspector_all_29_targets_guards_and_reset(self) -> None:
        pw_python = UIAuditHelper.find_playwright_python()
        if not pw_python:
            self.skipTest("Playwright Python unavailable")

        with tempfile.TemporaryDirectory(prefix="uii_inspector_pw_", ignore_cleanup_errors=True) as tmp_str:
            tmp_dir = Path(tmp_str)
            with SunnyE2EServerHarness(client_timeout=30.0) as harness:
                harness.ensure_project_catalog()
                client = harness.client

                voice_wav = write_pcm_wav(tmp_dir / "voice_uii.wav", duration_sec=3.0)
                _, _, up = client.upload_file(voice_wav)
                st_sub, _, sub = client.post_json(
                    "/api/content/submit-single",
                    {
                        "project_root": str(harness.project_root),
                        "title": "Bài Test UI Inspector 29 Targets",
                        "script": "Kiểm tra toàn bộ 29 mục ẩn, non-LIFO, chặn fetch/XHR và reset sạch sẽ.",
                        "audio_path": up["staged_path"],
                    },
                )
                self.assertEqual(st_sub, 200, sub)

                expected_flat = [tid for group in EXPECTED_TARGETS.values() for tid in group]

                script = r'''
import json
import sys
from playwright.sync_api import sync_playwright

base_url = sys.argv[1]
expected_targets = json.loads(sys.argv[2])
out = {
    "errors": [],
    "api_write_requests": [],
    "hover_write_requests": [],
    "target_results": {},
    "exclusivity": {},
    "prerequisites": {},
    "non_lifo": {},
    "outside_click": {},
    "modal_sync": {},
    "mutation_guard": {},
    "reset_audit": {},
    "storage_isolation": {},
    "atelier_audit": {},
}

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: out["errors"].append(f"pageerror: {e}"))
    page.on("console", lambda m: out["errors"].append(f"console: {m.text}") if m.type == "error" else None)
    page.on("response", lambda r: out["errors"].append(f"http {r.status}: {r.url}") if r.status >= 400 else None)

    record_writes = {"mode": None}

    def on_request(req):
        if record_writes["mode"] == "guard" and req.method != "GET" and "/api/" in req.url:
            out["api_write_requests"].append({"method": req.method, "url": req.url})
        elif record_writes["mode"] == "hover" and req.method != "GET" and "/api/" in req.url:
            out["hover_write_requests"].append({"method": req.method, "url": req.url})

    page.on("request", on_request)

    page.goto(base_url + "/editor", wait_until="load", timeout=30000)
    page.wait_for_selector("#uiInspectorToggleBtn", timeout=15000)
    page.wait_for_function("() => !!window.SunnyUiInspector", timeout=15000)

    # 1. API surface & 29 targets check
    out["api_methods"] = page.evaluate("""() => {
        const api = window.SunnyUiInspector;
        const keys = ['open', 'close', 'toggleDrawer', 'enable', 'disable', 'toggle',
                      'isTargetActive', 'enableGroup', 'disableGroup', 'resetAll',
                      'getState', 'listTargets'];
        return {
            hasAllMethods: keys.every(k => typeof api[k] === 'function'),
            targets: api.listTargets().map(t => ({ id: t.id, group: t.group, tab: t.tab, active: t.active })),
            initialState: api.getState(),
            bannerHiddenInitially: !!document.getElementById('uiInspectorBanner')?.hidden,
            hostHasBtn: !!document.querySelector('#uiInspectorTriggerHost #uiInspectorToggleBtn'),
            bannerHasOpenBtn: !!document.getElementById('uiInspectorBannerOpenBtn'),
            bannerHasResetBtn: !!document.getElementById('uiInspectorBannerResetBtn'),
        };
    }""")

    # Snapshot pre-preview state & set localStorage sentinel for storage isolation test
    pre_snapshot = page.evaluate("""() => {
        localStorage.setItem('__uii_test_persist__', 'live_v1');
        return {
            mode: window.SunnyUiInspector.getState().activeMode,
            theme: document.body.getAttribute('data-theme'),
            scriptCards: document.querySelectorAll('#m2ScriptListBox .unified-profile-item').length,
            draftRows: document.querySelectorAll('#elsttDraftList .elstt-draft-row').length,
            tlTracks: document.querySelectorAll('#modePane_timeline .emb-tl-track-row').length,
            srtVal: document.getElementById('elsttSrtEditor')?.value || '',
        };
    }""")

    # 2. Open drawer via #uiInspectorToggleBtn, test search + group filters
    page.click("#uiInspectorToggleBtn")
    page.wait_for_selector("#uiInspectorDrawer:not([hidden])", timeout=5000)
    out["drawer_open_state"] = page.evaluate("() => window.SunnyUiInspector.getState().open")

    page.fill("#uiInspectorSearch", "quota")
    page.wait_for_timeout(60)
    out["search_filter"] = {
        "quota_visible": page.locator('.uii-toggle-input[data-uii-target="tab3.quota_and_drafts"]').is_visible(),
        "batch_visible": page.locator('.uii-toggle-input[data-uii-target="tab1.batch_drawer"]').is_visible(),
    }
    page.fill("#uiInspectorSearch", "")
    page.wait_for_timeout(60)

    tab1_filter = page.locator('#uiInspectorFilters [data-uii-filter="tab1"]').first
    all_filter = page.locator('#uiInspectorFilters [data-uii-filter="all"]').first
    if tab1_filter.count() > 0 and all_filter.count() > 0:
        tab1_filter.click()
        page.wait_for_timeout(50)
        out["group_filter"] = {
            "tab1_visible": page.locator('.uii-toggle-input[data-uii-target="tab1.batch_drawer"]').is_visible(),
            "tab3_visible": page.locator('.uii-toggle-input[data-uii-target="tab3.quota_and_drafts"]').is_visible(),
        }
        all_filter.click()
        page.wait_for_timeout(50)

    # 3. Verify every single one of the 29 targets toggles ON & OFF cleanly
    TARGET_PROBES = {
        "global.env_panel": "() => !document.getElementById('atelierEnvironmentBody')?.hidden && !document.getElementById('wsPairing')?.hidden && !document.getElementById('wsAdmin')?.hidden",
        "global.handoff_tasks": "() => !document.getElementById('wsHandoffNotice')?.hidden && !document.getElementById('wsTasks')?.hidden && (document.getElementById('wsTaskList')?.children.length || 0) >= 1",
        "global.workflow_progress": "() => !document.getElementById('workflowTaskPanel')?.hidden && !document.getElementById('workflowTransfer')?.hidden",
        "global.nas_sync_pill": "() => { const p = document.getElementById('nasAsyncSyncPill'); return !!p && !p.hidden; }",
        "tab1.batch_drawer": "() => !document.getElementById('modePane_create')?.hidden && !!document.getElementById('m2BatchDrawer')?.open && !document.getElementById('m2BatchBuildFooter')?.hidden",
        "tab1.folder_scan": "() => !!document.getElementById('folderIntakeDetails')?.open && !document.getElementById('folderIntakeWorkspace')?.hidden",
        "tab1.folder_analyzing": "() => !!document.getElementById('folderIntakeDetails')?.open && !document.getElementById('folderIntakeWorkspace')?.hidden && !!document.querySelector('#folderIntakeWorkspace .fi-progress-box')",
        "tab1.folder_storyboard": "() => !!document.getElementById('folderIntakeDetails')?.open && !!document.querySelector('#folderIntakeWorkspace .fi-sb-header') && document.querySelectorAll('#folderIntakeWorkspace .fi-beat-row').length >= 1",
        "tab1.editing_vibi": "() => !document.getElementById('srcEditingBanner')?.hidden && !document.getElementById('srcVibiProgressWrap')?.hidden",
        "tab1.broll_basket": "() => document.querySelectorAll('#swGrid .sw-card').length >= 1 && !document.getElementById('swUnifiedBar')?.hidden && !document.querySelector('#sourceWorkspaceRoot .sw-selection')?.hidden",
        "tab1.nas_drawer": "() => !document.getElementById('swNasDrawer')?.hidden && document.querySelectorAll('#swNasGrid .sw-mini-card').length >= 1",
        "tab1.advanced_compliance": "() => !!document.getElementById('createAdvancedDrawer')?.open && !document.getElementById('srcViolationBox')?.hidden",
        "tab2.timeline_populated": "() => !document.getElementById('modePane_timeline')?.hidden && document.querySelectorAll('#modePane_timeline .emb-tl-track-row').length >= 1 && !document.getElementById('ccWbActiveHiddenPill')?.hidden && !document.getElementById('ccWbRemixAlertBtn')?.hidden",
        "tab2.inspector_drawer": "() => !!document.getElementById('ccWbInspectorDrawer')?.classList.contains('is-open')",
        "tab2.lint_drawer": "() => !document.getElementById('ccWbLintDrawer')?.hidden",
        "tab2.popover_add": "() => !document.getElementById('ccWbPopoverHost')?.hidden",
        "tab2.inline_text_ctx": "() => !document.getElementById('ccWbInlineTextEditor')?.hidden && !document.getElementById('ccWbContextMenu')?.hidden",
        "tab2.swap_modal": "() => !document.getElementById('ccWbSwapVideoModal')?.hidden",
        "tab2.build_history": "() => !!document.getElementById('editorBuildHistory')?.open && document.querySelectorAll('#buildAuditHistoryBox .audit-batch-tab').length >= 1",
        "tab3.quota_and_drafts": "() => !document.getElementById('modePane_srt')?.hidden && !document.getElementById('elsttQuotaPanel')?.hidden && document.querySelectorAll('#elsttDraftList .elstt-draft-row').length >= 1",
        "tab3.tracks_lanes": "() => !document.getElementById('elsttInspectedDraftName')?.hidden && document.querySelectorAll('#elsttTrackList .elstt-track-row').length >= 1",
        "tab3.running_progress": "() => !document.getElementById('elsttProgressBox')?.hidden && !document.getElementById('elsttResultPaths')?.hidden && !document.getElementById('elsttMonitorSafetyPill')?.hidden",
        "tab3.waveform_cues": "() => !document.getElementById('elsttTimelineView')?.hidden && document.querySelectorAll('#elsttCueList .elstt-cue-row').length >= 1 && !!document.getElementById('elsttSafetyGateBar')",
        "tab3.advanced_raw_srt": "() => !!document.getElementById('elsttAdvancedParamsDetails')?.open && !document.getElementById('elsttRawSrtView')?.hidden",
        "modal.settings_auto": "() => !!document.getElementById('settingsModalOverlay')?.classList.contains('open') && document.getElementById('stgPresentationPreview')?.getAttribute('data-has-preview') === '1' && !document.getElementById('stgPresentationPreview')?.hidden",
        "modal.source_library": "() => !!document.getElementById('sourceLibraryDialog')?.open",
        "modal.workflow_dialog": "() => !!document.getElementById('workflowDialog')?.open",
        "modal.sku_dialog": "() => !!document.getElementById('atelierSkuDialog')?.open",
        "modal.import_zoom": "() => !!document.getElementById('importZoomOverlay')?.classList.contains('open')",
    }

    for tid in expected_targets:
        cb = page.locator(f'.uii-toggle-input[data-uii-target="{tid}"]')
        if cb.count() == 0:
            out["target_results"][tid] = {"error": "missing_checkbox"}
            continue
        page.evaluate(
            "(id) => document.querySelector(`.uii-toggle-input[data-uii-target='${id}']`)?.scrollIntoView({ block: 'center', behavior: 'instant' })",
            tid,
        )
        cb.check(force=True)
        page.wait_for_timeout(80)
        probe_fn = TARGET_PROBES[tid]
        res_on = page.evaluate(
            """({ tid, probeSrc }) => {
                const fn = eval('(' + probeSrc + ')');
                return {
                    active: window.SunnyUiInspector.isTargetActive(tid),
                    bodyActive: document.body.dataset.uiInspectorActive,
                    count: parseInt(document.body.dataset.uiInspectorCount || '0', 10),
                    bannerVisible: !document.getElementById('uiInspectorBanner')?.hidden,
                    badgeText: (document.getElementById('uiInspectorBadge')?.textContent || '').trim(),
                    probe: !!fn(),
                };
            }""",
            {"tid": tid, "probeSrc": probe_fn},
        )
        page.evaluate("(id) => window.SunnyUiInspector.disable(id)", tid)
        page.wait_for_timeout(50)
        res_off = page.evaluate("(id) => window.SunnyUiInspector.isTargetActive(id)", tid)
        out["target_results"][tid] = {"on": res_on, "off_active": res_off}

    page.evaluate("() => window.SunnyUiInspector.resetAll()")
    page.wait_for_timeout(80)

    # 4. Exclusive groups & prerequisites
    out["exclusivity"] = page.evaluate("""() => {
        const api = window.SunnyUiInspector;
        api.resetAll();
        api.enable('tab1.folder_scan');
        const scanActive = api.isTargetActive('tab1.folder_scan');
        api.enable('tab1.folder_analyzing');
        const afterAn = { scan: api.isTargetActive('tab1.folder_scan'), an: api.isTargetActive('tab1.folder_analyzing') };
        api.enable('tab1.folder_storyboard');
        const afterSb = { an: api.isTargetActive('tab1.folder_analyzing'), sb: api.isTargetActive('tab1.folder_storyboard') };

        api.enable('tab3.waveform_cues');
        api.enable('tab3.advanced_raw_srt');
        const tab3Excl = { wave: api.isTargetActive('tab3.waveform_cues'), raw: api.isTargetActive('tab3.advanced_raw_srt') };

        api.enable('modal.settings_auto');
        api.enable('modal.source_library');
        const modalExcl = {
            stg: api.isTargetActive('modal.settings_auto'),
            stgOpen: !!document.getElementById('settingsModalOverlay')?.classList.contains('open'),
            lib: api.isTargetActive('modal.source_library'),
            libOpen: !!document.getElementById('sourceLibraryDialog')?.open,
        };

        api.resetAll();
        api.enableGroup('tab1');
        const grp1 = {
            scan: api.isTargetActive('tab1.folder_scan'),
            an: api.isTargetActive('tab1.folder_analyzing'),
            sb: api.isTargetActive('tab1.folder_storyboard'),
        };
        api.resetAll();
        api.enableGroup('tab3');
        const grp3 = {
            wave: api.isTargetActive('tab3.waveform_cues'),
            raw: api.isTargetActive('tab3.advanced_raw_srt'),
        };
        api.resetAll();
        return { scanActive, afterAn, afterSb, tab3Excl, modalExcl, grp1, grp3 };
    }""")

    out["prerequisites"] = page.evaluate("""() => {
        const api = window.SunnyUiInspector;
        api.resetAll();
        api.enable('tab1.nas_drawer');
        const nasDeps = {
            nas: api.isTargetActive('tab1.nas_drawer'),
            basket: api.isTargetActive('tab1.broll_basket'),
        };
        api.resetAll();
        api.enable('tab2.inspector_drawer');
        const tlDeps = {
            insp: api.isTargetActive('tab2.inspector_drawer'),
            tl: api.isTargetActive('tab2.timeline_populated'),
        };
        api.resetAll();
        return { nasDeps, tlDeps };
    }""")

    # 4b. Non-LIFO cross-teardown
    out["non_lifo"] = page.evaluate("""() => {
        const api = window.SunnyUiInspector;
        api.resetAll();
        api.enable('tab1.editing_vibi');
        api.enable('tab1.batch_drawer');
        api.disable('tab1.editing_vibi');
        const tab1Check = {
            vibiActive: api.isTargetActive('tab1.editing_vibi'),
            batchActive: api.isTargetActive('tab1.batch_drawer'),
            editingHidden: !!document.getElementById('srcEditingBanner')?.hidden,
            vibiHidden: !!document.getElementById('srcVibiProgressWrap')?.hidden,
            batchOpen: !!document.getElementById('m2BatchDrawer')?.open,
        };
        api.disable('tab1.batch_drawer');

        api.enable('tab3.quota_and_drafts');
        api.enable('tab3.waveform_cues');
        api.disable('tab3.quota_and_drafts');
        const tab3Check = {
            quotaActive: api.isTargetActive('tab3.quota_and_drafts'),
            waveActive: api.isTargetActive('tab3.waveform_cues'),
            quotaHidden: !!document.getElementById('elsttQuotaPanel')?.hidden,
            timelineVisible: !document.getElementById('elsttTimelineView')?.hidden,
            cueCount: document.querySelectorAll('#elsttCueList .elstt-cue-row').length,
        };
        api.disable('tab3.waveform_cues');
        api.resetAll();
        return { tab1Check, tab3Check };
    }""")

    # 5. Outside-click persistence on global.env_panel & tab2.popover_add when clicking inside #uiInspectorDrawer
    page.evaluate("() => { window.SunnyUiInspector.open(); window.SunnyUiInspector.enable('global.env_panel'); }")
    page.wait_for_timeout(60)
    page.click("#uiInspectorSearch")
    page.wait_for_timeout(60)
    out["outside_click"]["env_panel"] = page.evaluate("""() => ({
        active: window.SunnyUiInspector.isTargetActive('global.env_panel'),
        envVisible: !document.getElementById('atelierEnvironmentBody')?.hidden,
    })""")

    page.evaluate("() => window.SunnyUiInspector.enable('tab2.popover_add')")
    page.wait_for_timeout(60)
    page.click("#uiInspectorSearch")
    page.wait_for_timeout(60)
    out["outside_click"]["popover_add"] = page.evaluate("""() => ({
        active: window.SunnyUiInspector.isTargetActive('tab2.popover_add'),
        popoverVisible: !document.getElementById('ccWbPopoverHost')?.hidden,
    })""")
    page.evaluate("() => window.SunnyUiInspector.resetAll()")

    # 6. Native modal close sync across ALL 5 modal targets
    page.evaluate("() => window.SunnyUiInspector.enable('modal.settings_auto')")
    page.wait_for_selector("#settingsModalOverlay.open", timeout=5000)
    page.evaluate("() => window.closeSettingsModal()")
    page.wait_for_timeout(80)
    out["modal_sync"]["settings_after_close_fn"] = page.evaluate("""() => ({
        targetActive: window.SunnyUiInspector.isTargetActive('modal.settings_auto'),
        overlayOpen: !!document.getElementById('settingsModalOverlay')?.classList.contains('open'),
        count: window.SunnyUiInspector.getState().activeCount,
    })""")

    page.evaluate("() => window.SunnyUiInspector.enable('modal.settings_auto')")
    page.wait_for_selector("#settingsModalOverlay.open", timeout=5000)
    page.keyboard.press("Escape")
    page.wait_for_timeout(80)
    out["modal_sync"]["settings_after_esc"] = page.evaluate("""() => ({
        targetActive: window.SunnyUiInspector.isTargetActive('modal.settings_auto'),
        overlayOpen: !!document.getElementById('settingsModalOverlay')?.classList.contains('open'),
    })""")

    for mid, dlg_id, key in (
        ("modal.source_library", "sourceLibraryDialog", "source_lib_after_close"),
        ("modal.workflow_dialog", "workflowDialog", "workflow_dlg_after_close"),
        ("modal.sku_dialog", "atelierSkuDialog", "sku_dlg_after_close"),
    ):
        page.evaluate("(id) => window.SunnyUiInspector.enable(id)", mid)
        page.wait_for_selector(f"#{dlg_id}[open]", timeout=5000)
        page.evaluate("(d) => document.getElementById(d).close()", dlg_id)
        page.wait_for_timeout(80)
        out["modal_sync"][key] = page.evaluate("(id) => window.SunnyUiInspector.isTargetActive(id)", mid)

    page.evaluate("() => window.SunnyUiInspector.enable('modal.import_zoom')")
    page.wait_for_selector("#importZoomOverlay.open", timeout=5000)
    page.locator('#importZoomOverlay button:has-text("Đóng")').click()
    page.wait_for_timeout(80)
    out["modal_sync"]["import_zoom_after_close"] = page.evaluate("""() => ({
        targetActive: window.SunnyUiInspector.isTargetActive('modal.import_zoom'),
        open: !!document.getElementById('importZoomOverlay')?.classList.contains('open'),
    })""")

    # 7. Non-destructive mutation guardrail: fetch + XHR + all action entrypoints + #swGrid hover + localStorage isolation
    page.evaluate("""() => {
        window.SunnyUiInspector.enable('tab1.batch_drawer');
        window.SunnyUiInspector.enable('tab1.broll_basket');
        window.SunnyUiInspector.enable('tab2.timeline_populated');
        window.SunnyUiInspector.enable('tab3.quota_and_drafts');
        window.SunnyUiInspector.enable('tab3.waveform_cues');
    }""")
    page.wait_for_timeout(100)

    out["active_preview_marker_count"] = page.evaluate(
        "() => document.querySelectorAll('[data-uii-preview]').length"
    )

    # Switch back to Tab 1 while keeping tab2/tab3 targets active, then hover #swGrid .sw-card
    page.evaluate("() => window.SunnyModes.switchMode('create')")
    page.wait_for_selector("#modePane_create:not([hidden]) #swGrid .sw-card", timeout=5000)
    record_writes["mode"] = "hover"
    page.locator("#swGrid .sw-card").first.hover()
    page.wait_for_timeout(120)
    page.mouse.move(10, 10)
    record_writes["mode"] = None

    # Test fetch + XHR + mutating entrypoints + localStorage mutation while previewMode is active
    record_writes["mode"] = "guard"
    out["mutation_guard"] = page.evaluate("""async () => {
        const res = { blockedFetch: null, blockedXhr: null, previewDraftPresent: false };
        res.previewDraftPresent = (
            window.SunnyEmbeddedTimeline?.getActiveDraftKey?.() === '__preview_draft__'
            || (window.SunnyEmbeddedTimeline?.getDrafts?.() || []).some(d => d && d.job_id === '__preview_draft__')
        );
        localStorage.setItem('__uii_test_persist__', 'preview_mutated');
        localStorage.setItem('__uii_preview_only__', '1');

        try {
            const r = await window.fetch('/api/settings', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ test_preview_guard: true }),
            });
            res.blockedFetch = await r.json();
        } catch (err) {
            res.blockedFetch = { threw: String(err) };
        }

        res.blockedXhr = await new Promise((resolve) => {
            try {
                const xhr = new XMLHttpRequest();
                xhr.open('POST', '/api/settings', true);
                xhr.setRequestHeader('Content-Type', 'application/json');
                xhr.onload = () => {
                    try {
                        resolve({ status: xhr.status, json: JSON.parse(xhr.responseText || '{}') });
                    } catch {
                        resolve({ status: xhr.status, text: xhr.responseText || '' });
                    }
                };
                xhr.onerror = () => resolve({ error: true });
                xhr.onabort = () => resolve({ aborted: true });
                xhr.send(JSON.stringify({ test_xhr_guard: true }));
                setTimeout(() => resolve({ timed_out_blocked: true }), 400);
            } catch (err) {
                resolve({ threw: String(err) });
            }
        });

        try { window.saveFullSettings && await window.saveFullSettings(); } catch {}
        try { window.SunnyWorkflow && window.SunnyWorkflow.start && await window.SunnyWorkflow.start(); } catch {}
        try { window.SunnyElevenLabsStt && window.SunnyElevenLabsStt.runOneClick && await window.SunnyElevenLabsStt.runOneClick(); } catch {}
        try { window.SunnyElevenLabsStt && window.SunnyElevenLabsStt.applyEditedSrtToDraft && await window.SunnyElevenLabsStt.applyEditedSrtToDraft(); } catch {}
        try { window.SunnyFolderIntake && window.SunnyFolderIntake.startAnalyze && await window.SunnyFolderIntake.startAnalyze(); } catch {}
        try { window.SunnyFolderIntake && window.SunnyFolderIntake.promoteVideoAsVoice && await window.SunnyFolderIntake.promoteVideoAsVoice(); } catch {}
        try { window.SunnyEmbeddedTimeline && window.SunnyEmbeddedTimeline.saveDraftToServer && await window.SunnyEmbeddedTimeline.saveDraftToServer(); } catch {}
        try { window.SunnyEmbeddedTimeline && window.SunnyEmbeddedTimeline.sendDirectlyToNas && await window.SunnyEmbeddedTimeline.sendDirectlyToNas(); } catch {}
        try { window.openCapcutOptional && await window.openCapcutOptional(); } catch {}
        return res;
    }""")
    page.wait_for_timeout(150)
    record_writes["mode"] = None

    # 8. Reset via #uiInspectorBannerResetBtn & verify strict clean restoration + GlassFieldGL trackedHidden == []
    page.click("#uiInspectorBannerResetBtn")
    page.wait_for_timeout(150)
    out["reset_audit"] = page.evaluate("""(pre) => {
        const api = window.SunnyUiInspector;
        const st = api.getState();
        const g = window.AuraClash?.glass;
        const trackedHidden = [];
        if (g) {
            g.rectsDirty = true;
            g._syncPills();
            for (const n of (g.pillNodes || [])) {
                if (!g._isPillVisible(n)) continue;
                const cs = getComputedStyle(n);
                const host = n.getRootNode?.()?.host;
                const det = host?.closest('details');
                if (parseFloat(cs.opacity) < 0.08 || (det && !det.open) || (host && host.id === 'acGlobalToast' && !n.classList.contains('up'))) {
                    trackedHidden.push({ id: host?.id || '', opacity: cs.opacity });
                }
            }
        }
        const tlDrafts = window.SunnyEmbeddedTimeline?.getDrafts?.() || [];
        return {
            state: st,
            bodyActive: document.body.dataset.uiInspectorActive,
            bodyCount: document.body.dataset.uiInspectorCount,
            bannerHidden: !!document.getElementById('uiInspectorBanner')?.hidden,
            badgeText: (document.getElementById('uiInspectorBadge')?.textContent || '').trim(),
            previewAttrCount: document.querySelectorAll('[data-uii-preview]').length,
            openDialogs: document.querySelectorAll('dialog[open]').length,
            settingsOpen: !!document.getElementById('settingsModalOverlay')?.classList.contains('open'),
            importZoomOpen: !!document.getElementById('importZoomOverlay')?.classList.contains('open'),
            previewDraftOptionCount: document.querySelectorAll('#embTlDraftSelector option[value="__preview_draft__"]').length,
            previewDraftActiveKey: window.SunnyEmbeddedTimeline?.getActiveDraftKey?.() || '',
            previewDraftInStore: tlDrafts.some(d => d && d.job_id === '__preview_draft__'),
            elsttCueCount: document.querySelectorAll('#elsttCueList .elstt-cue-row').length,
            elsttSrtVal: document.getElementById('elsttSrtEditor')?.value || '',
            elsttQuotaHidden: !!document.getElementById('elsttQuotaPanel')?.hidden,
            elsttTrackCount: document.querySelectorAll('#elsttTrackList .elstt-track-row').length,
            swCardCount: document.querySelectorAll('#swGrid .sw-card').length,
            fiWorkspaceHidden: !!document.getElementById('folderIntakeWorkspace')?.hidden,
            wfTaskPanelHidden: !!document.getElementById('workflowTaskPanel')?.hidden,
            vibiWrapHidden: !!document.getElementById('srcVibiProgressWrap')?.hidden,
            scriptCardsMatch: document.querySelectorAll('#m2ScriptListBox .unified-profile-item').length === pre.scriptCards,
            draftRowsMatch: document.querySelectorAll('#elsttDraftList .elstt-draft-row').length === pre.draftRows,
            tlTracksMatch: document.querySelectorAll('#modePane_timeline .emb-tl-track-row').length === pre.tlTracks,
            trackedHidden,
        };
    }""", pre_snapshot)

    out["storage_isolation"] = page.evaluate("""() => {
        const persisted = localStorage.getItem('__uii_test_persist__');
        const previewOnly = localStorage.getItem('__uii_preview_only__');
        localStorage.removeItem('__uii_test_persist__');
        return { persisted, previewOnly };
    }""")

    # 9. Verify Inspector also works cleanly in Atelier theme
    page.click("#acBtnBackupTheme")
    page.wait_for_function("() => document.body.getAttribute('data-theme') === 'atelier'", timeout=10000)
    page.evaluate("() => { window.SunnyUiInspector.enable('tab1.batch_drawer'); }")
    page.wait_for_timeout(80)
    out["atelier_audit"] = page.evaluate("""() => ({
        theme: document.body.getAttribute('data-theme'),
        toggleVisible: !!document.getElementById('uiInspectorToggleBtn'),
        bannerVisible: !document.getElementById('uiInspectorBanner')?.hidden,
        batchActive: window.SunnyUiInspector.isTargetActive('tab1.batch_drawer'),
    })""")
    page.evaluate("() => window.SunnyUiInspector.resetAll()")
    out["atelier_audit"]["theme_after_reset"] = page.get_attribute("body", "data-theme")

    browser.close()

print(json.dumps(out, ensure_ascii=False))
'''
                script_path = tmp_dir / "run_uii_pw.py"
                script_path.write_text(script, encoding="utf-8")
                proc = subprocess.run(
                    [pw_python, str(script_path), harness.base_url, json.dumps(expected_flat)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=180,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"Playwright failed: stdout={proc.stdout!r} stderr={proc.stderr!r}")
                report = json.loads(proc.stdout.strip().splitlines()[-1])
                self.assertEqual(report["errors"], [], f"Browser errors: {report['errors']!r}")

                api_meta = report["api_methods"]
                self.assertTrue(api_meta["hasAllMethods"], api_meta)
                self.assertTrue(api_meta["hostHasBtn"], api_meta)
                self.assertTrue(api_meta["bannerHasOpenBtn"], api_meta)
                self.assertTrue(api_meta["bannerHasResetBtn"], api_meta)
                self.assertTrue(api_meta["bannerHiddenInitially"], api_meta)
                self.assertEqual(api_meta["initialState"]["activeCount"], 0)
                self.assertFalse(api_meta["initialState"]["previewMode"])
                self.assertEqual(len(api_meta["targets"]), 29, api_meta["targets"])
                self.assertEqual({t["id"] for t in api_meta["targets"]}, set(expected_flat))

                self.assertTrue(report["drawer_open_state"])
                self.assertTrue(report["search_filter"]["quota_visible"])
                self.assertFalse(report["search_filter"]["batch_visible"])
                if "group_filter" in report:
                    self.assertTrue(report["group_filter"]["tab1_visible"])
                    self.assertFalse(report["group_filter"]["tab3_visible"])

                for tid in expected_flat:
                    t_res = report["target_results"].get(tid)
                    self.assertIsNotNone(t_res, f"Missing result for {tid}")
                    self.assertNotIn("error", t_res, f"Error on {tid}: {t_res}")
                    on = t_res["on"]
                    self.assertTrue(on["active"], f"{tid} did not activate: {t_res}")
                    self.assertEqual(on["bodyActive"], "true", f"{tid} body attr mismatch: {t_res}")
                    self.assertGreaterEqual(on["count"], 1, f"{tid} count mismatch: {t_res}")
                    self.assertTrue(on["bannerVisible"], f"{tid} banner not visible: {t_res}")
                    self.assertTrue(on["probe"], f"{tid} DOM probe failed: {t_res}")
                    self.assertFalse(t_res["off_active"], f"{tid} did not disable cleanly: {t_res}")

                excl = report["exclusivity"]
                self.assertTrue(excl["scanActive"])
                self.assertFalse(excl["afterAn"]["scan"])
                self.assertTrue(excl["afterAn"]["an"])
                self.assertFalse(excl["afterSb"]["an"])
                self.assertTrue(excl["afterSb"]["sb"])
                self.assertFalse(excl["tab3Excl"]["wave"])
                self.assertTrue(excl["tab3Excl"]["raw"])
                self.assertFalse(excl["modalExcl"]["stg"])
                self.assertFalse(excl["modalExcl"]["stgOpen"])
                self.assertTrue(excl["modalExcl"]["lib"])
                self.assertTrue(excl["modalExcl"]["libOpen"])
                self.assertFalse(excl["grp1"]["scan"])
                self.assertFalse(excl["grp1"]["an"])
                self.assertTrue(excl["grp1"]["sb"])
                self.assertNotEqual(excl["grp3"]["wave"], excl["grp3"]["raw"])

                prereq = report["prerequisites"]
                self.assertTrue(prereq["nasDeps"]["nas"])
                self.assertTrue(prereq["nasDeps"]["basket"])
                self.assertTrue(prereq["tlDeps"]["insp"])
                self.assertTrue(prereq["tlDeps"]["tl"])

                nl = report["non_lifo"]
                self.assertFalse(nl["tab1Check"]["vibiActive"])
                self.assertTrue(nl["tab1Check"]["batchActive"])
                self.assertTrue(nl["tab1Check"]["editingHidden"])
                self.assertTrue(nl["tab1Check"]["vibiHidden"])
                self.assertTrue(nl["tab1Check"]["batchOpen"])
                self.assertFalse(nl["tab3Check"]["quotaActive"])
                self.assertTrue(nl["tab3Check"]["waveActive"])
                self.assertTrue(nl["tab3Check"]["quotaHidden"])
                self.assertTrue(nl["tab3Check"]["timelineVisible"])
                self.assertGreaterEqual(nl["tab3Check"]["cueCount"], 1)

                self.assertTrue(report["outside_click"]["env_panel"]["active"])
                self.assertTrue(report["outside_click"]["env_panel"]["envVisible"])
                self.assertTrue(report["outside_click"]["popover_add"]["active"])
                self.assertTrue(report["outside_click"]["popover_add"]["popoverVisible"])

                msync = report["modal_sync"]
                self.assertFalse(msync["settings_after_close_fn"]["targetActive"])
                self.assertFalse(msync["settings_after_close_fn"]["overlayOpen"])
                self.assertEqual(msync["settings_after_close_fn"]["count"], 0)
                self.assertFalse(msync["settings_after_esc"]["targetActive"])
                self.assertFalse(msync["settings_after_esc"]["overlayOpen"])
                self.assertFalse(msync["source_lib_after_close"])
                self.assertFalse(msync["workflow_dlg_after_close"])
                self.assertFalse(msync["sku_dlg_after_close"])
                self.assertFalse(msync["import_zoom_after_close"]["targetActive"])
                self.assertFalse(msync["import_zoom_after_close"]["open"])

                self.assertGreater(report["active_preview_marker_count"], 0)
                self.assertEqual(
                    report["hover_write_requests"],
                    [],
                    f"Hover triggered non-GET /api/* request: {report['hover_write_requests']!r}",
                )
                self.assertEqual(
                    report["api_write_requests"],
                    [],
                    f"Real non-GET /api/* request leaked during preview mode: {report['api_write_requests']!r}",
                )
                self.assertTrue(report["mutation_guard"]["previewDraftPresent"])
                blocked_fetch = report["mutation_guard"]["blockedFetch"]
                self.assertTrue(
                    blocked_fetch and blocked_fetch.get("preview_blocked") is True,
                    f"Expected fetch wrapper to return preview_blocked=true: {blocked_fetch!r}",
                )
                blocked_xhr = report["mutation_guard"]["blockedXhr"]
                self.assertTrue(
                    blocked_xhr
                    and (
                        blocked_xhr.get("aborted") is True
                        or blocked_xhr.get("error") is True
                        or (blocked_xhr.get("json") or {}).get("preview_blocked") is True
                    ),
                    f"Expected XHR guard to block POST cleanly: {blocked_xhr!r}",
                )

                rst = report["reset_audit"]
                self.assertEqual(rst["state"]["activeCount"], 0)
                self.assertFalse(rst["state"]["previewMode"])
                self.assertEqual(rst["bodyActive"], "false")
                self.assertEqual(rst["bodyCount"], "0")
                self.assertTrue(rst["bannerHidden"])
                self.assertEqual(rst["previewAttrCount"], 0, rst)
                self.assertEqual(rst["openDialogs"], 0)
                self.assertFalse(rst["settingsOpen"])
                self.assertFalse(rst["importZoomOpen"])
                self.assertEqual(rst["previewDraftOptionCount"], 0)
                self.assertNotEqual(rst["previewDraftActiveKey"], "__preview_draft__")
                self.assertFalse(rst["previewDraftInStore"])
                self.assertEqual(rst["elsttCueCount"], 0)
                self.assertEqual(rst["elsttSrtVal"], "")
                self.assertTrue(rst["elsttQuotaHidden"])
                self.assertEqual(rst["elsttTrackCount"], 0)
                self.assertEqual(rst["swCardCount"], 0)
                self.assertTrue(rst["fiWorkspaceHidden"])
                self.assertTrue(rst["wfTaskPanelHidden"])
                self.assertTrue(rst["vibiWrapHidden"])
                self.assertTrue(rst["scriptCardsMatch"])
                self.assertTrue(rst["draftRowsMatch"])
                self.assertTrue(rst["tlTracksMatch"])
                self.assertEqual(rst["trackedHidden"], [], rst)

                st_iso = report["storage_isolation"]
                self.assertEqual(st_iso["persisted"], "live_v1")
                self.assertIsNone(st_iso["previewOnly"])

                at = report["atelier_audit"]
                self.assertEqual(at["theme"], "atelier")
                self.assertTrue(at["toggleVisible"])
                self.assertTrue(at["bannerVisible"])
                self.assertTrue(at["batchActive"])
                self.assertEqual(at["theme_after_reset"], "atelier")


if __name__ == "__main__":
    unittest.main()
