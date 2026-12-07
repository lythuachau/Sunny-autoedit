"""Tests for redesigned Swap Video Modal (NAS + PC Folders), lightweight GIF previews, and CapCut material writeback."""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from tests.e2e.helpers import SunnyE2EServerHarness, UIAuditHelper
from tests.unit._helpers import make_minimal_capcut_draft, make_synthetic_mp4, write_pcm_wav


class TestSwapVideoGifAndSave(unittest.TestCase):
    def test_preview_gif_nas_and_local_endpoints_lightweight_and_cached(self) -> None:
        with SunnyE2EServerHarness(client_timeout=30.0) as harness:
            harness.ensure_project_catalog()
            client = harness.client

            with tempfile.TemporaryDirectory(prefix="swap_gif_unit_") as tmp_str:
                tmp_dir = Path(tmp_str)
                voice_wav = write_pcm_wav(tmp_dir / "voice.wav", duration_sec=3.0)
                nas_clip = tmp_dir / "nas_clip_a.mp4"
                pc_clip = tmp_dir / "pc_clip_b.mp4"
                make_synthetic_mp4(nas_clip, width=540, height=960, duration_sec=3.8, color="0x1d4ed8")
                make_synthetic_mp4(pc_clip, width=540, height=960, duration_sec=3.1, color="0xbe123c")

                st_sku, _, sku_res = client.post_json(
                    "/api/editor/quick-create-sku",
                    {"project_root": str(harness.project_root), "product_name": "Ngọc Swap GIF Test"},
                    headers={"Origin": harness.base_url},
                )
                self.assertEqual(st_sku, 200, sku_res)
                sku_id = sku_res["created_sku"]["sku_id"]

                _, _, up = client.upload_file(voice_wav)
                st_sub, _, sub = client.post_json(
                    "/api/content/submit-single",
                    {
                        "project_root": str(harness.project_root),
                        "title": "Bài Test Preview GIF",
                        "script": "Vòng ngọc kiểm tra GIF.",
                        "audio_path": up["staged_path"],
                    },
                )
                self.assertEqual(st_sub, 200, sub)
                cid = sub["result"]["content_id"]

                st_state, _, state_res = client.get_json(
                    "/api/state",
                    params={"project_root": str(harness.project_root), "auto_date": "0"},
                )
                self.assertEqual(st_state, 200)
                pkt = next(p for p in state_res["contents"] if p["content_id"] == cid)

                st_pick, _, pick_res = client.post_json(
                    "/api/editor/sources/pick-local",
                    {"project_root": str(harness.project_root), "mode": "files", "paths": [str(nas_clip)]},
                )
                self.assertEqual(st_pick, 200, pick_res)
                sha_a = pick_res["items"][0]["sha256"]
                self.assertIn("preview_gif_url", pick_res["items"][0])

                st_prep, _, prep = client.post_json(
                    "/api/editor/sources/prepare",
                    {
                        "project_root": str(harness.project_root),
                        "content_id": cid,
                        "script_hash": pkt["script_hash"],
                        "primary_sku_id": sku_id,
                        "expected_intent_revision": 0,
                        "expected_links_revision": 0,
                        "confirmed": True,
                        "items": [
                            {
                                "sha256": sha_a,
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

                # 1. Verify /api/state exposes preview_gif_url & editor-local path
                st_after, _, state_after = client.get_json(
                    "/api/state",
                    params={"project_root": str(harness.project_root), "auto_date": "0"},
                )
                self.assertEqual(st_after, 200)
                view_item = next(
                    i for i in state_after["source_workspace"]["items"] if i["sha256"] == sha_a
                )
                self.assertIn("/api/editor/sources/preview-gif?", view_item["preview_gif_url"])
                self.assertTrue(Path(view_item["path"]).is_file())

                # 2. Verify NAS preview GIF (lightweight, GIF8 magic, cached)
                st_g1, hdr1, gif1 = client.request(
                    "GET",
                    "/api/editor/sources/preview-gif",
                    params={"project_root": str(harness.project_root), "source_hash": sha_a},
                    as_raw=True,
                )
                self.assertEqual(st_g1, 200)
                self.assertEqual(hdr1.get("Content-Type"), "image/gif")
                self.assertTrue(gif1.startswith(b"GIF8"), f"Expected GIF header, got {gif1[:16]!r}")
                self.assertLess(len(gif1), 250_000, f"Preview GIF too heavy: {len(gif1)} bytes")

                st_g2, _, gif2 = client.request(
                    "GET",
                    "/api/editor/sources/preview-gif",
                    params={"project_root": str(harness.project_root), "source_hash": sha_a},
                    as_raw=True,
                )
                self.assertEqual(st_g2, 200)
                self.assertEqual(gif1, gif2)

                # 3. Verify browse-local returns preview_gif_url and local-preview-gif serves GIF directly
                st_br, _, br_res = client.post_json(
                    "/api/editor/sources/browse-local",
                    {"project_root": str(harness.project_root), "dir": str(tmp_dir)},
                )
                self.assertEqual(st_br, 200, br_res)
                pc_entry = next(v for v in br_res["videos"] if v["name"] == pc_clip.name)
                self.assertIn("/api/editor/sources/local-preview-gif?", pc_entry["preview_gif_url"])

                st_lg, lg_hdr, lg_bytes = client.request(
                    "GET",
                    "/api/editor/sources/local-preview-gif",
                    params={"project_root": str(harness.project_root), "path": str(pc_clip)},
                    as_raw=True,
                )
                self.assertEqual(st_lg, 200)
                self.assertEqual(lg_hdr.get("Content-Type"), "image/gif")
                self.assertTrue(lg_bytes.startswith(b"GIF8"))
                self.assertLess(len(lg_bytes), 250_000)

                # 4. Reject non-video file on local-preview-gif
                st_bad, _, _ = client.request(
                    "GET",
                    "/api/editor/sources/local-preview-gif",
                    params={"project_root": str(harness.project_root), "path": str(voice_wav)},
                    as_raw=True,
                )
                self.assertEqual(st_bad, 404)

    def test_workbench_swap_existing_video_segment_updates_material_on_save(self) -> None:
        from core.jewelry.capcut_workbench import capcut_to_workbench, workbench_to_capcut

        with tempfile.TemporaryDirectory(prefix="swap_writeback_") as tmp_str:
            root = Path(tmp_str)
            clip_old = root / "old_broll.mp4"
            clip_new = root / "new_broll.mp4"
            make_synthetic_mp4(clip_old, width=540, height=960, duration_sec=6.0, color="0x0f766e")
            make_synthetic_mp4(clip_new, width=540, height=960, duration_sec=3.0, color="0xd97706")

            draft_dir = make_minimal_capcut_draft(root / "S_swap_test", name="S_swap_test", duration_us=2_000_000)
            content_path = draft_dir / "draft_content.json"
            native = json.loads(content_path.read_text(encoding="utf-8"))
            old_mid = "MAT_OLD_001"
            native["materials"]["videos"] = [
                {
                    "id": old_mid,
                    "material_id": old_mid,
                    "path": str(clip_old),
                    "material_name": clip_old.name,
                    "duration": 6_000_000,
                    "width": 540,
                    "height": 960,
                    "type": "video",
                }
            ]
            native["tracks"][0]["segments"] = [
                {
                    "id": "seg_v_1",
                    "material_id": old_mid,
                    "target_timerange": {"start": 0, "duration": 2_000_000},
                    "source_timerange": {"start": 3_500_000, "duration": 2_000_000},
                    "speed": 1.0,
                    "volume": 1.0,
                    "visible": True,
                    "clip": {
                        "alpha": 1.0,
                        "flip": {"horizontal": False, "vertical": False},
                        "rotation": 0.0,
                        "scale": {"x": 1.0, "y": 1.0},
                        "transform": {"x": 0.0, "y": 0.0},
                    },
                    "extra_material_refs": [],
                }
            ]
            content_path.write_text(json.dumps(native, ensure_ascii=False), encoding="utf-8")

            wb = capcut_to_workbench(
                draft_key="local::S_swap_test",
                draft_dir=draft_dir,
                native=native,
                meta={},
                source_kind="local_capcut",
                title="Swap Unit",
            )
            wb_seg = wb["tracks"][0]["segments"][0]
            self.assertEqual(wb_seg["source_path"], str(clip_old))

            # Swap existing segment to clip_new (shorter than old in_point=3.5s)
            wb_seg["name"] = clip_new.name
            wb_seg["path"] = str(clip_new)
            wb_seg["source_path"] = str(clip_new)
            wb_seg["material_id"] = ""

            patched = workbench_to_capcut(native, wb)
            out_seg = patched["tracks"][0]["segments"][0]
            new_mid = out_seg["material_id"]
            self.assertNotEqual(new_mid, old_mid, "Swapped video must get a new material_id")
            vmat = next(m for m in patched["materials"]["videos"] if m["id"] == new_mid)
            self.assertEqual(Path(vmat["path"]).resolve(), clip_new.resolve())
            self.assertLessEqual(
                out_seg["source_timerange"]["start"] + out_seg["source_timerange"]["duration"],
                vmat["duration"],
                "Swapped source_timerange must clamp inside new shorter clip duration",
            )

    def test_playwright_swap_video_modal_nas_and_pc_gif_save_flow(self) -> None:
        pw_python = UIAuditHelper.find_playwright_python()
        if not pw_python:
            self.skipTest("Playwright Python unavailable")

        with SunnyE2EServerHarness(client_timeout=30.0) as harness:
            harness.ensure_project_catalog()
            client = harness.client

            with tempfile.TemporaryDirectory(prefix="swap_modal_e2e_") as tmp_str:
                tmp_dir = Path(tmp_str)
                nas_clip = tmp_dir / "nas_broll_seed.mp4"
                pc_swap_clip = tmp_dir / "pc_swap_target.mp4"
                voice_wav = write_pcm_wav(tmp_dir / "voice.wav", duration_sec=3.0)
                make_synthetic_mp4(nas_clip, width=540, height=960, duration_sec=4.2, color="0x059669")
                make_synthetic_mp4(pc_swap_clip, width=540, height=960, duration_sec=3.5, color="0x7c3aed")

                # Commit nas_clip to NAS stock so NAS tab shows a real item with preview_gif_url
                st_sku, _, sku_res = client.post_json(
                    "/api/editor/quick-create-sku",
                    {"project_root": str(harness.project_root), "product_name": "Ngọc Modal E2E"},
                    headers={"Origin": harness.base_url},
                )
                self.assertEqual(st_sku, 200, sku_res)
                sku_id = sku_res["created_sku"]["sku_id"]

                _, _, up = client.upload_file(voice_wav)
                st_sub, _, sub = client.post_json(
                    "/api/content/submit-single",
                    {
                        "project_root": str(harness.project_root),
                        "title": "Bài Modal Đổi Video",
                        "script": "Kiểm tra modal đổi video.",
                        "audio_path": up["staged_path"],
                    },
                )
                self.assertEqual(st_sub, 200, sub)
                cid = sub["result"]["content_id"]
                _, _, state_res = client.get_json(
                    "/api/state",
                    params={"project_root": str(harness.project_root), "auto_date": "0"},
                )
                pkt = next(p for p in state_res["contents"] if p["content_id"] == cid)

                _, _, pick_nas = client.post_json(
                    "/api/editor/sources/pick-local",
                    {"project_root": str(harness.project_root), "mode": "files", "paths": [str(nas_clip)]},
                )
                sha_nas = pick_nas["items"][0]["sha256"]
                _, _, prep = client.post_json(
                    "/api/editor/sources/prepare",
                    {
                        "project_root": str(harness.project_root),
                        "content_id": cid,
                        "script_hash": pkt["script_hash"],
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
                _, _, com = client.post_json(
                    "/api/editor/sources/commit",
                    {"project_root": str(harness.project_root), "import_id": prep["id"]},
                )
                while com["status"] == "committing":
                    time.sleep(0.1)
                    _, _, com = client.get_json(
                        "/api/editor/sources/import",
                        params={"project_root": str(harness.project_root), "import_id": prep["id"]},
                    )
                self.assertEqual(com["status"], "committed")

                # Create a CapCut draft in isolated harness.drafts_dir and pin it as an external draft
                ext_dir = make_minimal_capcut_draft(
                    harness.drafts_dir / "S_e2e_swap_draft",
                    name="Draft Đổi Video E2E",
                    duration_us=2_000_000,
                )
                ext_content_path = ext_dir / "draft_content.json"
                ext_native = json.loads(ext_content_path.read_text(encoding="utf-8"))
                ext_native["materials"]["videos"] = [
                    {
                        "id": "MAT_EXT_OLD",
                        "material_id": "MAT_EXT_OLD",
                        "path": str(nas_clip),
                        "material_name": nas_clip.name,
                        "duration": 4_200_000,
                        "width": 540,
                        "height": 960,
                        "type": "video",
                    }
                ]
                ext_native["tracks"][0]["segments"] = [
                    {
                        "id": "seg_ext_v1",
                        "material_id": "MAT_EXT_OLD",
                        "target_timerange": {"start": 0, "duration": 2_000_000},
                        "source_timerange": {"start": 0, "duration": 2_000_000},
                        "speed": 1.0,
                        "volume": 1.0,
                        "visible": True,
                        "clip": {
                            "alpha": 1.0,
                            "flip": {"horizontal": False, "vertical": False},
                            "rotation": 0.0,
                            "scale": {"x": 1.0, "y": 1.0},
                            "transform": {"x": 0.0, "y": 0.0},
                        },
                        "extra_material_refs": [],
                    }
                ]
                raw_ext = json.dumps(ext_native, ensure_ascii=False)
                ext_content_path.write_text(raw_ext, encoding="utf-8")
                (ext_dir / "Timelines" / "11111111-1111-4111-8111-111111111111" / "draft_content.json").write_text(
                    raw_ext, encoding="utf-8"
                )

                st_ext, _, ext_res = client.post_json(
                    "/api/editor/workbench/open-external",
                    {"path": str(ext_dir)},
                )
                self.assertEqual(st_ext, 200, ext_res)
                draft_key = ext_res["draft"]["job_id"]

                script = r'''
import json, sys
from playwright.sync_api import sync_playwright

base_url, draft_key, pc_dir, pc_clip_path, pc_clip_name = sys.argv[1:6]
out = {"errors": []}

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: out["errors"].append(f"pageerror: {e}"))
    page.on("response", lambda r: out["errors"].append(f"http {r.status}: {r.url}") if r.status >= 400 else None)

    page.goto(base_url + "/editor", wait_until="load", timeout=30000)
    page.wait_for_function("() => !!window.SunnyEmbeddedTimeline", timeout=15000)
    page.click('#modeTab_timeline')
    page.wait_for_function("() => document.getElementById('modePane_timeline') && !document.getElementById('modePane_timeline').hidden", timeout=10000)
    page.evaluate("async (dk) => { await window.SunnyEmbeddedTimeline.loadFromServer(); await window.SunnyEmbeddedTimeline.selectDraft(dk); }", draft_key)
    page.wait_for_function("(dk) => (document.querySelector('#embTlDraftSelector .emb-tl-draft-chip.is-active')?.dataset.draftKey || '') === dk", arg=draft_key, timeout=15000)

    # Select first video segment via direct click on .emb-tl-seg
    page.wait_for_selector('.emb-tl-seg[data-id="seg_ext_v1"]', timeout=10000)
    page.click('.emb-tl-seg[data-id="seg_ext_v1"]')
    swap_btn = page.locator('#ccWbInspectorBody button:has-text("Đổi video")')
    swap_btn.wait_for(state="visible", timeout=10000)
    swap_btn.click()

    # Verify centered modal opens and NAS GIF card loads
    modal = page.locator('#ccWbSwapVideoModal .cc-swap-modal')
    try:
        modal.wait_for(state="visible", timeout=6000)
    except Exception as exc:
        diag = page.evaluate("""() => {
            const m = document.getElementById('ccWbSwapVideoModal');
            return {
                errors: undefined,
                modalExists: !!m,
                modalHidden: m?.hidden,
                modalHtmlLen: m?.innerHTML?.length || 0,
                modalClass: m?.className || '',
                hasFn: typeof window.SunnyEmbeddedTimeline?.openVideoSwapModal,
                hasOpenSwap: typeof window.SunnyEmbeddedTimeline?.openSwapCatalog,
                btnOnclick: document.querySelector('#ccWbInspectorBody button')?.getAttribute('onclick') || '',
                btnAll: [...document.querySelectorAll('#ccWbInspectorBody button')].map(b => ({text: b.textContent, onclick: b.getAttribute('onclick')})),
                activeDraft: window.SunnyEmbeddedTimeline?._debugState?.() || null
            };
        }""")
        raise RuntimeError(f"Modal wait failed: {exc}; diag={json.dumps(diag, ensure_ascii=False)}; errors={out['errors']}")
    box = modal.bounding_box()
    out["modal_box"] = box
    out["modal_in_viewport"] = bool(box and box["y"] >= 0 and box["y"] + box["height"] <= 905 and box["width"] > 600)

    page.wait_for_function("() => [...document.querySelectorAll('#ccWbSwapVideoModal .cc-swap-gif')].some(img => img.complete && img.naturalWidth > 0)", timeout=20000)
    out["nas_gif_src"] = page.get_attribute('#ccWbSwapVideoModal .cc-swap-gif', 'src') or ''

    # Switch to PC Folder tab, load temp PC directory, confirm GIF loads, and swap to pc_swap_target.mp4
    page.click('#ccWbSwapVideoModal [data-swap-tab="pc"]')
    page.wait_for_selector('#ccSwapPcPathInput', timeout=10000)
    page.evaluate("async (d) => await window.SunnyEmbeddedTimeline.loadSwapPcDir(d)", pc_dir)
    page.wait_for_selector(f'#ccWbSwapVideoModal [data-swap-pc-video]', timeout=15000)
    page.wait_for_function("() => [...document.querySelectorAll('#ccWbSwapVideoModal .cc-swap-gif')].some(img => img.complete && img.naturalWidth > 0)", timeout=20000)
    out["pc_gif_src"] = page.get_attribute('#ccWbSwapVideoModal .cc-swap-gif', 'src') or ''

    page.locator(f'#ccWbSwapVideoModal [data-swap-pc-video]', has_text=pc_clip_name).click()
    page.wait_for_function("() => document.getElementById('ccWbSwapVideoModal')?.hidden === true", timeout=15000)

    # Verify preview/segment state updated immediately & click Save to persist draft_content.json
    out["seg_after_swap"] = page.evaluate("""() => {
        const seg = document.querySelector('.emb-tl-seg[data-id="seg_ext_v1"]');
        return { text: seg?.innerText || '' };
    }""")
    with page.expect_response(lambda r: "/api/editor/workbench/save" in r.url, timeout=15000) as save_info:
        page.click('#ccWbSaveDraftBtn')
    out["save_status"] = save_info.value.status
    b.close()

print(json.dumps(out, ensure_ascii=False))
'''
                script_path = tmp_dir / "run_swap_modal_pw.py"
                script_path.write_text(script, encoding="utf-8")
                proc = subprocess.run(
                    [
                        pw_python,
                        str(script_path),
                        harness.base_url,
                        draft_key,
                        str(tmp_dir),
                        str(pc_swap_clip),
                        pc_swap_clip.name,
                    ],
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
                self.assertTrue(report["modal_in_viewport"], f"Modal not centered: {report!r}")
                self.assertIn("/api/editor/sources/preview-gif", report["nas_gif_src"])
                self.assertIn("/api/editor/sources/local-preview-gif", report["pc_gif_src"])
                self.assertEqual(report["save_status"], 200)

                # Inspect saved CapCut draft_content.json on working dir (clone/working copy)
                _, _, saved_draft = client.get_json(
                    "/api/editor/workbench/draft",
                    params={"draft_key": draft_key, "project_root": str(harness.project_root)},
                )
                seg_saved = saved_draft["draft"]["tracks"][0]["segments"][0]
                self.assertEqual(Path(seg_saved["source_path"]).resolve(), pc_swap_clip.resolve())
                self.assertIn("/api/editor/workbench/media?", seg_saved["media_url"])


if __name__ == "__main__":
    unittest.main()

