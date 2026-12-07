"""Tier 5: Domain B adversarial security, robustness, concurrency, and UX E2E tests."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import tempfile
import textwrap
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from zipfile import ZipFile

from core.jewelry.capcut_workbench import (
    capcut_to_workbench,
    lint_workbench_draft,
    workbench_to_capcut,
)
from core.jewelry.capcut_workbench_http import _get_service as _get_workbench_service
from core.jewelry.validation import DRAFTPATH_PLACEHOLDER
from sunny_portal.content_proxy import public_json
from sunny_portal.server import PortalHandler
from sunny_workstation.common import MANIFEST
from sunny_workstation.drafts import DraftTransfers
from tests.e2e.helpers import SunnyE2EServerHarness, UIAuditHelper

_HARNESS: SunnyE2EServerHarness | None = None


def setUpModule() -> None:
    global _HARNESS
    # Always use an isolated ephemeral server (never mutate live :8795 or Project T).
    harness = SunnyE2EServerHarness(base_url="", client_timeout=30.0).start()
    try:
        harness.ensure_project_catalog()
    except Exception:
        harness.stop()
        raise
    _HARNESS = harness


def tearDownModule() -> None:
    global _HARNESS
    if _HARNESS is not None:
        _HARNESS.stop()
        _HARNESS = None


def _client():
    if _HARNESS is None or _HARNESS.client is None:
        raise RuntimeError("Tier 5 Domain B E2E harness is not initialized")
    return _HARNESS.client


def _make_sample_capcut_draft(
    draft_dir: Path,
    *,
    video_path: str,
    text_fill_null: bool = False,
    title: str = "Tier5 Draft",
) -> Path:
    draft_dir.mkdir(parents=True, exist_ok=True)
    text_style = {
        "size": 7.0,
        "range": [0, 8],
        "fill": None if text_fill_null else {"content": {"solid": {"color": [1.0, 1.0, 1.0]}}},
    }
    text_content = json.dumps({"text": "Vòng tay", "styles": [text_style]}, ensure_ascii=False)
    native = {
        "fps": 30,
        "duration": 4_000_000,
        "export_range": {"start": 0, "duration": 4_000_000},
        "canvas_config": {"width": 1080, "height": 1920, "ratio": "9:16"},
        "materials": {
            "videos": [
                {
                    "id": "mat_vid_1",
                    "type": "video",
                    "path": video_path,
                    "material_name": "clip1.mp4",
                    "duration": 6_000_000,
                    "width": 1080,
                    "height": 1920,
                },
                {
                    "id": "mat_vid_ov",
                    "type": "video",
                    "path": video_path,
                    "material_name": "ov1.mp4",
                    "duration": 6_000_000,
                    "width": 1080,
                    "height": 1920,
                },
            ],
            "audios": [],
            "texts": [
                {
                    "id": "mat_txt_1",
                    "type": "subtitle",
                    "content": text_content,
                }
            ],
            "effects": [],
            "transitions": [],
            "audio_fades": [],
            "material_animations": [],
        },
        "tracks": [
            {
                "id": "trk_main",
                "type": "video",
                "flag": 0,
                "attribute": 0,
                "name": "Main",
                "segments": [
                    {
                        "id": "seg_main_1",
                        "material_id": "mat_vid_1",
                        "target_timerange": {"start": 0, "duration": 4_000_000},
                        "source_timerange": {"start": 0, "duration": 4_000_000},
                        "speed": 1.0,
                        "volume": 1.0,
                        "visible": True,
                        "extra_material_refs": [],
                    }
                ],
            },
            {
                "id": "trk_ov",
                "type": "video",
                "flag": 2,
                "attribute": 0,
                "name": "Overlay",
                "segments": [
                    {
                        "id": "seg_ov_1",
                        "material_id": "mat_vid_ov",
                        "target_timerange": {"start": 500_000, "duration": 2_000_000},
                        "source_timerange": {"start": 0, "duration": 2_000_000},
                        "speed": 1.0,
                        "volume": 1.0,
                        "visible": True,
                        "extra_material_refs": [],
                    }
                ],
            },
            {
                "id": "trk_txt",
                "type": "text",
                "flag": 1,
                "attribute": 0,
                "name": "Text",
                "segments": [
                    {
                        "id": "seg_txt_1",
                        "material_id": "mat_txt_1",
                        "target_timerange": {"start": 0, "duration": 3_000_000},
                        "source_timerange": {"start": 0, "duration": 3_000_000},
                        "extra_material_refs": [],
                    }
                ],
            },
        ],
    }
    (draft_dir / "draft_content.json").write_text(
        json.dumps(native, ensure_ascii=False), encoding="utf-8"
    )
    (draft_dir / "draft_meta_info.json").write_text(
        json.dumps({"draft_name": title, "tm_duration": 4_000_000}, ensure_ascii=False),
        encoding="utf-8",
    )
    return draft_dir


class TestTier5DomainBAdversarial(unittest.TestCase):
    """Adversarial verification for Domain B gaps B1–B9, G11, and null-fill G4-sibling."""

    def test_b2_media_traversal_and_non_media_blocked(self) -> None:
        assert _HARNESS is not None and _HARNESS.project_root is not None
        client = _client()
        wb_service = _get_workbench_service(_HARNESS.server)
        proj_root = _HARNESS.project_root

        with tempfile.TemporaryDirectory(prefix="sunny_b2_") as outside_tmp:
            outside_dir = Path(outside_tmp)
            outside_mp4 = outside_dir / "outside_secret.mp4"
            outside_mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42")

            draft_parent = proj_root / "03_BÀN_GIAO" / "2026-11-20"
            draft_parent.mkdir(parents=True, exist_ok=True)
            sibling_secret_mp4 = draft_parent / "sibling_secret.mp4"
            sibling_secret_mp4.write_bytes(b"SECRET_SIBLING_MP4")

            draft_dir = draft_parent / "b2_media_test"
            good_mp4 = draft_dir / "assets" / "good.mp4"
            good_mp4.parent.mkdir(parents=True, exist_ok=True)
            good_mp4.write_bytes(b"GOOD_MP4_BYTES")
            non_media_json = draft_dir / "secret.json"
            non_media_json.write_text('{"secret":"leak"}', encoding="utf-8")

            _make_sample_capcut_draft(draft_dir, video_path=str(good_mp4), title="B2 Media Test")
            content_path = draft_dir / "draft_content.json"
            native = json.loads(content_path.read_text(encoding="utf-8"))
            native["materials"]["videos"].extend(
                [
                    {
                        "id": "mat_good_rel",
                        "type": "video",
                        "path": f"{DRAFTPATH_PLACEHOLDER}/assets/good.mp4",
                    },
                    {
                        "id": "mat_trav_rel",
                        "type": "video",
                        "path": f"{DRAFTPATH_PLACEHOLDER}/../sibling_secret.mp4",
                    },
                    {
                        "id": "mat_non_media",
                        "type": "video",
                        "path": str(non_media_json),
                    },
                    {
                        "id": "mat_outside_mp4",
                        "type": "video",
                        "path": str(outside_mp4),
                    },
                ]
            )
            content_path.write_text(json.dumps(native, ensure_ascii=False), encoding="utf-8")
            wb_service.invalidate_discovery_cache()

            st_list, _, list_body = client.get_json(
                "/api/editor/workbench/drafts?"
                + urllib.parse.urlencode({"project_root": str(proj_root), "date": "2026-11-20"})
            )
            self.assertEqual(st_list, 200)
            entry = next(
                (d for d in list_body.get("drafts") or [] if d.get("title") == "B2 Media Test"),
                None,
            )
            self.assertIsNotNone(entry, f"Expected B2 Media Test draft in {list_body!r}")
            dk = entry["draft_key"]

            # 1. Valid relative media inside draft dir succeeds
            st_ok, _, raw_ok = client.get_raw(
                "/api/editor/workbench/media?"
                + urllib.parse.urlencode({"draft_key": dk, "material_id": "mat_good_rel"})
            )
            self.assertEqual(st_ok, 200)
            self.assertEqual(raw_ok, b"GOOD_MP4_BYTES")

            # 2. DRAFTPATH_PLACEHOLDER .. traversal rejected (403)
            st_tr, _, err_tr = client.get_json(
                "/api/editor/workbench/media?"
                + urllib.parse.urlencode({"draft_key": dk, "material_id": "mat_trav_rel"})
            )
            self.assertEqual(st_tr, 403, f"Expected 403 for traversal, got {st_tr}: {err_tr!r}")

            # 3. Non-media extension (.json/.txt/.sqlite) rejected (403)
            st_ext, _, err_ext = client.get_json(
                "/api/editor/workbench/media?"
                + urllib.parse.urlencode({"draft_key": dk, "material_id": "mat_non_media"})
            )
            self.assertEqual(st_ext, 403, f"Expected 403 for .json media, got {st_ext}: {err_ext!r}")

            # 4. Outside-root .mp4 rejected (403)
            st_out, _, err_out = client.get_json(
                "/api/editor/workbench/media?"
                + urllib.parse.urlencode({"draft_key": dk, "material_id": "mat_outside_mp4"})
            )
            self.assertEqual(st_out, 403, f"Expected 403 for outside-root .mp4, got {st_out}: {err_out!r}")

    def test_b4_lint_main_track_overlaps_inverted_timeranges_and_fades(self) -> None:
        client = _client()
        base_draft = {
            "duration": 4.0,
            "export_range": {"start": 0.0, "end": 4.0},
            "tracks": [
                {
                    "id": "trk_m",
                    "type": "video",
                    "flag": 0,
                    "label": "Main",
                    "segments": [
                        {"id": "s1", "start": 0.0, "end": 2.0, "is_tone_modify": False},
                        {"id": "s2", "start": 2.0, "end": 4.0, "is_tone_modify": False},
                    ],
                }
            ],
        }
        st, _, res = client.post_json(
            "/api/editor/workbench/action",
            {"action": "lint", "draft": base_draft},
        )
        self.assertEqual(st, 200)
        self.assertEqual(res.get("err_code"), 0, f"Clean draft failed lint: {res!r}")

        # Main track overlap
        ov_draft = json.loads(json.dumps(base_draft))
        ov_draft["tracks"][0]["segments"][1]["start"] = 1.5
        st, _, ov_res = client.post_json(
            "/api/editor/workbench/action",
            {"action": "lint", "draft": ov_draft},
        )
        self.assertEqual(st, 200)
        self.assertGreaterEqual(ov_res.get("overlap_count", 0), 1)
        self.assertEqual(ov_res.get("err_code"), 1)

        # Inverted timerange (end <= start)
        inv_draft = json.loads(json.dumps(base_draft))
        inv_draft["tracks"][0]["segments"][1] = {"id": "s2", "start": 5.0, "end": 2.0}
        inv_draft["duration"] = 5.0
        inv_draft["export_range"] = {"start": 0.0, "end": 5.0}
        st, _, inv_res = client.post_json(
            "/api/editor/workbench/action",
            {"action": "lint", "draft": inv_draft},
        )
        self.assertEqual(st, 200)
        self.assertFalse(inv_res.get("invalid_timeranges_ok", True))
        self.assertEqual(inv_res.get("err_code"), 1)

        # Fade violations exceed segment duration -> err_code == 1
        fade_draft = json.loads(json.dumps(base_draft))
        fade_draft["tracks"][0]["segments"][0]["fade_in_ms"] = 1800
        fade_draft["tracks"][0]["segments"][0]["fade_out_ms"] = 1800
        st, _, fade_res = client.post_json(
            "/api/editor/workbench/action",
            {"action": "lint", "draft": fade_draft},
        )
        self.assertEqual(st, 200)
        self.assertFalse(fade_res.get("fade_anim_ok", True))
        self.assertEqual(fade_res.get("err_code"), 1)

    def test_b5_workbench_to_capcut_visible_mixmode_track_delete_and_null_fill(self) -> None:
        assert _HARNESS is not None and _HARNESS.project_root is not None
        client = _client()
        wb_service = _get_workbench_service(_HARNESS.server)
        proj_root = _HARNESS.project_root

        draft_dir = proj_root / "03_BÀN_GIAO" / "2026-11-20" / "b5_sync_draft"
        vid_file = draft_dir / "clip.mp4"
        draft_dir.mkdir(parents=True, exist_ok=True)
        vid_file.write_bytes(b"MP4")
        _make_sample_capcut_draft(
            draft_dir,
            video_path=str(vid_file),
            text_fill_null=True,
            title="B5 Sync Draft",
        )
        wb_service.invalidate_discovery_cache()

        st_list, _, list_body = client.get_json(
            "/api/editor/workbench/drafts?"
            + urllib.parse.urlencode({"project_root": str(proj_root), "date": "2026-11-20"})
        )
        self.assertEqual(st_list, 200)
        entry = next(
            (d for d in list_body.get("drafts") or [] if d.get("title") == "B5 Sync Draft"),
            None,
        )
        self.assertIsNotNone(entry)
        dk = entry["draft_key"]

        st_det, _, det_body = client.get_json(
            "/api/editor/workbench/draft?"
            + urllib.parse.urlencode({"draft_key": dk, "project_root": str(proj_root)})
        )
        self.assertEqual(st_det, 200)
        wb_draft = det_body["draft"]

        # Remove volume_db from main segment and mutate enabled/mixMode; delete overlay track; keep null-fill text + highlight_keywords
        for trk in wb_draft["tracks"]:
            if trk["id"] == "trk_main":
                trk["segments"][0].pop("volume_db", None)
                trk["segments"][0]["enabled"] = False
                trk["segments"][0]["mixMode"] = "over_lay"
            if trk["id"] == "trk_txt":
                trk["segments"][0]["color"] = "#ffd700"
                trk["segments"][0]["highlight_keywords"] = "Vòng"
        wb_draft["tracks"] = [t for t in wb_draft["tracks"] if t["id"] != "trk_ov"]

        st_save, _, save_body = client.post_json(
            "/api/editor/workbench/save",
            {"draft_key": dk, "draft": wb_draft},
        )
        self.assertEqual(st_save, 200, f"Save failed with null-fill/track-delete: {save_body!r}")

        saved_native = json.loads(
            (Path(save_body["working_dir"]) / "draft_content.json").read_text(encoding="utf-8")
        )
        track_ids = [t.get("id") for t in saved_native.get("tracks", [])]
        self.assertNotIn("trk_ov", track_ids, "Deleted overlay track was not pruned")
        main_seg = next(t for t in saved_native["tracks"] if t.get("id") == "trk_main")["segments"][0]
        self.assertFalse(main_seg.get("visible"), "visible did not sync when volume_db was omitted")
        self.assertEqual(main_seg.get("mix_mode"), "over_lay")

        # Direct workbench_to_capcut unit check with fill: null & clip: null
        native_null = json.loads((draft_dir / "draft_content.json").read_text(encoding="utf-8"))
        native_null["tracks"][0]["segments"][0]["clip"] = None
        patched_direct = workbench_to_capcut(native_null, wb_draft)
        self.assertIsInstance(patched_direct["tracks"][0]["segments"][0].get("clip"), dict)

    def test_b6_unreadable_delivery_dir_does_not_crash_list_drafts(self) -> None:
        assert _HARNESS is not None and _HARNESS.project_root is not None
        client = _client()
        wb_service = _get_workbench_service(_HARNESS.server)
        proj_root = _HARNESS.project_root

        day = "2026-11-20"
        day_dir = proj_root / "03_BÀN_GIAO" / day
        good_dir = day_dir / "b6_good_draft"
        bad_dir = day_dir / "b6_bad_unreadable"
        bad_dir.mkdir(parents=True, exist_ok=True)
        _make_sample_capcut_draft(good_dir, video_path="", title="B6 Good Draft")
        wb_service.invalidate_discovery_cache()

        orig_iterdir = Path.iterdir

        def guarded_iterdir(path_self: Path):
            if path_self.name == "b6_bad_unreadable":
                raise PermissionError("Simulated ACL deny")
            return orig_iterdir(path_self)

        with mock.patch.object(Path, "iterdir", new=guarded_iterdir):
            st, _, body = client.get_json(
                "/api/editor/workbench/drafts?"
                + urllib.parse.urlencode({"project_root": str(proj_root), "date": day})
            )
        self.assertEqual(st, 200, f"list_drafts crashed on unreadable subdir: {body!r}")
        titles = [d.get("title") for d in body.get("drafts") or []]
        self.assertIn("B6 Good Draft", titles)

    def test_b9_and_g11_invalid_limit_malformed_tracks_and_portal_host_case(self) -> None:
        client = _client()

        # 1. Invalid ?limit=abc and ?limit=0 -> 400 (not 409)
        for bad_limit in ("abc", "0", "-5"):
            st, _, body = client.get_json(
                "/api/editor/workbench/catalog?"
                + urllib.parse.urlencode({"kind": "transitions", "limit": bad_limit})
            )
            self.assertEqual(st, 400, f"Expected 400 for limit={bad_limit}, got {st}: {body!r}")

        # 2. Malformed tracks: [None] -> 400 INVALID_DRAFT (no AttributeError)
        for endpoint in ("/api/editor/workbench/action", "/api/editor/workbench/save"):
            payload = (
                {"action": "lint", "draft": {"tracks": [None]}}
                if endpoint.endswith("/action")
                else {"draft_key": "any_key", "draft": {"tracks": [None]}}
            )
            st, _, body = client.post_json(endpoint, payload)
            self.assertEqual(st, 400, f"Expected 400 for tracks:[None] on {endpoint}, got {st}: {body!r}")
            self.assertNotIn("AttributeError", json.dumps(body, ensure_ascii=False))

        # 3. Missing required segment fields -> 400
        st_miss, _, body_miss = client.post_json(
            "/api/editor/workbench/save",
            {
                "draft_key": "any_key",
                "draft": {"tracks": [{"id": "t1", "type": "video", "segments": [{"id": "s1"}]}]},
            },
        )
        self.assertEqual(st_miss, 400, f"Expected 400 for missing start/end: {body_miss!r}")

        # 4. Invalid speed string -> 400
        st_spd, _, body_spd = client.post_json(
            "/api/editor/workbench/action",
            {
                "action": "speed_sync",
                "track_id": "t1",
                "seg_id": "s1",
                "speed": "fast",
                "draft": {"tracks": [{"id": "t1", "type": "video", "segments": [{"id": "s1", "start": 0, "end": 2}]}]},
            },
        )
        self.assertEqual(st_spd, 400, f"Expected 400 for non-numeric speed: {body_spd!r}")

        # 5. Portal case-insensitive Host header check (LOCALHOST -> 200, evil.com -> 403)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), PortalHandler)
        port = httpd.server_address[1]
        srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        srv_thread.start()
        try:
            req_ok = urllib.request.Request(
                f"http://127.0.0.1:{port}/healthz",
                headers={"Host": f"LOCALHOST:{port}"},
            )
            with urllib.request.urlopen(req_ok, timeout=5) as resp:
                self.assertEqual(resp.status, 200)

            req_evil = urllib.request.Request(
                f"http://127.0.0.1:{port}/healthz",
                headers={"Host": f"evil.com:{port}"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req_evil, timeout=5)
            ctx.exception.close()
            self.assertEqual(ctx.exception.code, 403)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_b1_b3_b7_b8_b9_playwright_chromium_security_concurrency_and_mobile(self) -> None:
        assert _HARNESS is not None
        pw_python = UIAuditHelper.find_playwright_python()
        self.assertTrue(
            bool(pw_python),
            "Playwright Chromium runtime not found via UIAuditHelper.find_playwright_python()",
        )

        script = textwrap.dedent(
            r"""
            import json
            import sys
            import time
            from playwright.sync_api import sync_playwright

            base_url = sys.argv[1].rstrip("/")
            results = {}

            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                context = browser.new_context(viewport={"width": 1440, "height": 900})
                page = context.new_page()
                page_errors = []
                page.on("pageerror", lambda exc: page_errors.append(str(exc)))

                # Intercept /api/state for B3 XSS injection
                def _mock_live_state(route):
                    resp = route.fetch()
                    data = resp.json()
                    data["project_root"] = '<img src=x onerror="window.__xss_b3=1">'
                    if "xss_b3" in route.request.url:
                        data["production_date"] = '<svg onload="window.__xss_b3=1">'
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(data),
                    )

                page.route("**/api/state*", _mock_live_state)
                page.goto(base_url + "/editor", wait_until="load", timeout=30000)
                page.wait_for_timeout(1200)
                page.evaluate('''() => {
                    const dt = document.getElementById('shootDateInput');
                    if (dt) {
                        dt.value = '<svg onload="window.__xss_b3=1">';
                        dt.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                }''')
                page.wait_for_timeout(450)
                results["xss_b3_flag"] = page.evaluate("() => window.__xss_b3 || null")
                results["live_header_text"] = page.evaluate(
                    "() => document.getElementById('liveHeaderSummary')?.textContent || ''"
                )
                page.unroute("**/api/state*", _mock_live_state)

                # Switch to Workbench/Review pane so Workbench DOM is visible
                page.evaluate('''() => {
                    const tabBtn = document.querySelector('[data-studio-mode="review"], [data-mode-tab="review"], button[data-mode="review"]');
                    if (tabBtn) tabBtn.click();
                }''')
                page.wait_for_timeout(250)

                # B1: Inject XSS payloads into draft job_id, track id, seg id, marker id, and sticker icon
                xss_id = "id'><img src=x onerror=\"window.__xss_b1=1\">"
                evil_draft = {
                    "job_id": xss_id,
                    "draft_key": xss_id,
                    "title": "<script>window.__xss_b1=1</script>Draft",
                    "subtitle": "Sub",
                    "source_kind": "local_capcut",
                    "is_external": True,
                    "duration": 6.0,
                    "width": 1080,
                    "height": 1920,
                    "fps": 30,
                    "summary_only": False,
                    "cover_label": "<img src=x onerror='window.__xss_b1=1'>",
                    "time_marks": [{"id": xss_id, "time": 1.0, "color": "#00c1cd", "title": "<b>M</b>"}],
                    "tracks": [
                        {
                            "id": "trk_m_" + xss_id,
                            "type": "video",
                            "flag": 0,
                            "label": "<b>Main</b>",
                            "segments": [
                                {
                                    "id": "seg_" + xss_id,
                                    "name": "Clip",
                                    "start": 0.0,
                                    "end": 3.0,
                                    "enabled": True,
                                    "speed": 1.0,
                                }
                            ],
                        },
                        {
                            "id": "trk_stk_" + xss_id,
                            "type": "sticker",
                            "flag": 0,
                            "label": "Stickers",
                            "segments": [
                                {
                                    "id": "stk_" + xss_id,
                                    "name": "Badge",
                                    "icon": "<img src=x onerror='window.__xss_b1=1'>",
                                    "start": 0.5,
                                    "end": 2.5,
                                    "scale": 100,
                                    "opacity": 100,
                                    "posX": 0,
                                    "posY": 0,
                                }
                            ],
                        },
                        {
                            "id": "trk_txt_" + xss_id,
                            "type": "text",
                            "flag": 1,
                            "label": "Sub",
                            "segments": [
                                {
                                    "id": "txt_" + xss_id,
                                    "text": "<img src=x onerror='window.__xss_b1=1'>",
                                    "start": 0.0,
                                    "end": 2.0,
                                }
                            ],
                        },
                    ],
                }
                def _mock_evil_drafts(route):
                    url = route.request.url
                    if "/api/editor/workbench/drafts" in url:
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps({"ok": True, "date": "2026-11-20", "drafts": [evil_draft], "lyra_available": False}),
                        )
                    elif "/api/editor/workbench/draft?" in url:
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps({"ok": True, "draft": evil_draft}),
                        )
                    else:
                        route.continue_()

                page.route("**/api/editor/workbench/draft*", _mock_evil_drafts)
                page.goto(base_url + "/editor", wait_until="load", timeout=30000)
                page.wait_for_timeout(1200)
                page.evaluate('''() => {
                    window.__xss_b1 = undefined;
                    const tabBtn = document.querySelector('[data-studio-mode="review"]');
                    if (tabBtn) tabBtn.click();
                }''')
                page.wait_for_timeout(400)

                # Exercise draft chip click, track flag click, marker selection, transcript popover
                page.evaluate('''() => {
                    const lockBtn = document.querySelector('[data-track-flag="locked"]');
                    if (lockBtn) lockBtn.click();
                    const mkPin = document.querySelector('.cc-marker-pin');
                    if (mkPin) mkPin.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }));
                    window.SunnyEmbeddedTimeline.togglePopover('transcript');
                    window.SunnyEmbeddedTimeline.togglePopover('cmd');
                }''')
                page.wait_for_timeout(250)
                results["xss_b1_flag"] = page.evaluate("() => window.__xss_b1 || null")
                page.unroute("**/api/editor/workbench/draft*", _mock_evil_drafts)

                # B7: Concurrency race test on a clean page (slow date A resolves at 320ms, fast date B resolves at 20ms)
                page.goto(base_url + "/editor", wait_until="load", timeout=30000)
                page.wait_for_timeout(800)
                results["editing_banner_hidden_on_load"] = page.evaluate('''() => {
                    const el = document.getElementById('srcEditingBanner');
                    return !el || el.offsetParent === null;
                }''')
                results["race_date_scope"] = page.evaluate('''async () => {
                    const origFetch = window.fetch;
                    const abortedSignals = [];
                    const draftA = {
                        job_id: "race_a", draft_key: "race_a", title: "Draft Date A",
                        source_kind: "sunny_nas", duration: 3.0, summary_only: false, tracks: [],
                    };
                    const draftB = {
                        job_id: "race_b", draft_key: "race_b", title: "Draft Date B",
                        source_kind: "sunny_nas", duration: 5.0, summary_only: false, tracks: [],
                    };
                    window.fetch = (input, init = {}) => {
                        const url = String(input || "");
                        if (url.includes("/api/editor/workbench/drafts")) {
                            const isA = url.includes("2026-01-01");
                            if (init.signal) {
                                init.signal.addEventListener("abort", () => abortedSignals.push(url));
                            }
                            return new Promise(resolve => {
                                setTimeout(() => {
                                    const payload = isA
                                        ? { ok: true, date: "2026-01-01", drafts: [draftA] }
                                        : { ok: true, date: "2026-01-02", drafts: [draftB] };
                                    resolve(new Response(JSON.stringify(payload), {
                                        status: 200,
                                        headers: { "Content-Type": "application/json" }
                                    }));
                                }, isA ? 320 : 20);
                            });
                        }
                        return origFetch(input, init);
                    };
                    try {
                        const p1 = window.SunnyEmbeddedTimeline.loadFromServer("", "2026-01-01");
                        const p2 = window.SunnyEmbeddedTimeline.loadFromServer("", "2026-01-02");
                        await Promise.all([p1, p2]);
                        return {
                            activeTitle: document.querySelector(".emb-tl-draft-chip.is-active .cc-draft-title")?.textContent || "",
                            abortedCount: abortedSignals.length,
                        };
                    } finally {
                        window.fetch = origFetch;
                    }
                }''')

                # B7b: Ruler MM:SS (>=60s) and Inspector drawer no horizontal clip with 64-char SHA filename
                page.evaluate('''() => {
                    const tl = window.SunnyEmbeddedTimeline;
                    if (!tl || !tl.applyExternalDraftUpdate) return;
                    const tabBtn = document.querySelector('[data-studio-mode="review"]');
                    if (tabBtn) tabBtn.click();
                    const longHash = 'b6476d9e0f258a99123456789abcdef0123456789abcdef0123456789abcdef0.mov';
                    tl.applyExternalDraftUpdate({
                        job_id: 'ruler_clip_check',
                        draft_key: 'ruler_clip_check',
                        title: 'Long Clip Check',
                        source_kind: 'sunny_nas',
                        duration: 66.0,
                        summary_only: false,
                        tracks: [{
                            id: 'trk_v_long',
                            type: 'video',
                            flag: 0,
                            label: 'Video chính',
                            segments: [{
                                id: 'seg_long_1',
                                name: longHash,
                                start: 0.0,
                                end: 66.0,
                                enabled: true,
                                speed: 1.0,
                            }]
                        }]
                    }, 'load test long draft');
                }''')
                page.wait_for_timeout(250)
                results["timeline_ruler_and_inspector"] = page.evaluate('''() => {
                    const seg = document.querySelector('#embTlTracksBox .emb-tl-seg');
                    if (seg) seg.dispatchEvent(new MouseEvent('click', { bubbles: true }));
                    const rulerText = document.getElementById('ccWbRuler')?.innerText || '';
                    const drawer = document.getElementById('ccWbInspectorDrawer');
                    return {
                        rulerText,
                        has0100: rulerText.includes('01:00'),
                        has0060: rulerText.includes('00:60'),
                        has0065: rulerText.includes('00:65'),
                        drawerOpen: Boolean(drawer && drawer.classList.contains('is-open')),
                        drawerScrollW: drawer ? drawer.scrollWidth : 0,
                        drawerClientW: drawer ? drawer.clientWidth : 0,
                    };
                }''')

                # B8: Settings mode switch (advanced -> hsl -> basic) + AI Connection click preview check
                page.click("#topSettingsBtn")
                page.wait_for_timeout(250)
                page.evaluate('''() => {
                    const advBtn = document.querySelector('[data-stg-mode="advanced"]');
                    if (advBtn) advBtn.click();
                    const advToolBtn = document.querySelector('[data-studio-tool="advanced"]');
                    if (advToolBtn) advToolBtn.click();
                    const hslTab = document.querySelector('[data-studio-section="hsl"]');
                    if (hslTab) hslTab.click();
                    const basicBtn = document.querySelector('[data-stg-mode="basic"]');
                    if (basicBtn) basicBtn.click();
                }''')
                page.wait_for_timeout(200)
                results["settings_b8"] = page.evaluate('''() => {
                    const tabs = Array.from(document.querySelectorAll('#studioInspectorTabs [data-studio-section]'));
                    const active = tabs.filter(el => el.getAttribute('aria-selected') === 'true');
                    const lblId = document.getElementById('settingsMainBody')?.getAttribute('aria-labelledby') || '';
                    return {
                        activeSubtabs: active.length,
                        activeSection: active[0]?.dataset?.studioSection || '',
                        labelledBy: lblId,
                        labelledTargetExists: Boolean(lblId && document.getElementById(lblId)),
                    };
                }''')

                # B8 Unchallenged Note #3: Switch to AI tab & click Claude card -> NO auto-POST save and NO gpt-5.5 leak
                ai_post_calls = []
                def _spy_ai_settings_post(route):
                    if route.request.method == "POST":
                        ai_post_calls.append(route.request.url)
                    route.continue_()

                page.route("**/api/editor/ai-connection/settings*", _spy_ai_settings_post)
                page.click('[data-studio-tool="ai"]')
                page.wait_for_selector('[data-ai-provider="claude"]:not([disabled])', timeout=8000)
                page.click('[data-ai-provider="claude"]')
                page.wait_for_timeout(250)
                results["ai_switch_claude_model"] = page.evaluate('''() => {
                    const preset = document.querySelector('[data-ai-field="preset"], [data-ai-field="custom-model"]');
                    return preset ? preset.value : '';
                }''')
                results["ai_switch_post_count"] = len(ai_post_calls)
                page.unroute("**/api/editor/ai-connection/settings*", _spy_ai_settings_post)

                page.evaluate('''() => {
                    if (typeof window.closeSettingsModal === 'function') window.closeSettingsModal();
                }''')
                page.wait_for_timeout(150)

                # B9: Viewport overflow checks at 1440x900, 960x800, 390x844
                overflows = {}
                for vw, vh in ((1440, 900), (960, 800), (390, 844)):
                    page.set_viewport_size({"width": vw, "height": vh})
                    page.wait_for_timeout(200)
                    metrics = page.evaluate('''() => ({
                        scrollWidth: document.documentElement.scrollWidth,
                        clientWidth: document.documentElement.clientWidth,
                        innerWidth: window.innerWidth,
                    })''')
                    overflows[f"{vw}x{vh}"] = metrics
                results["viewports"] = overflows
                results["page_errors"] = page_errors
                browser.close()

            print(json.dumps(results))
            """
        ).strip()

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", encoding="utf-8", delete=False
        ) as tf:
            tf.write(script)
            script_path = Path(tf.name)
        try:
            proc = subprocess.run(
                [pw_python, str(script_path), _HARNESS.base_url],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
                check=False,
            )
        finally:
            try:
                os.unlink(script_path)
            except OSError:
                pass

        self.assertEqual(
            proc.returncode,
            0,
            f"Playwright subprocess failed (rc={proc.returncode}): stdout={proc.stdout!r} stderr={proc.stderr!r}",
        )
        lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        self.assertTrue(lines, f"Empty Playwright stdout: stderr={proc.stderr!r}")
        report = json.loads(lines[-1])

        self.assertEqual(report.get("page_errors"), [], f"Uncaught browser errors: {report.get('page_errors')!r}")
        self.assertIsNone(report.get("xss_b1_flag"), "B1 Stored/DOM XSS executed in Workbench!")
        self.assertIsNone(report.get("xss_b3_flag"), "B3 Stored/DOM XSS executed in #liveHeaderSummary!")
        self.assertIn("<img src=x", report.get("live_header_text", ""))

        race_info = report.get("race_date_scope") or {}
        self.assertEqual(
            race_info.get("activeTitle"),
            "Draft Date B",
            f"B7 stale date response overwrote latest fetch: {race_info!r}",
        )
        self.assertGreaterEqual(
            int(race_info.get("abortedCount", 0)),
            1,
            f"B7 expected AbortController to abort stale request: {race_info!r}",
        )

        s_b8 = report.get("settings_b8") or {}
        self.assertEqual(s_b8.get("activeSubtabs"), 1, f"B8 invalid active tab count: {s_b8!r}")
        self.assertTrue(s_b8.get("labelledTargetExists"), f"B8 dangling aria-labelledby: {s_b8!r}")

        self.assertTrue(
            report.get("editing_banner_hidden_on_load"),
            "#srcEditingBanner should be hidden on fresh /editor load",
        )
        ruler_info = report.get("timeline_ruler_and_inspector") or {}
        self.assertTrue(ruler_info.get("has0100"), f"Expected 01:00 tick on >=60s ruler: {ruler_info!r}")
        self.assertFalse(ruler_info.get("has0060"), f"Invalid 00:60 tick found: {ruler_info!r}")
        self.assertFalse(ruler_info.get("has0065"), f"Invalid 00:65 tick found: {ruler_info!r}")
        if ruler_info.get("drawerOpen"):
            self.assertLessEqual(
                int(ruler_info.get("drawerScrollW", 0)),
                int(ruler_info.get("drawerClientW", 0)) + 2,
                f"Inspector drawer clipped horizontally: {ruler_info!r}",
            )

        claude_model = str(report.get("ai_switch_claude_model") or "").casefold()
        self.assertNotIn("gpt-5", claude_model, f"Stale gpt model leaked on claude switch: {claude_model!r}")
        self.assertTrue(claude_model.startswith("claude-"), f"Expected claude-* preset, got: {claude_model!r}")
        self.assertEqual(int(report.get("ai_switch_post_count", -1)), 0, "Clicking Claude card should preview without auto-POSTing settings!")

        for vp_name, vp_metrics in (report.get("viewports") or {}).items():
            self.assertLessEqual(
                int(vp_metrics["scrollWidth"]),
                int(vp_metrics["clientWidth"]),
                f"B9 horizontal overflow at {vp_name}: {vp_metrics!r}",
            )

    def test_b_i2_1_workbench_save_persists_new_sticker_effect_adjust_text_on_minimal_draft(self) -> None:
        assert _HARNESS is not None and _HARNESS.project_root is not None
        client = _client()
        wb_service = _get_workbench_service(_HARNESS.server)
        proj_root = _HARNESS.project_root

        draft_dir = proj_root / "03_BÀN_GIAO" / "2026-11-20" / "bi2_1_minimal_draft"
        draft_dir.mkdir(parents=True, exist_ok=True)
        vid_file = draft_dir / "clip.mp4"
        vid_file.write_bytes(b"MP4_MINIMAL")
        minimal_native = {
            "fps": 30,
            "duration": 4_000_000,
            "export_range": {"start": 0, "duration": 4_000_000},
            "canvas_config": {"width": 1080, "height": 1920, "ratio": "9:16"},
            "materials": {
                "videos": [
                    {
                        "id": "mat_vid_only",
                        "type": "video",
                        "path": str(vid_file),
                        "material_name": "clip.mp4",
                        "duration": 4_000_000,
                        "width": 1080,
                        "height": 1920,
                    }
                ],
                "audios": [],
                "texts": [],
                "stickers": [],
                "video_effects": [],
                "effects": [],
                "transitions": [],
                "audio_fades": [],
                "material_animations": [],
            },
            "tracks": [
                {
                    "id": "trk_m",
                    "type": "video",
                    "flag": 0,
                    "attribute": 0,
                    "name": "Main",
                    "segments": [
                        {
                            "id": "seg_m1",
                            "material_id": "mat_vid_only",
                            "target_timerange": {"start": 0, "duration": 4_000_000},
                            "source_timerange": {"start": 0, "duration": 4_000_000},
                            "speed": 1.0,
                            "volume": 1.0,
                            "visible": True,
                            "extra_material_refs": [],
                        }
                    ],
                }
            ],
        }
        (draft_dir / "draft_content.json").write_text(
            json.dumps(minimal_native, ensure_ascii=False), encoding="utf-8"
        )
        (draft_dir / "draft_meta_info.json").write_text(
            json.dumps({"draft_name": "BI2_1 Minimal Draft", "tm_duration": 4_000_000}, ensure_ascii=False),
            encoding="utf-8",
        )
        wb_service.invalidate_discovery_cache()

        st_list, _, list_body = client.get_json(
            "/api/editor/workbench/drafts?"
            + urllib.parse.urlencode({"project_root": str(proj_root), "date": "2026-11-20"})
        )
        self.assertEqual(st_list, 200)
        entry = next(
            (d for d in list_body.get("drafts") or [] if d.get("title") == "BI2_1 Minimal Draft"),
            None,
        )
        self.assertIsNotNone(entry, f"Expected BI2_1 Minimal Draft in {list_body!r}")
        dk = entry["draft_key"]

        st_det, _, det_body = client.get_json(
            "/api/editor/workbench/draft?"
            + urllib.parse.urlencode({"draft_key": dk, "project_root": str(proj_root)})
        )
        self.assertEqual(st_det, 200)
        wb_draft = det_body["draft"]
        wb_draft["tracks"].extend(
            [
                {
                    "id": "trk_stk_added",
                    "type": "sticker",
                    "flag": 0,
                    "label": "Nhãn dán (Sticker)",
                    "locked": False,
                    "hidden": False,
                    "muted": False,
                    "segments": [
                        {
                            "id": "st_added_1",
                            "start": 0.5,
                            "end": 3.5,
                            "resource_id": "stk_sparkle",
                            "name": "Lấp lánh Băng Chủng",
                            "icon": "✨",
                            "scale": 110,
                            "posX": 28,
                            "posY": -26,
                            "rotation": 15,
                            "opacity": 95,
                        }
                    ],
                },
                {
                    "id": "trk_fx_added",
                    "type": "effect",
                    "flag": 0,
                    "label": "Hiệu ứng (Effect)",
                    "locked": False,
                    "hidden": False,
                    "muted": False,
                    "segments": [
                        {
                            "id": "fx_added_1",
                            "start": 0.0,
                            "end": 3.0,
                            "resource_id": "7399464929830423813",
                            "name": "Mờ (Blur)",
                            "fxKey": "blur",
                            "params": [{"key": "effects_adjust_blur", "label": "Độ mờ", "min": 0, "max": 1, "step": 0.05, "value": 0.45}],
                        }
                    ],
                },
                {
                    "id": "trk_adj_added",
                    "type": "adjust",
                    "flag": 0,
                    "label": "Điều chỉnh (Adjust)",
                    "locked": False,
                    "hidden": False,
                    "muted": False,
                    "segments": [
                        {
                            "id": "ad_added_1",
                            "start": 0.0,
                            "end": 4.0,
                            "name": "Lớp Điều chỉnh Sunny Chuẩn",
                            "color": {"exposure": 6, "contrast": 8, "sat": 6, "temp": -4, "sharp": 12},
                        }
                    ],
                },
                {
                    "id": "trk_txt_added",
                    "type": "text",
                    "flag": 0,
                    "label": "Văn bản (Text)",
                    "locked": False,
                    "hidden": False,
                    "muted": False,
                    "segments": [
                        {
                            "id": "tx_added_1",
                            "start": 0.2,
                            "end": 3.2,
                            "text": "Chữ nổi bật · Chốt đơn ngay!",
                            "font": "Montserrat",
                            "size": 17,
                            "color": "#ffd700",
                            "posX": 0,
                            "posY": 24,
                            "opacity": 100,
                        }
                    ],
                },
            ]
        )

        st_save, _, save_body = client.post_json(
            "/api/editor/workbench/save",
            {"draft_key": dk, "draft": wb_draft},
        )
        self.assertEqual(st_save, 200, f"Save failed on minimal draft new layers: {save_body!r}")

        saved_native = json.loads(
            (Path(save_body["working_dir"]) / "draft_content.json").read_text(encoding="utf-8")
        )
        self.assertGreaterEqual(len(saved_native["materials"].get("stickers") or []), 1)
        self.assertGreaterEqual(len(saved_native["materials"].get("video_effects") or []), 1)
        self.assertGreaterEqual(len(saved_native["materials"].get("texts") or []), 1)

        st_reload, _, reload_body = client.get_json(
            "/api/editor/workbench/draft?"
            + urllib.parse.urlencode({"draft_key": dk, "project_root": str(proj_root)})
        )
        self.assertEqual(st_reload, 200)
        by_id = {t["id"]: t for t in reload_body["draft"]["tracks"]}
        for tid in ("trk_stk_added", "trk_fx_added", "trk_adj_added", "trk_txt_added"):
            self.assertIn(tid, by_id, f"Missing persisted track {tid}")
            self.assertEqual(len(by_id[tid]["segments"]), 1, f"Track {tid} lost segments on reload: {by_id[tid]!r}")

        self.assertEqual(by_id["trk_stk_added"]["segments"][0]["resource_id"], "stk_sparkle")
        self.assertEqual(by_id["trk_stk_added"]["segments"][0]["icon"], "✨")
        self.assertEqual(by_id["trk_fx_added"]["segments"][0]["resource_id"], "7399464929830423813")
        self.assertAlmostEqual(by_id["trk_fx_added"]["segments"][0]["params"][0]["value"], 0.45, places=2)
        self.assertEqual(by_id["trk_adj_added"]["segments"][0]["name"], "Lớp Điều chỉnh Sunny Chuẩn")
        self.assertEqual(by_id["trk_adj_added"]["segments"][0]["color"]["contrast"], 8.0)
        self.assertEqual(by_id["trk_txt_added"]["segments"][0]["text"], "Chữ nổi bật · Chốt đơn ngay!")
        self.assertEqual(by_id["trk_txt_added"]["segments"][0]["color"].lower(), "#ffd700")

    def test_b_i2_2_editor_unified_v5_content_id_xss_blocked_in_playwright(self) -> None:
        assert _HARNESS is not None
        pw_python = UIAuditHelper.find_playwright_python()
        self.assertTrue(bool(pw_python), "Playwright Chromium runtime not found")

        script = textwrap.dedent(
            r"""
            import json
            import sys
            from playwright.sync_api import sync_playwright

            base_url = sys.argv[1].rstrip("/")
            evil_cid = "cid');window.__xss_cid=1;//"
            out = {}

            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                context = browser.new_context(viewport={"width": 1440, "height": 900})
                page = context.new_page()
                page_errors = []
                page.on("pageerror", lambda exc: page_errors.append(str(exc)))

                def _mock_state(route):
                    resp = route.fetch()
                    data = resp.json()
                    data["contents"] = [
                        {
                            "content_id": evil_cid,
                            "title": "Bài XSS Probe",
                            "script": "Nội dung mẫu kiểm tra bảo mật.",
                            "script_preview": "Nội dung mẫu kiểm tra bảo mật.",
                            "audio_name": "voice.wav",
                            "has_audio": True,
                            "duration_us": 2_000_000,
                            "production_mode": "audio_full_broll",
                            "source_hashes": [],
                        }
                    ]
                    data.setdefault("product_scope", {}).setdefault("intents", {})[evil_cid] = {
                        "state": "unconfirmed",
                        "revision": 0,
                        "record": None,
                    }
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(data),
                    )

                page.route("**/api/state*", _mock_state)
                page.goto(base_url + "/editor", wait_until="load", timeout=30000)
                page.wait_for_function(
                    "() => document.querySelectorAll('#m2ScriptListBox .unified-profile-btn').length > 0",
                    timeout=15000,
                )

                page.evaluate('''() => {
                    window.__xss_cid = undefined;
                    document.getElementById('modeTab_create')?.click();
                    const adv = document.getElementById('createAdvancedDrawer');
                    if (adv) adv.open = true;
                }''')
                page.wait_for_selector('#srcDailyListBox button[data-daily-action="edit"]', timeout=5000)
                page.evaluate('''() => {
                    const editBtn = document.querySelector('#srcDailyListBox button[data-daily-action="edit"]');
                    if (editBtn) editBtn.click();
                    const modeBtn = document.querySelector('#srcDailyListBox button[data-daily-action="toggle-mode"]');
                    if (modeBtn) modeBtn.click();
                }''')
                page.wait_for_timeout(200)

                page.evaluate('''() => {
                    document.getElementById('modeTab_create')?.click();
                }''')
                page.wait_for_selector('#m2ScriptListBox .unified-profile-btn', timeout=5000)
                page.evaluate('''() => {
                    const profBtn = document.querySelector('#m2ScriptListBox .unified-profile-btn');
                    if (profBtn) profBtn.click();
                }''')
                page.wait_for_timeout(250)

                out["xss_cid_flag"] = page.evaluate("() => window.__xss_cid || null")
                out["active_title"] = page.evaluate(
                    "() => document.getElementById('m2ActiveScriptTitle')?.textContent || ''"
                )
                out["editing_title"] = page.evaluate(
                    "() => document.getElementById('srcTitleInput')?.value || ''"
                )
                out["page_errors"] = page_errors
                browser.close()

            print(json.dumps(out))
            """
        ).strip()

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", encoding="utf-8", delete=False
        ) as tf:
            tf.write(script)
            script_path = Path(tf.name)
        try:
            proc = subprocess.run(
                [pw_python, str(script_path), _HARNESS.base_url],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
                check=False,
            )
        finally:
            try:
                os.unlink(script_path)
            except OSError:
                pass

        self.assertEqual(
            proc.returncode,
            0,
            f"Playwright subprocess failed (rc={proc.returncode}): stdout={proc.stdout!r} stderr={proc.stderr!r}",
        )
        lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        self.assertTrue(lines, f"Empty Playwright stdout: stderr={proc.stderr!r}")
        report = json.loads(lines[-1])
        self.assertEqual(report.get("page_errors"), [], f"Uncaught page errors: {report.get('page_errors')!r}")
        self.assertIsNone(report.get("xss_cid_flag"), "B-I2-2 content_id DOM XSS executed!")
        self.assertEqual(report.get("editing_title"), "Bài XSS Probe")
        self.assertEqual(report.get("active_title"), "Bài XSS Probe")

    def test_b_i2_3_workbench_lint_and_save_reject_negative_start_bad_export_range_and_null_timemark(self) -> None:
        client = _client()

        # Negative start in lint -> err_code == 1 & invalid_timeranges_ok is False
        neg_draft = {
            "duration": 2.0,
            "export_range": {"start": 0.0, "end": 2.0},
            "tracks": [
                {
                    "id": "trk_m",
                    "type": "video",
                    "flag": 0,
                    "segments": [{"id": "s1", "start": -2.0, "end": 2.0}],
                }
            ],
        }
        st_lint, _, res_lint = client.post_json(
            "/api/editor/workbench/action",
            {"action": "lint", "draft": neg_draft},
        )
        self.assertEqual(st_lint, 200)
        self.assertEqual(res_lint.get("err_code"), 1)
        self.assertFalse(res_lint.get("invalid_timeranges_ok", True))
        self.assertGreaterEqual(res_lint.get("invalid_timerange_count", 0), 1)

        # Invalid payloads must return 400 INVALID_DRAFT (no raw AttributeError / 409)
        bad_drafts = [
            {"export_range": [1, 2], "tracks": []},
            {"export_range": {"start": 0.0, "end": None}, "tracks": []},
            {"export_range": {"start": 3.0, "end": 1.0}, "tracks": []},
            {"duration": "bad", "tracks": []},
            {"duration": -1.0, "tracks": []},
            {"time_marks": [None], "tracks": []},
            {
                "tracks": [
                    {
                        "id": "t1",
                        "type": "audio",
                        "segments": [{"id": "a1", "start": 0.0, "end": 2.0, "fade_in_ms": "abc"}],
                    }
                ]
            },
            {
                "tracks": [
                    {
                        "id": "t1",
                        "type": "audio",
                        "segments": [{"id": "a1", "start": 0.0, "end": 2.0, "fade_out_ms": -10}],
                    }
                ]
            },
        ]
        for bad_draft in bad_drafts:
            for endpoint in ("/api/editor/workbench/save", "/api/editor/workbench/action"):
                payload = (
                    {"draft_key": "any_key", "draft": bad_draft}
                    if endpoint.endswith("/save")
                    else {"action": "lint", "draft": bad_draft}
                )
                st, _, body = client.post_json(endpoint, payload)
                self.assertEqual(st, 400, f"Expected 400 for {bad_draft!r} on {endpoint}, got {st}: {body!r}")
                self.assertFalse(body.get("ok", True))
                self.assertEqual(body.get("code"), "INVALID_DRAFT")
                self.assertNotIn("AttributeError", json.dumps(body, ensure_ascii=False))

    def test_b_i2_4_workstation_receive_rejects_traversal_download_id(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sunny_bi2_4_") as tmp_dir:
            base = Path(tmp_dir)
            home = base / "home"
            home.mkdir()
            drafts_dir = base / "nested" / "CapCutDrafts"
            drafts_dir.mkdir(parents=True)
            zip_path = base / "handoff.zip"

            with ZipFile(zip_path, "w") as zf:
                zf.writestr("draft/draft_content.json", "{}")
                zf.writestr(
                    f"draft/{MANIFEST}",
                    json.dumps({"job_id": "job1", "download_id": "/../../escape"}),
                )

            class _StubTransport:
                def download(self, _url: str, target: Path, progress=None) -> None:
                    target.write_bytes(zip_path.read_bytes())

            transfers = DraftTransfers(home, {}, _StubTransport(), progress=None)
            with (
                mock.patch("sunny_workstation.drafts.capcut_running", return_value=False),
                mock.patch("sunny_workstation.drafts.drafts_root", return_value=drafts_dir),
                self.assertRaises(ValueError),
            ):
                transfers.receive({"id": "t1", "payload": {"job_id": "job1"}})

            self.assertFalse((base / "escape").exists())
            self.assertFalse((base / "escap").exists())
            self.assertEqual(list(drafts_dir.iterdir()), [])

    def test_b_i2_5_portal_public_json_handles_null_product_scope(self) -> None:
        res_null_scope = public_json(
            "/api/state",
            {"ok": True, "product_scope": None, "contents": []},
        )
        self.assertIsInstance(res_null_scope, dict)
        self.assertEqual(res_null_scope["product_scope"]["intents"], {})
        self.assertEqual(res_null_scope["product_scope"]["inventory"]["items"], [])

        res_null_inv = public_json(
            "/api/state",
            {
                "ok": True,
                "product_scope": {"intents": None, "inventory": None},
                "contents": [],
            },
        )
        self.assertIsInstance(res_null_inv, dict)
        self.assertEqual(res_null_inv["product_scope"]["intents"], {})
        self.assertEqual(res_null_inv["product_scope"]["inventory"]["items"], [])

    def test_b_i3_1_new_audio_fade_persists_roundtrip_and_playwright(self) -> None:
        assert _HARNESS is not None and _HARNESS.project_root is not None
        client = _client()
        wb_service = _get_workbench_service(_HARNESS.server)
        proj_root = _HARNESS.project_root

        # 1. Python round-trip: new audio segment with fade_in_ms & fade_out_ms allocates materials["audio_fades"]
        draft_dir = proj_root / "03_BÀN_GIAO" / "2026-11-20" / "bi3_1_audio_fade"
        draft_dir.mkdir(parents=True, exist_ok=True)
        vid_file = draft_dir / "clip.mp4"
        vid_file.write_bytes(b"MP4_BI3_1")
        _make_sample_capcut_draft(draft_dir, video_path=str(vid_file), title="BI3_1 Audio Fade")
        native = json.loads((draft_dir / "draft_content.json").read_text(encoding="utf-8"))
        wb = capcut_to_workbench(
            draft_key="bi3_1_rt",
            draft_dir=draft_dir,
            native=native,
            meta={"draft_name": "BI3_1 Audio Fade"},
            source_kind="local_capcut",
        )
        wb["tracks"].append(
            {
                "id": "trk_sfx_bi3_1",
                "type": "audio",
                "flag": 0,
                "label": "Audio · SFX",
                "muted": False,
                "segments": [
                    {
                        "id": "seg_aud_fade_1",
                        "start": 0.2,
                        "end": 1.4,
                        "role": "sfx",
                        "sfx_id": "sfx_whoosh_soft",
                        "volume_db": -4.5,
                        "fade_in_ms": 250,
                        "fade_out_ms": 120,
                    }
                ],
            }
        )
        patched = workbench_to_capcut(native, wb)
        fades = patched.get("materials", {}).get("audio_fades") or []
        self.assertEqual(len(fades), 1, f"Expected 1 allocated audio_fades material, got {fades!r}")
        self.assertEqual(fades[0].get("type"), "audio_fade")
        self.assertEqual(fades[0].get("fade_type"), 0)
        self.assertEqual(fades[0].get("fade_in_duration"), 250_000)
        self.assertEqual(fades[0].get("fade_out_duration"), 120_000)

        sfx_trk = next(t for t in patched["tracks"] if t.get("id") == "trk_sfx_bi3_1")
        self.assertIn(fades[0]["id"], sfx_trk["segments"][0].get("extra_material_refs") or [])

        reloaded = capcut_to_workbench(
            draft_key="bi3_1_rt",
            draft_dir=draft_dir,
            native=patched,
            meta={"draft_name": "BI3_1 Audio Fade"},
            source_kind="local_capcut",
        )
        reloaded_seg = next(t for t in reloaded["tracks"] if t["id"] == "trk_sfx_bi3_1")["segments"][0]
        self.assertEqual(reloaded_seg["fade_in_ms"], 250)
        self.assertEqual(reloaded_seg["fade_out_ms"], 120)

        # 2. Playwright Chromium: SunnyCapCutWorkbench.addNewLayer('audio') + Save + Reload preserves fade_out_ms
        wb_service.invalidate_discovery_cache()
        st_list, _, list_body = client.get_json(
            "/api/editor/workbench/drafts?"
            + urllib.parse.urlencode({"project_root": str(proj_root), "date": "2026-11-20"})
        )
        self.assertEqual(st_list, 200)
        entry = next((d for d in list_body.get("drafts") or [] if d.get("title") == "BI3_1 Audio Fade"), None)
        self.assertIsNotNone(entry, f"Missing BI3_1 Audio Fade in {list_body!r}")
        dk = entry["draft_key"]

        pw_python = UIAuditHelper.find_playwright_python()
        self.assertTrue(bool(pw_python), "Playwright Chromium runtime not found")
        script = textwrap.dedent(
            r"""
            import json
            import sys
            from playwright.sync_api import sync_playwright

            base_url, draft_key, proj_root = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3]
            out = {}
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                page_errors = []
                page.on("pageerror", lambda exc: page_errors.append(str(exc)))

                page.goto(base_url + "/editor", wait_until="load", timeout=30000)
                page.wait_for_function("() => Boolean(window.SunnyCapCutWorkbench)", timeout=15000)
                page.evaluate('''() => {
                    const tabBtn = document.querySelector('[data-studio-mode="review"]');
                    if (tabBtn) tabBtn.click();
                }''')
                page.wait_for_timeout(300)

                out["added"] = page.evaluate('''async ({ draftKey, projRoot }) => {
                    const rootEl = document.getElementById('editorProjectRoot');
                    if (rootEl) rootEl.value = projRoot;
                    const dateEl = document.getElementById('shootDateInput');
                    if (dateEl) dateEl.value = '2026-11-20';
                    await window.SunnyCapCutWorkbench.loadFromServer(projRoot, '2026-11-20');
                    await window.SunnyCapCutWorkbench.selectDraft(draftKey);
                    await window.SunnyCapCutWorkbench.ensureAudioCatalogLoaded();
                    window.SunnyCapCutWorkbench.addNewLayer('audio', {
                        id: 'sfx_whoosh_soft',
                        sfx_id: 'sfx_whoosh_soft',
                        name: 'Whoosh Mềm',
                        role: 'sfx',
                        dur: 1.2,
                    }, 0.5);
                    const drafts = window.SunnyCapCutWorkbench.getDrafts?.() || [];
                    const d = window.SunnyCapCutWorkbench.getCurrentDraft?.() || drafts.find(x => x.job_id === draftKey) || null;
                    const audSegs = (d?.tracks || []).filter(t => t.type === 'audio').flatMap(t => t.segments || []);
                    return audSegs.map(s => ({ id: s.id, fade_in_ms: s.fade_in_ms, fade_out_ms: s.fade_out_ms }));
                }''', {"draftKey": draft_key, "projRoot": proj_root})

                with page.expect_response(lambda r: "/api/editor/workbench/save" in r.url, timeout=15000) as save_info:
                    page.click("#ccWbSaveDraftBtn")
                save_resp = save_info.value
                out["save_status"] = save_resp.status
                out["page_errors"] = page_errors
                browser.close()
            print(json.dumps(out))
            """
        ).strip()

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", encoding="utf-8", delete=False) as tf:
            tf.write(script)
            script_path = Path(tf.name)
        try:
            proc = subprocess.run(
                [pw_python, str(script_path), _HARNESS.base_url, dk, str(proj_root)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
                check=False,
            )
        finally:
            try:
                os.unlink(script_path)
            except OSError:
                pass

        self.assertEqual(proc.returncode, 0, f"Playwright failed: {proc.stdout!r}\n{proc.stderr!r}")
        report = json.loads([ln for ln in proc.stdout.splitlines() if ln.strip()][-1])
        self.assertEqual(report.get("page_errors"), [])
        self.assertEqual(report.get("save_status"), 200)
        added_segs = report.get("added") or []
        self.assertTrue(added_segs, f"Expected added audio segment in Playwright, got {report!r}")
        added_id = added_segs[-1]["id"]
        expected_fade_out = int(added_segs[-1]["fade_out_ms"])
        self.assertGreater(expected_fade_out, 0)

        st_det, _, det_body = client.get_json(
            "/api/editor/workbench/draft?"
            + urllib.parse.urlencode({"draft_key": dk, "project_root": str(proj_root)})
        )
        self.assertEqual(st_det, 200)
        reloaded_audio = next(
            (
                s
                for t in det_body["draft"]["tracks"]
                if t.get("type") == "audio"
                for s in t.get("segments") or []
                if s.get("id") == added_id
            ),
            None,
        )
        self.assertIsNotNone(reloaded_audio, f"Added segment {added_id} missing after reload: {det_body!r}")
        self.assertEqual(reloaded_audio["fade_out_ms"], expected_fade_out)

    def test_b_i3_2_new_video_segment_on_audio_only_and_distinct_path(self) -> None:
        assert _HARNESS is not None and _HARNESS.project_root is not None
        client = _client()
        wb_service = _get_workbench_service(_HARNESS.server)
        proj_root = _HARNESS.project_root

        # Subcase A: Audio-only draft (materials["videos"] == []) + new video track/segment
        ao_dir = proj_root / "03_BÀN_GIAO" / "2026-11-20" / "bi3_2_audio_only"
        ao_dir.mkdir(parents=True, exist_ok=True)
        ao_wav = ao_dir / "voice.wav"
        ao_wav.write_bytes(b"RIFF_DUMMY_WAV")
        ao_mp4 = ao_dir / "added_broll.mp4"
        ao_mp4.write_bytes(b"ADDED_VIDEO_ON_AUDIO_ONLY_BYTES")
        ao_native = {
            "fps": 30,
            "duration": 3_000_000,
            "export_range": {"start": 0, "duration": 3_000_000},
            "canvas_config": {"width": 1080, "height": 1920, "ratio": "9:16"},
            "materials": {
                "videos": [],
                "audios": [
                    {
                        "id": "mat_aud_ao",
                        "type": "extract_music",
                        "name": "voice.wav",
                        "path": str(ao_wav),
                        "duration": 3_000_000,
                    }
                ],
                "texts": [],
                "effects": [],
                "transitions": [],
                "audio_fades": [],
                "material_animations": [],
            },
            "tracks": [
                {
                    "id": "trk_aud_ao",
                    "type": "audio",
                    "flag": 0,
                    "attribute": 0,
                    "name": "Audio",
                    "segments": [
                        {
                            "id": "seg_ao_1",
                            "material_id": "mat_aud_ao",
                            "target_timerange": {"start": 0, "duration": 3_000_000},
                            "source_timerange": {"start": 0, "duration": 3_000_000},
                            "speed": 1.0,
                            "volume": 1.0,
                            "visible": True,
                            "extra_material_refs": [],
                        }
                    ],
                }
            ],
        }
        (ao_dir / "draft_content.json").write_text(json.dumps(ao_native, ensure_ascii=False), encoding="utf-8")
        (ao_dir / "draft_meta_info.json").write_text(
            json.dumps({"draft_name": "BI3_2 Audio Only", "tm_duration": 3_000_000}, ensure_ascii=False),
            encoding="utf-8",
        )
        wb_service.invalidate_discovery_cache()

        st_list, _, list_body = client.get_json(
            "/api/editor/workbench/drafts?"
            + urllib.parse.urlencode({"project_root": str(proj_root), "date": "2026-11-20"})
        )
        self.assertEqual(st_list, 200)
        ao_entry = next((d for d in list_body.get("drafts") or [] if d.get("title") == "BI3_2 Audio Only"), None)
        self.assertIsNotNone(ao_entry)
        ao_dk = ao_entry["draft_key"]

        st_det, _, det_body = client.get_json(
            "/api/editor/workbench/draft?" + urllib.parse.urlencode({"draft_key": ao_dk, "project_root": str(proj_root)})
        )
        self.assertEqual(st_det, 200)
        wb_ao = det_body["draft"]
        wb_ao["tracks"].append(
            {
                "id": "trk_vid_added_ao",
                "type": "video",
                "flag": 0,
                "label": "Video chính (Main)",
                "locked": False,
                "hidden": False,
                "muted": False,
                "segments": [
                    {
                        "id": "new_vid_on_ao",
                        "start": 0.0,
                        "end": 2.5,
                        "path": str(ao_mp4),
                        "scale": 100,
                        "opacity": 100,
                    }
                ],
            }
        )
        st_save, _, save_body = client.post_json("/api/editor/workbench/save", {"draft_key": ao_dk, "draft": wb_ao})
        self.assertEqual(st_save, 200, f"Save failed adding video to audio-only draft: {save_body!r}")

        saved_ao_native = json.loads((Path(save_body["working_dir"]) / "draft_content.json").read_text(encoding="utf-8"))
        self.assertEqual(len(saved_ao_native["materials"]["videos"]), 1)
        self.assertEqual(saved_ao_native["materials"]["videos"][0]["path"], str(ao_mp4))

        st_rel, _, rel_body = client.get_json(
            "/api/editor/workbench/draft?" + urllib.parse.urlencode({"draft_key": ao_dk, "project_root": str(proj_root)})
        )
        self.assertEqual(st_rel, 200)
        vid_trk = next(t for t in rel_body["draft"]["tracks"] if t["id"] == "trk_vid_added_ao")
        self.assertEqual(len(vid_trk["segments"]), 1)
        vid_seg = vid_trk["segments"][0]
        self.assertEqual(vid_seg["id"], "new_vid_on_ao")
        self.assertEqual(vid_seg["name"], "added_broll.mp4")
        self.assertTrue(vid_seg["material_id"])
        st_m, _, raw_m = client.get_raw(
            "/api/editor/workbench/media?"
            + urllib.parse.urlencode({"draft_key": ao_dk, "material_id": vid_seg["material_id"]})
        )
        self.assertEqual(st_m, 200)
        self.assertEqual(raw_m, b"ADDED_VIDEO_ON_AUDIO_ONLY_BYTES")

        # Subcase B: Draft with existing video + new video segment with distinct path (must NOT clone vm1)
        vd_dir = proj_root / "03_BÀN_GIAO" / "2026-11-20" / "bi3_2_distinct_path"
        vd_dir.mkdir(parents=True, exist_ok=True)
        mp4_1 = vd_dir / "clip1.mp4"
        mp4_2 = vd_dir / "clip2.mp4"
        mp4_1.write_bytes(b"CLIP_ONE_BYTES")
        mp4_2.write_bytes(b"CLIP_TWO_BYTES")
        _make_sample_capcut_draft(vd_dir, video_path=str(mp4_1), title="BI3_2 Distinct Path")
        wb_service.invalidate_discovery_cache()

        _, _, list2 = client.get_json(
            "/api/editor/workbench/drafts?"
            + urllib.parse.urlencode({"project_root": str(proj_root), "date": "2026-11-20"})
        )
        vd_entry = next((d for d in list2.get("drafts") or [] if d.get("title") == "BI3_2 Distinct Path"), None)
        self.assertIsNotNone(vd_entry)
        vd_dk = vd_entry["draft_key"]

        _, _, det2 = client.get_json(
            "/api/editor/workbench/draft?" + urllib.parse.urlencode({"draft_key": vd_dk, "project_root": str(proj_root)})
        )
        wb_vd = det2["draft"]
        main_trk = next(t for t in wb_vd["tracks"] if t["id"] == "trk_main")
        main_trk["segments"].append(
            {
                "id": "sv_new2",
                "start": 4.0,
                "end": 6.0,
                "path": str(mp4_2),
            }
        )
        st_save2, _, save2 = client.post_json("/api/editor/workbench/save", {"draft_key": vd_dk, "draft": wb_vd})
        self.assertEqual(st_save2, 200, f"Save failed for distinct path segment: {save2!r}")

        _, _, rel2 = client.get_json(
            "/api/editor/workbench/draft?" + urllib.parse.urlencode({"draft_key": vd_dk, "project_root": str(proj_root)})
        )
        rel_main = next(t for t in rel2["draft"]["tracks"] if t["id"] == "trk_main")
        seg_new2 = next(s for s in rel_main["segments"] if s["id"] == "sv_new2")
        self.assertNotEqual(seg_new2["material_id"], "mat_vid_1")
        self.assertEqual(seg_new2["name"], "clip2.mp4")
        st_m2, _, raw_m2 = client.get_raw(
            "/api/editor/workbench/media?"
            + urllib.parse.urlencode({"draft_key": vd_dk, "material_id": seg_new2["material_id"]})
        )
        self.assertEqual(st_m2, 200)
        self.assertEqual(raw_m2, b"CLIP_TWO_BYTES")

    def test_b_i3_3_workbench_numeric_validation_lint_guard_and_workstation_content_length(self) -> None:
        assert _HARNESS is not None
        client = _client()

        # 1. Invalid numeric fields in _validate_workbench_draft_payload -> 400 INVALID_DRAFT (not 409)
        bad_cases: list[tuple[str, object]] = [
            ("speed", "abc"),
            ("speed", True),
            ("speed", -1.0),
            ("volume_db", "loud"),
            ("volume_db", False),
            ("volume_db", "NaN"),
            ("in_point", "bad"),
            ("in_point", -0.5),
            ("posX", "bad"),
            ("posY", "Inf"),
            ("scale", "big"),
            ("scale", -10),
            ("rotation", "spin"),
            ("opacity", "half"),
            ("opacity", -5),
        ]
        for field, bad_val in bad_cases:
            bad_draft = {
                "duration": 2.0,
                "export_range": {"start": 0.0, "end": 2.0},
                "tracks": [
                    {
                        "id": "t1",
                        "type": "video",
                        "flag": 0,
                        "segments": [{"id": "s1", "start": 0.0, "end": 2.0, field: bad_val}],
                    }
                ],
            }
            for endpoint in ("/api/editor/workbench/save", "/api/editor/workbench/action"):
                payload = (
                    {"draft_key": "any_key", "draft": bad_draft}
                    if endpoint.endswith("/save")
                    else {"action": "lint", "draft": bad_draft}
                )
                st, _, body = client.post_json(endpoint, payload)
                self.assertEqual(
                    st,
                    400,
                    f"Expected 400 INVALID_DRAFT for {field}={bad_val!r} on {endpoint}, got {st}: {body!r}",
                )
                self.assertEqual(body.get("code"), "INVALID_DRAFT", f"Unexpected code for {field}={bad_val!r}: {body!r}")

        # Valid signed negative fields (volume_db, posX, posY, rotation) must succeed
        ok_signed_draft = {
            "duration": 2.0,
            "export_range": {"start": 0.0, "end": 2.0},
            "tracks": [
                {
                    "id": "t1",
                    "type": "video",
                    "flag": 0,
                    "segments": [
                        {
                            "id": "s1",
                            "start": 0.0,
                            "end": 2.0,
                            "speed": 1.0,
                            "volume_db": -11.0,
                            "in_point": 0.0,
                            "posX": -20.0,
                            "posY": -26.0,
                            "scale": 100.0,
                            "rotation": -45.0,
                            "opacity": 95.0,
                        }
                    ],
                }
            ],
        }
        st_ok, _, ok_body = client.post_json(
            "/api/editor/workbench/action",
            {"action": "lint", "draft": ok_signed_draft},
        )
        self.assertEqual(st_ok, 200, f"Valid signed fields rejected: {ok_body!r}")
        self.assertEqual(ok_body.get("err_code"), 0)

        # 2. Direct Python lint_workbench_draft call with malformed start/end must NOT raise ValueError
        lint_res = lint_workbench_draft(
            None,
            None,
            {"tracks": [{"id": "t1", "segments": [{"id": "s1", "start": "bad", "end": 1.0}]}]},
        )
        self.assertEqual(lint_res.get("err_code"), 1)
        self.assertFalse(lint_res.get("invalid_timeranges_ok", True))
        self.assertGreaterEqual(lint_res.get("invalid_timerange_count", 0), 1)

        # 3. workstation_http._parse_content_length + raw-socket POST across editor endpoints
        #    reject malformed/negative Content-Length cleanly with 400 (no raw int() msg)
        from email.message import Message
        from core.jewelry.workstation_http import _parse_content_length

        for bad_cl in ("abc", "-5"):
            hdrs = Message()
            hdrs["Content-Length"] = bad_cl
            with self.assertRaises(ValueError) as ctx:
                _parse_content_length(hdrs)
            self.assertNotIn("invalid literal for int()", str(ctx.exception))
        dup_hdrs = Message()
        dup_hdrs["Content-Length"] = "10"
        dup_hdrs["Content-Length"] = "20"
        with self.assertRaises(ValueError) as dup_ctx:
            _parse_content_length(dup_hdrs)
        self.assertNotIn("invalid literal for int()", str(dup_ctx.exception))

        parsed = urllib.parse.urlsplit(_HARNESS.base_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        for route in (
            "/api/editor/workbench/action",
            "/api/editor/skills/run",
            "/api/editor/ai-connection/command",
            "/api/settings/save",
        ):
            for bad_cl in ("abc", "-5"):
                raw_req = (
                    f"POST {route} HTTP/1.1\r\n"
                    f"Host: {host}:{port}\r\n"
                    f"Origin: {_HARNESS.base_url}\r\n"
                    f"Content-Type: application/json\r\n"
                    f"Content-Length: {bad_cl}\r\n"
                    f"Connection: close\r\n\r\n"
                ).encode("ascii")
                with socket.create_connection((host, port), timeout=5) as sock:
                    sock.sendall(raw_req)
                    chunks: list[bytes] = []
                    while True:
                        chunk = sock.recv(4096)
                        if not chunk:
                            break
                        chunks.append(chunk)
                raw_resp = b"".join(chunks).decode("utf-8", errors="replace")
                status_line = raw_resp.splitlines()[0] if raw_resp else ""
                self.assertIn("400", status_line, f"Expected 400 for {route} Content-Length={bad_cl}: {raw_resp!r}")
                self.assertNotIn("invalid literal for int()", raw_resp)


if __name__ == "__main__":
    unittest.main()
