"""Comprehensive unit, HTTP integration, and Playwright UI tests for ElevenLabs Draft -> SRT."""

from __future__ import annotations

import base64
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.jewelry.connections import check_connection
from core.jewelry.credentials import PROVIDERS, CredentialError, CredentialStore
from core.jewelry.draft import ensure_native_template, mate_library
from core.jewelry.elevenlabs_stt import (
    AudioExportConfig,
    ElevenLabsProfileStore,
    ElevenLabsSttClient,
    ElevenLabsSttError,
    ElevenLabsSttParams,
    PostProcessConfig,
    SubtitleShadowSettings,
    SubtitleStyleConfig,
    _apply_keyterms_to_word_tokens,
    analyze_cue_tiktok_safety,
    analyze_srt_tiktok_safety,
    apply_keyterms_correction,
    assert_writable_draft_path,
    auto_fit_srt_for_tiktok,
    build_elevenlabs_multipart_fields,
    compute_audio_peaks,
    compute_safe_max_chars_per_line,
    compute_stt_cache_key,
    compute_tiktok_max_segment_duration_s,
    discover_drafts_in_folder,
    effective_line_max_width,
    estimate_line_visual_chars,
    export_draft_audio,
    extract_existing_srt_from_draft,
    extract_srt_from_response,
    insert_srt_into_draft,
    inspect_draft_tracks,
    parse_srt,
    post_process_srt,
    resolve_subtitle_split_budget,
    resplit_srt_cues,
    smart_words_to_srt,
    words_to_srt,
    wrap_caption_balanced,
)
from draft_ai_agent.draft_store import DraftStore
from tests.e2e.helpers import SunnyE2EServerHarness, UIAuditHelper
from tests.unit._helpers import has_ffmpeg, make_synthetic_mp4, write_pcm_wav


def _build_synthetic_capcut_draft(
    draft_dir: Path,
    *,
    draft_name: str = "DemoDraft",
    include_video_speech: bool = True,
    include_bgm_sfx: bool = True,
    include_existing_text: bool = True,
) -> Path:
    """Create a real CapCut-compatible draft directory with voice, video speech, BGM, SFX, and existing text."""
    draft_dir.mkdir(parents=True, exist_ok=True)
    assets = draft_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)

    voice_wav = write_pcm_wav(assets / "voice_thoai.wav", duration_sec=2.0, freq_hz=440.0)
    bgm_wav = write_pcm_wav(assets / "music" / "nhac_nen_bgm.wav", duration_sec=3.0, freq_hz=220.0)
    sfx_wav = write_pcm_wav(assets / "sfx" / "whoosh_sfx.wav", duration_sec=0.5, freq_hz=880.0)

    lib = mate_library()
    script = lib.ScriptFile(1080, 1920, 30, False)

    # Voice track
    script.add_track(lib.TrackType.audio, "Voice-over")
    voice_mat = lib.AudioMaterial(str(voice_wav), material_name="voice_thoai.wav")
    script.add_segment(
        lib.AudioSegment(
            voice_mat,
            lib.Timerange(0, 2_000_000),
            source_timerange=lib.Timerange(0, 2_000_000),
            volume=1.0,
        ),
        "Voice-over",
    )

    if include_video_speech and has_ffmpeg():
        spk_mp4 = make_synthetic_mp4(
            assets / "speaker_cam.mp4",
            width=320,
            height=240,
            duration_sec=1.5,
            with_audio=True,
        )
        broll_mp4 = make_synthetic_mp4(
            assets / "broll_muted.mp4",
            width=320,
            height=240,
            duration_sec=1.5,
            with_audio=True,
        )
        script.add_track(lib.TrackType.video, "SpeakerVideo", absolute_index=0, mute=False)
        spk_mat = lib.VideoMaterial(str(spk_mp4))
        script.add_segment(
            lib.VideoSegment(
                spk_mat,
                lib.Timerange(2_000_000, 1_500_000),
                source_timerange=lib.Timerange(0, 1_500_000),
                volume=1.0,
            ),
            "SpeakerVideo",
        )
        script.add_track(lib.TrackType.video, "B-roll", absolute_index=1, mute=True)
        broll_mat = lib.VideoMaterial(str(broll_mp4))
        script.add_segment(
            lib.VideoSegment(
                broll_mat,
                lib.Timerange(0, 1_500_000),
                source_timerange=lib.Timerange(0, 1_500_000),
                volume=0.0,
            ),
            "B-roll",
        )

    if include_bgm_sfx:
        script.add_track(lib.TrackType.audio, "Music")
        bgm_mat = lib.AudioMaterial(str(bgm_wav), material_name="nhac_nen_bgm.wav")
        script.add_segment(
            lib.AudioSegment(
                bgm_mat,
                lib.Timerange(0, 3_000_000),
                source_timerange=lib.Timerange(0, 3_000_000),
                volume=0.08,
            ),
            "Music",
        )
        script.add_track(lib.TrackType.audio, "SFX")
        sfx_mat = lib.AudioMaterial(str(sfx_wav), material_name="whoosh_sfx.wav")
        script.add_segment(
            lib.AudioSegment(
                sfx_mat,
                lib.Timerange(1_000_000, 500_000),
                source_timerange=lib.Timerange(0, 500_000),
                volume=0.4,
            ),
            "SFX",
        )

    if include_existing_text:
        script.add_track(lib.TrackType.text, "Original Captions", absolute_index=3)
        script.add_segment(
            lib.TextSegment("Phụ đề cũ 1", lib.Timerange(0, 1_000_000)),
            "Original Captions",
        )
        script.add_segment(
            lib.TextSegment("Phụ đề cũ 2", lib.Timerange(1_000_000, 1_000_000)),
            "Original Captions",
        )

    tpl = ensure_native_template(draft_dir.parent / "_tpl_store")
    store = DraftStore()
    out = store.clone(tpl, draft_dir / "capcut_proj", "", exclude_locks=True)
    content_path, content = store.load(out)
    generated = json.loads(script.dumps())
    for key in ("tracks", "duration", "fps", "canvas_config", "materials"):
        content[key] = generated[key]
    store.save_content(content_path, content, out)
    store.synchronize_after_edit(out, content, display_name=draft_name)
    meta_path = out / "draft_meta_info.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["draft_name"] = draft_name
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


class _FakeHttpResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.text = self._raw.decode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def iter_content(self, chunk_size: int = 8192):
        for i in range(0, len(self._raw), chunk_size):
            yield self._raw[i : i + chunk_size]

    def json(self):
        return json.loads(self._raw.decode("utf-8"))


class TestElevenLabsSttUnit(unittest.TestCase):
    def test_credentials_and_subscription_quota_check(self) -> None:
        self.assertIn("ELEVENLABS_API_KEY", PROVIDERS)
        store = CredentialStore()
        with self.assertRaises(CredentialError):
            store.write("ELEVENLABS_API_KEY", "short")
        with self.assertRaises(CredentialError):
            store.write("ELEVENLABS_API_KEY", "sk_invalid space key 12345")

        # 1. Full subscription quota 200 OK
        sub_payload = {
            "tier": "creator",
            "status": "active",
            "character_count": 25000,
            "character_limit": 100000,
            "next_character_count_reset_unix": 1790000000,
            "can_extend_character_limit": True,
        }
        with mock.patch("core.jewelry.connections.environment_key", return_value="sk_test_fake_1234567890abcdef"), \
             mock.patch("core.jewelry.connections.requests.Session.get", return_value=_FakeHttpResponse(200, sub_payload)):
            res = check_connection("ELEVENLABS_API_KEY")
            self.assertEqual(res.state, "connected")
            self.assertTrue(res.credential_accepted)
            self.assertTrue(res.quota_checked)
            self.assertEqual(res.details["character_remaining"], 75000)
            self.assertEqual(res.details["percent_remaining"], 75)
            self.assertEqual(res.details["tier"], "creator")
            self.assertIn("điểm/credit", res.message)

        # 2. Scoped API key missing user_read -> still accepted!
        missing_perm = {
            "detail": {
                "status": "missing_permissions",
                "message": "The API key you used is missing the permission user_read to execute this operation.",
            }
        }
        with mock.patch("core.jewelry.connections.environment_key", return_value="sk_test_scoped_1234567890abcd"), \
             mock.patch("core.jewelry.connections.requests.Session.get", return_value=_FakeHttpResponse(401, missing_perm)):
            res = check_connection("ELEVENLABS_API_KEY")
            self.assertEqual(res.state, "connected")
            self.assertTrue(res.credential_accepted)
            self.assertFalse(res.quota_checked)
            self.assertTrue(res.details.get("limited_scope"))

        # 2b. Scoped API key missing user_read WITH 200 OK on /v1/usage/character-stats -> enriches 30d credit usage!
        usage_payload = {
            "time": [1796515200000, 1796601600000],
            "usage": {"STT": [600.0, 204.0], "TTS": [15000.0]},
        }
        with mock.patch("core.jewelry.connections.environment_key", return_value="sk_test_scoped_usage_1234567890"), \
             mock.patch(
                 "core.jewelry.connections.requests.Session.get",
                 side_effect=[
                     _FakeHttpResponse(401, missing_perm),
                     _FakeHttpResponse(200, usage_payload),
                 ],
             ):
            res_u = check_connection("ELEVENLABS_API_KEY")
            self.assertEqual(res_u.state, "connected")
            self.assertTrue(res_u.credential_accepted)
            self.assertTrue(res_u.details.get("limited_scope"))
            self.assertTrue(res_u.details.get("usage_stats_available"))
            self.assertEqual(res_u.details["credits_used_30d"], 15804)
            self.assertEqual(res_u.details["stt_credits_30d"], 804)
            self.assertEqual(res_u.details["tts_credits_30d"], 15000)

        # 2c. Direct api_key_override checks unsaved key without reading environment_key
        with mock.patch("core.jewelry.connections.environment_key", side_effect=AssertionError("should not read env")), \
             mock.patch("core.jewelry.connections.requests.Session.get", return_value=_FakeHttpResponse(200, sub_payload)):
            res_ov = check_connection(
                "ELEVENLABS_API_KEY",
                api_key_override="sk_override_unsaved_1234567890",
            )
            self.assertEqual(res_ov.state, "connected")
            self.assertEqual(res_ov.details["character_remaining"], 75000)

        # 3. Truly invalid API key -> auth_rejected
        bad_key = {"detail": {"status": "invalid_api_key", "message": "Invalid API key"}}
        with mock.patch("core.jewelry.connections.environment_key", return_value="sk_test_wrong_1234567890abcdef"), \
             mock.patch("core.jewelry.connections.requests.Session.get", return_value=_FakeHttpResponse(401, bad_key)):
            res = check_connection("ELEVENLABS_API_KEY")
            self.assertEqual(res.state, "auth_rejected")
            self.assertFalse(res.credential_accepted)

    def test_elevenlabs_params_constraints_and_multipart_fields(self) -> None:
        # Default timestamps_granularity is character (hidden from UI) and diarize is True
        p_default = ElevenLabsSttParams()
        self.assertEqual(p_default.timestamps_granularity, "character")
        self.assertTrue(p_default.diarize)
        self.assertIsNone(p_default.num_speakers)
        self.assertEqual(p_default.entity_detection, "")

        # Full scribe_v2 params
        p = ElevenLabsSttParams(
            model_id="scribe_v2",
            language_code="vi",
            keyterms=["Sunny Gems", "Thạch Anh Tóc Vàng", "sunny gems"],  # duplicate casefold
            max_characters_per_line=30,
            max_segment_chars=60,
            max_segment_duration_s=3.5,
            include_speakers=True,
            segment_on_silence_longer_than_s=0.9,
            tag_audio_events=True,
            diarize=True,
            num_speakers=None,
            diarization_threshold=0.25,
            timestamps_granularity="character",
            temperature=0.2,
            seed=42,
            use_multi_channel=False,
            entity_detection="pii,pci",
        )
        fields, canonical = build_elevenlabs_multipart_fields(p, extra_keyterms=["Mohs"])
        field_map: dict[str, list[str]] = {}
        for k, v in fields:
            field_map.setdefault(k, []).append(v)

        self.assertEqual(field_map["model_id"], ["scribe_v2"])
        self.assertEqual(field_map["language_code"], ["vi"])
        self.assertEqual(field_map["tag_audio_events"], ["true"])
        self.assertEqual(field_map["diarize"], ["true"])
        self.assertEqual(field_map["diarization_threshold"], ["0.250"])
        self.assertEqual(field_map["timestamps_granularity"], ["character"])
        self.assertEqual(field_map["temperature"], ["0.200"])
        self.assertEqual(field_map["seed"], ["42"])
        self.assertEqual(field_map["use_multi_channel"], ["false"])
        self.assertEqual(field_map["keyterms"], ["Sunny Gems", "Thạch Anh Tóc Vàng", "Mohs"])
        self.assertEqual(field_map["entity_detection"], ["pii", "pci"])

        add_fmts = json.loads(field_map["additional_formats"][0])
        self.assertEqual(len(add_fmts), 1)
        self.assertEqual(add_fmts[0]["format"], "srt")
        self.assertEqual(add_fmts[0]["max_characters_per_line"], 30)
        self.assertEqual(add_fmts[0]["max_segment_chars"], 60)
        self.assertEqual(add_fmts[0]["max_segment_duration_s"], 3.5)
        self.assertEqual(add_fmts[0]["include_speakers"], True)
        self.assertEqual(add_fmts[0]["segment_on_silence_longer_than_s"], 0.9)

        # Constraint: num_speakers suppresses diarization_threshold; use_multi_channel disables diarize
        p_both = ElevenLabsSttParams(diarize=True, num_speakers=2, diarization_threshold=0.22)
        self.assertIsNone(p_both.diarization_threshold)
        p_mc = ElevenLabsSttParams(diarize=True, use_multi_channel=True)
        self.assertFalse(p_mc.diarize)

        # ElevenLabs server rule: additional_formats MUST be omitted if diarize=False,
        # use_multi_channel=True, or timestamps_granularity="none" (prevents live HTTP 400!)
        for bad_for_server_srt in (
            ElevenLabsSttParams(diarize=False, timestamps_granularity="word"),
            ElevenLabsSttParams(diarize=True, timestamps_granularity="none"),
            ElevenLabsSttParams(use_multi_channel=True, timestamps_granularity="word"),
        ):
            f_no_af, c_no_af = build_elevenlabs_multipart_fields(bad_for_server_srt)
            self.assertNotIn("additional_formats", {k for k, _ in f_no_af})
            self.assertFalse(c_no_af["request_server_srt"])

        # Keyterm sanitization enforces ElevenLabs Scribe v2 limits: <= 5 words (<= 4 spaces) and <= 50 chars
        p_kt = ElevenLabsSttParams(
            model_id="scribe_v2",
            keyterms=[
                "Thạch Anh Tóc Vàng Tự Nhiên Brazil Cao Cấp",
                "SuperLongBrandNameWithoutAnySpacesAtAllExceedingFiftyCharacters12345",
            ],
        )
        for kt in p_kt.keyterms:
            self.assertLessEqual(kt.count(" "), 4)
            self.assertLessEqual(len(kt), 50)
        f_kt, _ = build_elevenlabs_multipart_fields(
            p_kt,
            extra_keyterms=["Một Hai Ba Bốn Năm Sáu Bảy", "A" * 65],
        )
        sent_kts = [v for k, v in f_kt if k == "keyterms"]
        self.assertGreaterEqual(len(sent_kts), 4)
        for kt in sent_kts:
            self.assertLessEqual(kt.count(" "), 4)
            self.assertLessEqual(len(kt), 50)

        # scribe_v1 omits keyterms and entity_detection
        p_v1 = ElevenLabsSttParams(model_id="scribe_v1", keyterms=["Mohs"], entity_detection="all")
        fields_v1, _ = build_elevenlabs_multipart_fields(p_v1)
        keys_v1 = {k for k, _ in fields_v1}
        self.assertNotIn("keyterms", keys_v1)
        self.assertNotIn("entity_detection", keys_v1)
        self.assertNotIn("numbers_format", keys_v1)
        self.assertNotIn("secondary_language_codes", keys_v1)

        # scribe_v2 omits v3-only numbers_format & secondary_language_codes even if set
        p_v2_extra = ElevenLabsSttParams(
            model_id="scribe_v2",
            language_code="vi",
            numbers_format="digits",
            secondary_language_codes=["en"],
        )
        fields_v2_extra, _ = build_elevenlabs_multipart_fields(p_v2_extra)
        keys_v2_extra = {k for k, _ in fields_v2_extra}
        self.assertNotIn("numbers_format", keys_v2_extra)
        self.assertNotIn("secondary_language_codes", keys_v2_extra)

        # scribe_v3 sends keyterms, entity_detection, numbers_format, and non-primary secondary_language_codes
        p_v3 = ElevenLabsSttParams(
            model_id="scribe_v3",
            language_code="vi",
            secondary_language_codes="en, vi, zh",
            numbers_format="digits",
            keyterms=["Sunny Gems", "18K"],
            entity_detection="pii",
        )
        fields_v3, canonical_v3 = build_elevenlabs_multipart_fields(p_v3)
        fmap_v3: dict[str, list[str]] = {}
        for k, v in fields_v3:
            fmap_v3.setdefault(k, []).append(v)
        self.assertEqual(fmap_v3["model_id"], ["scribe_v3"])
        self.assertEqual(fmap_v3["numbers_format"], ["digits"])
        self.assertEqual(fmap_v3["secondary_language_codes"], ["en", "zh"])
        self.assertEqual(fmap_v3["keyterms"], ["Sunny Gems", "18K"])
        self.assertEqual(fmap_v3["entity_detection"], ["pii"])
        self.assertEqual(canonical_v3["numbers_format"], "digits")
        self.assertEqual(canonical_v3["secondary_language_codes"], ["en", "zh"])

        # Deterministic cache key changes when params change
        k1 = compute_stt_cache_key("abc123", canonical)
        canonical_alt = {**canonical, "temperature": 0.8}
        k2 = compute_stt_cache_key("abc123", canonical_alt)
        self.assertNotEqual(k1, k2)

    def test_profile_store_crud(self) -> None:
        with tempfile.TemporaryDirectory(prefix="elstt_prof_") as tmp:
            store = ElevenLabsProfileStore(Path(tmp))
            initial = store.list_profiles()
            self.assertGreaterEqual(len(initial["profiles"]), 3)

            saved = store.save_profile(
                {
                    "name": "Kênh Trang Sức Cao Cấp",
                    "stt": {"model_id": "scribe_v2", "language_code": "vi", "max_characters_per_line": 24},
                    "post_process": {"apply_sunny_glossary": True, "strip_trailing_punctuation": True},
                    "style": {"size": 9.0, "color": "#FFE082", "y_percent": -32.0},
                }
            )
            new_id = saved["profile"]["profile_id"]
            self.assertEqual(saved["active_profile_id"], new_id)

            # Reload from disk
            reloaded = ElevenLabsProfileStore(Path(tmp)).list_profiles()
            self.assertEqual(reloaded["active_profile_id"], new_id)
            self.assertTrue(any(p["name"] == "Kênh Trang Sức Cao Cấp" for p in reloaded["profiles"]))

            # Delete created profile
            after_del = store.delete_profile(new_id)
            self.assertFalse(any(p["profile_id"] == new_id for p in after_del["profiles"]))

            # Cannot delete last remaining profile
            while len(store.list_profiles()["profiles"]) > 1:
                store.delete_profile(store.list_profiles()["profiles"][-1]["profile_id"])
            last_id = store.list_profiles()["profiles"][0]["profile_id"]
            with self.assertRaises(ElevenLabsSttError):
                store.delete_profile(last_id)

    def test_srt_extract_fallback_and_post_process(self) -> None:
        params = ElevenLabsSttParams(max_characters_per_line=24, max_segment_chars=48, max_segment_duration_s=3.0)

        # Base64 additional_formats SRT
        raw_srt = "1\n00:00:00,000 --> 00:00:02,000\nĐộ cứng mốt 9, đẹp lắm.\n\n2\n00:00:02,100 --> 00:00:04,000\nĐặt hàng ti xô ngay...\n"
        b64_resp = {
            "additional_formats": [
                {
                    "requested_format": "srt",
                    "is_base64_encoded": True,
                    "content": base64.b64encode(raw_srt.encode("utf-8")).decode("ascii"),
                }
            ]
        }
        extracted, src = extract_srt_from_response(b64_resp, params)
        self.assertEqual(src, "elevenlabs_additional_formats")
        self.assertIn("mốt", extracted)

        # Post-processing ON: glossary + strip ALL symbols/punctuation, keeping only clean text & numbers
        glossary = "mốt => Mohs\nti xô => TISO"
        cleaned, stats = post_process_srt(
            extracted,
            PostProcessConfig(apply_sunny_glossary=True, strip_trailing_punctuation=True),
            glossary,
        )
        cues = parse_srt(cleaned)
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0].text, "Độ cứng Mohs 9 đẹp lắm")
        self.assertEqual(cues[1].text, "Đặt hàng TISO ngay")
        self.assertEqual(stats["glossary_applied_cues"], 2)
        self.assertGreaterEqual(stats["punctuation_stripped_lines"], 1)

        # Verify ALL symbols (?, !, ..., quotes, dashes, parens, %) are stripped while decimal 1,5 & [speaker_0] stay intact
        sym_srt = (
            '1\n00:00:00,000 --> 00:00:01,500\n[speaker_0] "Trời ơi!" Bông nở hả? (VIP) — 1,5 ly 100%...\n'
        )
        sym_clean, _ = post_process_srt(sym_srt, PostProcessConfig(strip_trailing_punctuation=True))
        self.assertEqual(parse_srt(sym_clean)[0].text, "[speaker_0] Trời ơi Bông nở hả VIP 1,5 ly 100")

        # Post-processing OFF
        untouched, stats_off = post_process_srt(
            extracted,
            PostProcessConfig(apply_sunny_glossary=False, strip_trailing_punctuation=False),
            glossary,
        )
        self.assertIn("mốt 9, đẹp lắm.", untouched)
        self.assertEqual(stats_off["glossary_applied_cues"], 0)
        self.assertEqual(stats_off["punctuation_stripped_lines"], 0)

        # Words fallback when additional_formats missing
        words_resp = {
            "words": [
                {"text": "Xin", "start": 0.0, "end": 0.4, "type": "word"},
                {"text": "chào", "start": 0.45, "end": 0.9, "type": "word"},
                {"text": "Sunny", "start": 1.0, "end": 1.5, "type": "word"},
            ]
        }
        built, fb_src = extract_srt_from_response(words_resp, params)
        self.assertEqual(fb_src, "words_fallback")
        self.assertEqual(len(parse_srt(built)), 1)

        # Multi-channel transcripts[] fallback merges channels chronologically
        mc_params = ElevenLabsSttParams(use_multi_channel=True, include_speakers=True)
        mc_resp = {
            "transcripts": [
                {
                    "channel_index": 0,
                    "text": "Chào bạn",
                    "words": [
                        {"text": "Chào", "start": 0.0, "end": 0.3, "type": "word"},
                        {"text": "bạn", "start": 0.35, "end": 0.7, "type": "word"},
                    ],
                },
                {
                    "channel_index": 1,
                    "text": "Cảm ơn",
                    "words": [
                        {"text": "Cảm", "start": 1.0, "end": 1.3, "type": "word"},
                        {"text": "ơn", "start": 1.35, "end": 1.7, "type": "word"},
                    ],
                },
            ]
        }
        mc_srt, mc_src = extract_srt_from_response(mc_resp, mc_params)
        self.assertEqual(mc_src, "multichannel_words_fallback")
        mc_cues = parse_srt(mc_srt)
        self.assertEqual(len(mc_cues), 2)
        self.assertIn("[channel_0]", mc_cues[0].text)
        self.assertIn("[channel_1]", mc_cues[1].text)

    def test_real_capcut_unnamed_tracks_reverse_speed_and_multichannel_export(self) -> None:
        if not has_ffmpeg():
            self.skipTest("ffmpeg/ffprobe required for export test")
        with tempfile.TemporaryDirectory(prefix="elstt_real_edge_") as tmp_str:
            tmp_dir = Path(tmp_str)
            draft_dir = _build_synthetic_capcut_draft(
                tmp_dir / "d_edge", draft_name="RealEdge", include_video_speech=False
            )
            store = DraftStore()
            cp, content = store.load(draft_dir)
            # Mutate tracks to simulate real CapCut unnamed tracks, mat.type="music" at vol 0.35,
            # reversed voice clip, and speed via materials.speeds + extra_material_refs
            mats = content.setdefault("materials", {})
            speeds = mats.setdefault("speeds", [])
            spd_id = "SPD_CUSTOM_15X"
            speeds.append({"id": spd_id, "speed": 1.5, "type": "speed", "mode": 0})
            audios_by_id = {a["id"]: a for a in mats.get("audios") or []}
            for trk in content.get("tracks") or []:
                if trk.get("type") != "audio":
                    continue
                orig_name = trk.get("name", "")
                trk["name"] = ""  # Real CapCut unnamed tracks!
                for seg in trk.get("segments") or []:
                    mat = audios_by_id.get(seg.get("material_id")) or {}
                    if orig_name == "Music":
                        mat["type"] = "music"
                        mat["name"] = "Chill_Song.mp3"
                        seg["volume"] = 0.35  # > 0.22 threshold; must still be classified as BGM!
                    elif orig_name == "SFX":
                        mat["type"] = "sound_effect"
                    elif orig_name == "Voice-over":
                        mat["type"] = "text_to_audio"
                        seg["reverse"] = True
                        seg["speed"] = 1.0
                        seg.setdefault("extra_material_refs", []).append(spd_id)
            store.save_content(cp, content, draft_dir)

            info = inspect_draft_tracks(draft_dir)
            classes = {t["classification"] for t in info["tracks"]}
            self.assertIn("voice", classes)
            self.assertIn("bgm", classes)
            self.assertIn("sfx", classes)
            self.assertEqual(info["voice_track_count"], 1)

            # Export reversed + 1.5x speed voice track in stereo multi-channel mode
            out_mc = export_draft_audio(
                draft_dir,
                AudioExportConfig(mode="voice_only"),
                tmp_dir / "exp_mc",
                multi_channel=True,
            )
            mc_wav = Path(out_mc["audio_path"])
            self.assertTrue(mc_wav.is_file())
            probe = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "a:0",
                    "-show_entries",
                    "stream=channels",
                    "-of",
                    "csv=p=0",
                    str(mc_wav),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(probe.stdout.strip(), "2")

            # discover_drafts_in_folder skips dot-prefixed hidden directories
            parent = tmp_dir / "parent_scan"
            parent.mkdir()
            (parent / ".cloud_cache_123").mkdir()
            d_vis = draft_dir.rename(parent / "VisibleDraft")
            found = discover_drafts_in_folder(parent)
            self.assertEqual(len(found), 1)
            self.assertEqual(Path(found[0]["draft_dir"]), d_vis.resolve())

    def test_compound_clips_audio_and_video_nested_trimmed_and_encrypted_cache(self) -> None:
        if not has_ffmpeg():
            self.skipTest("ffmpeg/ffprobe required for compound-clip audio export test")
        import array
        import wave

        with tempfile.TemporaryDirectory(prefix="elstt_compound_") as tmp_str:
            tmp_dir = Path(tmp_str)
            draft_dir = _build_synthetic_capcut_draft(
                tmp_dir / "d_cmp",
                draft_name="CompoundClip_S_1b6",
                include_video_speech=False,
                include_bgm_sfx=False,
                include_existing_text=False,
            )
            assets = draft_dir / "assets"
            voice_a = write_pcm_wav(assets / "may_do_moi_1.wav", duration_sec=2.0, freq_hz=440.0)
            voice_b = write_pcm_wav(assets / "may_do_moi_2.wav", duration_sec=2.0, freq_hz=660.0)
            nested_voice = write_pcm_wav(assets / "nested_sub_voice.wav", duration_sec=1.5, freq_hz=520.0)
            vid_mp4 = make_synthetic_mp4(
                assets / "clip_talking.mp4",
                width=320,
                height=240,
                duration_sec=2.5,
                with_audio=True,
            )

            # Create CapCut-style encrypted Resources/combination/*.aac ciphertext (non-ADTS header + random bytes)
            comb_dir = draft_dir / "Resources" / "combination"
            comb_dir.mkdir(parents=True, exist_ok=True)
            comb_uuid = "026A4645-0321-4f0c-B7D8-57B8BED5C014"
            enc_aac = comb_dir / f"{comb_uuid}_audio.aac"
            enc_payload = bytes([0x0B, 0x05, 0xA4, 0x74, 0xC8, 0x6B, 0x08, 0x28]) + (b"\x95\x82\xff\xf1\xc2\xda" * 600)
            enc_aac.write_bytes(enc_payload)

            orphan_enc_aac = comb_dir / "DEADBEEF-0000-4000-8000-000000000001_audio.aac"
            orphan_enc_aac.write_bytes(enc_payload)

            # Create a 2nd-level nested sub-draft on disk (subdraft/<nested_id>/draft_content.json)
            nested_sub_id = "NESTED-SUB-2222-4444-8888-ABCDEF123456"
            nested_dir = draft_dir / "subdraft" / nested_sub_id
            nested_dir.mkdir(parents=True, exist_ok=True)
            (nested_dir / "draft_content.json").write_text(
                json.dumps(
                    {
                        "id": nested_sub_id,
                        "name": "Clip ghép lồng cấp 2",
                        "duration": 1_000_000,
                        "materials": {
                            "audios": [
                                {
                                    "id": "MAT-NESTED-AUD-1",
                                    "name": "nested_sub_voice.wav",
                                    "type": "extract_music",
                                    "path": str(nested_voice),
                                }
                            ],
                            "videos": [],
                            "speeds": [],
                            "drafts": [],
                        },
                        "tracks": [
                            {
                                "id": "TRK-NESTED-A1",
                                "type": "audio",
                                "attribute": 0,
                                "segments": [
                                    {
                                        "id": "SEG-NESTED-A1",
                                        "material_id": "MAT-NESTED-AUD-1",
                                        "target_timerange": {"start": 0, "duration": 1_000_000},
                                        "source_timerange": {"start": 100_000, "duration": 1_000_000},
                                        "volume": 1.0,
                                        "speed": 1.0,
                                        "reverse": False,
                                    }
                                ],
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            store = DraftStore()
            cp, content = store.load(draft_dir)
            content["duration"] = 3_000_000
            content["materials"] = {
                "audios": [
                    {
                        "id": "OUTER-AUD-COMB-MAT",
                        "name": "Clip ghép1",
                        "type": "music",  # CapCut stamps type="music" on audio compound clips!
                        "duration": 3_000_000,
                        "path": f"##_draftpath_placeholder_TEST_##/Resources/combination/{comb_uuid}_audio.aac",
                    },
                    {
                        "id": "ORPHAN-ENC-MAT",
                        "name": "OrphanEncrypted",
                        "type": "extract_music",
                        "duration": 1_000_000,
                        "path": str(orphan_enc_aac),
                    },
                ],
                "videos": [
                    {
                        "id": "OUTER-VID-COMB-MAT",
                        "material_name": "Clip ghép2",
                        "type": "video",
                        "extra_type_option": 2,
                        "has_audio": True,
                        "duration": 2_500_000,
                        "path": "",  # CapCut video compound clips always have empty outer path!
                    }
                ],
                "speeds": [{"id": "SPD-1X", "type": "speed", "speed": 1.0}],
                "drafts": [
                    {
                        "id": "DM-AUDIO-1",
                        "type": "combination",
                        "combination_id": comb_uuid,
                        "draft": {
                            "id": "SUB-AUD-1",
                            "name": "Clip ghép1",
                            "duration": 3_000_000,
                            "materials": {
                                "audios": [
                                    {
                                        "id": "IN-AUD-1",
                                        "name": "may_do_moi_1.wav",
                                        "type": "extract_music",
                                        "path": str(voice_a),
                                    },
                                    {
                                        "id": "IN-AUD-2",
                                        "name": "may_do_moi_2.wav",
                                        "type": "extract_music",
                                        "path": str(voice_b),
                                    },
                                ],
                                "videos": [],
                                "speeds": [],
                                "drafts": [],
                            },
                            "tracks": [
                                {
                                    "id": "SUB-TRK-A",
                                    "type": "audio",
                                    "attribute": 0,
                                    "segments": [
                                        {
                                            "id": "IN-SEG-1",
                                            "material_id": "IN-AUD-1",
                                            "target_timerange": {"start": 0, "duration": 1_400_000},
                                            "source_timerange": {"start": 100_000, "duration": 1_400_000},
                                            "volume": 2.71,
                                            "speed": 1.0,
                                            "reverse": False,
                                        },
                                        {
                                            "id": "IN-SEG-2",
                                            "material_id": "IN-AUD-2",
                                            "target_timerange": {"start": 1_400_000, "duration": 1_600_000},
                                            "source_timerange": {"start": 200_000, "duration": 1_600_000},
                                            "volume": 2.71,
                                            "speed": 1.0,
                                            "reverse": False,
                                        },
                                    ],
                                }
                            ],
                        },
                    },
                    {
                        "id": "DM-VIDEO-1",
                        "type": "combination",
                        "combination_id": "1AD1A0AB-5AD3-4361-9A1F-3F61C157E78A",
                        "draft": {
                            "id": "SUB-VID-1",
                            "name": "Clip ghép2",
                            "duration": 2_500_000,
                            "materials": {
                                "videos": [
                                    {
                                        "id": "IN-VID-1",
                                        "material_name": "clip_talking.mp4",
                                        "type": "video",
                                        "has_audio": True,
                                        "path": str(vid_mp4),
                                    },
                                    {
                                        "id": "IN-VID-NESTED-WRAP",
                                        "material_name": "Clip ghép lồng cấp 2",
                                        "type": "video",
                                        "extra_type_option": 2,
                                        "has_audio": True,
                                        "path": "",
                                    },
                                ],
                                "audios": [],
                                "speeds": [],
                                "drafts": [
                                    {
                                        "id": "DM-NESTED-DISK",
                                        "type": "combination",
                                        "combination_id": "COMB-NESTED-2",
                                        # Empty inline draft -> tests disk fallback subdraft/<id>/draft_content.json!
                                        "draft": {"id": nested_sub_id, "name": "Clip ghép lồng cấp 2", "tracks": []},
                                    }
                                ],
                            },
                            "tracks": [
                                {
                                    "id": "SUB-TRK-V",
                                    "type": "video",
                                    "attribute": 0,
                                    "segments": [
                                        {
                                            "id": "IN-VSEG-1",
                                            "material_id": "IN-VID-1",
                                            "target_timerange": {"start": 0, "duration": 1_500_000},
                                            "source_timerange": {"start": 0, "duration": 1_500_000},
                                            "volume": 1.0,
                                            "speed": 1.0,
                                            "reverse": False,
                                        },
                                        {
                                            "id": "IN-VSEG-2-NESTED",
                                            "material_id": "IN-VID-NESTED-WRAP",
                                            "extra_material_refs": ["DM-NESTED-DISK"],
                                            "target_timerange": {"start": 1_500_000, "duration": 1_000_000},
                                            "source_timerange": {"start": 0, "duration": 1_000_000},
                                            "volume": 1.0,
                                            "speed": 1.0,
                                            "reverse": False,
                                        },
                                    ],
                                }
                            ],
                        },
                    },
                ],
            }
            content["tracks"] = [
                {
                    # Unnamed audio track with Audio Compound Clip -> MUST classify as voice (NOT bgm!)
                    "id": "TRK-MAIN-AUD",
                    "type": "audio",
                    "name": "",
                    "flag": 0,
                    "attribute": 0,
                    "segments": [
                        {
                            "id": "OUTER-ASEG-1",
                            "material_id": "OUTER-AUD-COMB-MAT",
                            "extra_material_refs": ["DM-AUDIO-1", "SPD-1X"],
                            "target_timerange": {"start": 0, "duration": 3_000_000},
                            "source_timerange": {"start": 0, "duration": 3_000_000},
                            "volume": 1.0,
                            "speed": 1.0,
                            "reverse": False,
                        }
                    ],
                },
                {
                    # Main video track with trimmed Video Compound Clip (trimmed [0.5s..2.3s] -> placed at [0.4s..2.2s])
                    "id": "TRK-MAIN-VID",
                    "type": "video",
                    "name": "",
                    "flag": 0,
                    "attribute": 0,
                    "segments": [
                        {
                            "id": "OUTER-VSEG-1",
                            "material_id": "OUTER-VID-COMB-MAT",
                            "extra_material_refs": ["DM-VIDEO-1", "SPD-1X"],
                            "target_timerange": {"start": 400_000, "duration": 1_800_000},
                            "source_timerange": {"start": 500_000, "duration": 1_800_000},
                            "volume": 1.0,
                            "speed": 1.0,
                            "reverse": False,
                        }
                    ],
                },
                {
                    # Orphan encrypted combination cache without sub-draft -> rejected safely (0 audible)
                    "id": "TRK-ORPHAN-ENC",
                    "type": "audio",
                    "name": "Orphan",
                    "flag": 0,
                    "attribute": 0,
                    "segments": [
                        {
                            "id": "OUTER-ORPHAN-SEG",
                            "material_id": "ORPHAN-ENC-MAT",
                            "target_timerange": {"start": 0, "duration": 1_000_000},
                            "source_timerange": {"start": 0, "duration": 1_000_000},
                            "volume": 1.0,
                            "speed": 1.0,
                            "reverse": False,
                        }
                    ],
                },
            ]
            store.save_content(cp, content, draft_dir)
            store.synchronize_after_edit(draft_dir, content, display_name="CompoundClip_S_1b6")

            info = inspect_draft_tracks(draft_dir)
            by_id = {t["track_id"]: t for t in info["tracks"]}

            # 1) Audio Compound Clip unpacked cleanly (2 segments, classified as voice, NOT bgm!)
            aud_trk = by_id["TRK-MAIN-AUD"]
            self.assertEqual(aud_trk["classification"], "voice")
            self.assertTrue(aud_trk["default_voice_selected"])
            self.assertEqual(aud_trk["audible_segment_count"], 2)
            self.assertEqual(aud_trk["compound_clip_count"], 1)
            self.assertEqual(aud_trk["missing_files"], 0)
            self.assertIn("Clip ghép", aud_trk["status_label"])

            # 2) Video Compound Clip (including 2nd-level nested disk subdraft) unpacked & trimmed cleanly
            vid_trk = by_id["TRK-MAIN-VID"]
            self.assertEqual(vid_trk["classification"], "video_speech")
            self.assertTrue(vid_trk["default_voice_selected"])
            self.assertEqual(vid_trk["audible_segment_count"], 2)
            self.assertEqual(vid_trk["missing_files"], 0)
            self.assertAlmostEqual(vid_trk["span_start_s"], 0.4, places=2)
            self.assertAlmostEqual(vid_trk["span_end_s"], 2.2, places=2)

            # 3) Orphan encrypted combination file rejected (never sent as white noise to ffmpeg)
            orp_trk = by_id["TRK-ORPHAN-ENC"]
            self.assertEqual(orp_trk["audible_segment_count"], 0)
            self.assertEqual(orp_trk["missing_files"], 1)

            # 4) Export Audio Compound Clip & verify clean unencrypted waveform + alimiter peak guard
            exp_aud = export_draft_audio(
                draft_dir,
                AudioExportConfig(mode="audio_tracks", selected_track_ids=["TRK-MAIN-AUD"]),
                tmp_dir / "out_aud",
            )
            self.assertEqual(exp_aud["segment_count"], 2)
            self.assertAlmostEqual(exp_aud["duration_s"], 3.0, places=2)
            with wave.open(exp_aud["audio_path"], "rb") as wf:
                samples = array.array("h", wf.readframes(wf.getnframes()))
            peak = max(abs(x) for x in samples)
            self.assertGreater(peak, 4000)
            self.assertLessEqual(peak, 32700)  # alimiter prevented full-scale +-32768 hard clipping

            # 5) Export Video Compound Clip & insert SRT back into compound-clip draft
            exp_vid = export_draft_audio(
                draft_dir,
                AudioExportConfig(mode="video_tracks", selected_track_ids=["TRK-MAIN-VID"]),
                tmp_dir / "out_vid",
            )
            self.assertEqual(exp_vid["segment_count"], 2)
            self.assertAlmostEqual(exp_vid["duration_s"], 2.2, places=2)

            ins = insert_srt_into_draft(
                draft_dir,
                "1\n00:00:00,400 --> 00:00:02,100\nPhụ đề cho video và audio clip ghép\n",
                SubtitleStyleConfig(),
            )
            self.assertTrue(ins["ok"])
            self.assertEqual(ins["cue_count"], 1)

    def test_forbidden_paths_rejected(self) -> None:
        for forbidden in (r"D:\Bao\111926\some_draft", r"E:\capcut rv\draft1", r"\\MYCLOUDPR4100\share\draft"):
            with self.assertRaises(ElevenLabsSttError) as ctx:
                assert_writable_draft_path(Path(forbidden))
            self.assertEqual(ctx.exception.status, 403)

    def test_draft_track_classification_audio_export_and_srt_insertion(self) -> None:
        if not has_ffmpeg():
            self.skipTest("ffmpeg/ffprobe required for audio export test")
        with tempfile.TemporaryDirectory(prefix="elstt_draft_") as tmp_str:
            tmp_dir = Path(tmp_str)
            draft_dir = _build_synthetic_capcut_draft(tmp_dir / "d1", draft_name="Nhẫn Kim Cương 01")

            # 1. Track inspection classifies voice + unmuted video vs bgm/sfx/muted
            info = inspect_draft_tracks(draft_dir)
            by_name = {t["name"]: t for t in info["tracks"]}
            self.assertEqual(by_name["Voice-over"]["classification"], "voice")
            self.assertTrue(by_name["Voice-over"]["default_voice_selected"])
            self.assertEqual(by_name["SpeakerVideo"]["classification"], "video_speech")
            self.assertTrue(by_name["SpeakerVideo"]["default_voice_selected"])
            self.assertEqual(by_name["B-roll"]["classification"], "muted_video")
            self.assertFalse(by_name["B-roll"]["default_voice_selected"])
            self.assertEqual(by_name["Music"]["classification"], "bgm")
            self.assertFalse(by_name["Music"]["default_voice_selected"])
            self.assertEqual(by_name["SFX"]["classification"], "sfx")
            self.assertFalse(by_name["SFX"]["default_voice_selected"])
            self.assertEqual(info["text_track_count"], 1)

            # 2. Export audio in voice_only mode (2 tracks: Voice-over + SpeakerVideo; conflict flagged)
            self.assertTrue(info["has_audio_video_conflict"])
            out_voice = export_draft_audio(draft_dir, AudioExportConfig(mode="voice_only"), tmp_dir / "exp_voice")
            self.assertTrue(Path(out_voice["audio_path"]).is_file())
            self.assertEqual(len(out_voice["selected_tracks"]), 2)
            self.assertGreater(out_voice["size_bytes"], 1000)

            # 2b. Conflict resolution choices ('audio_only' vs 'video_only') & Vấn đề 1/2 overlay + -60dB + stray-tail rules
            out_aud_only = export_draft_audio(
                draft_dir,
                AudioExportConfig(
                    mode="voice_only",
                    conflict_choice_by_draft={str(draft_dir): "audio_only"},
                ),
                tmp_dir / "exp_aud_only",
            )
            self.assertEqual(len(out_aud_only["selected_tracks"]), 1)
            self.assertEqual(out_aud_only["selected_tracks"][0]["track_id"], by_name["Voice-over"]["track_id"])
            self.assertEqual(out_aud_only["selected_tracks"][0]["classification"], "voice")

            out_vid_only = export_draft_audio(
                draft_dir,
                AudioExportConfig(
                    mode="voice_only",
                    conflict_choice_by_draft={str(draft_dir): "video_only"},
                ),
                tmp_dir / "exp_vid_only",
            )
            self.assertEqual(len(out_vid_only["selected_tracks"]), 1)
            self.assertEqual(out_vid_only["selected_tracks"][0]["track_id"], by_name["SpeakerVideo"]["track_id"])
            self.assertEqual(out_vid_only["selected_tracks"][0]["classification"], "video_speech")

            # Mutate a clone to test: (a) float32 -60dB 0.0010000000474974513 muted,
            # (b) flag=2 unmuted overlay video skipped, (c) stray tail clip at 35s detected & trimmed!
            vd_clone = shutil.copytree(draft_dir, tmp_dir / "vd_edge_clone")
            c_path, c_json = DraftStore().load(vd_clone)
            for trk in c_json["tracks"]:
                if trk.get("name") == "B-roll":
                    trk["attribute"] = 0  # unmuted track!
                    trk["flag"] = 2       # CapCut overlay video track
                    trk["segments"][0]["volume"] = 7.4
                elif trk.get("name") == "SpeakerVideo":
                    trk["flag"] = 0
                    trk["segments"][0]["volume"] = 0.0010000000474974513  # CapCut -60dB slider float32!
                elif trk.get("name") == "Voice-over":
                    # Add a stray forgotten clip at 35s..36s (33s silent gap after 0..2s main voiceover)
                    stray_seg = json.loads(json.dumps(trk["segments"][0]))
                    stray_seg["id"] = "stray_seg_tail"
                    stray_seg["target_timerange"] = {"start": 35_000_000, "duration": 1_000_000}
                    stray_seg["source_timerange"] = {"start": 0, "duration": 1_000_000}
                    # Make main voiceover >= 4.5s so STRAY_TAIL_MIN_MAIN_END_S (4.0s) triggers
                    trk["segments"][0]["target_timerange"]["duration"] = 4_500_000
                    trk["segments"].append(stray_seg)
            DraftStore().save_content(c_path, c_json, vd_clone)

            vd_info = inspect_draft_tracks(vd_clone)
            vd_by_name = {t["name"]: t for t in vd_info["tracks"]}
            self.assertEqual(vd_by_name["SpeakerVideo"]["audible_segment_count"], 0)
            self.assertFalse(vd_by_name["SpeakerVideo"]["default_voice_selected"])
            self.assertEqual(vd_by_name["B-roll"]["classification"], "overlay_video")
            self.assertFalse(vd_by_name["B-roll"]["default_voice_selected"])
            self.assertFalse(vd_info["has_audio_video_conflict"])
            self.assertIsNotNone(vd_info["stray_tail"])
            self.assertTrue(vd_info["stray_tail"]["has_stray_tail"])
            self.assertAlmostEqual(vd_info["stray_tail"]["main_end_s"], 4.5, places=1)
            self.assertAlmostEqual(vd_info["stray_tail"]["full_end_s"], 36.0, places=1)

            trimmed_exp = export_draft_audio(
                vd_clone,
                AudioExportConfig(
                    mode="voice_only",
                    trim_tail_cutoff_s_by_draft={str(vd_clone): 4.5},
                ),
                tmp_dir / "exp_trimmed",
            )
            self.assertLessEqual(trimmed_exp["duration_s"], 4.6)

            # 3. Export audio in all_audio mode (4 tracks: Voice-over + SpeakerVideo + Music + SFX)
            out_all = export_draft_audio(draft_dir, AudioExportConfig(mode="all_audio"), tmp_dir / "exp_all")
            self.assertEqual(len(out_all["selected_tracks"]), 4)

            # 4. Export audio in custom_tracks, audio_tracks, and video_tracks modes
            voice_tid = by_name["Voice-over"]["track_id"]
            vid_tid = by_name["SpeakerVideo"]["track_id"]
            self.assertIn("Audio 1", by_name["Voice-over"]["lane_label"])
            self.assertIn("Track chính", by_name["SpeakerVideo"]["lane_label"])
            self.assertTrue(len(by_name["Voice-over"]["spans"]) >= 1)

            out_custom = export_draft_audio(
                draft_dir,
                AudioExportConfig(mode="custom_tracks", selected_track_ids=[voice_tid]),
                tmp_dir / "exp_custom",
            )
            self.assertEqual(len(out_custom["selected_tracks"]), 1)
            self.assertEqual(out_custom["selected_tracks"][0]["track_id"], voice_tid)

            out_audio_lane = export_draft_audio(
                draft_dir,
                AudioExportConfig(
                    mode="audio_tracks",
                    selected_track_ids_by_draft={str(draft_dir): [voice_tid]},
                ),
                tmp_dir / "exp_audio_lane",
            )
            self.assertEqual(len(out_audio_lane["selected_tracks"]), 1)
            self.assertEqual(out_audio_lane["selected_tracks"][0]["track_id"], voice_tid)

            out_video_lane = export_draft_audio(
                draft_dir,
                AudioExportConfig(
                    mode="video_tracks",
                    selected_track_ids_by_draft={str(draft_dir): [vid_tid]},
                ),
                tmp_dir / "exp_video_lane",
            )
            self.assertEqual(len(out_video_lane["selected_tracks"]), 1)
            self.assertEqual(out_video_lane["selected_tracks"][0]["track_id"], vid_tid)

            with self.assertRaises(ElevenLabsSttError) as empty_sel_ctx:
                export_draft_audio(
                    draft_dir,
                    AudioExportConfig(
                        mode="audio_tracks",
                        selected_track_ids_by_draft={str(draft_dir): []},
                    ),
                    tmp_dir / "exp_empty_lane",
                )
            self.assertEqual(empty_sel_ctx.exception.code, "NO_TRACKS_SELECTED")

            # 5. Insert SRT into draft -> backup created, .srt saved, brand-new text track added, old track preserved!
            store = DraftStore()
            content_path_before, content_before = store.load(draft_dir)
            original_raw_bytes = content_path_before.read_bytes()
            orig_text_track = next(t for t in content_before["tracks"] if t.get("type") == "text")

            sample_srt = (
                "1\n00:00:00,000 --> 00:00:01,500\nXin chào Sunny Gems\n\n"
                "2\n00:00:01,600 --> 00:00:03,200\nKim cương sáng rực rỡ\n"
            )
            style = SubtitleStyleConfig(
                size=9.5,
                color="#FFE082",
                bold=True,
                border_width=16.0,
                border_color="#111111",
                y_percent=-30.0,
                shadow=True,
            )
            ins = insert_srt_into_draft(draft_dir, sample_srt, style, always_new_track=True)
            self.assertTrue(Path(ins["backup_path"]).is_file())
            self.assertEqual(Path(ins["backup_path"]).read_bytes(), original_raw_bytes)
            self.assertTrue(Path(ins["srt_path"]).is_file())
            self.assertEqual(ins["cue_count"], 2)
            self.assertEqual(ins["existing_text_tracks_preserved"], 1)
            self.assertEqual(ins["total_text_tracks"], 2)

            _, content_after = store.load(draft_dir)
            text_tracks = [t for t in content_after["tracks"] if t.get("type") == "text"]
            self.assertEqual(len(text_tracks), 2)
            # Pre-existing text track completely untouched!
            self.assertEqual(text_tracks[0]["id"], orig_text_track["id"])
            self.assertEqual(len(text_tracks[0]["segments"]), 2)
            # New ElevenLabs track has 2 segments with requested transform_y (-30/50 = -0.6)
            el_track = text_tracks[1]
            self.assertEqual(el_track["id"], ins["inserted_track_id"])
            self.assertEqual(len(el_track["segments"]), 2)
            self.assertAlmostEqual(el_track["segments"][0]["clip"]["transform"]["y"], -0.6, places=4)

            # 6. Inline edit update replaces ONLY the ElevenLabs track, still preserves old track and backs up!
            edited_srt = "1\n00:00:00,000 --> 00:00:01,500\nXin chào Sunny Gems (đã sửa)\n"
            upd = insert_srt_into_draft(
                draft_dir,
                edited_srt,
                style,
                replace_track_id=ins["inserted_track_id"],
                always_new_track=False,
            )
            self.assertTrue(upd["replaced_elevenlabs_track"])
            self.assertEqual(upd["total_text_tracks"], 2)
            self.assertEqual(upd["cue_count"], 1)

            # Safety: attempting replace_track_id with a pre-existing user track ID NEVER overwrites it
            safe_add = insert_srt_into_draft(
                draft_dir,
                edited_srt,
                style,
                replace_track_id=orig_text_track["id"],
                always_new_track=False,
            )
            self.assertFalse(safe_add["replaced_elevenlabs_track"])
            self.assertEqual(safe_add["total_text_tracks"], 3)

            # 7. Overlapping & out-of-order SRT cues normalize cleanly (never crash with SegmentOverlap)
            overlapping_srt = (
                "1\n00:00:01,500 --> 00:00:03,200\nCâu thứ hai\n\n"
                "2\n00:00:00,000 --> 00:00:02,400\nCâu thứ nhất bị chồng\n"
            )
            ov_res = insert_srt_into_draft(
                draft_dir,
                overlapping_srt,
                style,
                always_new_track=True,
            )
            self.assertEqual(ov_res["cue_count"], 2)
            parsed_ov = parse_srt(ov_res["srt_text"])
            self.assertEqual(parsed_ov[0].text, "Câu thứ nhất bị chồng")
            self.assertEqual(parsed_ov[1].text, "Câu thứ hai")
            self.assertLessEqual(parsed_ov[0].end_us, parsed_ov[1].start_us)

            # 8. compute_audio_peaks handles both MP3 (ffmpeg fallback) and very short WAV (<180 frames)
            short_wav = write_pcm_wav(tmp_dir / "short_clip.wav", duration_sec=0.008)
            short_peaks = compute_audio_peaks(short_wav, buckets=180)
            self.assertEqual(len(short_peaks), 180)
            # Tail buckets must not drop to flat 0.04 on short clips
            self.assertGreater(max(short_peaks[-20:]), 0.1)

            mp3_path = tmp_dir / "sample_long.mp3"
            wav_2s = write_pcm_wav(tmp_dir / "sample_2s.wav", duration_sec=2.0)
            mp3_proc = subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", str(wav_2s), "-c:a", "libmp3lame", "-b:a", "64k", str(mp3_path)],
                capture_output=True,
                check=False,
            )
            if mp3_proc.returncode == 0 and mp3_path.is_file():
                mp3_peaks = compute_audio_peaks(mp3_path, buckets=120)
                self.assertEqual(len(mp3_peaks), 120)
                self.assertGreater(max(mp3_peaks), 0.5)

    def test_client_cache_and_bypass_cache(self) -> None:
        with tempfile.TemporaryDirectory(prefix="elstt_cache_") as tmp_str:
            tmp_dir = Path(tmp_str)
            wav = write_pcm_wav(tmp_dir / "sample.wav", duration_sec=1.0)
            client = ElevenLabsSttClient(tmp_dir / "cache")
            params = ElevenLabsSttParams(model_id="scribe_v2", language_code="vi")
            fake_resp = _FakeHttpResponse(
                200,
                {
                    "text": "Chào anh Tú",
                    "language_code": "vi",
                    "words": [{"text": "Chào", "start": 0.0, "end": 0.5, "type": "word"}],
                    "additional_formats": [
                        {
                            "requested_format": "srt",
                            "is_base64_encoded": False,
                            "content": "1\n00:00:00,000 --> 00:00:01,000\nChào anh Tú\n",
                        }
                    ],
                },
            )
            with mock.patch("core.jewelry.elevenlabs_stt.requests.Session.post", return_value=fake_resp) as post_mock:
                r1 = client.transcribe(wav, "sha_abc", params, api_key="sk_test_mock_key_123456")
                self.assertFalse(r1["cache_hit"])
                self.assertEqual(post_mock.call_count, 1)

                # 2nd call -> cache hit, 0 API calls
                r2 = client.transcribe(wav, "sha_abc", params, api_key="sk_test_mock_key_123456")
                self.assertTrue(r2["cache_hit"])
                self.assertEqual(post_mock.call_count, 1)

                # 3rd call with bypass_cache=True -> fresh API call
                r3 = client.transcribe(
                    wav, "sha_abc", params, bypass_cache=True, api_key="sk_test_mock_key_123456"
                )
                self.assertFalse(r3["cache_hit"])
                self.assertEqual(post_mock.call_count, 2)
                # Cached words[] are persisted & returned on cache hit
                self.assertTrue(r2["has_words"])
                self.assertEqual(len(r2["words"]), 1)
                self.assertEqual(r2["words"][0]["text"], "Chào")

    def test_layer2_tiktok_safe_width_and_draft_line_max_width(self) -> None:
        # Dynamic safe_max_chars_per_line scales inversely with font size and bold
        s6 = SubtitleStyleConfig(size=6.0, bold=True, safe_width_protect=True)
        s8 = SubtitleStyleConfig(size=8.0, bold=True, safe_width_protect=True)
        s8_reg = SubtitleStyleConfig(size=8.0, bold=False, safe_width_protect=True)
        s12 = SubtitleStyleConfig(size=12.0, bold=True, safe_width_protect=True)
        s8_unprot = SubtitleStyleConfig(size=8.0, bold=True, safe_width_protect=False)

        c6 = compute_safe_max_chars_per_line(s6)
        c8 = compute_safe_max_chars_per_line(s8)
        c8_reg = compute_safe_max_chars_per_line(s8_reg)
        c12 = compute_safe_max_chars_per_line(s12)
        c8_unprot = compute_safe_max_chars_per_line(s8_unprot)

        self.assertGreater(c6, c8)
        self.assertGreater(c8, c12)
        self.assertGreaterEqual(c8_reg, c8)
        self.assertGreater(c8_unprot, c8)
        self.assertAlmostEqual(effective_line_max_width(s8), 0.72, places=3)
        self.assertAlmostEqual(effective_line_max_width(s8_unprot), 0.82, places=3)
        self.assertEqual(c8, 31)
        self.assertEqual(c12, 20)
        # Boundary font sizes clamp safely into [8, 48]
        self.assertEqual(compute_safe_max_chars_per_line(SubtitleStyleConfig(size=2.0)), 48)
        self.assertEqual(compute_safe_max_chars_per_line(SubtitleStyleConfig(size=40.0)), 8)

        # Shop (20% bottom) vs CapCut Standard (14% bottom) distinction at y_percent=-30 (size 8, 2 lines)
        two_line_srt = "1\n00:00:00,000 --> 00:00:02,000\nNhẫn vàng 18K đẹp\nchế tác riêng hôm nay\n"
        shop_rep = analyze_srt_tiktok_safety(
            two_line_srt,
            SubtitleStyleConfig(size=8.0, bold=True, y_percent=-30.0, tiktok_safe_mode="tiktok_shop"),
        )
        std_rep = analyze_srt_tiktok_safety(
            two_line_srt,
            SubtitleStyleConfig(size=8.0, bold=True, y_percent=-30.0, tiktok_safe_mode="tiktok_standard"),
        )
        self.assertEqual(shop_rep["position_issue_cues"], 1)
        self.assertEqual(std_rep["position_issue_cues"], 0)
        self.assertTrue(std_rep["all_safe"])

        # L-shaped CapCut right rail: icons only exist below y=42% from top (so upper half has 3% right margin, lower half has 14%)
        upper_right = analyze_cue_tiktok_safety(
            "Đẹp quá trời luôn",
            SubtitleStyleConfig(size=8.0, bold=True, x_percent=24.0, y_percent=25.0, tiktok_safe_mode="tiktok_standard"),
        )
        lower_right = analyze_cue_tiktok_safety(
            "Đẹp quá trời luôn",
            SubtitleStyleConfig(size=8.0, bold=True, x_percent=24.0, y_percent=-15.0, tiktok_safe_mode="tiktok_standard"),
        )
        self.assertTrue(upper_right["safe"], upper_right)
        self.assertFalse(lower_right["safe"], lower_right)
        self.assertIn("right", lower_right["danger_edges"])

        # CapCut draft_content.json gets line_max_width=0.72 when safe_width_protect=True, 0.82 when False,
        # AND user's y_percent / x_percent are NEVER silently clamped or overwritten!
        with tempfile.TemporaryDirectory(prefix="elstt_l2_") as tmp_str:
            draft_dir = _build_synthetic_capcut_draft(
                Path(tmp_str) / "d_l2", draft_name="SafeWidthTest", include_video_speech=False
            )
            store = DraftStore()
            ins_prot = insert_srt_into_draft(
                draft_dir,
                two_line_srt,
                SubtitleStyleConfig(size=8.0, y_percent=-44.0, x_percent=-5.0, safe_width_protect=True),
                always_new_track=True,
            )
            self.assertAlmostEqual(ins_prot["line_max_width"], 0.72, places=3)
            self.assertEqual(ins_prot["caption_type"], "subtitle")
            self.assertTrue(ins_prot["caption_group_id"].startswith("import_"))
            self.assertTrue(ins_prot["srt_meta_registered"])
            _, content_after = store.load(draft_dir)
            trk_prot = next(t for t in content_after["tracks"] if t.get("id") == ins_prot["inserted_track_id"])
            # Native CapCut SRT Captions track: flag=1, material type="subtitle", add_type=2, group_id, base_content
            self.assertEqual(trk_prot.get("flag"), 1)
            seg0 = trk_prot["segments"][0]
            # User manual Y=-44 -> transform_y=-0.88, X=-5 -> transform_x=-0.10 preserved verbatim!
            self.assertAlmostEqual(seg0["clip"]["transform"]["y"], -0.88, places=4)
            self.assertAlmostEqual(seg0["clip"]["transform"]["x"], -0.10, places=4)
            texts_by_id = {m["id"]: m for m in (content_after.get("materials") or {}).get("texts") or []}
            mat0 = texts_by_id[seg0["material_id"]]
            self.assertAlmostEqual(mat0["line_max_width"], 0.72, places=3)
            self.assertEqual(mat0["type"], "subtitle")
            self.assertEqual(mat0["add_type"], 2)
            self.assertEqual(mat0["operation_type"], 2)
            self.assertEqual(mat0["group_id"], ins_prot["caption_group_id"])
            self.assertEqual(mat0["base_content"], mat0["content"])
            self.assertIn("start_time", mat0["words"])
            # draft_meta_info.json registers the .srt under draft_materials type=2 without duplicates on re-insert
            meta_after = json.loads((draft_dir / "draft_meta_info.json").read_text(encoding="utf-8"))
            srt_buckets = [b for b in (meta_after.get("draft_materials") or []) if b.get("type") == 2]
            self.assertEqual(len(srt_buckets), 1)
            self.assertEqual(len(srt_buckets[0]["value"]), 1)
            self.assertTrue(srt_buckets[0]["value"][0]["extra_info"].endswith(".srt"))

            ins_free = insert_srt_into_draft(
                draft_dir,
                two_line_srt,
                SubtitleStyleConfig(
                    size=8.0,
                    y_percent=30.0,
                    safe_width_protect=False,
                    shadow=True,
                    shadow_settings=SubtitleShadowSettings(
                        color="#FF3366",
                        opacity_percent=75.0,
                        blur=40.0,
                        distance=12.0,
                        angle=60.0,
                    ),
                ),
                always_new_track=True,
            )
            self.assertAlmostEqual(ins_free["line_max_width"], 0.82, places=3)
            _, content_free = store.load(draft_dir)
            trk_free = next(t for t in content_free["tracks"] if t.get("id") == ins_free["inserted_track_id"])
            seg_free = trk_free["segments"][0]
            texts_free = {m["id"]: m for m in (content_free.get("materials") or {}).get("texts") or []}
            mat_free = texts_free[seg_free["material_id"]]
            self.assertAlmostEqual(mat_free["line_max_width"], 0.82, places=3)
            self.assertTrue(mat_free["has_shadow"])
            self.assertEqual(mat_free["shadow_color"].upper(), "#FF3366")
            self.assertAlmostEqual(mat_free["shadow_alpha"], 0.75, places=3)
            self.assertAlmostEqual(mat_free["shadow_smoothing"], 1.2, places=3)
            self.assertAlmostEqual(mat_free["shadow_distance"], 12.0, places=3)
            self.assertAlmostEqual(mat_free["shadow_angle"], 60.0, places=3)
            rich_styles = json.loads(mat_free["content"]).get("styles") or []
            self.assertEqual(len(rich_styles[0]["shadows"]), 1)
            self.assertAlmostEqual(rich_styles[0]["shadows"][0]["alpha"], 0.75, places=3)
            self.assertAlmostEqual(rich_styles[0]["shadows"][0]["distance"], 12.0, places=3)
            self.assertAlmostEqual(rich_styles[0]["shadows"][0]["angle"], 60.0, places=3)

            ins_noshadow = insert_srt_into_draft(
                draft_dir,
                two_line_srt,
                SubtitleStyleConfig(size=8.0, shadow=False),
                always_new_track=True,
            )
            _, content_ns = store.load(draft_dir)
            trk_ns = next(t for t in content_ns["tracks"] if t.get("id") == ins_noshadow["inserted_track_id"])
            texts_ns = {m["id"]: m for m in (content_ns.get("materials") or {}).get("texts") or []}
            self.assertFalse(texts_ns[trk_ns["segments"][0]["material_id"]]["has_shadow"])

    def test_layer3_smart_vi_splitter_balanced_wrapper_and_edge_cases(self) -> None:
        # 1. Realistic Vietnamese speech reproducing test ttt edge cases
        raw_stream = [
            ("Màu", 12.02, 12.30, "speaker_0"),
            ("này", 12.32, 12.60, "speaker_0"),
            ("là", 12.62, 12.80, "speaker_0"),
            ("trong", 12.84, 13.18, "speaker_0"),
            ("lý", 13.20, 13.50, "speaker_0"),
            ("tím,", 13.52, 13.95, "speaker_0"),
            ("vừa", 14.05, 14.35, "speaker_0"),
            ("có", 14.40, 14.62, "speaker_0"),
            ("hẹ", 14.65, 14.95, "speaker_0"),
            ("vừa", 15.00, 15.20, "speaker_0"),
            ("có", 15.22, 15.40, "speaker_0"),
            ("đũa", 15.42, 15.65, "speaker_0"),
            ("luôn", 15.67, 15.80, "speaker_0"),
            ("mấy", 15.82, 15.90, "speaker_0"),
            ("chị.", 15.92, 16.12, "speaker_0"),
            ("Nhưng", 16.18, 16.40, "speaker_0"),
            ("mà", 16.42, 16.58, "speaker_0"),
            ("em", 16.60, 16.70, "speaker_0"),
            ("thấy", 16.72, 16.84, "speaker_0"),
            ("là", 16.86, 16.96, "speaker_0"),
            ("trong", 17.00, 17.25, "speaker_0"),
            ("cái", 17.27, 17.45, "speaker_0"),
            ("lô", 17.47, 17.65, "speaker_0"),
            ("này", 17.67, 17.90, "speaker_0"),
            ("á,", 17.92, 18.12, "speaker_0"),
            ("bản", 18.22, 18.42, "speaker_0"),
            ("hẹ", 18.44, 18.65, "speaker_0"),
            ("nó", 18.67, 18.74, "speaker_0"),
            ("nó", 18.76, 18.84, "speaker_0"),  # functional stutter "nó nó" -> "nó"
            ("đẹp", 18.90, 19.15, "speaker_0"),
            ("hơn", 19.17, 19.38, "speaker_0"),
            ("bản", 19.40, 19.62, "speaker_0"),
            ("đũa", 19.64, 19.85, "speaker_0"),
            ("nha.", 19.87, 20.00, "speaker_0"),
            # Speaker change!
            ("Còn", 20.10, 20.30, "speaker_1"),
            ("cái", 20.32, 20.50, "speaker_1"),
            ("này", 20.52, 20.70, "speaker_1"),
            ("giá", 20.72, 20.90, "speaker_1"),
            ("1,5", 20.92, 21.15, "speaker_1"),
            ("triệu", 21.17, 21.40, "speaker_1"),
            ("nó", 21.42, 21.55, "speaker_1"),
            ("sẽ", 21.57, 21.70, "speaker_1"),
            ("trong", 21.72, 21.85, "speaker_1"),
            ("trong", 21.87, 22.00, "speaker_1"),
            ("trong", 22.02, 22.15, "speaker_1"),
            ("trong", 22.17, 22.30, "speaker_1"),
            ("trong.", 22.32, 22.50, "speaker_1"),
        ]
        words = [
            {"text": t, "start": s, "end": e, "type": "word", "speaker_id": spk}
            for t, s, e, spk in raw_stream
        ]
        params = ElevenLabsSttParams(
            language_code="vi",
            max_characters_per_line=24,
            max_segment_chars=48,
            max_segment_duration_s=3.5,
        )
        pp = PostProcessConfig(
            smart_vi_split=True,
            balanced_two_line_wrap=True,
            snap_short_gaps=True,
            max_snap_gap_s=0.20,
            clean_inner_punctuation=True,
            collapse_colloquial_repeats=True,
            strip_trailing_punctuation=True,
        )
        style = SubtitleStyleConfig(size=8.0, bold=True, y_percent=-15.0, safe_width_protect=True)
        built = smart_words_to_srt(words, params, post_process=pp, style=style)
        final_srt, _ = post_process_srt(
            built,
            pp,
            max_chars_per_line=compute_safe_max_chars_per_line(style),
            lang="vi",
        )
        cues = parse_srt(final_srt)
        self.assertGreaterEqual(len(cues), 5)
        all_texts = [c.text for c in cues]
        joined_all = "\n".join(all_texts)

        safe_lim = compute_safe_max_chars_per_line(style)
        # Must NOT mix tail of old sentence ("chị") with "Nhưng mà"
        for txt in all_texts:
            self.assertFalse("chị" in txt and "Nhưng mà" in txt, f"Mixed sentence boundary: {txt!r}")
            # Must NOT exceed 2 lines or safe width
            lines = txt.splitlines()
            self.assertLessEqual(len(lines), 2, f"More than 2 lines: {txt!r}")
            for ln in lines:
                self.assertLessEqual(len(ln), safe_lim, f"Exceeded safe width ({safe_lim}): {ln!r}")
            # Must NOT leave orphan 1-word cue "là"
            self.assertNotEqual(txt.strip().lower(), "là")
            # Must NOT leave lonely short Vietnamese particle on line 2
            if len(lines) == 2:
                self.assertNotIn(lines[1].strip().lower(), {"nha", "á", "luôn", "cái"})

        # Compound words kept intact (no line break splitting "mấy\nchị" or "trong\nlý")
        self.assertNotIn("mấy\nchị", joined_all)
        self.assertNotIn("bản\nhẹ", joined_all)
        self.assertNotIn("bản\nđũa", joined_all)
        # Colloquial repeats collapsed ("trong trong trong trong trong" -> "trong trong", "nó nó" -> "nó")
        self.assertNotIn("trong trong trong", joined_all)
        self.assertIn("trong trong", joined_all)
        self.assertNotIn("nó nó", joined_all)
        # Decimal comma "1,5" preserved while inner clause comma cleaned
        self.assertIn("1,5", joined_all)
        self.assertNotIn("tím,", joined_all)
        # Speaker boundary separated ("nha" vs "Còn cái này")
        for txt in all_texts:
            self.assertFalse("đũa" in txt and "1,5" in txt, f"Crossed speaker boundary: {txt!r}")
        # Short gaps <= 0.20s snapped to 0
        for i in range(len(cues) - 1):
            gap_s = (cues[i + 1].start_us - cues[i].end_us) / 1_000_000.0
            self.assertFalse(0.001 < gap_s <= 0.20, f"Un-snapped short gap {gap_s:.3f}s between cue {i+1} and {i+2}")

        # 2. Balanced 2-line wrapper specific assertions
        self.assertEqual(wrap_caption_balanced("Nó đẹp má ơi luôn", 24), "Nó đẹp má ơi luôn")
        wrapped_nha = wrap_caption_balanced("đẹp hơn bản đũa nha", 16)
        self.assertEqual(len(wrapped_nha.splitlines()), 2)
        self.assertNotEqual(wrapped_nha.splitlines()[1], "nha")
        # Single giant unbreakable token & malformed words[] edge cases (no infinite recursion or crash)
        giant = "A" * 60
        self.assertEqual(wrap_caption_balanced(giant, 16), giant)
        self.assertIn(giant, wrap_caption_balanced(f"{giant} ok", 16))
        malformed_words = [
            None,
            {"type": "spacing", "text": " ", "start": 0.0, "end": 0.1},
            {"type": "word", "text": "bad", "start": float("nan"), "end": 1.0},
            {"type": "word", "text": "inf", "start": 0.0, "end": float("inf")},
            {"type": "word", "text": "", "start": 0.0, "end": 0.5},
        ]
        self.assertEqual(smart_words_to_srt(malformed_words, params), "")
        self.assertEqual(smart_words_to_srt([], params), "")
        # English balanced wrapping works cleanly
        en_wrapped = wrap_caption_balanced("Only 12 pieces crafted for this limited drop", 24, lang="en")
        self.assertEqual(len(en_wrapped.splitlines()), 2)
        self.assertTrue(all(len(ln) <= 24 for ln in en_wrapped.splitlines()))

        # Colloquial repeats collapsed across wrapped lines too ("trong trong trong\ntrong" -> "trong trong")
        rep_srt, _ = post_process_srt(
            "1\n00:00:00,000 --> 00:00:01,500\ntrong trong trong\ntrong\n",
            PostProcessConfig(collapse_colloquial_repeats=True),
        )
        self.assertEqual(parse_srt(rep_srt)[0].text, "trong trong")

        # 3. Auto-fit tightens overflowing 3-line / wide SRT without moving user's Y
        ugly_srt = (
            "1\n00:00:00,000 --> 00:00:04,500\n"
            "Ngày hôm nay là về mẹ em quay một lô ngọc cẩm thạch màu này là trong lý tím đẹp quá trời luôn mấy chị ơi\n"
        )
        user_style = SubtitleStyleConfig(size=10.0, bold=True, y_percent=-40.0, tiktok_safe_mode="tiktok_shop")
        fit_res = auto_fit_srt_for_tiktok(ugly_srt, user_style)
        self.assertTrue(fit_res["ok"])
        self.assertEqual(fit_res["tiktok_safety"]["width_issue_cues"], 0)
        self.assertEqual(fit_res["tiktok_safety"]["multiline_issue_cues"], 0)
        # Position warning stays accurate because auto-fit NEVER silently changes user's y_percent=-40!
        self.assertGreater(fit_res["tiktok_safety"]["position_issue_cues"], 0)
        self.assertGreaterEqual(fit_res["cue_count"], 2)

    def test_layer1_to_4_edge_case_regressions(self) -> None:
        # 1. wrap_caption_balanced strictly obeys char & visual limits (no +2 overflow leak)
        for lim in (12, 16, 20, 24):
            for sample in (
                "Nhẫn vàng mười tám ca đẹp lắm nha mấy chị",
                "MÀU ĐỎ ĐẬM ĐẸP MÊ MẨN ÔM",
                "một hai ba bốn năm sáu bảy tám chín mười",
            ):
                wrapped = wrap_caption_balanced(sample, lim)
                for ln in wrapped.splitlines():
                    self.assertLessEqual(len(ln), lim, f"Exceeded char limit {lim}: {ln!r}")
                    self.assertLessEqual(
                        estimate_line_visual_chars(ln),
                        lim + 0.8,
                        f"Exceeded visual limit {lim + 0.8}: {ln!r}",
                    )

        # 2. ALL CAPS Vietnamese visual-width overflow is clearly labeled & fixed by auto_fit
        st8 = SubtitleStyleConfig(size=8.0, bold=True, y_percent=0.0, safe_width_protect=True)
        wide_srt = "1\n00:00:00,000 --> 00:00:03,000\nMÀU ĐỎ ĐẬM ĐẸP MÊ MẨN ÔM ĐÃ QUÁ\n"
        before_wide = analyze_srt_tiktok_safety(wide_srt, st8)
        self.assertEqual(before_wide["width_issue_cues"], 1)
        self.assertIn("Chữ rộng/in hoa", before_wide["cues"][0]["reasons"][0])
        fit_wide = auto_fit_srt_for_tiktok(wide_srt, st8)
        self.assertTrue(fit_wide["tiktok_safety"]["all_safe"], fit_wide)

        # 3. Shifted X inside safe box (+15%) tightens to horizontal clearance; X in red zone (+40%) flags X position
        st_x15 = SubtitleStyleConfig(size=8.0, bold=True, y_percent=0.0, x_percent=15.0, safe_width_protect=True)
        fit_x15 = auto_fit_srt_for_tiktok(
            "1\n00:00:00,000 --> 00:00:03,000\nNhẫn vàng 18K đẹp quá trời luôn mấy chị\n",
            st_x15,
        )
        self.assertTrue(fit_x15["tiktok_safety"]["all_safe"], fit_x15)
        self.assertLessEqual(fit_x15["target_max_chars_per_line"], 19)

        st_x40 = SubtitleStyleConfig(size=8.0, bold=True, y_percent=0.0, x_percent=40.0, safe_width_protect=True)
        rep_x40 = analyze_cue_tiktok_safety("Ok", st_x40)
        self.assertTrue(rep_x40["width_safe"])
        self.assertFalse(rep_x40["position_safe"])
        self.assertTrue(rep_x40["x_position_danger"])

        # 4. Colloquial repeat collapsing preserves digits ("9 9 9") AND terminal punctuation in 2-word stutters
        w_num = [
            {"text": "Giá", "start": 0.0, "end": 0.2, "type": "word"},
            {"text": "9", "start": 0.22, "end": 0.35, "type": "word"},
            {"text": "9", "start": 0.37, "end": 0.50, "type": "word"},
            {"text": "9", "start": 0.52, "end": 0.65, "type": "word"},
            {"text": "ngàn", "start": 0.67, "end": 0.90, "type": "word"},
            {"text": "đẹp", "start": 1.0, "end": 1.2, "type": "word"},
            {"text": "quá", "start": 1.22, "end": 1.4, "type": "word"},
            {"text": "đẹp", "start": 1.42, "end": 1.6, "type": "word"},
            {"text": "quá!", "start": 1.62, "end": 1.8, "type": "word"},
            {"text": "Mua", "start": 1.85, "end": 2.0, "type": "word"},
            {"text": "ngay", "start": 2.02, "end": 2.2, "type": "word"},
        ]
        s_num = smart_words_to_srt(
            w_num,
            ElevenLabsSttParams(),
            post_process=PostProcessConfig(collapse_colloquial_repeats=True, strip_trailing_punctuation=True),
        )
        c_num = parse_srt(s_num)
        self.assertIn("9 9 9", s_num)
        self.assertIn("đẹp quá", s_num)
        self.assertNotIn("!", s_num)
        self.assertEqual(len(c_num), 2)
        # And when punctuation stripping is OFF, '!' is preserved across repeat collapsing
        s_num_keep = smart_words_to_srt(
            w_num,
            ElevenLabsSttParams(),
            post_process=PostProcessConfig(
                collapse_colloquial_repeats=True,
                strip_trailing_punctuation=False,
                clean_inner_punctuation=False,
            ),
        )
        self.assertIn("đẹp quá!", s_num_keep)

        # 5. SRT fallback resplit never merges different speakers, preserves [speaker_0] across split cues,
        #    and splits mixed-sentence tail + capitalized Vietnamese starter ("chị\nNhưng mà em thấy")
        diff_spk_srt = (
            "1\n00:00:00,000 --> 00:00:01,500\n[S0] Vậy hả chị\n\n"
            "2\n00:00:01,550 --> 00:00:01,800\n[S1] Dạ\n"
        )
        rs_diff, _ = resplit_srt_cues(
            diff_spk_srt,
            max_chars_per_line=28,
            max_segment_chars=56,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(),
        )
        self.assertEqual(len(parse_srt(rs_diff)), 2)

        long_spk_srt = (
            "1\n00:00:00,000 --> 00:00:04,000\n"
            "[speaker_0] Màu này là trong lý tím đẹp quá trời luôn mấy chị ơi mua ngay kẻo hết\n"
        )
        rs_long_spk, _ = resplit_srt_cues(
            long_spk_srt,
            max_chars_per_line=20,
            max_segment_chars=40,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(),
        )
        spk_cues = parse_srt(rs_long_spk)
        self.assertGreaterEqual(len(spk_cues), 3)
        for c in spk_cues:
            self.assertTrue(c.text.startswith("[speaker_0]"), f"Lost speaker tag: {c.text!r}")

        mixed_srt = (
            "1\n00:00:14,500 --> 00:00:15,880\ncó hẹ vừa có đũa\nluôn mấy\n\n"
            "2\n00:00:15,920 --> 00:00:16,800\nchị\nNhưng mà em thấy\n"
        )
        rs_mixed, _ = resplit_srt_cues(
            mixed_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(),
        )
        mixed_cues = parse_srt(rs_mixed)
        for c in mixed_cues:
            self.assertFalse("chị" in c.text and "Nhưng mà" in c.text, f"Glued across sentence starter: {c.text!r}")

        # 6. Legacy pre-upgrade profiles.json loads cleanly with Layer 1-3 defaults while preserving user y_percent
        with tempfile.TemporaryDirectory(prefix="elstt_legacy_prof_") as tmp_str:
            legacy_path = Path(tmp_str) / "profiles.json"
            legacy_path.write_text(
                json.dumps(
                    {
                        "active_profile_id": "legacy_1",
                        "profiles": [
                            {
                                "profile_id": "legacy_1",
                                "name": "Profile Cũ",
                                "stt": {"model_id": "scribe_v3", "language_code": "vi"},
                                "post_process": {"apply_sunny_glossary": True},
                                "style": {"size": 9.0, "y_percent": -35.0},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            loaded = ElevenLabsProfileStore(Path(tmp_str)).list_profiles()
            p0 = loaded["profiles"][0]
            self.assertEqual(p0["style"]["y_percent"], -35.0)
            self.assertTrue(p0["style"]["tiktok_safe_zone"])
            self.assertTrue(p0["style"]["safe_width_protect"])
            self.assertEqual(p0["style"]["tiktok_safe_mode"], "tiktok_standard")
            self.assertTrue(p0["post_process"]["smart_vi_split"])
            self.assertTrue(p0["post_process"]["balanced_two_line_wrap"])

    def test_resplit_splits_mixed_sentence_cues_and_protects_proper_nouns(self) -> None:
        # Realistic test-ttt mixed-sentence cues where line 1 ends lowercase and line 2 begins a capitalized VI sentence
        mixed_ttt_srt = (
            "1\n00:00:36,540 --> 00:00:38,040\n5 chiếc bản hẹ này\nthì màu nó\n\n"
            "2\n00:00:38,100 --> 00:00:39,380\nđậm nè\nĐây đây đây đây\n\n"
            "3\n00:00:44,840 --> 00:00:46,000\nChiếc này nó cũng\ny chang\n\n"
            "4\n00:00:46,080 --> 00:00:47,120\nvậy\nChiếc này cũng\n\n"
            "5\n00:00:47,200 --> 00:00:47,400\nvậy\n\n"
            "6\n00:01:31,000 --> 00:01:32,540\nBông nở hả?\nTrắng trắng trắng\n\n"
            "7\n00:01:32,600 --> 00:01:34,000\ntrắng\nNhìn nói hơi kỳ\n\n"
            "8\n00:01:34,060 --> 00:01:34,200\nchứ\n\n"
            "9\n00:01:37,940 --> 00:01:39,680\ngià là thích bông\nbông nở nở\n\n"
            "10\n00:01:39,760 --> 00:01:40,760\nnở nở\nNgười ta kêu bông\n\n"
            "11\n00:01:40,820 --> 00:01:41,160\nnở\n\n"
            "12\n00:01:49,220 --> 00:01:51,120\nnó mịn mịn nè\nNhà bản hẹ\n\n"
            "13\n00:01:54,720 --> 00:01:56,040\nbản đũa?\nCó gì cho em biết\n\n"
            "14\n00:01:56,080 --> 00:01:57,280\nnha\nChứ em là em thích\n\n"
            "15\n00:01:57,340 --> 00:01:57,500\nbản\n\n"
            "16\n00:01:57,560 --> 00:01:59,100\nhẹ đó\nNhìn mấy cái chiếc\n\n"
            "17\n00:01:59,160 --> 00:01:59,320\nhẹ\n\n"
            "18\n00:02:03,700 --> 00:02:05,240\nrộng thì nhìn nó\nthướt tha\n\n"
            "19\n00:02:05,360 --> 00:02:06,700\nhơn\nBản hẹ thì người\n"
        )
        pp = PostProcessConfig(
            strip_trailing_punctuation=True,
            balanced_two_line_wrap=True,
            snap_short_gaps=True,
            clean_inner_punctuation=True,
            collapse_colloquial_repeats=True,
        )
        res_srt, stats = resplit_srt_cues(
            mixed_ttt_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=pp,
            lang="vi",
        )
        cues = parse_srt(res_srt)
        texts = [c.text for c in cues]
        flat_texts = [" ".join(t.split()) for t in texts]
        self.assertGreater(stats["split_cues"], 0)
        self.assertGreater(stats["gaps_snapped"], 0)

        # None of the 8 mixed-sentence boundaries may remain glued (tail before capitalized head inside one cue)
        forbidden_pairs = (
            ("đậm nè", "Đây"),
            ("vậy", "Chiếc này"),
            ("trắng", "Nhìn nói"),
            ("nở", "Người ta"),
            ("mịn mịn nè", "Nhà bản hẹ"),
            ("nha", "Chứ em"),
            ("hẹ đó", "Nhìn mấy"),
            ("hơn", "Bản hẹ"),
        )
        for ft in flat_texts:
            for tail_part, head_part in forbidden_pairs:
                idx_tail = ft.find(tail_part)
                idx_head = ft.find(head_part)
                self.assertFalse(
                    idx_tail >= 0 and idx_head > idx_tail,
                    f"Mixed sentence stayed glued ({tail_part!r} -> {head_part!r}): {ft!r}",
                )

        # Lowercase orphan tails attach cleanly backward onto the previous sentence and new sentences stand cleanly
        self.assertIn("đậm nè", flat_texts)
        self.assertIn("Đây đây", flat_texts)
        self.assertIn("Chiếc này nó cũng y chang vậy", flat_texts)
        self.assertIn("Chiếc này cũng vậy", flat_texts)
        self.assertIn("Nhà bản hẹ", flat_texts)
        self.assertIn("Có gì cho em biết nha", flat_texts)
        self.assertIn("Chứ em là em thích", flat_texts)
        self.assertIn("bản hẹ đó", flat_texts)
        self.assertIn("Người ta kêu bông nở", flat_texts)
        self.assertIn("Nhìn nói hơi kỳ chứ", flat_texts)
        self.assertIn("Bản hẹ thì người", flat_texts)
        self.assertTrue(any("thướt tha hơn" in ft for ft in flat_texts), flat_texts)

        # Every resulting cue obeys <= 2 lines, <= 16 chars/line, and monotonic timestamps
        for idx, c in enumerate(cues):
            lines = c.text.splitlines()
            self.assertLessEqual(len(lines), 2, c.text)
            for ln in lines:
                self.assertLessEqual(len(ln), 16, ln)
            if idx + 1 < len(cues):
                self.assertLessEqual(c.end_us, cues[idx + 1].start_us)

        # Negative cases: foreign proper nouns, ALL-CAPS acronyms, CamelCase brands, Title-Case chains,
        # ALL-CAPS captions, and prepositions before country names MUST NOT be falsely split into 2 cues
        non_split_cases = [
            "1\n00:00:00,000 --> 00:00:02,000\nngọc cẩm thạch\nTaipei\n",
            "1\n00:00:00,000 --> 00:00:02,000\nđộ cứng\nMohs 9 nha\n",
            "1\n00:00:00,000 --> 00:00:02,000\nđặt hàng\nTISO ngay\n",
            "1\n00:00:00,000 --> 00:00:02,000\nchỉnh bằng\nCapCut pro\n",
            "1\n00:00:00,000 --> 00:00:02,000\nsản phẩm của\nSunny Gems\n",
            "1\n00:00:00,000 --> 00:00:02,000\nngọc ở\nViệt Nam đẹp\n",
            "1\n00:00:00,000 --> 00:00:02,000\nNguyễn Văn\nAn đi chơi\n",
            "1\n00:00:00,000 --> 00:00:02,000\nMÀU ĐỎ ĐẬM\nĐẸP MÊ MẨN\n",
            "1\n00:00:00,000 --> 00:00:02,000\nnhập từ\nNhật về\n",
        ]
        for sample in non_split_cases:
            out_s, _ = resplit_srt_cues(
                sample,
                max_chars_per_line=24,
                max_segment_chars=48,
                max_segment_duration_s=3.5,
                post_process=PostProcessConfig(),
                lang="vi",
            )
            self.assertEqual(len(parse_srt(out_s)), 1, f"Falsely split proper noun/brand cue: {sample!r} -> {out_s!r}")

        # Mid-cue sentence period exposed by split gets stripped when strip_trailing_punctuation=True
        mid_dot_srt = "1\n00:00:00,000 --> 00:00:01,500\nxem. Đũa thì-\n"
        out_dot_on, _ = resplit_srt_cues(
            mid_dot_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(strip_trailing_punctuation=True, clean_inner_punctuation=True),
            lang="vi",
        )
        self.assertEqual([c.text for c in parse_srt(out_dot_on)], ["xem", "Đũa thì"])

    def test_compound_word_protection_across_wraps_and_cue_boundaries(self) -> None:
        # 1. Balanced wrapper keeps atomic compounds intact when an alternative split fits the line limit
        self.assertEqual(
            wrap_caption_balanced("một lô ngọc cẩm thạch Taipei", 16, lang="vi"),
            "một lô ngọc\ncẩm thạch Taipei",
        )
        self.assertEqual(
            wrap_caption_balanced("nhìn cảm giác giống lang ben", 16, lang="vi"),
            "nhìn cảm giác\ngiống lang ben",
        )
        self.assertEqual(
            wrap_caption_balanced("nào cá tính mới đeo bản hẹ", 16, lang="vi"),
            "nào cá tính\nmới đeo bản hẹ",
        )
        self.assertEqual(
            wrap_caption_balanced("Màu này là trong lý tím vừa", 16, lang="vi"),
            "Màu này là\ntrong lý tím vừa",
        )
        self.assertEqual(
            wrap_caption_balanced("Sau lô này mấy chị đánh giá", 16, lang="vi"),
            "Sau lô này\nmấy chị đánh giá",
        )

        # 2. Cue whose only 2-line wrap at limit=16 would tear "lang ben" splits cleanly AND repairs cross-cue "bà | già"
        lang_ben_srt = (
            "1\n00:01:36,660 --> 00:01:37,900\nMình kêu lang ben\nchứ mấy bà\n\n"
            "2\n00:01:37,940 --> 00:01:39,680\ngià là thích bông\nbông nở nở\n"
        )
        lb_out, lb_stats = resplit_srt_cues(
            lang_ben_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(),
            lang="vi",
        )
        lb_cues = parse_srt(lb_out)
        lb_joined = "\n".join(c.text for c in lb_cues)
        self.assertNotIn("lang\nben", lb_joined)
        self.assertIn("lang ben", lb_joined)
        self.assertIn("bà già", lb_joined)
        self.assertGreaterEqual(lb_stats["repaired_compounds"], 1)
        for c in lb_cues:
            for ln in c.text.splitlines():
                self.assertLessEqual(len(ln), 16, ln)

        # 3. Cross-cue compound boundary repair on torn server-SRT compounds ("cá|tính", "đánh|giá", "cảm|giác", "bản|đũa")
        torn_compounds_srt = (
            "1\n00:00:00,000 --> 00:00:01,500\nlà lúc nào nó cũng\nnhìn cảm\n\n"
            "2\n00:00:01,540 --> 00:00:03,000\ngiác nó có duyên\nhơn đũa á\n\n"
            "3\n00:00:05,000 --> 00:00:06,200\nBản hẹ thì người\n\n"
            "4\n00:00:06,260 --> 00:00:06,720\nnào cá\n\n"
            "5\n00:00:06,780 --> 00:00:07,800\ntính thì mới đeo\nbản hẹ\n\n"
            "6\n00:00:10,000 --> 00:00:10,760\nCòn đâu mà đánh\n\n"
            "7\n00:00:10,820 --> 00:00:11,580\ngiá nữa\n\n"
            "8\n00:00:14,000 --> 00:00:15,500\nNè có chiếc này\nnó là bản\n\n"
            "9\n00:00:15,560 --> 00:00:17,100\nđũa nó đỡ bông\nhơn tí nè\n"
        )
        rep_out, rep_stats = resplit_srt_cues(
            torn_compounds_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(),
            lang="vi",
        )
        rep_cues = parse_srt(rep_out)
        rep_flat = [" ".join(c.text.split()) for c in rep_cues]
        self.assertGreaterEqual(rep_stats["repaired_compounds"], 4)
        for compound in ("cảm giác", "cá tính", "đánh giá", "bản đũa"):
            self.assertTrue(any(compound in ft for ft in rep_flat), f"Missing repaired {compound!r} in {rep_flat}")
        # Timestamps remain strictly monotonic and non-overlapping, and all lines fit <= 16 chars
        for idx, c in enumerate(rep_cues):
            self.assertGreater(c.end_us, c.start_us)
            if idx + 1 < len(rep_cues):
                self.assertLessEqual(c.end_us, rep_cues[idx + 1].start_us)
            for ln in c.text.splitlines():
                self.assertLessEqual(len(ln), 16, ln)

        # 4. Cross-cue repair MUST NOT cross speaker boundaries or long pauses (>0.22s)
        guard_srt = (
            "1\n00:00:00,000 --> 00:00:01,000\n[S0] Còn đâu mà đánh\n\n"
            "2\n00:00:01,050 --> 00:00:02,000\n[S1] giá nữa\n\n"
            "3\n00:00:05,000 --> 00:00:06,000\nCòn đâu mà đánh\n\n"
            "4\n00:00:06,600 --> 00:00:07,500\ngiá nữa\n"
        )
        guard_out, guard_stats = resplit_srt_cues(
            guard_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(),
            lang="vi",
        )
        self.assertEqual(guard_stats["repaired_compounds"], 0, guard_out)

        # 5. Word-level smart_words_to_srt also keeps "cẩm thạch" & "lang ben" & "bà già" intact at limit=16
        seq = [
            "một", "lô", "ngọc", "cẩm", "thạch", "Taipei.",
            "Mình", "kêu", "lang", "ben", "chứ", "mấy", "bà", "già", "thích", "bông", "nở.",
        ]
        words = [
            {"text": w, "start": round(i * 0.28, 2), "end": round(i * 0.28 + 0.24, 2), "type": "word", "speaker_id": "s0"}
            for i, w in enumerate(seq)
        ]
        sw_srt = smart_words_to_srt(
            words,
            ElevenLabsSttParams(language_code="vi", max_characters_per_line=16, max_segment_chars=32),
            post_process=PostProcessConfig(smart_vi_split=True, balanced_two_line_wrap=True),
            style=SubtitleStyleConfig(size=12.0, bold=True, safe_width_protect=True),
        )
        self.assertNotIn("cẩm\nthạch", sw_srt)
        self.assertNotIn("lang\nben", sw_srt)
        self.assertNotIn("bà\ngià", sw_srt)

    def test_standalone_capitalized_short_cues_preserved_while_lowercase_orphans_merge(self) -> None:
        # 1. resplit_srt_cues: standalone capitalized 1-word cues >= 0.38s (OK, Đây, Trắng, Mịn) MUST stay standalone
        ok_srt = (
            "1\n00:02:23,960 --> 00:02:24,720\nCòn đâu mà đánh\n\n"
            "2\n00:02:24,780 --> 00:02:25,540\ngiá nữa\n\n"
            "3\n00:02:25,700 --> 00:02:26,140\nOK\n\n"
            "4\n00:02:30,000 --> 00:02:30,800\nnhìn đẹp lắm\n\n"
            "5\n00:02:30,900 --> 00:02:31,280\nĐây\n\n"
            "6\n00:02:33,000 --> 00:02:33,800\nmàu này nhìn\n\n"
            "7\n00:02:33,900 --> 00:02:34,320\nTrắng\n\n"
            "8\n00:02:36,000 --> 00:02:36,800\nchất ngọc này\n\n"
            "9\n00:02:36,920 --> 00:02:37,350\nMịn\n"
        )
        out_ok, _ = resplit_srt_cues(
            ok_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(),
            lang="vi",
        )
        ok_texts = [c.text for c in parse_srt(out_ok)]
        for standalone in ("OK", "Đây", "Trắng", "Mịn"):
            self.assertIn(standalone, ok_texts, f"Standalone capitalized cue {standalone!r} was merged: {ok_texts}")
        self.assertFalse(any("giá nữa" in t and "OK" in t for t in ok_texts), ok_texts)
        self.assertIn("đánh giá nữa", ok_texts)

        # 2. Standalone 1-word capitalized interjection (<0.38s) before a capitalized VI sentence ("Ờ" + "Sao khách nào")
        interj_srt = (
            "1\n00:01:16,740 --> 00:01:17,060\nỜ\n\n"
            "2\n00:01:17,100 --> 00:01:18,240\nSao khách nào mà\nthích bông\n"
        )
        out_interj, _ = resplit_srt_cues(
            interj_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(),
            lang="vi",
        )
        interj_texts = [c.text for c in parse_srt(out_interj)]
        self.assertEqual(interj_texts[0], "Ờ", interj_texts)
        self.assertFalse(any("Ờ Sao" in t for t in interj_texts), interj_texts)

        # 3. Lowercase orphan tails (even >= 0.38s) STILL merge backward cleanly when fitting
        lc_orphan_srt = (
            "1\n00:00:00,000 --> 00:00:01,000\nCó gì cho em biết\n\n"
            "2\n00:00:01,080 --> 00:00:01,500\nnha\n"
        )
        out_lc, _ = resplit_srt_cues(
            lc_orphan_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(),
            lang="vi",
        )
        lc_cues = parse_srt(out_lc)
        self.assertEqual(len(lc_cues), 1)
        self.assertEqual(" ".join(lc_cues[0].text.split()), "Có gì cho em biết nha")

        # 4. smart_words_to_srt also keeps standalone "OK" (0.44s, gap 0.16s) separate from "đánh giá nữa"
        words_ok = [
            {"text": "Còn", "start": 0.00, "end": 0.20, "type": "word", "speaker_id": "s0"},
            {"text": "đâu", "start": 0.22, "end": 0.42, "type": "word", "speaker_id": "s0"},
            {"text": "mà", "start": 0.44, "end": 0.60, "type": "word", "speaker_id": "s0"},
            {"text": "đánh", "start": 0.62, "end": 0.84, "type": "word", "speaker_id": "s0"},
            {"text": "giá", "start": 0.86, "end": 1.08, "type": "word", "speaker_id": "s0"},
            {"text": "nữa", "start": 1.10, "end": 1.35, "type": "word", "speaker_id": "s0"},
            {"text": "OK", "start": 1.51, "end": 1.95, "type": "word", "speaker_id": "s0"},
        ]
        sw_ok = smart_words_to_srt(
            words_ok,
            ElevenLabsSttParams(language_code="vi", max_characters_per_line=16, max_segment_chars=32),
            post_process=PostProcessConfig(smart_vi_split=True, balanced_two_line_wrap=True),
            style=SubtitleStyleConfig(size=12.0, bold=True, safe_width_protect=True),
        )
        sw_ok_cues = parse_srt(sw_ok)
        self.assertEqual(len(sw_ok_cues), 2, sw_ok)
        self.assertEqual(sw_ok_cues[1].text, "OK")
        self.assertIn("đánh giá nữa", " ".join(sw_ok_cues[0].text.split()))

    def test_raw_elevenlabs_srt_punctuation_and_adversarial_edge_cases(self) -> None:
        # 1. Real raw ElevenLabs SRT patterns with trailing periods on 16-char lines,
        #    leading lone '.' line, and 2-word lowercase sentence tails ending with '.'
        raw_el_srt = (
            "1\n00:00:00,420 --> 00:00:01,980\nNó đẹp má ơi con.\n\n"
            "2\n00:00:09,520 --> 00:00:11,500\nmột lô ngọc cẩm\nthạch Taipei.\n\n"
            "3\n00:00:44,840 --> 00:00:46,000\nChiếc này nó cũng\ny chang\n\n"
            "4\n00:00:46,080 --> 00:00:47,120\nvậy.\nChiếc này cũng\n\n"
            "5\n00:00:47,200 --> 00:00:47,400\nvậy.\n\n"
            "6\n00:01:29,160 --> 00:01:29,520\nKỳ vậy?\n\n"
            "7\n00:01:37,940 --> 00:01:39,680\ngià là thích bông,\nbông nở nở\n\n"
            "8\n00:01:39,760 --> 00:01:40,760\nnở nở.\nNgười ta kêu bông\n\n"
            "9\n00:01:40,820 --> 00:01:41,160\nnở.\n\n"
            "10\n00:02:23,960 --> 00:02:24,720\n.\nCòn đâu mà đánh\n\n"
            "11\n00:02:24,780 --> 00:02:25,540\ngiá nữa.\n\n"
            "12\n00:02:25,700 --> 00:02:26,140\nOK.\n"
        )
        out_raw, _ = resplit_srt_cues(
            raw_el_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(strip_trailing_punctuation=True),
            lang="vi",
        )
        raw_cues = parse_srt(out_raw)
        raw_texts = [c.text for c in raw_cues]
        # Zero punctuation-only garbage cues like '.'
        self.assertFalse(any(not any(ch.isalnum() for ch in t) for t in raw_texts), raw_texts)
        # 16-char cues ending in '.' do not falsely overflow to 2 lines or split into 2 cues
        self.assertEqual(raw_texts[0], "Nó đẹp má ơi con")
        self.assertEqual(raw_texts[1], "một lô ngọc\ncẩm thạch Taipei")
        # Lowercase 1-word ('vậy.') & 2-word ('nở nở.') sentence tails merge cleanly backward (no orphan cues)
        self.assertIn("Chiếc này nó\ncũng y chang vậy", raw_texts)
        self.assertNotIn("vậy", raw_texts)
        self.assertNotIn("nở nở", raw_texts)
        self.assertIn("Người ta\nkêu bông nở", raw_texts)
        # Capitalized short punctuated question ('Kỳ vậy?' -> 'Kỳ vậy' with '?' stripped) and standalone 'OK' stay intact
        self.assertIn("Kỳ vậy", raw_texts)
        self.assertNotIn("?", "\n".join(raw_texts))
        self.assertEqual(raw_texts[-3:], ["Còn đâu mà", "đánh giá nữa", "OK"])

        # Same 16-char trailing-period check on word-level smart_words_to_srt
        taipei_words = [
            {"text": w, "start": round(i * 0.28, 2), "end": round(i * 0.28 + 0.24, 2), "type": "word", "speaker_id": "s0"}
            for i, w in enumerate(["một", "lô", "ngọc", "cẩm", "thạch", "Taipei."])
        ]
        sw_taipei = smart_words_to_srt(
            taipei_words,
            ElevenLabsSttParams(language_code="vi", max_characters_per_line=16, max_segment_chars=32),
            post_process=PostProcessConfig(strip_trailing_punctuation=True),
            style=SubtitleStyleConfig(size=12.0, bold=True, safe_width_protect=True),
        )
        self.assertEqual([c.text for c in parse_srt(sw_taipei)], ["một lô ngọc\ncẩm thạch Taipei"])

        # post_process_srt drops lone punctuation-only cue when stripping empties it
        pp_dot, _ = post_process_srt(
            "1\n00:00:00,000 --> 00:00:00,200\n.\n\n2\n00:00:00,300 --> 00:00:01,000\nĐẹp lắm.\n",
            PostProcessConfig(strip_trailing_punctuation=True),
        )
        self.assertEqual([c.text for c in parse_srt(pp_dot)], ["Đẹp lắm"])

        # 2. Boundary edge cases: split after OK/acronym/foreign noun/quotes, protect verbs/numbers/prepositions/vocative
        must_split_cases = [
            "1\n00:00:00,000 --> 00:00:02,000\nTaipei.\nNhìn đẹp lắm\n",
            "1\n00:00:00,000 --> 00:00:02,000\nOK\nChiếc này đẹp\n",
            "1\n00:00:00,000 --> 00:00:02,000\nTaipei\nNhưng mà đẹp\n",
            "1\n00:00:00,000 --> 00:00:02,000\nTISO\nChứ em thích\n",
            '1\n00:00:00,000 --> 00:00:02,000\nnè\n"Đây là ngọc"\n',
        ]
        for sample in must_split_cases:
            out_s, _ = resplit_srt_cues(
                sample,
                max_chars_per_line=24,
                max_segment_chars=48,
                max_segment_duration_s=3.5,
                post_process=PostProcessConfig(),
                lang="vi",
            )
            self.assertEqual(len(parse_srt(out_s)), 2, f"Missed sentence split: {sample!r} -> {out_s!r}")

        must_not_split_cases = [
            "1\n00:00:00,000 --> 00:00:02,000\nem đi\nHà Nội chơi\n",
            "1\n00:00:00,000 --> 00:00:02,000\nđeo cái\nSunny Gems đẹp\n",
            "1\n00:00:00,000 --> 00:00:02,000\ngiá 15\nTriệu đồng\n",
            "1\n00:00:00,000 --> 00:00:02,000\nngọc ở\nMỹ về\n",
            "1\n00:00:00,000 --> 00:00:02,000\nđi với\nLan nha\n",
            "1\n00:00:00,000 --> 00:00:02,000\nhỏi chị\nLan ơi\n",
            "1\n00:00:00,000 --> 00:00:02,000\ngọi là\nJadeite type A\n",
            "1\n00:00:00,000 --> 00:00:02,000\nnhắn cho\nAnh Tuấn nha\n",
        ]
        for sample in must_not_split_cases:
            out_s, _ = resplit_srt_cues(
                sample,
                max_chars_per_line=24,
                max_segment_chars=48,
                max_segment_duration_s=3.5,
                post_process=PostProcessConfig(),
                lang="vi",
            )
            self.assertEqual(len(parse_srt(out_s)), 1, f"Falsely split non-boundary cue: {sample!r} -> {out_s!r}")

        # 3. Quoted standalone "OK" (>= 0.38s) stays standalone and never merges onto previous cue (quotes stripped when ON, kept when OFF)
        quoted_ok_srt = (
            "1\n00:00:00,000 --> 00:00:00,800\ngiá nữa\n\n"
            '2\n00:00:00,880 --> 00:00:01,320\n"OK"\n'
        )
        out_qok, _ = resplit_srt_cues(
            quoted_ok_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(),
            lang="vi",
        )
        self.assertEqual([c.text for c in parse_srt(out_qok)], ["giá nữa", "OK"])
        out_qok_keep, _ = resplit_srt_cues(
            quoted_ok_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(strip_trailing_punctuation=False, clean_inner_punctuation=False),
            lang="vi",
        )
        self.assertEqual([c.text for c in parse_srt(out_qok_keep)], ["giá nữa", '"OK"'])

        # 4. Comma-separated clause is NOT treated as an atomic compound (wrap breaks at comma; no cross-cue pull)
        self.assertEqual(wrap_caption_balanced("ăn cá, tính tiền nhanh", 16, lang="vi"), "ăn cá,\ntính tiền nhanh")
        comma_clause_srt = (
            "1\n00:00:00,000 --> 00:00:01,000\nmua về ăn cá,\n\n"
            "2\n00:00:01,050 --> 00:00:02,000\ntính ra cũng rẻ\n"
        )
        out_cc, st_cc = resplit_srt_cues(
            comma_clause_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(strip_trailing_punctuation=False),
            lang="vi",
        )
        self.assertEqual(st_cc["repaired_compounds"], 0, out_cc)

        # 5. Chained back-to-back torn compounds at tight width (limit=10..12) stay monotonic, >=220ms, and <=limit,
        #    and cross-cue repair never strands a pure vocative 'ơi' at the start of cue 2
        chained_srt = (
            "1\n00:00:00,000 --> 00:00:01,000\nNhìn rất cảm\n\n"
            "2\n00:00:01,050 --> 00:00:02,000\ngiác quá cá\n\n"
            "3\n00:00:02,050 --> 00:00:03,000\ntính để đánh\n\n"
            "4\n00:00:03,050 --> 00:00:04,000\ngiá bản hẹ\n"
        )
        for lim in (10, 12):
            out_ch, st_ch = resplit_srt_cues(
                chained_srt,
                max_chars_per_line=lim,
                max_segment_chars=lim * 2,
                max_segment_duration_s=3.5,
                post_process=PostProcessConfig(),
                lang="vi",
            )
            ch_cues = parse_srt(out_ch)
            self.assertEqual(st_ch["repaired_compounds"], 3, out_ch)
            for idx, c in enumerate(ch_cues):
                self.assertGreaterEqual(c.duration_us, 220_000, c)
                for ln in c.text.splitlines():
                    self.assertLessEqual(len(ln), lim, ln)
                if idx + 1 < len(ch_cues):
                    self.assertLessEqual(c.end_us, ch_cues[idx + 1].start_us)

        voc_srt = (
            "1\n00:00:00,000 --> 00:00:00,450\nMấy\n\n"
            "2\n00:00:00,500 --> 00:00:01,700\nchị ơi đẹp lắm\n"
        )
        out_voc, _ = resplit_srt_cues(
            voc_srt,
            max_chars_per_line=16,
            max_segment_chars=32,
            max_segment_duration_s=3.5,
            post_process=PostProcessConfig(),
            lang="vi",
        )
        for c in parse_srt(out_voc):
            self.assertFalse(c.text.lower().startswith("ơi "), out_voc)

    def test_deduplicated_font_catalog_and_local_windows_font_insertion(self) -> None:
        from core.jewelry.elevenlabs_stt import mate_library
        from core.jewelry.presentation import (
            build_deduplicated_font_catalog,
            list_local_windows_fonts,
        )
        from core.jewelry.presentation_models import TextAppearance

        lib = mate_library()
        # 1. Deduplicated CapCut catalog has ZERO duplicate names and ZERO "[none]" garbage
        cc_rows, cc_total = build_deduplicated_font_catalog(
            lib,
            limit=200,
            include_windows=False,
        )
        self.assertGreaterEqual(cc_total, 3000)
        self.assertEqual(len(cc_rows), 200)
        cc_names = [r["name"].strip().casefold() for r in cc_rows]
        self.assertEqual(len(cc_names), len(set(cc_names)), "CapCut font catalog still contains duplicate names")
        self.assertNotIn("[none]", cc_names)
        self.assertNotIn("none", cc_names)

        # 2. Querying "montserrat" returns each variant name at most ONCE (no 18x Montserrat)
        mont_rows, _ = build_deduplicated_font_catalog(
            lib,
            query="montserrat",
            limit=None,
            include_windows=False,
        )
        mont_names = [r["name"].strip().casefold() for r in mont_rows]
        self.assertEqual(mont_names.count("montserrat"), 1, mont_names)
        self.assertEqual(mont_names.count("montserrat-eb"), 1, mont_names)

        # 3. Cached CapCut font ID automatically wins over uncached duplicates of same name
        with tempfile.TemporaryDirectory(prefix="elstt_font_cache_") as tmp_str:
            tmp_path = Path(tmp_str)
            # Pick a real Montserrat-EB ID from FontType and place a tiny dummy .ttf in its cache folder
            target_id = "7540633001823128849"
            target_opt = next(
                (it for it in lib.FontType if str(it.value.resource_id) == target_id),
                None,
            )
            self.assertIsNotNone(target_opt)
            pkg = tmp_path / target_id / str(target_opt.value.md5)
            pkg.mkdir(parents=True, exist_ok=True)
            (pkg / "font.ttf").write_bytes(b"\x00\x01\x00\x00dummy")
            cached_rows, _ = build_deduplicated_font_catalog(
                lib,
                query="montserrat-eb",
                cache_dir=tmp_path,
                include_windows=False,
            )
            hit_eb = next(r for r in cached_rows if r["name"].casefold() == "montserrat-eb")
            self.assertEqual(hit_eb["resource_id"], target_id)
            self.assertTrue(hit_eb["cached"])

            # 4. Local Windows User Fonts scan, Pydantic validation, and native CapCut draft_content.json write
            win_dir = tmp_path / "WinFonts"
            win_dir.mkdir(parents=True, exist_ok=True)
            fake_ttf = win_dir / "MyCustomVN-Bold.ttf"
            fake_ttf.write_bytes(b"\x00\x01\x00\x00not_a_real_ttf_falls_back_to_stem")
            win_map = list_local_windows_fonts(fonts_dir=win_dir)
            self.assertEqual(len(win_map), 1)
            wf = next(iter(win_map.values()))
            self.assertEqual(wf.name, "MyCustomVN-Bold")
            self.assertTrue(wf.resource_id.startswith("winfont_"))
            # TextAppearance Pydantic model accepts winfont_ IDs cleanly
            ta = TextAppearance(font_resource_id=wf.resource_id)
            self.assertEqual(ta.font_resource_id, wf.resource_id)

            draft_dir = _build_synthetic_capcut_draft(
                tmp_path / "d_winfont", draft_name="WinFontTest", include_video_speech=False
            )
            srt = "1\n00:00:00,000 --> 00:00:01,500\nNgọc Cẩm Thạch\n"
            with mock.patch("core.jewelry.presentation.default_windows_user_fonts_dir", return_value=win_dir):
                ins = insert_srt_into_draft(
                    draft_dir,
                    srt,
                    SubtitleStyleConfig(size=12.0, font_resource_id=wf.resource_id),
                    always_new_track=True,
                )
            _, content = DraftStore().load(draft_dir)
            trk = next(t for t in content["tracks"] if t.get("id") == ins["inserted_track_id"])
            mat_id = trk["segments"][0]["material_id"]
            mat = next(m for m in content["materials"]["texts"] if m.get("id") == mat_id)
            self.assertEqual(mat["type"], "subtitle")
            self.assertEqual(mat["font_path"], wf.posix_path)
            self.assertEqual(mat["font_name"], wf.name)
            self.assertEqual(mat["font_title"], wf.name)
            self.assertEqual(mat["font_resource_id"], "")
            self.assertEqual(mat["base_content"], mat["content"])
            body = json.loads(mat["content"])
            self.assertEqual(body["styles"][0]["font"]["path"], wf.posix_path)

    def test_auto_safe_zone_1_vs_2_lines_and_no_manual_conflict(self) -> None:
        from pydantic import ValidationError

        # 1. Defaults: max_lines=2, manual chars/line, chars/segment, and max duration default to None (AUTO)
        p_auto = ElevenLabsSttParams()
        self.assertEqual(p_auto.max_lines, 2)
        self.assertIsNone(p_auto.max_characters_per_line)
        self.assertIsNone(p_auto.max_segment_chars)
        self.assertIsNone(p_auto.max_segment_duration_s)
        self.assertEqual(ElevenLabsSttParams(max_lines="1").max_lines, 1)
        self.assertEqual(ElevenLabsSttParams(max_lines="2").max_lines, 2)
        for bad_ml in (0, 3, -1, True):
            with self.assertRaises((ValidationError, TypeError, ValueError)):
                ElevenLabsSttParams(max_lines=bad_ml)

        # 2. Single-source budget auto-derives safe chars/line, conflict-free segment chars, and TikTok pacing
        st8 = SubtitleStyleConfig(size=8.0, bold=True, y_percent=-20.0, safe_width_protect=True)
        st12 = SubtitleStyleConfig(size=12.0, bold=True, y_percent=-20.0, safe_width_protect=True)
        b8_2 = resolve_subtitle_split_budget(ElevenLabsSttParams(max_lines=2), st8)
        b8_1 = resolve_subtitle_split_budget(ElevenLabsSttParams(max_lines=1), st8)
        b12_1 = resolve_subtitle_split_budget(ElevenLabsSttParams(max_lines=1), st12)
        b12_2 = resolve_subtitle_split_budget(ElevenLabsSttParams(max_lines=2), st12)

        self.assertEqual(b8_2["max_line_chars"], 31)
        self.assertEqual(b8_2["max_segment_chars"], 62)
        self.assertEqual(b8_2["max_segment_duration_s"], 3.5)

        self.assertEqual(b8_1["max_line_chars"], 31)
        self.assertEqual(b8_1["max_segment_chars"], 31)
        self.assertEqual(b8_1["max_segment_duration_s"], 2.6)

        self.assertEqual(b12_1["max_line_chars"], 20)
        self.assertEqual(b12_1["max_segment_chars"], 20)
        self.assertEqual(b12_1["max_segment_duration_s"], 2.0)

        self.assertEqual(b12_2["max_line_chars"], 20)
        self.assertEqual(b12_2["max_segment_chars"], 40)
        self.assertEqual(b12_2["max_segment_duration_s"], 2.9)
        self.assertEqual(compute_tiktok_max_segment_duration_s(max_lines=1, max_line_chars=24), 2.0)

        # Legacy conflicting max_segment_chars=200 NEVER overrides max_lines=1!
        b_legacy_conflict = resolve_subtitle_split_budget(
            ElevenLabsSttParams(max_lines=1, max_segment_chars=200), st8
        )
        self.assertEqual(b_legacy_conflict["max_segment_chars"], 31)

        # Position-aware X shift tightens auto budget cleanly without manual chars/line
        st_x15 = SubtitleStyleConfig(size=8.0, bold=True, x_percent=15.0, y_percent=0.0, safe_width_protect=True)
        b_x15 = resolve_subtitle_split_budget(ElevenLabsSttParams(max_lines=1), st_x15)
        self.assertLessEqual(b_x15["max_line_chars"], 19)
        self.assertEqual(b_x15["max_segment_chars"], b_x15["max_line_chars"])

        # 3. Multipart fields omit conflicting manual chars & keep cache key stable across 1-line <-> 2-line switches!
        f1, c1 = build_elevenlabs_multipart_fields(ElevenLabsSttParams(max_lines=1))
        _f2, c2 = build_elevenlabs_multipart_fields(ElevenLabsSttParams(max_lines=2))
        af1 = json.loads(dict(f1)["additional_formats"])[0]
        self.assertNotIn("max_characters_per_line", af1)
        self.assertNotIn("max_segment_chars", af1)
        self.assertEqual(af1["max_segment_duration_s"], 3.5)
        self.assertEqual(
            compute_stt_cache_key("same_audio_sha", c1),
            compute_stt_cache_key("same_audio_sha", c2),
        )

        # 4. Strict 1-line mode on long Vietnamese speech & ALL CAPS wide glyphs produces ONLY 1-line safe cues!
        long_vi_words = [
            "Hôm", "nay", "em", "lên", "cho", "mấy", "chị", "một", "mẫu", "nhẫn", "vàng", "18K",
            "chế", "tác", "tinh", "tế", "độ", "cứng", "Mohs", "9", "sáng", "rực", "rỡ", "đeo",
            "lên", "tay", "cực", "kỳ", "sang", "trọng", "luôn", "mấy", "chị", "ơi", "nhanh", "tay",
            "đặt", "hàng", "ngay", "hôm", "nay", "kẻo", "hết", "số", "lượng", "giới", "hạn", "nha",
        ]
        words_stream = [
            {"text": w, "start": round(i * 0.24, 2), "end": round(i * 0.24 + 0.21, 2), "type": "word", "speaker_id": "s0"}
            for i, w in enumerate(long_vi_words)
        ]
        srt_1line = smart_words_to_srt(
            words_stream,
            ElevenLabsSttParams(language_code="vi", max_lines=1),
            post_process=PostProcessConfig(smart_vi_split=True, balanced_two_line_wrap=True),
            style=st12,
        )
        cues_1line = parse_srt(srt_1line)
        self.assertGreaterEqual(len(cues_1line), 8)
        for idx, c in enumerate(cues_1line):
            lines = c.text.splitlines()
            self.assertEqual(len(lines), 1, f"1-line mode produced multi-line cue: {c.text!r}")
            self.assertLessEqual(len(lines[0]), 20, lines[0])
            self.assertLessEqual(estimate_line_visual_chars(lines[0]), 20.8, lines[0])
            if idx + 1 < len(cues_1line):
                self.assertLessEqual(c.end_us, cues_1line[idx + 1].start_us)
        rep_1line = analyze_srt_tiktok_safety(srt_1line, st12, max_lines=1)
        self.assertTrue(rep_1line["all_safe"], rep_1line)
        self.assertEqual(rep_1line["multiline_issue_cues"], 0)

        # ALL CAPS 1-line stress test (even on strict Vietnamese compounds!)
        caps_words = [
            {"text": w, "start": round(i * 0.25, 2), "end": round(i * 0.25 + 0.22, 2), "type": "word", "speaker_id": "s0"}
            for i, w in enumerate(["MÀU", "ĐỎ", "ĐẬM", "CẨM", "THẠCH", "ĐẸP", "MÊ", "MẨN", "ÔM", "ĐÃ", "QUÁ"])
        ]
        caps_1line = smart_words_to_srt(
            caps_words,
            ElevenLabsSttParams(language_code="vi", max_lines=1),
            post_process=PostProcessConfig(smart_vi_split=True),
            style=SubtitleStyleConfig(size=12.0, bold=True, y_percent=0.0, safe_width_protect=True),
        )
        for c in parse_srt(caps_1line):
            self.assertEqual(len(c.text.splitlines()), 1, f"ALL CAPS 1-line exceeded 1 line: {c.text!r}")
        self.assertTrue(
            analyze_srt_tiktok_safety(
                caps_1line,
                SubtitleStyleConfig(size=12.0, bold=True, y_percent=0.0, safe_width_protect=True),
                max_lines=1,
            )["all_safe"]
        )

        # 5. Safety analyzer flags 2-line cue under max_lines=1, and auto_fit splits it into strictly 1-line safe cues
        two_line_srt = (
            "1\n00:00:00,000 --> 00:00:03,200\n"
            "Nhẫn vàng 18K Sunny Gems\nđộ cứng Mohs 9 đẹp lắm\n"
        )
        before_1 = analyze_srt_tiktok_safety(two_line_srt, st8, max_lines=1)
        self.assertEqual(before_1["multiline_issue_cues"], 1)
        self.assertFalse(before_1["all_safe"])
        fit_1 = auto_fit_srt_for_tiktok(
            two_line_srt,
            st8,
            params=ElevenLabsSttParams(language_code="vi", max_lines=1),
        )
        self.assertEqual(fit_1["max_lines"], 1)
        self.assertTrue(fit_1["tiktok_safety"]["all_safe"], fit_1)
        self.assertEqual(fit_1["tiktok_safety"]["multiline_issue_cues"], 0)
        for c in parse_srt(fit_1["srt_text"]):
            self.assertEqual(len(c.text.splitlines()), 1, c.text)

    def test_keyterms_reconciliation_fuzzy_and_capitalization(self) -> None:
        keyterms = [
            "Sunny Gems",
            "Thạch Anh Tóc Vàng",
            "Nhẫn Bạc S925",
            "Ngọc Cẩm Thạch",
            "Vòng Tay Pandora",
            "Pandora",
            "Vòng Tay Phong Thủy",
            "Cẩm Thạch Sơn Thủy",
            "Moissanite",
            "Jadeite",
            "Taipei",
            "Cartier",
            "Sapphire",
            "Swarovski",
            "Mohs",
            "TISO",
            "18K",
        ]

        # 1. Exact lowercase / wrong casing product & brand capitalization (preserving punctuation)
        txt_case, hits_case = apply_keyterms_correction(
            'Hôm nay có nhẫn bạc s925, vòng thạch anh tóc vàng của sunny gems (tiso), độ cứng mohs 9, vàng 18k!',
            keyterms,
        )
        self.assertEqual(
            txt_case,
            'Hôm nay có Nhẫn Bạc S925, vòng Thạch Anh Tóc Vàng của Sunny Gems (TISO), độ cứng Mohs 9, vàng 18K!',
        )
        self.assertGreaterEqual(hits_case, 6)

        # Idempotent: running again changes 0 items
        txt_idem, hits_idem = apply_keyterms_correction(txt_case, keyterms)
        self.assertEqual(txt_idem, txt_case)
        self.assertEqual(hits_idem, 0)

        # 2. Vietnamese diacritic / tone errors & unaccented product names
        txt_diac, _ = apply_keyterms_correction(
            "Vòng thạch anh tốc vàng và ngọc cầm thạch, thach anh toc vang, cẩm thạch sân thủy.",
            keyterms,
        )
        self.assertIn("Thạch Anh Tóc Vàng", txt_diac)
        self.assertIn("Ngọc Cẩm Thạch", txt_diac)
        self.assertIn("Cẩm Thạch Sơn Thủy", txt_diac)
        self.assertEqual(txt_diac.count("Thạch Anh Tóc Vàng"), 2)

        # 3. Similar spelling / 1-2 char STT misrecognitions & tokenization split/merge
        txt_fuzzy, _ = apply_keyterms_correction(
            "Đá moisanit và jadaite ở taibei, vòng tay pandola chính hãng cartie, saphire tại swaroski.",
            keyterms,
        )
        for expected in ("Moissanite", "Jadeite", "Taipei", "Vòng Tay Pandora", "Cartier", "Sapphire", "Swarovski"):
            self.assertIn(expected, txt_fuzzy, txt_fuzzy)

        txt_phon, _ = apply_keyterms_correction(
            "Độ cứng mosh 9, hàng tixo, sani gems, sanny gem, sunnygems, nhẫn bạc s 925 và thạch anh bóc vàng.",
            keyterms,
        )
        self.assertIn("Mohs 9", txt_phon)
        self.assertIn("TISO", txt_phon)
        self.assertEqual(txt_phon.count("Sunny Gems"), 3, txt_phon)
        self.assertIn("Nhẫn Bạc S925", txt_phon)
        self.assertIn("Thạch Anh Tóc Vàng", txt_phon)

        # Multi-token Vietnamese phonetic transcriptions of foreign brand/gemstone terms
        txt_split, _ = apply_keyterms_correction(
            "Hàng ti xô nhập từ tai pây, pan đô la, môi sa nai và sư ni gem.",
            keyterms,
        )
        for expected in ("TISO", "Taipei", "Pandora", "Moissanite", "Sunny Gems"):
            self.assertIn(expected, txt_split, txt_split)

        # 4. Multi-word keyterm crossing a newline inside a 2-line cue & preserving [speaker_0] tag
        txt_nl, hits_nl = apply_keyterms_correction(
            "[speaker_0] Mẫu nhẫn đẹp của sunny\ngem nha",
            keyterms,
        )
        self.assertEqual(txt_nl, "[speaker_0] Mẫu nhẫn đẹp của Sunny\nGems nha")
        self.assertEqual(hits_nl, 1)

        # 5. STRICT FALSE-POSITIVE GUARDS (must NEVER corrupt unrelated words, digits, colors, or common VI words!)
        # Digit integrity: 14k != 18K, s999 != S925
        guard_digits, g_hits1 = apply_keyterms_correction("Nhẫn vàng 14k và nhẫn bạc s999 đẹp quá", keyterms)
        self.assertEqual(guard_digits, "Nhẫn vàng 14k và nhẫn bạc s999 đẹp quá")
        self.assertEqual(g_hits1, 0)

        # Different product color / category must not be overwritten
        guard_prod, g_hits2 = apply_keyterms_correction(
            "Thạch anh tóc đỏ và vòng cổ phong thủy nhìn cảm thấy rất đẹp",
            keyterms,
        )
        self.assertEqual(guard_prod, "Thạch anh tóc đỏ và vòng cổ phong thủy nhìn cảm thấy rất đẹp")
        self.assertEqual(g_hits2, 0)

        # Short Vietnamese keyterms ("Bạc", "Ngọc", "Vàng"): exact lowercase capitalizes, near-neighbors untouched!
        short_kts = ["Bạc", "Ngọc", "Vàng", "Vàng Anh", "Mohs", "TISO"]
        guard_vi, _ = apply_keyterms_correction(
            "Bạn ơi bác bán bản hẹ ngọt lắm vâng ạ, một mới món mốt tôi tới tỉ số từ số, thích vàng, anh mua ngay",
            short_kts,
        )
        # Only exact "vàng" (before comma) gets capitalized to "Vàng"; "Vàng Anh" does NOT cross the comma!
        self.assertEqual(
            guard_vi,
            "Bạn ơi bác bán bản hẹ ngọt lắm vâng ạ, một mới món mốt tôi tới tỉ số từ số, thích Vàng, anh mua ngay",
        )
        exact_short, _ = apply_keyterms_correction("mua bạc ngọc vàng", ["Bạc", "Ngọc", "Vàng"])
        self.assertEqual(exact_short, "mua Bạc Ngọc Vàng")

        # Longer 6-letter single-syllable Vietnamese keyterms ("Phượng", "Trường", "Thương"):
        # exact lowercase capitalizes, but near-neighbor VI syllables ("phương", "tường", "thường") stay untouched!
        vi6_out, _ = apply_keyterms_correction(
            "phương hướng bình thường gần bức tường, còn chị phượng và anh trường",
            ["Phượng", "Trường", "Thương"],
        )
        self.assertEqual(
            vi6_out,
            "phương hướng bình thường gần bức tường, còn chị Phượng và anh Trường",
        )

        # 6. End-to-end word-level smart_words_to_srt & post_process_srt integration (including 2-token -> 1-token merge)
        raw_words = [
            {"text": "Đeo", "start": 0.00, "end": 0.20, "type": "word", "speaker_id": "s0"},
            {"text": "nhẫn", "start": 0.22, "end": 0.42, "type": "word", "speaker_id": "s0"},
            {"text": "bạc", "start": 0.44, "end": 0.64, "type": "word", "speaker_id": "s0"},
            {"text": "s925", "start": 0.66, "end": 0.90, "type": "word", "speaker_id": "s0"},
            {"text": "hàng", "start": 0.92, "end": 1.12, "type": "word", "speaker_id": "s0"},
            {"text": "ti", "start": 1.14, "end": 1.30, "type": "word", "speaker_id": "s0"},
            {"text": "xô", "start": 1.32, "end": 1.50, "type": "word", "speaker_id": "s0"},
            {"text": "đá", "start": 1.52, "end": 1.70, "type": "word", "speaker_id": "s0"},
            {"text": "moisanit.", "start": 1.72, "end": 2.05, "type": "word", "speaker_id": "s0"},
        ]
        kt_stats: dict[str, int] = {}
        srt_kt = smart_words_to_srt(
            raw_words,
            ElevenLabsSttParams(
                language_code="vi",
                max_lines=1,
                keyterms=["Nhẫn Bạc S925", "TISO", "Moissanite"],
            ),
            post_process=PostProcessConfig(strip_trailing_punctuation=True),
            style=SubtitleStyleConfig(size=8.0, bold=True, y_percent=-15.0, safe_width_protect=True),
            stats_out=kt_stats,
        )
        self.assertEqual(kt_stats.get("keyterms_applied"), 3)
        self.assertIn("Nhẫn Bạc S925", srt_kt)
        self.assertIn("TISO", srt_kt)
        self.assertIn("Moissanite", srt_kt)
        for c in parse_srt(srt_kt):
            self.assertEqual(len(c.text.splitlines()), 1, c.text)
            self.assertGreater(c.end_us, c.start_us)

    def test_adversarial_keyterms_phonetics_numeric_guards_and_strict_1line(self) -> None:
        # 1. Alphanumeric & numeric spec integrity: plain numbers NEVER become codes, split codes NEVER leave orphan suffixes
        spec_kts = ["Dây Chuyền Vàng 18K", "Vòng Tay 18K", "Nhẫn Bạc S925", "S925", "AU750", "18K"]
        for untouched in (
            "Dây chuyền vàng 18 triệu rất đẹp",
            "Giá 925 nghìn nha mấy chị",
            "Mã số 925 còn hàng",
            "Vòng tay 18 ly đẹp lắm",
        ):
            out_u, h_u = apply_keyterms_correction(untouched, spec_kts)
            self.assertEqual(out_u, untouched, f"Corrupted numeric value: {untouched!r} -> {out_u!r}")
            self.assertEqual(h_u, 0)

        out_join, _ = apply_keyterms_correction(
            "Dây chuyền vàng 18 k, nhẫn bạc s 925, vàng au 750 và vàng 18 k",
            spec_kts,
        )
        self.assertEqual(out_join, "Dây Chuyền Vàng 18K, Nhẫn Bạc S925, vàng AU750 và vàng 18K")

        # 2. 4-syllable foreign phonetic joins, Sapphire (-pph-/-ire), Sunny Gems (-s), VI onset confusions & non-confusable guards
        gem_kts = [
            "Aquamarine", "Sapphire", "Sunny Gems", "Vòng Tay Trầm Hương",
            "Dây Chuyền Vàng 18K", "Vòng Tay Đá Vàng", "Nhẫn Vàng Đông 18K",
            "Vòng Tay Bạc Thật", "Nhẫn Màu Tràng",
        ]
        out_gem, _ = apply_keyterms_correction(
            "Đá a qua ma rin, đá sa phia và saphia, bên sa ni gem và săn ni gem, vòng tay chầm hương, giây chuyền vàng 18k",
            gem_kts,
        )
        self.assertEqual(
            out_gem,
            "Đá Aquamarine, đá Sapphire và Sapphire, bên Sunny Gems và Sunny Gems, Vòng Tay Trầm Hương, Dây Chuyền Vàng 18K",
        )
        for fp_text in (
            "vòng tay đá băng rất sáng",
            "nhẫn vàng hồng 18k",
            "vòng tay bạc thái",
            "em đeo nhẫn màu trắng",
        ):
            fp_out, fp_hits = apply_keyterms_correction(fp_text, gem_kts)
            self.assertEqual(fp_out, fp_text, f"False positive on {fp_text!r} -> {fp_out!r}")
            self.assertEqual(fp_hits, 0)

        # 3. Keyterm capitalization NEVER causes premature utterance or resplit cuts, and multi-word keyterms stay intact
        w_v18 = [
            {"text": "Chị", "start": 0.0, "end": 0.2, "type": "word", "speaker_id": "s0"},
            {"text": "mua", "start": 0.22, "end": 0.42, "type": "word", "speaker_id": "s0"},
            {"text": "vàng", "start": 0.56, "end": 0.78, "type": "word", "speaker_id": "s0"},
            {"text": "18k", "start": 0.80, "end": 1.02, "type": "word", "speaker_id": "s0"},
            {"text": "đẹp", "start": 1.04, "end": 1.24, "type": "word", "speaker_id": "s0"},
            {"text": "lắm", "start": 1.26, "end": 1.50, "type": "word", "speaker_id": "s0"},
        ]
        srt_v18 = smart_words_to_srt(
            w_v18,
            ElevenLabsSttParams(language_code="vi", max_lines=2, keyterms=["Vàng 18K"]),
            style=SubtitleStyleConfig(size=8.0, bold=True, y_percent=-20.0),
        )
        self.assertEqual([c.text for c in parse_srt(srt_v18)], ["Chị mua Vàng 18K đẹp lắm"])

        res_nl, _ = resplit_srt_cues(
            "1\n00:00:00,000 --> 00:00:02,000\nChị mua\nvàng 18k đẹp lắm\n",
            max_chars_per_line=31,
            post_process=PostProcessConfig(),
            max_lines=2,
            keyterms=["Vàng 18K"],
        )
        self.assertEqual([c.text for c in parse_srt(res_nl)], ["Chị mua Vàng 18K đẹp lắm"])

        # Multi-word keyterms stay intact in 1-line and 2-line DP splitting (not torn like "...Sunny" / "Gems...")
        w_brand = [
            {"text": w, "start": i * 0.22, "end": i * 0.22 + 0.19, "type": "word", "speaker_id": "s0"}
            for i, w in enumerate([
                "Hôm", "nay", "em", "lên", "mẫu", "nhẫn", "bạc", "s925",
                "đính", "đá", "thạch", "anh", "tóc", "vàng", "của", "sunny", "gems", "rất", "đẹp",
            ])
        ]
        for ml in (1, 2):
            srt_b = smart_words_to_srt(
                w_brand,
                ElevenLabsSttParams(
                    language_code="vi",
                    max_lines=ml,
                    keyterms=["Nhẫn Bạc S925", "Thạch Anh Tóc Vàng", "Sunny Gems"],
                ),
                style=SubtitleStyleConfig(size=12.0, bold=True, y_percent=-15.0, safe_width_protect=True),
            )
            cues_b = parse_srt(srt_b)
            self.assertTrue(any("Sunny Gems" in c.text for c in cues_b), cues_b)
            self.assertTrue(any("Nhẫn Bạc S925" in c.text for c in cues_b), cues_b)
            self.assertTrue(any("Thạch Anh Tóc Vàng" in c.text for c in cues_b), cues_b)

        # 4. Short 0.03s / 0.05s 1-token -> multi-word keyterm expansion keeps strictly monotonic non-overlapping timestamps
        toks_short = [
            {"text": "nhẫn", "start": 1.00, "end": 1.02, "type": "word", "speaker": "s0"},
            {"text": "bạcs925", "start": 1.02, "end": 1.05, "type": "word", "speaker": "s0"},
            {"text": "đẹp", "start": 1.06, "end": 1.30, "type": "word", "speaker": "s0"},
        ]
        out_short, ch_short = _apply_keyterms_to_word_tokens(toks_short, ["Nhẫn Bạc S925"])
        self.assertEqual(ch_short, 1)
        self.assertEqual([t["text"] for t in out_short], ["Nhẫn", "Bạc", "S925", "đẹp"])
        for j, tok in enumerate(out_short):
            self.assertGreater(tok["end"], tok["start"], tok)
            if j > 0:
                self.assertGreaterEqual(tok["start"], out_short[j - 1]["end"] - 1e-9, out_short)

        # 5. Explicit Sunny Glossary wrong => right takes priority over fuzzy keyterms in smart_words_to_srt
        w_gloss = [
            {"text": w, "start": i * 0.22, "end": i * 0.22 + 0.18, "type": "word"}
            for i, w in enumerate(["Đeo", "vòng", "pan", "đô", "la"])
        ]
        srt_gloss = smart_words_to_srt(
            w_gloss,
            ElevenLabsSttParams(language_code="vi", max_lines=1, keyterms=["Pandora"]),
            post_process=PostProcessConfig(apply_sunny_glossary=True),
            glossary_text="pan đô la => Pandola Studio",
            style=SubtitleStyleConfig(size=8.0, bold=True, y_percent=-15.0),
        )
        self.assertIn("Pandola Studio", srt_gloss)
        self.assertNotIn("Pandora", srt_gloss)

        # 6. Strict 1-line enforcement in words_to_srt & smart_words_to_srt with speaker prefix & ALL CAPS
        w_spk = [
            {"text": w, "start": i * 0.25, "end": i * 0.25 + 0.20, "type": "word", "speaker_id": "speaker_0"}
            for i, w in enumerate(["NHẪN", "VÀNG", "18K", "sunny", "gems", "RẤT", "ĐẸP", "NHA"])
        ]
        st12 = SubtitleStyleConfig(size=12.0, bold=True, y_percent=-15.0)
        srt_w1 = words_to_srt(
            w_spk,
            ElevenLabsSttParams(max_lines=1, include_speakers=True, keyterms=["Sunny Gems"]),
            style=st12,
        )
        # "[speaker_0] Sunny Gems" is 22 chars (>20 safe limit at size=12), so strict 1-line splits safely while fixing casing
        self.assertIn("Sunny", srt_w1)
        self.assertIn("Gems", srt_w1)
        for c in parse_srt(srt_w1):
            self.assertEqual(len(c.text.splitlines()), 1, c.text)
        self.assertTrue(analyze_srt_tiktok_safety(srt_w1, st12, max_lines=1)["all_safe"])

        srt_w1_8 = words_to_srt(
            w_spk,
            ElevenLabsSttParams(max_lines=1, include_speakers=True, keyterms=["Sunny Gems"]),
            style=SubtitleStyleConfig(size=8.0, bold=True, y_percent=-15.0),
        )
        self.assertIn("Sunny Gems", srt_w1_8)
        for c in parse_srt(srt_w1_8):
            self.assertEqual(len(c.text.splitlines()), 1, c.text)

        srt_long1 = smart_words_to_srt(
            [{"text": "ThạchAnhTócVàng", "start": 0.0, "end": 0.8, "type": "word", "speaker_id": "speaker_0"}],
            ElevenLabsSttParams(max_lines=1, include_speakers=True),
            style=st12,
        )
        self.assertEqual([c.text for c in parse_srt(srt_long1)], ["[speaker_0] ThạchAnhTócVàng"])

        # 7. Position-aware analyze_srt_tiktok_safety + slow-cue TikTok duration resplit + legacy profiles.json migration
        st_x15 = SubtitleStyleConfig(size=8.0, bold=True, x_percent=15.0, y_percent=-10.0, safe_width_protect=True)
        rep_x15 = analyze_srt_tiktok_safety("1\n00:00:00,000 --> 00:00:02,000\nNhẫn vàng 18K đẹp\n", st_x15, max_lines=1)
        self.assertEqual(rep_x15["safe_max_chars_per_line"], 18)
        self.assertEqual(rep_x15["cues"][0]["effective_char_limit"], 18)
        self.assertTrue(rep_x15["all_safe"])

        slow_res, _ = resplit_srt_cues(
            "1\n00:00:00,000 --> 00:00:07,200\nHôm nay em lên cho mấy chị mẫu nhẫn đẹp\n",
            max_chars_per_line=31,
            post_process=PostProcessConfig(),
            max_lines=2,
        )
        slow_cues = parse_srt(slow_res)
        self.assertGreaterEqual(len(slow_cues), 2)
        for c in slow_cues:
            self.assertLessEqual((c.end_us - c.start_us) / 1_000_000.0, 4.0)

        with tempfile.TemporaryDirectory(prefix="elstt_legacy_prof_") as td:
            pfile = Path(td) / "profiles.json"
            pfile.write_text(
                json.dumps(
                    {
                        "active_profile_id": "tiktok_vi_short",
                        "profiles": [
                            {
                                "profile_id": "tiktok_vi_short",
                                "name": "Legacy TikTok",
                                "stt": {
                                    "model_id": "scribe_v3",
                                    "language_code": "vi",
                                    "max_characters_per_line": 32,
                                    "max_segment_chars": 64,
                                    "max_segment_duration_s": 4.5,
                                },
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            migrated = ElevenLabsProfileStore(Path(td)).list_profiles()["profiles"][0]["stt"]
            self.assertEqual(migrated["max_lines"], 2)
            self.assertIsNone(migrated["max_characters_per_line"])
            self.assertIsNone(migrated["max_segment_chars"])
            self.assertIsNone(migrated["max_segment_duration_s"])

        # 8. Realistic 30-keyterm Vietnamese jewelry transcript stress test (1-line & 2-line, size 12)
        keyterms_30 = [
            "Sunny Gems", "Moissanite", "Citrine", "Sapphire", "Emerald", "Ruby",
            "Peridot", "Amethyst", "Tourmaline", "Aquamarine", "Swarovski", "Pandora",
            "Cartier", "Tiffany", "Bulgari", "Van Cleef", "S925", "AU750", "18K",
            "VVS1", "CZ", "Mohs", "TISO", "Taipei", "Jadeite",
            "Nhẫn Bạc S925", "Vòng Tay Trầm Hương", "Dây Chuyền Vàng 18K",
            "Thạch Anh Tóc Vàng", "Đá Mắt Hổ",
        ]
        script_txt = (
            "Chào mấy chị yêu nha hôm nay bên sa ni gem lên mẫu nhẫn bạc s 925 đính đá môi sa nai độ cứng mosh 9. "
            "Giá chỉ 925 nghìn không phải 18 triệu đâu nha, sang như hàng cartie hay tít fa ni luôn. "
            "Còn dây chuyền vàng 18 k và vòng tay chầm hương hạt 18 ly, thạch anh tốc vàng và đá mặt hổ phong thủy. "
            "Đá màu nhập từ tai pây có đá sa phia, đá saphia, si trin, ru bi, a mê thít, tua ma lin, a qua ma rin và pe ri đốt. "
            "Bên em có vòng tay đá băng, nhẫn vàng hồng 14k, nhẫn bạc thái và thạch anh tóc đỏ, hàng ti xô chuẩn au 750 mã số 925 nha."
        )
        t_cur = 0.0
        stream_30: list[dict[str, float | str]] = []
        for tok in script_txt.split():
            dur = max(0.14, min(0.32, len(tok) * 0.045))
            stream_30.append({"text": tok, "start": round(t_cur, 3), "end": round(t_cur + dur, 3), "type": "word", "speaker_id": "s0"})
            t_cur += dur + (0.35 if tok.endswith(".") else 0.06)

        for ml in (1, 2):
            st_m = SubtitleStyleConfig(size=12.0, bold=True, y_percent=-18.0, safe_width_protect=True)
            srt_m = smart_words_to_srt(
                stream_30,
                ElevenLabsSttParams(language_code="vi", max_lines=ml, keyterms=keyterms_30),
                post_process=PostProcessConfig(smart_vi_split=True, strip_trailing_punctuation=True),
                style=st_m,
            )
            rep_m = analyze_srt_tiktok_safety(srt_m, st_m, max_lines=ml)
            self.assertTrue(rep_m["all_safe"], rep_m)
            cues_m = parse_srt(srt_m)
            for c in cues_m:
                self.assertLessEqual(len(c.text.splitlines()), ml, c.text)
            flat_m = " ".join(" ".join(c.text.splitlines()) for c in cues_m)
            for must_fix in (
                "Sunny Gems", "Nhẫn Bạc S925", "Moissanite", "Mohs 9", "Cartier", "Tiffany",
                "Dây Chuyền Vàng 18K", "Vòng Tay Trầm Hương", "Thạch Anh Tóc Vàng", "Đá Mắt Hổ",
                "Taipei", "Sapphire", "Citrine", "Ruby", "Amethyst", "Tourmaline", "Aquamarine",
                "Peridot", "TISO", "AU750",
            ):
                self.assertIn(must_fix, flat_m)
            for must_keep in (
                "925 nghìn", "18 triệu", "18 ly", "vòng tay đá băng",
                "nhẫn vàng hồng 14k", "nhẫn bạc thái", "thạch anh tóc đỏ", "mã số 925",
            ):
                self.assertIn(must_keep, flat_m)


class TestElevenLabsSttHttpAndUi(unittest.TestCase):
    def test_layer3_and_layer4_http_resplit_autofit_zero_credit(self) -> None:
        if not has_ffmpeg():
            self.skipTest("ffmpeg/ffprobe required for HTTP resplit/auto-fit test")
        with SunnyE2EServerHarness(client_timeout=30.0) as harness:
            client = harness.client
            with tempfile.TemporaryDirectory(prefix="elstt_l34_") as tmp_str:
                draft_dir = _build_synthetic_capcut_draft(
                    Path(tmp_str) / "d_l34", draft_name="ResplitDemo", include_video_speech=False
                )
                words_payload = [
                    {"text": "Màu", "start": 0.0, "end": 0.2, "type": "word", "speaker_id": "speaker_0"},
                    {"text": "này", "start": 0.22, "end": 0.4, "type": "word", "speaker_id": "speaker_0"},
                    {"text": "là", "start": 0.42, "end": 0.55, "type": "word", "speaker_id": "speaker_0"},
                    {"text": "trong", "start": 0.57, "end": 0.78, "type": "word", "speaker_id": "speaker_0"},
                    {"text": "lý", "start": 0.80, "end": 0.98, "type": "word", "speaker_id": "speaker_0"},
                    {"text": "tím,", "start": 1.00, "end": 1.25, "type": "word", "speaker_id": "speaker_0"},
                    {"text": "đẹp", "start": 1.30, "end": 1.48, "type": "word", "speaker_id": "speaker_0"},
                    {"text": "hơn", "start": 1.50, "end": 1.68, "type": "word", "speaker_id": "speaker_0"},
                    {"text": "bản", "start": 1.70, "end": 1.85, "type": "word", "speaker_id": "speaker_0"},
                    {"text": "đũa", "start": 1.87, "end": 2.05, "type": "word", "speaker_id": "speaker_0"},
                    {"text": "nha.", "start": 2.07, "end": 2.25, "type": "word", "speaker_id": "speaker_0"},
                ]
                fake_resp = _FakeHttpResponse(
                    200,
                    {
                        "text": "Màu này là trong lý tím, đẹp hơn bản đũa nha.",
                        "language_code": "vi",
                        "words": words_payload,
                        "additional_formats": [
                            {
                                "requested_format": "srt",
                                "is_base64_encoded": False,
                                "content": "1\n00:00:00,000 --> 00:00:02,250\nMàu này là trong lý tím, đẹp hơn bản đũa nha.\n",
                            }
                        ],
                    },
                )
                with mock.patch("core.jewelry.elevenlabs_stt.environment_key", return_value="sk_test_resplit_123456"), \
                     mock.patch("core.jewelry.elevenlabs_stt.requests.Session.post", return_value=fake_resp) as post_mock:
                    st_run, _, run_res = client.post_json(
                        "/api/editor/elevenlabs/run",
                        {
                            "draft_path": str(draft_dir),
                            "stt": {"model_id": "scribe_v3", "language_code": "vi", "max_characters_per_line": 28},
                            "style": {"size": 8.0, "bold": True, "y_percent": -12.0, "safe_width_protect": True},
                            "sync": True,
                        },
                    )
                    self.assertEqual(st_run, 200, run_res)
                    self.assertEqual(post_mock.call_count, 1)
                    item = run_res["job"]["items"][0]["result"]
                    self.assertTrue(item["has_cached_words"])
                    self.assertEqual(item["srt_source"], "smart_vi_words")
                    self.assertAlmostEqual(item["line_max_width"], 0.72, places=3)

                    # Inspect AND /drafts/scan report cached words[] ready for 0-credit re-split
                    st_insp, _, insp = client.post_json(
                        "/api/editor/elevenlabs/drafts/inspect",
                        {"draft_path": str(draft_dir)},
                    )
                    self.assertEqual(st_insp, 200, insp)
                    self.assertTrue(insp["draft"]["has_cached_words"])
                    self.assertTrue(bool(insp["draft"]["cached_words_key"]))

                    st_sc, _, sc = client.post_json(
                        "/api/editor/elevenlabs/drafts/scan",
                        {"folder_path": str(draft_dir)},
                    )
                    self.assertEqual(st_sc, 200, sc)
                    self.assertTrue(sc["drafts"][0]["has_cached_words"])
                    self.assertEqual(sc["drafts"][0]["cached_words_key"], insp["draft"]["cached_words_key"])

                    # Local /resplit with smart_vi_split=False (cached_words_basic) still enforces safe width at size=12
                    st_basic, _, rs_basic = client.post_json(
                        "/api/editor/elevenlabs/resplit",
                        {
                            "draft_path": str(draft_dir),
                            "stt": {"language_code": "vi", "max_characters_per_line": 28},
                            "post_process": {"smart_vi_split": False, "balanced_two_line_wrap": True},
                            "style": {"size": 12.0, "bold": True, "y_percent": -10.0, "safe_width_protect": True},
                        },
                    )
                    self.assertEqual(st_basic, 200, rs_basic)
                    self.assertEqual(rs_basic["source"], "cached_words_basic")
                    self.assertEqual(rs_basic["tiktok_safety"]["width_issue_cues"], 0)
                    self.assertEqual(rs_basic["tiktok_safety"]["multiline_issue_cues"], 0)

                    # Local /resplit with larger font (size=12 -> <=20 chars/line) uses cached words[] with 0 API calls!
                    st_rs, _, rs = client.post_json(
                        "/api/editor/elevenlabs/resplit",
                        {
                            "draft_path": str(draft_dir),
                            "stt": {"language_code": "vi", "max_characters_per_line": 24},
                            "post_process": {"smart_vi_split": True, "balanced_two_line_wrap": True, "clean_inner_punctuation": True},
                            "style": {"size": 12.0, "bold": True, "y_percent": -10.0, "safe_width_protect": True},
                        },
                    )
                    self.assertEqual(st_rs, 200, rs)
                    self.assertEqual(post_mock.call_count, 1)  # 0 new API calls!
                    self.assertEqual(rs["source"], "cached_words")
                    self.assertEqual(rs["effective_max_chars_per_line"], 20)
                    for c in parse_srt(rs["srt_text"]):
                        for ln in c.text.splitlines():
                            self.assertLessEqual(len(ln), 20, f"Line exceeded 20 chars: {ln!r}")

                    # Fallback /resplit on raw SRT when no cached words exist
                    st_fb, _, fb = client.post_json(
                        "/api/editor/elevenlabs/resplit",
                        {
                            "srt_text": "1\n00:00:00,000 --> 00:00:03,000\nNó cứ nó cứ trong trong trong trong đẹp quá trời luôn mấy chị ơi\n",
                            "prefer_words": False,
                            "style": {"size": 8.0, "bold": True, "safe_width_protect": True},
                            "post_process": {"collapse_colloquial_repeats": True, "balanced_two_line_wrap": True},
                        },
                    )
                    self.assertEqual(st_fb, 200, fb)
                    self.assertEqual(fb["source"], "srt_cues")
                    self.assertNotIn("trong trong trong", fb["srt_text"])
                    self.assertEqual(fb["tiktok_safety"]["width_issue_cues"], 0)

                    # Layer 4 /auto-fit tightens overflowing cue cleanly without API call or changing Y
                    st_af, _, af = client.post_json(
                        "/api/editor/elevenlabs/auto-fit",
                        {
                            "srt_text": "1\n00:00:00,000 --> 00:00:04,000\nNhẫn vàng 18K Sunny Gems độ cứng Mohs 9 chế tác riêng hôm nay đẹp xuất sắc luôn mấy chị ơi\n",
                            "style": {"size": 8.0, "bold": True, "y_percent": -12.0, "tiktok_safe_mode": "tiktok_shop"},
                        },
                    )
                    self.assertEqual(st_af, 200, af)
                    self.assertEqual(post_mock.call_count, 1)
                    self.assertEqual(af["tiktok_safety"]["width_issue_cues"], 0)
                    self.assertEqual(af["tiktok_safety"]["multiline_issue_cues"], 0)
                    self.assertTrue(af["tiktok_safety"]["all_safe"])

                    # Layer 4 /auto-fit with X in right red zone (+40%) warns about X specifically
                    st_afx, _, afx = client.post_json(
                        "/api/editor/elevenlabs/auto-fit",
                        {
                            "srt_text": "1\n00:00:00,000 --> 00:00:02,000\nĐẹp quá\n",
                            "style": {"size": 8.0, "bold": True, "x_percent": 40.0, "y_percent": 0.0},
                        },
                    )
                    self.assertEqual(st_afx, 200, afx)
                    self.assertIn("X", afx["message"])
                    self.assertEqual(afx["tiktok_safety"]["width_issue_cues"], 0)
                    self.assertEqual(afx["tiktok_safety"]["position_issue_cues"], 1)

                    # Local /resplit with max_lines=1 + priority Keyterms (0 API calls!) enforces strictly 1 line & fixes casing
                    st_1l, _, rs_1l = client.post_json(
                        "/api/editor/elevenlabs/resplit",
                        {
                            "draft_path": str(draft_dir),
                            "stt": {
                                "language_code": "vi",
                                "max_lines": 1,
                                "keyterms": ["Trong Lý Tím", "Bản Đũa"],
                            },
                            "post_process": {"smart_vi_split": True, "clean_inner_punctuation": True},
                            "style": {"size": 12.0, "bold": True, "y_percent": -10.0, "safe_width_protect": True},
                        },
                    )
                    self.assertEqual(st_1l, 200, rs_1l)
                    self.assertEqual(post_mock.call_count, 1)  # Still 0 new API calls!
                    self.assertEqual(rs_1l["max_lines"], 1)
                    self.assertEqual(rs_1l["tiktok_safety"]["multiline_issue_cues"], 0)
                    self.assertTrue(rs_1l["tiktok_safety"]["all_safe"], rs_1l)
                    self.assertIn("Trong Lý Tím", rs_1l["srt_text"])
                    self.assertIn("Bản Đũa", rs_1l["srt_text"])
                    for c in parse_srt(rs_1l["srt_text"]):
                        self.assertEqual(len(c.text.splitlines()), 1, c.text)

                    # Layer 4 /auto-fit with max_lines=1 + Keyterms fixes misspelled/lowercase product names & fits 1 line!
                    st_af1, _, af1 = client.post_json(
                        "/api/editor/elevenlabs/auto-fit",
                        {
                            "srt_text": "1\n00:00:00,000 --> 00:00:03,500\nĐeo nhẫn bạc s925 đá moisanit\ncủa sani gems đẹp lắm nha\n",
                            "stt": {
                                "language_code": "vi",
                                "max_lines": 1,
                                "keyterms": ["Nhẫn Bạc S925", "Moissanite", "Sunny Gems"],
                            },
                            "style": {"size": 8.0, "bold": True, "y_percent": -12.0, "tiktok_safe_mode": "tiktok_standard"},
                        },
                    )
                    self.assertEqual(st_af1, 200, af1)
                    self.assertEqual(post_mock.call_count, 1)
                    self.assertEqual(af1["max_lines"], 1)
                    self.assertTrue(af1["tiktok_safety"]["all_safe"], af1)
                    self.assertIn("Nhẫn Bạc S925", af1["srt_text"])
                    self.assertIn("Moissanite", af1["srt_text"])
                    self.assertIn("Sunny Gems", af1["srt_text"])
                    for c in parse_srt(af1["srt_text"]):
                        self.assertEqual(len(c.text.splitlines()), 1, c.text)

                    # Empty input error paths return clean 400
                    st_e1, _, _ = client.post_json("/api/editor/elevenlabs/resplit", {"srt_text": ""})
                    self.assertEqual(st_e1, 400)
                    st_e2, _, _ = client.post_json("/api/editor/elevenlabs/auto-fit", {"srt_text": ""})
                    self.assertEqual(st_e2, 400)
    def test_http_end_to_end_batch_cache_and_apply_srt(self) -> None:
        if not has_ffmpeg():
            self.skipTest("ffmpeg/ffprobe required for HTTP end-to-end test")
        with SunnyE2EServerHarness(client_timeout=30.0) as harness:
            client = harness.client

            # Static UI assets served cleanly
            for asset, ctype in (
                ("/ui/editor_elevenlabs_stt.js", "javascript"),
                ("/ui/editor_elevenlabs_stt.css", "text/css"),
            ):
                st, hdrs, raw = client.request("GET", asset, as_raw=True)
                self.assertEqual(st, 200, f"GET {asset} failed: {st}")
                self.assertIn(ctype, hdrs.get("Content-Type", ""))
                self.assertGreater(len(raw), 100)

            # Bootstrap
            st_b, _, boot = client.get_json("/api/editor/elevenlabs/bootstrap")
            self.assertEqual(st_b, 200, boot)
            self.assertTrue(boot["ok"])
            self.assertGreaterEqual(len(boot["profiles"]), 3)
            # Default starter profiles must have diarize=True so server-side additional_formats SRT never 400s
            for prof in boot["profiles"]:
                self.assertTrue(prof["stt"]["diarize"], f"Starter profile {prof['profile_id']} should enable diarize")
            # Fonts list must surface readable Latin/Vietnamese fonts (not raw '_1909' enum keys)
            font_names = [f["name"].casefold() for f in boot["fonts"]]
            self.assertTrue(
                any(k in fn for fn in font_names for k in ("montserrat", "inter", "roboto", "arial", "poppins")),
                f"Expected popular Latin/Vietnamese fonts in catalog, got: {font_names[:10]}",
            )

            # Save custom profile
            st_p, _, prof_res = client.post_json(
                "/api/editor/elevenlabs/profiles/save",
                {
                    "profile": {
                        "name": "Kênh Test Batch",
                        "stt": {"model_id": "scribe_v2", "language_code": "vi", "max_characters_per_line": 28},
                        "post_process": {"apply_sunny_glossary": True, "strip_trailing_punctuation": True},
                        "style": {"size": 8.5, "color": "#FFFFFF", "border_width": 12, "y_percent": -34},
                    }
                },
            )
            self.assertEqual(st_p, 200, prof_res)
            pid = prof_res["profile"]["profile_id"]

            # Create batch folder with 2 real synthetic CapCut drafts
            with tempfile.TemporaryDirectory(prefix="elstt_batch_") as tmp_str:
                batch_root = Path(tmp_str) / "batch_drafts"
                batch_root.mkdir()
                d1 = _build_synthetic_capcut_draft(batch_root / "draft_a", draft_name="Clip A", include_video_speech=False)
                d2 = _build_synthetic_capcut_draft(batch_root / "draft_b", draft_name="Clip B", include_video_speech=False)
                # Move inner capcut_proj up as direct children of batch_root for batch discovery
                batch_parent = Path(tmp_str) / "CapCutProjects"
                batch_parent.mkdir()
                d1_final = d1.rename(batch_parent / "Clip_A")
                d2_final = d2.rename(batch_parent / "Clip_B")

                st_scan, _, scan = client.post_json(
                    "/api/editor/elevenlabs/drafts/scan",
                    {"folder_path": str(batch_parent)},
                )
                self.assertEqual(st_scan, 200, scan)
                self.assertEqual(scan["count"], 2)

                # Verify GET /api/editor/elevenlabs/quota (with 25s cache + force=1) and POST /key/check unsaved override
                fake_sub_resp = _FakeHttpResponse(
                    200,
                    {
                        "tier": "pro",
                        "status": "active",
                        "character_count": 12000,
                        "character_limit": 500000,
                        "next_character_count_reset_unix": 1798000000,
                        "can_extend_character_limit": False,
                    },
                )
                with mock.patch("core.jewelry.elevenlabs_stt.environment_key", return_value="sk_test_quota_1234567890abcdef"), \
                     mock.patch("core.jewelry.connections.environment_key", return_value="sk_test_quota_1234567890abcdef"), \
                     mock.patch("core.jewelry.connections.requests.Session.get", return_value=fake_sub_resp) as get_q_mock:
                    st_q1, _, q1 = client.get_json("/api/editor/elevenlabs/quota?force=1")
                    self.assertEqual(st_q1, 200, q1)
                    self.assertFalse(q1["cached"])
                    self.assertEqual(q1["result"]["details"]["character_remaining"], 488000)
                    st_q2, _, q2 = client.get_json("/api/editor/elevenlabs/quota")
                    self.assertEqual(st_q2, 200, q2)
                    self.assertTrue(q2["cached"])
                    self.assertEqual(get_q_mock.call_count, 1)
                    st_chk, _, chk = client.post_json(
                        "/api/editor/elevenlabs/key/check",
                        {"value": "sk_unsaved_candidate_1234567890"},
                    )
                    self.assertEqual(st_chk, 200, chk)
                    self.assertTrue(chk.get("checked_unsaved_input"))
                    self.assertEqual(chk["result"]["details"]["character_remaining"], 488000)

                # Mock ElevenLabs POST API and run batch (sync=True)
                fake_api_resp = _FakeHttpResponse(
                    200,
                    {
                        "text": "Độ cứng mốt 9.",
                        "language_code": "vi",
                        "words": [{"text": "Độ", "start": 0.0, "end": 0.5, "type": "word"}],
                        "additional_formats": [
                            {
                                "requested_format": "srt",
                                "is_base64_encoded": False,
                                "content": "1\n00:00:00,000 --> 00:00:01,800\nĐộ cứng mốt 9.\n",
                            }
                        ],
                    },
                )
                with mock.patch("core.jewelry.elevenlabs_stt.environment_key", return_value="sk_test_batch_1234567890"), \
                     mock.patch("core.jewelry.elevenlabs_stt.requests.Session.post", return_value=fake_api_resp) as post_mock:
                    st_run, _, run_res = client.post_json(
                        "/api/editor/elevenlabs/run",
                        {
                            "draft_paths": [str(d1_final), str(d2_final)],
                            "profile_id": pid,
                            "sync": True,
                        },
                    )
                    self.assertEqual(st_run, 200, run_res)
                    job = run_res["job"]
                    self.assertEqual(job["status"], "done")
                    self.assertEqual(job["succeeded"], 2)
                    # Note: both drafts have identical synthetic voice WAV -> 1st calls API, 2nd hits cache!
                    self.assertEqual(post_mock.call_count, 1)
                    self.assertFalse(job["items"][0]["result"]["cache_hit"])
                    self.assertTrue(job["items"][1]["result"]["cache_hit"])

                    # Inline edit SRT and apply directly to Draft A with ZERO API calls!
                    item0 = job["items"][0]["result"]
                    st_ap, _, ap_res = client.post_json(
                        "/api/editor/elevenlabs/apply-srt",
                        {
                            "draft_path": str(d1_final),
                            "srt_text": "1\n00:00:00,000 --> 00:00:01,800\nĐộ cứng Mohs 9 chỉnh tay\n",
                            "style": {"size": 10.0, "color": "#FFD54F", "border_width": 14, "y_percent": -30},
                            "replace_track_id": item0["inserted_track_id"],
                            "always_new_track": False,
                        },
                    )
                    self.assertEqual(st_ap, 200, ap_res)
                    self.assertTrue(ap_res["ok"])
                    self.assertEqual(post_mock.call_count, 1)  # Still 1: 0 new API calls!
                    self.assertIn("chỉnh tay", Path(ap_res["srt_path"]).read_text(encoding="utf-8"))

                    # Job result includes preview_audio ready for timeline playback,
                    # and its token matches post-insert draft_content.json for immediate cache hit!
                    self.assertIsInstance(item0.get("preview_audio"), dict)
                    self.assertIn("/api/editor/elevenlabs/preview-audio?token=", item0["preview_audio"]["audio_url"])
                    self.assertGreaterEqual(len(item0["preview_audio"]["peaks"]), 24)
                    item1 = job["items"][1]["result"]
                    st_hit, _, pa_hit = client.post_json(
                        "/api/editor/elevenlabs/drafts/preview-audio",
                        {"draft_path": str(d2_final), "audio_export": {"mode": "voice_only"}},
                    )
                    self.assertEqual(st_hit, 200, pa_hit)
                    self.assertTrue(pa_hit["cache_hit"])
                    self.assertEqual(pa_hit["token"], item1["preview_audio"]["token"])

                # Draft preview-audio endpoint (export + cache hit + existing SRT + Range streaming + security)
                ext_srt, ext_src = extract_existing_srt_from_draft(d1_final)
                self.assertIn("chỉnh tay", ext_srt)
                self.assertTrue(ext_src.startswith("file:"))

                st_pa1, _, pa1 = client.post_json(
                    "/api/editor/elevenlabs/drafts/preview-audio",
                    {"draft_path": str(d1_final), "audio_export": {"mode": "voice_only"}},
                )
                self.assertEqual(st_pa1, 200, pa1)
                self.assertTrue(pa1["ok"])
                self.assertGreater(pa1["duration_s"], 0.5)
                self.assertGreaterEqual(len(pa1["peaks"]), 24)
                self.assertTrue(all(0.0 <= p <= 1.0 for p in pa1["peaks"]))
                self.assertIn("chỉnh tay", pa1["existing_srt_text"])

                # 2nd call hits preview audio cache
                st_pa2, _, pa2 = client.post_json(
                    "/api/editor/elevenlabs/drafts/preview-audio",
                    {"draft_path": str(d1_final), "audio_export": {"mode": "voice_only"}},
                )
                self.assertEqual(st_pa2, 200, pa2)
                self.assertTrue(pa2["cache_hit"])
                self.assertEqual(pa2["token"], pa1["token"])

                # Full GET + 206 Range GET + HEAD on preview-audio stream
                st_wav, hdrs_wav, raw_wav = client.request("GET", pa1["audio_url"], as_raw=True)
                self.assertEqual(st_wav, 200)
                self.assertIn("audio/wav", hdrs_wav.get("Content-Type", ""))
                self.assertEqual(hdrs_wav.get("Accept-Ranges"), "bytes")
                self.assertTrue(raw_wav.startswith(b"RIFF"))

                st_rng, hdrs_rng, raw_rng = client.request(
                    "GET",
                    pa1["audio_url"],
                    headers={"Range": "bytes=0-127"},
                    as_raw=True,
                )
                self.assertEqual(st_rng, 206)
                self.assertEqual(len(raw_rng), 128)
                self.assertIn("bytes 0-127/", hdrs_rng.get("Content-Range", ""))

                st_head, hdrs_head, raw_head = client.request("HEAD", pa1["audio_url"], as_raw=True)
                self.assertEqual(st_head, 200)
                self.assertEqual(len(raw_head), 0)
                self.assertEqual(hdrs_head.get("Accept-Ranges"), "bytes")

                # Reject invalid/traversal tokens and unknown tokens
                st_bad, _, _ = client.request(
                    "GET", "/api/editor/elevenlabs/preview-audio?token=../../etc/passwd", as_raw=True
                )
                self.assertEqual(st_bad, 400)
                st_miss, _, _ = client.request(
                    "GET", "/api/editor/elevenlabs/preview-audio?token=0123456789abcdef01234567", as_raw=True
                )
                self.assertEqual(st_miss, 404)

                # Direct peak helper on non-existent file degrades gracefully
                fallback_peaks = compute_audio_peaks(Path(tmp_str) / "missing.wav", buckets=40)
                self.assertEqual(len(fallback_peaks), 40)

    def test_playwright_elevenlabs_tab_in_aura_clash_and_atelier(self) -> None:
        pw_python = UIAuditHelper.find_playwright_python()
        if not pw_python:
            self.skipTest("Playwright Python unavailable")

        with tempfile.TemporaryDirectory(prefix="elstt_pw_draft_") as tmp_str:
            tmp_dir = Path(tmp_str)
            demo_draft = _build_synthetic_capcut_draft(
                tmp_dir / "demo_wrap",
                draft_name="Timeline Preview Draft",
                include_video_speech=False,
                include_existing_text=True,
            )
            words_draft = _build_synthetic_capcut_draft(
                tmp_dir / "words_recovery",
                draft_name="Words Recovery Draft",
                include_video_speech=False,
                include_existing_text=False,
            )

            with SunnyE2EServerHarness(client_timeout=30.0) as harness:
                harness.ensure_project_catalog()
                script = r'''
import json, sys
from playwright.sync_api import sync_playwright

base_url, draft_dir, words_draft_dir = sys.argv[1], sys.argv[2], sys.argv[3]
out = {"errors": []}

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: out["errors"].append(f"pageerror: {e}"))
    page.on("console", lambda m: out["errors"].append(f"console: {m.text}") if m.type == "error" else None)
    page.on("response", lambda r: out["errors"].append(f"http {r.status}: {r.url}") if r.status >= 400 else None)

    page.goto(base_url + "/editor", wait_until="load", timeout=30000)
    page.wait_for_selector("#modeTab_srt", timeout=15000)
    out["no_top_nav_tab"] = page.locator("#appNavElevenLabsStt").count() == 0
    out["ac_tabs_attr"] = page.get_attribute("#acMainTabs", "tabs") or ""

    # Open Tạo srt tab directly from the main mode bar in default Aura Clash theme
    page.click("#modeTab_srt")
    page.wait_for_selector("#modePane_srt:not([hidden]) #elevenLabsSttWorkspace", timeout=10000)
    page.wait_for_function("() => (document.getElementById('elsttProfileSel')?.options?.length || 0) >= 3", timeout=10000)

    out["aura_theme"] = page.get_attribute("body", "data-theme")
    out["aura_overflow"] = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    out["profile_count"] = page.evaluate("() => document.getElementById('elsttProfileSel').options.length")
    out["font_options_sample"] = page.evaluate("() => Array.from(document.getElementById('elsttStyleFont').options).slice(1, 20).map(o => o.textContent)")
    out["font_dropdown_audit"] = page.evaluate("""() => {
        const sel = document.getElementById('elsttStyleFont');
        if (!sel) return {};
        const groups = Array.from(sel.querySelectorAll('optgroup')).map((g) => ({
            label: g.label,
            names: Array.from(g.querySelectorAll('option')).map((o) => (o.textContent || '').trim()),
        }));
        const allNames = Array.from(sel.options).slice(1).map((o) => (o.textContent || '').trim().toLowerCase());
        const capcutGroup = groups.find((g) => g.label.includes('CapCut')) || { names: [] };
        const ccLower = capcutGroup.names.map((n) => n.toLowerCase());
        return {
            groupCount: groups.length,
            hasNone: allNames.includes('[none]') || allNames.includes('none'),
            capcutCount: ccLower.length,
            capcutUnique: new Set(ccLower).size,
        };
    }""")
    out["has_key_input"] = page.locator("#elsttApiKeyInput").is_visible()
    out["credit_topbar_audit"] = page.evaluate("""() => {
        const pill = document.getElementById('elsttCreditPill');
        const pillTxt = document.getElementById('elsttCreditPillText');
        const refBtn = document.getElementById('elsttRefreshQuotaBtn');
        const chkBtn = document.getElementById('elsttCheckKeyBtn');
        const qPanel = document.getElementById('elsttQuotaPanel');
        return {
            pillVisible: !!pill && pill.getBoundingClientRect().height >= 20,
            pillText: (pillTxt?.textContent || '').trim(),
            refreshBtnVisible: !!refBtn && refBtn.getBoundingClientRect().width >= 20,
            checkBtnText: (chkBtn?.textContent || '').trim(),
            quotaHiddenInitially: !!qPanel?.hidden,
        };
    }""")
    out["aura_srt_components"] = page.evaluate("""() => {
        const radio = document.getElementById('acSrtAudioModeRadio');
        const meter = document.getElementById('acSrtProgressMeter');
        const audioBar = document.querySelector('#elevenLabsSttWorkspace .elstt-audio-mode-bar');
        const srLabels = radio?.shadowRoot
            ? Array.from(radio.shadowRoot.querySelectorAll('label')).filter((l) => !l.hidden && getComputedStyle(l).display !== 'none')
            : [];
        const labelRects = srLabels.map((l) => l.getBoundingClientRect());
        const singleRowRadio = labelRects.length === 2 && Math.abs(labelRects[0].top - labelRects[1].top) <= 3;
        return {
            hasRadio: !!radio,
            radioVisible: !!radio && getComputedStyle(radio).display !== 'none' && radio.getBoundingClientRect().height > 10,
            radioOptionCount: srLabels.length,
            singleRowRadio,
            nativeAudioBarHiddenInAura: !!audioBar && getComputedStyle(audioBar).display === 'none',
            hasMeter: !!meter,
        };
    }""")
    out["has_run_btn"] = page.locator("#elsttRunBtn").is_visible()
    out["model_default"] = page.input_value("#elsttModelSel")

    # Consolidation & copy-simplification audit (M1/M2/M3/M4 + R-1..R-9)
    removed_selectors = [
        "#elsttAudioMode_voice_only",
        "#elsttAudioMode_all_audio",
        "#elsttAudioMode_custom_tracks",
        "#elsttConflictModal",
        "#elsttResplitBtn",
        "#elsttPpAutoKeyterms",
        "#elsttPpCleanInnerPunct",
        "#elsttPpSnapGaps",
        "#elsttPpCollapseRepeats",
        "#elsttIncludeSpeakers",
        "#elsttModelBadge",
        "#elsttProfileDesc",
        "#elsttGlossaryCountNote",
        "#elsttV2OnlyNote",
        ".elstt-smart-vi-bar",
        "#elsttDraftCountBadge",
        "#elsttStyleBold",
        "#elsttStyleShadow",
        "#elsttSafeWidthProtect",
        "#elsttStyleYRange",
        "#elsttStyleYNum",
        "#elsttSafeYGuide",
        "#elsttStyleXRange",
        "#elsttStyleXNum",
    ]
    out["removed_consolidated_selectors"] = {
        sel: page.locator(sel).count() for sel in removed_selectors
    }
    out["consolidated_chip_row"] = page.evaluate("""() => {
        const row = document.getElementById('elsttPpGlossary')?.closest('.elstt-toggle-row');
        const chips = row ? Array.from(row.querySelectorAll('.elstt-chip')) : [];
        const inputIds = chips.map((c) => c.querySelector('input')?.id || '');
        return {
            count: chips.length,
            inputIds,
        };
    }""")
    out["simplified_copy_initial"] = page.evaluate("""() => {
        const resSel = document.getElementById('elsttResultDraftSel');
        return {
            loadAudioText: (document.getElementById('elsttLoadAudioBtn')?.textContent || '').trim(),
            autoFitText: (document.getElementById('elsttAutoFitSafeBtn')?.textContent || '').trim(),
            safetyGateIdleText: (document.getElementById('elsttSafetyGateBadge')?.textContent || '').trim(),
            monitorIdleText: (document.getElementById('elsttMonitorText')?.textContent || '').trim(),
            resultSelPlaceholder: (resSel?.options?.[0]?.textContent || '').trim(),
            cueListEmptyText: (document.getElementById('elsttCueList')?.textContent || '').trim(),
            srtEditorPlaceholder: document.getElementById('elsttSrtEditor')?.getAttribute('placeholder') || '',
            draftListEmptyText: (document.getElementById('elsttDraftList')?.textContent || '').trim(),
        };
    }""")
    # Verify unified post_process mappings when toggling each consolidated chip OFF and back ON
    pp_default = page.evaluate("() => window.SunnyElevenLabsStt?.getFormConfig?.()?.post_process || null")
    page.uncheck("#elsttPpGlossary")
    page.uncheck("#elsttPpStripPunct")
    page.uncheck("#elsttPpSmartViSplit")
    page.wait_for_timeout(40)
    pp_unchecked = page.evaluate("() => window.SunnyElevenLabsStt?.getFormConfig?.()?.post_process || null")
    page.check("#elsttPpGlossary")
    page.check("#elsttPpStripPunct")
    page.check("#elsttPpSmartViSplit")
    page.wait_for_timeout(40)
    pp_rechecked = page.evaluate("() => window.SunnyElevenLabsStt?.getFormConfig?.()?.post_process || null")
    out["unified_post_process_mappings"] = {
        "default": pp_default,
        "unchecked": pp_unchecked,
        "rechecked": pp_rechecked,
    }
    out["v3_opts_exist"] = page.locator('#elsttModelSel option[value="scribe_v3"]').count() == 1
    out["v3_controls_enabled_on_v3"] = (
        not page.is_disabled("#elsttNumbersFormat") and not page.is_disabled("#elsttSecondaryLangs")
    )
    page.select_option("#elsttModelSel", "scribe_v2")
    page.wait_for_timeout(80)
    out["v3_controls_disabled_on_v2"] = (
        page.is_disabled("#elsttNumbersFormat") and page.is_disabled("#elsttSecondaryLangs")
    )
    page.select_option("#elsttModelSel", "scribe_v3")
    page.wait_for_timeout(80)

    # 1. Verify single-column stacked full-width layout & merged Card 2 (ElevenLabs + Subtitle Style + Live CapCut Preview)
    out["merged_card_audit"] = page.evaluate("""() => {
        const ws = document.getElementById('elevenLabsSttWorkspace');
        const draftCard = document.getElementById('elsttDraftCard');
        const card = document.getElementById('elsttMergedConfigCard');
        const runCard = document.getElementById('elsttRunCard');
        const tlCard = document.getElementById('elsttTimelineCard');
        const pv = document.getElementById('elsttCapcutPreviewBox');
        const stg = document.getElementById('elsttCapcutStage');
        const wsRect = ws ? ws.getBoundingClientRect() : null;
        const rects = [draftCard, card, runCard, tlCard].map((el) => el ? el.getBoundingClientRect() : null);
        const stackedTopToBottom = rects.every(Boolean)
            && rects[0].bottom <= rects[1].top + 1
            && rects[1].bottom <= rects[2].top + 1
            && rects[2].bottom <= rects[3].top + 1;
        const allFullWidth = !!wsRect && rects.every((r) => r && r.width >= wsRect.width - 12);
        return {
            hasMergedCard: !!card,
            hasModelInside: !!card?.querySelector('#elsttModelSel'),
            hasStyleInside: !!card?.querySelector('#elsttStyleFont') && !!card?.querySelector('#elsttStyleColor'),
            hasPreviewInside: !!card?.querySelector('#elsttCapcutPreviewBox'),
            colLeftCount: document.querySelectorAll('#elevenLabsSttWorkspace .elstt-col-left').length,
            colRightCount: document.querySelectorAll('#elevenLabsSttWorkspace .elstt-col-right').length,
            stackedCardsCount: document.querySelectorAll('#elevenLabsSttWorkspace .elstt-main-stack > .elstt-card').length,
            stackedTopToBottom,
            allFullWidth,
            runNotSticky: !!runCard && getComputedStyle(runCard).position !== 'sticky',
            timelineNotSticky: !!tlCard && getComputedStyle(tlCard).position !== 'sticky',
            timelineWidth: tlCard ? Math.round(tlCard.getBoundingClientRect().width) : 0,
            previewVisible: !!pv && pv.getBoundingClientRect().width > 150,
            stageWidth: stg ? Math.round(stg.getBoundingClientRect().width) : 0,
            stageHeight: stg ? Math.round(stg.getBoundingClientRect().height) : 0,
            stageRatio: (stg && stg.getBoundingClientRect().height > 0)
                ? Number((stg.getBoundingClientRect().width / stg.getBoundingClientRect().height).toFixed(4))
                : 0,
        };
    }""")

    # 2. Live CapCut Preview starts green/safe on default TikTok Shop starter profile and reacts to all controls
    out["initial_preview_banner_class"] = page.get_attribute("#elsttPreviewSafetyBanner", "class") or ""
    pv_before = page.text_content("#elsttStylePreviewText") or ""
    page.uncheck("#elsttPpGlossary")
    page.wait_for_timeout(50)
    pv_no_gloss = page.text_content("#elsttStylePreviewText") or ""
    aura_tog_unchecked = page.evaluate("() => document.getElementById('acElsttTogGlossary')?.checked")
    page.check("#elsttPpGlossary")
    page.wait_for_timeout(30)
    aura_tog_rechecked = page.evaluate("() => document.getElementById('acElsttTogGlossary')?.checked")
    shell_hot_z_index = page.evaluate("""() => {
        const shell = document.getElementById('acSrtCommonTogglesShell');
        const tog = document.getElementById('acElsttTogGlossary');
        return shell && tog?.classList.contains('aura-hot') ? Number(getComputedStyle(shell).zIndex || 0) : 0;
    }""")

    page.uncheck("#elsttPpStripPunct")
    page.wait_for_timeout(50)
    pv_with_punct = page.text_content("#elsttStylePreviewText") or ""
    page.check("#elsttPpStripPunct")

    page.select_option("#elsttNumbersFormat", "words")
    page.wait_for_timeout(50)
    pv_words_num = page.text_content("#elsttStylePreviewText") or ""
    page.select_option("#elsttNumbersFormat", "digits")

    # Verify unified "🎛️ Thông số chung" block (open by default, contains 4 <aura-toggle> switches + #elsttNumSpeakers + #elsttEntityDetect)
    out["common_params_audit"] = page.evaluate("""() => {
        const det = document.getElementById('elsttAdvancedParamsDetails');
        const card = document.getElementById('elsttMergedConfigCard');
        const shell = document.getElementById('acSrtCommonTogglesShell');
        const slot = document.getElementById('acSrtCommonTogglesSlot');
        const tog = document.getElementById('acElsttTogGlossary');
        const sr = tog?.shadowRoot;
        const cell = sr?.querySelector('.cell');
        const stage = sr?.querySelector('.stage');
        const row = sr?.querySelector('.tp-row');
        const vfxCv = sr ? Array.from(sr.querySelectorAll('.tp-row > canvas')) : [];
        const sumTxt = (det?.querySelector('summary')?.textContent || '').trim();
        const auraToggles = det ? Array.from(det.querySelectorAll('#acSrtCommonTogglesSlot aura-toggle')).map((t) => t.id) : [];
        const hasNumInside = !!det?.querySelector('#elsttNumSpeakers');
        const hasEntInside = !!det?.querySelector('#elsttEntityDetect');
        const ovPair = (el) => {
            if (!el) return 'missing';
            const cs = getComputedStyle(el);
            return `${cs.overflowX}/${cs.overflowY}`;
        };
        const minLeftBleed = vfxCv.reduce((acc, cv) => Math.min(acc, parseFloat(cv.style.left) || 0), 0);
        return {
            openByDefault: !!det?.open,
            summaryText: sumTxt,
            auraToggleIds: auraToggles,
            hasNumInside,
            hasEntInside,
            overflows: {
                card: ovPair(card),
                details: ovPair(det),
                shell: ovPair(shell),
                slot: ovPair(slot),
                host: ovPair(tog),
                cell: ovPair(cell),
                stage: ovPair(stage),
            },
            cellContain: cell ? getComputedStyle(cell).contain : '',
            minCanvasLeftBleedPx: minLeftBleed,
            hasRow: !!row,
        };
    }""")
    out["common_params_audit"]["shellHotZIndex"] = shell_hot_z_index
    out["common_params_audit"]["auraTogUnchecked"] = aura_tog_unchecked
    out["common_params_audit"]["auraTogRechecked"] = aura_tog_rechecked
    # Collapse and re-open "🎛️ Thông số chung" to test drawer animation & VFX
    page.click("#elsttAdvancedParamsDetails > summary")
    page.wait_for_timeout(80)
    out["common_params_audit"]["closedOnFirstClick"] = page.evaluate("() => !document.getElementById('elsttAdvancedParamsDetails')?.open")
    page.click("#elsttAdvancedParamsDetails > summary")
    page.wait_for_timeout(120)
    out["advanced_controls_visible"] = all(
        page.locator(sel).is_visible()
        for sel in (
            "#elsttNumSpeakers",
            "#elsttEntityDetect",
            "#elsttEntityHint",
        )
    )
    out["advanced_short_notes"] = page.evaluate("""() => {
        const numNote = document.getElementById('elsttNumSpeakers')?.closest('.field-group')?.querySelector('small');
        const entNote = document.getElementById('elsttEntityHint');
        const vis = (el) => !!el && !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
        return {
            numSpeakersVisible: vis(numNote),
            numSpeakersText: (numNote?.textContent || '').trim(),
            entityVisible: vis(entNote),
            entityText: (entNote?.textContent || '').trim(),
        };
    }""")
    out["removed_advanced_controls_absent"] = all(
        page.locator(sel).count() == 0
        for sel in (
            "#elsttTagAudioEvents",
            "#elsttDiarize",
            "#elsttDiarThresh",
            "#elsttGranularity",
            "#elsttTemperature",
            "#elsttSeed",
            "#elsttMultiChannel",
            "#elsttSilenceGap",
        )
    )
    out["entity_options_annotated"] = page.evaluate("""() => {
        const sel = document.getElementById('elsttEntityDetect');
        if (!sel || sel.tagName !== 'SELECT') return null;
        const opts = Array.from(sel.options).map((o) => ({ value: o.value, text: (o.textContent || '').trim() }));
        return { count: opts.length, opts };
    }""")
    page.fill("#elsttNumSpeakers", "2")
    page.dispatch_event("#elsttNumSpeakers", "input")
    page.select_option("#elsttEntityDetect", "offensive_language")
    page.wait_for_timeout(60)
    out["advanced_form_config"] = page.evaluate("() => window.SunnyElevenLabsStt?.getFormConfig?.()?.stt || null")
    pv_meta_removed = page.locator("#elsttCapcutPreviewMeta").count() == 0
    page.select_option("#elsttModelSel", "scribe_v1")
    page.wait_for_timeout(60)
    out["entity_disabled_on_v1"] = page.locator("#elsttEntityDetect").is_disabled()
    page.select_option("#elsttModelSel", "scribe_v3")
    page.fill("#elsttNumSpeakers", "")
    page.dispatch_event("#elsttNumSpeakers", "input")
    page.select_option("#elsttEntityDetect", "")
    page.wait_for_timeout(60)

    # Change subtitle style color, font & Y position -> preview reflects immediately with 0 HTTP errors
    font_opt = page.evaluate("""() => {
        const sel = document.getElementById('elsttStyleFont');
        return sel && sel.options.length > 2 ? sel.options[2].value : '';
    }""")
    if font_opt:
        page.select_option("#elsttStyleFont", font_opt)
        page.wait_for_timeout(120)

    # Manual Ký tự/dòng, Ký tự/đoạn & Tối đa (giây) inputs are REMOVED; replaced by 1-line / 2-line safe-zone selector!
    out["removed_manual_split_controls_absent"] = all(
        page.locator(sel).count() == 0
        for sel in (
            "#elsttMaxCharsLine",
            "#elsttMaxSegChars",
            "#elsttMaxSegDur",
        )
    )
    out["max_lines_controls_visible"] = (
        page.locator("#elsttMaxLines_1").is_visible()
        and page.locator("#elsttMaxLines_2").is_visible()
        and page.get_attribute("#elsttMaxLines_2", "aria-checked") == "true"
    )
    pv_cues_2line = page.locator("#elsttCapcutMiniTracks .elstt-cc-trk-cue").count()
    page.click("#elsttMaxLines_1")
    page.wait_for_timeout(80)
    pv_cues_1line = page.locator("#elsttCapcutMiniTracks .elstt-cc-trk-cue").count()
    out["max_lines_1_state"] = page.evaluate("""() => ({
        cfg: window.SunnyElevenLabsStt?.getFormConfig?.()?.stt || null,
        btn1Checked: document.getElementById('elsttMaxLines_1')?.getAttribute('aria-checked') || '',
        balancedDisabled: !!document.getElementById('elsttPpBalancedWrap')?.disabled,
        hintText: document.getElementById('elsttSafeCharsHint')?.textContent || '',
        previewLineCount: (document.getElementById('elsttStylePreviewText')?.textContent || '').split('\\n').filter(Boolean).length,
        fxMode: window.__acMaxLinesFx?.getState?.()?.mode || '',
        barStanceClass: !!document.getElementById('elsttMaxLinesBar')?.classList?.contains('stance'),
        barCopiedClass: !!document.getElementById('elsttMaxLinesBar')?.classList?.contains('copied'),
    })""")
    page.click("#elsttMaxLines_2")
    page.wait_for_timeout(80)
    out["max_lines_2_cleave_state"] = page.evaluate("""() => ({
        fxMode: window.__acMaxLinesFx?.getState?.()?.mode || '',
        cleaveActive: !!window.__acMaxLinesFx?.getState?.()?.cleaveActive,
        barCleavingClass: !!document.getElementById('elsttMaxLinesBar')?.classList?.contains('cleaving'),
        barCopiedClass: !!document.getElementById('elsttMaxLinesBar')?.classList?.contains('copied'),
    })""")

    y_top_before = page.evaluate("() => getComputedStyle(document.getElementById('elsttStylePreviewText')).top")
    page.evaluate("() => window.SunnyElevenLabsStt.setStyleY(20)")
    page.wait_for_function(
        "(prev) => getComputedStyle(document.getElementById('elsttStylePreviewText')).top !== prev",
        arg=y_top_before,
        timeout=3000,
    )
    y_top_after = page.evaluate("() => getComputedStyle(document.getElementById('elsttStylePreviewText')).top")

    # 2b. Verify Layer 1 & Layer 2 CapCut-calibrated TikTok Safe Zone overlay:
    #     Default CapCut Standard (bottom 14%, top 14%, right 14% starting at 42%) vs Shop (bottom 20%)
    tt_std_ratio = page.evaluate("""() => {
        const stg = document.getElementById('elsttCapcutStage');
        const bot = document.querySelector('#elsttTikTokOverlay .elstt-tt-danger-bottom');
        if (!stg || !bot) return 0;
        return Number((bot.getBoundingClientRect().height / stg.getBoundingClientRect().height).toFixed(3));
    }""")
    tt_right_top_ratio = page.evaluate("""() => {
        const stg = document.getElementById('elsttCapcutStage');
        const rt = document.querySelector('#elsttTikTokOverlay .elstt-tt-danger-right');
        if (!stg || !rt) return 0;
        const sr = stg.getBoundingClientRect();
        const rr = rt.getBoundingClientRect();
        return Number(((rr.top - sr.top) / sr.height).toFixed(3));
    }""")
    page.select_option("#elsttTikTokSafeMode", "tiktok_shop")
    page.wait_for_timeout(60)
    tt_shop_ratio = page.evaluate("""() => {
        const stg = document.getElementById('elsttCapcutStage');
        const bot = document.querySelector('#elsttTikTokOverlay .elstt-tt-danger-bottom');
        if (!stg || !bot) return 0;
        return Number((bot.getBoundingClientRect().height / stg.getBoundingClientRect().height).toFixed(3));
    }""")
    page.select_option("#elsttTikTokSafeMode", "tiktok_standard")
    page.wait_for_timeout(60)

    # Toggle safe zone overlay OFF then ON
    page.uncheck("#elsttTikTokSafeZone")
    page.wait_for_timeout(50)
    tt_overlay_hidden_when_off = not page.locator("#elsttTikTokOverlay").is_visible()
    page.check("#elsttTikTokSafeZone")
    page.wait_for_timeout(50)
    tt_overlay_visible_when_on = page.locator("#elsttTikTokOverlay").is_visible()

    # Move Y deep into TikTok Shop bottom danger zone (-38) -> live warning banner & danger outline!
    page.evaluate("() => window.SunnyElevenLabsStt.setStyleY(-38)")
    page.wait_for_timeout(80)
    pv_danger_state = page.evaluate("""() => ({
        bannerClass: document.getElementById('elsttPreviewSafetyBanner')?.className || '',
        bannerText: document.getElementById('elsttPreviewSafetyBanner')?.textContent || '',
        pvDanger: document.getElementById('elsttStylePreviewText')?.classList.contains('is-danger') || false,
        pvTopInline: document.getElementById('elsttStylePreviewText')?.style.top || '',
    })""")
    # Move Y into safe green zone (-10) -> green safe banner!
    page.evaluate("() => window.SunnyElevenLabsStt.setStyleY(-10)")
    page.wait_for_timeout(80)
    pv_safe_state = page.evaluate("""() => ({
        bannerClass: document.getElementById('elsttPreviewSafetyBanner')?.className || '',
        bannerText: document.getElementById('elsttPreviewSafetyBanner')?.textContent || '',
        pvDanger: document.getElementById('elsttStylePreviewText')?.classList.contains('is-danger') || false,
    })""")

    # Font size 8 -> 12 updates safe max chars hint dynamically, and width stays protected at 72%
    hint_size8 = page.text_content("#elsttSafeCharsHint") or ""
    page.fill("#elsttStyleSize", "12")
    page.dispatch_event("#elsttStyleSize", "input")
    page.wait_for_timeout(60)
    hint_size12 = page.text_content("#elsttSafeCharsHint") or ""
    page.fill("#elsttStyleSize", "8")
    page.dispatch_event("#elsttStyleSize", "input")
    page.wait_for_timeout(60)
    width_var_on = page.evaluate("() => document.getElementById('elsttCapcutStage')?.style.getPropertyValue('--elstt-max-w-pct') || ''")

    # Test DIAGONAL pointer-drag on #elsttCapcutStage:
    # Moving pointer both horizontally (+68px right) AND vertically (from 40% to 60% height)
    # MUST update Y smoothly while keeping X strictly locked at 0% (left: 50.00%, centered)!
    stg_box = page.locator("#elsttCapcutStage").bounding_box()
    page.mouse.move(stg_box["x"] + stg_box["width"] * 0.25, stg_box["y"] + stg_box["height"] * 0.40)
    page.mouse.down()
    page.mouse.move(stg_box["x"] + stg_box["width"] * 0.88, stg_box["y"] + stg_box["height"] * 0.60, steps=4)
    page.mouse.up()
    page.wait_for_timeout(60)
    drag_lock_audit = page.evaluate("""() => {
        const pv = document.getElementById('elsttStylePreviewText');
        const stg = document.getElementById('elsttCapcutStage');
        const cfgSt = window.SunnyElevenLabsStt.getFormConfig().style;
        const pvr = pv.getBoundingClientRect();
        const stgr = stg.getBoundingClientRect();
        return {
            yAfterDrag: cfgSt.y_percent,
            xAfterDrag: cfgSt.x_percent,
            boldDefault: cfgSt.bold,
            safeWidthDefault: cfgSt.safe_width_protect,
            leftInline: pv.style.left,
            centerXVar: stg.style.getPropertyValue('--elstt-center-x').trim(),
            centerOffsetPx: Math.abs((pvr.left + pvr.width / 2) - (stgr.left + stgr.width / 2)),
            metaCount: document.querySelectorAll('#elsttCapcutPreviewMeta').length,
        };
    }""")
    y_after_stage_drag = drag_lock_audit["yAfterDrag"]

    # Test full 5-parameter Shadow Tuner + <aura-toggle id="acElsttTogShadow"> + Reset button!
    page.fill("#elsttShadowColorHex", "ff3366")
    page.dispatch_event("#elsttShadowColorHex", "input")
    page.dispatch_event("#elsttShadowColorHex", "change")
    page.fill("#elsttShadowOpacity", "75")
    page.dispatch_event("#elsttShadowOpacity", "input")
    page.fill("#elsttShadowBlur", "42")
    page.dispatch_event("#elsttShadowBlur", "input")
    page.fill("#elsttShadowDistance", "18")
    page.dispatch_event("#elsttShadowDistance", "input")
    page.fill("#elsttShadowAngle", "60")
    page.dispatch_event("#elsttShadowAngle", "input")
    page.wait_for_timeout(60)
    shadow_custom_state = page.evaluate("""() => ({
        cfg: window.SunnyElevenLabsStt.getFormConfig().style,
        pickerVal: document.getElementById('elsttShadowColorPicker')?.value?.toUpperCase() || '',
        opRange: document.getElementById('elsttShadowOpacityRange')?.value || '',
        blurRange: document.getElementById('elsttShadowBlurRange')?.value || '',
        distRange: document.getElementById('elsttShadowDistanceRange')?.value || '',
        angRange: document.getElementById('elsttShadowAngleRange')?.value || '',
        pvTextShadow: getComputedStyle(document.getElementById('elsttStylePreviewText')).textShadow,
        auraTogShadowExists: !!document.getElementById('acElsttTogShadow'),
        auraTogSafeExists: !!document.getElementById('acElsttTogSafeZone'),
    })""")
    page.uncheck("#elsttShadowEnabled")
    page.wait_for_timeout(50)
    shadow_off_state = page.evaluate("""() => ({
        shadowFlag: window.SunnyElevenLabsStt.getFormConfig().style.shadow,
        fieldsetDisabled: !!document.getElementById('elsttShadowFieldset')?.disabled,
        fieldsetHidden: !!document.getElementById('elsttShadowFieldset')?.hidden,
        auraTogChecked: !!document.getElementById('acElsttTogShadow')?.checked,
        pvTextShadow: getComputedStyle(document.getElementById('elsttStylePreviewText')).textShadow,
    })""")
    page.click("#elsttShadowResetBtn")
    page.wait_for_timeout(60)
    shadow_reset_state = page.evaluate("""() => ({
        cfg: window.SunnyElevenLabsStt.getFormConfig().style,
        auraTogChecked: !!document.getElementById('acElsttTogShadow')?.checked,
        fieldsetDisabled: !!document.getElementById('elsttShadowFieldset')?.disabled,
        fieldsetHidden: !!document.getElementById('elsttShadowFieldset')?.hidden,
    })""")

    # Reset Y to safe -10 before timeline audit
    page.evaluate("() => window.SunnyElevenLabsStt.setStyleY(-10)")
    page.wait_for_timeout(60)

    out["tiktok_safe_layers_1_2"] = {
        "tt_shop_ratio": tt_shop_ratio,
        "tt_std_ratio": tt_std_ratio,
        "tt_right_top_ratio": tt_right_top_ratio,
        "tt_overlay_hidden_when_off": tt_overlay_hidden_when_off,
        "tt_overlay_visible_when_on": tt_overlay_visible_when_on,
        "pv_danger_state": pv_danger_state,
        "pv_safe_state": pv_safe_state,
        "hint_size8": hint_size8,
        "hint_size12": hint_size12,
        "width_var_on": width_var_on,
        "y_after_stage_drag": y_after_stage_drag,
        "drag_lock_audit": drag_lock_audit,
        "shadow_custom_state": shadow_custom_state,
        "shadow_off_state": shadow_off_state,
        "shadow_reset_state": shadow_reset_state,
    }

    out["preview_reactivity"] = {
        "pv_before": pv_before,
        "pv_no_gloss": pv_no_gloss,
        "pv_with_punct": pv_with_punct,
        "pv_words_num": pv_words_num,
        "pv_meta_removed": pv_meta_removed,
        "pv_cues_2line": pv_cues_2line,
        "pv_cues_1line": pv_cues_1line,
        "y_top_before": y_top_before,
        "y_top_after": y_top_after,
    }

    # 3. Verify Timeline replaces Sửa nhanh SRT: scan real synthetic draft -> load audio + existing SRT cues -> click cue -> dblclick -> pointer drag -> inline edit -> apply SRT -> verify sync with raw SRT
    out["timeline_default_visible"] = page.locator("#elsttTimelineView").is_visible()
    out["raw_hidden_by_default"] = not page.locator("#elsttRawSrtView").is_visible()

    # Set playback speed to 1.5x before loading draft audio to verify persistence across audio.load()
    page.select_option("#elsttSpeedSel", "1.5")

    # Verify removed Chọn tất cả / Chọn / Quét controls are absent and 1-click #elsttCapCutPcScanBtn is visible
    assert page.locator("#elsttCapCutPcScanBtn").is_visible()
    assert page.locator("#elsttSelectAllDraftsChk").count() == 0
    assert page.locator("#elsttFolderPathInput").count() == 0

    page.evaluate("(d) => window.SunnyElevenLabsStt.scanDraftFolder(d)", draft_dir)
    page.wait_for_selector("#elsttDraftList .elstt-draft-row", timeout=15000)
    page.click("#elsttDraftList .elstt-draft-row")
    page.wait_for_selector("#elsttTimelineCueBlocks .elstt-tl-cue-block", timeout=15000)
    page.wait_for_function(
        "() => { const a = document.getElementById('elsttAudioEl'); return !!a && a.src.includes('/api/editor/elevenlabs/preview-audio?token=') && a.readyState >= 1; }",
        timeout=15000,
    )
    playback_rate_after_load = page.evaluate("() => Number(document.getElementById('elsttAudioEl')?.playbackRate || 0)")
    page.select_option("#elsttSpeedSel", "1")

    # Click 2nd cue block on visual timeline -> monitor updates to 2nd caption
    page.locator('#elsttTimelineCueBlocks .elstt-tl-cue-block[data-cue-idx="1"]').click()
    page.wait_for_timeout(80)
    mon_after_click = page.text_content("#elsttMonitorText") or ""

    # Double-click 2nd cue block -> dblclick event must actually fire (DOM not destroyed on pointerdown)
    page.evaluate("() => { window.__elsttDbl = 0; document.getElementById('elsttTimelineStage').addEventListener('dblclick', () => { window.__elsttDbl++; }, true); }")
    page.locator('#elsttTimelineCueBlocks .elstt-tl-cue-block[data-cue-idx="1"]').dblclick()
    page.wait_for_timeout(100)
    dblclick_count = page.evaluate("() => window.__elsttDbl")
    page.evaluate("() => { const a = document.getElementById('elsttAudioEl'); if (a && !a.paused) a.pause(); }")

    # Pointer-drag cue #0 right handle aggressively past cue #1 start -> must clamp (no overlap!) & apply cleanly
    handle_r = page.locator('#elsttTimelineCueBlocks .elstt-tl-cue-block[data-cue-idx="0"] .elstt-tl-handle-r')
    hbox = handle_r.bounding_box()
    page.mouse.move(hbox["x"] + hbox["width"] / 2, hbox["y"] + hbox["height"] / 2)
    page.mouse.down()
    page.mouse.move(hbox["x"] + 260, hbox["y"] + hbox["height"] / 2, steps=6)
    page.mouse.up()
    page.wait_for_timeout(120)
    srt_after_drag = page.input_value("#elsttSrtEditor")

    # 3b. Verify Layer 3 & Layer 4 in Timeline: inline edit updates warn icon in-place, ALL CAPS VI visual-width parity,
    #     X=+40 position warning, profile-switch timeline marker refresh, and 1-tap Auto-Fit without touching Y
    first_ta = page.locator('#elsttCueList textarea[data-cue-text="0"]')
    first_ta.fill("MÀU ĐỎ ĐẬM ĐẸP MÊ MẨN ÔM ĐÃ QUÁ Ơ")
    page.wait_for_timeout(80)
    allcaps_js_danger = page.evaluate("""() => ({
        badgeClass: document.getElementById('elsttSafetyGateBadge')?.className || '',
        blkHasWarnIco: !!document.querySelector('#elsttTimelineCueBlocks .elstt-tl-cue-block[data-cue-idx="0"] .elstt-tl-cue-warn-ico'),
        blkDanger: document.querySelector('#elsttTimelineCueBlocks .elstt-tl-cue-block[data-cue-idx="0"]')?.classList.contains('is-danger') || false,
    })""")
    first_ta.fill("Đẹp lắm")
    page.wait_for_timeout(80)
    shortened_ico_removed = page.evaluate(
        "() => !document.querySelector('#elsttTimelineCueBlocks .elstt-tl-cue-block[data-cue-idx=\"0\"] .elstt-tl-cue-warn-ico')"
    )

    # Switch profile to multi_speaker_diarize (y=-38) -> timeline cue blocks immediately update to .is-warn!
    page.select_option("#elsttProfileSel", "multi_speaker_diarize")
    page.wait_for_timeout(200)
    profile_switch_blk_warn = page.evaluate(
        "() => document.querySelector('#elsttTimelineCueBlocks .elstt-tl-cue-block[data-cue-idx=\"0\"]')?.classList.contains('is-warn') || false"
    )
    page.select_option("#elsttProfileSel", "tiktok_vi_short")
    page.wait_for_timeout(200)
    page.evaluate("() => window.SunnyElevenLabsStt.setStyleY(-10)")
    page.wait_for_timeout(60)

    # Spy on /auto-fit and /resplit requests on demo_draft (hasWords=False + inline cue edits)
    autofit_requests = []
    resplit_requests_on_demo = []

    def _record_autofit(route):
        try:
            autofit_requests.append(json.loads(route.request.post_data or "{}"))
        except Exception:
            autofit_requests.append({})
        route.continue_()

    def _record_resplit_demo(route):
        try:
            resplit_requests_on_demo.append(json.loads(route.request.post_data or "{}"))
        except Exception:
            resplit_requests_on_demo.append({})
        route.continue_()

    page.route("**/api/editor/elevenlabs/auto-fit", _record_autofit)
    page.route("**/api/editor/elevenlabs/resplit", _record_resplit_demo)

    first_ta = page.locator('#elsttCueList textarea[data-cue-text="0"]')
    first_ta.fill("Nhẫn vàng 18K Sunny Gems độ cứng Mohs 9 chế tác riêng hôm nay đẹp xuất sắc luôn mấy chị ơi")
    page.wait_for_timeout(80)
    gate_before_fit = page.evaluate("""() => ({
        badgeClass: document.getElementById('elsttSafetyGateBadge')?.className || '',
        badgeText: document.getElementById('elsttSafetyGateBadge')?.textContent || '',
        rowDanger: document.querySelector('#elsttCueList .elstt-cue-row[data-cue-idx="0"]')?.classList.contains('is-danger') || false,
        blkDanger: document.querySelector('#elsttTimelineCueBlocks .elstt-tl-cue-block[data-cue-idx="0"]')?.classList.contains('is-danger') || false,
        blkHasWarnIco: !!document.querySelector('#elsttTimelineCueBlocks .elstt-tl-cue-block[data-cue-idx="0"] .elstt-tl-cue-warn-ico'),
        yBefore: window.SunnyElevenLabsStt.getStyleY(),
    })""")
    page.click("#elsttAutoFitSafeBtn")
    page.wait_for_function(
        "() => (document.getElementById('elsttSafetyGateBadge')?.className || '').includes('is-safe')",
        timeout=15000,
    )
    gate_after_fit = page.evaluate("""() => ({
        badgeClass: document.getElementById('elsttSafetyGateBadge')?.className || '',
        badgeText: document.getElementById('elsttSafetyGateBadge')?.textContent || '',
        yAfter: window.SunnyElevenLabsStt.getStyleY(),
        cueCount: document.querySelectorAll('#elsttCueList .elstt-cue-row').length,
        srtValue: document.getElementById('elsttSrtEditor')?.value || '',
    })""")
    # Verify branch (a): unified #elsttAutoFitSafeBtn called /auto-fit (prefer_words: false), NOT /resplit,
    # preserved edited text, and does NOT force #elsttPpBalancedWrap true when unchecked.
    page.uncheck("#elsttPpBalancedWrap")
    page.wait_for_timeout(40)
    with page.expect_response("**/api/editor/elevenlabs/auto-fit", timeout=15000):
        page.click("#elsttAutoFitSafeBtn")
    page.wait_for_function("() => !document.getElementById('elsttAutoFitSafeBtn')?.disabled", timeout=15000)
    page.wait_for_timeout(80)
    page.check("#elsttPpBalancedWrap")
    page.wait_for_timeout(40)
    page.unroute("**/api/editor/elevenlabs/auto-fit", _record_autofit)
    page.unroute("**/api/editor/elevenlabs/resplit", _record_resplit_demo)
    cue_text_joined = " ".join(
        line.strip()
        for line in gate_after_fit["srtValue"].splitlines()
        if line.strip() and "-->" not in line and not line.strip().isdigit()
    )
    autofit_branch_a = {
        "autofit_call_count": len(autofit_requests),
        "resplit_call_count": len(resplit_requests_on_demo),
        "first_prefer_words": autofit_requests[0].get("prefer_words") if autofit_requests else None,
        "first_balanced_wrap": (autofit_requests[0].get("post_process") or {}).get("balanced_two_line_wrap") if autofit_requests else None,
        "second_balanced_wrap_when_unchecked": (autofit_requests[1].get("post_process") or {}).get("balanced_two_line_wrap") if len(autofit_requests) > 1 else None,
        "edited_text_preserved": "Nhẫn vàng 18K Sunny Gems độ cứng Mohs 9" in cue_text_joined,
    }
    # Also test 1-line mode + priority Keyterms reconciliation via Auto-Fit (0 credit) right in Timeline!
    page.fill("#elsttKeytermsInput", "Nhẫn Bạc S925\nMoissanite\nSunny Gems")
    page.dispatch_event("#elsttKeytermsInput", "input")
    page.click("#elsttMaxLines_1")
    page.wait_for_timeout(80)
    first_ta = page.locator('#elsttCueList textarea[data-cue-text="0"]')
    first_ta.fill("Đeo nhẫn bạc s925 đá moisanit\ncủa sani gems đẹp lắm nha")
    page.wait_for_timeout(80)
    gate_1line_before = page.evaluate("""() => ({
        badgeClass: document.getElementById('elsttSafetyGateBadge')?.className || '',
        badgeText: document.getElementById('elsttSafetyGateBadge')?.textContent || '',
    })""")
    page.click("#elsttAutoFitSafeBtn")
    page.wait_for_function(
        "() => (document.getElementById('elsttSrtEditor')?.value || '').includes('Nhẫn Bạc S925') && (document.getElementById('elsttSafetyGateBadge')?.className || '').includes('is-safe')",
        timeout=15000,
    )
    gate_1line_after = page.evaluate("""() => ({
        badgeClass: document.getElementById('elsttSafetyGateBadge')?.className || '',
        srtValue: document.getElementById('elsttSrtEditor')?.value || '',
        maxCueLines: Math.max(...Array.from(document.querySelectorAll('#elsttCueList textarea[data-cue-text]')).map((el) => (el.value || '').split('\\n').filter(Boolean).length)),
    })""")
    page.click("#elsttMaxLines_2")
    page.fill("#elsttKeytermsInput", "")
    page.dispatch_event("#elsttKeytermsInput", "input")
    page.wait_for_timeout(80)

    # Verify font-size=16 safe char limit parity between Card 2 hint and Card 4 safety gate
    # AND strict 1-line preview under max_lines=1 + large font size=16!
    page.fill("#elsttStyleSize", "16")
    page.dispatch_event("#elsttStyleSize", "input")
    page.wait_for_timeout(80)
    size16_before = page.text_content("#elsttSafetyGateBadge") or ""
    page.click("#elsttAutoFitSafeBtn")
    page.wait_for_function(
        "() => (document.getElementById('elsttSafetyGateBadge')?.className || '').includes('is-safe') && (document.getElementById('elsttSafetyGateBadge')?.textContent || '').includes('16kt')",
        timeout=15000,
    )
    size16_parity = page.evaluate("""() => ({
        hintText: document.getElementById('elsttSafeCharsHint')?.textContent || '',
        gateText: document.getElementById('elsttSafetyGateBadge')?.textContent || '',
    })""")
    size16_parity["beforeText"] = size16_before
    page.click("#elsttMaxLines_1")
    page.wait_for_timeout(80)
    pv_1line_speaker_lines = page.evaluate(
        "() => (document.getElementById('elsttStylePreviewText')?.textContent || '').split('\\n').filter(Boolean).length"
    )
    page.fill("#elsttStyleSize", "8")
    page.dispatch_event("#elsttStyleSize", "input")
    page.click("#elsttMaxLines_2")
    page.wait_for_timeout(60)

    out["tiktok_safety_gate_l4"] = {
        "allcaps_js_danger": allcaps_js_danger,
        "shortened_ico_removed": shortened_ico_removed,
        "profile_switch_blk_warn": profile_switch_blk_warn,
        "before": gate_before_fit,
        "after": gate_after_fit,
        "autofit_branch_a": autofit_branch_a,
        "gate_1line_before": gate_1line_before,
        "gate_1line_after": gate_1line_after,
        "size16_parity": size16_parity,
        "pv_1line_speaker_lines": pv_1line_speaker_lines,
    }

    # Re-restore 2 clean cues for existing timeline audit assertions
    page.click("#elsttViewTab_raw")
    page.wait_for_timeout(60)
    page.fill("#elsttSrtEditor", "1\n00:00:00,000 --> 00:00:01,000\nPhụ đề đối chiếu đã sửa\n\n2\n00:00:01,000 --> 00:00:02,000\nPhụ đề cũ 2\n")
    page.dispatch_event("#elsttSrtEditor", "input")
    page.wait_for_timeout(60)
    page.click("#elsttViewTab_timeline")
    page.wait_for_timeout(80)
    block0_txt = page.text_content('#elsttTimelineCueBlocks .elstt-tl-cue-block[data-cue-idx="0"] .elstt-tl-cue-txt') or ""

    # Click Apply SRT after drag + inline edit -> must succeed with 0 HTTP errors!
    page.click("#elsttApplySrtBtn")
    page.wait_for_selector("#elsttResultPaths:not([hidden])", timeout=15000)
    result_pills_text = page.text_content("#elsttResultPills") or ""

    # Switch to Raw SRT view -> #elsttSrtEditor visible and synced!
    page.click("#elsttViewTab_raw")
    page.wait_for_timeout(80)
    raw_visible_after_toggle = page.locator("#elsttSrtEditor").is_visible()
    raw_value = page.input_value("#elsttSrtEditor")
    page.click("#elsttViewTab_timeline")
    page.wait_for_timeout(80)

    out["timeline_audit"] = {
        "cue_block_count": page.locator("#elsttTimelineCueBlocks .elstt-tl-cue-block").count(),
        "cue_row_count": page.locator("#elsttCueList .elstt-cue-row").count(),
        "audio_duration": page.evaluate("() => Number(document.getElementById('elsttAudioEl')?.duration || 0)"),
        "playback_rate_after_load": playback_rate_after_load,
        "mon_after_click": mon_after_click,
        "dblclick_count": dblclick_count,
        "srt_after_drag": srt_after_drag,
        "block0_txt": block0_txt,
        "raw_visible_after_toggle": raw_visible_after_toggle,
        "raw_synced": "Phụ đề đối chiếu đã sửa" in raw_value,
        "result_pills_text": result_pills_text,
    }

    # 3c. Verify Enter key in #elsttFolderPathInput + unified #elsttAutoFitSafeBtn branch (b):
    #     has_cached_words=True & srtEditedByDraft[words_draft_dir]=False (including total===0 recovery)
    #     enables #elsttAutoFitSafeBtn and calls /resplit (prefer_words: true) respecting #elsttPpBalancedWrap;
    #     subsequent inline edit flips srtEditedByDraft[words_draft_dir]=True -> calls /auto-fit (prefer_words: false).
    scan_requests_enter = []
    resplit_calls_b = []
    autofit_calls_b = []

    def _words_scan_route(route):
        try:
            req_json = json.loads(route.request.post_data or "{}")
        except Exception:
            req_json = {}
        if str(req_json.get("folder_path") or "").rstrip("\\/").lower() == words_draft_dir.rstrip("\\/").lower():
            scan_requests_enter.append(req_json)
            resp = route.fetch()
            payload = resp.json()
            for d in (payload.get("drafts") or []):
                d["has_cached_words"] = True
                d["cached_words_key"] = "ck_pw_words_demo"
            route.fulfill(status=200, content_type="application/json", body=json.dumps(payload))
        else:
            route.continue_()

    def _words_inspect_route(route):
        try:
            req_json = json.loads(route.request.post_data or "{}")
        except Exception:
            req_json = {}
        target = str(req_json.get("draft_path") or req_json.get("draft_dir") or "").rstrip("\\/").lower()
        if target == words_draft_dir.rstrip("\\/").lower():
            resp = route.fetch()
            payload = resp.json()
            if isinstance(payload.get("draft"), dict):
                payload["draft"]["has_cached_words"] = True
                payload["draft"]["cached_words_key"] = "ck_pw_words_demo"
                payload["draft"]["existing_srt_text"] = ""
            route.fulfill(status=200, content_type="application/json", body=json.dumps(payload))
        else:
            route.continue_()

    def _words_resplit_route(route):
        req_json = json.loads(route.request.post_data or "{}")
        resplit_calls_b.append(req_json)
        recovered_srt = (
            "1\n00:00:00,000 --> 00:00:01,500\nCâu một từ words\n\n"
            "2\n00:00:01,500 --> 00:00:03,000\nCâu hai từ words\n"
        )
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({
                "ok": True,
                "source": "cached_words",
                "cache_key": "ck_pw_words_demo",
                "has_cached_words": True,
                "max_lines": 2,
                "effective_max_chars_per_line": 31,
                "cue_count": 2,
                "srt_text": recovered_srt,
                "stats": {"keyterms_applied_cues": 0},
                "message": "Đã chia lại 2 câu từ words[] cache (0 credit).",
            }),
        )

    def _words_autofit_route(route):
        req_json = json.loads(route.request.post_data or "{}")
        autofit_calls_b.append(req_json)
        route.continue_()

    page.route("**/api/editor/elevenlabs/drafts/scan", _words_scan_route)
    page.route("**/api/editor/elevenlabs/drafts/inspect", _words_inspect_route)
    page.route("**/api/editor/elevenlabs/resplit", _words_resplit_route)
    page.route("**/api/editor/elevenlabs/auto-fit", _words_autofit_route)

    # Click 1-click #elsttCapCutPcScanBtn (intercepted by _words_scan_route) or scanDraftFolder
    page.evaluate("(d) => window.SunnyElevenLabsStt.scanDraftFolder(d)", words_draft_dir)
    page.wait_for_function(
        "(name) => (document.getElementById('elsttDraftList')?.textContent || '').includes(name)",
        arg="Words Recovery Draft",
        timeout=15000,
    )
    page.click("#elsttDraftList .elstt-draft-row")
    page.wait_for_function(
        "(d) => document.getElementById('elsttResultDraftSel')?.value === d",
        arg=words_draft_dir,
        timeout=15000,
    )
    page.wait_for_timeout(120)

    words_before_recovery = {
        "cueCount": page.locator("#elsttCueList .elstt-cue-row").count(),
        "autoFitDisabled": page.is_disabled("#elsttAutoFitSafeBtn"),
        "badgeText": (page.text_content("#elsttSafetyGateBadge") or "").strip(),
    }
    page.uncheck("#elsttPpBalancedWrap")
    page.wait_for_timeout(40)
    page.click("#elsttAutoFitSafeBtn")
    page.wait_for_function(
        "() => document.querySelectorAll('#elsttCueList .elstt-cue-row').length === 2",
        timeout=15000,
    )
    page.wait_for_timeout(80)
    page.check("#elsttPpBalancedWrap")
    page.wait_for_timeout(40)

    # Inline edit cue 0 -> marks words_draft edited -> next #elsttAutoFitSafeBtn click calls /auto-fit
    page.locator('#elsttCueList textarea[data-cue-text="0"]').fill("Câu một đã sửa tay")
    page.wait_for_timeout(60)
    with page.expect_response("**/api/editor/elevenlabs/auto-fit", timeout=15000):
        page.click("#elsttAutoFitSafeBtn")
    page.wait_for_function(
        "() => !document.getElementById('elsttAutoFitSafeBtn')?.disabled",
        timeout=15000,
    )
    page.wait_for_timeout(80)
    srt_after_words_edit = page.input_value("#elsttSrtEditor")

    page.unroute("**/api/editor/elevenlabs/drafts/scan", _words_scan_route)
    page.unroute("**/api/editor/elevenlabs/drafts/inspect", _words_inspect_route)
    page.unroute("**/api/editor/elevenlabs/resplit", _words_resplit_route)
    page.unroute("**/api/editor/elevenlabs/auto-fit", _words_autofit_route)

    # 3c. Verify 2-Tab Explicit CapCut Track Lane Selector (🎵 Chọn track Audio | 🎬 Chọn track Video)
    lane_run_payloads = []
    fake_vd1_dir = words_draft_dir + "_vd1"
    fake_vd2_dir = words_draft_dir + "_vd2"
    fake_vd1_draft = {
        "draft_dir": fake_vd1_dir,
        "draft_name": "Vấn đề 1 Lane Test",
        "duration_s": 58.0,
        "audio_track_count": 2,
        "audible_audio_track_count": 2,
        "video_track_count": 3,
        "audible_video_track_count": 2,
        "text_track_count": 0,
        "tracks": [
            {
                "track_id": "aud_1",
                "type": "audio",
                "lane_index": 1,
                "lane_label": "Audio 1",
                "status_label": "Có tiếng · 21 đoạn",
                "audible_segment_count": 21,
                "segment_count": 21,
                "total_duration_s": 57.6,
                "span_start_s": 0.0,
                "span_end_s": 57.7,
                "avg_volume": 1.0,
                "spans": [[0.0, 57.7]],
                "muted_spans": [],
                "sample_materials": ["may_do_moi (1).mp3"],
            },
            {
                "track_id": "aud_2",
                "type": "audio",
                "lane_index": 2,
                "lane_label": "Audio 2 · BGM",
                "status_label": "Có tiếng · 1 đoạn",
                "audible_segment_count": 1,
                "segment_count": 1,
                "total_duration_s": 58.0,
                "span_start_s": 0.0,
                "span_end_s": 58.0,
                "avg_volume": 0.2,
                "spans": [[0.0, 58.0]],
                "muted_spans": [],
                "sample_materials": ["bgm_chill.mp3"],
            },
            {
                "track_id": "vid_1",
                "type": "video",
                "is_main_video": True,
                "lane_index": 1,
                "lane_label": "Video 1 · Track chính",
                "status_label": "Có tiếng 1/24 đoạn",
                "audible_segment_count": 1,
                "segment_count": 24,
                "total_duration_s": 1.5,
                "span_start_s": 0.0,
                "span_end_s": 1.5,
                "avg_volume": 1.0,
                "spans": [[0.0, 1.5]],
                "muted_spans": [[1.5, 57.6]],
                "sample_materials": ["IMG_9217.MOV"],
            },
            {
                "track_id": "vid_2",
                "type": "video",
                "is_main_video": False,
                "lane_index": 2,
                "lane_label": "Video 2 · Lớp phủ 1",
                "status_label": "Có tiếng · 3 đoạn",
                "audible_segment_count": 3,
                "segment_count": 3,
                "total_duration_s": 18.4,
                "span_start_s": 4.0,
                "span_end_s": 28.0,
                "avg_volume": 1.0,
                "spans": [[4.0, 12.0], [18.0, 28.0]],
                "muted_spans": [],
                "sample_materials": ["0012_QT_IMG_4430.MOV"],
            },
            {
                "track_id": "vid_3_muted",
                "type": "video",
                "is_main_video": False,
                "lane_index": 3,
                "lane_label": "Video 3 · Lớp phủ 2",
                "status_label": "Không có tiếng / -60dB",
                "audible_segment_count": 0,
                "segment_count": 2,
                "total_duration_s": 0.0,
                "span_start_s": 0.0,
                "span_end_s": 20.0,
                "avg_volume": 0.0,
                "spans": [],
                "muted_spans": [[0.0, 20.0]],
                "sample_materials": ["broll_silent.mp4"],
            },
        ],
    }
    fake_vd2_draft = {
        "draft_dir": fake_vd2_dir,
        "draft_name": "Vấn đề 2 Video Only",
        "duration_s": 29.1,
        "audio_track_count": 0,
        "audible_audio_track_count": 0,
        "video_track_count": 2,
        "audible_video_track_count": 2,
        "text_track_count": 4,
        "tracks": [
            {
                "track_id": "vd2_v1",
                "type": "video",
                "is_main_video": True,
                "lane_index": 1,
                "lane_label": "Video 1 · Track chính",
                "status_label": "Có tiếng · 15 đoạn",
                "audible_segment_count": 15,
                "segment_count": 15,
                "total_duration_s": 25.8,
                "span_start_s": 0.0,
                "span_end_s": 25.8,
                "avg_volume": 1.0,
                "spans": [[0.0, 25.8]],
                "muted_spans": [],
                "sample_materials": ["0047_QT_IMG_4515.MOV"],
            },
            {
                "track_id": "vd2_v2",
                "type": "video",
                "is_main_video": False,
                "lane_index": 2,
                "lane_label": "Video 2 · Lớp phủ 1",
                "status_label": "Có tiếng · 5 đoạn",
                "audible_segment_count": 5,
                "segment_count": 5,
                "total_duration_s": 19.5,
                "span_start_s": 0.8,
                "span_end_s": 26.6,
                "avg_volume": 1.0,
                "spans": [[0.8, 26.6]],
                "muted_spans": [],
                "sample_materials": ["0050_QT_IMG_4506.MOV"],
            },
        ],
    }

    def _lane_scan_route(route):
        req_json = json.loads(route.request.post_data or "{}")
        folder = req_json.get("folder_path", "")
        chosen = fake_vd2_draft if folder == fake_vd2_dir else fake_vd1_draft
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"ok": True, "folder_path": folder, "count": 1, "drafts": [chosen]}),
        )

    def _lane_preview_route(route):
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"ok": True, "audio_url": "", "duration_s": 10.0, "peaks": [0.2] * 32}),
        )

    def _lane_run_route(route):
        lane_run_payloads.append(json.loads(route.request.post_data or "{}"))
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(
                {
                    "ok": True,
                    "job": {
                        "job_id": "job_lane_mock",
                        "status": "done",
                        "total": 1,
                        "completed": 1,
                        "failed": 0,
                        "current_message": "Hoàn tất!",
                        "items": [],
                    },
                }
            ),
        )

    def _lane_job_route(route):
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(
                {
                    "ok": True,
                    "job": {
                        "job_id": "job_lane_mock",
                        "status": "done",
                        "total": 1,
                        "completed": 1,
                        "failed": 0,
                        "current_message": "Hoàn tất!",
                        "items": [],
                    },
                }
            ),
        )

    page.route("**/api/editor/elevenlabs/drafts/scan", _lane_scan_route)
    page.route("**/api/editor/elevenlabs/drafts/preview-audio", _lane_preview_route)
    page.route("**/api/editor/elevenlabs/run", _lane_run_route)
    page.route("**/api/editor/elevenlabs/job*", _lane_job_route)

    page.evaluate("() => window.SunnyElevenLabsStt.setAudioMode('audio_tracks')")
    page.evaluate("(d) => window.SunnyElevenLabsStt.scanDraftFolder(d)", fake_vd1_dir)
    page.wait_for_function(
        "() => (document.getElementById('elsttDraftList')?.textContent || '').includes('Vấn đề 1 Lane Test')",
        timeout=10000,
    )
    vd1_audio_tab_state = page.evaluate("""() => ({
        mode: window.SunnyElevenLabsStt.getFormConfig().audio_export.mode,
        laneCount: document.querySelectorAll('#elsttTrackList .elstt-track-row').length,
        stripCount: document.querySelectorAll('#elsttTrackList .elstt-lane-strip').length,
        checkedIds: Array.from(document.querySelectorAll('#elsttTrackList input.elstt-trk-chk:checked')).map((el) => el.dataset.trackId),
    })""")

    # Switch to 🎬 Chọn track Video tab and explicitly pick Video 2 instead of Video 1
    page.evaluate("() => window.SunnyElevenLabsStt.setAudioMode('video_tracks')")
    page.wait_for_timeout(60)
    vd1_video_tab_before = page.evaluate("""() => ({
        mode: window.SunnyElevenLabsStt.getFormConfig().audio_export.mode,
        laneCount: document.querySelectorAll('#elsttTrackList .elstt-track-row').length,
        disabledCount: document.querySelectorAll('#elsttTrackList input.elstt-trk-chk:disabled').length,
        checkedIds: Array.from(document.querySelectorAll('#elsttTrackList input.elstt-trk-chk:checked')).map((el) => el.dataset.trackId),
    })""")
    page.uncheck('#elsttTrackList input.elstt-trk-chk[data-track-id="vid_1"]')
    page.check('#elsttTrackList input.elstt-trk-chk[data-track-id="vid_2"]')
    page.wait_for_timeout(60)
    page.click("#elsttRunBtn")
    page.wait_for_function("() => (window.__acRunSealFx?.getState?.()?.blastCount || 0) >= 1", timeout=3000)
    run_seal_state = page.evaluate("() => window.__acRunSealFx?.getState?.() || {}")

    # Now scan Vấn đề 2 (0 Audio tracks, 2 Video tracks) while starting from audio_tracks -> auto-switches to video_tracks!
    page.evaluate("() => window.SunnyElevenLabsStt.setAudioMode('audio_tracks')")
    page.evaluate("(d) => window.SunnyElevenLabsStt.scanDraftFolder(d)", fake_vd2_dir)
    page.wait_for_function(
        "() => (document.getElementById('elsttDraftList')?.textContent || '').includes('Vấn đề 2 Video Only')",
        timeout=10000,
    )
    vd2_auto_video_state = page.evaluate("""() => ({
        mode: window.SunnyElevenLabsStt.getFormConfig().audio_export.mode,
        laneCount: document.querySelectorAll('#elsttTrackList .elstt-track-row').length,
        checkedIds: Array.from(document.querySelectorAll('#elsttTrackList input.elstt-trk-chk:checked')).map((el) => el.dataset.trackId),
    })""")

    out["track_lane_tabs_audit"] = {
        "vd1_audio_tab": vd1_audio_tab_state,
        "vd1_video_tab": vd1_video_tab_before,
        "run_calls": len(lane_run_payloads),
        "run_audio_export": lane_run_payloads[0].get("audio_export") if lane_run_payloads else {},
        "vd2_auto_video": vd2_auto_video_state,
        "run_seal_state": run_seal_state,
    }

    page.unroute("**/api/editor/elevenlabs/drafts/scan", _lane_scan_route)
    page.unroute("**/api/editor/elevenlabs/drafts/preview-audio", _lane_preview_route)
    page.unroute("**/api/editor/elevenlabs/run", _lane_run_route)
    page.unroute("**/api/editor/elevenlabs/job*", _lane_job_route)

    out["words_recovery_branch_b"] = {
        "enter_triggered_scan": len(scan_requests_enter) >= 1,
        "before_recovery": words_before_recovery,
        "resplit_calls_count": len(resplit_calls_b),
        "resplit_prefer_words": resplit_calls_b[0].get("prefer_words") if resplit_calls_b else None,
        "resplit_balanced_wrap": (resplit_calls_b[0].get("post_process") or {}).get("balanced_two_line_wrap") if resplit_calls_b else None,
        "autofit_calls_count": len(autofit_calls_b),
        "autofit_prefer_words": autofit_calls_b[0].get("prefer_words") if autofit_calls_b else None,
        "edited_text_preserved": "Câu một đã sửa tay" in srt_after_words_edit,
    }

    # Check sticky lane tag on horizontal timeline zoom & scroll + narrow 480px viewport with batch progress
    for _ in range(4):
        page.click("#elsttZoomInBtn")
    page.wait_for_timeout(120)
    out["sticky_lane_tag_audit"] = page.evaluate("""() => {
        const vp = document.getElementById('elsttTimelineViewport');
        const stg = document.getElementById('elsttTimelineStage');
        const tag = document.querySelector('#elsttWaveLane .elstt-tl-lane-tag');
        if (!vp || !stg || !tag) return null;
        const origW = stg.style.width;
        if (vp.scrollWidth <= vp.clientWidth + 200) {
            stg.style.width = `${vp.clientWidth + 1200}px`;
        }
        vp.scrollLeft = 600;
        const relLeft = Math.round(tag.getBoundingClientRect().left - vp.getBoundingClientRect().left);
        vp.scrollLeft = 0;
        stg.style.width = origW;
        return { relLeft };
    }""")

    # Check 1280px laptop and 480px narrow viewports (with unhidden batch progress box & long draft names)
    page.evaluate("""() => {
        const pb = document.getElementById('elsttProgressBox');
        const items = document.getElementById('elsttJobItems');
        if (pb) pb.hidden = false;
        if (items) {
            items.innerHTML = '<div class="elstt-job-item-row"><span class="elstt-job-item-name">⏳ <b>Draft_Super_Long_Name_Jewelry_Collection_2026_Final_Export_Without_Spaces</b></span><span class="elstt-job-item-status">Đang xử lý Scribe v3…</span></div>';
        }
    }""")
    page.set_viewport_size({"width": 1280, "height": 800})
    page.wait_for_timeout(120)
    out["aura_overflow_1280"] = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    page.set_viewport_size({"width": 480, "height": 900})
    page.wait_for_timeout(120)
    out["aura_narrow_480"] = page.evaluate("""() => {
        const ws = document.getElementById('elevenLabsSttWorkspace');
        const stg = document.getElementById('elsttCapcutStage');
        const clipped = [];
        if (ws) {
            const maxR = window.innerWidth + 1;
            ws.querySelectorAll('*').forEach((el) => {
                if (el.closest('#elsttTimelineStage')) return;
                const r = el.getBoundingClientRect();
                if (r.width > 0 && r.right > maxR) clipped.push(el.id || el.className || el.tagName);
            });
        }
        const stgR = stg?.getBoundingClientRect();
        return {
            docOverflow: document.documentElement.scrollWidth - window.innerWidth,
            clippedCount: clipped.length,
            clippedSample: clipped.slice(0, 5),
            stageRatio: stgR && stgR.height ? Number((stgR.width / stgR.height).toFixed(4)) : 0,
        };
    }""")
    page.evaluate("""() => {
        const pb = document.getElementById('elsttProgressBox');
        if (pb) pb.hidden = true;
    }""")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.wait_for_timeout(120)

    # Switch to Atelier backup theme and verify 3-tab bar + single-column SRT workspace + timeline stay visible & zero overflow
    page.evaluate("() => window.SunnyAuraClash?.setUiTheme?.('atelier')")
    page.wait_for_timeout(200)
    out["atelier_theme"] = page.get_attribute("body", "data-theme")
    out["atelier_overflow"] = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    out["atelier_ws_visible"] = page.locator("#elevenLabsSttWorkspace").is_visible()
    out["atelier_timeline_visible"] = page.locator("#elsttTimelineView").is_visible()
    out["atelier_preview_visible"] = page.locator("#elsttCapcutPreviewBox").is_visible()
    out["atelier_stacked_order"] = page.evaluate("""() => {
        const ws = document.getElementById('elevenLabsSttWorkspace');
        const ids = ['elsttDraftCard', 'elsttMergedConfigCard', 'elsttRunCard', 'elsttTimelineCard'];
        const rects = ids.map((id) => document.getElementById(id)?.getBoundingClientRect());
        const wsRect = ws?.getBoundingClientRect();
        return !!wsRect
            && rects.every((r) => r && r.width >= wsRect.width - 12)
            && rects[0].bottom <= rects[1].top + 1
            && rects[1].bottom <= rects[2].top + 1
            && rects[2].bottom <= rects[3].top + 1;
    }""")
    out["atelier_3_tabs_visible"] = (
        page.locator("#modeTab_create").is_visible()
        and page.locator("#modeTab_timeline").is_visible()
        and page.locator("#modeTab_srt").is_visible()
    )

    # Save a custom Profile with 1 dòng + Keyterms, switch away & back, and reload page to verify persistence!
    page.click("#elsttMaxLines_1")
    page.fill("#elsttKeytermsInput", "Sunny Gems\nNhẫn Bạc S925")
    page.dispatch_event("#elsttKeytermsInput", "input")
    page.evaluate("() => { window.prompt = () => 'Kênh 1 Dòng E2E'; }")
    page.click('#elevenLabsSttWorkspace button[title="Tạo Profile mới"]')
    page.wait_for_function(
        "() => Array.from(document.getElementById('elsttProfileSel')?.options || []).some(o => o.textContent.includes('Kênh 1 Dòng E2E'))",
        timeout=10000,
    )
    saved_pid = page.input_value("#elsttProfileSel")
    page.select_option("#elsttProfileSel", "review_vi_standard")
    page.wait_for_timeout(180)
    ml_on_other_prof = page.get_attribute("#elsttMaxLines_2", "aria-checked")
    page.select_option("#elsttProfileSel", saved_pid)
    page.wait_for_timeout(180)
    ml_after_switch_back = page.get_attribute("#elsttMaxLines_1", "aria-checked")

    # Full page reload & re-open Tab 3 -> active custom 1-line profile & Keyterms persist!
    page.reload(wait_until="load", timeout=30000)
    page.wait_for_selector("#modeTab_srt", timeout=15000)
    page.click("#modeTab_srt")
    page.wait_for_selector("#modePane_srt:not([hidden]) #elevenLabsSttWorkspace", timeout=10000)
    page.wait_for_function("() => (document.getElementById('elsttProfileSel')?.options?.length || 0) >= 4", timeout=10000)
    out["profile_1line_persistence"] = page.evaluate("""() => ({
        activePid: document.getElementById('elsttProfileSel')?.value || '',
        btn1Checked: document.getElementById('elsttMaxLines_1')?.getAttribute('aria-checked') || '',
        balancedDisabled: !!document.getElementById('elsttPpBalancedWrap')?.disabled,
        keytermsValue: document.getElementById('elsttKeytermsInput')?.value || '',
    })""")
    out["profile_1line_persistence"]["saved_pid"] = saved_pid
    out["profile_1line_persistence"]["ml_on_other_prof"] = ml_on_other_prof
    out["profile_1line_persistence"]["ml_after_switch_back"] = ml_after_switch_back

    # Return to Tab 1 directly via mode bar and verify all 3 mode tabs remain intact
    page.click("#modeTab_create")
    page.wait_for_selector("#modePane_create:not([hidden])", timeout=10000)
    out["returned_to_studio"] = (
        page.locator("#modeTab_create").is_visible()
        and page.locator("#modeTab_timeline").is_visible()
        and page.locator("#modeTab_srt").is_visible()
    )

    b.close()

print(json.dumps(out, ensure_ascii=False))
'''
                pw_script_file = tmp_dir / "_run_elstt_pw.py"
                pw_script_file.write_text(script, encoding="utf-8")
                proc = subprocess.run(
                    [pw_python, str(pw_script_file), harness.base_url, str(demo_draft), str(words_draft)],
                    capture_output=True,
                    text=True,
                    timeout=110,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"Playwright failed: {proc.stderr}\n{proc.stdout}")
                data = json.loads(proc.stdout.strip().splitlines()[-1])
                self.assertEqual(data["errors"], [], f"Browser errors: {data['errors']}")
                self.assertTrue(data["no_top_nav_tab"])
                self.assertIn("Tạo srt", data["ac_tabs_attr"])
                self.assertEqual(data["aura_theme"], "aura-clash")
                self.assertLessEqual(data["aura_overflow"], 2)
                self.assertLessEqual(data["aura_overflow_1280"], 2)
                self.assertGreaterEqual(data["profile_count"], 3)
                self.assertTrue(
                    any(
                        k in name.lower()
                        for name in data["font_options_sample"]
                        for k in ("montserrat", "inter", "roboto", "arial", "poppins", "lato", "nunito", "anton", "bebas")
                    ),
                    f"Unexpected font options in UI dropdown: {data['font_options_sample']}",
                )
                fa = data["font_dropdown_audit"]
                self.assertGreaterEqual(fa["groupCount"], 1, fa)
                self.assertFalse(fa["hasNone"], fa)
                self.assertGreaterEqual(fa["capcutCount"], 80, fa)
                self.assertEqual(fa["capcutCount"], fa["capcutUnique"], f"Duplicate CapCut fonts in UI dropdown: {fa}")
                self.assertTrue(data["has_key_input"])
                cta = data["credit_topbar_audit"]
                self.assertTrue(cta["pillVisible"], cta)
                self.assertTrue(cta["refreshBtnVisible"], cta)
                self.assertIn("Kiểm tra", cta["checkBtnText"], cta)
                self.assertTrue(cta["quotaHiddenInitially"], cta)
                asc = data["aura_srt_components"]
                self.assertTrue(asc["hasRadio"], asc)
                self.assertTrue(asc["radioVisible"], asc)
                self.assertEqual(asc["radioOptionCount"], 2, asc)
                self.assertTrue(asc["singleRowRadio"], asc)
                self.assertTrue(asc["nativeAudioBarHiddenInAura"], asc)
                self.assertTrue(asc["hasMeter"], asc)
                tla = data["track_lane_tabs_audit"]
                self.assertEqual(tla["vd1_audio_tab"]["mode"], "audio_tracks", tla)
                self.assertEqual(tla["vd1_audio_tab"]["laneCount"], 2, tla)
                self.assertEqual(tla["vd1_audio_tab"]["stripCount"], 2, tla)
                self.assertEqual(tla["vd1_audio_tab"]["checkedIds"], ["aud_1"], tla)
                self.assertEqual(tla["vd1_video_tab"]["mode"], "video_tracks", tla)
                self.assertEqual(tla["vd1_video_tab"]["laneCount"], 3, tla)
                self.assertEqual(tla["vd1_video_tab"]["disabledCount"], 1, tla)
                self.assertEqual(tla["vd1_video_tab"]["checkedIds"], ["vid_1"], tla)
                self.assertEqual(tla["run_calls"], 1, tla)
                self.assertGreaterEqual(tla["run_seal_state"].get("blastCount", 0), 1, tla)
                self.assertTrue(tla["run_seal_state"].get("auraReady"), tla)
                self.assertEqual(tla["run_audio_export"]["mode"], "video_tracks", tla)
                self.assertIn(["vid_2"], list(tla["run_audio_export"]["selected_track_ids_by_draft"].values()), tla)
                self.assertEqual(tla["vd2_auto_video"]["mode"], "video_tracks", tla)
                self.assertEqual(tla["vd2_auto_video"]["laneCount"], 2, tla)
                self.assertEqual(tla["vd2_auto_video"]["checkedIds"], ["vd2_v1"], tla)
                self.assertTrue(data["has_run_btn"])
                self.assertEqual(data["model_default"], "scribe_v3")
                for sel, cnt in data["removed_consolidated_selectors"].items():
                    self.assertEqual(cnt, 0, f"Removed/merged selector still present: {sel}")
                chip_row = data["consolidated_chip_row"]
                self.assertEqual(chip_row["count"], 4, f"Expected 4 consolidated chips, got: {chip_row}")
                self.assertEqual(
                    chip_row["inputIds"],
                    [
                        "elsttPpGlossary",
                        "elsttPpStripPunct",
                        "elsttPpSmartViSplit",
                        "elsttPpBalancedWrap",
                    ],
                )
                sc_init = data["simplified_copy_initial"]
                self.assertIn("Audio", sc_init["loadAudioText"])
                self.assertNotIn("Nghe Draft", sc_init["loadAudioText"])
                self.assertIn("Chia lại & căn an toàn", sc_init["autoFitText"])
                self.assertEqual(sc_init["safetyGateIdleText"], "🛡️ Chưa có câu SRT")
                self.assertEqual(sc_init["monitorIdleText"], "Chọn Draft để nghe & đối chiếu")
                self.assertEqual(sc_init["resultSelPlaceholder"], "(Chọn Draft để nghe & xem SRT)")
                self.assertIn("Chưa có câu SRT", sc_init["cueListEmptyText"])
                self.assertEqual(sc_init["srtEditorPlaceholder"], "Nội dung SRT...")
                self.assertEqual(sc_init["draftListEmptyText"], "Chưa có Draft")
                for state_name in ("default", "unchecked", "rechecked"):
                    pp = data["unified_post_process_mappings"][state_name]
                    self.assertIsNotNone(pp, state_name)
                    self.assertEqual(pp["auto_include_glossary_keyterms"], pp["apply_sunny_glossary"], state_name)
                    self.assertEqual(pp["clean_inner_punctuation"], pp["strip_trailing_punctuation"], state_name)
                    self.assertEqual(pp["snap_short_gaps"], pp["smart_vi_split"], state_name)
                    self.assertEqual(pp["collapse_colloquial_repeats"], pp["smart_vi_split"], state_name)
                pp_off = data["unified_post_process_mappings"]["unchecked"]
                self.assertFalse(pp_off["apply_sunny_glossary"])
                self.assertFalse(pp_off["strip_trailing_punctuation"])
                self.assertFalse(pp_off["smart_vi_split"])
                self.assertTrue(data["v3_opts_exist"])
                self.assertTrue(data["v3_controls_enabled_on_v3"])
                self.assertTrue(data["v3_controls_disabled_on_v2"])
                self.assertTrue(data["advanced_controls_visible"])
                cpa = data["common_params_audit"]
                self.assertTrue(cpa["openByDefault"], cpa)
                self.assertEqual(cpa["summaryText"], "🎛️ Thông số chung", cpa)
                self.assertEqual(
                    cpa["auraToggleIds"],
                    [
                        "acElsttTogGlossary",
                        "acElsttTogStripPunct",
                        "acElsttTogSmartSplit",
                        "acElsttTogBalancedWrap",
                    ],
                    cpa,
                )
                self.assertTrue(cpa["hasNumInside"], cpa)
                self.assertTrue(cpa["hasEntInside"], cpa)
                self.assertFalse(cpa["auraTogUnchecked"], cpa)
                self.assertTrue(cpa["auraTogRechecked"], cpa)
                self.assertTrue(cpa["closedOnFirstClick"], cpa)
                for container_name, ov_val in cpa["overflows"].items():
                    self.assertEqual(
                        ov_val,
                        "visible/visible",
                        f"Expected unclipped visible/visible on {container_name}, got {ov_val!r}: {cpa}",
                    )
                self.assertIn("layout", cpa["cellContain"], cpa)
                self.assertLessEqual(cpa["minCanvasLeftBleedPx"], -150, cpa)
                self.assertGreaterEqual(cpa["shellHotZIndex"], 45, cpa)
                asn = data["advanced_short_notes"]
                self.assertTrue(asn["numSpeakersVisible"], asn)
                self.assertIn("1–32", asn["numSpeakersText"])
                self.assertTrue(asn["entityVisible"], asn)
                self.assertIn("Scribe v2 / v3", asn["entityText"])
                self.assertTrue(data["removed_advanced_controls_absent"])
                ent_meta = data["entity_options_annotated"]
                self.assertIsNotNone(ent_meta)
                self.assertGreaterEqual(ent_meta["count"], 5)
                self.assertTrue(all("—" in opt["text"] for opt in ent_meta["opts"]), ent_meta)
                adv_cfg = data["advanced_form_config"]
                self.assertIsNotNone(adv_cfg)
                self.assertEqual(adv_cfg["timestamps_granularity"], "character")
                self.assertTrue(adv_cfg["diarize"])
                self.assertEqual(adv_cfg["num_speakers"], 2)
                self.assertEqual(adv_cfg["entity_detection"], "offensive_language")
                self.assertFalse(adv_cfg["include_speakers"])
                self.assertFalse(adv_cfg["tag_audio_events"])
                self.assertFalse(adv_cfg["use_multi_channel"])
                self.assertTrue(data["entity_disabled_on_v1"])

                mc = data["merged_card_audit"]
                self.assertTrue(mc["hasMergedCard"])
                self.assertTrue(mc["hasModelInside"])
                self.assertTrue(mc["hasStyleInside"])
                self.assertTrue(mc["hasPreviewInside"])
                self.assertEqual(mc["colLeftCount"], 0, f"Expected no 2-col left column, got: {mc}")
                self.assertEqual(mc["colRightCount"], 0, f"Expected no 2-col right column, got: {mc}")
                self.assertEqual(mc["stackedCardsCount"], 4, f"Expected 4 full-width stacked cards, got: {mc}")
                self.assertTrue(mc["stackedTopToBottom"], f"Cards must stack vertically top-to-bottom: {mc}")
                self.assertTrue(mc["allFullWidth"], f"All stacked cards must span full width: {mc}")
                self.assertTrue(mc["runNotSticky"])
                self.assertTrue(mc["timelineNotSticky"])
                self.assertGreater(mc["timelineWidth"], 1000, f"Expected full-width timeline card, got: {mc}")
                self.assertTrue(mc["previewVisible"])
                self.assertGreater(mc["stageHeight"], 180)
                self.assertAlmostEqual(mc["stageRatio"], 9 / 16, delta=0.015, msg=f"CapCut stage must stay true 9:16: {mc}")
                self.assertIsNotNone(data["sticky_lane_tag_audit"])
                self.assertGreaterEqual(data["sticky_lane_tag_audit"]["relLeft"], 0)
                self.assertLessEqual(data["sticky_lane_tag_audit"]["relLeft"], 16)
                self.assertLessEqual(data["aura_narrow_480"]["docOverflow"], 2)
                self.assertEqual(data["aura_narrow_480"]["clippedCount"], 0, f"Clipped elements at 480px: {data['aura_narrow_480']}")
                self.assertAlmostEqual(data["aura_narrow_480"]["stageRatio"], 9 / 16, delta=0.015)

                self.assertIn("is-safe", data["initial_preview_banner_class"])
                pv = data["preview_reactivity"]
                self.assertIn("Mohs", pv["pv_before"])
                self.assertIn("mốt", pv["pv_no_gloss"])
                self.assertTrue(pv["pv_with_punct"].rstrip().endswith("."), pv)
                self.assertIn("mười tám ca", pv["pv_words_num"])
                self.assertTrue(pv["pv_meta_removed"])
                self.assertTrue(data["removed_manual_split_controls_absent"])
                self.assertTrue(data["max_lines_controls_visible"])
                ml1 = data["max_lines_1_state"]
                self.assertEqual(ml1["btn1Checked"], "true")
                self.assertTrue(ml1["balancedDisabled"])
                self.assertIn("1 dòng", ml1["hintText"])
                self.assertEqual(ml1["previewLineCount"], 1)
                self.assertEqual(ml1["fxMode"], "stance", ml1)
                self.assertTrue(ml1["barStanceClass"], ml1)
                self.assertFalse(ml1["barCopiedClass"], ml1)
                ml2c = data["max_lines_2_cleave_state"]
                self.assertEqual(ml2c["fxMode"], "cleave", ml2c)
                self.assertTrue(ml2c["cleaveActive"], ml2c)
                self.assertTrue(ml2c["barCleavingClass"], ml2c)
                self.assertFalse(ml2c["barCopiedClass"], ml2c)
                self.assertEqual(ml1["cfg"]["max_lines"], 1)
                self.assertIsNone(ml1["cfg"]["max_characters_per_line"])
                self.assertIsNone(ml1["cfg"]["max_segment_chars"])
                self.assertIsNone(ml1["cfg"]["max_segment_duration_s"])
                self.assertGreater(pv["pv_cues_1line"], pv["pv_cues_2line"])
                self.assertNotEqual(pv["y_top_before"], pv["y_top_after"])

                tt12 = data["tiktok_safe_layers_1_2"]
                self.assertAlmostEqual(tt12["tt_std_ratio"], 0.14, delta=0.02, msg=tt12)
                self.assertAlmostEqual(tt12["tt_shop_ratio"], 0.20, delta=0.02, msg=tt12)
                self.assertAlmostEqual(tt12["tt_right_top_ratio"], 0.42, delta=0.02, msg=tt12)
                self.assertTrue(tt12["tt_overlay_hidden_when_off"])
                self.assertTrue(tt12["tt_overlay_visible_when_on"])
                self.assertIn("is-danger", tt12["pv_danger_state"]["bannerClass"])
                self.assertTrue(tt12["pv_danger_state"]["pvDanger"])
                self.assertAlmostEqual(
                    float(tt12["pv_danger_state"]["pvTopInline"].rstrip("%")),
                    88.0,
                    places=1,
                )
                self.assertIn("is-safe", tt12["pv_safe_state"]["bannerClass"])
                self.assertFalse(tt12["pv_safe_state"]["pvDanger"])
                self.assertIn("33", tt12["hint_size8"])
                self.assertIn("22", tt12["hint_size12"])
                self.assertEqual(tt12["width_var_on"].strip(), "72%")
                self.assertAlmostEqual(float(tt12["y_after_stage_drag"]), -10.0, delta=3.0)
                dla = tt12["drag_lock_audit"]
                self.assertEqual(dla["xAfterDrag"], 0.0, dla)
                self.assertFalse(dla["boldDefault"], dla)
                self.assertTrue(dla["safeWidthDefault"], dla)
                self.assertIn(dla["leftInline"], ("50%", "50.00%"), dla)
                self.assertEqual(dla["centerXVar"], "50.00%", dla)
                self.assertLessEqual(dla["centerOffsetPx"], 1.5, dla)
                self.assertEqual(dla["metaCount"], 0, dla)

                scs = tt12["shadow_custom_state"]
                self.assertTrue(scs["auraTogShadowExists"], scs)
                self.assertTrue(scs["auraTogSafeExists"], scs)
                self.assertEqual(scs["pickerVal"], "#FF3366")
                self.assertEqual(scs["opRange"], "75")
                self.assertEqual(scs["blurRange"], "42")
                self.assertEqual(scs["distRange"], "18")
                self.assertEqual(scs["angRange"], "60")
                self.assertEqual(
                    scs["cfg"]["shadow_settings"],
                    {"color": "#FF3366", "opacity_percent": 75, "blur": 42, "distance": 18, "angle": 60},
                    scs,
                )
                self.assertNotEqual(scs["pvTextShadow"], "none")
                self.assertIn("255, 51, 102", scs["pvTextShadow"])

                sos = tt12["shadow_off_state"]
                self.assertFalse(sos["shadowFlag"], sos)
                self.assertTrue(sos["fieldsetDisabled"], sos)
                self.assertTrue(sos["fieldsetHidden"], sos)
                self.assertFalse(sos["auraTogChecked"], sos)
                self.assertEqual(sos["pvTextShadow"], "none")

                srs = tt12["shadow_reset_state"]
                self.assertTrue(srs["cfg"]["shadow"], srs)
                self.assertTrue(srs["auraTogChecked"], srs)
                self.assertFalse(srs["fieldsetDisabled"], srs)
                self.assertFalse(srs["fieldsetHidden"], srs)
                self.assertEqual(
                    srs["cfg"]["shadow_settings"],
                    {"color": "#000000", "opacity_percent": 100, "blur": 15, "distance": 5, "angle": -45},
                    srs,
                )

                l4 = data["tiktok_safety_gate_l4"]
                self.assertIn("is-danger", l4["allcaps_js_danger"]["badgeClass"])
                self.assertTrue(l4["allcaps_js_danger"]["blkHasWarnIco"])
                self.assertTrue(l4["allcaps_js_danger"]["blkDanger"])
                self.assertTrue(l4["shortened_ico_removed"])
                self.assertTrue(l4["profile_switch_blk_warn"])
                self.assertIn("is-danger", l4["before"]["badgeClass"])
                self.assertTrue(l4["before"]["rowDanger"])
                self.assertTrue(l4["before"]["blkDanger"])
                self.assertTrue(l4["before"]["blkHasWarnIco"])
                self.assertIn("is-safe", l4["after"]["badgeClass"])
                self.assertEqual(l4["after"]["yAfter"], l4["before"]["yBefore"])
                self.assertGreaterEqual(l4["after"]["cueCount"], 3)
                afb = l4["autofit_branch_a"]
                self.assertEqual(afb["autofit_call_count"], 2, afb)
                self.assertEqual(afb["resplit_call_count"], 0, afb)
                self.assertIs(afb["first_prefer_words"], False, afb)
                self.assertIs(afb["first_balanced_wrap"], True, afb)
                self.assertIs(afb["second_balanced_wrap_when_unchecked"], False, afb)
                self.assertTrue(afb["edited_text_preserved"], afb)
                self.assertIn("is-danger", l4["gate_1line_before"]["badgeClass"])
                self.assertIn(">1 dòng", l4["gate_1line_before"]["badgeText"])
                self.assertIn("is-safe", l4["gate_1line_after"]["badgeClass"])
                self.assertEqual(l4["gate_1line_after"]["maxCueLines"], 1)
                self.assertIn("Nhẫn Bạc S925", l4["gate_1line_after"]["srtValue"])
                self.assertIn("Moissanite", l4["gate_1line_after"]["srtValue"])
                self.assertIn("Sunny Gems", l4["gate_1line_after"]["srtValue"])
                self.assertIn("16kt", l4["size16_parity"]["hintText"])
                self.assertIn("16kt", l4["size16_parity"]["gateText"])
                self.assertEqual(l4["pv_1line_speaker_lines"], 1)

                p1 = data["profile_1line_persistence"]
                self.assertEqual(p1["activePid"], p1["saved_pid"])
                self.assertEqual(p1["ml_on_other_prof"], "true")
                self.assertEqual(p1["ml_after_switch_back"], "true")
                self.assertEqual(p1["btn1Checked"], "true")
                self.assertTrue(p1["balancedDisabled"])
                self.assertIn("Sunny Gems", p1["keytermsValue"])
                self.assertIn("Nhẫn Bạc S925", p1["keytermsValue"])

                self.assertTrue(data["timeline_default_visible"])
                self.assertTrue(data["raw_hidden_by_default"])
                tl = data["timeline_audit"]
                self.assertEqual(tl["cue_block_count"], 2)
                self.assertEqual(tl["cue_row_count"], 2)
                self.assertGreater(tl["audio_duration"], 1.5)
                self.assertAlmostEqual(tl["playback_rate_after_load"], 1.5, places=2)
                self.assertIn("Phụ đề cũ 2", tl["mon_after_click"])
                self.assertGreaterEqual(tl["dblclick_count"], 1)
                dragged_cues = parse_srt(tl["srt_after_drag"])
                self.assertEqual(len(dragged_cues), 2)
                self.assertLessEqual(dragged_cues[0].end_us, dragged_cues[1].start_us)
                self.assertIn("Phụ đề đối chiếu đã sửa", tl["block0_txt"])
                self.assertTrue(tl["raw_visible_after_toggle"])
                self.assertTrue(tl["raw_synced"])
                self.assertNotIn("dòng SRT", tl["result_pills_text"])

                wrb = data["words_recovery_branch_b"]
                self.assertTrue(wrb["enter_triggered_scan"], wrb)
                self.assertEqual(wrb["before_recovery"]["cueCount"], 0, wrb)
                self.assertFalse(wrb["before_recovery"]["autoFitDisabled"], wrb)
                self.assertEqual(wrb["before_recovery"]["badgeText"], "🛡️ Chưa có câu SRT", wrb)
                self.assertEqual(wrb["resplit_calls_count"], 1, wrb)
                self.assertIs(wrb["resplit_prefer_words"], True, wrb)
                self.assertIs(wrb["resplit_balanced_wrap"], False, wrb)
                self.assertEqual(wrb["autofit_calls_count"], 1, wrb)
                self.assertIs(wrb["autofit_prefer_words"], False, wrb)
                self.assertTrue(wrb["edited_text_preserved"], wrb)

                self.assertEqual(data["atelier_theme"], "atelier")
                self.assertLessEqual(data["atelier_overflow"], 2)
                self.assertTrue(data["atelier_ws_visible"])
                self.assertTrue(data["atelier_timeline_visible"])
                self.assertTrue(data["atelier_preview_visible"])
                self.assertTrue(data["atelier_stacked_order"])
                self.assertTrue(data["atelier_3_tabs_visible"])
                self.assertTrue(data["returned_to_studio"])


if __name__ == "__main__":
    unittest.main()
