"""E2E HTTP + Playwright tests for Folder Intake, Context Cards & 15s Storyboard."""

from __future__ import annotations

import json
import subprocess
import tempfile
import time
import unittest
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from tests.e2e.helpers import SunnyE2EServerHarness, UIAuditHelper

_HARNESS: SunnyE2EServerHarness | None = None


def setUpModule() -> None:
    global _HARNESS
    harness = SunnyE2EServerHarness(client_timeout=30.0)
    harness.start()
    harness.ensure_project_catalog()
    _HARNESS = harness


def tearDownModule() -> None:
    global _HARNESS
    if _HARNESS is not None:
        _HARNESS.stop()
        _HARNESS = None


def _make_wav(path: Path, seconds: float = 3.0) -> None:
    rate = 44100
    n = int(rate * seconds)
    t = np.linspace(0, seconds, n, endpoint=False)
    samples = (np.sin(2 * np.pi * 440.0 * t) * 10000).astype(np.int16)
    stereo = np.column_stack((samples, samples)).flatten()
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(stereo.tobytes())


def _make_mp4(path: Path, duration_s: float = 4.0) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=360x640:rate=30:duration={duration_s}",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-an",
            "-y",
            str(path),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )


def _make_jpg(path: Path) -> None:
    img = Image.new("RGB", (320, 480), (225, 185, 85))
    draw = ImageDraw.Draw(img)
    for step in range(24, 290, 22):
        draw.rectangle([step, step, step + 28, step + 40], outline=(35, 35, 35), width=3)
    img.save(path, format="JPEG", quality=90)


def _make_mov_with_audio(path: Path, duration_s: float = 3.0) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=360x640:rate=30:duration={duration_s}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={duration_s}",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "96k",
            "-shortest",
            "-y",
            str(path),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )


class TestFolderIntakeE2E(unittest.TestCase):
    def test_01_preferences_and_full_folder_intake_http_pipeline(self) -> None:
        assert _HARNESS is not None
        client = _HARNESS.client

        with tempfile.TemporaryDirectory(prefix="fi_e2e_") as tmp_str:
            tmp_dir = Path(tmp_str)
            bgm_dir = tmp_dir / "bgm"
            bgm_dir.mkdir()
            _make_wav(bgm_dir / "luxury_bg.wav", seconds=5.0)

            shoot_dir = tmp_dir / "111926_mock"
            shoot_dir.mkdir()
            v1 = shoot_dir / "intro.wav"
            _make_wav(v1, seconds=3.5)
            (shoot_dir / "script.txt").write_text("", encoding="utf-8")
            _make_mp4(shoot_dir / "IMG_01.MOV", duration_s=4.5)
            _make_jpg(shoot_dir / "IMG_02.JPG")
            (shoot_dir / "pending.sendanywhere").write_bytes(b"tmp")

            ref_img = tmp_dir / "ref.jpg"
            _make_jpg(ref_img)

            # 1. Studio Preferences round-trip (STT Glossary + BGM Library)
            st, _, pref_res = client.post_json(
                "/api/settings/preferences",
                {
                    "stt_glossary": "mốt => Mohs\nThạch Anh Tóc Vàng",
                    "bgm_library_dir": str(bgm_dir),
                    "folder_intake_auto_run": False,
                },
            )
            self.assertEqual(st, 200, f"Preferences save failed: {pref_res!r}")
            self.assertEqual(pref_res["preferences"]["bgm_library_dir"], str(bgm_dir.resolve()))
            self.assertIn("mốt => Mohs", pref_res["preferences"]["stt_glossary"])

            # 2. Scan raw folder
            st, _, scan_res = client.post_json(
                "/api/editor/folder-intake/scan",
                {"folder_path": str(shoot_dir), "project_root": str(_HARNESS.project_root)},
            )
            self.assertEqual(st, 200, f"Scan failed: {scan_res!r}")
            self.assertEqual(scan_res["media_summary"]["videos"], 1)
            self.assertEqual(scan_res["media_summary"]["images"], 1)
            self.assertEqual(scan_res["media_summary"]["skipped_junk_count"], 1)
            self.assertTrue(scan_res["scripts"][0]["is_empty"])

            # 3. Upload ref image
            st, _, ref_res = client.request(
                "POST",
                "/api/editor/folder-intake/upload-ref",
                raw_body=ref_img.read_bytes(),
                headers={"X-File-Name": "ref.jpg", "Content-Type": "application/octet-stream"},
            )
            self.assertEqual(st, 200, f"Upload ref failed: {ref_res!r}")

            # 4. Analyze
            st, _, an_res = client.post_json(
                "/api/editor/folder-intake/analyze",
                {
                    "folder_path": str(shoot_dir),
                    "project_root": str(_HARNESS.project_root),
                    "selected_audios": [str(v1)],
                    "audio_mode": "concat",
                    "script_override": "Thang đo mốt của thạch anh tóc vàng cực kỳ ấn tượng.",
                    "reference_paths": [ref_res["path"]],
                    "subject_note": "Thạch Anh Tóc Vàng",
                    "style_preset": "jewelry_luxury",
                    "offline": True,
                    "sync_to_nas": True,
                },
            )
            self.assertEqual(st, 200, f"Analyze failed: {an_res!r}")
            sid = an_res["session"]["id"]

            sess = None
            for _ in range(120):
                st, _, s_res = client.get_json("/api/editor/folder-intake/session", params={"id": sid})
                self.assertEqual(st, 200)
                sess = s_res["session"]
                if sess["status"] in {"ready", "failed"}:
                    break
                time.sleep(0.1)
            self.assertEqual(sess["status"], "ready", f"Session did not complete: {sess!r}")
            sb = sess["storyboard"]
            self.assertGreaterEqual(len(sb["beats"]), 1)
            self.assertIn("Mohs", sb["beats"][0]["text"])

            # 5. Contact sheet endpoint
            first_sha = sb["kept_shas"][0]
            st, hdrs, sheet_bytes = client.get_raw(f"/api/editor/folder-intake/sheet?sha={first_sha}")
            self.assertEqual(st, 200)
            self.assertGreater(len(sheet_bytes), 500)

            # 6. Context cards search API
            st, _, cc_res = client.get_json("/api/editor/context-cards", params={"q": "thach anh"})
            self.assertEqual(st, 200)
            self.assertGreaterEqual(cc_res["count"], 1)

            # 7. Build real draft & wait for async NAS sync
            st, _, b_res = client.post_json(
                "/api/editor/folder-intake/build",
                {"session_id": sid, "sync_to_nas": True},
            )
            self.assertEqual(st, 200, f"Build failed: {b_res!r}")
            self.assertTrue(Path(b_res["draft_path"]).joinpath("draft_content.json").is_file())
            if b_res.get("nas_sync_job_id"):
                for _ in range(50):
                    st, _, n_res = client.get_json("/api/editor/folder-intake/nas-sync", params={"id": b_res["nas_sync_job_id"]})
                    if st == 200 and n_res["job"]["status"] in {"done", "partial", "failed"}:
                        break
                    time.sleep(0.05)
                self.assertEqual(n_res["job"]["status"], "done")

    def test_02_playwright_folder_intake_ui_and_responsive_viewports(self) -> None:
        assert _HARNESS is not None
        pw_python = UIAuditHelper.find_playwright_python()
        if not pw_python:
            self.skipTest("Playwright Python unavailable")

        with tempfile.TemporaryDirectory(prefix="fi_pw_") as tmp_str:
            shoot_dir = Path(tmp_str) / "pw_shoot"
            shoot_dir.mkdir()
            _make_wav(shoot_dir / "voice_ok.wav", seconds=3.2)
            _make_mp4(shoot_dir / "IMG_10.MOV", duration_s=4.0)

            script = f"""
import json, sys
from playwright.sync_api import sync_playwright

base_url = sys.argv[1]
shoot_path = sys.argv[2]
out = {{"errors": [], "viewports": {{}}}}
with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={{"width": 1440, "height": 900}})
    page.on("pageerror", lambda e: out["errors"].append(f"pageerror: {{e}}"))
    page.on("console", lambda m: out["errors"].append(f"console: {{m.text}}") if m.type == "error" else None)
    page.goto(base_url + "/editor", wait_until="load", timeout=30000)
    page.wait_for_timeout(800)

    page.evaluate("() => {{ document.getElementById('folderIntakeDetails').open = true; }}")
    page.fill("#fiFolderPathInput", shoot_path)
    page.click("#fiScanBtn")
    page.wait_for_selector("[data-fi-act='analyze']", timeout=10000)

    # Trigger offline-friendly analyze via UI button
    page.click("[data-fi-act='analyze']")
    page.wait_for_selector("[data-fi-act='build']", timeout=30000)
    out["beats_rendered"] = page.locator(".fi-beat-row").count()

    for vw, vh in ((1440, 900), (960, 800), (390, 844)):
        page.set_viewport_size({{"width": vw, "height": vh}})
        page.wait_for_timeout(180)
        out["viewports"][f"{{vw}}x{{vh}}"] = page.evaluate(
            "() => ({{ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }})"
        )
    b.close()
print(json.dumps(out))
"""
            script_path = Path(tmp_str) / "run_pw.py"
            script_path.write_text(script, encoding="utf-8")
            proc = subprocess.run(
                [pw_python, str(script_path), _HARNESS.base_url, str(shoot_dir)],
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
            self.assertGreaterEqual(int(report["beats_rendered"]), 1)
            for vp_name, metrics in report["viewports"].items():
                self.assertLessEqual(
                    int(metrics["sw"]),
                    int(metrics["cw"]) + 2,
                    f"Horizontal overflow at {vp_name}: {metrics!r}",
                )

    def test_03_inspect_mov_voice_http_valid_and_silent(self) -> None:
        assert _HARNESS is not None
        client = _HARNESS.client
        with tempfile.TemporaryDirectory(prefix="fi_mov_") as tmp_str:
            tmp_dir = Path(tmp_str)
            voice_mov = tmp_dir / "voice_take.MOV"
            silent_mov = tmp_dir / "silent.MOV"
            _make_mov_with_audio(voice_mov, duration_s=3.0)
            _make_mp4(silent_mov, duration_s=2.5)

            st, _, ok_res = client.post_json(
                "/api/editor/folder-intake/inspect-voice",
                {"paths": [str(voice_mov)]},
            )
            self.assertEqual(st, 200, f"inspect-voice failed: {ok_res!r}")
            self.assertEqual(len(ok_res["items"]), 1)
            self.assertTrue(ok_res["items"][0]["is_video_voice"])
            self.assertTrue(ok_res["items"][0]["has_audio"])

            st_bad, _, err_res = client.post_json(
                "/api/editor/folder-intake/inspect-voice",
                {"paths": [str(silent_mov)]},
            )
            self.assertEqual(st_bad, 400, f"Expected 400 for silent video: {err_res!r}")

    def test_04_old_date_new_upload_switches_to_today_and_old_article_preserves_old_date(self) -> None:
        assert _HARNESS is not None
        pw_python = UIAuditHelper.find_playwright_python()
        if not pw_python:
            self.skipTest("Playwright Python unavailable")
        client = _HARNESS.client
        old_date = "2026-11-20"
        with tempfile.TemporaryDirectory(prefix="fi_olddate_") as tmp_str:
            old_wav = Path(tmp_str) / "old_voice.wav"
            _make_wav(old_wav, seconds=2.5)
            _, _, up = client.upload_file(old_wav)
            st, _, sub = client.post_json(
                "/api/content/submit-single",
                {
                    "project_root": str(_HARNESS.project_root),
                    "production_date": old_date,
                    "title": "Bài cũ 20-11",
                    "script": "Nội dung bài cũ ngày hai mươi tháng mười một.",
                    "audio_path": up["staged_path"],
                },
            )
            self.assertEqual(st, 200, f"Seed old article failed: {sub!r}")

            script = '''
import json, sys
from playwright.sync_api import sync_playwright

base_url = sys.argv[1]
old_date = sys.argv[2]
out = {"errors": []}
with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: out["errors"].append(f"pageerror: {e}"))
    page.on("console", lambda m: out["errors"].append(f"console: {m.text}") if m.type == "error" else None)
    page.goto(base_url + "/editor", wait_until="load", timeout=30000)
    page.wait_for_function("() => typeof window.editorToday === 'function'", timeout=15000)
    today = page.evaluate("() => window.editorToday()")
    out["today"] = today

    # Switch to old date 2026-11-20
    page.evaluate("""(d) => {
        const inp = document.getElementById('shootDateInput');
        inp.value = d;
        inp.dispatchEvent(new Event('change', { bubbles: true }));
    }""", old_date)
    page.wait_for_selector("#m2ScriptListBox .unified-profile-btn", timeout=15000)
    page.wait_for_timeout(350)

    out["old_date_empty_text"] = page.evaluate("() => document.getElementById('sourceWorkspaceRoot')?.innerText || ''")
    out["save_btn_old_date_label"] = page.evaluate("() => document.getElementById('btnSaveSingleNas')?.textContent || ''")

    # Click the old article in left list -> opens old article B-roll workspace with old-date banner
    page.click("#m2ScriptListBox .unified-profile-btn")
    page.wait_for_timeout(450)
    out["old_opened_workspace_text"] = page.evaluate("() => document.getElementById('sourceWorkspaceRoot')?.innerText || ''")
    out["old_opened_header_title"] = page.evaluate("() => document.getElementById('m2ActiveScriptTitle')?.textContent || ''")

    # Save a NEW article while viewing old date -> must automatically switch to today!
    page.fill("#srcScriptTextarea", "Tiêu đề: Vòng Thạch Anh Tóc Vàng Mới\\nNội dung kịch bản mới quay hôm nay.")
    page.click("#btnSaveSingleNas")
    page.wait_for_function("(t) => document.getElementById('shootDateInput')?.value === t", arg=today, timeout=15000)
    page.wait_for_timeout(400)
    out["after_save_date"] = page.evaluate("() => document.getElementById('shootDateInput')?.value || ''")
    out["after_save_titles"] = page.evaluate(
        "() => Array.from(document.querySelectorAll('#m2ScriptListBox .unified-profile-btn')).map(el => el.innerText)"
    )
    b.close()
print(json.dumps(out, ensure_ascii=False))
'''
            script_path = Path(tmp_str) / "run_old_date_pw.py"
            script_path.write_text(script, encoding="utf-8")
            proc = subprocess.run(
                [pw_python, str(script_path), _HARNESS.base_url, old_date],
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
            self.assertIn(f"Đang xem ngày cũ ({old_date})", report["old_date_empty_text"])
            self.assertIn("hôm nay", report["save_btn_old_date_label"])
            self.assertIn(f"Đang mở bài ngày cũ ({old_date})", report["old_opened_workspace_text"])
            self.assertIn(f"Bài ngày cũ ({old_date})", report["old_opened_header_title"])
            self.assertEqual(report["after_save_date"], report["today"])
            joined_titles = "\n".join(report["after_save_titles"])
            self.assertIn("Vòng Thạch Anh Tóc Vàng Mới", joined_titles)
            self.assertNotIn("Bài cũ 20-11", joined_titles)

    def test_05_confirm_broll_without_manual_sku_commits_and_unblocks_build(self) -> None:
        assert _HARNESS is not None
        pw_python = UIAuditHelper.find_playwright_python()
        if not pw_python:
            self.skipTest("Playwright Python unavailable")
        client = _HARNESS.client
        with tempfile.TemporaryDirectory(prefix="fi_confirm_broll_") as tmp_str:
            tmp_dir = Path(tmp_str)
            voice_wav = tmp_dir / "voice_only_day_la_nhu.wav"
            broll_mp4 = tmp_dir / "broll_auto_sku.mp4"
            _make_wav(voice_wav, seconds=3.0)
            _make_mp4(broll_mp4, duration_s=4.5)

            st_sku, _, sku_res = client.post_json(
                "/api/editor/quick-create-sku",
                {
                    "project_root": str(_HARNESS.project_root),
                    "product_name": "Bạch Nguyệt Quang Test",
                },
                headers={"Origin": _HARNESS.base_url},
            )
            self.assertEqual(st_sku, 200, f"Seed SKU failed: {sku_res!r}")

            _, _, up = client.upload_file(voice_wav)
            st, _, sub = client.post_json(
                "/api/content/submit-single",
                {
                    "project_root": str(_HARNESS.project_root),
                    "title": "",
                    "script": "",
                    "allow_empty_script": True,
                    "audio_path": up["staged_path"],
                },
            )
            self.assertEqual(st, 200, f"Seed audio-only article failed: {sub!r}")
            cid = sub["result"]["content_id"]

            script = r'''
import json, sys
from playwright.sync_api import sync_playwright

base_url = sys.argv[1]
cid = sys.argv[2]
broll_path = sys.argv[3]
out = {"errors": []}
with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: out["errors"].append(f"pageerror: {e}"))
    page.on("console", lambda m: out["errors"].append(f"console: {m.text}") if m.type == "error" else None)
    page.goto(base_url + "/editor", wait_until="load", timeout=30000)
    page.wait_for_selector(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]', timeout=15000)
    page.click(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]')
    page.wait_for_function("(c) => window.SunnySources?.activeContentId?.() === c && !window.SunnySources?.isBusy?.()", arg=cid, timeout=15000)
    page.wait_for_selector("#swFileInput", state="attached", timeout=15000)

    # Upload B-roll clip WITHOUT opening SKU drawer or classifying manually
    page.set_input_files("#swFileInput", broll_path)
    page.wait_for_selector("#swGrid .sw-card[data-sha]", timeout=15000)
    page.wait_for_function("() => !document.querySelector('[data-sw=\"submit\"]')?.disabled", timeout=15000)

    out["basket_before"] = page.evaluate("(c) => window.SunnySources.basketStatus(c)", cid)
    out["footer_before"] = page.evaluate("() => document.querySelector('#sourceWorkspaceRoot .sw-footer')?.innerText || ''")

    # Verify build toast clearly explains uncommitted browser draft
    page.evaluate("""(c) => {
        const chk = document.querySelector('.real-content-chk[value="' + c + '"]');
        if (chk && !chk.checked) {
            chk.checked = true;
            chk.dispatchEvent(new Event('change', { bubbles: true }));
        }
    }""", cid)
    page.wait_for_timeout(150)
    page.evaluate("() => window.SunnyWorkflow?.start?.()")
    page.wait_for_function("() => (document.getElementById('toastBox')?.textContent || '').includes('nháp trình duyệt')", timeout=10000)
    out["blocked_toast"] = page.evaluate("() => document.getElementById('toastBox')?.textContent || ''")

    # Click "Xác nhận dùng B-roll này" -> must open confirmation dialog instead of failing on hidden SKU
    page.click('[data-sw="submit"]')
    try:
        page.wait_for_selector('#swDialogTitle', timeout=10000)
    except Exception as exc:
        diag = page.evaluate("""() => ({
            status: document.querySelector('#sourceWorkspaceRoot [data-sw-status]')?.textContent || '',
            sync: document.querySelector('#sourceWorkspaceRoot [data-sw-sync]')?.textContent || '',
            toast: document.getElementById('toastBox')?.textContent || '',
            dialogOpen: !!document.querySelector('dialog.sw-dialog')?.open,
            dialogHtml: document.querySelector('dialog.sw-dialog')?.innerHTML?.slice(0, 300) || '',
            isBusy: window.SunnySources?.isBusy?.(),
            submitDisabled: document.querySelector('[data-sw="submit"]')?.disabled,
            submitText: document.querySelector('[data-sw="submit"]')?.textContent || '',
        })""")
        raise RuntimeError(f"Dialog did not open: {exc}; diag={json.dumps(diag, ensure_ascii=False)}; errors={out['errors']}")
    out["confirm_dialog_title"] = page.text_content('#swDialogTitle') or ''
    out["confirm_dialog_body"] = page.evaluate("() => document.querySelector('dialog.sw-dialog')?.innerText || ''")
    page.click('[data-sw="dialog-confirm"]')

    page.wait_for_function(
        "() => (document.querySelector('#sourceWorkspaceRoot [data-sw-status]')?.textContent || '').includes('Đã lưu 1 video mới')",
        timeout=30000,
    )
    page.wait_for_timeout(300)
    out["status_after"] = page.text_content('#sourceWorkspaceRoot [data-sw-status]') or ''
    out["footer_after"] = page.evaluate("() => document.querySelector('#sourceWorkspaceRoot .sw-footer')?.innerText || ''")
    out["basket_after"] = page.evaluate("(c) => window.SunnySources.basketStatus(c)", cid)
    b.close()
print(json.dumps(out, ensure_ascii=False))
'''
            script_path = tmp_dir / "run_confirm_broll_pw.py"
            script_path.write_text(script, encoding="utf-8")
            proc = subprocess.run(
                [pw_python, str(script_path), _HARNESS.base_url, cid, str(broll_mp4)],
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
            self.assertTrue(report["basket_before"]["hasUncommitted"])
            self.assertFalse(report["basket_before"]["committed"])
            self.assertIn("nháp trình duyệt", report["footer_before"])
            self.assertIn("nháp trình duyệt", report["blocked_toast"])
            self.assertIn("Kiểm tra trước khi gửi NAS", report["confirm_dialog_title"])
            self.assertIn("Tự động gán sản phẩm mặc định", report["confirm_dialog_body"])
            self.assertIn("Đã lưu 1 video mới", report["status_after"])
            self.assertIn("Đã xác nhận 1 video lên NAS", report["footer_after"])
            self.assertTrue(report["basket_after"]["committed"])

            st_state, _, state_res = client.get_json(
                "/api/state",
                params={"project_root": str(_HARNESS.project_root), "auto_date": "0"},
            )
            self.assertEqual(st_state, 200)
            self.assertEqual(len(state_res["source_workspace"]["links"][cid]["source_hashes"]), 1)
            self.assertEqual(state_res["product_scope"]["intents"][cid]["state"], "confirmed")
            st_pre, _, pre_res = client.post_json(
                "/api/editor/build/preflight",
                {
                    "project_root": str(_HARNESS.project_root),
                    "production_date": state_res["production_date"],
                    "content_ids": [cid],
                },
                headers={"Origin": _HARNESS.base_url},
            )
            self.assertEqual(st_pre, 200, f"Preflight failed: {pre_res!r}")
            self.assertGreaterEqual(pre_res["ready_count"], 1, f"Article still blocked in preflight: {pre_res!r}")
            self.assertEqual(pre_res["blocked_count"], 0)
            self.assertIn(pre_res["items"][0]["state"], {"ready", "review_draft"})
            self.assertEqual(pre_res["items"][0]["count"], 1)

    def test_06_local_zero_upload_picker_full_classification_and_commit(self) -> None:
        assert _HARNESS is not None
        pw_python = UIAuditHelper.find_playwright_python()
        if not pw_python:
            self.skipTest("Playwright Python unavailable")
        client = _HARNESS.client
        with tempfile.TemporaryDirectory(prefix="fi_local_pick_") as tmp_str:
            tmp_dir = Path(tmp_str)
            voice_wav = tmp_dir / "voice_local_pick.wav"
            clip_1 = tmp_dir / "local_clip_1.mp4"
            clip_2 = tmp_dir / "local_clip_2.mp4"
            _make_wav(voice_wav, seconds=3.0)
            _make_mp4(clip_1, duration_s=4.0)
            _make_mp4(clip_2, duration_s=5.0)

            st_sku, _, sku_res = client.post_json(
                "/api/editor/quick-create-sku",
                {
                    "project_root": str(_HARNESS.project_root),
                    "product_name": "Ngọc Huyết E2E",
                },
                headers={"Origin": _HARNESS.base_url},
            )
            self.assertEqual(st_sku, 200, f"Seed SKU failed: {sku_res!r}")
            sku_id = sku_res["created_sku"]["sku_id"]

            st_attr, _, _ = client.post_json(
                "/api/editor/sources/term",
                {
                    "project_root": str(_HARNESS.project_root),
                    "kind": "attribute",
                    "sku_id": "",
                    "group": "color",
                    "name": "Xanh lam E2E",
                    "expected_revision": 0,
                },
                headers={"Origin": _HARNESS.base_url},
            )
            self.assertEqual(st_attr, 200)

            st_act, _, _ = client.post_json(
                "/api/editor/sources/term",
                {
                    "project_root": str(_HARNESS.project_root),
                    "kind": "action",
                    "sku_id": "",
                    "group": "",
                    "name": "Xoay cổ tay E2E",
                    "expected_revision": 0,
                },
                headers={"Origin": _HARNESS.base_url},
            )
            self.assertEqual(st_act, 200)

            _, _, up = client.upload_file(voice_wav)
            st, _, sub = client.post_json(
                "/api/content/submit-single",
                {
                    "project_root": str(_HARNESS.project_root),
                    "title": "Bài Local Zero Upload E2E",
                    "script": "Vòng ngọc xoay dưới nắng chiều.",
                    "audio_path": up["staged_path"],
                },
            )
            self.assertEqual(st, 200, f"Seed article failed: {sub!r}")
            cid = sub["result"]["content_id"]

            script = r'''
import json, pathlib, sys
from playwright.sync_api import sync_playwright

base_url = sys.argv[1]
cid = sys.argv[2]
sku_id = sys.argv[3]
clips = [sys.argv[4], sys.argv[5]]
clip_dir = str(pathlib.Path(clips[0]).parent)
out = {"errors": [], "chunk_requests": [], "resolve_payloads": []}

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: out["errors"].append(f"pageerror: {e}"))
    page.on("console", lambda m: out["errors"].append(f"console: {m.text}") if m.type == "error" else None)
    page.on("request", lambda req: out["chunk_requests"].append(req.url) if "/api/editor/sources/chunk" in req.url else None)

    def handle_resolve(route):
        body = json.loads(route.request.post_data or "{}")
        body["search_roots"] = [clip_dir]
        resp = route.fetch(post_data=json.dumps(body))
        out["resolve_payloads"].append(json.loads(resp.text()))
        route.fulfill(response=resp)

    page.route("**/api/editor/sources/resolve-local", handle_resolve)

    page.goto(base_url + "/editor", wait_until="load", timeout=30000)
    page.wait_for_selector(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]', timeout=15000)
    page.click(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]')
    page.wait_for_function("(c) => window.SunnySources?.activeContentId?.() === c && !window.SunnySources?.isBusy?.()", arg=cid, timeout=15000)

    # Unified drop-or-click zone + NAS picker + hidden file input must exist (no redundant 2 buttons)
    page.wait_for_selector("#swToggleNasBtn", timeout=15000)
    out["has_dropzone"] = page.evaluate("""() => {
        const vis = (id) => {
            const el = document.getElementById(id);
            if (!el) return false;
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0 && getComputedStyle(el).display !== 'none';
        };
        return vis('acBrollDropzone') || vis('swDropzone');
    }""")
    out["has_nas_btn"] = page.locator('#swToggleNasBtn').is_visible()
    out["has_local_file_input"] = page.locator('#swLocalFileInput').count() == 1

    # Simulate user picking 2 files from Windows Explorer popup via #swLocalFileInput
    page.set_input_files('#swLocalFileInput', clips)
    page.wait_for_function("() => document.querySelectorAll('#swGrid .sw-card[data-sha]').length === 2", timeout=15000)

    # Verify thumbnails & local-media previewUrl
    out["cards_count"] = page.locator('#swGrid .sw-card[data-sha]').count()
    page.wait_for_function("() => [...document.querySelectorAll('#swGrid .sw-card img')].every(img => img.complete && img.naturalWidth > 0)", timeout=15000)
    out["thumbs_loaded"] = True

    # Bulk classify both selected clips
    page.select_option('#swBulkLabels [data-label-sku]', sku_id)
    page.click('#swBulkLabels summary:has-text("Màu sắc")')
    page.click('#swBulkLabels input[data-label-type="attribute"][value="Xanh lam E2E"]')
    page.click('#swBulkLabels summary:has-text("Hành động")')
    page.click('#swBulkLabels input[data-label-type="action"][value="Xoay cổ tay E2E"]')
    page.click('[data-sw="apply"]')
    page.wait_for_function("() => (document.querySelector('#sourceWorkspaceRoot [data-sw-status]')?.textContent || '').includes('Đã phân loại 2 video')", timeout=10000)

    # Open per-segment classification on first card & verify #swEditPlayer src points to local-media
    page.locator('#swGrid .sw-card [data-sw="edit"]').first.click()
    page.wait_for_selector('#swEditPlayer', timeout=10000)
    out["edit_player_src"] = page.get_attribute('#swEditPlayer', 'src') or ''
    page.locator('dialog.sw-dialog details:not(.sw-picker) summary').click()
    page.fill('#swSegStart', '0')
    page.fill('#swSegEnd', '2.000')
    page.click('#swSaveSegment')
    page.wait_for_selector('#swSegments .sw-interval', timeout=5000)
    page.click('[data-sw="dialog-confirm"]')
    page.wait_for_function("() => (document.querySelector('#swGrid')?.innerText || '').includes('1 đoạn đã gán')", timeout=10000)

    # Commit to NAS with ZERO /chunk requests
    page.click('[data-sw="submit"]')
    page.wait_for_selector('#swDialogTitle', timeout=10000)
    out["confirm_body"] = page.evaluate("() => document.querySelector('dialog.sw-dialog')?.innerText || ''")
    page.click('[data-sw="dialog-confirm"]')
    page.wait_for_function("() => (document.querySelector('#sourceWorkspaceRoot [data-sw-status]')?.textContent || '').includes('Đã lưu 2 video mới')", timeout=30000)
    out["basket_after"] = page.evaluate("(c) => window.SunnySources.basketStatus(c)", cid)
    b.close()

print(json.dumps(out, ensure_ascii=False))
'''
            script_path = tmp_dir / "run_local_zero_upload_pw.py"
            script_path.write_text(script, encoding="utf-8")
            proc = subprocess.run(
                [pw_python, str(script_path), _HARNESS.base_url, cid, sku_id, str(clip_1), str(clip_2)],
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
            self.assertTrue(report["has_dropzone"])
            self.assertTrue(report["has_nas_btn"])
            self.assertTrue(report["has_local_file_input"])
            self.assertEqual(len(report["resolve_payloads"]), 1)
            self.assertEqual(report["resolve_payloads"][0]["matched_count"], 2)
            self.assertEqual(report["cards_count"], 2)
            self.assertTrue(report["thumbs_loaded"])
            self.assertIn("/api/editor/sources/local-media?", report["edit_player_src"])
            self.assertIn("bỏ qua bước tải qua trình duyệt", report["confirm_body"])
            self.assertEqual(report["chunk_requests"], [], f"Expected 0 chunk uploads: {report['chunk_requests']!r}")
            self.assertTrue(report["basket_after"]["committed"])
            self.assertEqual(report["basket_after"]["committedCount"], 2)

    def test_07_batch_remove_selected_and_restore_in_basket(self) -> None:
        assert _HARNESS is not None
        pw_python = UIAuditHelper.find_playwright_python()
        if not pw_python:
            self.skipTest("Playwright Python unavailable")
        client = _HARNESS.client
        with tempfile.TemporaryDirectory(prefix="fi_batch_remove_") as tmp_str:
            tmp_dir = Path(tmp_str)
            voice_wav = tmp_dir / "voice_batch_rm.wav"
            c1 = tmp_dir / "clip_rm_1.mp4"
            c2 = tmp_dir / "clip_rm_2.mp4"
            c3 = tmp_dir / "clip_rm_3.mp4"
            _make_wav(voice_wav, seconds=3.1)
            _make_mp4(c1, duration_s=3.2)
            _make_mp4(c2, duration_s=3.7)
            _make_mp4(c3, duration_s=5.7)

            st_sku, _, sku_res = client.post_json(
                "/api/editor/quick-create-sku",
                {
                    "project_root": str(_HARNESS.project_root),
                    "product_name": "Ngọc Phỉ Thúy BatchRemove",
                },
                headers={"Origin": _HARNESS.base_url},
            )
            self.assertEqual(st_sku, 200, f"Seed SKU failed: {sku_res!r}")

            _, _, up = client.upload_file(voice_wav)
            st, _, sub = client.post_json(
                "/api/content/submit-single",
                {
                    "project_root": str(_HARNESS.project_root),
                    "title": "Bài Test Gỡ Hàng Loạt",
                    "script": "Thử bôi nhiều clip rồi gỡ nhanh khỏi bài.",
                    "audio_path": up["staged_path"],
                },
            )
            self.assertEqual(st, 200, f"Seed article failed: {sub!r}")
            cid = sub["result"]["content_id"]

            script = r'''
import json, sys
from playwright.sync_api import sync_playwright

base_url, cid = sys.argv[1], sys.argv[2]
clips = [sys.argv[3], sys.argv[4], sys.argv[5]]
out = {"errors": []}

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: out["errors"].append(f"pageerror: {e}"))
    page.on("console", lambda m: out["errors"].append(f"console: {m.text}") if m.type == "error" else None)

    page.goto(base_url + "/editor", wait_until="load", timeout=30000)
    page.wait_for_selector(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]', timeout=15000)
    page.click(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]')
    page.wait_for_function("(c) => window.SunnySources?.activeContentId?.() === c && !window.SunnySources?.isBusy?.()", arg=cid, timeout=15000)

    page.evaluate("async (paths) => await window.SunnySources.pickLocalPaths(paths)", clips)
    page.wait_for_function("() => document.querySelectorAll('#swGrid .sw-card[data-sha]').length === 3", timeout=15000)

    # All 3 selected initially -> batch remove button must be enabled & show (3)
    out["initial_btn_disabled"] = page.locator('.sw-selection [data-sw="remove-selected"]').is_disabled()
    out["initial_btn_text"] = page.locator('.sw-selection [data-sw-remove-label]').inner_text()

    # Click "Bỏ chọn" -> button must disable immediately without re-render
    page.click('[data-sw="select-none"]')
    out["after_none_disabled"] = page.locator('.sw-selection [data-sw="remove-selected"]').is_disabled()
    out["after_none_text"] = page.locator('.sw-selection [data-sw-remove-label]').inner_text()

    # Select first 2 cards -> live counter must update to (2) and enable button
    select_btns = page.locator('#swGrid .sw-card .sw-card-select')
    select_btns.nth(0).click()
    select_btns.nth(1).click()
    out["two_selected_disabled"] = page.locator('.sw-selection [data-sw="remove-selected"]').is_disabled()
    out["two_selected_text"] = page.locator('.sw-selection [data-sw-remove-label]').inner_text()

    # Click batch remove button -> drops to 1 card & shows restore button
    page.locator('.sw-selection [data-sw="remove-selected"]').click()
    page.wait_for_function("() => document.querySelectorAll('#swGrid .sw-card[data-sha]').length === 1", timeout=5000)
    out["after_remove_count"] = page.locator('#swGrid .sw-card[data-sha]').count()
    out["restore_text"] = page.locator('[data-sw="restore-removed"]').inner_text()

    # Click "Khôi phục vừa gỡ (2)" -> all 3 back, 2 selected
    page.click('[data-sw="restore-removed"]')
    page.wait_for_function("() => document.querySelectorAll('#swGrid .sw-card[data-sha]').length === 3", timeout=5000)
    out["after_restore_count"] = page.locator('#swGrid .sw-card[data-sha]').count()
    out["after_restore_selected"] = page.locator('#swGrid .sw-card.selected').count()

    # Focus grid and press Delete -> removes the 2 selected cards cleanly
    page.focus('#swGrid')
    page.keyboard.press('Delete')
    page.wait_for_function("() => document.querySelectorAll('#swGrid .sw-card[data-sha]').length === 1", timeout=5000)
    out["after_delete_key_count"] = page.locator('#swGrid .sw-card[data-sha]').count()

    # Commit remaining 1 clip
    page.click('[data-sw="submit"]')
    page.wait_for_selector('[data-sw="dialog-confirm"]', timeout=10000)
    page.click('[data-sw="dialog-confirm"]')
    page.wait_for_function("() => (document.querySelector('#sourceWorkspaceRoot [data-sw-status]')?.textContent || '').includes('Đã lưu 1 video mới')", timeout=30000)
    out["basket_after"] = page.evaluate("(c) => window.SunnySources.basketStatus(c)", cid)

    # Verify submit button switches to "Đã hoàn thành" (disabled, .done) after commit
    out["submit_done_text"] = page.locator('[data-sw="submit"]').inner_text()
    out["submit_done_disabled"] = page.locator('[data-sw="submit"]').is_disabled()
    out["submit_done_class"] = page.get_attribute('[data-sw="submit"]', 'class') or ''

    # Add 1 more video -> submit button must restore to "Xác nhận dùng B-roll này" (enabled, .primary)
    page.evaluate("async (p) => await window.SunnySources.pickLocalPaths([p])", clips[0])
    page.wait_for_function("() => document.querySelectorAll('#swGrid .sw-card[data-sha]').length === 2", timeout=15000)
    out["submit_reopened_text"] = page.locator('[data-sw="submit"]').inner_text()
    out["submit_reopened_disabled"] = page.locator('[data-sw="submit"]').is_disabled()
    out["submit_reopened_class"] = page.get_attribute('[data-sw="submit"]', 'class') or ''
    b.close()

print(json.dumps(out, ensure_ascii=False))
'''
            script_path = tmp_dir / "run_batch_remove_pw.py"
            script_path.write_text(script, encoding="utf-8")
            proc = subprocess.run(
                [pw_python, str(script_path), _HARNESS.base_url, cid, str(c1), str(c2), str(c3)],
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
            self.assertFalse(report["initial_btn_disabled"])
            self.assertEqual(report["initial_btn_text"], "Gỡ đã chọn (3)")
            self.assertTrue(report["after_none_disabled"])
            self.assertEqual(report["after_none_text"], "Gỡ đã chọn")
            self.assertFalse(report["two_selected_disabled"])
            self.assertEqual(report["two_selected_text"], "Gỡ đã chọn (2)")
            self.assertEqual(report["after_remove_count"], 1)
            self.assertIn("Khôi phục vừa gỡ (2)", report["restore_text"])
            self.assertEqual(report["after_restore_count"], 3)
            self.assertEqual(report["after_restore_selected"], 2)
            self.assertEqual(report["after_delete_key_count"], 1)
            self.assertTrue(report["basket_after"]["committed"])
            self.assertEqual(report["basket_after"]["committedCount"], 1)
            self.assertIn("Đã hoàn thành", report["submit_done_text"])
            self.assertTrue(report["submit_done_disabled"])
            self.assertIn("done", report["submit_done_class"])
            self.assertIn("Xác nhận dùng B-roll này", report["submit_reopened_text"])
            self.assertFalse(report["submit_reopened_disabled"])
            self.assertIn("primary", report["submit_reopened_class"])

    def test_08_reused_broll_commit_invalidates_stale_blocked_preflight(self) -> None:
        assert _HARNESS is not None
        pw_python = UIAuditHelper.find_playwright_python()
        if not pw_python:
            self.skipTest("Playwright Python unavailable")
        client = _HARNESS.client
        with tempfile.TemporaryDirectory(prefix="fi_reuse_preflight_") as tmp_str:
            tmp_dir = Path(tmp_str)
            voice_seed = tmp_dir / "voice_seed_reuse.wav"
            voice_target = tmp_dir / "voice_target_reuse.wav"
            reusable_clip = tmp_dir / "reusable_clip_43s.mp4"
            _make_wav(voice_seed, seconds=2.9)
            _make_wav(voice_target, seconds=3.3)
            _make_mp4(reusable_clip, duration_s=4.3)

            st_sku, _, sku_res = client.post_json(
                "/api/editor/quick-create-sku",
                {
                    "project_root": str(_HARNESS.project_root),
                    "product_name": "Ngọc Tái Dùng Preflight",
                },
                headers={"Origin": _HARNESS.base_url},
            )
            self.assertEqual(st_sku, 200, f"Seed SKU failed: {sku_res!r}")
            sku_id = sku_res["created_sku"]["sku_id"]

            _, _, up_seed = client.upload_file(voice_seed)
            st_s1, _, sub_seed = client.post_json(
                "/api/content/submit-single",
                {
                    "project_root": str(_HARNESS.project_root),
                    "title": "Bài Seed Kho Reuse",
                    "script": "",
                    "audio_path": up_seed["staged_path"],
                },
            )
            self.assertEqual(st_s1, 200, f"Seed helper article failed: {sub_seed!r}")
            seed_cid = sub_seed["result"]["content_id"]

            _, _, up_tgt = client.upload_file(voice_target)
            st_s2, _, sub_tgt = client.post_json(
                "/api/content/submit-single",
                {
                    "project_root": str(_HARNESS.project_root),
                    "title": "Bài Audio-Only Tái Dùng B-roll",
                    "script": "",
                    "audio_path": up_tgt["staged_path"],
                },
            )
            self.assertEqual(st_s2, 200, f"Seed target article failed: {sub_tgt!r}")
            cid = sub_tgt["result"]["content_id"]

            st_state, _, state_before = client.get_json(
                "/api/state",
                params={"project_root": str(_HARNESS.project_root), "auto_date": "0"},
            )
            self.assertEqual(st_state, 200)
            seed_pkt = next(p for p in state_before["contents"] if p["content_id"] == seed_cid)

            st_pick, _, pick_res = client.post_json(
                "/api/editor/sources/pick-local",
                {
                    "project_root": str(_HARNESS.project_root),
                    "mode": "files",
                    "paths": [str(reusable_clip)],
                },
            )
            self.assertEqual(st_pick, 200, f"pick-local failed: {pick_res!r}")
            item = pick_res["items"][0]
            st_prep, _, prep = client.post_json(
                "/api/editor/sources/prepare",
                {
                    "project_root": str(_HARNESS.project_root),
                    "content_id": seed_cid,
                    "script_hash": seed_pkt["script_hash"],
                    "primary_sku_id": sku_id,
                    "expected_intent_revision": 0,
                    "expected_links_revision": 0,
                    "confirmed": True,
                    "items": [
                        {
                            "sha256": item["sha256"],
                            "file_name": reusable_clip.name,
                            "size_bytes": reusable_clip.stat().st_size,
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
            self.assertEqual(st_prep, 200, f"prepare failed: {prep!r}")
            st_com, _, com = client.post_json(
                "/api/editor/sources/commit",
                {
                    "project_root": str(_HARNESS.project_root),
                    "import_id": prep["id"],
                },
            )
            self.assertEqual(st_com, 200, f"commit failed: {com!r}")
            deadline = time.monotonic() + 20.0
            imp_state = com
            while imp_state["status"] == "committing" and time.monotonic() < deadline:
                time.sleep(0.1)
                _, _, imp_state = client.get_json(
                    "/api/editor/sources/import",
                    params={
                        "project_root": str(_HARNESS.project_root),
                        "import_id": prep["id"],
                    },
                )
            self.assertEqual(imp_state["status"], "committed", f"Seed commit did not finish: {imp_state!r}")

            script = r'''
import json, sys
from playwright.sync_api import sync_playwright

base_url, cid, clip_path = sys.argv[1], sys.argv[2], sys.argv[3]
out = {"errors": []}

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: out["errors"].append(f"pageerror: {e}"))
    page.on("console", lambda m: out["errors"].append(f"console: {m.text}") if m.type == "error" else None)

    page.goto(base_url + "/editor", wait_until="load", timeout=30000)
    page.wait_for_selector(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]', timeout=15000)
    page.click(f'#m2ScriptListBox .unified-profile-btn[data-select-cid="{cid}"]')
    page.wait_for_function("(c) => window.SunnySources?.activeContentId?.() === c && !window.SunnySources?.isBusy?.()", arg=cid, timeout=15000)

    # Check only cid for build and wait until initial negative preflight ("blocked") caches
    page.evaluate("""(c) => {
        document.querySelectorAll('.real-content-chk').forEach(chk => {
            const want = chk.value === c;
            if (chk.checked !== want) {
                chk.checked = want;
                chk.dispatchEvent(new Event('change', { bubbles: true }));
            }
        });
    }""", cid)
    page.wait_for_function("""(c) => {
        if (!window.SunnyWorkflow?.source) return false;
        const src = window.SunnyWorkflow.source({ content_id: c, has_audio: true });
        return src.state === 'missing' && (src.detail || '').includes('Giỏ của bài chưa có video dùng được');
    }""", arg=cid, timeout=15000)
    out["before_source"] = page.evaluate("""(c) => {
        return window.SunnyWorkflow.source({ content_id: c, has_audio: true });
    }""", cid)
    out["build_disabled_before"] = page.locator('#btnBuildRealCapcut').is_disabled()

    # Now attach the already-in-stock video (reused_count=1, new_count=0 -> stock revision unchanged) and commit
    page.evaluate("async (paths) => await window.SunnySources.pickLocalPaths(paths)", [clip_path])
    page.wait_for_function("() => document.querySelectorAll('#swGrid .sw-card[data-sha]').length === 1", timeout=15000)
    page.click('[data-sw="submit"]')
    page.wait_for_selector('[data-sw="dialog-confirm"]', timeout=10000)
    page.click('[data-sw="dialog-confirm"]')
    page.wait_for_function(
        "() => (document.querySelector('#sourceWorkspaceRoot [data-sw-status]')?.textContent || '').includes('tận dụng 1 video có sẵn')",
        timeout=30000,
    )

    # Without reloading page, stale blocked quote must invalidate and re-preflight to 'available'
    page.wait_for_function("""(c) => {
        if (!window.SunnyWorkflow?.source) return false;
        const src = window.SunnyWorkflow.source({ content_id: c, has_audio: true });
        const btn = document.getElementById('btnBuildRealCapcut');
        return src.state === 'available' && btn && !btn.disabled;
    }""", arg=cid, timeout=15000)
    out["after_source"] = page.evaluate("""(c) => {
        return window.SunnyWorkflow.source({ content_id: c, has_audio: true });
    }""", cid)
    out["build_disabled_after"] = page.locator('#btnBuildRealCapcut').is_disabled()
    b.close()

print(json.dumps(out, ensure_ascii=False))
'''
            script_path = tmp_dir / "run_reuse_preflight_pw.py"
            script_path.write_text(script, encoding="utf-8")
            proc = subprocess.run(
                [pw_python, str(script_path), _HARNESS.base_url, cid, str(reusable_clip)],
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
            self.assertEqual(report["before_source"]["state"], "missing")
            self.assertTrue(report["build_disabled_before"])
            self.assertEqual(report["after_source"]["state"], "available")
            self.assertIn("1 video trong giỏ sẵn sàng", report["after_source"]["detail"])
            self.assertNotIn("0 video đúng phạm vi", report["after_source"]["detail"])
            self.assertFalse(report["build_disabled_after"])


if __name__ == "__main__":
    unittest.main()

