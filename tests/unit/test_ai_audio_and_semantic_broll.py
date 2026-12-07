"""Unit tests for Groq chunk-boundary clamping, audio-only AI pipeline, and AI Vision/Director B-roll matching."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from PIL import Image

from tests.unit._helpers import (
    init_temp_project_t,
    make_synthetic_mp4,
    sha256_file,
    write_pcm_wav,
)


class TestAIAudioAndSemanticBroll(unittest.TestCase):
    def test_groq_transcribe_clamps_end_of_chunk_bleed_and_dedups_seam(self) -> None:
        from core.jewelry.media import AudioChunk, MediaAsset
        from core.jewelry.providers import AudioProviders, ProviderCache, ProviderError

        with tempfile.TemporaryDirectory(prefix="unit_groq_clamp_") as tmp:
            root = Path(tmp)
            c0 = write_pcm_wav(root / "chunk0.wav", duration_sec=5.0)
            c1 = write_pcm_wav(root / "chunk1.wav", duration_sec=3.0)
            src = write_pcm_wav(root / "full.wav", duration_sec=7.0)

            media = MediaAsset(
                path=str(src),
                file_name=src.name,
                sha256=sha256_file(src),
                duration_us=7_000_000,
            )
            chunks = [
                AudioChunk(
                    path=c0,
                    source_start_us=0,
                    source_end_us=5_000_000,
                    core_start_us=0,
                    core_end_us=4_500_000,
                ),
                AudioChunk(
                    path=c1,
                    source_start_us=4_000_000,
                    source_end_us=7_000_000,
                    core_start_us=4_500_000,
                    core_end_us=7_000_000,
                ),
            ]

            responses = [
                {
                    "duration": 5.0,
                    "text": "Đây là vòng đá",
                    "words": [
                        {"word": "Đây", "start": 0.10, "end": 0.50},
                        {"word": "là", "start": 0.60, "end": 1.00},
                        {"word": "vòng", "start": 4.20, "end": 4.70},
                        {"word": "đá", "start": 4.95, "end": 5.41},
                    ],
                },
                {
                    "duration": 3.0,
                    "text": "vòng phong thủy",
                    "words": [
                        {"word": "vòng", "start": 0.52, "end": 0.68},
                        {"word": "phong", "start": 1.00, "end": 1.60},
                        {"word": "thủy", "start": 1.70, "end": 2.95},
                    ],
                },
            ]

            class _MockResp:
                status_code = 200

                def __init__(self, payload: dict):
                    self._payload = payload

                def json(self) -> dict:
                    return self._payload

            class _MockSess:
                def __init__(self):
                    self.i = 0

                def post(self, *args, **kwargs):
                    out = _MockResp(responses[self.i])
                    self.i += 1
                    return out

            providers = AudioProviders(ProviderCache(root / "cache"), session=_MockSess())
            with mock.patch.dict(os.environ, {"GROQ_API_KEY": "gsk_test"}):
                tr = providers.transcribe(media, chunks, approved=True)

            self.assertEqual([w.text for w in tr.words], ["Đây", "là", "vòng", "phong", "thủy"])
            self.assertTrue(any("bỏ từ trùng" in w for w in tr.timing_warnings))

            chunks_single = [
                AudioChunk(
                    path=c0,
                    source_start_us=0,
                    source_end_us=5_000_000,
                    core_start_us=0,
                    core_end_us=5_000_000,
                )
            ]
            providers2 = AudioProviders(ProviderCache(root / "cache2"))
            with mock.patch.object(
                providers2.cache,
                "call",
                return_value={
                    "duration": 5.0,
                    "text": "Cách dưỡng đồ.",
                    "words": [
                        {"word": "Cách", "start": 0.1, "end": 0.6},
                        {"word": "dưỡng", "start": 1.0, "end": 1.8},
                        {"word": "đồ.", "start": 4.92, "end": 5.41},
                    ],
                },
            ):
                tr2 = providers2.transcribe(media, chunks_single, approved=True)
            self.assertEqual(tr2.words[-1].text, "đồ.")
            self.assertEqual(tr2.words[-1].end_us, 5_000_000)
            self.assertTrue(any("đã kẹp gọn" in w for w in tr2.timing_warnings))

            providers3 = AudioProviders(ProviderCache(root / "cache3"))
            with (
                mock.patch.object(
                    providers3.cache,
                    "call",
                    return_value={
                        "duration": 5.0,
                        "text": "Sai lệch",
                        "words": [{"word": "Sai", "start": 0.1, "end": 8.5}],
                    },
                ),
                self.assertRaises(ProviderError),
            ):
                providers3.transcribe(media, chunks_single, approved=True)

    def test_prepare_auto_audio_plan_runs_tier1_for_audio_only_and_updates_auto_title(self) -> None:
        from core.jewelry import jobs as jobs_mod
        from core.jewelry.models import AudioEditPlan, JewelryRequest, SourceSpan, Transcript, Word
        from core.jewelry.project import ContentSubmission
        from core.jewelry.workflow import write_json

        with tempfile.TemporaryDirectory(prefix="unit_audio_only_t1_") as tmp:
            root = Path(tmp)
            proj = init_temp_project_t(root / "proj")
            proj.add_sku("Bạch Nguyệt Quang", "ID_01")
            voice_wav = write_pcm_wav(root / "day_la_nhu.wav", duration_sec=4.0)

            pkt = proj.submit_content(
                str(voice_wav),
                ContentSubmission(
                    production_date=date(2026, 11, 27),
                    script="",
                    submitted_by="Tester",
                    title="",
                    allow_empty_script=True,
                ),
            )
            cid = pkt["content_id"]

            j_mgr = jobs_mod.JewelryJobs(root / "store")
            req = JewelryRequest(
                voice_dir=str(proj.voice),
                broll_dir=str(proj.broll),
                output_dir=str(proj.delivery / "2026-11-27"),
                script_mode="package",
                project_root=str(proj.root),
                production_date="2026-11-27",
                content_ids=[cid],
                external_audio_approved=True,
                music_mode="none",
            )
            batch = j_mgr.create(req, replace_completed=True)
            job_id = batch["jobs"][0]["job_id"]
            job = j_mgr.get(job_id)

            folder = j_mgr.base.folder(job_id)
            a_dir = folder / "audio" / pkt["audio_hash"]
            a_dir.mkdir(parents=True, exist_ok=True)
            words = [
                Word(start_us=0, end_us=450_000, text="Đây"),
                Word(start_us=460_000, end_us=800_000, text="là"),
                Word(start_us=820_000, end_us=1_300_000, text="những"),
                Word(start_us=1_320_000, end_us=1_800_000, text="lưu"),
                Word(start_us=1_820_000, end_us=2_300_000, text="ý"),
                Word(start_us=2_320_000, end_us=3_200_000, text="dưỡng"),
                Word(start_us=3_220_000, end_us=3_900_000, text="vòng."),
            ]

            def fake_analyze_source(*args, **kwargs):
                self.assertIn("chỉ có audio", kwargs.get("without_sheet_approval", ""))
                ap = AudioEditPlan(
                    source_path=pkt["audio_path"],
                    source_name=pkt["audio_name"],
                    source_hash=pkt["audio_hash"],
                    original_duration_us=4_000_000,
                    spans=[SourceSpan(source_start_us=0, target_start_us=0, duration_us=4_000_000)],
                    removed=[],
                    mapped_words=words,
                    sheet_status="not_provided",
                    sheet_exception="Hồ sơ chỉ có audio; dùng giọng đọc làm phụ đề",
                )
                ap_path = a_dir / "audio_plan.json"
                write_json(ap_path, ap.model_dump())
                write_json(
                    a_dir / "transcript.json",
                    Transcript(
                        source_hash=pkt["audio_hash"],
                        duration_us=4_000_000,
                        text="Đây là những lưu ý dưỡng vòng.",
                        words=words,
                    ).model_dump(),
                )
                return {
                    "audio_plan_path": str(ap_path),
                    "sheet_status": "not_provided",
                }

            with (
                mock.patch.dict(
                    os.environ,
                    {
                        "CAPCUT_JEWELRY_OFFLINE_AUDIO": "0",
                        "GROQ_API_KEY": "gsk_test",
                        "AUDIOLAB_KEY": "al_test",
                    },
                ),
                mock.patch.object(jobs_mod, "analyze_source", side_effect=fake_analyze_source),
            ):
                loaded_plan, _, meta = j_mgr._prepare_auto_audio_plan(job, smart_audio_trim=True)

            self.assertEqual(meta["audio_engine"], "groq_audiolab", f"meta={meta!r}")
            self.assertEqual(meta["timing_source"], "recognized_words")
            self.assertEqual(meta["recognized_word_count"], 7)
            self.assertTrue(meta["auto_title"])
            self.assertIn("lưu ý", meta["auto_title"].casefold())
            self.assertNotEqual(proj.content(cid)["title"], "day_la_nhu")

    def test_ai_broll_matcher_caches_vision_and_guides_product_planning_inside_sku(self) -> None:
        from core.jewelry import ai_broll_matcher, product_planning
        from core.jewelry.ai_connections import AIConnectionSettings, AIConnections
        from core.jewelry.ai_providers import CompletionResult, ProviderHealth
        from core.jewelry.jobs import JewelryJobs
        from core.jewelry.library import ProjectLibrary
        from core.jewelry.models import AudioEditPlan, JewelryRequest, SourceSpan, Word
        from core.jewelry.product_scope import IntentCommand, ProductIntent, ProductScopeStore
        from core.jewelry.project import BrollSubmission, ContentSubmission
        from core.jewelry.source_catalog import SourceCatalog
        from core.jewelry.workflow import write_json

        with tempfile.TemporaryDirectory(prefix="unit_ai_broll_") as tmp:
            root = Path(tmp)
            store_root = root / "store"
            proj = init_temp_project_t(root / "proj")
            with mock.patch.dict(os.environ, {"SUNNY_STUDIO_MODE": "both"}):
                SourceCatalog(proj, store_root).initialize()
            sku = proj.add_sku("Bạch Nguyệt Quang", "ID_01")

            voice_wav = write_pcm_wav(root / "voice.wav", duration_sec=6.4)
            pkt = proj.submit_content(
                str(voice_wav),
                ContentSubmission(
                    production_date=date(2026, 11, 27),
                    script="",
                    submitted_by="Tester",
                    title="",
                    allow_empty_script=True,
                ),
            )
            cid = pkt["content_id"]

            b1 = make_synthetic_mp4(root / "clip_deo_tay.mp4", width=1080, height=1920, duration_sec=4.5, color="0x114488")
            b2 = make_synthetic_mp4(root / "clip_soi_den.mp4", width=1080, height=1920, duration_sec=4.5, color="0x228844")
            proj.submit_broll(
                [str(b1), str(b2)],
                BrollSubmission(
                    sku_id=sku["sku_id"],
                    shoot_date=date(2026, 11, 27),
                    owner_reference="Tester",
                    metadata_confirmed=True,
                    attributes={"color": "Trắng"},
                ),
            )
            items = proj.broll_metadata_index().get("items", [])
            sha_by_name = {it["file_name"]: it["sha256"] for it in items}
            sha_a = sha_by_name["clip_deo_tay.mp4"]
            sha_b = sha_by_name["clip_soi_den.mp4"]

            with mock.patch.dict(os.environ, {"SUNNY_STUDIO_MODE": "both"}):
                cat = SourceCatalog(proj, store_root)
                with cat.transaction():
                    cat.save_record(
                        "links",
                        cid,
                        0,
                        {
                            "content_id": cid,
                            "script_hash": pkt["script_hash"],
                            "source_hashes": [sha_a, sha_b],
                            "allow_library": False,
                        },
                    )
                ProductScopeStore(proj).save_intent(
                    IntentCommand(
                        project_root=str(proj.root),
                        content_id=cid,
                        script_hash=pkt["script_hash"],
                        expected_revision=0,
                        confirmed=True,
                        intent=ProductIntent(
                            primary_sku_id=sku["sku_id"],
                            allowed_sku_ids=[sku["sku_id"]],
                            source_hashes=[sha_a, sha_b],
                            reuse_sources=True,
                            note="Unit test AI director SKU lock",
                        ),
                    )
                )

            j_mgr = JewelryJobs(store_root)
            AIConnections(store_root).save_settings(AIConnectionSettings(provider="codex", codex_model="gpt-6.2-sol"))
            req = JewelryRequest(
                voice_dir=str(proj.voice),
                broll_dir=str(proj.broll),
                output_dir=str(proj.delivery / "2026-11-27"),
                script_mode="package",
                project_root=str(proj.root),
                production_date="2026-11-27",
                content_ids=[cid],
                music_mode="none",
            )
            batch = j_mgr.create(req, replace_completed=True)
            job_id = batch["jobs"][0]["job_id"]
            job = j_mgr.get(job_id)

            ap = AudioEditPlan(
                source_path=pkt["audio_path"],
                source_name=pkt["audio_name"],
                source_hash=pkt["audio_hash"],
                original_duration_us=6_400_000,
                spans=[SourceSpan(source_start_us=0, target_start_us=0, duration_us=6_400_000)],
                removed=[],
                mapped_words=[
                    Word(start_us=0, end_us=1_000_000, text="Đầu"),
                    Word(start_us=1_050_000, end_us=2_100_000, text="tiên"),
                    Word(start_us=2_150_000, end_us=3_100_000, text="đeo"),
                    Word(start_us=3_120_000, end_us=3_300_000, text="tay."),
                    Word(start_us=3_400_000, end_us=4_500_000, text="Sau"),
                    Word(start_us=4_600_000, end_us=5_500_000, text="đó"),
                    Word(start_us=5_550_000, end_us=6_350_000, text="soi đèn."),
                ],
                sheet_status="not_provided",
                sheet_exception="Hồ sơ chỉ có audio; dùng giọng đọc làm phụ đề",
            )
            ap_path = j_mgr.base.folder(job_id) / "local_audio_r0.json"
            ap_path.parent.mkdir(parents=True, exist_ok=True)
            write_json(ap_path, ap.model_dump())
            job = j_mgr._update(
                job,
                "audio_ready",
                "Audio ready for AI semantic test",
                audio_plan_path=str(ap_path),
                verification={"timing_source": "recognized_words", "audio_engine": "groq_whisper", "recognized_word_count": 7},
            )

            vision_calls = 0
            director_calls = 0

            class _FakeAIProvider:
                name = "codex"

                def default_model(self) -> str:
                    return "gpt-6.2-sol"

                def health(self, *, active_check: bool = False) -> ProviderHealth:
                    return ProviderHealth(
                        provider="codex",
                        state="connected",
                        installed=True,
                        configured=True,
                        active_model="gpt-6.2-sol",
                    )

                def complete(self, creq):
                    nonlocal vision_calls, director_calls
                    if creq.images:
                        vision_calls += 1
                        payload = {
                            "items": [
                                {
                                    "sha256": sha_a,
                                    "scene_summary": "Cận cảnh đeo vòng ngọc lên tay dưới ánh sáng nhẹ",
                                    "tags": ["đeo tay", "cận cảnh", "vòng ngọc"],
                                    "visual_mood": "sang trọng",
                                },
                                {
                                    "sha256": sha_b,
                                    "scene_summary": "Soi đèn pin kiểm tra độ trong xuyên thấu của đá",
                                    "tags": ["soi đèn", "xuyên thấu", "độ trong"],
                                    "visual_mood": "chi tiết",
                                },
                            ]
                        }
                        return CompletionResult(ok=True, provider="codex", model="gpt-6.2-sol", parsed_json=payload, text=json.dumps(payload))
                    director_calls += 1
                    payload = {
                        "assignments": [
                            {"beat_index": 0, "clip_id": sha_b[:12], "reason": "Hợp đoạn đầu thử nghiệm"},
                            {"beat_index": 1, "clip_id": sha_a[:12], "reason": "Hợp đoạn tiếp theo"},
                            {"beat_index": 2, "clip_id": "deadbeef1234", "reason": "Ngoài giỏ"},
                        ]
                    }
                    return CompletionResult(ok=True, provider="codex", model="gpt-6.2-sol", parsed_json=payload, text=json.dumps(payload))

            library = ProjectLibrary(proj, store_root)
            with (
                mock.patch.dict(
                    os.environ,
                    {"CAPCUT_JEWELRY_OFFLINE_AUDIO": "0", "SUNNY_DISABLE_AI_BROLL_MATCH": "0", "SUNNY_STUDIO_MODE": "both"},
                ),
                mock.patch.object(ai_broll_matcher, "get_provider", return_value=_FakeAIProvider()),
            ):
                planned = product_planning.auto_plan(j_mgr, job, req, library, use_ai_semantic=True)

            self.assertEqual(vision_calls, 1)
            self.assertEqual(director_calls, 1)
            summary = planned.verification["auto_plan_summary"]
            self.assertEqual(summary["ai_report"]["vision"]["analyzed_now"], 2)
            self.assertEqual(summary["ai_report"]["director"]["matched_beats"], 2)

            plan_obj = json.loads(Path(planned.plan_path).read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(plan_obj["shots"]), 2)
            self.assertEqual(plan_obj["shots"][0]["asset"]["sha256"], sha_b)
            self.assertEqual(plan_obj["shots"][1]["asset"]["sha256"], sha_a)
            self.assertIn("ai_semantic", plan_obj["shots"][0]["source_evidence"])
            self.assertEqual(plan_obj["shots"][0]["source_evidence"]["ai_semantic"]["provider"], "codex")

            # Run Vision enrichment a second time -> 100% cache hit, zero extra Vision API calls
            with (
                mock.patch.dict(os.environ, {"CAPCUT_JEWELRY_OFFLINE_AUDIO": "0", "SUNNY_DISABLE_AI_BROLL_MATCH": "0"}),
                mock.patch.object(ai_broll_matcher, "get_provider", return_value=_FakeAIProvider()),
            ):
                _, vision_stats_2 = ai_broll_matcher.ensure_broll_vision_cards(
                    store_root,
                    [{"sha256": it["sha256"], "path": it["path"], "duration_us": it["duration_us"]} for it in items],
                )
            self.assertEqual(vision_calls, 1)
            self.assertEqual(vision_stats_2["cache_hits"], 2)
            self.assertEqual(vision_stats_2["analyzed_now"], 0)

    def test_openai_provider_encodes_multimodal_images(self) -> None:
        from core.jewelry.ai_providers import CompletionRequest
        from core.jewelry.ai_providers.openai_api import OpenAIProvider

        with tempfile.TemporaryDirectory(prefix="unit_oai_mm_") as tmp:
            img_path = Path(tmp) / "sheet.jpg"
            Image.new("RGB", (64, 64), (180, 120, 60)).save(img_path, format="JPEG")
            captured: dict = {}

            class _MockHTTPResp:
                status_code = 200

                def json(self):
                    return {"choices": [{"message": {"content": "{}"}}], "usage": {}}

            def fake_post(url, headers=None, json=None, **kwargs):
                captured["payload"] = json
                return _MockHTTPResp()

            prov = OpenAIProvider()
            with (
                mock.patch("core.jewelry.ai_providers.openai_api._resolve_openai_key", return_value="sk-test-123"),
                mock.patch("core.jewelry.ai_providers.openai_api.requests.post", side_effect=fake_post),
            ):
                res = prov.complete(
                    CompletionRequest(
                        prompt="Mô tả ảnh",
                        model="gpt-4o",
                        images=[img_path],
                    )
                )

            self.assertTrue(res.ok)
            content = captured["payload"]["messages"][-1]["content"]
            self.assertIsInstance(content, list)
            self.assertEqual(content[0]["type"], "text")
            self.assertEqual(content[1]["type"], "image_url")
            self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))

    def test_sentence_first_beats_snaps_to_sentence_and_clause_starts_within_bounds(self) -> None:
        from core.jewelry.audio_timing import build_sentence_first_beats
        from core.jewelry.models import Word

        # Sentence 1 (~4.3s), Sentence 2 (~4.2s) starting with '4.', Sentence 3 (~4.2s) with compound words
        tokens = [
            # 0.00 -> 4.30s
            (0.05, 0.45, "Đây"), (0.46, 0.70, "là"), (0.72, 1.15, "những"), (1.16, 1.60, "lưu"),
            (1.62, 2.00, "ý"), (2.02, 2.50, "dưỡng"), (2.52, 3.10, "vòng"), (3.12, 3.60, "rất"),
            (3.62, 4.30, "đẹp."),
            # 4.70 -> 8.90s (numbered sentence start '4.')
            (4.70, 5.05, "4."), (5.06, 5.45, "Không"), (5.46, 5.85, "đeo"), (5.86, 6.25, "khi"),
            (6.26, 6.75, "chơi"), (6.76, 7.25, "thể"), (7.26, 7.80, "thao,"), (7.82, 8.35, "tập"),
            (8.36, 8.90, "gym."),
            # 9.20 -> 13.50s (capitalized sentence without punctuation at end)
            (9.20, 9.65, "Cuối"), (9.66, 10.10, "cùng,"), (10.15, 10.65, "đeo"), (10.66, 11.20, "trang"),
            (11.21, 11.75, "sức"), (11.76, 12.25, "giúp"), (12.26, 12.70, "có"), (12.71, 13.05, "sức"),
            (13.06, 13.50, "sống."),
        ]
        words = [
            Word(start_us=round(s * 1_000_000), end_us=round(e * 1_000_000), text=t)
            for s, e, t in tokens
        ]
        beats, report = build_sentence_first_beats(
            words,
            total_duration_us=13_500_000,
            minimum_us=3_500_000,
            target_us=4_500_000,
            maximum_us=6_000_000,
        )
        self.assertEqual(report["mode"], "sentence_first_word_boundaries")
        self.assertEqual(report["inside_word_count"], 0)
        self.assertEqual(len(beats), 3)
        self.assertGreaterEqual(report["sentence_cut_count"], 2)
        for idx, b in enumerate(beats):
            self.assertLessEqual(b["duration_us"], 6_000_000 + 33_334)
            if idx < len(beats) - 1:
                self.assertGreaterEqual(b["duration_us"], 3_500_000 - 33_334)
        self.assertEqual(sum(b["duration_us"] for b in beats), 13_500_000)
        self.assertTrue(beats[0]["spoken_text"].endswith("đẹp."))
        self.assertTrue(beats[1]["spoken_text"].startswith("4. Không"))
        self.assertTrue(beats[1]["spoken_text"].endswith("gym."))
        self.assertTrue(beats[2]["spoken_text"].startswith("Cuối cùng,"))

    def test_sentence_first_beats_handles_long_silent_gap_without_failing(self) -> None:
        from core.jewelry.audio_timing import build_sentence_first_beats
        from core.jewelry.models import Word

        words = [
            Word(start_us=100_000, end_us=600_000, text="Mở"),
            Word(start_us=650_000, end_us=1_200_000, text="đầu."),
            # 12.8s gap with no words
            Word(start_us=14_000_000, end_us=14_500_000, text="Kết"),
            Word(start_us=14_550_000, end_us=15_000_000, text="thúc."),
        ]
        beats, report = build_sentence_first_beats(
            words,
            total_duration_us=15_000_000,
            minimum_us=3_500_000,
            target_us=4_500_000,
            maximum_us=6_000_000,
        )
        self.assertEqual(report["mode"], "sentence_first_word_boundaries")
        self.assertGreaterEqual(len(beats), 3)
        for idx, b in enumerate(beats):
            self.assertLessEqual(b["duration_us"], 6_000_000 + 33_334)
            if idx < len(beats) - 1:
                self.assertGreaterEqual(b["duration_us"], 3_500_000 - 33_334)


if __name__ == "__main__":
    unittest.main()
