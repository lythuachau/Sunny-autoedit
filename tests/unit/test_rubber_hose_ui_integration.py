"""HTTP, Playwright E2E, 2-way binding & responsive layout tests for Rubber Hose 1930s UI & 3-UI Switcher."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.e2e.helpers import SunnyE2EServerHarness, UIAuditHelper
from tests.unit._helpers import write_pcm_wav


class TestRubberHoseUiIntegration(unittest.TestCase):
    def test_rubber_hose_vendor_and_static_routes_and_security(self) -> None:
        with SunnyE2EServerHarness(client_timeout=30.0) as harness:
            client = harness.client

            for path, expected_ctype in [
                ("/ui/rubber_hose_theme.css", "text/css"),
                ("/ui/rubber_hose_bridge.js", "application/javascript"),
                ("/ui/vendor/rubber-hose-ui/bundle.js", "application/javascript"),
                ("/ui/vendor/rubber-hose-ui/paper.jpg", "image/jpeg"),
            ]:
                st, hdrs, body = client.request("GET", path, as_raw=True)
                self.assertEqual(st, 200, f"GET {path} failed with status={st}")
                self.assertIn(expected_ctype, hdrs.get("Content-Type", ""))
                self.assertGreater(len(body), 128)
                etag = hdrs.get("ETag") or hdrs.get("etag")
                self.assertTrue(etag, f"Missing ETag on {path}")
                st_304, _, body_304 = client.request(
                    "GET", path, headers={"If-None-Match": etag}, as_raw=True
                )
                self.assertEqual(st_304, 304, f"Expected 304 Not Modified on {path}")
                self.assertEqual(body_304, b"")

            st_trav, _, _ = client.request(
                "GET",
                "/ui/vendor/rubber-hose-ui/../../editor_3d_studio.html",
                as_raw=True,
            )
            self.assertIn(st_trav, (403, 404))

            st_ext, _, _ = client.request(
                "GET",
                "/ui/vendor/rubber-hose-ui/LICENSE",
                as_raw=True,
            )
            self.assertEqual(st_ext, 403)

    def test_playwright_rubber_hose_3ui_switcher_11_controls_and_responsive(self) -> None:
        pw_python = UIAuditHelper.find_playwright_python()
        if not pw_python:
            self.skipTest("Playwright Python unavailable")

        with SunnyE2EServerHarness(client_timeout=30.0) as harness:
            harness.ensure_project_catalog()
            client = harness.client

            with tempfile.TemporaryDirectory(prefix="rubber_hose_pw_") as tmp_str:
                tmp_dir = Path(tmp_str)
                voice_wav = write_pcm_wav(tmp_dir / "voice_hose.wav", duration_sec=3.0)
                _, _, up = client.upload_file(voice_wav)
                st_sub, _, sub = client.post_json(
                    "/api/content/submit-single",
                    {
                        "project_root": str(harness.project_root),
                        "title": "Bài Test Rubber Hose 1930s",
                        "script": "Kiểm tra đầy đủ 11 nhân vật hoạt hình Rubber Hose UI.",
                        "audio_path": up["staged_path"],
                    },
                )
                self.assertEqual(st_sub, 200, sub)
                cid = sub["result"]["content_id"]

                script = r'''
import json, sys
from playwright.sync_api import sync_playwright

base_url, cid = sys.argv[1], sys.argv[2]
out = {"errors": [], "overflows": []}

HOSE_TAGS = [
    "hose-button",
    "hose-toggle",
    "hose-slider",
    "hose-checkbox",
    "hose-radio",
    "hose-input",
    "hose-tabs",
    "hose-progress",
    "hose-rating",
    "hose-toast",
    "hose-tooltip",
]

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: out["errors"].append(f"pageerror: {e}"))
    page.on("console", lambda m: out["errors"].append(f"console: {m.text}") if m.type == "error" else None)
    page.on("response", lambda r: out["errors"].append(f"http {r.status}: {r.url}") if r.status >= 400 else None)

    page.goto(base_url + "/editor", wait_until="load", timeout=30000)
    page.wait_for_selector("#auraClashControlBar", timeout=15000)
    page.wait_for_selector("#rhBtnSelectTheme", timeout=15000)
    page.wait_for_function("(tags) => tags.every(t => !!customElements.get(t))", arg=HOSE_TAGS, timeout=15000)

    # 1. Fresh default must remain aura-clash with RubberHose clock paused at 0% idle CPU
    out["initial_state"] = page.evaluate("""(tags) => ({
        theme: document.body.getAttribute('data-theme'),
        hosePausedInAura: window.RubberHose?.paused === true,
        auraFieldOn: window.AuraClash?.fieldOn === true,
        registeredCount: tags.filter(t => !!customElements.get(t)).length,
        rhSlotsVisibleInAura: Array.from(document.querySelectorAll('.rh-slot')).some(el => getComputedStyle(el).display !== 'none'),
    })""", HOSE_TAGS)

    # Select seeded article so Step 2 mounts too
    page.wait_for_selector(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]', timeout=15000)
    page.click(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]')
    page.wait_for_timeout(150)

    # 2. Switch to Rubber Hose via 3-UI Switcher & verify persistence across reload
    page.click("#rhBtnSelectTheme")
    page.wait_for_function("() => document.body.getAttribute('data-theme') === 'rubber-hose'", timeout=10000)
    out["after_switch_hose"] = page.evaluate("""() => ({
        theme: document.body.getAttribute('data-theme'),
        savedTheme: localStorage.getItem('capcut_jewelry_3d_theme_editor'),
        hosePaused: window.RubberHose?.paused,
        auraFieldOn: window.AuraClash?.fieldOn,
        acSlotsVisibleInHose: Array.from(document.querySelectorAll('.ac-slot')).some(el => getComputedStyle(el).display !== 'none'),
    })""")

    page.reload(wait_until="load", timeout=30000)
    page.wait_for_function("() => document.documentElement.dataset.rhReady === '1'", timeout=15000)
    page.wait_for_selector(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]', timeout=15000)
    page.click(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]')
    page.wait_for_timeout(150)

    # Trigger Step 2 progress once so #rhStep2ProgressSlot mounts and verify all 11 tags exist in DOM
    page.evaluate("""() => {
        window.dispatchEvent(new CustomEvent('sunny:sw-progress', {
            detail: { progress: 70, text: 'Đang lưu B-roll lên NAS…', kind: '' }
        }));
    }""")
    page.wait_for_timeout(120)
    out["mounted_tags"] = page.evaluate("(tags) => tags.filter(t => document.querySelectorAll(t).length > 0)", HOSE_TAGS)
    out["step2_thermo"] = page.evaluate("""() => {
        const slot = document.getElementById('rhStep2ProgressSlot');
        const el = document.getElementById('rhStep2Progress');
        const res = { hidden: !!slot?.hidden, val: el?.value ?? 0 };
        window.dispatchEvent(new CustomEvent('sunny:sw-progress', { detail: { progress: 0, text: '', kind: '' } }));
        return res;
    }""")

    # 3. Verify Film 1930s toggle & Sound foley toggle
    page.click("#rhBtnFilm")
    film_off = page.evaluate("() => ({ attr: document.body.dataset.rhFilm, hidden: document.getElementById('rhFilmOverlayRoot')?.hidden })")
    page.click("#rhBtnFilm")
    film_on = page.evaluate("() => ({ attr: document.body.dataset.rhFilm, hidden: document.getElementById('rhFilmOverlayRoot')?.hidden })")
    out["film_toggle"] = {"off": film_off, "on": film_on}

    page.click("#rhBtnSound")
    cnt_before_muted = page.evaluate("() => window.SunnyRubberHose.getState().foleyPlayCount")
    page.evaluate("() => window.SunnyRubberHose.playFoley('bop')")
    cnt_after_muted = page.evaluate("() => window.SunnyRubberHose.getState().foleyPlayCount")
    page.click("#rhBtnSound")
    cnt_after_unmute = page.evaluate("() => window.SunnyRubberHose.getState().foleyPlayCount")
    out["sound_toggle"] = {
        "muted_unchanged": cnt_before_muted == cnt_after_muted,
        "unmuted_played": cnt_after_unmute > cnt_after_muted,
    }

    # 4. Tab 1 2-way bindings: <hose-input>, <hose-radio>, <hose-toggle>
    out["tab1_sync"] = page.evaluate("""() => {
        const inp = document.getElementById('rhTitleInput');
        const shadowInput = inp.shadowRoot.querySelector('input');
        shadowInput.value = 'Nhẫn Kim Cương 1930s';
        shadowInput.dispatchEvent(new Event('input', { bubbles: true }));

        const radio = document.getElementById('rhModeRadio');
        radio.shadowRoot.querySelectorAll('input[type="radio"]')[1].click();

        const togCardBtn = document.querySelector('#rhTogTrim')?.closest('.rh-char-card')?.querySelector('.rh-char-caption-btn');
        const beforeTrim = document.getElementById('m2SmartTrimChk').checked;
        togCardBtn.click();
        const afterTrim = document.getElementById('m2SmartTrimChk').checked;
        togCardBtn.click();

        return {
            nativeTitle: document.getElementById('srcTitleInput').value,
            talkingModeActive: document.getElementById('srcModeBtn_talking').classList.contains('is-active'),
            trimToggled: beforeTrim !== afterTrim,
        };
    }""")

    # 5. Switch to Tab 2 via <hose-tabs> & test Trombone <hose-slider> 2-way zoom sync + monitor z-index isolation
    page.evaluate("() => document.getElementById('rhMainTabs').shadowRoot.querySelectorAll('[role=\"tab\"]')[1].click()")
    page.wait_for_function("() => !document.getElementById('modePane_timeline').hidden", timeout=10000)
    page.wait_for_timeout(120)
    out["tab2_sync"] = page.evaluate("""() => {
        const sl = document.getElementById('rhZoomSlider');
        const range = sl.shadowRoot.querySelector('input[type="range"]');
        range.value = '54';
        range.dispatchEvent(new Event('input', { bubbles: true }));
        const filmZ = parseInt(getComputedStyle(document.querySelector('.rh-film-grain')).zIndex || '0', 10);
        const stageZ = parseInt(getComputedStyle(document.querySelector('.cc-wb-preview-stage')).zIndex || '0', 10);
        return {
            nativeZoomVal: document.getElementById('ccWbZoomSlider').value,
            stageAboveFilm: stageZ > filmZ,
            filmZ,
            stageZ,
        };
    }""")

    # 6. Switch to Tab 3 via <hose-tabs> & test <hose-radio>, <hose-checkbox>, <hose-toggle>, <hose-button>, <hose-progress>, <hose-toast>
    page.evaluate("() => document.getElementById('rhMainTabs').shadowRoot.querySelectorAll('[role=\"tab\"]')[2].click()")
    page.wait_for_function("() => !document.getElementById('modePane_srt').hidden", timeout=10000)
    page.wait_for_timeout(150)
    out["tab3_sync"] = page.evaluate("""() => {
        // Max lines radio: verify side-by-side 2-column horizontal cards filling full width + switch 1 <-> 2 lines
        const mlRadio = document.getElementById('rhMaxLinesRadio');
        const mlSlotRect = document.getElementById('rhMaxLinesRadioSlot').getBoundingClientRect();
        const mlRect = mlRadio.getBoundingClientRect();
        const mlLabels = mlRadio.shadowRoot.querySelectorAll('label');
        const mlL0 = mlLabels[0].getBoundingClientRect();
        const mlL1 = mlLabels[1].getBoundingClientRect();
        const maxLinesHoriz = {
            widthRatio: mlSlotRect.width > 0 ? mlRect.width / mlSlotRect.width : 0,
            sideBySide: mlL1.left > mlL0.right - 2 && Math.abs(mlL1.top - mlL0.top) <= 4,
            label0W: mlL0.width,
            label1W: mlL1.width,
        };
        mlRadio.shadowRoot.querySelectorAll('input[type="radio"]')[0].click();
        const activeAfter1 = document.getElementById('elsttMaxLinesBar').dataset.activeLines;
        mlRadio.shadowRoot.querySelectorAll('input[type="radio"]')[1].click();
        const activeAfter2 = document.getElementById('elsttMaxLinesBar').dataset.activeLines;

        // Checkbox character in Common Params
        const chkEl = document.getElementById('rhChkStripPunct');
        const beforePunct = document.getElementById('elsttPpStripPunct').checked;
        chkEl.shadowRoot.querySelector('input[type="checkbox"]').click();
        const afterPunct = document.getElementById('elsttPpStripPunct').checked;
        chkEl.shadowRoot.querySelector('input[type="checkbox"]').click();

        // Lightbulb toggle for Shadow
        const shTog = document.getElementById('rhTogShadow');
        shTog.shadowRoot.querySelector('[role="switch"]').click();
        const fsHiddenWhenOff = document.getElementById('elsttShadowFieldset').hidden;
        shTog.shadowRoot.querySelector('[role="switch"]').click();
        const fsHiddenWhenOn = document.getElementById('elsttShadowFieldset').hidden;

        // CapCut 9:16 stage z-index above film grain
        const filmZ = parseInt(getComputedStyle(document.querySelector('.rh-film-grain')).zIndex || '0', 10);
        const pvZ = parseInt(getComputedStyle(document.getElementById('elsttCapcutPreviewBox')).zIndex || '0', 10);

        // Verify ALL 13 Tab 3 <hose-input> fountain-pen fields exist & 2-way sync, and removed Draft + Keyterms controls are gone
        const tab3InputIds = [
            'rhProfileNameInput', 'rhApiKeyInput',
            'rhLangInput', 'rhSecondaryLangsInput',
            'rhNumSpeakersInput', 'rhStyleSizeInput', 'rhStyleBorderWidthInput',
            'rhShadowHexInput', 'rhShadowOpacityInput', 'rhShadowBlurInput',
            'rhShadowDistanceInput', 'rhShadowAngleInput', 'rhActiveCueInput',
        ];
        const missingInputs = tab3InputIds.filter((id) => !document.getElementById(id));
        const removedDraftUiGone = (
            !document.getElementById('elsttFolderPathInput') &&
            !document.getElementById('elsttSelectAllDraftsChk') &&
            !document.getElementById('rhFolderPathInput') &&
            !document.getElementById('elsttKeytermsInput') &&
            !document.getElementById('rhKeytermsInput') &&
            !document.getElementById('rhKeytermsChips') &&
            !!document.getElementById('elsttCapCutPcScanBtn')
        );

        // Test <hose-input> -> native 2-way sync (Secondary Langs + Style Size + Shadow Hex + Password type)
        const apiKeyInner = document.getElementById('rhApiKeyInput').shadowRoot.querySelector('input');
        const apiKeyType = apiKeyInner.type;

        const secLangInner = document.getElementById('rhSecondaryLangsInput').shadowRoot.querySelector('input');
        secLangInner.value = 'en, zh';
        secLangInner.dispatchEvent(new Event('input', { bubbles: true }));
        const nativeSecLangs = document.getElementById('elsttSecondaryLangs').value;

        // Test native programmatic .value -> <hose-input> descriptor sync
        document.getElementById('elsttProfileName').value = 'Profile Test 1930s';
        const syncedProfileHose = document.getElementById('rhProfileNameInput').value;

        document.getElementById('elsttShadowOpacityRange').value = '72';
        document.getElementById('elsttShadowOpacityRange').dispatchEvent(new Event('input', { bubbles: true }));
        const syncedShadowOpacityHose = document.getElementById('rhShadowOpacityInput').value;

        // Verify redesigned full-width #rhRunSrtPlaque fills #elsttRunCard with zero dead void + Bypass Cache sync
        const runCardRect = document.getElementById('elsttRunCard').getBoundingClientRect();
        const plaqueRect = document.getElementById('rhRunSrtPlaque').getBoundingClientRect();
        const runWidthRatio = runCardRect.width > 0 ? plaqueRect.width / runCardRect.width : 0;

        const beforeBypass = document.getElementById('elsttBypassCacheChk').checked;
        document.getElementById('rhBypassCacheBtn').click();
        const afterBypass = document.getElementById('elsttBypassCacheChk').checked;
        document.getElementById('rhBypassCacheBtn').click();

        // Verify <hose-progress> loaders (Vibi, Folder Intake, STT Job, Quota/DraftScan/AudioLoad async loaders)
        window.dispatchEvent(new CustomEvent('sunny:vibi-progress', {
            detail: { active: true, pct: 65, text: 'Đang tạo giọng Vibi · 65%' }
        }));
        const vibiThermoVisible = !document.getElementById('rhVibiProgressSlot')?.hidden;
        const vibiThermoVal = document.getElementById('rhVibiProgress')?.value ?? 0;
        window.dispatchEvent(new CustomEvent('sunny:vibi-progress', { detail: { active: false } }));

        const pb = document.getElementById('elsttProgressBox');
        const pf = document.getElementById('elsttProgressFill');
        pb.hidden = false;
        pf.style.width = '55%';
        window.dispatchEvent(new CustomEvent('sunny:elstt-progress', {
            detail: { active: true, pct: 55, text: 'Đang tách phụ đề Scribe v3' }
        }));
        const srtThermoVal = document.getElementById('rhSrtProgress')?.value ?? 0;
        const legacyTrackHidden = getComputedStyle(pb.querySelector('.track-3d')).display === 'none';
        pb.hidden = true;

        window.SunnyRubberHose.loaders.draftScan.start('Đang quét thử…');
        const draftLoaderVisible = !document.getElementById('rhDraftScanLoaderSlot')?.hidden;
        window.SunnyRubberHose.loaders.draftScan.hideImmediate();

        window.SunnyRubberHose.loaders.audioLoad.start('Đang tải sóng âm…');
        const audioLoaderVisible = !document.getElementById('rhAudioLoaderSlot')?.hidden;
        window.SunnyRubberHose.loaders.audioLoad.hideImmediate();

        // Global toaster
        window.showToast('✓ Đã lưu thử phụ đề Rubber Hose!');
        const bubbleTxt = document.getElementById('rhToastBubble')?.textContent || '';
        const bubbleHidden = !!document.getElementById('rhToastBubble')?.hidden;

        return {
            maxLinesHoriz,
            activeAfter1,
            activeAfter2,
            punctToggled: beforePunct !== afterPunct,
            fsHiddenWhenOff,
            fsHiddenWhenOn,
            capcutPreviewAboveFilm: pvZ > filmZ,
            missingInputs,
            removedDraftUiGone,
            apiKeyType,
            nativeSecLangs,
            syncedProfileHose,
            syncedShadowOpacityHose,
            runWidthRatio,
            bypassToggled: beforeBypass !== afterBypass,
            vibiThermoVisible,
            vibiThermoVal,
            srtThermoVal,
            legacyTrackHidden,
            draftLoaderVisible,
            audioLoaderVisible,
            bubbleTxt,
            bubbleHidden,
        };
    }""")

    # 7. Zero horizontal overflow audit across 1440x900, 1280x720, and 480x900 across all 3 Tabs + Settings modal
    for vp_w, vp_h in [(1440, 900), (1280, 720), (480, 900)]:
        page.set_viewport_size({"width": vp_w, "height": vp_h})
        page.wait_for_timeout(100)
        for mode in ("create", "timeline", "srt"):
            page.evaluate(f"() => window.SunnyModes.switchMode('{mode}')")
            page.wait_for_timeout(90)
            ov = page.evaluate("""() => ({
                docSw: document.documentElement.scrollWidth,
                bodySw: document.body.scrollWidth,
                vw: window.innerWidth,
            })""")
            if ov["docSw"] > ov["vw"] or ov["bodySw"] > ov["vw"]:
                out["overflows"].append({"vp": f"{vp_w}x{vp_h}", "mode": mode, **ov})

    # 8. Switch to Atelier and back to Aura Clash via 3-UI Switcher -> verify clean 0-rAF sleep
    page.set_viewport_size({"width": 1440, "height": 900})
    page.click("#acBtnBackupTheme")
    page.wait_for_function("() => document.body.getAttribute('data-theme') === 'atelier'", timeout=10000)
    atelier_state = page.evaluate("() => ({ theme: document.body.getAttribute('data-theme'), hosePaused: window.RubberHose.paused })")

    page.click("#acBtnRestoreAura")
    page.wait_for_function("() => document.body.getAttribute('data-theme') === 'aura-clash'", timeout=10000)
    aura_state = page.evaluate("() => ({ theme: document.body.getAttribute('data-theme'), hosePaused: window.RubberHose.paused, auraFieldOn: window.AuraClash.fieldOn })")
    out["roundtrip"] = {"atelier": atelier_state, "aura": aura_state}

    b.close()

print(json.dumps(out, ensure_ascii=False))
'''
                script_path = tmp_dir / "run_rubber_hose_pw.py"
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
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"Playwright failed: stdout={proc.stdout!r} stderr={proc.stderr!r}",
                )
                report = json.loads(proc.stdout.strip().splitlines()[-1])
                self.assertEqual(report["errors"], [], f"Browser errors: {report['errors']!r}")
                self.assertEqual(report["overflows"], [], f"Responsive overflows: {report['overflows']!r}")

                init = report["initial_state"]
                self.assertEqual(init["theme"], "aura-clash")
                self.assertTrue(init["hosePausedInAura"])
                self.assertTrue(init["auraFieldOn"])
                self.assertEqual(init["registeredCount"], 11)
                self.assertFalse(init["rhSlotsVisibleInAura"])

                sw = report["after_switch_hose"]
                self.assertEqual(sw["theme"], "rubber-hose")
                self.assertEqual(sw["savedTheme"], "rubber-hose")
                self.assertFalse(sw["hosePaused"])
                self.assertFalse(sw["auraFieldOn"])
                self.assertFalse(sw["acSlotsVisibleInHose"])

                self.assertEqual(len(report["mounted_tags"]), 11, f"Missing tags: {report['mounted_tags']!r}")
                self.assertFalse(report["step2_thermo"]["hidden"])
                self.assertAlmostEqual(report["step2_thermo"]["val"], 0.7, places=2)

                self.assertEqual(report["film_toggle"]["off"], {"attr": "off", "hidden": True})
                self.assertEqual(report["film_toggle"]["on"], {"attr": "on", "hidden": False})
                self.assertTrue(report["sound_toggle"]["muted_unchanged"])
                self.assertTrue(report["sound_toggle"]["unmuted_played"])

                self.assertEqual(report["tab1_sync"]["nativeTitle"], "Nhẫn Kim Cương 1930s")
                self.assertTrue(report["tab1_sync"]["talkingModeActive"])
                self.assertTrue(report["tab1_sync"]["trimToggled"])

                self.assertEqual(report["tab2_sync"]["nativeZoomVal"], "54")
                self.assertTrue(report["tab2_sync"]["stageAboveFilm"])

                t3 = report["tab3_sync"]
                self.assertGreater(t3["maxLinesHoriz"]["widthRatio"], 0.94, t3["maxLinesHoriz"])
                self.assertTrue(t3["maxLinesHoriz"]["sideBySide"], t3["maxLinesHoriz"])
                self.assertEqual(t3["activeAfter1"], "1")
                self.assertEqual(t3["activeAfter2"], "2")
                self.assertTrue(t3["punctToggled"])
                self.assertTrue(t3["fsHiddenWhenOff"])
                self.assertFalse(t3["fsHiddenWhenOn"])
                self.assertTrue(t3["capcutPreviewAboveFilm"])
                self.assertEqual(t3["missingInputs"], [])
                self.assertTrue(t3["removedDraftUiGone"])
                self.assertEqual(t3["apiKeyType"], "password")
                self.assertEqual(t3["nativeSecLangs"], "en, zh")
                self.assertEqual(t3["syncedProfileHose"], "Profile Test 1930s")
                self.assertEqual(t3["syncedShadowOpacityHose"], "72")
                self.assertGreater(t3["runWidthRatio"], 0.94)
                self.assertTrue(t3["bypassToggled"])
                self.assertTrue(t3["vibiThermoVisible"])
                self.assertAlmostEqual(t3["vibiThermoVal"], 0.65, places=2)
                self.assertAlmostEqual(t3["srtThermoVal"], 0.55, places=2)
                self.assertTrue(t3["legacyTrackHidden"])
                self.assertTrue(t3["draftLoaderVisible"])
                self.assertTrue(t3["audioLoaderVisible"])
                self.assertIn("Rubber Hose", t3["bubbleTxt"])
                self.assertFalse(t3["bubbleHidden"])

                self.assertEqual(report["roundtrip"]["atelier"], {"theme": "atelier", "hosePaused": True})
                self.assertEqual(
                    report["roundtrip"]["aura"],
                    {"theme": "aura-clash", "hosePaused": True, "auraFieldOn": True},
                )


if __name__ == "__main__":
    unittest.main()

