from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from uuid import uuid4

from tests.unit._helpers import (
    has_ffmpeg,
    make_minimal_capcut_draft,
    make_synthetic_mp4,
    sha256_file,
    write_pcm_wav,
)


class TestM2DraftStagingAndSync(unittest.TestCase):
    def test_stage_file_hardlink_and_cross_volume_single_pass_fallback(self) -> None:
        from core.jewelry.draft import MateDraftBuilder

        with tempfile.TemporaryDirectory(prefix="unit_stage_") as tmp:
            root = Path(tmp)
            src = root / "clip.mp4"
            src.write_bytes(b"video-content-for-staging-test")
            expected = sha256_file(src)

            dst_dir = root / "staged"
            staged = MateDraftBuilder._stage_file(src, expected, dst_dir)
            self.assertTrue(staged.is_file())
            self.assertEqual(staged.stat().st_ino, src.stat().st_ino)

            # Force cross-volume OSError fallback on os.link -> single-pass stream+hash
            dst_dir2 = root / "staged_copy"
            with mock.patch("core.jewelry.draft.os.link", side_effect=OSError("cross-device")):
                staged2 = MateDraftBuilder._stage_file(src, expected, dst_dir2)
            self.assertTrue(staged2.is_file())
            self.assertEqual(staged2.read_bytes(), src.read_bytes())

            # Hash mismatch raises ValueError
            dst_dir3 = root / "staged_bad"
            with self.assertRaises(ValueError):
                MateDraftBuilder._stage_file(src, "0" * 64, dst_dir3)

    def test_stage_file_readonly_source_hash_mismatch_cleans_tmp(self) -> None:
        import stat
        from core.jewelry import draft as draft_mod
        from core.jewelry.draft import MateDraftBuilder

        with tempfile.TemporaryDirectory(prefix="unit_stage_ro_") as tmp:
            root = Path(tmp)
            src = root / "readonly_clip.mp4"
            src.write_bytes(b"readonly-video-bytes")
            os.chmod(src, stat.S_IREAD)
            dst_dir = root / "staged_ro"
            fake_expected = "a" * 64
            try:
                with (
                    mock.patch.object(draft_mod, "file_hash", return_value=fake_expected),
                    mock.patch("core.jewelry.draft.os.link", side_effect=OSError("EXDEV")),
                ):
                    with self.assertRaises(ValueError):
                        MateDraftBuilder._stage_file(src, fake_expected, dst_dir)
                leftover = list((dst_dir / fake_expected[:16]).glob("*"))
                self.assertEqual(leftover, [], f"Leftover temp files found: {leftover}")
            finally:
                os.chmod(src, stat.S_IWRITE | stat.S_IREAD)

    def test_draft_build_timeline_sync_invariant(self) -> None:
        if not has_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not available")
        from core.jewelry.draft import MateDraftBuilder, ensure_native_template
        from core.jewelry.ledger import SourceLedger
        from core.jewelry.media import probe_media
        from core.jewelry.models import AudioEditPlan, JewelryPlan, Shot, SourceSpan

        with tempfile.TemporaryDirectory(prefix="unit_draft_build_") as tmp:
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
            )
            out_dir = root / "built_draft"
            with mock.patch.dict(os.environ, {"SUNNY_STUDIO_MODE": "editor-local"}):
                res = builder.build(plan, out_dir, allow_pending_script=True)

            self.assertEqual(res["state"], "pc_review")
            self.assertTrue(res["verification"]["structural_passed"])

            proj_json = json.loads((out_dir / "Timelines" / "project.json").read_text(encoding="utf-8"))
            tid = proj_json["main_timeline_id"]
            root_content = json.loads((out_dir / "draft_content.json").read_text(encoding="utf-8"))
            tl_content = json.loads((out_dir / "Timelines" / tid / "draft_content.json").read_text(encoding="utf-8"))
            self.assertEqual(root_content, tl_content)

    def test_sync_draft_between_local_and_nas_hardlinks_local_and_matches_tree_revision(self) -> None:
        from core.jewelry.capcut_env import sync_draft_between_local_and_nas
        from core.jewelry.editor_operations import tree_revision
        from core.jewelry.handoff_storage import PORTABLE_ROOT

        with tempfile.TemporaryDirectory(prefix="unit_sync_") as tmp:
            root = Path(tmp)
            built = make_minimal_capcut_draft(
                root / "local_build" / "S_unit_001",
                name="S_unit_001",
                media_files={"clip_a.mp4": b"mp4-binary-payload-123456"},
            )
            local_drafts = root / "com.lveditor.draft"
            nas_delivery = root / "03_BAN_GIAO" / "2026-11-19"

            sync_res = sync_draft_between_local_and_nas(
                built,
                nas_delivery_dir=nas_delivery,
                local_drafts_dir=local_drafts,
                local_first=True,
            )
            self.assertEqual(sync_res["local_sync_status"], "ready")
            self.assertEqual(sync_res["nas_sync_status"], "ready")

            local_copy = Path(sync_res["local_draft_path"])
            nas_copy = Path(sync_res["nas_draft_path"])
            self.assertTrue(local_copy.is_dir())
            self.assertTrue(nas_copy.is_dir())

            # Local copy hardlinks immutable media while keeping distinct JSONs
            self.assertEqual(
                (local_copy / "Resources" / "clip_a.mp4").stat().st_ino,
                (built / "Resources" / "clip_a.mp4").stat().st_ino,
            )
            self.assertNotEqual(
                (local_copy / "draft_content.json").stat().st_ino,
                (built / "draft_content.json").stat().st_ino,
            )

            # NAS copy uses portable placeholders & exact tree_revision match
            nas_content_raw = (nas_copy / "draft_content.json").read_text(encoding="utf-8")
            self.assertIn(PORTABLE_ROOT, nas_content_raw)
            self.assertEqual(sync_res["nas_revision"], tree_revision(nas_copy))
            self.assertEqual(sync_res["local_base_nas_revision"], sync_res["nas_revision"])

            # Root draft_content.json == Timelines/<tid>/draft_content.json on both copies
            for d in (local_copy, nas_copy):
                proj_json = json.loads((d / "Timelines" / "project.json").read_text(encoding="utf-8"))
                tid = proj_json["main_timeline_id"]
                self.assertEqual(
                    json.loads((d / "draft_content.json").read_text(encoding="utf-8")),
                    json.loads((d / "Timelines" / tid / "draft_content.json").read_text(encoding="utf-8")),
                )

    def test_atomic_json_retries_transient_windows_permission_error(self) -> None:
        from core.jewelry.project import atomic_json

        with tempfile.TemporaryDirectory(prefix="unit_atomic_json_") as tmp:
            target = Path(tmp) / "task.json"
            target.write_text('{"old": true}\n', encoding="utf-8")
            orig_replace = Path.replace
            calls = {"n": 0}

            def flaky_replace(self_path: Path, dst: Path) -> Path:
                calls["n"] += 1
                if calls["n"] <= 2:
                    err = PermissionError(13, "Access is denied", str(self_path))
                    err.winerror = 5
                    raise err
                return orig_replace(self_path, dst)

            with (
                mock.patch("core.jewelry.project.os.name", "nt"),
                mock.patch("core.jewelry.project.time_mod.sleep"),
                mock.patch.object(Path, "replace", flaky_replace),
            ):
                atomic_json(target, {"ok": True, "step": 3})

            self.assertEqual(calls["n"], 3)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"ok": True, "step": 3})
