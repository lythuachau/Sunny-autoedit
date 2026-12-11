"""Unit & integration tests for OpenAI GPT SRT AI Agent, CapCut multi-color spans, and full workspace auto-persistence."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from core.jewelry.elevenlabs_stt import (
    ElevenLabsSttParams,
    ElevenLabsSttService,
    PostProcessConfig,
    SubtitleStyleConfig,
    build_elevenlabs_multipart_fields,
    insert_srt_into_draft,
)
from core.jewelry.srt_ai_agent import (
    DEFAULT_GPT_SRT_MODEL,
    DEFAULT_GPT_SRT_MODELS,
    AiReviewConfig,
    SrtAiAgentError,
    build_capcut_multicolor_styles,
    list_available_gpt_srt_models,
    review_cues_with_gpt,
)


def _make_minimal_capcut_draft(root: Path, name: str = "AI_SRT_Test_Draft") -> Path:
    ddir = root / name
    ddir.mkdir(parents=True, exist_ok=True)
    draft_content = {
        "canvas_config": {"width": 1080, "height": 1920, "ratio": "9:16"},
        "duration": 10_000_000,
        "fps": 30,
        "id": "DRAFT-AI-TEST-001",
        "materials": {"texts": [], "videos": [], "audios": []},
        "tracks": [],
    }
    (ddir / "draft_content.json").write_text(
        json.dumps(draft_content, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (ddir / "draft_meta_info.json").write_text(
        json.dumps({"draft_id": "DRAFT-AI-TEST-001", "draft_name": name}, ensure_ascii=False),
        encoding="utf-8",
    )
    return ddir


class TestSrtAiAgentAndPersistence(unittest.TestCase):
    def test_elevenlabs_never_sends_entity_detection_or_keyterms(self) -> None:
        # Legacy keyterms / entity_detection keys must be tolerated silently and NEVER transmitted to ElevenLabs
        p = ElevenLabsSttParams(
            model_id="scribe_v3",
            entity_detection="offensive_language",
            keyterms=["Sunny Gems", "Vàng 18K"],
        )
        fields, canonical = build_elevenlabs_multipart_fields(p)
        keys = {k for k, _ in fields}
        self.assertNotIn("entity_detection", keys)
        self.assertNotIn("keyterms", keys)
        self.assertEqual(canonical["entity_detection"], [])
        self.assertNotIn("keyterms", canonical)

    def test_single_gpt_call_violation_red_and_custom_highlight_priority(self) -> None:
        cues = [
            {
                "index": 1,
                "start_us": 0,
                "end_us": 3_000_000,
                "text": "Nhẫn vàng 18K cam kết trị dứt điểm phong thủy",
            },
            {
                "index": 2,
                "start_us": 3_100_000,
                "end_us": 6_000_000,
                "text": "Chỉ có 12 chiếc chế tác riêng hôm nay",
            },
        ]
        captured_calls: list[dict[str, Any]] = []

        def _fake_gpt(url: str, headers: dict[str, str], payload: dict[str, Any], timeout_s: float) -> dict[str, Any]:
            captured_calls.append({"url": url, "headers": headers, "payload": payload})
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "cues": [
                                        {
                                            "i": 1,
                                            "violations": [
                                                {"phrase": "cam kết", "reason": "Cam kết tuyệt đối TikTok"},
                                                {"phrase": "trị dứt điểm", "reason": "Công dụng chữa trị"},
                                            ],
                                            "highlights": ["vàng 18K", "cam kết"],
                                        },
                                        {
                                            "i": 2,
                                            "violations": [],
                                            "highlights": ["12 chiếc"],
                                        },
                                    ]
                                },
                                ensure_ascii=False,
                            )
                        }
                    }
                ]
            }

        cfg_red = AiReviewConfig(
            gpt_model="gpt-4.1-mini",
            violation_mode="highlight_red",
            violation_color="#FF3B30",
            highlight_enabled=True,
            highlight_color="#00E5FF",
            highlight_prompt="Tô màu chất liệu và số lượng giới hạn",
        )
        res = review_cues_with_gpt(cues, cfg_red, api_key="sk-test-123", http_post_fn=_fake_gpt)
        self.assertTrue(res["ran_ai"])
        self.assertEqual(len(captured_calls), 1, "Violation review and highlight must combine into 1 single GPT call")
        self.assertEqual(captured_calls[0]["payload"]["model"], "gpt-4.1-mini")
        self.assertEqual(captured_calls[0]["payload"]["temperature"], 0.1)

        spans_c1 = res["cue_spans"]["1"]
        # `vàng 18K` highlighted cyan (#00E5FF); `cam kết` & `trị dứt điểm` red (#FF3B30); overlapping `cam kết` highlight skipped!
        self.assertEqual([s["kind"] for s in spans_c1], ["highlight", "violation", "violation"])
        self.assertEqual(spans_c1[0]["color"], "#00E5FF")
        self.assertEqual(spans_c1[0]["phrase"], "vàng 18K")
        self.assertEqual(spans_c1[1]["color"], "#FF3B30")
        self.assertEqual(spans_c1[1]["phrase"], "cam kết")
        self.assertEqual(spans_c1[2]["phrase"], "trị dứt điểm")
        self.assertEqual(res["report"]["violation_count"], 2)
        self.assertEqual(res["report"]["highlight_count"], 2)

        # Masking mode `mask_stars` replaces violating phrases with `***` while preserving custom highlights + GPT-5 omits temperature
        captured_calls.clear()
        cfg_mask = AiReviewConfig(
            gpt_model="gpt-5-mini",
            violation_mode="mask_stars",
            highlight_enabled=True,
            highlight_color="#FFD84D",
        )
        res_mask = review_cues_with_gpt(cues, cfg_mask, api_key="sk-test-123", http_post_fn=_fake_gpt)
        self.assertNotIn("temperature", captured_calls[0]["payload"])
        self.assertEqual(res_mask["cues"][0]["text"], "Nhẫn vàng 18K *** *** phong thủy")
        self.assertEqual(len(res_mask["cue_spans"]["1"]), 1)
        self.assertEqual(res_mask["cue_spans"]["1"][0]["phrase"], "vàng 18K")
        self.assertEqual(res_mask["cue_spans"]["1"][0]["color"], "#FFD84D")

    def test_capcut_multicolor_spans_injection_and_ai_review_service_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sunny_ai_srt_") as tmp:
            root = Path(tmp)
            draft_dir = _make_minimal_capcut_draft(root)
            srt_text = (
                "1\n00:00:00,000 --> 00:00:03,000\n"
                "Nhẫn vàng 18K cam kết sáng đẹp\n\n"
                "2\n00:00:03,200 --> 00:00:05,500\n"
                "Chỉ có 12 chiếc hôm nay\n"
            )
            style = SubtitleStyleConfig(color="#FFFFFF", size=8.0, border_width=10.0, shadow=True)

            studio = SimpleNamespace(
                store_root=root / "store",
                mode="editor-local",
                _load_form_preferences=lambda: {"stt_glossary": "mốt => Mohs"},
            )
            svc = ElevenLabsSttService(studio)

            def _fake_gpt(url: str, headers: dict[str, str], payload: dict[str, Any], timeout_s: float) -> dict[str, Any]:
                return {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "cues": [
                                            {
                                                "i": 1,
                                                "violations": [{"phrase": "cam kết", "reason": "Cam kết tuyệt đối"}],
                                                "highlights": ["vàng 18K"],
                                            },
                                            {"i": 2, "violations": [], "highlights": ["12 chiếc"]},
                                        ]
                                    },
                                    ensure_ascii=False,
                                )
                            }
                        }
                    ]
                }

            res = svc.run_ai_review_on_srt(
                {
                    "draft_path": str(draft_dir),
                    "srt_text": srt_text,
                    "openai_api_key": "sk-test-ai-review",
                    "apply_to_draft": True,
                    "style": style.model_dump(),
                    "ai_review": {
                        "gpt_model": "gpt-4.1-mini",
                        "violation_mode": "highlight_red",
                        "violation_color": "#FF3B30",
                        "highlight_enabled": True,
                        "highlight_color": "#FFD84D",
                        "highlight_prompt": "Tô màu chất liệu và số lượng",
                    },
                },
                http_post_fn=_fake_gpt,
            )
            self.assertTrue(res["ok"])
            self.assertTrue(res["applied_to_draft"])
            self.assertEqual(res["ai_review_report"]["violation_count"], 1)
            self.assertEqual(res["ai_review_report"]["highlight_count"], 2)

            # Inspect injected CapCut draft_content.json text materials for exact contiguous multi-color styles[]
            saved_draft = json.loads((draft_dir / "draft_content.json").read_text(encoding="utf-8"))
            texts = saved_draft["materials"]["texts"]
            self.assertEqual(len(texts), 2)
            c1_content = json.loads(texts[0]["content"])
            c1_text = c1_content["text"]
            c1_styles = c1_content["styles"]
            # Contiguous full coverage [0 .. len(text)] with multiple distinct RGB colors!
            self.assertEqual(c1_styles[0]["range"][0], 0)
            self.assertEqual(c1_styles[-1]["range"][1], len(c1_text))
            for idx in range(len(c1_styles) - 1):
                self.assertEqual(c1_styles[idx]["range"][1], c1_styles[idx + 1]["range"][0])
            colors = [tuple(st["fill"]["content"]["solid"]["color"]) for st in c1_styles]
            self.assertGreaterEqual(len(set(colors)), 3, f"Expected white + yellow + red colors, got {colors}")
            # Regression guard: EVERY style run (not only index 0!) must preserve CapCut shadows & strokes!
            self.assertGreaterEqual(len(c1_styles), 3)
            for run_idx, st in enumerate(c1_styles):
                self.assertIn("shadows", st, f"Style run #{run_idx} lost shadows in CapCut multi-color caption")
                self.assertEqual(len(st["shadows"]), 1, f"Style run #{run_idx} must have exactly 1 shadow")
                sh = st["shadows"][0]
                self.assertAlmostEqual(sh["alpha"], 1.0, places=3)
                self.assertAlmostEqual(sh["distance"], 5.0, places=3)
                self.assertAlmostEqual(sh["angle"], -45.0, places=3)
                self.assertEqual(sh["content"]["solid"]["color"], [0.0, 0.0, 0.0])
                self.assertIn("strokes", st, f"Style run #{run_idx} lost strokes in CapCut multi-color caption")
            # Cue 2 also splits into 3 runs ("Chỉ có ", "12 chiếc", " hôm nay") — every run must keep shadow!
            c2_styles = json.loads(texts[1]["content"])["styles"]
            self.assertEqual(len(c2_styles), 3)
            self.assertTrue(all(len(st.get("shadows") or []) == 1 for st in c2_styles))

    def test_workspace_prefs_auto_persist_across_service_restarts(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sunny_prefs_") as tmp:
            root = Path(tmp)
            studio = SimpleNamespace(
                store_root=root / "store",
                mode="editor-local",
                _load_form_preferences=lambda: {},
            )
            svc1 = ElevenLabsSttService(studio)
            svc1.save_workspace_prefs(
                {
                    "ui_theme": "rubber-hose",
                    "aura_element": "sunny",
                    "active_mode": "srt",
                    "active_profile_id": "review_vi_standard",
                    "bypass_cache": True,
                    "always_new_track": True,
                    "editor_view": "raw",
                    "playback_rate": 1.25,
                    "working_config": {
                        "stt": {"model_id": "scribe_v3", "max_lines": 1, "language_code": "vi"},
                        "ai_review": {
                            "gpt_model": "gpt-5-mini",
                            "violation_mode": "mask_stars",
                            "violation_rules": "Cấm nhắc Zalo và cam kết 100%",
                            "highlight_enabled": True,
                            "highlight_color": "#00FFAA",
                            "highlight_prompt": "Tô màu giá bán và chất liệu vàng",
                        },
                        "style": {"size": 9.5, "y_percent": -20.0},
                    },
                }
            )

            # Simulate complete localhost server restart with brand-new ElevenLabsSttService instance
            svc2 = ElevenLabsSttService(studio)
            boot = svc2.bootstrap()
            prefs = boot["workspace_prefs"]
            self.assertEqual(prefs["ui_theme"], "rubber-hose")
            self.assertEqual(prefs["aura_element"], "sunny")
            self.assertEqual(prefs["active_mode"], "srt")
            self.assertEqual(prefs["active_profile_id"], "review_vi_standard")
            self.assertTrue(prefs["bypass_cache"])
            self.assertTrue(prefs["always_new_track"])
            self.assertEqual(prefs["editor_view"], "raw")
            self.assertEqual(prefs["playback_rate"], 1.25)
            ai_saved = prefs["working_config"]["ai_review"]
            self.assertEqual(ai_saved["gpt_model"], "gpt-5-mini")
            self.assertEqual(ai_saved["violation_mode"], "mask_stars")
            self.assertEqual(ai_saved["violation_rules"], "Cấm nhắc Zalo và cam kết 100%")
            self.assertTrue(ai_saved["highlight_enabled"])
            self.assertEqual(ai_saved["highlight_color"], "#00FFAA")
            self.assertEqual(ai_saved["highlight_prompt"], "Tô màu giá bán và chất liệu vàng")
            self.assertEqual(prefs["working_config"]["stt"]["max_lines"], 1)
            self.assertEqual(prefs["working_config"]["style"]["size"], 9.5)
            self.assertEqual(prefs["working_config"]["style"]["y_percent"], -20.0)

    def test_gpt_model_catalog_uses_gpt6_defaults_and_omits_temperature(self) -> None:
        self.assertEqual(DEFAULT_GPT_SRT_MODEL, "gpt-6-luna")
        ids = [m["id"] for m in DEFAULT_GPT_SRT_MODELS]
        self.assertEqual(ids[0], "gpt-6-luna")
        for expected in ("gpt-6.2-sol", "gpt-6.1-terra", "gpt-6.2-astra", "gpt-6-sol"):
            self.assertIn(expected, ids)

        cfg = AiReviewConfig(violation_mode="highlight_red")
        self.assertEqual(cfg.gpt_model, "gpt-6-luna")

        captured: list[dict[str, Any]] = []

        def _fake_post(url: str, headers: dict[str, str], payload: dict[str, Any], timeout_s: float) -> dict[str, Any]:
            captured.append(payload)
            return {"choices": [{"message": {"content": '{"cues": []}'}}]}

        review_cues_with_gpt(
            [{"index": 1, "start_us": 0, "end_us": 1_000_000, "text": "Nhẫn vàng 18K"}],
            cfg,
            api_key="sk-test-gpt6",
            http_post_fn=_fake_post,
        )
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0]["model"], "gpt-6-luna")
        self.assertNotIn("temperature", captured[0], "GPT-6 unified reasoning models must omit temperature")

    def test_live_openai_models_fetch_filters_dedups_and_flags_expired_key(self) -> None:
        def _fake_live_get(url: str, headers: dict[str, str], timeout_s: float) -> dict[str, Any]:
            self.assertIn("Bearer sk-live-ok", headers.get("Authorization", ""))
            return {
                "data": [
                    {"id": "whisper-1"},
                    {"id": "tts-1-hd"},
                    {"id": "dall-e-3"},
                    {"id": "text-embedding-3-large"},
                    {"id": "gpt-4o-realtime-preview"},
                    {"id": "gpt-4o-audio-preview"},
                    {"id": "gpt-6.2-sol-2026-11-01"},
                    {"id": "gpt-6.2-sol"},
                    {"id": "gpt-6.2-astra"},
                    {"id": "gpt-6-luna"},
                    {"id": "gpt-4.1-mini"},
                    {"id": "gpt-7-sol"},
                ]
            }

        cat = list_available_gpt_srt_models(
            api_key="sk-live-ok",
            fetch_live=True,
            http_get_fn=_fake_live_get,
        )
        self.assertTrue(cat["live_ok"])
        self.assertFalse(cat["key_expired"])
        self.assertEqual(cat["source"], "openai_live")
        live_ids = [m["id"] for m in cat["models"]]
        self.assertEqual(live_ids[0], "gpt-6-luna")
        self.assertIn("gpt-7-sol", live_ids)
        self.assertIn("gpt-6.2-sol", live_ids)
        self.assertNotIn("gpt-6.2-sol-2026-11-01", live_ids, "Dated snapshot should dedupe against canonical alias")
        for forbidden in ("whisper-1", "tts-1-hd", "dall-e-3", "text-embedding-3-large", "gpt-4o-realtime-preview", "gpt-4o-audio-preview"):
            self.assertNotIn(forbidden, live_ids)
        self.assertLess(live_ids.index("gpt-7-sol"), live_ids.index("gpt-6.2-sol"))
        self.assertLess(live_ids.index("gpt-6.2-sol"), live_ids.index("gpt-4.1-mini"))

        def _fake_expired_get(url: str, headers: dict[str, str], timeout_s: float) -> dict[str, Any]:
            raise SrtAiAgentError(
                "OPENAI_KEY_EXPIRED",
                "Khóa OpenAI API đã hết hạn (expired_secret_key)",
                401,
            )

        exp = list_available_gpt_srt_models(
            api_key="sk-expired-key",
            fetch_live=True,
            http_get_fn=_fake_expired_get,
        )
        self.assertFalse(exp["live_ok"])
        self.assertTrue(exp["key_expired"])
        self.assertIn("expired_secret_key", exp["live_error"])
        self.assertEqual(exp["models"][0]["id"], "gpt-6-luna")

    def test_master_toggle_off_blocks_gpt_calls_while_preserving_rules_and_prefs(self) -> None:
        called = {"count": 0}

        def _must_not_be_called(*_args, **_kwargs):
            called["count"] += 1
            raise AssertionError("OpenAI GPT must NOT be called when master switch is OFF")

        cfg_off = AiReviewConfig(
            enabled=False,
            gpt_model="gpt-6-luna",
            violation_mode="mask_stars",
            violation_rules="cam kết 100%, Zalo",
            highlight_enabled=True,
            highlight_color="#00E5FF",
            highlight_prompt="Tô màu tên sản phẩm",
        )
        self.assertFalse(cfg_off.is_active())
        cues = [{"index": 1, "start_us": 0, "end_us": 2_000_000, "text": "Nhẫn vàng cam kết 100%"}]
        res = review_cues_with_gpt(cues, cfg_off, api_key="", http_post_fn=_must_not_be_called)
        self.assertFalse(res["ran_ai"])
        self.assertEqual(called["count"], 0)
        self.assertEqual(res["cues"][0]["text"], "Nhẫn vàng cam kết 100%")
        self.assertEqual(res["cue_spans"], {})

        with tempfile.TemporaryDirectory(prefix="sunny_master_off_") as tmp:
            root = Path(tmp)
            studio = SimpleNamespace(
                store_root=root / "store",
                mode="editor-local",
                _load_form_preferences=lambda: {},
            )
            svc = ElevenLabsSttService(studio)
            # Manual AI review must also reject cleanly when master switch is OFF
            from core.jewelry.elevenlabs_stt import ElevenLabsSttError

            with self.assertRaises(ElevenLabsSttError) as ctx:
                svc.run_ai_review_on_srt(
                    {
                        "srt_text": "1\n00:00:00,000 --> 00:00:02,000\nNhẫn vàng cam kết 100%\n",
                        "ai_review": cfg_off.model_dump(),
                    },
                    http_post_fn=_must_not_be_called,
                )
            self.assertEqual(ctx.exception.code, "AI_REVIEW_DISABLED")
            # Auto-persistence must preserve enabled=False alongside all sub-rules across restarts
            svc.save_workspace_prefs({"working_config": {"ai_review": cfg_off.model_dump()}})
            svc2 = ElevenLabsSttService(studio)
            saved_ai = svc2.bootstrap()["workspace_prefs"]["working_config"]["ai_review"]
            self.assertFalse(saved_ai["enabled"])
            self.assertEqual(saved_ai["violation_mode"], "mask_stars")
            self.assertTrue(saved_ai["highlight_enabled"])
            self.assertEqual(saved_ai["highlight_color"], "#00E5FF")


if __name__ == "__main__":
    unittest.main()
