from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from uuid import uuid4

from tests.unit._helpers import init_temp_project_t, make_minimal_capcut_draft, write_pcm_wav


class TestM2WorkbenchAndSmbCache(unittest.TestCase):
    def test_discover_entries_batches_requests_dedups_delivery_and_invalidates(self) -> None:
        from core.jewelry.capcut_workbench import CapCutWorkbenchService
        from core.jewelry.jobs import JewelryJobs
        from core.jewelry.models import JewelryRequest
        from core.jewelry.project import ContentSubmission

        with tempfile.TemporaryDirectory(prefix="unit_wb_") as tmp:
            root = Path(tmp)
            store = root / "store"
            store.mkdir()
            proj = init_temp_project_t(root / "project_t")
            voice_src = write_pcm_wav(root / "v.wav", duration_sec=2.0)
            pkt = proj.submit_content(
                str(voice_src),
                ContentSubmission(
                    production_date=date(2026, 11, 19),
                    script="Vòng ngọc cẩm thạch đẹp.",
                    submitted_by="Tester",
                    title="Clip Dedup",
                ),
            )

            jobs_mgr = JewelryJobs(store)
            req = JewelryRequest(
                voice_dir=str(proj.voice),
                broll_dir=str(proj.broll),
                output_dir=str(proj.delivery / "2026-11-19"),
                script_mode="package",
                project_root=str(proj.root),
                production_date="2026-11-19",
                content_ids=[pkt["content_id"]],
                music_mode="none",
            )
            batch = jobs_mgr.create(req, replace_completed=True)
            job_id = batch["jobs"][0]["job_id"]
            job = jobs_mgr.get(job_id)

            draft_name = f"S_{job_id[:12]}"
            local_draft = make_minimal_capcut_draft(root / "local_drafts" / draft_name, name=draft_name)
            nas_draft = make_minimal_capcut_draft(proj.delivery / "2026-11-19" / draft_name, name=draft_name)
            jobs_mgr._update(
                job,
                "pc_review",
                "ready",
                project_path=str(nas_draft),
                working_project_path=str(nas_draft),
                verification={
                    "local_draft_path": str(local_draft),
                    "nas_draft_path": str(nas_draft),
                    "title": "Clip Dedup",
                },
            )

            studio = SimpleNamespace(
                store_root=store,
                default_project_root=str(proj.root),
                jobs=jobs_mgr,
                runtime_identity={},
                mode="editor-local",
            )
            svc = CapCutWorkbenchService(studio)

            # Assert jobs_mgr.request() is NOT called N times (batched via list_with_requests)
            orig_request = jobs_mgr.request
            req_calls = 0

            def counting_request(*args, **kwargs):
                nonlocal req_calls
                req_calls += 1
                return orig_request(*args, **kwargs)

            with mock.patch.object(jobs_mgr, "request", side_effect=counting_request):
                entries = svc._discover_entries(str(proj.root), "2026-11-19")

            self.assertEqual(req_calls, 0, "Discovery should use list_with_requests without per-job request() calls")
            self.assertEqual(len(entries), 1, f"Local + NAS delivery must deduplicate to 1 entry, got {len(entries)}")
            self.assertEqual(entries[0]["job_id"], job_id)

            # Exact list_drafts() schema and future date empty behavior
            listed = svc.list_drafts(str(proj.root), "2026-11-19")
            for key in ("ok", "date", "scope", "summary_only", "capcut_drafts_dir", "lyra_available", "drafts"):
                self.assertIn(key, listed)
            self.assertEqual(len(listed["drafts"]), 1)

            empty_future = svc.list_drafts(str(proj.root), "2099-01-01")
            self.assertTrue(empty_future["ok"])
            self.assertEqual(empty_future["drafts"], [])

            # Cache hit check + write invalidation via open_external_draft / unpin_external_draft
            ext_draft = make_minimal_capcut_draft(root / "external_clip", name="ExtClip")
            svc.open_external_draft(str(ext_draft))
            listed_after_pin = svc.list_drafts(str(proj.root), "2026-11-19")
            self.assertEqual(len(listed_after_pin["drafts"]), 2)
            ext_key = next(d["draft_key"] for d in listed_after_pin["drafts"] if d["is_external"])
            svc.unpin_external_draft(ext_key)
            listed_after_unpin = svc.list_drafts(str(proj.root), "2026-11-19")
            self.assertEqual(len(listed_after_unpin["drafts"]), 1)

    def test_smb_dir_cache_ttl_and_write_invalidation(self) -> None:
        from core.jewelry.project import ContentSubmission, invalidate_project_smb_cache

        with tempfile.TemporaryDirectory(prefix="unit_smb_cache_") as tmp:
            root = Path(tmp)
            proj = init_temp_project_t(root / "project_t")
            invalidate_project_smb_cache()

            voice1 = write_pcm_wav(root / "v1.wav", duration_sec=2.0)
            proj.submit_content(
                str(voice1),
                ContentSubmission(
                    production_date=date(2026, 11, 19),
                    script="Bài số 1.",
                    submitted_by="Tester",
                    title="Bai 1",
                ),
            )
            first = proj.contents("2026-11-19")
            self.assertEqual(len(first), 1)
            # Mutate returned list in-place; defensive copy must protect cache
            first[0]["title"] = "MUTATED_BY_CALLER"

            # Second call hits cache and must NOT see caller mutation
            with mock.patch.object(
                Path,
                "glob",
                side_effect=AssertionError("Second contents() call should hit SMB cache"),
            ):
                second = proj.contents("2026-11-19")
            self.assertEqual(len(second), 1)
            self.assertEqual(second[0]["title"], "Bai 1")

            # Write immediately invalidates contents cache
            voice2 = write_pcm_wav(root / "v2.wav", duration_sec=2.0)
            proj.submit_content(
                str(voice2),
                ContentSubmission(
                    production_date=date(2026, 11, 19),
                    script="Bài số 2.",
                    submitted_by="Tester",
                    title="Bai 2",
                ),
            )
            third = proj.contents("2026-11-19")
            self.assertEqual(len(third), 2)

            # SKU cache & invalidation on add_sku
            skus_1 = proj.skus()
            self.assertEqual(skus_1, [])
            proj.add_sku("Nhan Kim Cuong", "ID_09")
            skus_2 = proj.skus()
            self.assertEqual(len(skus_2), 1)
            self.assertEqual(skus_2[0]["sku_id"], "ID_09")

    def test_studio_capcut_workbench_invalidation_wiring_and_partial_build_finally(self) -> None:
        import os
        from core.jewelry import capcut_workbench_http
        from core.jewelry.project import ContentSubmission
        from core.jewelry.web_studio import StudioWebServer

        with (
            tempfile.TemporaryDirectory(prefix="unit_studio_wb_wire_") as tmp,
            mock.patch.dict(os.environ, {"SUNNY_STUDIO_MODE": "both"}),
        ):
            root = Path(tmp)
            store = root / "store"
            proj = init_temp_project_t(root / "project_t")
            studio = StudioWebServer(
                role="editor",
                port=0,
                store_root=store,
                project_root=str(proj.root),
                mode="both",
            )
            svc = capcut_workbench_http._get_service(studio)
            self.assertIs(studio.capcut_workbench, svc)
            self.assertFalse(hasattr(studio, "workbench"))

            voice_src = write_pcm_wav(root / "v.wav", duration_sec=2.0)
            pkt = proj.submit_content(
                str(voice_src),
                ContentSubmission(
                    production_date=date(2026, 11, 19),
                    script="Kịch bản kiểm tra invalidation.",
                    submitted_by="Tester",
                    title="Clip Wire",
                ),
            )
            cid = pkt["content_id"]
            # Warm discovery cache for 2026-11-19
            svc.list_drafts(str(proj.root), "2026-11-19")
            self.assertGreater(len(svc._discovery_cache), 0)

            # 1) delete_content_item must invalidate studio.capcut_workbench discovery cache
            studio.delete_content_item(
                {
                    "project_root": str(proj.root),
                    "production_date": "2026-11-19",
                    "content_id": cid,
                }
            )
            self.assertEqual(len(svc._discovery_cache), 0)

            # 2) handoff_service.apply must invalidate studio.capcut_workbench discovery cache
            pkt_apply = proj.submit_content(
                str(voice_src),
                ContentSubmission(
                    production_date=date(2026, 11, 19),
                    script="Kịch bản kiểm tra handoff apply.",
                    submitted_by="Tester",
                    title="Clip Handoff",
                ),
            )
            svc.list_drafts(str(proj.root), "2026-11-19")
            self.assertGreater(len(svc._discovery_cache), 0)
            local_capcut_dir = root / "local_capcut_drafts"
            local_capcut_dir.mkdir(parents=True, exist_ok=True)
            nas_draft = make_minimal_capcut_draft(proj.delivery / "2026-11-19" / "S_apply01", name="S_apply01")
            src_draft = make_minimal_capcut_draft(local_capcut_dir / "S_apply01", name="S_apply01")
            from core.jewelry.editor_operations import tree_revision
            from core.jewelry.models import JewelryRequest

            req = JewelryRequest(
                voice_dir=str(proj.voice),
                broll_dir=str(proj.broll),
                output_dir=str(proj.delivery / "2026-11-19"),
                script_mode="package",
                project_root=str(proj.root),
                production_date="2026-11-19",
                content_ids=[pkt_apply["content_id"]],
                music_mode="none",
            )
            batch = studio.jobs.create(req, replace_completed=True)
            job_id = batch["jobs"][0]["job_id"]
            job = studio.jobs.get(job_id)
            rev_nas = tree_revision(nas_draft)
            studio.jobs._update(
                job,
                "pc_review",
                "ready",
                project_path=str(nas_draft),
                working_project_path=str(nas_draft),
                verification={
                    "nas_draft_path": str(nas_draft),
                    "local_draft_path": str(src_draft),
                    "local_base_nas_revision": rev_nas,
                    "nas_revision": rev_nas,
                    "nas_sync_status": "ready",
                },
            )
            with mock.patch.dict(os.environ, {"CAPCUT_JEWELRY_DRAFTS_DIR": str(local_capcut_dir)}):
                prev_res = studio.handoffs.preview(
                    {
                        "project_root": str(proj.root),
                        "production_date": "2026-11-19",
                        "job_id": job_id,
                    },
                    "unit_scope",
                    server_copy=True,
                )
                apply_res = studio.handoffs.apply(
                    {
                        "project_root": str(proj.root),
                        "production_date": "2026-11-19",
                        "job_id": job_id,
                        "confirmation_key": prev_res["confirmation_key"],
                    },
                    "unit_scope",
                )
            self.assertTrue(apply_res["ok"])
            self.assertEqual(len(svc._discovery_cache), 0)

            # 3) auto_build_capcut partial failure (built_jobs non-empty before exception) must invalidate in finally
            pkt2 = proj.submit_content(
                str(voice_src),
                ContentSubmission(
                    production_date=date(2026, 11, 19),
                    script="Bài số 2 cho partial build.",
                    submitted_by="Tester",
                    title="Clip Partial",
                ),
            )
            pkt3 = proj.submit_content(
                str(voice_src),
                ContentSubmission(
                    production_date=date(2026, 11, 19),
                    script="Bài số 3 lỗi giữa chừng.",
                    submitted_by="Tester",
                    title="Clip Fail",
                ),
            )
            svc.list_drafts(str(proj.root), "2026-11-19")
            self.assertGreater(len(svc._discovery_cache), 0)

            fake_preflight = {
                "revision": "rev1",
                "settings_fingerprint": studio.settings.load().fingerprint(),
                "fallback_count": 0,
                "items": [
                    {"content_id": pkt2["content_id"], "state": "ready", "title": "Clip Partial", "detail": ""},
                    {"content_id": pkt3["content_id"], "state": "ready", "title": "Clip Fail", "detail": ""},
                ],
            }
            def fake_auto_plan(jid, **kwargs):
                return studio.jobs.get(jid)

            def fake_build(jid, tpl, **kwargs):
                j = studio.jobs.get(jid)
                return studio.jobs._update(
                    j,
                    "pc_review",
                    "ok",
                    project_path=str(nas_draft),
                    verification={
                        "local_draft_path": str(src_draft),
                        "nas_draft_path": str(nas_draft),
                        "nas_sync_status": "ready",
                        "auto_plan_summary": {},
                    },
                )

            orig_append_history = studio._append_build_history

            def failing_interim_history(proj_arg, entry):
                if entry.get("status") == "running":
                    raise RuntimeError("Simulated mid-batch build crash")
                return orig_append_history(proj_arg, entry)

            with (
                mock.patch("core.jewelry.web_studio.build_preflight", return_value=fake_preflight),
                mock.patch.object(studio.jobs, "auto_plan_from_metadata", side_effect=fake_auto_plan),
                mock.patch.object(studio.jobs, "build", side_effect=fake_build),
                mock.patch.object(studio, "_append_build_history", side_effect=failing_interim_history),
                mock.patch.dict(os.environ, {"CAPCUT_JEWELRY_DRAFTS_DIR": str(local_capcut_dir)}),
            ):
                with self.assertRaises(RuntimeError):
                    studio.auto_build_capcut(
                        {
                            "project_root": str(proj.root),
                            "production_date": "2026-11-19",
                            "content_ids": [pkt2["content_id"], pkt3["content_id"]],
                        }
                    )
            self.assertEqual(len(svc._discovery_cache), 0)

    def test_capcut_workbench_entry_cache_freshness_after_save_and_handoff(self) -> None:
        from core.jewelry.capcut_workbench import CapCutWorkbenchService
        from core.jewelry.jobs import JewelryJobs
        from core.jewelry.models import JewelryRequest
        from core.jewelry.project import ContentSubmission

        with tempfile.TemporaryDirectory(prefix="unit_entry_fresh_") as tmp:
            root = Path(tmp)
            store = root / "store"
            store.mkdir()
            proj = init_temp_project_t(root / "project_t")
            voice_src = write_pcm_wav(root / "v.wav", duration_sec=2.0)
            pkt = proj.submit_content(
                str(voice_src),
                ContentSubmission(
                    production_date=date(2026, 11, 19),
                    script="Kịch bản kiểm tra entry cache.",
                    submitted_by="Tester",
                    title="Entry Cache",
                ),
            )
            jobs_mgr = JewelryJobs(store)
            req = JewelryRequest(
                voice_dir=str(proj.voice),
                broll_dir=str(proj.broll),
                output_dir=str(proj.delivery / "2026-11-19"),
                script_mode="package",
                project_root=str(proj.root),
                production_date="2026-11-19",
                content_ids=[pkt["content_id"]],
                music_mode="none",
            )
            batch = jobs_mgr.create(req, replace_completed=True)
            job_id = batch["jobs"][0]["job_id"]
            job = jobs_mgr.get(job_id)

            draft_name = f"S_{job_id[:12]}"
            local_draft = make_minimal_capcut_draft(root / "local_drafts" / draft_name, name=draft_name)
            nas_draft = make_minimal_capcut_draft(proj.delivery / "2026-11-19" / draft_name, name=draft_name)
            jobs_mgr._update(
                job,
                "pc_review",
                "ready",
                project_path=str(nas_draft),
                working_project_path=str(nas_draft),
                verification={
                    "local_draft_path": str(local_draft),
                    "nas_draft_path": str(nas_draft),
                    "title": "Entry Cache",
                },
            )
            studio = SimpleNamespace(
                store_root=store,
                default_project_root=str(proj.root),
                jobs=jobs_mgr,
                runtime_identity={},
                mode="editor-local",
            )
            svc = CapCutWorkbenchService(studio)
            listed = svc.list_drafts(str(proj.root), "2026-11-19")
            draft_key = listed["drafts"][0]["draft_key"]
            before = svc._resolve_entry(draft_key, str(proj.root), "2026-11-19")
            self.assertEqual(before["revision"], 1)

            loaded = svc.get_draft(draft_key)
            wb_draft = loaded["draft"]
            save_res = svc.save_draft(draft_key, wb_draft, reason="Save Rev 2")
            self.assertEqual(save_res["revision"], 2)

            after_save = svc._resolve_entry(draft_key, str(proj.root), "2026-11-19")
            self.assertEqual(after_save["revision"], 2)
            self.assertIn("Rev #2", after_save["nas_status"])

            with mock.patch.object(jobs_mgr, "sync_pc_to_nas", return_value={"ok": True}):
                handoff_res = svc.run_action(
                    {"action": "handoff_nas", "draft_key": draft_key, "draft": wb_draft}
                )
            self.assertEqual(handoff_res["revision"], 3)
            after_handoff = svc._resolve_entry(draft_key, str(proj.root), "2026-11-19")
            self.assertEqual(after_handoff["revision"], 3)
            self.assertEqual(after_handoff["nas_status"], "NAS · Rev #3")

    def test_source_workspace_commit_reclaims_folder_without_attribute_error(self) -> None:
        import os
        from core.jewelry import media as media_mod
        from core.jewelry.project import ContentSubmission
        from core.jewelry.source_catalog import SourceCatalog
        from core.jewelry.source_workspace import SourceWorkspace

        with (
            tempfile.TemporaryDirectory(prefix="unit_sw_commit_") as tmp,
            mock.patch.dict(os.environ, {"SUNNY_STUDIO_MODE": "both"}),
        ):
            root = Path(tmp)
            store = root / "store"
            store.mkdir()
            proj = init_temp_project_t(root / "project_t")
            proj.add_sku("Vong Ngoc Commit", "ID_01")
            voice_src = write_pcm_wav(root / "v.wav", duration_sec=2.0)
            pkt = proj.submit_content(
                str(voice_src),
                ContentSubmission(
                    production_date=date(2026, 11, 19),
                    script="Kịch bản kiểm tra commit.",
                    submitted_by="Tester",
                    title="Commit Test",
                ),
            )
            studio = SimpleNamespace(
                store_root=store,
                default_project_root=str(proj.root),
                mode="both",
            )
            SourceCatalog(proj, store).initialize()
            ws = SourceWorkspace(studio)

            part_bytes = b"synthetic-broll-part-bytes"
            import hashlib

            sha = hashlib.sha256(part_bytes).hexdigest()
            raw_cmd = {
                "project_root": str(proj.root),
                "content_id": pkt["content_id"],
                "script_hash": pkt["script_hash"],
                "primary_sku_id": "ID_01",
                "expected_intent_revision": 0,
                "expected_links_revision": 0,
                "confirmed": True,
                "items": [
                    {
                        "sha256": sha,
                        "file_name": "clip.mp4",
                        "size_bytes": len(part_bytes),
                        "decision": "new",
                        "expected_revision": 0,
                        "metadata": {
                            "sku_id": "ID_01",
                            "segments": [
                                {
                                    "start_us": 0,
                                    "end_us": 2_000_000,
                                    "variant_ids": [],
                                    "attributes": {},
                                    "actions": [],
                                }
                            ],
                            "note": "commit test",
                        },
                    }
                ],
            }
            prep = ws.prepare(proj, raw_cmd)
            key = prep["id"]
            part_file = ws.part(key, sha)
            part_file.write_bytes(part_bytes)
            self.assertTrue((ws.folder / key).is_dir())

            fake_asset = media_mod.MediaAsset(
                path=str(part_file),
                file_name="clip.mp4",
                sha256=sha,
                duration_us=2_000_000,
                width=1080,
                height=1920,
                display_width=1080,
                display_height=1920,
                rotation=0,
                has_audio=False,
            )
            with mock.patch("core.jewelry.source_workspace.probe_media", return_value=fake_asset):
                ws._commit(proj, key)

            self.assertFalse((ws.folder / key).exists(), "Staging folder under self.folder must be reclaimed")
            state = ws.import_state(proj, key)
            self.assertEqual(state["status"], "committed", state.get("error"))

    def test_legacy_inventory_missing_file_still_in_broll_index(self) -> None:
        import os
        from core.jewelry.product_scope import legacy_inventory
        from core.jewelry.project import BrollSubmission
        from tests.unit._helpers import has_ffmpeg, make_synthetic_mp4

        with (
            tempfile.TemporaryDirectory(prefix="unit_missing_broll_") as tmp,
            mock.patch.dict(os.environ, {"SUNNY_STUDIO_MODE": "both"}),
        ):
            root = Path(tmp)
            proj = init_temp_project_t(root / "project_t")
            sku = proj.add_sku("Nhan Ngoc", "ID_02")

            if has_ffmpeg():
                broll = make_synthetic_mp4(root / "clip.mp4", width=1080, height=1920, duration_sec=1.0)
                proj.submit_broll(
                    [str(broll)],
                    BrollSubmission(
                        sku_id=sku["sku_id"],
                        shoot_date=date(2026, 11, 19),
                        owner_reference="Tester",
                        metadata_confirmed=True,
                        attributes={"color": "Xanh"},
                        description="Test",
                    ),
                )
                idx = proj.broll_metadata_index()
            else:
                # Populate synthetic asset under proj.broll and broll_metadata_index.json
                asset_path = proj.broll / "_ASSETS" / "aa" / ("a" * 64 + ".mp4")
                asset_path.parent.mkdir(parents=True, exist_ok=True)
                asset_path.write_bytes(b"mp4-bytes")
                idx = {
                    "items": [
                        {
                            "sha256": "a" * 64,
                            "path": str(asset_path),
                            "sku_id": sku["sku_id"],
                            "duration_us": 1_000_000,
                            "raw_attributes": {},
                        }
                    ]
                }
                proj.metadata_index_path.write_text(json.dumps(idx), encoding="utf-8")

            target_path = Path(idx["items"][0]["path"])
            self.assertTrue(target_path.is_file())
            target_path.unlink()

            inv = legacy_inventory(proj, idx)
            self.assertEqual(len(inv["items"]), 1)
            item = inv["items"][0]
            self.assertEqual(item["identity_state"], "missing_file")
            self.assertIsNone(item["file_stamp"])
            self.assertEqual(item["duplicate_paths"], [])

    def test_jobs_list_with_requests_chunks_over_500_batches(self) -> None:
        from core.jewelry.jobs import JewelryJobs
        from core.jewelry.models import JewelryJob, JewelryRequest

        with tempfile.TemporaryDirectory(prefix="unit_chunk_in_") as tmp:
            store = Path(tmp) / "store"
            j_mgr = JewelryJobs(store)
            total = 510
            with j_mgr.base.connect() as conn, conn:
                for i in range(total):
                    bid = f"batch_{i:04d}"
                    req = JewelryRequest(
                        voice_dir=tmp,
                        broll_dir=tmp,
                        output_dir=tmp,
                        script_mode="package",
                        project_root=tmp,
                        production_date="2026-11-19",
                        content_ids=[f"ND_{i:06d}"],
                        music_mode="none",
                    )
                    job = JewelryJob(
                        job_id=f"job_{i:04d}",
                        batch_id=bid,
                        source_path=str(Path(tmp) / "v.wav"),
                        script_text="test",
                    )
                    conn.execute(
                        "INSERT INTO jewelry_batches(id, request) VALUES(?, ?)",
                        (bid, req.model_dump_json()),
                    )
                    conn.execute(
                        "INSERT INTO jewelry_jobs(id, batch_id, data) VALUES(?, ?, ?)",
                        (job.job_id, bid, job.model_dump_json()),
                    )
            jobs, reqs = j_mgr.list_with_requests()
            self.assertEqual(len(jobs), total)
            self.assertEqual(len(reqs), total)
