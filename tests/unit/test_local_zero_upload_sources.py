"""Tests for Phương án A: zero-upload local picker, preview, classification & single-pass NAS commit."""

from __future__ import annotations

import hashlib
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.e2e.helpers import SunnyE2EServerHarness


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


class TestLocalZeroUploadSources(unittest.TestCase):
    def test_pick_local_classify_segments_and_commit_zero_chunks(self) -> None:
        from tests.unit._helpers import write_pcm_wav

        with SunnyE2EServerHarness(client_timeout=30.0) as harness:
            harness.ensure_project_catalog()
            client = harness.client

            with tempfile.TemporaryDirectory(prefix="local_zero_up_") as tmp_str:
                tmp_dir = Path(tmp_str)
                voice_wav = write_pcm_wav(tmp_dir / "voice.wav", duration_sec=3.0)
                local_dir = tmp_dir / "shoot_broll"
                local_dir.mkdir()
                clip_a = local_dir / "clip_a.mp4"
                clip_b = local_dir / "clip_b.mp4"
                _make_mp4(clip_a, duration_s=4.0)
                _make_mp4(clip_b, duration_s=5.0)
                (local_dir / "ignored.sendanywhere").write_bytes(b"partial")

                # Seed SKU, variant, attribute, action & article
                st_sku, _, sku_res = client.post_json(
                    "/api/editor/quick-create-sku",
                    {
                        "project_root": str(harness.project_root),
                        "product_name": "Ngọc Băng Test",
                    },
                    headers={"Origin": harness.base_url},
                )
                self.assertEqual(st_sku, 200, sku_res)
                sku_id = sku_res["created_sku"]["sku_id"]

                st_var, _, var_res = client.post_json(
                    "/api/editor/sources/term",
                    {
                        "project_root": str(harness.project_root),
                        "kind": "variant",
                        "sku_id": sku_id,
                        "group": "",
                        "name": "Bản Tròn 12ly",
                        "expected_revision": 0,
                    },
                    headers={"Origin": harness.base_url},
                )
                self.assertEqual(st_var, 200, var_res)
                variant_id = var_res["record"]["id"]

                st_attr, _, _ = client.post_json(
                    "/api/editor/sources/term",
                    {
                        "project_root": str(harness.project_root),
                        "kind": "attribute",
                        "sku_id": "",
                        "group": "color",
                        "name": "Xanh băng",
                        "expected_revision": 0,
                    },
                    headers={"Origin": harness.base_url},
                )
                self.assertEqual(st_attr, 200)

                st_act, _, _ = client.post_json(
                    "/api/editor/sources/term",
                    {
                        "project_root": str(harness.project_root),
                        "kind": "action",
                        "sku_id": "",
                        "group": "",
                        "name": "Xoay cổ tay",
                        "expected_revision": 0,
                    },
                    headers={"Origin": harness.base_url},
                )
                self.assertEqual(st_act, 200)

                _, _, up = client.upload_file(voice_wav)
                st_sub, _, sub = client.post_json(
                    "/api/content/submit-single",
                    {
                        "project_root": str(harness.project_root),
                        "title": "Bài test local picker",
                        "script": "Vòng ngọc xanh băng xoay dưới nắng.",
                        "audio_path": up["staged_path"],
                    },
                )
                self.assertEqual(st_sub, 200, sub)
                cid = sub["result"]["content_id"]

                st_state, _, state_before = client.get_json(
                    "/api/state",
                    params={"project_root": str(harness.project_root), "auto_date": "0"},
                )
                self.assertEqual(st_state, 200)
                self.assertTrue(state_before["client_on_server"])
                pkt = next(p for p in state_before["contents"] if p["content_id"] == cid)

                # Verify folder collector ignores .sendanywhere junk and picks valid MP4s
                from core.jewelry.source_workspace import _collect_videos_in_folder

                collected = _collect_videos_in_folder(local_dir)
                self.assertEqual([p.name for p in collected], ["clip_a.mp4", "clip_b.mp4"])

                # 1. Scan local paths (0 bytes uploaded through browser)
                st_pick, _, pick_res = client.post_json(
                    "/api/editor/sources/pick-local",
                    {
                        "project_root": str(harness.project_root),
                        "mode": "files",
                        "paths": [str(clip_a), str(clip_b)],
                    },
                )
                self.assertEqual(st_pick, 200, pick_res)
                self.assertTrue(pick_res["ok"])
                self.assertFalse(pick_res["cancelled"])
                self.assertEqual(len(pick_res["items"]), 2)
                self.assertEqual(pick_res["new_count"], 2)
                self.assertEqual(pick_res["reused_count"], 0)

                item_a, item_b = pick_res["items"]
                sha_a = hashlib.sha256(clip_a.read_bytes()).hexdigest()
                sha_b = hashlib.sha256(clip_b.read_bytes()).hexdigest()
                self.assertEqual(item_a["sha256"], sha_a)
                self.assertEqual(item_b["sha256"], sha_b)
                self.assertTrue(item_a["local_ready"])
                self.assertFalse(item_a["existing"])
                self.assertEqual(item_a["width"], 360)
                self.assertEqual(item_a["height"], 640)
                self.assertGreater(item_a["duration_us"], 3_500_000)

                # 2. Local thumbnail & local media HTTP Range endpoints
                st_th, _, thumb_bytes = client.request(
                    "GET",
                    "/api/editor/sources/local-thumbnail",
                    params={
                        "project_root": str(harness.project_root),
                        "source_hash": sha_a,
                    },
                    as_raw=True,
                )
                self.assertEqual(st_th, 200)
                self.assertTrue(thumb_bytes.startswith(b"\x89PNG"))

                st_med, med_hdrs, med_bytes = client.request(
                    "GET",
                    "/api/editor/sources/local-media",
                    params={
                        "project_root": str(harness.project_root),
                        "source_hash": sha_a,
                    },
                    headers={"Range": "bytes=0-1023"},
                    as_raw=True,
                )
                self.assertEqual(st_med, 206)
                self.assertEqual(len(med_bytes), 1024)
                self.assertIn("bytes 0-1023/", med_hdrs.get("Content-Range", ""))

                # 3. Prepare with full segment + attribute classification -> local_staged == True immediately
                dur_a = item_a["duration_us"]
                mid_a = dur_a // 2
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
                                "file_name": "clip_a.mp4",
                                "size_bytes": clip_a.stat().st_size,
                                "expected_revision": 0,
                                "decision": "new",
                                "metadata": {
                                    "sku_id": sku_id,
                                    "variant_ids": [variant_id],
                                    "attributes": {"color": ["Xanh băng"]},
                                    "actions": ["Xoay cổ tay"],
                                    "segments": [
                                        {
                                            "start_us": 0,
                                            "end_us": mid_a,
                                            "variant_ids": [variant_id],
                                            "attributes": {"color": ["Xanh băng"]},
                                            "actions": [],
                                        },
                                        {
                                            "start_us": mid_a,
                                            "end_us": dur_a,
                                            "variant_ids": [],
                                            "attributes": {},
                                            "actions": ["Xoay cổ tay"],
                                        },
                                    ],
                                    "note": "Clip phân đoạn local",
                                },
                                "confirm_update": False,
                            },
                            {
                                "sha256": sha_b,
                                "file_name": "clip_b.mp4",
                                "size_bytes": clip_b.stat().st_size,
                                "expected_revision": 0,
                                "decision": "new",
                                "metadata": {
                                    "sku_id": sku_id,
                                    "variant_ids": [],
                                    "attributes": {"color": ["Xanh băng"]},
                                    "actions": ["Xoay cổ tay"],
                                    "segments": [],
                                    "note": "",
                                },
                                "confirm_update": False,
                            },
                        ],
                    },
                )
                self.assertEqual(st_prep, 200, prep)
                for f_row in prep["files"]:
                    self.assertTrue(f_row["local_staged"], f"Expected local_staged=True for {f_row!r}")
                    self.assertEqual(f_row["received"], f_row["size_bytes"])

                # Confirm NO .part files were created anywhere in source_imports
                import_parts = list((harness.store_root / "source_imports").rglob("*.part"))
                self.assertEqual(import_parts, [], f"Unexpected .part files: {import_parts}")

                # 4. Commit directly without ANY /chunk upload calls
                st_com, _, com = client.post_json(
                    "/api/editor/sources/commit",
                    {
                        "project_root": str(harness.project_root),
                        "import_id": prep["id"],
                    },
                )
                self.assertEqual(st_com, 200, com)

                deadline = time.monotonic() + 20.0
                imp_state = com
                while imp_state["status"] == "committing" and time.monotonic() < deadline:
                    time.sleep(0.1)
                    _, _, imp_state = client.get_json(
                        "/api/editor/sources/import",
                        params={
                            "project_root": str(harness.project_root),
                            "import_id": prep["id"],
                        },
                    )
                self.assertEqual(imp_state["status"], "committed", imp_state)
                self.assertEqual(imp_state["result"]["new_count"], 2)
                for ft in imp_state["timings"]["files"]:
                    self.assertTrue(ft["local_zero_upload"], ft)

                # Verify NAS asset paths, SHA-256 integrity, saved classification & file_stamp
                target_a = harness.project_root / "01_NGUỒN" / "BROLL" / "_ASSETS" / sha_a[:2] / f"{sha_a}.mp4"
                target_b = harness.project_root / "01_NGUỒN" / "BROLL" / "_ASSETS" / sha_b[:2] / f"{sha_b}.mp4"
                self.assertTrue(target_a.is_file())
                self.assertTrue(target_b.is_file())
                self.assertEqual(hashlib.sha256(target_a.read_bytes()).hexdigest(), sha_a)
                self.assertEqual(hashlib.sha256(target_b.read_bytes()).hexdigest(), sha_b)

                # 5. Re-scanning clip_a now recognizes catalog classification
                st_rescan, _, rescan = client.post_json(
                    "/api/editor/sources/pick-local",
                    {
                        "project_root": str(harness.project_root),
                        "mode": "files",
                        "paths": [str(clip_a)],
                    },
                )
                self.assertEqual(st_rescan, 200, rescan)
                self.assertEqual(rescan["reused_count"], 1)
                self.assertTrue(rescan["items"][0]["existing"])
                self.assertEqual(rescan["items"][0]["state"], "confirmed")
                self.assertEqual(len(rescan["items"][0]["metadata"]["segments"]), 2)
                self.assertEqual(rescan["items"][0]["metadata"]["attributes"]["color"], ["Xanh băng"])

                # 6. Verify non-local client receives 403 on all local endpoints
                with mock.patch("core.jewelry.source_workspace._is_local_client", return_value=False):
                    st_403_p, _, _ = client.post_json(
                        "/api/editor/sources/pick-local",
                        {"project_root": str(harness.project_root), "paths": [str(clip_a)]},
                    )
                    self.assertEqual(st_403_p, 403)
                    st_403_t, _, _ = client.request(
                        "GET",
                        "/api/editor/sources/local-thumbnail",
                        params={"project_root": str(harness.project_root), "source_hash": sha_a},
                        as_raw=True,
                    )
                    self.assertEqual(st_403_t, 403)
                    st_403_m, _, _ = client.request(
                        "GET",
                        "/api/editor/sources/local-media",
                        params={"project_root": str(harness.project_root), "source_hash": sha_a},
                        as_raw=True,
                    )
                    self.assertEqual(st_403_m, 403)

    def test_vietnamese_folder_expansion_and_dialog_timeout_error_clean(self) -> None:
        from core.jewelry import win_dialog

        with SunnyE2EServerHarness(client_timeout=30.0) as harness:
            harness.ensure_project_catalog()
            client = harness.client

            with tempfile.TemporaryDirectory(prefix="vn_dir_up_") as tmp_str:
                tmp_dir = Path(tmp_str)
                vn_dir = tmp_dir / "Thư mục Ngọc Băng"
                vn_dir.mkdir()
                clip_vn = vn_dir / "cảnh_đầu.mp4"
                clip_single = tmp_dir / "clip_lẻ.mp4"
                _make_mp4(clip_vn, duration_s=3.2)
                _make_mp4(clip_single, duration_s=3.4)

                # Mixed folder path + Copy-as-path quoted file + Vietnamese diacritics
                st_pick, _, pick_res = client.post_json(
                    "/api/editor/sources/pick-local",
                    {
                        "project_root": str(harness.project_root),
                        "mode": "files",
                        "paths": [str(vn_dir), f'"{clip_single}"'],
                    },
                )
                self.assertEqual(st_pick, 200, pick_res)
                self.assertEqual([i["file_name"] for i in pick_res["items"]], ["cảnh_đầu.mp4", "clip_lẻ.mp4"])

                # Browse-local API lists drives, bookmarks, breadcrumbs, subfolders & videos (ignoring junk)
                (tmp_dir / "ignored_part.sendanywhere").write_bytes(b"tmp")
                st_br, _, br_res = client.get_json(
                    "/api/editor/sources/browse-local",
                    params={"project_root": str(harness.project_root), "dir": str(tmp_dir)},
                )
                self.assertEqual(st_br, 200, br_res)
                self.assertTrue(br_res["ok"])
                self.assertGreaterEqual(len(br_res["drives"]), 1)
                self.assertIn("Thư mục Ngọc Băng", [f["name"] for f in br_res["folders"]])
                self.assertEqual([v["name"] for v in br_res["videos"]], ["clip_lẻ.mp4"])
                with mock.patch("core.jewelry.source_workspace._is_local_client", return_value=False):
                    st_br_403, _, _ = client.get_json(
                        "/api/editor/sources/browse-local",
                        params={"project_root": str(harness.project_root), "dir": str(tmp_dir)},
                    )
                    self.assertEqual(st_br_403, 403)

                # Non-default isolated desktop fails fast without hanging OS dialog
                with mock.patch.object(win_dialog, "is_interactive_default_desktop", return_value=False):
                    st_iso, _, iso_res = client.post_json(
                        "/api/editor/sources/pick-local",
                        {"project_root": str(harness.project_root), "mode": "files"},
                    )
                    self.assertEqual(st_iso, 400, iso_res)
                    self.assertIn("isolated desktop", iso_res["error"])

                # Simulate TimeoutExpired in win_dialog -> must return clean Vietnamese 400 (no raw Command [...])
                fake_proc = mock.MagicMock()
                fake_proc.communicate.side_effect = subprocess.TimeoutExpired(
                    cmd=["python", "-m", "core.jewelry.win_dialog"], timeout=600
                )
                with (
                    mock.patch.object(win_dialog, "is_interactive_default_desktop", return_value=True),
                    mock.patch.object(win_dialog.subprocess, "Popen", return_value=fake_proc),
                ):
                    st_to, _, to_res = client.post_json(
                        "/api/editor/sources/pick-local",
                        {"project_root": str(harness.project_root), "mode": "files"},
                    )
                self.assertEqual(st_to, 400, to_res)
                self.assertIn("Dán đường dẫn", to_res["error"])
                self.assertNotIn("Command '[", to_res["error"])
                fake_proc.kill.assert_called_once()

    def test_resolve_local_64kb_fingerprint_and_collision_safety(self) -> None:
        from core.jewelry.source_workspace import _sample_head_tail_hash

        with SunnyE2EServerHarness(client_timeout=30.0) as harness:
            harness.ensure_project_catalog()
            client = harness.client

            with tempfile.TemporaryDirectory(prefix="resolve_64k_") as tmp_str:
                tmp_dir = Path(tmp_str)
                dir_a = tmp_dir / "folder_a"
                dir_b = tmp_dir / "folder_b"
                dir_a.mkdir()
                dir_b.mkdir()

                clip_a = dir_a / "same_name.mp4"
                clip_b = dir_b / "same_name.mp4"
                clip_extra = dir_b / "sibling_clip.mp4"
                _make_mp4(clip_a, duration_s=3.1)
                _make_mp4(clip_b, duration_s=4.3)
                _make_mp4(clip_extra, duration_s=3.5)

                # Verify 64KB sample hash distinguishes different clips reliably
                sample_b = _sample_head_tail_hash(clip_b)
                sample_extra = _sample_head_tail_hash(clip_extra)
                fake_missing_hash = "0" * 64

                st_res, _, res = client.post_json(
                    "/api/editor/sources/resolve-local",
                    {
                        "project_root": str(harness.project_root),
                        "search_roots": [str(dir_a), str(dir_b)],
                        "files": [
                            {
                                "name": clip_b.name,
                                "size_bytes": clip_b.stat().st_size,
                                "sample_hash": sample_b,
                            },
                            {
                                "name": clip_extra.name,
                                "size_bytes": clip_extra.stat().st_size,
                                "sample_hash": sample_extra,
                            },
                            {
                                "name": "not_on_server.mp4",
                                "size_bytes": 12345,
                                "sample_hash": fake_missing_hash,
                            },
                        ],
                    },
                )
                self.assertEqual(st_res, 200, res)
                self.assertTrue(res["ok"])
                self.assertEqual(res["matched_count"], 2)
                self.assertEqual(res["unmatched_indices"], [2])
                self.assertEqual(len(res["items"]), 2)
                sha_b = hashlib.sha256(clip_b.read_bytes()).hexdigest()
                sha_extra = hashlib.sha256(clip_extra.read_bytes()).hexdigest()
                self.assertEqual([i["sha256"] for i in res["items"]], [sha_b, sha_extra])
                self.assertTrue(all(i["local_ready"] for i in res["items"]))

                with mock.patch("core.jewelry.source_workspace._is_local_client", return_value=False):
                    st_403, _, _ = client.post_json(
                        "/api/editor/sources/resolve-local",
                        {
                            "project_root": str(harness.project_root),
                            "files": [{"name": "a.mp4", "size_bytes": 100, "sample_hash": fake_missing_hash}],
                        },
                    )
                    self.assertEqual(st_403, 403)


if __name__ == "__main__":
    unittest.main()

