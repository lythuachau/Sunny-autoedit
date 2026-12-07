"""Unit tests for M3 Workbench catalog, test_pair_12 lint fix, and full write-back."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from core.jewelry.capcut_workbench import (
    _extract_segment_color_hsl_skin,
    capcut_to_workbench,
    lint_workbench_draft,
    workbench_to_capcut,
)


class TestM3WorkbenchWriteback(unittest.TestCase):
    def test_contiguous_microsecond_voice_segments_have_zero_lint_overlap(self) -> None:
        voice_id = uuid4().hex
        vid_id = uuid4().hex
        native = {
            "id": uuid4().hex.upper(),
            "duration": 3_441_587,
            "fps": 30,
            "canvas_config": {"width": 1080, "height": 1920},
            "tracks": [
                {
                    "id": "trk_vid",
                    "name": "B-roll",
                    "type": "video",
                    "flag": 0,
                    "segments": [
                        {
                            "id": "v1",
                            "material_id": vid_id,
                            "source_timerange": {"start": 0, "duration": 3_441_587},
                            "target_timerange": {"start": 0, "duration": 3_441_587},
                            "extra_material_refs": [],
                        }
                    ],
                },
                {
                    "id": "trk_voice",
                    "name": "Voice-over",
                    "type": "audio",
                    "flag": 0,
                    "segments": [
                        {
                            "id": "a1",
                            "material_id": voice_id,
                            "source_timerange": {"start": 0, "duration": 1_050_000},
                            "target_timerange": {"start": 0, "duration": 1_050_000},
                            "extra_material_refs": [],
                        },
                        {
                            "id": "a2",
                            "material_id": voice_id,
                            "source_timerange": {"start": 2_000_000, "duration": 1_299_977},
                            "target_timerange": {"start": 1_050_000, "duration": 1_299_977},
                            "extra_material_refs": [],
                        },
                        {
                            "id": "a3",
                            "material_id": voice_id,
                            "source_timerange": {"start": 4_000_000, "duration": 1_091_610},
                            "target_timerange": {"start": 2_349_977, "duration": 1_091_610},
                            "extra_material_refs": [],
                        },
                    ],
                },
            ],
            "materials": {
                "videos": [{"id": vid_id, "path": "v.mp4", "width": 1080, "height": 1920, "duration": 4_000_000}],
                "audios": [{"id": voice_id, "name": "voice.mp3", "path": "voice.mp3", "duration": 5_000_000, "type": "extract_music"}],
            },
        }
        wb = capcut_to_workbench(
            draft_key="k_lint",
            draft_dir=Path("."),
            native=native,
            meta={"draft_id": "D1", "draft_name": "d1"},
            source_kind="local_capcut",
        )
        lint = lint_workbench_draft(None, native, wb)
        self.assertEqual(lint["overlap_count"], 0)
        self.assertEqual(lint["err_code"], 0)

    def test_extract_color_divisors_and_hsl_v2_channels(self) -> None:
        mat_idx = {
            "e_bright": (
                "effects",
                {"id": "e_bright", "type": "brightness", "value": 0.24},
            ),
            "e_sharp": (
                "effects",
                {"id": "e_sharp", "type": "sharpen", "value": 0.20},
            ),
            "h_v2": (
                "hsl",
                {
                    "id": "h_v2",
                    "type": "hsl",
                    "is_use_hsl_v2": True,
                    "channels": [
                        {"color_type": 0, "enable": True, "hue": 5, "saturation": 12, "lightness": 3},
                        {"color_type": 1, "enable": True, "hue": -4, "saturation": 10, "lightness": 6},
                    ],
                },
            ),
            "fig_smooth": (
                "effects",
                {
                    "id": "fig_smooth",
                    "type": "figure",
                    "resource_id": "7408393759580327174",
                    "value": 0.0,
                    "adjust_params": [{"name": "0", "value": 0.45}],
                },
            ),
        }
        color, hsl, skin, _ = _extract_segment_color_hsl_skin(
            ["e_bright", "e_sharp", "h_v2", "fig_smooth"], mat_idx
        )
        self.assertAlmostEqual(color["brightness"], 12.0, places=2)
        self.assertAlmostEqual(color["sharp"], 20.0, places=2)
        self.assertEqual(hsl["red"], [5, 12, 3])
        self.assertEqual(hsl["orange"], [-4, 10, 6])
        self.assertAlmostEqual(skin["smooth"], 45.0, places=1)

    def test_workbench_to_capcut_writes_color_hsl_skin_sfx_and_text_effects(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            draft_dir = Path(tmp) / "wb_writeback"
            draft_dir.mkdir(parents=True, exist_ok=True)
            voice_id = uuid4().hex
            vid_id = uuid4().hex
            txt_id = uuid4().hex
            native = {
                "id": uuid4().hex.upper(),
                "duration": 3_000_000,
                "fps": 30,
                "canvas_config": {"width": 1080, "height": 1920},
                "tracks": [
                    {
                        "id": "trk_vid",
                        "name": "B-roll",
                        "type": "video",
                        "flag": 0,
                        "segments": [
                            {
                                "id": "seg_v1",
                                "material_id": vid_id,
                                "source_timerange": {"start": 0, "duration": 3_000_000},
                                "target_timerange": {"start": 0, "duration": 3_000_000},
                                "volume": 0.0,
                                "extra_material_refs": [],
                            }
                        ],
                    },
                    {
                        "id": "trk_voice",
                        "name": "Voice-over",
                        "type": "audio",
                        "flag": 0,
                        "segments": [
                            {
                                "id": "seg_a1",
                                "material_id": voice_id,
                                "source_timerange": {"start": 0, "duration": 3_000_000},
                                "target_timerange": {"start": 0, "duration": 3_000_000},
                                "volume": 1.0,
                                "extra_material_refs": [],
                            }
                        ],
                    },
                    {
                        "id": "trk_txt",
                        "name": "Captions",
                        "type": "text",
                        "flag": 1,
                        "segments": [
                            {
                                "id": "seg_t1",
                                "material_id": txt_id,
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "extra_material_refs": [],
                            }
                        ],
                    },
                ],
                "materials": {
                    "videos": [{"id": vid_id, "path": "v.mp4", "width": 1080, "height": 1920, "duration": 3_000_000}],
                    "audios": [{"id": voice_id, "name": "voice.mp3", "path": "voice.mp3", "duration": 3_000_000, "type": "extract_music"}],
                    "texts": [{"id": txt_id, "type": "subtitle", "font_size": 10.0, "content": json.dumps({"text": "Vòng ngọc Phỉ Thúy", "styles": [{"range": [0, 18], "size": 10.0}]})}],
                    "effects": [],
                },
            }
            wb = capcut_to_workbench(
                draft_key="wb_k",
                draft_dir=draft_dir,
                native=native,
                meta={"draft_id": "WB", "draft_name": "wb"},
                source_kind="local_capcut",
            )
            wb["tracks"][0]["segments"][0]["color"] = {"brightness": 12.0, "contrast": 14.0, "sat": 10.0}
            wb["tracks"][0]["segments"][0]["hsl"] = {"orange": [4, 15, 8]}
            wb["tracks"][0]["segments"][0]["skin"] = {"smooth": 45.0, "whiten": 22.0}

            tseg = wb["tracks"][2]["segments"][0]
            tseg["keywords"] = "Phỉ Thúy"
            tseg["kwColor"] = "#FFEC17"
            tseg["text_effect"] = {"enabled": True, "effect_id": "7331666577588276485", "resource_id": "7331666577588276485"}
            tseg["glow"] = {"enabled": True, "color": "#ffd700", "intensity": 0.6}

            # Add a new SFX track & segment without material_id; verify it creates real sound material (NOT Voice-over!)
            wb["tracks"].append(
                {
                    "id": "trk_sfx_new",
                    "type": "audio",
                    "flag": 0,
                    "label": "SFX",
                    "muted": False,
                    "segments": [
                        {
                            "id": "seg_sfx_new",
                            "start": 0.5,
                            "end": 0.9,
                            "role": "sfx",
                            "sfx_id": "sfx_whoosh_soft",
                            "volume_db": -4.0,
                        }
                    ],
                }
            )

            patched = workbench_to_capcut(native, wb)
            from pyJianYingDraft import color_adjustment

            rb = color_adjustment.read_color_adjustments(patched)
            b_val = rb["segments"][0]["basic_color"]["brightness"]["ui_slider_value"]
            self.assertAlmostEqual(b_val, 12.0, places=1)
            self.assertTrue(rb["segments"][0]["hsl_channels"]["orange"]["is_active"])

            eff_types = {e["type"] for e in patched["materials"]["effects"]}
            self.assertIn("figure", eff_types)
            self.assertIn("makeup_root", eff_types)
            self.assertIn("text_effect", eff_types)
            self.assertIn("bloom", eff_types)

            sfx_trk = next(t for t in patched["tracks"] if t["id"] == "trk_sfx_new")
            sfx_mid = sfx_trk["segments"][0]["material_id"]
            self.assertNotEqual(sfx_mid, voice_id)
            sfx_mat = next(m for m in patched["materials"]["audios"] if m["id"] == sfx_mid)
            self.assertEqual(sfx_mat["type"], "sound")
            self.assertTrue(Path(sfx_mat["path"]).is_file())

    def test_text_keyword_highlight_roundtrip_mid_and_start_of_string(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            draft_dir = Path(tmp) / "wb_kw_rt"
            draft_dir.mkdir(parents=True, exist_ok=True)
            txt_id = uuid4().hex
            text_val = "Độ cứng vòng đá tự nhiên"
            native = {
                "id": uuid4().hex.upper(),
                "duration": 2_000_000,
                "fps": 30,
                "canvas_config": {"width": 1080, "height": 1920},
                "tracks": [
                    {
                        "id": "trk_txt",
                        "name": "Captions",
                        "type": "text",
                        "flag": 1,
                        "segments": [
                            {
                                "id": "seg_t1",
                                "material_id": txt_id,
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "extra_material_refs": [],
                            }
                        ],
                    }
                ],
                "materials": {
                    "texts": [
                        {
                            "id": txt_id,
                            "type": "subtitle",
                            "font_size": 10.0,
                            "content": json.dumps(
                                {
                                    "text": text_val,
                                    "styles": [
                                        {
                                            "range": [0, len(text_val)],
                                            "size": 10.0,
                                            "bold": True,
                                            "fill": {"content": {"solid": {"color": [1.0, 1.0, 1.0]}}},
                                        }
                                    ],
                                }
                            ),
                        }
                    ],
                    "effects": [],
                },
            }
            for kw in ("vòng đá", "Độ cứng"):
                wb = capcut_to_workbench(
                    draft_key="kw_k",
                    draft_dir=draft_dir,
                    native=native,
                    meta={"draft_id": "KW", "draft_name": "kw"},
                    source_kind="local_capcut",
                )
                wb["tracks"][0]["segments"][0]["keywords"] = kw
                wb["tracks"][0]["segments"][0]["kwColor"] = "#FFEC17"
                patched = workbench_to_capcut(native, wb)
                reopened = capcut_to_workbench(
                    draft_key="kw_k",
                    draft_dir=draft_dir,
                    native=patched,
                    meta={"draft_id": "KW", "draft_name": "kw"},
                    source_kind="local_capcut",
                )
                tseg = reopened["tracks"][0]["segments"][0]
                self.assertEqual(tseg["color"].lower(), "#ffffff", f"failed for kw={kw!r}")
                self.assertEqual(tseg["kwColor"].lower(), "#ffec17", f"failed for kw={kw!r}")
                self.assertEqual(tseg["keywords"], kw, f"failed for kw={kw!r}")

    def test_sync_video_color_alias_preference_filter_and_short_segments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            draft_dir = Path(tmp) / "wb_flt"
            draft_dir.mkdir(parents=True, exist_ok=True)
            vid_id = uuid4().hex
            txt1 = uuid4().hex
            txt2 = uuid4().hex
            native = {
                "id": uuid4().hex.upper(),
                "duration": 2_000_000,
                "fps": 30,
                "canvas_config": {"width": 1080, "height": 1920},
                "tracks": [
                    {
                        "id": "trk_vid",
                        "name": "B-roll",
                        "type": "video",
                        "flag": 0,
                        "segments": [
                            {
                                "id": "seg_v1",
                                "material_id": vid_id,
                                "source_timerange": {"start": 0, "duration": 2_000_000},
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "volume": 0.0,
                                "extra_material_refs": [],
                            }
                        ],
                    },
                    {
                        "id": "trk_txt",
                        "name": "Captions",
                        "type": "text",
                        "flag": 1,
                        "segments": [
                            {"id": "t1", "material_id": txt1, "target_timerange": {"start": 0, "duration": 33_333}, "extra_material_refs": []},
                            {"id": "t2", "material_id": txt2, "target_timerange": {"start": 33_333, "duration": 33_334}, "extra_material_refs": []},
                        ],
                    },
                ],
                "materials": {
                    "videos": [{"id": vid_id, "path": "v.mp4", "width": 1080, "height": 1920, "duration": 2_000_000}],
                    "texts": [
                        {"id": txt1, "type": "subtitle", "content": json.dumps({"text": "A", "styles": [{"range": [0, 1]}]})},
                        {"id": txt2, "type": "subtitle", "content": json.dumps({"text": "B", "styles": [{"range": [0, 1]}]})},
                    ],
                    "effects": [],
                },
            }
            wb = capcut_to_workbench(
                draft_key="flt_k",
                draft_dir=draft_dir,
                native=native,
                meta={"draft_id": "FLT", "draft_name": "flt"},
                source_kind="local_capcut",
            )
            # Contiguous 1-frame (<50ms) text segments must not overlap
            t_segs = wb["tracks"][1]["segments"]
            self.assertLessEqual(t_segs[0]["end"], t_segs[1]["start"])

            # Alias delta preference (vignetting=33.0 before vignette=0.0) & filter round-trip
            wb["tracks"][0]["segments"][0]["color"] = {"vignetting": 33.0, **wb["tracks"][0]["segments"][0]["color"]}
            wb["tracks"][0]["segments"][0]["filter"] = {
                "name": "Vàng Ấm",
                "intensity": 75.0,
                "resource_id": "7012345",
            }
            patched = workbench_to_capcut(native, wb)
            from pyJianYingDraft import color_adjustment

            rb = color_adjustment.read_color_adjustments(patched)
            vig_val = rb["segments"][0]["basic_color"]["vignetting"]["ui_slider_value"]
            self.assertAlmostEqual(vig_val, 33.0, places=1)

            reopened = capcut_to_workbench(
                draft_key="flt_k",
                draft_dir=draft_dir,
                native=patched,
                meta={"draft_id": "FLT", "draft_name": "flt"},
                source_kind="local_capcut",
            )
            self.assertEqual(
                reopened["tracks"][0]["segments"][0]["filter"],
                {"name": "Vàng Ấm", "intensity": 75.0, "resource_id": "7012345"},
            )

    def test_capcut_to_workbench_sfx_role_precedence_and_glow_color_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            draft_dir = Path(tmp) / "wb_sfx_glow"
            draft_dir.mkdir(parents=True, exist_ok=True)
            txt_id = uuid4().hex
            voice_id = uuid4().hex
            orig_id = uuid4().hex
            sfx_sound_id = uuid4().hex
            sfx_cat_id = uuid4().hex
            bgm_short_id = uuid4().hex
            native = {
                "id": uuid4().hex.upper(),
                "duration": 3_000_000,
                "fps": 30,
                "canvas_config": {"width": 1080, "height": 1920},
                "tracks": [
                    {
                        "id": "trk_txt",
                        "name": "Captions",
                        "type": "text",
                        "flag": 1,
                        "segments": [
                            {
                                "id": "seg_t1",
                                "material_id": txt_id,
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "extra_material_refs": [],
                            }
                        ],
                    },
                    {
                        "id": "trk_voice_mixed",
                        "name": "Audio Voice #2",
                        "type": "audio",
                        "flag": 0,
                        "segments": [
                            {
                                "id": "seg_voice",
                                "material_id": voice_id,
                                "source_timerange": {"start": 0, "duration": 2_000_000},
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "extra_material_refs": [],
                            },
                            {
                                "id": "seg_sfx_on_voice_trk",
                                "material_id": sfx_sound_id,
                                "source_timerange": {"start": 0, "duration": 366_700},
                                "target_timerange": {"start": 0, "duration": 366_700},
                                "extra_material_refs": [],
                            },
                        ],
                    },
                    {
                        "id": "trk_giong",
                        "name": "Audio · Giọng đọc",
                        "type": "audio",
                        "flag": 0,
                        "segments": [
                            {
                                "id": "seg_orig_sound",
                                "material_id": orig_id,
                                "source_timerange": {"start": 0, "duration": 1_500_000},
                                "target_timerange": {"start": 0, "duration": 1_500_000},
                                "extra_material_refs": [],
                            },
                            {
                                "id": "seg_sfx_cat",
                                "material_id": sfx_cat_id,
                                "source_timerange": {"start": 500_000, "duration": 400_000},
                                "target_timerange": {"start": 500_000, "duration": 400_000},
                                "extra_material_refs": [],
                            },
                        ],
                    },
                    {
                        "id": "trk_bgm",
                        "name": "Audio · Nhạc nền",
                        "type": "audio",
                        "flag": 0,
                        "segments": [
                            {
                                "id": "seg_bgm_short",
                                "material_id": bgm_short_id,
                                "source_timerange": {"start": 0, "duration": 2_000_000},
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "extra_material_refs": [],
                            }
                        ],
                    },
                ],
                "materials": {
                    "texts": [
                        {
                            "id": txt_id,
                            "type": "subtitle",
                            "font_size": 12.0,
                            "content": json.dumps({"text": "Ngọc đẹp", "styles": [{"range": [0, 8], "size": 12.0}]}),
                        }
                    ],
                    "audios": [
                        {"id": voice_id, "name": "voice_main.wav", "path": "voice_main.wav", "duration": 2_000_000, "type": "extract_music"},
                        {"id": sfx_sound_id, "name": "Whoosh Mềm", "path": "whoosh_soft.wav", "duration": 366_700, "type": "sound", "category_id": "sound_effects"},
                        {"id": orig_id, "name": "sfx_named_orig.wav", "path": "sfx_named_orig.wav", "duration": 1_500_000, "type": "video_original_sound"},
                        {"id": sfx_cat_id, "name": "chime.wav", "path": "chime.wav", "duration": 400_000, "type": "extract_music", "category_id": "sound_effects"},
                        {"id": bgm_short_id, "name": "bgm_loop.mp3", "path": "bgm_loop.mp3", "duration": 2_000_000, "type": "music"},
                    ],
                    "effects": [],
                },
            }
            wb = capcut_to_workbench(
                draft_key="sfx_glow_k",
                draft_dir=draft_dir,
                native=native,
                meta={"draft_id": "SG", "draft_name": "sg"},
                source_kind="local_capcut",
            )
            by_seg = {s["id"]: s for t in wb["tracks"] for s in t["segments"]}
            self.assertEqual(by_seg["seg_voice"]["role"], "voice")
            self.assertEqual(by_seg["seg_sfx_on_voice_trk"]["role"], "sfx")
            self.assertEqual(by_seg["seg_orig_sound"]["role"], "voice")
            self.assertEqual(by_seg["seg_sfx_cat"]["role"], "sfx")
            self.assertEqual(by_seg["seg_bgm_short"]["role"], "music")

            wb["tracks"][0]["segments"][0]["glow"] = {
                "enabled": True,
                "effect_id": "7275977688924295736",
                "resource_id": "7275977688924295736",
                "color": "#00ffcc",
                "intensity": 0.85,
            }
            patched = workbench_to_capcut(native, wb)
            reopened = capcut_to_workbench(
                draft_key="sfx_glow_k",
                draft_dir=draft_dir,
                native=patched,
                meta={"draft_id": "SG", "draft_name": "sg"},
                source_kind="local_capcut",
            )
            rt_glow = reopened["tracks"][0]["segments"][0]["glow"]
            self.assertIsNotNone(rt_glow)
            self.assertTrue(rt_glow["enabled"])
            self.assertEqual(rt_glow["color"], "#00ffcc")
            self.assertAlmostEqual(rt_glow["intensity"], 0.85, places=3)

    def test_capcut_to_workbench_unnamed_track_music_precedence_and_glow_zero_intensity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            draft_dir = Path(tmp) / "wb_unnamed_audio_glow_zero"
            draft_dir.mkdir(parents=True, exist_ok=True)
            txt_id = uuid4().hex
            music_id = uuid4().hex
            ext_music_id = uuid4().hex
            voice_rec_id = uuid4().hex
            native = {
                "id": uuid4().hex.upper(),
                "duration": 5_000_000,
                "fps": 30,
                "canvas_config": {"width": 1080, "height": 1920},
                "tracks": [
                    {
                        "id": "trk_txt",
                        "name": "Captions",
                        "type": "text",
                        "flag": 1,
                        "segments": [
                            {
                                "id": "seg_t1",
                                "material_id": txt_id,
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "extra_material_refs": [],
                            }
                        ],
                    },
                    {
                        "id": "trk_unnamed_audio",
                        "name": "",
                        "type": "audio",
                        "flag": 0,
                        "segments": [
                            {
                                "id": "seg_unnamed_music_type",
                                "material_id": music_id,
                                "source_timerange": {"start": 0, "duration": 2_000_000},
                                "target_timerange": {"start": 0, "duration": 2_000_000},
                                "extra_material_refs": [],
                            },
                            {
                                "id": "seg_unnamed_bgm_name",
                                "material_id": ext_music_id,
                                "source_timerange": {"start": 0, "duration": 2_500_000},
                                "target_timerange": {"start": 2_000_000, "duration": 2_500_000},
                                "extra_material_refs": [],
                            },
                            {
                                "id": "seg_unnamed_extract_voice",
                                "material_id": voice_rec_id,
                                "source_timerange": {"start": 0, "duration": 2_000_000},
                                "target_timerange": {"start": 4_500_000, "duration": 2_000_000},
                                "extra_material_refs": [],
                            },
                        ],
                    },
                ],
                "materials": {
                    "texts": [
                        {
                            "id": txt_id,
                            "type": "subtitle",
                            "font_size": 12.0,
                            "content": json.dumps({"text": "Vòng phỉ thúy", "styles": [{"range": [0, 13], "size": 12.0}]}),
                        }
                    ],
                    "audios": [
                        {"id": music_id, "name": "dreamy_piano.mp3", "path": "dreamy_piano.mp3", "duration": 2_000_000, "type": "music"},
                        {"id": ext_music_id, "name": "nhac_nen_bgm.mp3", "path": "nhac_nen_bgm.mp3", "duration": 2_500_000, "type": "extract_music"},
                        {"id": voice_rec_id, "name": "recording_01.wav", "path": "recording_01.wav", "duration": 2_000_000, "type": "extract_music"},
                    ],
                    "effects": [],
                },
            }
            wb = capcut_to_workbench(
                draft_key="unnamed_audio_glow_zero_k",
                draft_dir=draft_dir,
                native=native,
                meta={"draft_id": "UGZ", "draft_name": "ugz"},
                source_kind="local_capcut",
            )
            by_seg = {s["id"]: s for t in wb["tracks"] for s in t["segments"]}
            self.assertEqual(by_seg["seg_unnamed_music_type"]["role"], "music")
            self.assertEqual(by_seg["seg_unnamed_bgm_name"]["role"], "music")
            self.assertEqual(by_seg["seg_unnamed_extract_voice"]["role"], "voice")

            wb["tracks"][0]["segments"][0]["glow"] = {
                "enabled": True,
                "effect_id": "7275977688924295736",
                "resource_id": "7275977688924295736",
                "color": "#123456",
                "intensity": 0.0,
            }
            patched = workbench_to_capcut(native, wb)
            reopened = capcut_to_workbench(
                draft_key="unnamed_audio_glow_zero_k",
                draft_dir=draft_dir,
                native=patched,
                meta={"draft_id": "UGZ", "draft_name": "ugz"},
                source_kind="local_capcut",
            )
            rt_glow = reopened["tracks"][0]["segments"][0]["glow"]
            self.assertIsNotNone(rt_glow)
            self.assertTrue(rt_glow["enabled"])
            self.assertEqual(rt_glow["color"], "#123456")
            self.assertAlmostEqual(rt_glow["intensity"], 0.0, places=6)


if __name__ == "__main__":
    unittest.main()
