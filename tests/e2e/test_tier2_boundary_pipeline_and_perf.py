"""Tier 2 Opaque-Box E2E Boundary & Corner-Case Tests: Pipeline, Perf, Workbench, Settings & Integrity (F1-F6, F11).

Covers >= 36 distinct boundary & negative test cases across Features F1, F2, F3, F4, F5, F6, and F11.
Uses Python stdlib unittest + tests.e2e.helpers ONLY (zero top-level core.* imports before harness init).
"""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from tests.e2e.helpers import (
    FORBIDDEN_PORTS,
    REPO_ROOT,
    DraftInspector,
    E2EClient,
    MediaFixtureFactory,
    SunnyE2EServerHarness,
    _ensure_safe_path,
)

LOCAL_TZ = timezone(timedelta(hours=7))

_HARNESS: SunnyE2EServerHarness | None = None
_FIXTURES: dict[str, Path] = {}
_FACTORY: MediaFixtureFactory | None = None


def setUpModule() -> None:
    global _HARNESS, _FIXTURES, _FACTORY
    harness = SunnyE2EServerHarness(client_timeout=15.0)
    harness.start()
    try:
        assert harness.fixtures_dir is not None
        factory = MediaFixtureFactory(harness.fixtures_dir)
        fixtures = factory.create_all_standard_fixtures()
    except Exception:
        harness.stop()
        raise
    _HARNESS = harness
    _FACTORY = factory
    _FIXTURES = fixtures


def tearDownModule() -> None:
    global _HARNESS, _FIXTURES, _FACTORY
    if _HARNESS is not None:
        _HARNESS.stop()
    _HARNESS = None
    _FACTORY = None
    _FIXTURES = {}


def _require_harness() -> tuple[SunnyE2EServerHarness, E2EClient, MediaFixtureFactory]:
    if _HARNESS is None or _HARNESS.client is None or _FACTORY is None:
        raise RuntimeError("Tier 2 module harness is not initialized")
    return _HARNESS, _HARNESS.client, _FACTORY


def _today_str() -> str:
    return datetime.now(LOCAL_TZ).date().isoformat()


def _get_eff_store_root(harness: SunnyE2EServerHarness) -> Path:
    eff_store = harness.store_root or harness.temp_store_root
    if eff_store is None:
        assert harness.fixtures_dir is not None
        eff_store = _ensure_safe_path(
            harness.fixtures_dir.parent / "temp_store_root",
            "temp_store_root",
        )
        eff_store.mkdir(parents=True, exist_ok=True)
    return eff_store


def _create_isolated_project_dir(harness: SunnyE2EServerHarness, prefix: str) -> str:
    assert harness.fixtures_dir is not None
    proj_dir = (harness.fixtures_dir.parent / f"{prefix}_{uuid4().hex[:8]}").resolve()
    proj_dir.mkdir(parents=True, exist_ok=True)
    harness.ensure_project_catalog(proj_dir)
    return str(proj_dir)


def _make_minimal_synthetic_draft(
    draft_dir: Path,
    *,
    include_voice: bool = True,
    video_segments: int = 2,
    include_transitions: bool = True,
    include_sfx: bool = True,
    include_text_effects: bool = True,
    include_color_skin: bool = True,
) -> Path:
    draft_dir.mkdir(parents=True, exist_ok=True)
    voice_file = draft_dir / "voice.wav"
    MediaFixtureFactory._write_pcm_wav(voice_file, [(2.0, 440.0, 0.3)])
    sfx_file = draft_dir / "sfx.wav"
    MediaFixtureFactory._write_pcm_wav(sfx_file, [(0.3, 880.0, 0.3)])
    vid_file = draft_dir / "clip.mp4"
    vid_file.write_bytes(b"synthetic-mp4-stub")

    tracks: list[dict[str, Any]] = []
    audios: list[dict[str, Any]] = []
    videos: list[dict[str, Any]] = []
    texts: list[dict[str, Any]] = []
    effects: list[dict[str, Any]] = []
    transitions: list[dict[str, Any]] = []

    if include_voice:
        a_id = uuid4().hex
        audios.append(
            {
                "id": a_id,
                "name": "voice.wav",
                "path": str(voice_file),
                "duration": 2_000_000,
                "type": "extract_music",
            }
        )
        tracks.append(
            {
                "id": uuid4().hex,
                "name": "Voice-over",
                "type": "audio",
                "attribute": 0,
                "segments": [
                    {
                        "id": uuid4().hex,
                        "material_id": a_id,
                        "source_timerange": {"start": 0, "duration": 2_000_000},
                        "target_timerange": {"start": 0, "duration": 2_000_000},
                        "volume": 1.0,
                        "extra_material_refs": [],
                    }
                ],
            }
        )

    if include_sfx:
        s_id = uuid4().hex
        audios.append(
            {
                "id": s_id,
                "name": "sfx.wav",
                "path": str(sfx_file),
                "duration": 300_000,
                "type": "sound",
            }
        )
        tracks.append(
            {
                "id": uuid4().hex,
                "name": "SFX",
                "type": "audio",
                "attribute": 0,
                "segments": [
                    {
                        "id": uuid4().hex,
                        "material_id": s_id,
                        "source_timerange": {"start": 0, "duration": 300_000},
                        "target_timerange": {"start": 500_000, "duration": 300_000},
                        "volume": 0.8,
                        "extra_material_refs": [],
                    }
                ],
            }
        )

    v_segs: list[dict[str, Any]] = []
    seg_dur = 2_000_000 // max(1, video_segments)
    for idx in range(video_segments):
        v_id = uuid4().hex
        v_mat: dict[str, Any] = {
            "id": v_id,
            "path": str(vid_file),
            "width": 1080,
            "height": 1920,
            "duration": 3_000_000,
        }
        refs: list[str] = []
        if include_transitions and idx < video_segments - 1:
            t_id = uuid4().hex
            transitions.append(
                {
                    "id": t_id,
                    "type": "transition",
                    "name": "Chong mo",
                    "resource_id": "6724845717472416269",
                    "effect_id": "6724845717472416269",
                    "duration": 300_000,
                    "is_overlap": True,
                }
            )
            refs.append(t_id)
        if include_color_skin:
            v_mat["check_flag"] = 0x01000010
            v_mat["is_unified_beauty_mode"] = True
            v_mat["is_set_beauty_mode"] = True
            fig_id = uuid4().hex
            root_id = uuid4().hex
            color_id = uuid4().hex
            effects.append({"id": fig_id, "type": "figure", "value": 0.4, "adjust_params": [{"name": "smooth", "value": 0.4}]})
            effects.append({"id": root_id, "type": "makeup_root", "value": 1.0})
            effects.append(
                {
                    "id": color_id,
                    "type": "brightness",
                    "value": 0.1,
                    "resource_id": "7501974767453474064",
                    "effect_id": "7501974767453474064",
                }
            )
            refs.extend([fig_id, root_id, color_id])
        videos.append(v_mat)
        v_segs.append(
            {
                "id": uuid4().hex,
                "material_id": v_id,
                "source_timerange": {"start": 0, "duration": seg_dur},
                "target_timerange": {"start": idx * seg_dur, "duration": seg_dur},
                "volume": 0.0,
                "enable_adjust": bool(include_color_skin),
                "extra_material_refs": refs,
            }
        )
    tracks.append(
        {
            "id": uuid4().hex,
            "name": "B-roll",
            "type": "video",
            "flag": 0,
            "attribute": 0,
            "segments": v_segs,
        }
    )

    t_id = uuid4().hex
    t_refs: list[str] = []
    if include_text_effects:
        eff_id = uuid4().hex
        effects.append(
            {
                "id": eff_id,
                "type": "text_effect",
                "resource_id": "7000000000000000001",
                "effect_id": "7000000000000000001",
            }
        )
        t_refs.append(eff_id)
    texts.append(
        {
            "id": t_id,
            "type": "subtitle",
            "font_size": 10.0,
            "content": json.dumps(
                {
                    "text": "Vong ngoc tu nhien",
                    "styles": [
                        {
                            "range": [0, 18],
                            "size": 10.0,
                            "fill": {"content": {"solid": {"color": [1.0, 1.0, 1.0]}}},
                            "font": {"id": "font_1", "path": "font.ttf"},
                        }
                    ],
                }
            ),
        }
    )
    tracks.append(
        {
            "id": uuid4().hex,
            "name": "Captions",
            "type": "text",
            "flag": 1,
            "segments": [
                {
                    "id": uuid4().hex,
                    "material_id": t_id,
                    "target_timerange": {"start": 0, "duration": 1_500_000},
                    "extra_material_refs": t_refs,
                }
            ],
        }
    )

    content = {
        "id": uuid4().hex.upper(),
        "duration": 2_000_000,
        "fps": 30.0,
        "canvas_config": {"width": 1080, "height": 1920},
        "tracks": tracks,
        "materials": {
            "audios": audios,
            "videos": videos,
            "texts": texts,
            "effects": effects,
            "transitions": transitions,
            "material_animations": [],
            "text_templates": [],
            "drafts": [],
        },
    }
    meta = {
        "draft_id": uuid4().hex.upper(),
        "draft_name": draft_dir.name,
        "tm_duration": 2_000_000,
    }
    (draft_dir / "draft_content.json").write_text(
        json.dumps(content, ensure_ascii=False), encoding="utf-8"
    )
    (draft_dir / "draft_meta_info.json").write_text(
        json.dumps(meta, ensure_ascii=False), encoding="utf-8"
    )
    return draft_dir


# ===========================================================================
# F1 Boundary Tests (6)
# ===========================================================================


class TestF1PipelineBoundaries(unittest.TestCase):
    def test_f1_empty_zero_byte_audio_upload_rejected_400(self) -> None:
        harness, client, _ = _require_harness()
        assert harness.fixtures_dir is not None
        empty_audio = harness.fixtures_dir / f"empty_{uuid4().hex[:8]}.mp3"
        empty_audio.write_bytes(b"")
        status, _, body = client.upload_file(empty_audio)
        self.assertEqual(status, 400)
        self.assertIsInstance(body, dict)
        self.assertTrue(body.get("error"))
        self.assertNotEqual(body.get("ok"), True)

    def test_f1_submit_single_missing_script_rejected_400(self) -> None:
        harness, client, _ = _require_harness()
        proj_root = _create_isolated_project_dir(harness, "f1_missing_script")
        _, _, up = client.upload_file(_FIXTURES["voice_with_silence"])
        staged_audio = up["staged_path"]

        for bad_script in ("", "   \n\t  "):
            status, _, body = client.post_json(
                "/api/content/submit-single",
                {
                    "project_root": proj_root,
                    "production_date": _today_str(),
                    "script": bad_script,
                    "title": "Empty Script Boundary",
                    "audio_path": "",
                    "request_id": uuid4().hex,
                },
            )
            self.assertEqual(status, 400, f"Expected 400 for empty script+audio={bad_script!r}, got {status}: {body!r}")
            self.assertIsInstance(body, dict)
            self.assertTrue(body.get("error"))

        # With attached audio, empty title + empty script must succeed (auto-title pending from audio)
        st_ok, _, ok_body = client.post_json(
            "/api/content/submit-single",
            {
                "project_root": proj_root,
                "production_date": _today_str(),
                "script": "",
                "title": "",
                "audio_path": staged_audio,
                "request_id": uuid4().hex,
            },
        )
        self.assertEqual(st_ok, 200, f"Expected 200 for audio-only submit, got {st_ok}: {ok_body!r}")
        self.assertTrue(ok_body["result"]["has_audio"])
        self.assertTrue(ok_body["result"]["title_auto_pending"])

    def test_f1_submit_single_stale_expected_updated_at_and_request_id_conflict_409(self) -> None:
        harness, client, _ = _require_harness()
        proj_root = _create_isolated_project_dir(harness, "f1_conflict_409")
        _, _, up = client.upload_file(_FIXTURES["voice_with_silence"])
        staged_audio = up["staged_path"]
        req_id = uuid4().hex
        day_str = _today_str()

        st1, _, res1 = client.post_json(
            "/api/content/submit-single",
            {
                "project_root": proj_root,
                "production_date": day_str,
                "script": "Kịch bản ban đầu cho kiểm thử xung đột phiên bản.",
                "title": "Conflict Test",
                "audio_path": staged_audio,
                "request_id": req_id,
            },
        )
        self.assertEqual(st1, 200, f"Initial submit failed: {res1!r}")
        cid = res1["result"]["content_id"]

        # Same request_id with different script must trigger 409 CONTENT_CONFLICT
        st_dup, _, res_dup = client.post_json(
            "/api/content/submit-single",
            {
                "project_root": proj_root,
                "production_date": day_str,
                "script": "Kịch bản khác dùng lại request_id cũ.",
                "title": "Conflict Test",
                "audio_path": staged_audio,
                "request_id": req_id,
            },
        )
        self.assertEqual(st_dup, 409, f"Expected 409 on request_id hash mismatch, got {st_dup}: {res_dup!r}")
        self.assertEqual(res_dup.get("code"), "CONTENT_CONFLICT")

        # Stale expected_updated_at when updating existing content_id must also return 409
        st_stale, _, res_stale = client.post_json(
            "/api/content/submit-single",
            {
                "project_root": proj_root,
                "production_date": day_str,
                "content_id": cid,
                "script": "Cập nhật với mốc thời gian cũ.",
                "expected_updated_at": "1999-01-01T00:00:00+07:00",
            },
        )
        self.assertEqual(st_stale, 409, f"Expected 409 on stale expected_updated_at, got {st_stale}: {res_stale!r}")
        self.assertEqual(res_stale.get("code"), "CONTENT_CONFLICT")

    def test_f1_build_preflight_blocked_when_no_broll_attached(self) -> None:
        harness, client, _ = _require_harness()
        proj_root = _create_isolated_project_dir(harness, "f1_no_broll")
        day_str = _today_str()
        _, _, up = client.upload_file(_FIXTURES["voice_with_silence"])
        st_sub, _, sub_res = client.post_json(
            "/api/content/submit-single",
            {
                "project_root": proj_root,
                "production_date": day_str,
                "script": "Kiểm thử preflight bị chặn khi chưa gắn B-roll.",
                "title": "No Broll Test",
                "audio_path": up["staged_path"],
                "request_id": uuid4().hex,
            },
        )
        self.assertEqual(st_sub, 200)
        cid = sub_res["result"]["content_id"]

        st_pre, _, pre = client.post_json(
            "/api/editor/build/preflight",
            {
                "project_root": proj_root,
                "production_date": day_str,
                "content_ids": [cid],
                "strict_sku_match": True,
                "smart_audio_trim": True,
            },
        )
        self.assertEqual(st_pre, 200, f"Preflight failed unexpectedly: {pre!r}")
        self.assertGreaterEqual(int(pre.get("blocked_count", 0)), 1)
        self.assertEqual(int(pre.get("ready_count", -1)), 0)
        self.assertEqual(pre["items"][0]["state"], "blocked")

    def test_f1_build_start_rejected_on_invalid_or_reused_confirmation_key(self) -> None:
        harness, client, _ = _require_harness()
        proj_root = _create_isolated_project_dir(harness, "f1_bad_confirm")
        day_str = _today_str()

        # 1. Invalid hex format & nonexistent 32-hex key
        for bad_key in ("not-a-valid-hex-key", "0" * 32):
            st, _, body = client.post_json(
                "/api/editor/build/start",
                {
                    "project_root": proj_root,
                    "production_date": day_str,
                    "content_ids": [f"ND_{uuid4().hex}"],
                    "request_id": uuid4().hex,
                    "confirmation_key": bad_key,
                },
            )
            self.assertEqual(st, 400, f"Expected 400 for confirmation_key={bad_key!r}, got {st}: {body!r}")
            self.assertTrue(body.get("error"))

        # 2. Reusing a consumed confirmation_key from a real build must also be rejected (400)
        flow = client.run_full_build_flow(
            _FIXTURES["voice_continuous"],
            "Kiểm thử không cho dùng lại confirmation_key đã tiêu thụ.",
            [_FIXTURES["broll_portrait_1"]],
            project_root=proj_root,
            production_date=day_str,
            min_shot_sec=1.0,
            target_shot_sec=1.5,
            max_shot_sec=3.5,
        )
        consumed_key = flow["preflight"]["confirmation_key"]
        st_reuse, _, body_reuse = client.post_json(
            "/api/editor/build/start",
            {
                "project_root": proj_root,
                "production_date": day_str,
                "content_ids": [flow["content_id"]],
                "request_id": uuid4().hex,
                "confirmation_key": consumed_key,
            },
        )
        self.assertEqual(st_reuse, 400, f"Reused confirmation_key must be rejected: {body_reuse!r}")

    def test_f1_single_shot_vs_multi_shot_transition_boundary(self) -> None:
        harness, client, _ = _require_harness()
        # Case A: Single-shot build (long pacing >= audio duration -> 1 shot -> 0 transitions)
        proj_single = _create_isolated_project_dir(harness, "f1_single_shot")
        single_flow = client.run_full_build_flow(
            _FIXTURES["voice_continuous"],
            "Ngọc tự nhiên sáng mịn.",
            [_FIXTURES["broll_portrait_1"]],
            project_root=proj_single,
            min_shot_sec=3.0,
            target_shot_sec=3.5,
            max_shot_sec=5.0,
            smart_audio_trim=False,
        )
        self.assertEqual(single_flow["task"]["status"], "success")
        tr_single = DraftInspector.assert_goal4_transitions(
            single_flow["draft_dir"], require_if_multi_clip=False
        )
        self.assertEqual(tr_single["video_segments"], 1)
        self.assertEqual(tr_single["transition_count"], 0)

        # Case B: Multi-shot build (short pacing -> N >= 2 shots -> N-1 transitions)
        proj_multi = _create_isolated_project_dir(harness, "f1_multi_shot")
        multi_flow = client.run_full_build_flow(
            _FIXTURES["voice_with_silence"],
            "Nhẫn ngọc bích thiên nhiên thiết kế tinh xảo sang trọng và quý phái.",
            [_FIXTURES["broll_portrait_1"], _FIXTURES["broll_portrait_2"]],
            project_root=proj_multi,
            min_shot_sec=0.8,
            target_shot_sec=1.0,
            max_shot_sec=1.4,
            smart_audio_trim=True,
        )
        self.assertEqual(multi_flow["task"]["status"], "success")
        tr_multi = DraftInspector.assert_goal4_transitions(
            multi_flow["draft_dir"], require_if_multi_clip=True
        )
        self.assertGreaterEqual(tr_multi["video_segments"], 2)
        self.assertEqual(tr_multi["transition_count"], tr_multi["video_segments"] - 1)


# ===========================================================================
# F2 Boundary Tests (5)
# ===========================================================================


class TestF2BaselineReportBoundaries(unittest.TestCase):
    METRICS_PATH = REPO_ROOT / "reports" / "baseline_metrics.json"
    EVAL_PATH = REPO_ROOT / "reports" / "baseline_r1_evaluation.md"

    @staticmethod
    def _collect_numeric_timings(obj: Any, prefix: str = "") -> list[tuple[str, float]]:
        out: list[tuple[str, float]] = []
        timing_tokens = ("ms", "sec", "seconds", "duration", "latency", "elapsed", "time")
        if isinstance(obj, dict):
            for k, v in obj.items():
                key_path = f"{prefix}.{k}" if prefix else str(k)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    if any(tok in str(k).lower() for tok in timing_tokens):
                        out.append((key_path, float(v)))
                elif isinstance(v, (dict, list)):
                    out.extend(TestF2BaselineReportBoundaries._collect_numeric_timings(v, key_path))
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                out.extend(TestF2BaselineReportBoundaries._collect_numeric_timings(item, f"{prefix}[{idx}]"))
        return out

    def test_f2_baseline_metrics_json_valid_non_negative_timings(self) -> None:
        self.assertTrue(
            self.METRICS_PATH.is_file(),
            f"Baseline metrics JSON missing: {self.METRICS_PATH}",
        )
        data = json.loads(self.METRICS_PATH.read_text(encoding="utf-8-sig"))
        self.assertIsInstance(data, dict)
        timings = self._collect_numeric_timings(data)
        self.assertGreater(len(timings), 0, "baseline_metrics.json must record numeric timing fields")
        for key, val in timings:
            self.assertTrue(math.isfinite(val), f"Non-finite timing {key}={val!r}")
            self.assertGreaterEqual(val, 0.0, f"Negative timing {key}={val!r}")
        self.assertTrue(
            any(val > 0.0 for _, val in timings),
            "baseline_metrics.json timings must not be all mock zeros",
        )

    def test_f2_baseline_metrics_stage_timing_sum_consistency(self) -> None:
        self.assertTrue(
            self.METRICS_PATH.is_file(),
            f"Baseline metrics JSON missing: {self.METRICS_PATH}",
        )
        data = json.loads(self.METRICS_PATH.read_text(encoding="utf-8-sig"))
        timings_ms = data.get("timings_ms") if isinstance(data.get("timings_ms"), dict) else {}
        build_pipe = (
            timings_ms.get("build_pipeline")
            if isinstance(timings_ms.get("build_pipeline"), dict)
            else {}
        )
        stages = (
            data.get("stages")
            or data.get("stage_timings")
            or data.get("timings")
            or build_pipe.get("sub_stages")
            or timings_ms
        )
        self.assertTrue(stages, "baseline_metrics.json must include per-stage timings")

        stage_vals: list[float] = []
        if isinstance(stages, dict):
            for v in stages.values():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    stage_vals.append(float(v))
                elif isinstance(v, dict):
                    for sub_k in ("duration_ms", "elapsed_ms", "ms", "duration_sec", "elapsed_sec", "sec"):
                        if sub_k in v and isinstance(v[sub_k], (int, float)):
                            stage_vals.append(float(v[sub_k]))
                            break
        elif isinstance(stages, list):
            for item in stages:
                if isinstance(item, dict):
                    for sub_k in ("duration_ms", "elapsed_ms", "ms", "duration_sec", "elapsed_sec", "sec"):
                        if sub_k in item and isinstance(item[sub_k], (int, float)):
                            stage_vals.append(float(item[sub_k]))
                            break
        self.assertGreaterEqual(len(stage_vals), 2, "Expected >= 2 stage timings in baseline_metrics.json")
        self.assertGreater(sum(stage_vals), 0.0)
        for v in stage_vals:
            self.assertTrue(math.isfinite(v) and v >= 0.0)

        total_candidates = [
            val
            for val in (
                data.get("total_ms"),
                data.get("total_duration_ms"),
                data.get("total_sec"),
                data.get("total_elapsed_sec"),
                data.get("elapsed_sec"),
                data.get("elapsed_ms"),
                timings_ms.get("end_to_end_total_ms"),
                build_pipe.get("build_total_wall_ms"),
            )
            if isinstance(val, (int, float)) and not isinstance(val, bool)
        ]
        if total_candidates:
            total_val = float(total_candidates[0])
            self.assertGreater(total_val, 0.0)
            self.assertGreaterEqual(total_val, max(stage_vals))

    def test_f2_baseline_evaluation_bottleneck_references_real_modules(self) -> None:
        self.assertTrue(
            self.EVAL_PATH.is_file(),
            f"Baseline evaluation markdown missing: {self.EVAL_PATH}",
        )
        text = self.EVAL_PATH.read_text(encoding="utf-8-sig")
        jewelry_dir = REPO_ROOT / "core" / "jewelry"
        existing_modules = {p.name for p in jewelry_dir.glob("*.py")}
        referenced = set(re.findall(r"\b([a-zA-Z0-9_]+\.py)\b", text))
        matched_real = referenced & existing_modules
        self.assertGreaterEqual(
            len(matched_real),
            2,
            f"Expected >= 2 real core/jewelry/*.py modules cited in bottleneck analysis, found {matched_real}",
        )

    def test_f2_baseline_draft_path_distinct_from_reference_draft(self) -> None:
        self.assertTrue(self.METRICS_PATH.is_file(), f"Missing {self.METRICS_PATH}")
        self.assertTrue(self.EVAL_PATH.is_file(), f"Missing {self.EVAL_PATH}")
        metrics_txt = self.METRICS_PATH.read_text(encoding="utf-8-sig")
        eval_txt = self.EVAL_PATH.read_text(encoding="utf-8-sig")
        metrics_data = json.loads(metrics_txt)
        outputs = metrics_data.get("outputs") if isinstance(metrics_data.get("outputs"), dict) else {}
        draft_ref = (
            metrics_data.get("draft_path")
            or metrics_data.get("baseline_draft_path")
            or metrics_data.get("local_draft_path")
            or metrics_data.get("nas_draft_path")
            or outputs.get("local_draft_path")
            or outputs.get("nas_draft_path")
            or outputs.get("local_build_path")
            or ""
        )
        self.assertTrue(str(draft_ref).strip(), "baseline_metrics.json must record generated baseline draft path")
        ref_token = "143" + "203"
        ref_name = "độ cứng của vòng đá"
        self.assertNotIn(ref_token, str(draft_ref))
        self.assertNotIn(ref_name, str(draft_ref).casefold())
        # Note: evaluation md may mention the reference draft name as learning source,
        # so ensure the baseline output draft path itself is distinct.
        self.assertNotEqual(
            Path(str(draft_ref)).name,
            f"độ cứng của vòng đá_AI_A_TISO_Montserrat_20261119_{ref_token}",
        )
        self.assertGreater(len(eval_txt.strip()), 200)

    def test_f2_baseline_report_no_placeholder_markers(self) -> None:
        self.assertTrue(self.METRICS_PATH.is_file(), f"Missing {self.METRICS_PATH}")
        self.assertTrue(self.EVAL_PATH.is_file(), f"Missing {self.EVAL_PATH}")
        for path in (self.METRICS_PATH, self.EVAL_PATH):
            text = path.read_text(encoding="utf-8-sig")
            for marker in ("TODO", "TBD", "FIXME", "XXX", "PLACEHOLDER"):
                self.assertIsNone(
                    re.search(rf"\b{marker}\b", text),
                    f"Found forbidden placeholder marker {marker!r} in {path}",
                )


# ===========================================================================
# F3 Boundary Tests (5)
# ===========================================================================


class TestF3PlanningAndProbeBoundaries(unittest.TestCase):
    def test_f3_probe_media_nonexistent_path_fails_cleanly(self) -> None:
        harness, client, _ = _require_harness()
        from core.jewelry.media import probe_media

        assert harness.fixtures_dir is not None
        missing_path = harness.fixtures_dir / f"nonexistent_{uuid4().hex}.mp4"
        with self.assertRaises((FileNotFoundError, OSError, ValueError)):
            probe_media(missing_path)

        st, _, health = client.get_json("/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(health.get("ok"))

    def test_f3_probe_media_rotated_mov_reports_rotation_and_swapped_display_dims(self) -> None:
        _require_harness()
        from core.jewelry.media import probe_media

        rotated_mov = _FIXTURES["broll_rotated"]
        asset = probe_media(rotated_mov)
        # PROJECT.md M2->M3 contract: rotation-compensated display_width, display_height, rotation
        self.assertTrue(
            hasattr(asset, "rotation"),
            "MediaAsset missing rotation attribute required by M2 contract",
        )
        self.assertTrue(
            hasattr(asset, "display_width") and hasattr(asset, "display_height"),
            "MediaAsset missing display_width/display_height attributes required by M2 contract",
        )
        self.assertEqual(abs(int(asset.rotation)), 90)
        self.assertEqual(int(asset.display_width), 1080)
        self.assertEqual(int(asset.display_height), 1920)

    def test_f3_probe_media_audio_only_mp3_handles_zero_video_streams(self) -> None:
        _require_harness()
        from core.jewelry.media import probe_media

        mp3_path = _FIXTURES["voice_continuous"]
        asset = probe_media(mp3_path)
        self.assertTrue(asset.has_audio)
        self.assertGreater(asset.duration_us, 0)
        self.assertEqual(asset.width, 0)
        self.assertEqual(asset.height, 0)
        if hasattr(asset, "display_width"):
            self.assertEqual(int(asset.display_width), 0)
            self.assertEqual(int(asset.display_height), 0)

    def test_f3_auto_plan_empty_candidate_list_raises_graceful_error(self) -> None:
        harness, client, _ = _require_harness()
        from core.jewelry.jobs import JewelryJobs
        from core.jewelry.library import ProjectLibrary
        from core.jewelry.models import (
            AudioEditPlan,
            JewelryJob,
            JewelryRequest,
            SourceSpan,
            Word,
        )
        from core.jewelry.product_planning import auto_plan
        from core.jewelry.project import ContentSubmission, ProjectT

        proj_dir = Path(_create_isolated_project_dir(harness, "f3_empty_autoplan"))
        proj = ProjectT(proj_dir)
        proj.initialize()
        packet = proj.submit_content(
            _FIXTURES["voice_continuous"],
            ContentSubmission(
                production_date=_today_str(),
                script="Kịch bản kiểm thử danh sách B-roll rỗng.",
                title="Empty AutoPlan",
            ),
        )
        eff_store = _get_eff_store_root(harness)
        jobs = JewelryJobs(eff_store / f"jobs_{uuid4().hex[:8]}")
        audio_plan = AudioEditPlan(
            source_path=packet["audio_path"],
            source_name=Path(packet["audio_path"]).name,
            source_hash=packet["audio_hash"],
            original_duration_us=packet["duration_us"],
            spans=[SourceSpan(source_start_us=0, target_start_us=0, duration_us=packet["duration_us"])],
            removed=[],
            mapped_words=[Word(start_us=0, end_us=min(500_000, packet["duration_us"]), text="Ngọc")],
            sheet_status="needs_review",
        )
        job_id = uuid4().hex
        job_dir = jobs.base.folder(job_id)
        job_dir.mkdir(parents=True, exist_ok=True)
        audio_plan_path = job_dir / "audio_plan.json"
        audio_plan_path.write_text(audio_plan.model_dump_json(), encoding="utf-8")

        req = JewelryRequest(
            project_root=str(proj.root),
            content_ids=[packet["content_id"]],
            voice_dir=str(proj.voice),
            broll_dir=str(proj.broll),
            output_dir=str(proj.delivery),
            production_date=_today_str(),
            script_mode="package",
        )
        job = JewelryJob(
            job_id=job_id,
            batch_id=uuid4().hex,
            content_id=packet["content_id"],
            source_path=packet["audio_path"],
            script_text=packet["script"],
            audio_plan_path=str(audio_plan_path),
            state="audio_ready",
            verification={"timing_source": "estimated_script"},
        )
        library = ProjectLibrary(proj, eff_store)
        with self.assertRaises(ValueError) as ctx:
            auto_plan(jobs, job, req, library)
        self.assertTrue(str(ctx.exception).strip())

        st, _, health = client.get_json("/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(health.get("ok"))

    def test_f3_duplicate_media_path_and_hash_deduplication_boundary(self) -> None:
        harness, client, _ = _require_harness()
        proj_root = _create_isolated_project_dir(harness, "f3_dedup")
        day_str = _today_str()

        # Create identical byte-for-byte duplicate B-roll with different filename
        src_a = _FIXTURES["broll_portrait_1"]
        assert harness.fixtures_dir is not None
        dup_b = harness.fixtures_dir / f"dup_copy_{uuid4().hex[:6]}.mp4"
        dup_b.write_bytes(src_a.read_bytes())

        st_sku, _, sku_res = client.post_json(
            "/api/editor/quick-create-sku",
            {
                "project_root": proj_root,
                "production_date": day_str,
                "product_name": "Nhan Dedup",
                "sku_code": "ID_01",
            },
        )
        self.assertEqual(st_sku, 200, f"quick-create-sku failed: {sku_res!r}")
        sku_id = sku_res["created_sku"]["sku_id"]

        _, _, up_a = client.upload_file(src_a)
        _, _, up_b = client.upload_file(dup_b)

        # 1. Submitting duplicate filename in the same group must fail cleanly (400)
        st_same_name, _, body_same_name = client.post_json(
            "/api/editor/submit-broll",
            {
                "project_root": proj_root,
                "shoot_date": day_str,
                "sku_id": sku_id,
                "files": [up_a["staged_path"], up_a["staged_path"]],
                "upload_mode": "cluster",
                "owner_reference": "E2E Dedup",
            },
        )
        self.assertEqual(st_same_name, 400, f"Duplicate filename in batch must fail 400: {body_same_name!r}")

        # 2. Submitting two files with same bytes (different names) must not crash or duplicate hash entries
        st_ok, _, broll_res = client.post_json(
            "/api/editor/submit-broll",
            {
                "project_root": proj_root,
                "shoot_date": day_str,
                "sku_id": sku_id,
                "files": [up_a["staged_path"], up_b["staged_path"]],
                "upload_mode": "cluster",
                "owner_reference": "E2E Dedup",
            },
        )
        self.assertEqual(st_ok, 200, f"Identical-content different-name upload failed: {broll_res!r}")
        items = (broll_res.get("state") or {}).get("metadata_index", {}).get("items", [])
        matching_sha = {it.get("sha256") for it in items if isinstance(it, dict) and it.get("sha256")}
        self.assertEqual(len(matching_sha), 1, "Identical content files must share single unique SHA-256")


# ===========================================================================
# F4 Boundary Tests (5)
# ===========================================================================


class TestF4AudioVisionIOBoundaries(unittest.TestCase):
    def test_f4_silence_only_audio_handled_gracefully_no_div_zero(self) -> None:
        harness, client, _ = _require_harness()
        proj_root = _create_isolated_project_dir(harness, "f4_silence_only")
        flow = client.run_full_build_flow(
            _FIXTURES["silence_only"],
            "Kiểm thử audio hoàn toàn im lặng không bị chia cho 0.",
            [_FIXTURES["broll_portrait_1"]],
            project_root=proj_root,
            smart_audio_trim=True,
        )
        task_status = flow["task"]["status"]
        self.assertIn(task_status, {"success", "partial", "failed"})
        if task_status == "success":
            self.assertTrue(flow["draft_dir"])
            info = DraftInspector.assert_goal1_audio_linked(flow["draft_dir"])
            self.assertGreater(info["duration_us"], 0)
        else:
            err_msg = str(flow["task"].get("error") or "")
            self.assertNotIn("ZeroDivisionError", err_msg)
            self.assertNotIn("Traceback", err_msg)

        st, _, health = client.get_json("/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(health.get("ok"))

    def test_f4_continuous_audio_zero_silence_gaps_preserves_duration(self) -> None:
        harness, client, _ = _require_harness()
        proj_root = _create_isolated_project_dir(harness, "f4_continuous")
        flow = client.run_full_build_flow(
            _FIXTURES["voice_continuous"],
            "Âm thanh liên tục không có khoảng lặng cần giữ nguyên thời lượng.",
            [_FIXTURES["broll_portrait_1"], _FIXTURES["broll_portrait_2"]],
            project_root=proj_root,
            smart_audio_trim=True,
        )
        self.assertEqual(flow["task"]["status"], "success")
        g2 = DraftInspector.assert_goal2_silence_cut(
            flow["draft_dir"], require_silence_trimmed=False
        )
        self.assertGreaterEqual(
            g2["total_target_us"],
            2_600_000,
            f"Continuous 3.0s audio was over-trimmed: {g2!r}",
        )

    def test_f4_concurrent_build_start_on_same_project_root_rejected_by_lock(self) -> None:
        harness, client, _ = _require_harness()
        proj_root = _create_isolated_project_dir(harness, "f4_concurrent_lock")
        day_str = _today_str()

        _, _, up_a = client.upload_file(_FIXTURES["voice_with_silence"])
        _, _, sub = client.post_json(
            "/api/content/submit-single",
            {
                "project_root": proj_root,
                "production_date": day_str,
                "script": "Kiểm thử khóa build đồng thời trên cùng project_root.",
                "title": "Concurrent Build Lock",
                "audio_path": up_a["staged_path"],
                "request_id": uuid4().hex,
            },
        )
        cid = sub["result"]["content_id"]
        shash = sub["result"]["script_hash"]
        st_sku, _, sku = client.post_json(
            "/api/editor/quick-create-sku",
            {"project_root": proj_root, "production_date": day_str, "product_name": "Nhan Lock", "sku_code": "ID_02", "content_id": cid},
        )
        self.assertEqual(st_sku, 200, f"quick-create-sku failed: {sku!r}")
        sku_id = sku["created_sku"]["sku_id"]
        _, _, up_b = client.upload_file(_FIXTURES["broll_portrait_1"])
        _, _, bres = client.post_json(
            "/api/editor/submit-broll",
            {"project_root": proj_root, "shoot_date": day_str, "sku_id": sku_id, "files": [up_b["staged_path"]], "upload_mode": "cluster", "owner_reference": "E2E"},
        )
        hashes = [it["sha256"] for it in bres["state"]["metadata_index"]["items"] if it.get("sha256")]
        st_i, _, b_i = client.post_json(
            "/api/editor/product-scope/intent",
            {
                "project_root": proj_root,
                "content_id": cid,
                "script_hash": shash,
                "expected_revision": 0,
                "confirmed": True,
                "intent": {
                    "mode": "single",
                    "primary_sku_id": sku_id,
                    "allowed_sku_ids": [sku_id],
                    "source_hashes": hashes,
                    "note": "E2E concurrent lock",
                },
            },
        )
        self.assertEqual(st_i, 200, f"intent failed: {b_i!r}")
        cmd = {
            "project_root": proj_root,
            "production_date": day_str,
            "content_ids": [cid],
            "strict_sku_match": True,
            "smart_audio_trim": True,
        }
        st_p1, _, pre1 = client.post_json("/api/editor/build/preflight", cmd)
        self.assertEqual(st_p1, 200, f"pre1 failed: {pre1!r}")
        st_p2, _, pre2 = client.post_json("/api/editor/build/preflight", cmd)
        self.assertEqual(st_p2, 200, f"pre2 failed: {pre2!r}")

        st1, _, start1 = client.post_json(
            "/api/editor/build/start",
            cmd | {"request_id": uuid4().hex, "confirmation_key": pre1["confirmation_key"]},
        )
        self.assertIn(st1, (200, 202))
        task_id = start1["task"]["task_id"]

        # Second concurrent build start on same project_root must be rejected while first is active
        st2, _, start2 = client.post_json(
            "/api/editor/build/start",
            cmd | {"request_id": uuid4().hex, "confirmation_key": pre2["confirmation_key"]},
        )
        try:
            self.assertIn(st2, (400, 409), f"Concurrent build/start should be rejected, got {st2}: {start2!r}")
            self.assertTrue(start2.get("error"))
        finally:
            deadline = time.monotonic() + 60.0
            while time.monotonic() < deadline:
                _, _, t_body = client.get_json(
                    f"/api/editor/build/tasks/{task_id}", params={"project_root": proj_root}
                )
                if (t_body.get("task") or {}).get("status") in {"success", "partial", "failed", "interrupted"}:
                    break
                time.sleep(0.2)

    def test_f4_corrupted_video_file_fails_safely_without_corrupting_store(self) -> None:
        harness, client, _ = _require_harness()
        assert harness.fixtures_dir is not None
        corrupt_mp4 = harness.fixtures_dir / f"corrupt_{uuid4().hex[:6]}.mp4"
        corrupt_mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42CORRUPT_HEADER" * 16)

        proj_root = _create_isolated_project_dir(harness, "f4_corrupt_video")
        day_str = _today_str()
        st_sku, _, sku = client.post_json(
            "/api/editor/quick-create-sku",
            {"project_root": proj_root, "production_date": day_str, "product_name": "Nhan Corrupt", "sku_code": "ID_03"},
        )
        self.assertEqual(st_sku, 200, f"quick-create-sku failed: {sku!r}")
        sku_id = sku["created_sku"]["sku_id"]
        st_up, _, up = client.upload_file(corrupt_mp4)
        self.assertEqual(st_up, 200)

        st_br, _, br_body = client.post_json(
            "/api/editor/submit-broll",
            {
                "project_root": proj_root,
                "shoot_date": day_str,
                "sku_id": sku_id,
                "files": [up["staged_path"]],
                "upload_mode": "cluster",
                "owner_reference": "E2E Corrupt",
            },
        )
        # Either rejected immediately with 400 or fails cleanly during build without corrupting store_root
        self.assertIn(st_br, (200, 400))
        if st_br == 400:
            self.assertTrue(br_body.get("error"))

        st_state, _, state_body = client.get_json(
            "/api/state", params={"project_root": proj_root, "date": day_str}
        )
        self.assertEqual(st_state, 200)
        self.assertTrue(state_body.get("ok"))

    def test_f4_offline_audio_mode_handles_missing_groq_key(self) -> None:
        harness, client, _ = _require_harness()
        if harness.is_live:
            from core.jewelry.jobs import JewelryJobs
            from core.jewelry.models import JewelryJob

            saved_offline = os.environ.get("CAPCUT_JEWELRY_OFFLINE_AUDIO")
            saved_groq = os.environ.pop("GROQ_API_KEY", None)
            saved_audiolab = os.environ.pop("AUDIOLAB_KEY", None)
            os.environ["CAPCUT_JEWELRY_OFFLINE_AUDIO"] = "1"

            def _restore_env() -> None:
                if saved_offline is None:
                    os.environ.pop("CAPCUT_JEWELRY_OFFLINE_AUDIO", None)
                else:
                    os.environ["CAPCUT_JEWELRY_OFFLINE_AUDIO"] = saved_offline
                if saved_groq is not None:
                    os.environ["GROQ_API_KEY"] = saved_groq
                if saved_audiolab is not None:
                    os.environ["AUDIOLAB_KEY"] = saved_audiolab

            self.addCleanup(_restore_env)

            eff_store = _get_eff_store_root(harness)
            jobs = JewelryJobs(eff_store / f"jobs_offline_{uuid4().hex[:8]}")
            job = JewelryJob(
                job_id=uuid4().hex,
                batch_id=uuid4().hex,
                source_path=str(_FIXTURES["voice_with_silence"]),
                script_text="Kiểm thử xử lý audio offline khi không có GROQ_API_KEY.",
                state="created",
            )
            plan, plan_path, meta = jobs._prepare_auto_audio_plan(
                job, smart_audio_trim=True
            )
            self.assertTrue(plan_path.is_file())
            self.assertGreater(plan.duration_us, 0)
            self.assertGreaterEqual(len(plan.spans), 1)
            self.assertGreaterEqual(len(plan.mapped_words), 1)
            self.assertIn(
                meta.get("audio_engine"),
                {"ffmpeg_silencedetect", "weighted_script"},
            )
            st, _, health = client.get_json("/api/health")
            self.assertEqual(st, 200)
            self.assertTrue(health.get("ok"))
            return

        proj_root = _create_isolated_project_dir(harness, "f4_offline_audio")
        self.assertEqual(os.environ.get("CAPCUT_JEWELRY_OFFLINE_AUDIO"), "1")
        saved_groq = os.environ.pop("GROQ_API_KEY", None)
        saved_audiolab = os.environ.pop("AUDIOLAB_KEY", None)
        try:
            flow = client.run_full_build_flow(
                _FIXTURES["voice_with_silence"],
                "Kiểm thử xử lý audio offline khi không có GROQ_API_KEY.",
                [_FIXTURES["broll_portrait_1"]],
                project_root=proj_root,
                smart_audio_trim=True,
            )
            self.assertEqual(flow["task"]["status"], "success")
            g1 = DraftInspector.assert_goal1_audio_linked(flow["draft_dir"])
            self.assertGreater(g1["duration_us"], 0)
        finally:
            if saved_groq is not None:
                os.environ["GROQ_API_KEY"] = saved_groq
            if saved_audiolab is not None:
                os.environ["AUDIOLAB_KEY"] = saved_audiolab


# ===========================================================================
# F5 Boundary Tests (5)
# ===========================================================================


class TestF5WorkbenchAndStagingBoundaries(unittest.TestCase):
    def test_f5_workbench_get_draft_nonexistent_key_returns_404_or_400(self) -> None:
        _, client, _ = _require_harness()
        st_missing, _, body_missing = client.get_json(
            "/api/editor/workbench/draft",
            params={"draft_key": f"nonexistent_key_{uuid4().hex}"},
        )
        self.assertIn(st_missing, (400, 404))
        self.assertEqual(body_missing.get("ok"), False)
        self.assertTrue(body_missing.get("error"))

        st_empty, _, body_empty = client.get_json("/api/editor/workbench/draft")
        self.assertEqual(st_empty, 400)
        self.assertEqual(body_empty.get("ok"), False)

    def test_f5_workbench_save_empty_or_malformed_payload_rejected_400(self) -> None:
        _, client, _ = _require_harness()
        for payload in ({}, {"draft_key": "", "draft": {}}, {"draft_key": "abc", "draft": "not-a-dict"}):
            st, _, body = client.post_json("/api/editor/workbench/save", payload)
            self.assertEqual(st, 400, f"Expected 400 for payload={payload!r}, got {st}: {body!r}")
            self.assertEqual(body.get("ok"), False)

        st_raw, _, body_raw = client.request(
            "POST",
            "/api/editor/workbench/save",
            raw_body=b"{malformed-json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st_raw, 400)
        self.assertEqual(body_raw.get("ok"), False)

    def test_f5_workbench_action_unknown_action_returns_400(self) -> None:
        _, client, _ = _require_harness()
        st, _, body = client.post_json(
            "/api/editor/workbench/action",
            {
                "action": "unknown_action_boundary_999",
                "draft": {"tracks": [], "duration": 1.0},
            },
        )
        self.assertEqual(st, 400)
        self.assertEqual(body.get("ok"), False)
        self.assertEqual(body.get("code"), "UNKNOWN_ACTION")

    def test_f5_workbench_lint_detects_overlapping_segments_and_invalid_export_range(self) -> None:
        _, client, _ = _require_harness()
        wb_draft = {
            "duration": 5.0,
            "export_range": {"start": 0.0, "end": 1.0},
            "tracks": [
                {
                    "id": "trk_main",
                    "type": "video",
                    "flag": 0,
                    "label": "Video chính (Main)",
                    "segments": [
                        {"id": "v1", "start": 0.0, "end": 5.0, "source_path": "a.mp4", "material_id": "m1"}
                    ],
                },
                {
                    "id": "trk_text",
                    "type": "text",
                    "flag": 1,
                    "label": "Phụ đề",
                    "segments": [
                        {"id": "t1", "start": 0.0, "end": 2.0, "text": "Mot"},
                        {"id": "t2", "start": 1.0, "end": 3.0, "text": "Hai"},
                    ],
                },
            ],
        }
        st, _, body = client.post_json(
            "/api/editor/workbench/action",
            {"action": "lint", "draft": wb_draft},
        )
        self.assertEqual(st, 200)
        self.assertNotEqual(body.get("err_code"), 0)
        self.assertGreaterEqual(int(body.get("overlap_count", 0)), 1)
        self.assertFalse(body.get("export_range_ok"))

    def test_f5_workbench_list_drafts_future_date_returns_empty_list_cleanly(self) -> None:
        harness, client, _ = _require_harness()
        proj_root = _create_isolated_project_dir(harness, "f5_future_date")
        st, _, body = client.get_json(
            "/api/editor/workbench/drafts",
            params={"project_root": proj_root, "date": "2099-01-01"},
        )
        self.assertEqual(st, 200)
        self.assertTrue(body.get("ok"))
        self.assertEqual(body.get("date"), "2099-01-01")
        self.assertIsInstance(body.get("drafts"), list)
        self.assertEqual(body.get("drafts"), [])


# ===========================================================================
# F6 Boundary Tests (5)
# ===========================================================================


class TestF6SettingsAndOriginBoundaries(unittest.TestCase):
    def test_f6_settings_save_stale_expected_version_returns_400(self) -> None:
        _, client, _ = _require_harness()
        st_get, _, full = client.get_json("/api/settings/full")
        self.assertEqual(st_get, 200)
        cfg = dict(full["configuration"])
        cur_ver = int(cfg.get("version", 0))

        st_save, _, body = client.post_json(
            "/api/settings/save",
            {"configuration": cfg, "expected_version": cur_ver + 77},
        )
        self.assertEqual(st_save, 400)
        self.assertTrue(body.get("error"))

    def test_f6_settings_save_extra_forbidden_field_or_missing_targets_returns_400(self) -> None:
        _, client, _ = _require_harness()
        _, _, full = client.get_json("/api/settings/full")
        base_cfg = json.loads(json.dumps(full["configuration"]))
        cur_ver = int(base_cfg.get("version", 0))

        # 1. Extra forbidden field
        bad_extra = json.loads(json.dumps(base_cfg))
        bad_extra["forbidden_extra_key"] = "unexpected"
        st1, _, b1 = client.post_json(
            "/api/settings/save",
            {"configuration": bad_extra, "expected_version": cur_ver},
        )
        self.assertEqual(st1, 400, f"Extra field in settings must return 400: {b1!r}")

        # 2. Missing required targets key (remove skin.smooth)
        bad_targets = json.loads(json.dumps(base_cfg))
        bad_targets["targets"] = [t for t in bad_targets.get("targets", []) if t.get("key") != "skin.smooth"]
        st2, _, b2 = client.post_json(
            "/api/settings/save",
            {"configuration": bad_targets, "expected_version": cur_ver},
        )
        self.assertEqual(st2, 400, f"Missing target key in settings must return 400: {b2!r}")

        # 3. Empty targets list must also be rejected (400)
        bad_empty_targets = json.loads(json.dumps(base_cfg))
        bad_empty_targets["targets"] = []
        st3, _, b3 = client.post_json(
            "/api/settings/save",
            {"configuration": bad_empty_targets, "expected_version": cur_ver},
        )
        self.assertEqual(st3, 400, f"Empty targets list must return 400: {b3!r}")

    def test_f6_post_missing_origin_header_rejected_403(self) -> None:
        _, client, _ = _require_harness()
        st, _, body = client.post_json(
            "/api/settings/save",
            {"configuration": {}},
            omit_origin=True,
        )
        self.assertEqual(st, 403, f"Missing Origin on POST must be rejected 403, got {st}: {body!r}")
        self.assertTrue(body.get("error"))

    def test_f6_post_mismatched_origin_header_rejected_403(self) -> None:
        _, client, _ = _require_harness()
        st, _, body = client.post_json(
            "/api/settings/save",
            {"configuration": {}},
            headers={"Origin": "http://evil-origin.invalid:9999"},
        )
        self.assertEqual(st, 403, f"Mismatched Origin on POST must be rejected 403, got {st}: {body!r}")
        self.assertTrue(body.get("error"))

    def test_f6_oversized_json_body_rejected_cleanly_without_500(self) -> None:
        harness, client, _ = _require_harness()
        # Protected editor endpoint limit is 65536 bytes
        oversized_editor = {"project_root": str(harness.project_root), "blob": "X" * 75_000}
        st1, _, b1 = client.post_json("/api/editor/build/preflight", oversized_editor)
        self.assertEqual(st1, 400, f"Oversized preflight JSON should return 400, got {st1}: {b1!r}")
        self.assertTrue(b1.get("error"))

        # Workbench limit is 4 MB (server may return 400 or close connection early before reading 4.2 MB)
        oversized_wb = {"action": "lint", "draft": {"tracks": [], "blob": "Y" * (4_200_000)}}
        try:
            st2, _, b2 = client.post_json("/api/editor/workbench/action", oversized_wb)
            self.assertIn(st2, (400, 413), f"Oversized workbench JSON should return 400/413, got {st2}: {b2!r}")
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass

        st_h, _, health = client.get_json("/api/health")
        self.assertEqual(st_h, 200)
        self.assertTrue(health.get("ok"))


# ===========================================================================
# F11 Boundary Tests (5)
# ===========================================================================


class TestF11IntegrityDetectorNegativeBoundaries(unittest.TestCase):
    def test_f11_non_hardcode_scanner_detects_injected_ref_literal_in_temp_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sunny_f11_scan_") as tmp:
            tmp_root = Path(tmp)
            core_dir = tmp_root / "core"
            core_dir.mkdir(parents=True, exist_ok=True)
            injected_token = "143" + "203"
            (core_dir / "bad_hardcode.py").write_text(
                f'REF_DRAFT = "demo_{injected_token}"\n', encoding="utf-8"
            )
            with self.assertRaises(AssertionError) as ctx_src:
                DraftInspector.assert_reference_draft_not_hardcoded(
                    repo_root=tmp_root, check_source=True, check_draft=False
                )
            self.assertIn(injected_token, str(ctx_src.exception))

            bad_draft = _make_minimal_synthetic_draft(tmp_root / "bad_draft")
            meta_p = bad_draft / "draft_meta_info.json"
            meta_obj = json.loads(meta_p.read_text(encoding="utf-8"))
            meta_obj["draft_id"] = "A385B3CF-9821-40ae-8C79-AF41BEED9AD9"
            meta_p.write_text(json.dumps(meta_obj), encoding="utf-8")
            with self.assertRaises(AssertionError):
                DraftInspector.assert_reference_draft_not_hardcoded(
                    draft_dir=bad_draft, check_source=False, check_draft=True
                )

    def test_f11_draft_inspector_detects_missing_voice_track(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sunny_f11_g1_") as tmp:
            draft_dir = _make_minimal_synthetic_draft(
                Path(tmp) / "no_voice", include_voice=False
            )
            with self.assertRaises(AssertionError) as ctx:
                DraftInspector.assert_goal1_audio_linked(draft_dir)
            self.assertIn("Goal 1", str(ctx.exception))

    def test_f11_draft_inspector_detects_broken_transition_count_on_multi_shot_draft(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sunny_f11_g4_") as tmp:
            draft_dir = _make_minimal_synthetic_draft(
                Path(tmp) / "no_transitions",
                video_segments=3,
                include_transitions=False,
            )
            with self.assertRaises(AssertionError) as ctx:
                DraftInspector.assert_goal4_transitions(draft_dir, require_if_multi_clip=True)
            self.assertIn("Goal 4", str(ctx.exception))

    def test_f11_draft_inspector_detects_missing_sfx_color_and_text_effect(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sunny_f11_g568_") as tmp:
            draft_dir = _make_minimal_synthetic_draft(
                Path(tmp) / "missing_effects",
                include_sfx=False,
                include_text_effects=False,
                include_color_skin=False,
            )
            with self.assertRaises(AssertionError) as ctx5:
                DraftInspector.assert_goal5_sfx(draft_dir)
            self.assertIn("Goal 5", str(ctx5.exception))

            with self.assertRaises(AssertionError) as ctx6:
                DraftInspector.assert_goal6_text_effects(draft_dir, require_native_effect_or_anim=True)
            self.assertIn("Goal 6", str(ctx6.exception))

            with self.assertRaises(AssertionError) as ctx8:
                DraftInspector.assert_goal8_auto_skin_color(draft_dir)
            self.assertIn("Goal 8", str(ctx8.exception))

    def test_f11_harness_blocks_forbidden_ports_and_paths(self) -> None:
        harness, _, _ = _require_harness()
        self.assertEqual(FORBIDDEN_PORTS, frozenset({8782, 8795}))
        if not harness.is_live:
            self.assertNotIn(harness.actual_port, FORBIDDEN_PORTS)
        else:
            self.assertNotEqual(harness.actual_port, 8782)
        self.assertIsNotNone(harness.project_root)

        for bad_path in (
            r"E:\capcut rv",
            r"E:\capcut rv\subdir",
            r"\\MYCLOUDPR4100\editor\Project T",
            r"C:\Users\Administrator\AppData\Local\CapCut\User Data\Projects",
        ):
            with self.assertRaises(RuntimeError) as ctx:
                _ensure_safe_path(bad_path, label="test_forbidden")
            self.assertIn("Isolation violation", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
