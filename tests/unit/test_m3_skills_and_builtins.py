"""Unit tests for M3 Open Skill Registry and all 4 built-in 8-step skills."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from core.jewelry.skills import (
    SkillDisabledError,
    SkillNotFoundError,
    SkillRegistry,
    SkillValidationError,
)
from core.jewelry.skills.builtins.auto_sfx import bundled_sfx_catalog


class TestM3SkillsAndBuiltins(unittest.TestCase):
    def test_builtin_skills_loaded_and_isolated_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reg = SkillRegistry(Path(tmp) / "skills_registry.json")
            skills = {s["id"]: s for s in reg.list_skills()}
            self.assertEqual(
                set(skills.keys()),
                {"auto_sfx", "text_effect_pack", "animation_pack", "adaptive_color_skin"},
            )
            for sid, info in skills.items():
                self.assertTrue(info["enabled"], f"{sid} must be enabled by default")
                self.assertTrue(info["builtin"])

    def test_register_toggle_run_and_unregister_external_python_and_cli_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reg = SkillRegistry(root / "skills_registry.json")

            # Python adapter skill
            py_dir = root / "py_skill"
            py_dir.mkdir()
            (py_dir / "skill.json").write_text(
                json.dumps(
                    {
                        "id": "unit_py_skill",
                        "name": "Unit Python Skill",
                        "version": "1.0.0",
                        "hooks": ["plan_shots", "workbench_action"],
                        "entrypoint": "entry.py:run_skill",
                    }
                ),
                encoding="utf-8",
            )
            (py_dir / "entry.py").write_text(
                "def run_skill(context, params=None):\n"
                "    out = dict(context)\n"
                "    out['py_ran'] = (params or {}).get('scale', 1.0)\n"
                "    return out\n",
                encoding="utf-8",
            )
            reg.register(py_dir, enable=True)
            res = reg.run("unit_py_skill", "plan_shots", {"plan": {}}, {"scale": 1.25})
            self.assertTrue(res["ok"])
            self.assertEqual(res["py_ran"], 1.25)

            # Toggle off blocks run
            reg.toggle("unit_py_skill", False)
            with self.assertRaises(SkillDisabledError):
                reg.run("unit_py_skill", "plan_shots", {}, {})

            # Persistence check across reload
            reg2 = SkillRegistry(root / "skills_registry.json")
            self.assertFalse(reg2.is_enabled("unit_py_skill"))
            reg2.unregister("unit_py_skill")
            with self.assertRaises(SkillNotFoundError):
                reg2.get("unit_py_skill")

            # CLI adapter skill
            cli_dir = root / "cli_skill"
            cli_dir.mkdir()
            (cli_dir / "skill.json").write_text(
                json.dumps(
                    {
                        "id": "unit_cli_skill",
                        "name": "Unit CLI Skill",
                        "version": "1.0.0",
                        "hooks": ["workbench_action"],
                        "entrypoint": "cli_entry.py",
                    }
                ),
                encoding="utf-8",
            )
            (cli_dir / "cli_entry.py").write_text(
                "import json, sys\n"
                "data = json.loads(sys.stdin.read() or '{}')\n"
                "print(json.dumps({'ok': True, 'echo': data.get('params', {}).get('tag', '')}))\n",
                encoding="utf-8",
            )
            reg.register(cli_dir, enable=True)
            cli_res = reg.run("unit_cli_skill", "workbench_action", {}, {"tag": "cli_ok"})
            self.assertTrue(cli_res["ok"])
            self.assertEqual(cli_res["echo"], "cli_ok")

    def test_register_validation_and_external_exception_safety(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reg = SkillRegistry(root / "skills_registry.json")

            with self.assertRaises(SkillNotFoundError):
                reg.register(root / "does_not_exist")

            bad_dir = root / "bad_json"
            bad_dir.mkdir()
            (bad_dir / "skill.json").write_text("{bad", encoding="utf-8")
            with self.assertRaises(SkillValidationError):
                reg.register(bad_dir)

            bad_hook_dir = root / "bad_hook"
            bad_hook_dir.mkdir()
            (bad_hook_dir / "skill.json").write_text(
                json.dumps(
                    {
                        "id": "bad_hook_id",
                        "name": "Bad Hook",
                        "hooks": ["invalid_hook_xyz"],
                        "entrypoint": "e.py:run_skill",
                    }
                ),
                encoding="utf-8",
            )
            (bad_hook_dir / "e.py").write_text("def run_skill(c, p=None): return {}\n", encoding="utf-8")
            with self.assertRaises(SkillValidationError):
                reg.register(bad_hook_dir)

            boom_dir = root / "boom"
            boom_dir.mkdir()
            (boom_dir / "skill.json").write_text(
                json.dumps(
                    {
                        "id": "boom_skill",
                        "name": "Boom",
                        "hooks": ["workbench_action"],
                        "entrypoint": "e.py:run_skill",
                    }
                ),
                encoding="utf-8",
            )
            (boom_dir / "e.py").write_text(
                "def run_skill(c, p=None):\n    raise RuntimeError('kaboom')\n",
                encoding="utf-8",
            )
            reg.register(boom_dir, enable=True)
            out = reg.run("boom_skill", "workbench_action", {}, {})
            self.assertFalse(out["ok"])
            self.assertIn("kaboom", out["error"])

    def test_bundled_sfx_and_auto_sfx_skill(self) -> None:
        catalog = bundled_sfx_catalog()
        self.assertGreaterEqual(len(catalog), 5)
        for item in catalog:
            p = Path(item["path"])
            self.assertTrue(p.is_file())
            self.assertGreater(p.stat().st_size, 1000)

        with tempfile.TemporaryDirectory() as tmp:
            reg = SkillRegistry(Path(tmp) / "skills.json")
            empty_res = reg.run(
                "auto_sfx",
                "apply_draft",
                {"plan": {"captions": [], "beats": [], "shots": [], "duration_us": 0}},
                {},
            )
            self.assertTrue(empty_res["ok"])
            self.assertEqual(empty_res["sfx_events"], [])

            native_draft = {
                "duration": 3_000_000,
                "tracks": [
                    {
                        "id": "t_txt",
                        "type": "text",
                        "name": "Captions",
                        "segments": [{"id": "s1", "target_timerange": {"start": 400_000, "duration": 1_200_000}}],
                    }
                ],
                "materials": {"audios": [], "texts": []},
            }
            assets_dir = Path(tmp) / "assets"
            res = reg.run("auto_sfx", "apply_draft", {"draft": native_draft, "assets_dir": str(assets_dir)}, {})
            self.assertTrue(res["ok"])
            self.assertGreaterEqual(len(res["sfx_events"]), 1)
            sfx_trks = [t for t in res["draft"]["tracks"] if t.get("name") == "SFX"]
            self.assertEqual(len(sfx_trks), 1)
            audio_mat = res["draft"]["materials"]["audios"][0]
            self.assertEqual(audio_mat["type"], "sound")
            self.assertTrue(Path(audio_mat["path"]).is_file())

    def test_text_effect_pack_vietnamese_diacritics_and_native_draft(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reg = SkillRegistry(Path(tmp) / "skills.json")
            text = "Ngọc bích Phỉ Thúy thiên nhiên tại Sunny Gems\nÁnh sáng trong veo"
            res = reg.run(
                "text_effect_pack",
                "apply_draft",
                {
                    "plan": {
                        "captions": [
                            {
                                "text": text,
                                "start_us": 0,
                                "duration_us": 2_000_000,
                                "keywords": ["Phỉ Thúy", "Sunny Gems"],
                            }
                        ]
                    }
                },
                {},
            )
            self.assertTrue(res["ok"])
            caps = res["captions"]
            self.assertEqual(len(caps), 1)
            styles = caps[0]["styles"]
            self.assertGreaterEqual(len(styles), 3)
            for st in styles:
                a, b = st["range"]
                self.assertGreaterEqual(a, 0)
                self.assertLessEqual(b, len(text))
                self.assertLessEqual(a, b)

    def test_animation_pack_rejects_unknown_and_applies_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reg = SkillRegistry(Path(tmp) / "skills.json")
            bad = reg.run(
                "animation_pack",
                "apply_draft",
                {"plan": {}},
                {"preset": "nonexistent_animation_preset_999", "intro_id": "0000000000"},
            )
            self.assertFalse(bad["ok"])
            self.assertTrue(bad["error"])

            bad_id = reg.run(
                "animation_pack",
                "apply_draft",
                {"plan": {}},
                {"intro_id": "0000000000"},
            )
            self.assertFalse(bad_id["ok"])
            self.assertTrue(bad_id["error"])

            vid_id = uuid4().hex
            txt_id = uuid4().hex
            native_draft = {
                "duration": 2_000_000,
                "tracks": [
                    {
                        "id": "vtrk",
                        "type": "video",
                        "name": "B-roll",
                        "segments": [
                            {
                                "id": "v1",
                                "material_id": vid_id,
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "extra_material_refs": [],
                            }
                        ],
                    },
                    {
                        "id": "ttrk",
                        "type": "text",
                        "name": "Captions",
                        "segments": [
                            {
                                "id": "t1",
                                "material_id": txt_id,
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "extra_material_refs": [],
                            }
                        ],
                    },
                ],
                "materials": {
                    "videos": [{"id": vid_id, "path": "v.mp4", "duration": 2_000_000}],
                    "texts": [{"id": txt_id, "content": json.dumps({"text": "Ngọc đẹp", "styles": []})}],
                    "material_animations": [],
                },
            }
            good = reg.run(
                "animation_pack",
                "apply_draft",
                {"draft": native_draft, "plan": {"shots": []}},
                {"preset": "luxury_subtle"},
            )
            self.assertTrue(good["ok"])
            self.assertGreaterEqual(good["applied_count"], 2)
            mat_anims = good["draft"]["materials"]["material_animations"]
            self.assertGreaterEqual(len(mat_anims), 2)
            all_anim_types = {a["type"] for rec in mat_anims for a in rec.get("animations", [])}
            self.assertIn("in", all_anim_types)
            self.assertIn("out", all_anim_types)
            self.assertIn("loop", all_anim_types)

    def test_run_hook_generic_context_propagation_and_undeclared_hook_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reg = SkillRegistry(root / "skills_registry.json")
            ext_dir = root / "custom_ctx_skill"
            ext_dir.mkdir()
            (ext_dir / "skill.json").write_text(
                json.dumps(
                    {
                        "id": "custom_ctx_skill",
                        "name": "Custom Context Skill",
                        "version": "1.0.0",
                        "hooks": ["plan_shots"],
                        "entrypoint": "entry.py:run_skill",
                    }
                ),
                encoding="utf-8",
            )
            (ext_dir / "entry.py").write_text(
                "def run_skill(context, params=None):\n"
                "    out = dict(context)\n"
                "    out['arbitrary_custom_key'] = {'step': 'plan_shots', 'ok': True}\n"
                "    out['custom_counter'] = 7\n"
                "    out['ok'] = True\n"
                "    return out\n",
                encoding="utf-8",
            )
            reg.register(ext_dir, enable=True)

            # Undeclared hook rejected in SkillRegistry.run()
            with self.assertRaises(SkillValidationError):
                reg.run("custom_ctx_skill", "apply_draft", {}, {})

            # Generic propagation of non-reserved keys in run_hook()
            hook_ctx = reg.run_hook("plan_shots", {"plan": {"shots": []}})
            self.assertEqual(hook_ctx["arbitrary_custom_key"], {"step": "plan_shots", "ok": True})
            self.assertEqual(hook_ctx["custom_counter"], 7)

    def test_configured_presentation_and_exposure_zero_preserved_under_builtins(self) -> None:
        from core.jewelry.presentation import inspect_text_styles
        from core.jewelry.presentation_models import TextAppearance

        with tempfile.TemporaryDirectory() as tmp:
            reg = SkillRegistry(Path(tmp) / "skills.json")
            vid_id = uuid4().hex
            txt_id = uuid4().hex
            draft = {
                "duration": 2_000_000,
                "tracks": [
                    {
                        "id": "vtrk",
                        "type": "video",
                        "name": "B-roll",
                        "flag": 0,
                        "attribute": 0,
                        "segments": [
                            {
                                "id": "v1",
                                "material_id": vid_id,
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "extra_material_refs": [],
                            }
                        ],
                    },
                    {
                        "id": "ttrk",
                        "type": "text",
                        "name": "Captions",
                        "flag": 1,
                        "segments": [
                            {
                                "id": "t1",
                                "material_id": txt_id,
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "extra_material_refs": [],
                            }
                        ],
                    },
                ],
                "materials": {
                    "videos": [{"id": vid_id, "path": "v.mp4", "width": 1080, "height": 1920, "duration": 2_000_000}],
                    "texts": [
                        {
                            "id": txt_id,
                            "type": "subtitle",
                            "font_size": 9.5,
                            "content": json.dumps(
                                {
                                    "text": "Vòng ngọc đẹp lắm",
                                    "styles": [
                                        {
                                            "range": [0, 17],
                                            "size": 9.5,
                                            "bold": True,
                                            "fill": {"content": {"solid": {"color": [1.0, 1.0, 1.0]}}},
                                            "font": {"id": "", "path": ""},
                                        }
                                    ],
                                }
                            ),
                        }
                    ],
                    "effects": [],
                },
            }
            out = reg.run_hook(
                "apply_draft",
                {
                    "draft": draft,
                    "plan": {},
                    "keywords": ["ngọc"],
                    "allow_video_animations": False,
                    "allow_text_animations": False,
                    "allow_text_highlights": False,
                    "allow_color_adjustment": False,
                },
            )
            patched = out["draft"]
            t_body = json.loads(patched["materials"]["texts"][0]["content"])
            appearance = TextAppearance(size=9.5, color="#FFFFFF", bold=True, border_width=0.0, highlight=None)
            self.assertEqual(inspect_text_styles("Vòng ngọc đẹp lắm", t_body["styles"], appearance), [])
            brightness_effects = [e for e in patched["materials"]["effects"] if e.get("type") == "brightness"]
            self.assertEqual(brightness_effects, [])

    def test_mate_draft_builder_with_exposure_zero_and_unhighlighted_captions_passes_validation(self) -> None:
        import os
        from unittest import mock
        from tests.unit._helpers import has_ffmpeg, make_synthetic_mp4, write_pcm_wav

        if not has_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not available")

        from core.jewelry.automation import AutomationSettings
        from core.jewelry.draft import MateDraftBuilder, ensure_native_template
        from core.jewelry.ledger import SourceLedger
        from core.jewelry.media import probe_media
        from core.jewelry.models import AudioEditPlan, JewelryPlan, Shot, SourceSpan
        from core.jewelry.presentation_models import CaptionSettings, PresentationSettings, TextAppearance
        from core.jewelry.settings import StudioConfiguration, default_targets

        with tempfile.TemporaryDirectory(prefix="unit_m3_cfg_build_") as tmp:
            root = Path(tmp)
            store = root / "store"
            store.mkdir()
            tpl = ensure_native_template(store)
            ledger = SourceLedger(store / "ledger.sqlite3")
            builder = MateDraftBuilder(tpl, ledger)

            voice_path = write_pcm_wav(root / "voice.wav", duration_sec=2.0)
            voice_asset = probe_media(voice_path)
            broll_path = make_synthetic_mp4(root / "broll.mp4", width=1080, height=1920, duration_sec=3.0)
            broll_asset = probe_media(broll_path)

            zero_targets = [
                t.with_manual_value(0.0) if t.key.startswith(("basic.", "hsl.")) else t
                for t in default_targets()
            ]
            cfg = StudioConfiguration(
                targets=zero_targets,
                automation=AutomationSettings(
                    presentation=PresentationSettings(
                        captions=CaptionSettings(
                            enabled=True,
                            appearance=TextAppearance(highlight=None),
                        )
                    )
                ),
            )
            plan = JewelryPlan(
                job_id=uuid4().hex,
                batch_id=uuid4().hex,
                repo_root=str(root),
                audio=AudioEditPlan(
                    source_path=str(voice_path),
                    source_name=voice_path.name,
                    source_hash=voice_asset.sha256,
                    original_duration_us=2_000_000,
                    spans=[SourceSpan(source_start_us=0, target_start_us=0, duration_us=2_000_000)],
                    removed=[],
                    mapped_words=[],
                    sheet_status="needs_review",
                ),
                caption_script="Vòng ngọc đẹp lắm nhé",
                shots=[
                    Shot(
                        asset=broll_asset,
                        source_start_us=0,
                        target_start_us=0,
                        duration_us=2_000_000,
                        product_id="ID_01",
                        rationale="Unit test shot",
                    )
                ],
                music_mode="none",
                configuration_fingerprint=cfg.fingerprint(),
            )
            out_dir = root / "built_draft"
            with mock.patch.dict(os.environ, {"SUNNY_STUDIO_MODE": "editor-local"}):
                res = builder.build(
                    plan,
                    out_dir,
                    configuration=cfg,
                    allow_pending_script=True,
                )
            self.assertEqual(res["state"], "pc_review")
            self.assertTrue(
                res["verification"]["structural_passed"],
                f"Expected structural_passed=True, got issues={res['verification'].get('issues')}",
            )
            self.assertTrue(res["verification"]["exposure_draft_readback_passed"])
            self.assertTrue(res["verification"]["presentation_draft_readback_passed"])

    def test_jobs_audio_prep_and_plan_shots_hooks_persist_validated_mutations(self) -> None:
        import os
        from datetime import date
        from unittest import mock
        from tests.unit._helpers import has_ffmpeg, init_temp_project_t, make_synthetic_mp4, write_pcm_wav

        if not has_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not available")

        from core.jewelry.jobs import JewelryJobs
        from core.jewelry.models import AudioEditPlan, JewelryPlan, JewelryRequest
        from core.jewelry.product_scope import IntentCommand, ProductIntent, ProductScopeStore
        from core.jewelry.project import BrollSubmission, ContentSubmission
        from core.jewelry.source_catalog import SourceCatalog

        with tempfile.TemporaryDirectory(prefix="unit_m3_jobs_hooks_") as tmp:
            root = Path(tmp)
            proj = init_temp_project_t(root / "project_t")
            store_dir = root / "store"
            with mock.patch.dict(os.environ, {"SUNNY_STUDIO_MODE": "both"}):
                SourceCatalog(proj, store_dir).initialize()
            sku = proj.add_sku("Vong Ngoc Hook", "ID_02")

            voice_src = write_pcm_wav(root / "voice_hook.wav", duration_sec=6.0)
            pkt = proj.submit_content(
                str(voice_src),
                ContentSubmission(
                    production_date=date(2026, 11, 19),
                    script="Vòng ngọc tự nhiên sáng bóng sang trọng mỗi ngày.",
                    submitted_by="Tester",
                    title="Hook Persist Clip",
                ),
            )
            broll1 = make_synthetic_mp4(root / "b1.mp4", width=1080, height=1920, duration_sec=6.0)
            proj.submit_broll(
                [str(broll1)],
                BrollSubmission(
                    sku_id=sku["sku_id"],
                    shoot_date=date(2026, 11, 19),
                    owner_reference="Tester",
                    metadata_confirmed=True,
                    attributes={"color": "Xanh Ngọc"},
                    description="Vòng ngọc",
                ),
            )
            broll_hashes = [item["sha256"] for item in proj.broll_metadata_index().get("items", [])]
            ProductScopeStore(proj).save_intent(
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
                        note="Hook test",
                    ),
                )
            )

            reg = SkillRegistry(store_dir / "skills_registry.json")
            hook_dir = root / "jobs_hook_skill"
            hook_dir.mkdir()
            (hook_dir / "skill.json").write_text(
                json.dumps(
                    {
                        "id": "jobs_hook_persist_skill",
                        "name": "Jobs Hook Persist Skill",
                        "version": "1.0.0",
                        "hooks": ["audio_prep", "plan_shots"],
                        "entrypoint": "entry.py:run_skill",
                    }
                ),
                encoding="utf-8",
            )
            (hook_dir / "entry.py").write_text(
                "def run_skill(context, params=None):\n"
                "    out = dict(context)\n"
                "    hook = context.get('hook')\n"
                "    if hook == 'audio_prep':\n"
                "        ap = dict(context['audio_plan'])\n"
                "        ap['warnings'] = list(ap.get('warnings') or []) + ['audio_hook_persisted']\n"
                "        out['audio_plan'] = ap\n"
                "    elif hook == 'plan_shots':\n"
                "        pl = dict(context['plan'])\n"
                "        pl['music_rationale'] = 'plan_hook_persisted'\n"
                "        pl['extra_skill_note'] = {'v': 1}\n"
                "        out['plan'] = pl\n"
                "    out['ok'] = True\n"
                "    return out\n",
                encoding="utf-8",
            )
            reg.register(hook_dir, enable=True)

            jobs = JewelryJobs(store_dir, skills=reg)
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
            with mock.patch.dict(os.environ, {"SUNNY_STUDIO_MODE": "editor-local"}):
                planned = jobs.auto_plan_from_metadata(job_id, allow_local_audio_plan=True)

            persisted_ap = AudioEditPlan.model_validate_json(
                Path(planned.audio_plan_path).read_text(encoding="utf-8")
            )
            self.assertIn("audio_hook_persisted", persisted_ap.warnings)

            persisted_plan = JewelryPlan.model_validate_json(
                Path(planned.plan_path).read_text(encoding="utf-8")
            )
            self.assertEqual(persisted_plan.music_rationale, "plan_hook_persisted")
            self.assertEqual(
                planned.verification.get("plan_hook_metadata", {}).get("extra_skill_note"),
                {"v": 1},
            )

    def test_adaptive_color_skin_clamps_out_of_range_and_writes_native(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reg = SkillRegistry(Path(tmp) / "skills.json")
            vid_id = uuid4().hex
            native_draft = {
                "duration": 2_000_000,
                "tracks": [
                    {
                        "id": "vtrk",
                        "type": "video",
                        "name": "B-roll",
                        "flag": 0,
                        "attribute": 0,
                        "segments": [
                            {
                                "id": "vseg1",
                                "material_id": vid_id,
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "extra_material_refs": [],
                            }
                        ],
                    }
                ],
                "materials": {
                    "videos": [{"id": vid_id, "path": "v.mp4", "width": 1080, "height": 1920, "duration": 2_000_000}],
                    "effects": [],
                },
            }
            res = reg.run(
                "adaptive_color_skin",
                "apply_draft",
                {"draft": native_draft},
                {
                    "brightness": 9999.0,
                    "saturation": -9999.0,
                    "skin_smooth": 250.0,
                    "skin_whiten": -40.0,
                },
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["basic_color"]["brightness"], 50.0)
            self.assertEqual(res["basic_color"]["saturation"], -50.0)
            self.assertEqual(res["skin"]["smooth"], 100.0)
            self.assertEqual(res["skin"]["whitening"], 0.0)

            out_draft = res["draft"]
            vmat = out_draft["materials"]["videos"][0]
            self.assertTrue(vmat["is_unified_beauty_mode"])
            self.assertTrue(vmat["is_set_beauty_mode"])
            self.assertNotEqual(vmat["check_flag"] & 0x01000010, 0)
            eff_types = {e["type"] for e in out_draft["materials"]["effects"]}
            self.assertIn("figure", eff_types)
            self.assertIn("makeup_root", eff_types)
            self.assertIn("brightness", eff_types)

    def test_extract_auto_keywords_filters_nonmatching_terms_and_extracts_from_script(self) -> None:
        from core.jewelry.presentation_models import TextHighlightSettings
        from core.jewelry.skills.builtins.text_effect_pack import extract_auto_keywords
        from core.jewelry.text_highlights import highlight_ranges

        script = "Độ cứng vòng đá tự nhiên rất bền đẹp và sáng bóng sang trọng mỗi ngày."

        # 1) Non-matching SKU name must not suppress script keyword extraction
        kws = extract_auto_keywords(script, ["Vòng Ngọc Auto"], limit=8)
        self.assertGreaterEqual(len(kws), 3)
        self.assertNotIn("Vòng Ngọc Auto", kws)
        ranges = highlight_ranges(script, TextHighlightSettings(enabled=True, terms="\n".join(kws)))
        self.assertGreaterEqual(len(ranges), 3)

        # 2) NFD/case-insensitive matching extra_terms are prioritized first and merged up to min(limit, 3)
        nfd_term = "vo\u0300ng \u0111a\u0301"
        merged = extract_auto_keywords(script, ["Không Khớp", nfd_term], limit=8)
        self.assertEqual(merged[0], nfd_term)
        self.assertNotIn("Không Khớp", merged)
        self.assertGreaterEqual(len(merged), 3)

        # 3) Empty/whitespace text falls back to extra_terms[:limit]
        self.assertEqual(extract_auto_keywords("   ", ["Vòng Ngọc Auto", "Bạc"], limit=1), ["Vòng Ngọc Auto"])
        self.assertEqual(extract_auto_keywords(script, ["Vòng Ngọc Auto"], limit=0), [])

    def test_unconfigured_auto_build_emits_ffec17_highlights_for_nonmatching_sku(self) -> None:
        import os
        from datetime import date
        from unittest import mock
        from tests.unit._helpers import has_ffmpeg, init_temp_project_t, make_synthetic_mp4, write_pcm_wav

        if not has_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not available")

        from core.jewelry.models import JewelryPlan
        from core.jewelry.product_scope import IntentCommand, ProductIntent, ProductScopeStore
        from core.jewelry.project import BrollSubmission, ContentSubmission
        from core.jewelry.settings import ConfigurationStore
        from core.jewelry.source_catalog import SourceCatalog
        from core.jewelry.validation import inspect_native_project
        from core.jewelry.web_studio import StudioWebServer

        with (
            tempfile.TemporaryDirectory(prefix="unit_m3_unconfigured_hl_") as tmp,
            mock.patch.dict(
                os.environ,
                {
                    "SUNNY_STUDIO_MODE": "editor-local",
                    "CAPCUT_JEWELRY_DRAFTS_DIR": str(Path(tmp) / "capcut_drafts"),
                    "CAPCUT_JEWELRY_OFFLINE_AUDIO": "1",
                },
            ),
        ):
            root = Path(tmp)
            store_dir = root / "store"
            proj = init_temp_project_t(root / "project_t")
            with mock.patch.dict(os.environ, {"SUNNY_STUDIO_MODE": "both"}):
                SourceCatalog(proj, store_dir).initialize()
            sku = proj.add_sku("Vòng Ngọc Auto", "ID_01")

            voice_src = write_pcm_wav(
                root / "voice.wav",
                duration_sec=5.0,
                silence_segments=[(1.8, 2.3)],
            )
            pkt = proj.submit_content(
                str(voice_src),
                ContentSubmission(
                    production_date=date(2026, 11, 19),
                    script="Độ cứng vòng đá tự nhiên rất bền đẹp và sáng bóng sang trọng mỗi ngày.",
                    submitted_by="Tester",
                    title="Auto Highlight Clip",
                ),
            )
            b1 = make_synthetic_mp4(root / "b1.mp4", width=1080, height=1920, duration_sec=4.0)
            b2 = make_synthetic_mp4(root / "b2.mp4", width=1080, height=1920, duration_sec=4.0)
            proj.submit_broll(
                [str(b1), str(b2)],
                BrollSubmission(
                    sku_id=sku["sku_id"],
                    shoot_date=date(2026, 11, 19),
                    owner_reference="Tester",
                    metadata_confirmed=True,
                    attributes={"color": "Xanh Ngọc"},
                    description="Vòng đá tự nhiên",
                ),
            )
            broll_hashes = [item["sha256"] for item in proj.broll_metadata_index().get("items", [])]
            ProductScopeStore(proj).save_intent(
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
                        note="Auto-build nonmatching SKU highlight test",
                    ),
                )
            )

            studio = StudioWebServer(
                role="editor",
                port=0,
                store_root=store_dir,
                project_root=str(proj.root),
                mode="editor-local",
            )
            self.assertIsNone(ConfigurationStore(store_dir / "configuration.json").load().automation)

            res = studio.auto_build_capcut(
                {
                    "project_root": str(proj.root),
                    "production_date": "2026-11-19",
                    "content_ids": [pkt["content_id"]],
                }
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["build_report"]["status"], "success")
            self.assertEqual(len(res["built_jobs"]), 1)

            job_id = res["built_jobs"][0]["job_id"]
            job = studio.jobs.get(job_id)
            draft_dir = Path(job.project_path)
            draft = json.loads((draft_dir / "draft_content.json").read_text(encoding="utf-8"))

            has_ffec17 = False
            for tmat in draft.get("materials", {}).get("texts", []):
                body = json.loads(tmat.get("content", "{}"))
                for st in body.get("styles", []):
                    color = st.get("fill", {}).get("content", {}).get("solid", {}).get("color", [])
                    if len(color) == 3 and all(abs(a - b) <= 0.01 for a, b in zip(color, [1.0, 0.9255, 0.0902])):
                        has_ffec17 = True
                        break
            self.assertTrue(has_ffec17, "Expected #FFEC17 highlight runs in unconfigured auto-build draft_content.json")

            plan = JewelryPlan.model_validate_json(Path(job.plan_path).read_text(encoding="utf-8"))
            eff_cfg = studio.jobs.effective_configuration(job)
            inspection = inspect_native_project(plan, draft_dir, configuration=eff_cfg)
            self.assertTrue(
                inspection["structural_passed"],
                f"Expected structural_passed=True, got issues={inspection.get('issues')}",
            )


if __name__ == "__main__":
    unittest.main()
