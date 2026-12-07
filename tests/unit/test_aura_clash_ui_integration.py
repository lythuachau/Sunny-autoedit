"""E2E & HTTP tests for Aura Clash UI integration, 4-element switcher, 12 Web Components & Atelier backup."""

from __future__ import annotations

import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from tests.e2e.helpers import SunnyE2EServerHarness, UIAuditHelper
from tests.unit._helpers import make_synthetic_mp4, write_pcm_wav


class TestAuraClashUiIntegration(unittest.TestCase):
    def test_aura_clash_vendor_and_static_routes_and_security(self) -> None:
        with SunnyE2EServerHarness(client_timeout=30.0) as harness:
            client = harness.client

            for path, expected_ctype in [
                ("/ui/aura_clash_theme.css", "text/css"),
                ("/ui/aura_clash_bridge.js", "application/javascript"),
                ("/ui/vendor/aura-clash-ui/src/bundle.js", "application/javascript"),
                ("/ui/vendor/aura-clash-ui/src/all.js", "application/javascript"),
                ("/ui/vendor/aura-clash-ui/src/styles.css.js", "application/javascript"),
                ("/ui/vendor/aura-clash-ui/sounds/parry-clang.wav", "audio/wav"),
            ]:
                st, hdrs, body = client.request("GET", path, as_raw=True)
                self.assertEqual(st, 200, f"GET {path} failed with status={st}")
                self.assertIn(expected_ctype, hdrs.get("Content-Type", ""))
                self.assertGreater(len(body), 64)
                etag = hdrs.get("ETag") or hdrs.get("etag")
                self.assertTrue(etag, f"Missing ETag on {path}")
                st_304, _, body_304 = client.request(
                    "GET", path, headers={"If-None-Match": etag}, as_raw=True
                )
                self.assertEqual(st_304, 304, f"Expected 304 Not Modified on {path}")
                self.assertEqual(body_304, b"")

            # Reject path traversal outside vendor root and disallowed extensions
            st_trav, _, _ = client.request(
                "GET",
                "/ui/vendor/aura-clash-ui/../../editor_3d_studio.html",
                as_raw=True,
            )
            self.assertIn(st_trav, (403, 404))

            st_ext, _, _ = client.request(
                "GET",
                "/ui/vendor/aura-clash-ui/LICENSE",
                as_raw=True,
            )
            self.assertEqual(st_ext, 403)

    def test_playwright_aura_clash_all_12_controls_theme_switch_and_backup(self) -> None:
        pw_python = UIAuditHelper.find_playwright_python()
        if not pw_python:
            self.skipTest("Playwright Python unavailable")

        with SunnyE2EServerHarness(client_timeout=30.0) as harness:
            harness.ensure_project_catalog()
            client = harness.client

            with tempfile.TemporaryDirectory(prefix="aura_clash_pw_") as tmp_str:
                tmp_dir = Path(tmp_str)
                voice_wav = write_pcm_wav(tmp_dir / "voice_aura.wav", duration_sec=3.0)
                _, _, up = client.upload_file(voice_wav)
                st_sub, _, sub = client.post_json(
                    "/api/content/submit-single",
                    {
                        "project_root": str(harness.project_root),
                        "title": "Bài Test Aura Clash UI",
                        "script": "Kiểm tra đầy đủ 12 hiệu ứng Aura Clash.",
                        "audio_path": up["staged_path"],
                    },
                )
                self.assertEqual(st_sub, 200, sub)
                cid = sub["result"]["content_id"]

                script = r'''
import json, sys
from playwright.sync_api import sync_playwright

base_url, cid = sys.argv[1], sys.argv[2]
out = {"errors": [], "elements": []}

TAGS = [
    "aura-button",
    "aura-slider",
    "aura-meter",
    "aura-checkbox",
    "aura-toggle",
    "aura-tabs",
    "aura-input",
    "aura-radio",
    "aura-hold",
    "aura-toast",
    "aura-dropzone",
    "aura-copy",
]

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={"width": 1440, "height": 900})
    vendor_js_reqs = []
    page.on("pageerror", lambda e: out["errors"].append(f"pageerror: {e}"))
    page.on("console", lambda m: out["errors"].append(f"console: {m.text}") if m.type == "error" else None)
    page.on("response", lambda r: out["errors"].append(f"http {r.status}: {r.url}") if r.status >= 400 else None)
    page.on(
        "request",
        lambda req: vendor_js_reqs.append(req.url)
        if "/ui/vendor/aura-clash-ui/src/" in req.url and ".js" in req.url
        else None,
    )
    page.add_init_script("""(() => {
        window.__foucProbe = { sawBootPending: false, shellOpacityWhilePending: null };
        const check = () => {
            if (document.documentElement?.dataset?.acBoot === 'pending') {
                window.__foucProbe.sawBootPending = true;
                const sh = document.querySelector('.atelier-shell');
                if (sh && window.__foucProbe.shellOpacityWhilePending === null) {
                    window.__foucProbe.shellOpacityWhilePending = getComputedStyle(sh).opacity;
                }
            }
        };
        new MutationObserver(check).observe(document, { childList: true, subtree: true, attributes: true });
    })();""")

    page.goto(base_url + "/editor", wait_until="load", timeout=30000)
    page.wait_for_selector("#auraClashControlBar", timeout=15000)
    page.wait_for_function("(tags) => tags.every(t => !!customElements.get(t))", arg=TAGS, timeout=15000)
    out["zero_fouc_audit"] = page.evaluate("""() => ({
        probe: window.__foucProbe || {},
        acReady: document.documentElement.dataset.acReady || '',
        acBootAfter: document.documentElement.dataset.acBoot || '',
        shellOpacityAfter: getComputedStyle(document.querySelector('.atelier-shell')).opacity,
        bodyStylesheetsCount: document.body.querySelectorAll('link[rel="stylesheet"]').length,
    })""")
    out["vendor_js_req_count"] = len(vendor_js_reqs)
    out["vendor_js_reqs"] = vendor_js_reqs

    # Select seeded article so Step 2 (dropzone + confirm button) renders too
    page.wait_for_selector(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]', timeout=15000)
    page.click(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]')
    page.wait_for_selector("#acBrollDropzone", timeout=15000)

    out["default_theme"] = page.get_attribute("body", "data-theme")
    out["default_element"] = page.get_attribute("html", "data-aura-element")
    out["registered_tags"] = page.evaluate("(tags) => tags.filter(t => !!customElements.get(t))", TAGS)
    out["mounted_tags"] = page.evaluate("(tags) => tags.filter(t => document.querySelectorAll(t).length > 0)", TAGS)
    out["step3_check_slot_count"] = page.locator("#acStep3CheckSlot").count()
    out["has_aura_api"] = page.evaluate("() => !!window.SunnyAuraClash && !!window.AuraClash")

    # Audit 0: Full-width Tab 1 flow (no left dead void, compact article card, balanced Step 1 2-col body)
    out["layout_audit"] = page.evaluate("""() => {
        const lay = document.querySelector('.unified-mode-layout');
        const sb = document.querySelector('.unified-mode-sidebar');
        const main = document.querySelector('.unified-mode-main');
        const card = document.querySelector('#m2ScriptListBox .unified-profile-item');
        const audioCol = document.querySelector('.step1-audio-col');
        const scriptCol = document.querySelector('.step1-script-col');
        if (!lay || !sb || !main) return { error: 'missing_layout' };
        const layR = lay.getBoundingClientRect();
        const sbR = sb.getBoundingClientRect();
        const mainR = main.getBoundingClientRect();
        const cardR = card ? card.getBoundingClientRect() : null;
        const aR = audioCol ? audioCol.getBoundingClientRect() : null;
        const sR = scriptCol ? scriptCol.getBoundingClientRect() : null;
        return {
            layoutWidth: Math.round(layR.width),
            sidebarWidth: Math.round(sbR.width),
            sidebarBottom: Math.round(sbR.bottom),
            mainTop: Math.round(mainR.top),
            cardHeight: cardR ? Math.round(cardR.height) : 0,
            audioTop: aR ? Math.round(aR.top) : 0,
            scriptTop: sR ? Math.round(sR.top) : 0,
            overflowX: document.documentElement.scrollWidth - window.innerWidth,
        };
    }""")

    # Cycle through all 4 elemental palettes
    for el in ["thunder", "solar", "sunny", "arcane"]:
        page.click(f'#auraClashControlBar [data-el="{el}"]')
        out["elements"].append(page.get_attribute("html", "data-aura-element"))

    # Verify VFX: Full always ON and #acBtnVfx / #acBtnMotion removed; toggle Sound OFF -> ON
    out["vfx_btn_count"] = page.locator("#acBtnVfx").count()
    out["motion_btn_count"] = page.locator("#acBtnMotion").count()
    out["vfx_locked_full"] = page.evaluate("() => window.SunnyAuraClash.getState().vfxMode === 'full' && window.AuraClash.fieldOn === true")
    page.click("#acBtnSound")
    out["sound_after_off"] = page.evaluate("() => window.SunnyAuraClash.getState().soundOn")
    page.click("#acBtnSound")

    # Audit 1: Zero ghost WebGL2 GlassFieldGL pills on hidden/collapsed/closed controls
    page.wait_for_timeout(300)
    ghost_audit = page.evaluate("""() => {
        const g = window.AuraClash?.glass;
        if (!g) return { error: 'no_glass' };
        g.rectsDirty = true;
        g._syncPills();
        const trackedHidden = [];
        for (const n of (g.pillNodes || [])) {
            if (!g._isPillVisible(n)) continue;
            const cs = getComputedStyle(n);
            const host = n.getRootNode?.()?.host;
            const det = host?.closest('details');
            if (parseFloat(cs.opacity) < 0.08 || (det && !det.open) || (host && host.id === 'acGlobalToast' && !n.classList.contains('up'))) {
                trackedHidden.push({ id: host?.id || '', cls: String(n.className), opacity: cs.opacity });
            }
        }
        return {
            pillCount: g.pillCount,
            trackedHidden,
            toastIncluded: !!(g.pillNodes || []).find(n => n.getRootNode?.()?.host?.id === 'acGlobalToast' && g._isPillVisible(n)),
            copyIncludedWhileCollapsed: !!(g.pillNodes || []).find(n => n.getRootNode?.()?.host?.id === 'acCopyProjectPath' && g._isPillVisible(n)),
        };
    }""")
    out["ghost_audit"] = ghost_audit

    # Audit 2: Header workstation title stays on 1 line
    out["ws_title_height"] = page.evaluate("""() => {
        const el = document.querySelector('#atelierEnvironmentToggle .atelier-environment-title');
        if (!el || !el.firstChild) return 999;
        const range = document.createRange();
        range.selectNodeContents(el.firstChild);
        return Math.round(range.getBoundingClientRect().height);
    }""")

    # Trigger showToast -> must update both legacy #toastBox and <aura-toast>
    page.evaluate("() => window.showToast('Thử Cut-in Aura Toast!')")
    page.wait_for_function("() => document.getElementById('acGlobalToast')?.open === true", timeout=5000)
    out["toast_text"] = page.text_content("#toastBox") or ""
    out["aura_toast_open"] = page.evaluate("() => !!document.getElementById('acGlobalToast')?.open")

    # Audit 3: Settings subtabs contrast, zero sky-blue shadows, and X/Y/Opacity 3-col alignment
    page.locator('button:has-text("Cài đặt & Mở rộng"):visible').first.click()
    page.wait_for_selector("#settingsModalOverlay", timeout=10000)
    page.wait_for_timeout(250)

    def check_settings_tab(tab_label):
        page.locator(f'#settingsModalOverlay button:has-text("{tab_label}"):visible').first.click()
        page.wait_for_timeout(250)
        return page.evaluate("""() => {
            const modal = document.querySelector('#settingsModalOverlay');
            const lightSel = [];
            const blueShadows = [];
            for (const el of modal.querySelectorAll('.cat-item-3d, .cat-item-3d.selected, .cube-logo')) {
                const cs = getComputedStyle(el);
                if (cs.display === 'none' || cs.visibility === 'hidden') continue;
                const sh = cs.boxShadow || '';
                if (sh.includes('147, 197, 253')) {
                    blueShadows.push({ cls: String(el.className), sh });
                }
                if (el.classList.contains('selected')) {
                    const m = cs.backgroundColor.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)/);
                    if (m) {
                        const lum = 0.299 * +m[1] + 0.587 * +m[2] + 0.114 * +m[3];
                        if (lum > 140) lightSel.push({ bg: cs.backgroundColor, lum });
                    }
                }
            }
            return { lightSel, blueShadows };
        }""")

    out["stg_transitions_audit"] = check_settings_tab("Chuyển cảnh")
    out["stg_color_audit"] = check_settings_tab("Bộ lọc màu & Da")
    page.locator('#settingsModalOverlay button:has-text("Phụ đề & Chữ"):visible').first.click()
    page.wait_for_timeout(250)
    out["caption_pos_top_diff"] = page.evaluate("""() => {
        const x = document.querySelector('#stgPane_presentation input[data-preview-position="x_percent"]');
        const row = x?.closest('div');
        if (!row) return 999;
        const tops = Array.from(row.querySelectorAll('input')).map(i => Math.round(i.getBoundingClientRect().top));
        return tops.length === 3 ? (Math.max(...tops) - Math.min(...tops)) : 999;
    }""")
    page.locator('#settingsModalOverlay button:has-text("Đóng"):visible').first.click()
    page.wait_for_timeout(200)

    # Audit 4: LV.0 removed from Step 3 action deck; real progress <aura-meter mode="progress"> smoothly charges in Step 2 + Workflow
    out["step3_idle_meter_count"] = page.locator("#acStep3ActionDeck aura-meter").count()
    page.evaluate("""() => {
        window.dispatchEvent(new CustomEvent('sunny:sw-progress', {
            detail: { progress: 65, text: 'Đang tải video lên NAS…', kind: '' }
        }));
        document.getElementById('acStep2ProgressSlot')?.scrollIntoView({ block: 'center' });
    }""")
    page.wait_for_function("""() => {
        const sr = document.getElementById('acStep2ProgressMeter')?.shadowRoot;
        const fill = sr?.querySelector('.fill');
        return !!fill && parseFloat(fill.style.width || '0') >= 60;
    }""", timeout=10000)
    out["sw_progress_audit"] = page.evaluate("""() => {
        const slot = document.getElementById('acStep2ProgressSlot');
        const meter = document.getElementById('acStep2ProgressMeter');
        const sr = meter?.shadowRoot;
        const fill = sr?.querySelector('.fill');
        const pill = sr?.querySelector('.pill');
        const lv = sr?.querySelector('.lv');
        const res = {
            slotHidden: !!slot?.hidden,
            fillWidthPct: parseFloat(fill?.style?.width || '0'),
            pillWidth: Math.round(pill?.getBoundingClientRect().width || 0),
            lvText: lv?.textContent || '',
        };
        window.dispatchEvent(new CustomEvent('sunny:sw-progress', { detail: { progress: 0, text: '', kind: '' } }));
        return res;
    }""")

    page.evaluate("""() => {
        const panel = document.getElementById('workflowTaskPanel');
        if (!panel) return;
        panel.hidden = false;
        panel.innerHTML = '<div class="wf-task-head"></div><div class="wf-progress-wrap"><progress class="workflow-progress" max="100" value="100" data-stage-label="Đã tạo draft" data-task-status="success"></progress></div><div class="wf-task-body"></div>';
        window.dispatchEvent(new CustomEvent('sunny:workflow-progress', {
            detail: { active: true, pct: 100, stageLabel: 'Đã tạo draft', status: 'success' }
        }));
        panel.scrollIntoView({ block: 'center' });
    }""")
    page.wait_for_function("""() => {
        const sr = document.getElementById('acWorkflowProgressMeter')?.shadowRoot;
        const meter = sr?.querySelector('.meter');
        const fill = sr?.querySelector('.fill');
        return !!meter && meter.classList.contains('l3') && !!fill && parseFloat(fill.style.width || '0') >= 99.5;
    }""", timeout=10000)
    out["wf_progress_audit"] = page.evaluate("""() => {
        const panel = document.getElementById('workflowTaskPanel');
        const meter = document.getElementById('acWorkflowProgressMeter');
        const sr = meter?.shadowRoot;
        const lv = sr?.querySelector('.lv');
        const pill = sr?.querySelector('.pill');
        const stages = Array.from(sr?.querySelectorAll('.num') || []).map(n => n.textContent);
        const sfxText = Array.from(sr?.querySelectorAll('.meter .sfx-pop') || []).map(n => n.textContent).join(' ');
        const res = {
            mounted: !!meter,
            isLv3: !!sr?.querySelector('.meter')?.classList?.contains('l3'),
            lvText: lv?.textContent || '',
            pillWidth: Math.round(pill?.getBoundingClientRect().width || 0),
            stages,
            hasLiveStamp: sfxText.includes('限界突破') || (sr?.querySelectorAll('.meter .sfx-pop')?.length || 0) > 0,
        };
        if (panel) {
            panel.hidden = true;
            panel.innerHTML = '';
        }
        return res;
    }""")

    # Switch tab via <aura-tabs> API/shadow tab to Timeline mode & ensure idle zoom slider has 0 .sfx-pop explosion
    page.evaluate("() => document.getElementById('acMainTabs').select(1)")
    page.wait_for_function("() => document.getElementById('modePane_timeline') && !document.getElementById('modePane_timeline').hidden", timeout=10000)
    page.wait_for_timeout(200)
    out["timeline_opened"] = True
    out["zoom_idle_sfx_count"] = page.evaluate("() => document.getElementById('acZoomSlider')?.shadowRoot?.querySelectorAll('.sfx-pop')?.length || 0")

    # Test 1-click backup switch to Atelier (old) and restore back to Aura Clash
    page.click("#acBtnBackupTheme")
    out["backup_theme"] = page.get_attribute("body", "data-theme")
    out["restore_visible"] = page.locator("#acBtnRestoreAura").is_visible()
    page.evaluate("() => document.getElementById('acMainTabs').select(0)")
    page.wait_for_timeout(150)
    out["atelier_layout_audit"] = page.evaluate("""() => {
        const lay = document.querySelector('.unified-mode-layout');
        const sb = document.querySelector('.unified-mode-sidebar');
        return {
            layoutWidth: Math.round(lay?.getBoundingClientRect().width || 0),
            sidebarWidth: Math.round(sb?.getBoundingClientRect().width || 0),
        };
    }""")
    page.click("#acBtnRestoreAura")
    out["restored_theme"] = page.get_attribute("body", "data-theme")

    # Audit 5: Tab 3 Loading-Only <aura-dropzone> (01 Pentagon Glyphs -> 02 Alchemy Forge, zero file picker, zero 03 Verified)
    page.evaluate("() => document.getElementById('acMainTabs').select(2)")
    page.wait_for_function("() => document.getElementById('modePane_srt') && !document.getElementById('modePane_srt').hidden", timeout=10000)
    page.wait_for_timeout(150)

    capcut_scan_idle = page.evaluate("""() => {
        const slot = document.getElementById('acCapCutScanSlot');
        const dz = document.getElementById('acCapCutScanDropzone');
        const sr = dz?.shadowRoot;
        return {
            exists: !!slot && !!dz,
            hidden: !!slot?.hidden,
            height: slot ? Math.round(slot.getBoundingClientRect().height) : -1,
            disabled: !!dz?.hasAttribute('disabled'),
            pointerEvents: dz ? getComputedStyle(dz).pointerEvents : '',
            fileInputCount: sr ? sr.querySelectorAll('input[type="file"]').length : -1,
            phase: window.SunnyAuraClash?.getCapCutScanState?.().phase || '',
        };
    }""")

    page.evaluate("""() => {
        window.dispatchEvent(new CustomEvent('sunny:elstt-draft-scan', {
            detail: { phase: 'start', folder: 'synthetic://capcut-pc' }
        }));
    }""")
    page.wait_for_function("() => window.SunnyAuraClash?.getCapCutScanState?.().phase === 'pentagon-glyphs'", timeout=5000)
    page.wait_for_timeout(200)
    capcut_scan_p1 = page.evaluate("""() => {
        const slot = document.getElementById('acCapCutScanSlot');
        const dz = document.getElementById('acCapCutScanDropzone');
        const sr = dz?.shadowRoot;
        const zone = sr?.querySelector('.drop-zone');
        const lbl = sr?.querySelector('.dz-lbl');
        return {
            hidden: !!slot?.hidden,
            scanPhase: slot?.dataset?.scanPhase || '',
            zoneHover: !!zone?.classList?.contains('hover'),
            lblOpacity: lbl ? getComputedStyle(lbl).opacity : '0',
            coreKicker: sr?.querySelector('#acScanCoreKicker')?.textContent?.trim() || '',
            coreTitle: sr?.querySelector('#acScanCoreTitle')?.textContent?.trim() || '',
            fileDisplay: sr?.querySelector('.drop-file') ? getComputedStyle(sr.querySelector('.drop-file')).display : '',
            chipsDisplay: sr?.querySelector('.drop-chips') ? getComputedStyle(sr.querySelector('.drop-chips')).display : '',
            verifiedDisplay: sr?.querySelector('.drop-verified') ? getComputedStyle(sr.querySelector('.drop-verified')).display : '',
            step1Active: !!document.querySelector('#acCapCutScanSlot [data-scan-step="1"]')?.classList?.contains('is-active'),
            step2Active: !!document.querySelector('#acCapCutScanSlot [data-scan-step="2"]')?.classList?.contains('is-active'),
            overflow1440: document.documentElement.scrollWidth - window.innerWidth,
        };
    }""")

    page.evaluate("""() => {
        window.dispatchEvent(new CustomEvent('sunny:elstt-draft-scan', {
            detail: { phase: 'success', count: 5, folder: 'synthetic://capcut-pc' }
        }));
    }""")
    page.wait_for_function("() => window.SunnyAuraClash?.getCapCutScanState?.().phase === 'alchemy-forge'", timeout=5000)
    page.wait_for_function("() => document.getElementById('acCapCutScanDropzone')?.shadowRoot?.querySelector('.drop-zone')?.classList?.contains('hidden')", timeout=5000)
    page.set_viewport_size({"width": 480, "height": 900})
    page.wait_for_timeout(120)
    capcut_scan_p2 = page.evaluate("""() => {
        const slot = document.getElementById('acCapCutScanSlot');
        const dz = document.getElementById('acCapCutScanDropzone');
        const sr = dz?.shadowRoot;
        const verified = sr?.querySelector('.drop-verified');
        return {
            hidden: !!slot?.hidden,
            scanPhase: slot?.dataset?.scanPhase || '',
            lastCount: window.SunnyAuraClash?.getCapCutScanState?.().lastCount || 0,
            step1Active: !!document.querySelector('#acCapCutScanSlot [data-scan-step="1"]')?.classList?.contains('is-active'),
            step2Active: !!document.querySelector('#acCapCutScanSlot [data-scan-step="2"]')?.classList?.contains('is-active'),
            statusText: document.getElementById('acCapCutScanStatus')?.textContent?.trim() || '',
            verifiedShown: !!verified?.classList?.contains('show'),
            overflow480: document.documentElement.scrollWidth - window.innerWidth,
        };
    }""")

    page.wait_for_function("() => window.SunnyAuraClash?.getCapCutScanState?.().phase === 'idle'", timeout=5000)
    capcut_scan_done = page.evaluate("""() => {
        const slot = document.getElementById('acCapCutScanSlot');
        return {
            hidden: !!slot?.hidden,
            height: slot ? Math.round(slot.getBoundingClientRect().height) : -1,
            phase: window.SunnyAuraClash?.getCapCutScanState?.().phase || '',
        };
    }""")
    out["capcut_scan_audit"] = {
        "idle": capcut_scan_idle,
        "p1": capcut_scan_p1,
        "p2": capcut_scan_p2,
        "done": capcut_scan_done,
    }
    b.close()

print(json.dumps(out, ensure_ascii=False))
'''
                script_path = tmp_dir / "run_aura_clash_pw.py"
                script_path.write_text(script, encoding="utf-8")
                proc = subprocess.run(
                    [pw_python, str(script_path), harness.base_url, cid],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=90,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"Playwright failed: stdout={proc.stdout!r} stderr={proc.stderr!r}")
                report = json.loads(proc.stdout.strip().splitlines()[-1])
                self.assertEqual(report["errors"], [], f"Browser errors: {report['errors']!r}")
                self.assertEqual(report["default_theme"], "aura-clash")
                self.assertEqual(report["default_element"], "arcane")
                self.assertTrue(report["has_aura_api"])
                lay = report["layout_audit"]
                self.assertNotIn("error", lay, f"Layout missing: {lay!r}")
                self.assertGreaterEqual(lay["sidebarWidth"], lay["layoutWidth"] * 0.95, f"Sidebar not full width: {lay!r}")
                self.assertLessEqual(lay["sidebarBottom"], lay["mainTop"] + 4, f"Sidebar does not sit above main: {lay!r}")
                self.assertGreater(lay["cardHeight"], 0)
                self.assertLessEqual(lay["cardHeight"], 115, f"Article card bloated: {lay!r}")
                self.assertLessEqual(abs(lay["audioTop"] - lay["scriptTop"]), 4, f"Step 1 columns misaligned: {lay!r}")
                self.assertLessEqual(lay["overflowX"], 0, f"Horizontal overflow detected: {lay!r}")
                self.assertEqual(len(report["registered_tags"]), 12, f"Missing customElements: {report['registered_tags']!r}")
                self.assertGreaterEqual(len(report["mounted_tags"]), 11, f"Missing tags: {report['mounted_tags']!r}")
                self.assertEqual(report["step3_check_slot_count"], 0)
                self.assertEqual(report["elements"], ["thunder", "solar", "sunny", "arcane"])
                self.assertEqual(report["vfx_btn_count"], 0)
                self.assertEqual(report["motion_btn_count"], 0)
                self.assertTrue(report["vfx_locked_full"])
                self.assertFalse(report["sound_after_off"])
                self.assertIn("Thử Cut-in Aura Toast!", report["toast_text"])
                self.assertTrue(report["aura_toast_open"])
                ghost = report["ghost_audit"]
                self.assertEqual(ghost["trackedHidden"], [], f"Ghost GlassFieldGL pills detected: {ghost!r}")
                self.assertFalse(ghost["toastIncluded"], f"Closed toast rendered in GlassFieldGL: {ghost!r}")
                self.assertFalse(ghost["copyIncludedWhileCollapsed"], f"Collapsed copy-bar rendered in GlassFieldGL: {ghost!r}")
                self.assertLessEqual(report["ws_title_height"], 24, f"Workstation title wrapped: {report['ws_title_height']}")
                for tab_key in ("stg_transitions_audit", "stg_color_audit"):
                    tab_res = report[tab_key]
                    self.assertEqual(tab_res["lightSel"], [], f"White-on-white cards in {tab_key}: {tab_res!r}")
                    self.assertEqual(tab_res["blueShadows"], [], f"Sky-blue 3D shadow in {tab_key}: {tab_res!r}")
                self.assertLessEqual(report["caption_pos_top_diff"], 2, f"Caption X/Y/Opacity wrapped: {report['caption_pos_top_diff']}")
                self.assertEqual(report["step3_idle_meter_count"], 0)
                self.assertFalse(report["sw_progress_audit"]["slotHidden"])
                self.assertGreater(report["sw_progress_audit"]["fillWidthPct"], 50)
                self.assertGreater(report["sw_progress_audit"]["pillWidth"], 200)
                self.assertIn("65%", report["sw_progress_audit"]["lvText"])
                self.assertTrue(report["wf_progress_audit"]["mounted"])
                self.assertTrue(report["wf_progress_audit"]["isLv3"])
                self.assertGreater(report["wf_progress_audit"]["pillWidth"], 200)
                self.assertIn("Đã tạo draft", report["wf_progress_audit"]["lvText"])
                self.assertIn("100%", report["wf_progress_audit"]["lvText"])
                self.assertIn("1. Lập kế hoạch", report["wf_progress_audit"]["stages"])
                self.assertTrue(report["wf_progress_audit"]["hasLiveStamp"])
                self.assertTrue(report["timeline_opened"])
                self.assertEqual(report["zoom_idle_sfx_count"], 0)
                self.assertEqual(report["backup_theme"], "atelier")
                self.assertTrue(report["restore_visible"])
                alay = report["atelier_layout_audit"]
                self.assertLess(alay["sidebarWidth"], alay["layoutWidth"] * 0.5, f"Atelier 2-column layout broken: {alay!r}")
                self.assertEqual(report["restored_theme"], "aura-clash")
                csa = report["capcut_scan_audit"]
                self.assertTrue(csa["idle"]["exists"], csa)
                self.assertTrue(csa["idle"]["hidden"], csa)
                self.assertEqual(csa["idle"]["height"], 0, csa)
                self.assertTrue(csa["idle"]["disabled"], csa)
                self.assertEqual(csa["idle"]["pointerEvents"], "none", csa)
                self.assertEqual(csa["idle"]["fileInputCount"], 0, csa)
                self.assertEqual(csa["idle"]["phase"], "idle", csa)

                self.assertFalse(csa["p1"]["hidden"], csa)
                self.assertEqual(csa["p1"]["scanPhase"], "pentagon-glyphs", csa)
                self.assertTrue(csa["p1"]["zoneHover"], csa)
                self.assertEqual(csa["p1"]["lblOpacity"], "1", csa)
                self.assertEqual(csa["p1"]["coreKicker"], "01 · PENTAGON GLYPHS", csa)
                self.assertIn("CAPCUT PC", csa["p1"]["coreTitle"], csa)
                self.assertEqual(csa["p1"]["fileDisplay"], "none", csa)
                self.assertEqual(csa["p1"]["chipsDisplay"], "none", csa)
                self.assertEqual(csa["p1"]["verifiedDisplay"], "none", csa)
                self.assertTrue(csa["p1"]["step1Active"], csa)
                self.assertFalse(csa["p1"]["step2Active"], csa)
                self.assertLessEqual(csa["p1"]["overflow1440"], 0, csa)

                self.assertFalse(csa["p2"]["hidden"], csa)
                self.assertEqual(csa["p2"]["scanPhase"], "alchemy-forge", csa)
                self.assertEqual(csa["p2"]["lastCount"], 5, csa)
                self.assertFalse(csa["p2"]["step1Active"], csa)
                self.assertTrue(csa["p2"]["step2Active"], csa)
                self.assertIn("5 Draft", csa["p2"]["statusText"], csa)
                self.assertFalse(csa["p2"]["verifiedShown"], csa)
                self.assertLessEqual(csa["p2"]["overflow480"], 0, csa)

                self.assertTrue(csa["done"]["hidden"], csa)
                self.assertEqual(csa["done"]["height"], 0, csa)
                self.assertEqual(csa["done"]["phase"], "idle", csa)
                zf = report["zero_fouc_audit"]
                self.assertTrue(zf["probe"].get("sawBootPending"), f"Expected acBoot=pending gate before mount: {zf!r}")
                self.assertEqual(zf["probe"].get("shellOpacityWhilePending"), "0", f"Shell flashed visible before Aura mount: {zf!r}")
                self.assertEqual(zf["acReady"], "1", zf)
                self.assertEqual(zf["acBootAfter"], "", zf)
                self.assertEqual(zf["shellOpacityAfter"], "1", zf)
                self.assertEqual(zf["bodyStylesheetsCount"], 0, zf)
                self.assertEqual(report["vendor_js_req_count"], 1, f"Expected single bundle.js request, got: {report['vendor_js_reqs']!r}")

    def test_playwright_step2_simplified_local_classify_and_nas_picker(self) -> None:
        pw_python = UIAuditHelper.find_playwright_python()
        if not pw_python:
            self.skipTest("Playwright Python unavailable")

        with tempfile.TemporaryDirectory(prefix="step2_simple_pw_", ignore_cleanup_errors=True) as tmp_str:
            tmp_dir = Path(tmp_str)
            with SunnyE2EServerHarness(client_timeout=30.0) as harness:
                harness.ensure_project_catalog()
                client = harness.client

                voice_wav = write_pcm_wav(tmp_dir / "voice_simple.wav", duration_sec=4.0)
                nas_clip = tmp_dir / "simple_nas_clip.mp4"
                make_synthetic_mp4(nas_clip, width=540, height=960, duration_sec=3.6, color="0x7c3aed")

                st_sku, _, sku_res = client.post_json(
                    "/api/editor/quick-create-sku",
                    {"project_root": str(harness.project_root), "product_name": "Ngọc SimpleTest"},
                    headers={"Origin": harness.base_url},
                )
                self.assertEqual(st_sku, 200, sku_res)
                sku_id = sku_res["created_sku"]["sku_id"]

                # Seed article A with voice + committed NAS clip so library has >= 1 NAS item
                _, _, up = client.upload_file(voice_wav)
                st_sub1, _, sub1 = client.post_json(
                    "/api/content/submit-single",
                    {
                        "project_root": str(harness.project_root),
                        "title": "Bài Nguồn NAS",
                        "script": "Cung cấp clip cho thư viện NAS.",
                        "audio_path": up["staged_path"],
                    },
                )
                self.assertEqual(st_sub1, 200, sub1)
                cid_seed = sub1["result"]["content_id"]

                st_state, _, state_res = client.get_json(
                    "/api/state",
                    params={"project_root": str(harness.project_root), "auto_date": "0"},
                )
                self.assertEqual(st_state, 200)
                pkt_seed = next(p for p in state_res["contents"] if p["content_id"] == cid_seed)

                st_pick, _, pick_res = client.post_json(
                    "/api/editor/sources/pick-local",
                    {"project_root": str(harness.project_root), "mode": "files", "paths": [str(nas_clip)]},
                )
                self.assertEqual(st_pick, 200, pick_res)
                sha_nas = pick_res["items"][0]["sha256"]

                st_prep, _, prep = client.post_json(
                    "/api/editor/sources/prepare",
                    {
                        "project_root": str(harness.project_root),
                        "content_id": cid_seed,
                        "script_hash": pkt_seed["script_hash"],
                        "primary_sku_id": sku_id,
                        "expected_intent_revision": 0,
                        "expected_links_revision": 0,
                        "confirmed": True,
                        "items": [
                            {
                                "sha256": sha_nas,
                                "file_name": nas_clip.name,
                                "size_bytes": nas_clip.stat().st_size,
                                "expected_revision": 0,
                                "decision": "new",
                                "metadata": {
                                    "sku_id": sku_id,
                                    "variant_ids": [],
                                    "attributes": {},
                                    "actions": [],
                                    "segments": [],
                                    "note": "",
                                },
                                "confirm_update": False,
                            }
                        ],
                    },
                )
                self.assertEqual(st_prep, 200, prep)
                st_com, _, com = client.post_json(
                    "/api/editor/sources/commit",
                    {"project_root": str(harness.project_root), "import_id": prep["id"]},
                )
                self.assertEqual(st_com, 200, com)
                deadline = time.monotonic() + 20.0
                imp_state = com
                while imp_state["status"] == "committing" and time.monotonic() < deadline:
                    time.sleep(0.1)
                    _, _, imp_state = client.get_json(
                        "/api/editor/sources/import",
                        params={"project_root": str(harness.project_root), "import_id": prep["id"]},
                    )
                self.assertEqual(imp_state["status"], "committed", imp_state)

                # Seed article B (empty basket) to verify clean 2-function Step 2 + NAS drawer + GIF hover
                _, _, up2 = client.upload_file(voice_wav)
                st_sub2, _, sub2 = client.post_json(
                    "/api/content/submit-single",
                    {
                        "project_root": str(harness.project_root),
                        "title": "Bài Test Step 2 Tối Giản",
                        "script": "Kiểm tra Bước 2 chỉ gồm chọn máy/phân loại và chọn NAS.",
                        "audio_path": up2["staged_path"],
                    },
                )
                self.assertEqual(st_sub2, 200, sub2)
                cid_target = sub2["result"]["content_id"]

                script = r'''
import json, sys
from playwright.sync_api import sync_playwright

base_url, cid, sha_nas = sys.argv[1], sys.argv[2], sys.argv[3]
out = {"errors": []}

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: out["errors"].append(f"pageerror: {e}"))
    page.on("console", lambda m: out["errors"].append(f"console: {m.text}") if m.type == "error" else None)
    page.on("response", lambda r: out["errors"].append(f"http {r.status}: {r.url}") if r.status >= 400 else None)

    page.goto(base_url + "/editor", wait_until="load", timeout=30000)
    page.wait_for_selector(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]', timeout=15000)
    page.click(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]')
    page.wait_for_selector("#swToggleNasBtn", timeout=15000)

    # 1. Legacy & clutter elements are hidden or absent
    out["hidden_checks"] = page.evaluate("""() => {
        const isHidden = (el) => !el || el.hidden || getComputedStyle(el).display === 'none';
        return {
            scopeHidden: isHidden(document.getElementById('m2ProductScopeMount')),
            detailHidden: isHidden(document.getElementById('sourceProfileDetail')),
            selectionHiddenInitially: isHidden(document.querySelector('.sw-selection')),
            saveDraftCount: document.querySelectorAll('[data-sw="save-draft"]').length,
            sourceMoreCount: document.querySelectorAll('.sw-source-more').length,
        };
    }""")

    # 2. Only the unified dropzone + "Chọn video trên NAS" are visible; 2 redundant top buttons are removed
    out["buttons_visible"] = page.evaluate("""() => {
        const vis = (sel) => {
            const el = document.querySelector(sel);
            if (!el) return false;
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0 && getComputedStyle(el).display !== 'none';
        };
        const dz = document.getElementById('acBrollDropzone');
        const dzZone = dz?.shadowRoot?.querySelector('.drop-zone');
        const dzInput = dz?.shadowRoot?.querySelector('input[type="file"]');
        return {
            pickFilesCount: document.querySelectorAll('[data-sw="pick-local-files"]').length,
            pickFolderCount: document.querySelectorAll('[data-sw="pick-local-folder"]').length,
            toggleNas: vis('[data-sw="toggle-nas-drawer"]'),
            dropzoneVisible: vis('#acBrollDropzone') && !!dzZone,
            dropzoneHasMultiplePicker: !!dzInput && !!dzInput.multiple,
            overflow1440: document.documentElement.scrollWidth > window.innerWidth,
        };
    }""")

    # 3. Click "Chọn video trên NAS" opens inline #swNasDrawer and renders seeded clip
    page.click("#swToggleNasBtn")
    page.wait_for_selector(f'#swNasGrid .sw-mini-card[data-sha="{sha_nas}"]', timeout=15000)

    # 4. Hover card in #swNasGrid triggers lightweight animated GIF preview and clears on leave
    card = page.locator(f'#swNasGrid .sw-mini-card[data-sha="{sha_nas}"]')
    card.hover()
    page.wait_for_selector(f'#swNasGrid .sw-mini-card[data-sha="{sha_nas}"] img.sw-quick-gif', timeout=15000)
    page.wait_for_function(
        "(sha) => { const im = document.querySelector(`#swNasGrid .sw-mini-card[data-sha='${sha}'] img.sw-quick-gif`); return !!im && im.complete && im.naturalWidth > 0; }",
        arg=sha_nas,
        timeout=15000,
    )
    out["gif_src"] = card.locator("img.sw-quick-gif").get_attribute("src") or ""
    page.mouse.move(10, 10)
    page.wait_for_timeout(200)
    out["gif_after_leave"] = card.locator("img.sw-quick-gif").count()

    # 5. Click "+ Thêm" adds clip to #swGrid, unhides .sw-selection and #swBulkDrawer; selecting card opens #swBulkDrawer
    card.locator('[data-sw="nas-add"]').click()
    page.wait_for_selector(f'#swGrid .sw-card[data-sha="{sha_nas}"]', timeout=10000)
    page.click(f'#swGrid .sw-card[data-sha="{sha_nas}"] [data-sw="select-source"]')
    out["after_add"] = page.evaluate("""() => {
        const ubar = document.getElementById('swUnifiedBar');
        const sel = document.querySelector('.sw-selection');
        const bulk = document.getElementById('swBulkDrawer');
        const vfxCv = document.querySelector('#sourceWorkspaceRoot .sw-canvas .ac-step2-vfx-canvas');
        const vfxR = vfxCv ? vfxCv.getBoundingClientRect() : null;
        const selectedCard = document.querySelector('#swGrid .sw-card.selected');
        return {
            basketCount: document.querySelectorAll('#swGrid .sw-card').length,
            selectionVisible: !!sel && !sel.hidden && getComputedStyle(sel).display !== 'none',
            bulkVisible: !!bulk && !bulk.hidden && getComputedStyle(bulk).display !== 'none',
            bulkOpen: !!bulk && !!bulk.open,
            unifiedBarMerged: !!ubar && !!ubar.querySelector('.sw-selection') && !!ubar.querySelector('#swBulkDrawer') && document.querySelectorAll('.sw-classifier #swBulkDrawer').length === 0,
            singleRemoveBtnCount: document.querySelectorAll('#sourceWorkspaceRoot [data-sw="remove-selected"]').length,
            vfxCanvasCount: document.querySelectorAll('#sourceWorkspaceRoot .sw-canvas .ac-step2-vfx-canvas').length,
            vfxWidth: vfxR ? Math.round(vfxR.width) : 0,
            vfxHeight: vfxR ? Math.round(vfxR.height) : 0,
            cardSelected: !!selectedCard,
        };
    }""")
    page.click("#swToggleClassifyBtn")
    out["bulk_after_collapse"] = page.evaluate("() => !!document.getElementById('swBulkDrawer')?.open")
    page.click("#swToggleClassifyBtn")
    out["bulk_after_reopen"] = page.evaluate("() => !!document.getElementById('swBulkDrawer')?.open")

    # 6. Check 1280px laptop viewport overflow with drawer open and item in basket
    page.set_viewport_size({"width": 1280, "height": 720})
    page.wait_for_timeout(200)
    out["overflow_1280"] = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
    b.close()

print(json.dumps(out, ensure_ascii=False))
'''
                script_path = tmp_dir / "run_step2_simple_pw.py"
                script_path.write_text(script, encoding="utf-8")
                proc = subprocess.run(
                    [pw_python, str(script_path), harness.base_url, cid_target, sha_nas],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=90,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"Playwright failed: stdout={proc.stdout!r} stderr={proc.stderr!r}")
                report = json.loads(proc.stdout.strip().splitlines()[-1])
                self.assertEqual(report["errors"], [], f"Browser errors: {report['errors']!r}")
                self.assertTrue(report["hidden_checks"]["scopeHidden"])
                self.assertTrue(report["hidden_checks"]["detailHidden"])
                self.assertTrue(report["hidden_checks"]["selectionHiddenInitially"])
                self.assertEqual(report["hidden_checks"]["saveDraftCount"], 0)
                self.assertEqual(report["hidden_checks"]["sourceMoreCount"], 0)
                self.assertEqual(report["buttons_visible"]["pickFilesCount"], 0)
                self.assertEqual(report["buttons_visible"]["pickFolderCount"], 0)
                self.assertTrue(report["buttons_visible"]["toggleNas"])
                self.assertTrue(report["buttons_visible"]["dropzoneVisible"])
                self.assertTrue(report["buttons_visible"]["dropzoneHasMultiplePicker"])
                self.assertFalse(report["buttons_visible"]["overflow1440"])
                self.assertIn("/api/editor/sources/preview-gif", report["gif_src"])
                self.assertEqual(report["gif_after_leave"], 0)
                self.assertEqual(report["after_add"]["basketCount"], 1)
                self.assertTrue(report["after_add"]["selectionVisible"])
                self.assertTrue(report["after_add"]["bulkVisible"])
                self.assertTrue(report["after_add"]["bulkOpen"])
                self.assertTrue(report["after_add"]["unifiedBarMerged"])
                self.assertEqual(report["after_add"]["singleRemoveBtnCount"], 1)
                self.assertFalse(report["bulk_after_collapse"])
                self.assertTrue(report["bulk_after_reopen"])
                self.assertEqual(report["after_add"]["vfxCanvasCount"], 1)
                self.assertGreater(report["after_add"]["vfxWidth"], 200)
                self.assertGreater(report["after_add"]["vfxHeight"], 100)
                self.assertTrue(report["after_add"]["cardSelected"])
                self.assertFalse(report["overflow_1280"])


if __name__ == "__main__":
    unittest.main()

