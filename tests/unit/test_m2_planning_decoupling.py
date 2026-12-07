from __future__ import annotations

import inspect
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from tests.unit._helpers import has_ffmpeg, init_temp_project_t, make_synthetic_mp4, write_pcm_wav


class TestM2PlanningDecoupling(unittest.TestCase):
    def _setup_planning_fixture(self, tmp: str):
        from core.jewelry.jobs import JewelryJobs
        from core.jewelry.library import ProjectLibrary
        from core.jewelry.models import AudioEditPlan, JewelryRequest, SourceSpan
        from core.jewelry.product_scope import IntentCommand, ProductIntent, ProductScopeStore
        from core.jewelry.project import BrollSubmission, ContentSubmission
        from core.jewelry.source_catalog import SourceCatalog
        from core.jewelry.workflow import write_json

        root = Path(tmp)
        proj = init_temp_project_t(root / "project_t")
        with mock.patch.dict(os.environ, {"SUNNY_STUDIO_MODE": "both"}):
            SourceCatalog(proj, root / "store").initialize()
        sku = proj.add_sku("Vong Ngoc Test", "ID_01")

        voice_src = write_pcm_wav(root / "voice_in.wav", duration_sec=10.0)
        pkt = proj.submit_content(
            str(voice_src),
            ContentSubmission(
                production_date=date(2026, 11, 19),
                script="Vòng ngọc cẩm thạch sáng bóng. Đeo lên tay rất tôn da và sang trọng. Chất ngọc mịn đẹp tự nhiên.",
                submitted_by="Tester",
                title="Test Clip",
            ),
        )

        broll1 = make_synthetic_mp4(root / "broll_1.mp4", width=1080, height=1920, duration_sec=5.0, color="0x114488")
        broll2 = make_synthetic_mp4(root / "broll_2.mp4", width=1080, height=1920, duration_sec=5.0, color="0x228844")
        proj.submit_broll(
            [str(broll1), str(broll2)],
            BrollSubmission(
                sku_id=sku["sku_id"],
                shoot_date=date(2026, 11, 19),
                owner_reference="Tester",
                metadata_confirmed=True,
                attributes={"color": "Xanh Ngọc"},
                description="Vòng ngọc quay cận",
            ),
        )
        broll_hashes = [item["sha256"] for item in proj.broll_metadata_index().get("items", [])]

        # Confirm product intent on the content
        store = ProductScopeStore(proj)
        store.save_intent(
            IntentCommand(
                project_root=str(proj.root),
                content_id=pkt["content_id"],
                script_hash=pkt["script_hash"],
                expected_revision=0,
                confirmed=True,
                intent=ProductIntent(
                    primary_sku_id=sku["sku_id"],
                    allowed_sku_ids=[sku["sku_id"]],
                    source_hashes=broll_hashes,
                    reuse_sources=True,
                    note="Unit test confirmed product intent",
                ),
            )
        )

        jobs = JewelryJobs(root / "store")
        req = JewelryRequest(
            voice_dir=str(proj.voice),
            broll_dir=str(proj.broll),
            output_dir=str(proj.delivery / "2026-11-19"),
            script_mode="package",
            project_root=str(proj.root),
            production_date="2026-11-19",
            content_ids=[pkt["content_id"]],
            source_policy="prefer_same_day",
            music_mode="none",
        )
        batch = jobs.create(req, replace_completed=True)
        job_id = batch["jobs"][0]["job_id"]
        job = jobs.get(job_id)

        audio_plan = AudioEditPlan(
            source_path=pkt["audio_path"],
            source_name=pkt["audio_name"],
            source_hash=pkt["audio_hash"],
            original_duration_us=10_000_000,
            spans=[SourceSpan(source_start_us=0, target_start_us=0, duration_us=10_000_000)],
            removed=[],
            mapped_words=[],
            sheet_status="needs_review",
        )
        audio_plan_path = jobs.base.folder(job_id) / "audio_plan.json"
        write_json(audio_plan_path, audio_plan.model_dump())
        job = jobs._update(
            job,
            "audio_ready",
            "audio ready",
            audio_plan_path=str(audio_plan_path),
        )
        library = ProjectLibrary(proj, jobs.base.root)
        return proj, jobs, job, req, library

    def test_auto_plan_signature_defaults_inspect_frames_false(self) -> None:
        from core.jewelry import product_planning

        sig = inspect.signature(product_planning.auto_plan)
        self.assertIn("inspect_frames", sig.parameters)
        self.assertIs(sig.parameters["inspect_frames"].default, False)

    def test_auto_plan_skips_inspect_source_and_hoists_evaluate_sources(self) -> None:
        if not has_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not available")
        from core.jewelry import catalog, product_planning
        from core.jewelry.models import JewelryPlan

        with tempfile.TemporaryDirectory(prefix="unit_plan_") as tmp:
            proj, jobs, job, req, library = self._setup_planning_fixture(tmp)

            orig_eval = product_planning.evaluate_sources
            eval_calls = 0

            def counting_eval(*args, **kwargs):
                nonlocal eval_calls
                eval_calls += 1
                return orig_eval(*args, **kwargs)

            with (
                mock.patch.object(
                    catalog,
                    "inspect_source",
                    side_effect=AssertionError("auto_plan default must not extract frames"),
                ),
                mock.patch.object(product_planning, "evaluate_sources", side_effect=counting_eval),
            ):
                planned_job = product_planning.auto_plan(jobs, job, req, library)

            self.assertTrue(planned_job.plan_path)
            plan = JewelryPlan.model_validate_json(Path(planned_job.plan_path).read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(plan.shots), 3)
            # 1 hoisted call in auto_plan loop + 1 hoisted call in set_plan -> validate_product_plan
            self.assertEqual(eval_calls, 2, "evaluate_sources must be hoisted out of per-beat loop")
            for shot in plan.shots:
                insp = (shot.source_evidence or {}).get("inspection", {})
                self.assertTrue(insp.get("frames_deferred"))
                self.assertEqual(insp.get("inspection_path"), "")

            # Deferred plan must pass validate_product_plan()
            eval_calls_val = 0

            def counting_eval_val(*args, **kwargs):
                nonlocal eval_calls_val
                eval_calls_val += 1
                return orig_eval(*args, **kwargs)

            with mock.patch.object(product_planning, "evaluate_sources", side_effect=counting_eval_val):
                product_planning.validate_product_plan(proj, planned_job, req, plan, jobs.base.root)
            self.assertEqual(eval_calls_val, 1)

            # Lazy materialization via visual_items() creates contact.png & inspection.json passing _evidence_current()
            items = product_planning.visual_items(plan, selected_index=1)
            self.assertEqual(len(items), 1)
            rec = items[0]["record"]
            self.assertTrue(Path(rec["contact_path"]).is_file())
            self.assertTrue(Path(rec["inspection_path"]).is_file())
            self.assertTrue(library._evidence_current(rec))

    def test_auto_plan_empty_broll_raises_value_error(self) -> None:
        from core.jewelry import product_planning
        from core.jewelry.jobs import JewelryJobs
        from core.jewelry.library import ProjectLibrary
        from core.jewelry.models import AudioEditPlan, JewelryRequest, SourceSpan
        from core.jewelry.project import ContentSubmission
        from core.jewelry.workflow import write_json

        with tempfile.TemporaryDirectory(prefix="unit_empty_plan_") as tmp:
            root = Path(tmp)
            proj = init_temp_project_t(root / "project_t")
            voice_src = write_pcm_wav(root / "v.wav", duration_sec=3.0)
            pkt = proj.submit_content(
                str(voice_src),
                ContentSubmission(
                    production_date=date(2026, 11, 19),
                    script="Kịch bản chưa có B-roll.",
                    submitted_by="Tester",
                ),
            )
            jobs = JewelryJobs(root / "store")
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
            batch = jobs.create(req, replace_completed=True)
            job = jobs.get(batch["jobs"][0]["job_id"])
            audio_plan_path = jobs.base.folder(job.job_id) / "audio_plan.json"
            write_json(
                audio_plan_path,
                AudioEditPlan(
                    source_path=pkt["audio_path"],
                    source_name=pkt["audio_name"],
                    source_hash=pkt["audio_hash"],
                    original_duration_us=3_000_000,
                    spans=[SourceSpan(source_start_us=0, target_start_us=0, duration_us=3_000_000)],
                    removed=[],
                    mapped_words=[],
                    sheet_status="needs_review",
                ).model_dump(),
            )
            job = jobs._update(job, "audio_ready", "ok", audio_plan_path=str(audio_plan_path))
            library = ProjectLibrary(proj, jobs.base.root)
            with self.assertRaises(ValueError):
                product_planning.auto_plan(jobs, job, req, library)

    def test_validate_product_plan_rejects_negative_deferred_start_us(self) -> None:
        if not has_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not available")
        from core.jewelry import product_planning
        from core.jewelry.models import JewelryPlan

        with tempfile.TemporaryDirectory(prefix="unit_neg_start_") as tmp:
            proj, jobs, job, req, library = self._setup_planning_fixture(tmp)
            planned_job = product_planning.auto_plan(jobs, job, req, library)
            plan = JewelryPlan.model_validate_json(Path(planned_job.plan_path).read_text(encoding="utf-8"))
            plan.shots[0].source_evidence["inspection"]["start_us"] = -100
            with self.assertRaises(ValueError):
                product_planning.validate_product_plan(proj, planned_job, req, plan, jobs.base.root)
