from __future__ import annotations

import hashlib
import json
import subprocess
import time
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image, ImageDraw

from core.jewelry.context_cards import (
    ContextCard,
    ContextCardStore,
    QualityMetrics,
    SinglePassNasSyncer,
    compute_reference_histogram,
    generate_contact_sheet_and_quality,
    stream_sha256,
)
from core.jewelry.folder_intake import (
    FolderIntakeService,
    apply_stt_glossary,
    scan_folder,
)
from core.jewelry.project import ProjectT


def _make_wav(path: Path, seconds: float = 4.0) -> None:
    rate = 44100
    n = int(rate * seconds)
    t = np.linspace(0, seconds, n, endpoint=False)
    samples = (np.sin(2 * np.pi * 440.0 * t) * 12000).astype(np.int16)
    stereo = np.column_stack((samples, samples)).flatten()
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(stereo.tobytes())


def _make_mp4(
    path: Path,
    *,
    width: int = 360,
    height: int = 640,
    duration_s: float = 5.0,
    color: str = "gold",
    noisy_texture: bool = True,
) -> None:
    if noisy_texture:
        src_filter = f"testsrc2=size={width}x{height}:rate=30:duration={duration_s}"
    else:
        src_filter = f"color=c={color}:s={width}x{height}:r=30:d={duration_s}"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            src_filter,
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-an",
            "-y",
            str(path),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )


def _make_mov_with_audio(path: Path, *, duration_s: float = 4.0) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=360x640:rate=30:duration={duration_s}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={duration_s}",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "96k",
            "-shortest",
            "-y",
            str(path),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )


def _make_jpg(path: Path, color: tuple[int, int, int] = (230, 190, 90), *, sharp: bool = True) -> None:
    img = Image.new("RGB", (320, 480), color)
    if sharp:
        draw = ImageDraw.Draw(img)
        for step in range(20, 300, 18):
            draw.rectangle([step, step, step + 30, step + 60], outline=(30, 30, 30), width=3)
    img.save(path, format="JPEG", quality=92)


def test_stt_glossary_replacements_and_canonical_case() -> None:
    glossary = "mốt => Mohs\nti xô => TISO\nThạch Anh Tóc Vàng"
    raw = "Đây là độ cứng mốt của đá thạch anh tóc vàng dùng máy ti xô."
    fixed = apply_stt_glossary(raw, glossary)
    assert "Mohs" in fixed
    assert "TISO" in fixed
    assert "Thạch Anh Tóc Vàng" in fixed
    assert "mốt" not in fixed.casefold()


def test_scan_folder_dedup_versions_junk_and_empty_txt(tmp_path: Path) -> None:
    root = tmp_path / "raw_shoot"
    root.mkdir()
    sub_a = root / "17.11"
    sub_b = root / "brol"
    sub_a.mkdir()
    sub_b.mkdir()

    # Exact duplicate MD5 pair
    a1 = root / "con_thach.mp3"
    _make_wav(a1, seconds=6.0)
    a2 = root / "con_thach (2).mp3"
    a2.write_bytes(a1.read_bytes())

    # Newer vs older version family
    old_v = root / "may_do_moi.wav"
    new_v = root / "may_do_moi (1).wav"
    _make_wav(old_v, seconds=12.0)
    _make_wav(new_v, seconds=11.5)
    old_ts = time.time() - 120
    new_ts = time.time() - 10
    import os
    os.utime(old_v, (old_ts, old_ts))
    os.utime(new_v, (new_ts, new_ts))

    # Short <5s clip
    short_clip = root / "day_la_tha.wav"
    _make_wav(short_clip, seconds=2.5)

    # Empty script + junk file + real media
    (root / "Kich ban doi chieu.txt").write_text("", encoding="utf-8")
    (sub_a / "temp.sendanywhere").write_bytes(b"incomplete")
    _make_mp4(sub_a / "IMG_0001.MOV", duration_s=4.5)
    _make_jpg(sub_b / "IMG_0002.JPG")

    report = scan_folder(str(root))
    assert report["ok"] is True
    assert report["media_summary"]["videos"] == 1
    assert report["media_summary"]["images"] == 1
    assert report["media_summary"]["skipped_junk_count"] == 1
    assert report["scripts"][0]["is_empty"] is True

    by_name = {a["name"]: a for a in report["audios"]}
    assert by_name["con_thach (2).mp3"]["is_exact_duplicate"] is True
    assert by_name["con_thach (2).mp3"]["recommended_selected"] is False
    assert by_name["may_do_moi.wav"]["superseded_by"] == "may_do_moi (1).wav"
    assert by_name["may_do_moi (1).wav"]["recommended_selected"] is True
    assert by_name["day_la_tha.wav"]["short_clip_warning"] is True


def test_context_card_contact_sheet_quality_and_nas_single_pass_sync(tmp_path: Path) -> None:
    store_root = tmp_path / "store"
    nas_root = tmp_path / "nas_proj"
    nas_root.mkdir()
    proj = ProjectT(str(nas_root))

    vid = tmp_path / "clip_good.mp4"
    _make_mp4(vid, duration_s=6.0, noisy_texture=True)
    black_vid = tmp_path / "clip_black.mp4"
    _make_mp4(black_vid, duration_s=3.0, color="black", noisy_texture=False)

    sha_good, size_good = stream_sha256(vid)
    cards_store = ContextCardStore(store_root)
    sheet_good, q_good, wins_good, hist_good = generate_contact_sheet_and_quality(
        vid, sha_good, cards_store.sheets_dir, media_type="video", duration_us=6_000_000
    )
    assert sheet_good.is_file()
    assert sheet_good.stat().st_size < 120_000
    assert q_good.passed is True
    assert wins_good and wins_good[0].start_us >= 0
    assert len(hist_good) == 24

    sha_bad, _ = stream_sha256(black_vid)
    _, q_bad, _, _ = generate_contact_sheet_and_quality(
        black_vid, sha_bad, cards_store.sheets_dir, media_type="video", duration_us=3_000_000
    )
    assert q_bad.passed is False

    card = ContextCard(
        sha256=sha_good,
        original_file_name="clip_good.mp4",
        source_folder_hint="17.11",
        media_type="video",
        size_bytes=size_good,
        duration_us=6_000_000,
        width=360,
        height=640,
        orientation="portrait",
        subject="Vòng thạch anh tóc vàng",
        scene_summary="Cận cảnh tay đeo vòng đá vàng dưới ánh nắng",
        tags=["can_canh", "thach_anh_toc_vang"],
        best_windows=wins_good,
        quality=q_good,
        relevance="matched",
    )
    cards_store.upsert(card)
    found = cards_store.search("thach anh")
    assert len(found) == 1 and found[0].sha256 == sha_good

    syncer = SinglePassNasSyncer(cards_store)
    job_id = syncer.enqueue(
        proj,
        [{"sha256": sha_good, "path": str(vid), "file_name": "clip_good.mp4", "size_bytes": size_good, "width": 360, "height": 640, "duration_us": 6_000_000}],
        [card],
    )
    for _ in range(40):
        st = syncer.status(job_id)
        if st and st["status"] in {"done", "partial", "failed"}:
            break
        time.sleep(0.05)
    st = syncer.status(job_id)
    assert st["status"] == "done"
    assert st["copied"] == 1
    assert st["reused"] == 0
    target_nas_file = proj.root / "01_NGUỒN" / "BROLL" / "_ASSETS" / sha_good[:2] / f"{sha_good}.mp4"
    assert target_nas_file.is_file()
    assert (proj.root / "02_DANH_MỤC" / "SOURCE_CATALOG" / "context_cards.json").is_file()
    assert (proj.root / "02_DANH_MỤC" / "SOURCE_CATALOG" / "contact_sheets" / f"{sha_good}.jpg").is_file()

    # Second run deduplicates without copying bytes over LAN
    job_id_2 = syncer.enqueue(
        proj,
        [{"sha256": sha_good, "path": str(vid), "file_name": "clip_good.mp4", "size_bytes": size_good}],
        [card],
    )
    for _ in range(40):
        st2 = syncer.status(job_id_2)
        if st2 and st2["status"] in {"done", "partial", "failed"}:
            break
        time.sleep(0.05)
    st2 = syncer.status(job_id_2)
    assert st2["status"] == "done"
    assert st2["copied"] == 0
    assert st2["reused"] == 1
    assert st2["bytes_saved_dedup"] == size_good


def test_folder_intake_analyze_storyboard_and_build_draft(tmp_path: Path) -> None:
    store_root = tmp_path / "studio_store"
    nas_root = tmp_path / "nas_proj"
    raw_dir = tmp_path / "folder_111926"
    drafts_out = tmp_path / "capcut_drafts"
    raw_dir.mkdir()
    nas_root.mkdir()
    ProjectT(str(nas_root))

    voice_a = raw_dir / "hook.wav"
    voice_b = raw_dir / "body.wav"
    _make_wav(voice_a, seconds=2.0)
    _make_wav(voice_b, seconds=3.5)

    good_vid = raw_dir / "IMG_1001.MOV"
    _make_mp4(good_vid, width=640, height=360, duration_s=5.0, noisy_texture=True)  # landscape
    good_img = raw_dir / "IMG_1002.JPG"
    _make_jpg(good_img, color=(225, 180, 80), sharp=True)
    bad_black = raw_dir / "IMG_9999_dark.MOV"
    _make_mp4(bad_black, duration_s=2.5, color="black", noisy_texture=False)

    ref_img = tmp_path / "ref_gold.jpg"
    _make_jpg(ref_img, color=(225, 180, 80), sharp=True)
    assert len(compute_reference_histogram(ref_img)) == 24

    cards_store = ContextCardStore(store_root)
    studio_stub = SimpleNamespace(
        store_root=store_root,
        default_project_root=str(nas_root),
        context_cards=cards_store,
        nas_syncer=SinglePassNasSyncer(cards_store),
        _load_form_preferences=lambda: {
            "stt_glossary": "mốt => Mohs\nThạch Anh Tóc Vàng",
            "bgm_library_dir": "",
            "sfx_library_dir": "",
            "folder_intake_auto_run": False,
        },
    )
    service = FolderIntakeService(studio_stub)
    sess = service.start_analyze(
        {
            "folder_path": str(raw_dir),
            "project_root": str(nas_root),
            "selected_audios": [str(voice_a), str(voice_b)],
            "audio_mode": "concat",
            "script_override": "Đây là thang đo mốt của thạch anh tóc vàng. Nét sáng tự nhiên.",
            "reference_paths": [str(ref_img)],
            "subject_note": "Thạch Anh Tóc Vàng",
            "style_preset": "tiktok_fast",
            "offline": True,
            "sync_to_nas": True,
        }
    )

    for _ in range(120):
        cur = service.get_session(sess["id"])
        if cur["status"] in {"ready", "failed"}:
            break
        time.sleep(0.1)
    ready = service.get_session(sess["id"])
    assert ready["status"] == "ready", f"Analyze failed: {ready.get('error')}"
    sb = ready["storyboard"]
    assert sb["stats"]["rejected_count"] >= 1
    # Strict rule: never assign rejected clip into storyboard
    rejected_set = set(sb["rejected_shas"])
    for beat in sb["beats"]:
        assert beat["primary_sha"] not in rejected_set
        assert "Mohs" in beat["text"] or "Cảnh" in beat["text"] or "Nét" in beat["text"]

    # Build draft with custom beat swap to JPG to verify Ken Burns + real draft output
    res = service.build_from_storyboard(
        sess["id"],
        beat_overrides=[{"beat_index": 0, "primary_sha": next(s for s, c in sb["cards"].items() if c["media_type"] == "image")}],
        drafts_root=drafts_out,
        sync_to_nas=True,
    )
    assert res["ok"] is True
    draft_dir = Path(res["draft_path"])
    assert (draft_dir / "draft_content.json").is_file()
    content = json.loads((draft_dir / "draft_content.json").read_text(encoding="utf-8"))
    track_types = [t.get("type") for t in content.get("tracks", [])]
    assert "video" in track_types and "audio" in track_types and "text" in track_types
    assert res["nas_sync_job_id"]
    for _ in range(40):
        nst = studio_stub.nas_syncer.status(res["nas_sync_job_id"])
        if nst and nst["status"] in {"done", "partial", "failed"}:
            break
        time.sleep(0.05)
    assert studio_stub.nas_syncer.status(res["nas_sync_job_id"])["status"] == "done"


def test_mov_video_as_voice_detection_extraction_and_broll_exclusion(tmp_path: Path) -> None:
    import pytest

    store_root = tmp_path / "studio_store"
    nas_root = tmp_path / "nas_proj"
    raw_dir = tmp_path / "shoot_mov_voice"
    broll_dir = raw_dir / "brol"
    drafts_out = tmp_path / "capcut_drafts"
    broll_dir.mkdir(parents=True)
    nas_root.mkdir()
    ProjectT(str(nas_root))

    voice_mov = raw_dir / "ghi_am_vong_da.MOV"
    silent_mov = broll_dir / "silent_broll.MOV"
    good_broll = broll_dir / "IMG_2001.MOV"
    _make_mov_with_audio(voice_mov, duration_s=3.5)
    _make_mp4(silent_mov, duration_s=4.0, noisy_texture=True)
    _make_mp4(good_broll, duration_s=4.5, noisy_texture=True)

    # Scan folder with NO .mp3/.wav — only .MOV voice + B-roll
    report = scan_folder(str(raw_dir))
    assert len(report["audios"]) >= 1
    by_name = {a["name"]: a for a in report["audios"]}
    assert "ghi_am_vong_da.MOV" in by_name
    assert by_name["ghi_am_vong_da.MOV"]["is_video_voice"] is True
    assert by_name["ghi_am_vong_da.MOV"]["has_audio"] is True
    assert by_name["ghi_am_vong_da.MOV"]["recommended_selected"] is True
    assert len(report["video_candidates"]) >= 2

    cards_store = ContextCardStore(store_root)
    studio_stub = SimpleNamespace(
        store_root=store_root,
        default_project_root=str(nas_root),
        context_cards=cards_store,
        nas_syncer=SinglePassNasSyncer(cards_store),
        _load_form_preferences=lambda: {
            "stt_glossary": "mốt => Mohs",
            "bgm_library_dir": "",
            "sfx_library_dir": "",
            "folder_intake_auto_run": False,
        },
    )
    service = FolderIntakeService(studio_stub)

    # Silent video must raise clear ValueError when inspected as voice
    with pytest.raises(ValueError, match="không có luồng âm thanh"):
        service.inspect_voice_paths([str(silent_mov)])

    # Valid .MOV voice returns metadata with is_video_voice=True
    inspected = service.inspect_voice_paths([str(voice_mov)])
    assert len(inspected) == 1
    assert inspected[0]["is_video_voice"] is True

    # Full analyze + draft build using .MOV voice: voice .MOV must be excluded from B-roll!
    sess = service.start_analyze(
        {
            "folder_path": str(raw_dir),
            "project_root": str(nas_root),
            "selected_audios": [str(voice_mov)],
            "audio_mode": "concat",
            "script_override": "Đo độ cứng mốt của vòng đá tự nhiên.",
            "style_preset": "jewelry_luxury",
            "offline": True,
            "sync_to_nas": False,
        }
    )
    for _ in range(120):
        cur = service.get_session(sess["id"])
        if cur["status"] in {"ready", "failed"}:
            break
        time.sleep(0.1)
    ready = service.get_session(sess["id"])
    assert ready["status"] == "ready", f"Analyze failed: {ready.get('error')}"
    sb = ready["storyboard"]
    broll_names = {c["original_file_name"] for c in sb["cards"].values()}
    assert "ghi_am_vong_da.MOV" not in broll_names

    res = service.build_from_storyboard(sess["id"], drafts_root=drafts_out, sync_to_nas=False)
    assert res["ok"] is True
    content = json.loads((Path(res["draft_path"]) / "draft_content.json").read_text(encoding="utf-8"))
    track_types = [t.get("type") for t in content.get("tracks", [])]
    assert "audio" in track_types and "video" in track_types and "text" in track_types


def test_auto_title_from_script_and_audio_only_pending_without_hash_conflict(tmp_path: Path) -> None:
    from datetime import date
    from core.jewelry.project import ContentSubmission, derive_smart_title

    nas_root = tmp_path / "nas_proj"
    nas_root.mkdir()
    proj = ProjectT(str(nas_root))

    voice_a = tmp_path / "voice_raw_take1.wav"
    _make_wav(voice_a, seconds=2.5)

    # 1. Explicit script heading + empty title -> takes title directly from script heading
    pkt_script = proj.submit_content(
        voice_a,
        ContentSubmission(
            production_date=date(2026, 11, 27),
            script="Tiêu đề: Độ cứng Mohs của Thạch Anh Tóc Vàng\nHôm nay mình kiểm tra độ cứng viên đá...",
            title="",
            allow_empty_script=True,
        ),
    )
    assert pkt_script["title"] == "Độ cứng Mohs của Thạch Anh Tóc Vàng"
    assert pkt_script["title_source"] == "script"
    assert pkt_script["title_auto_pending"] is False
    # Calling auto-title updater must NOT overwrite script-derived title
    kept = proj.update_content_auto_title(pkt_script["content_id"], "Should Not Overwrite")
    assert kept is not None and kept["title"] == "Độ cứng Mohs của Thạch Anh Tóc Vàng"

    # 2. Blank title & blank script + attached audio -> saves cleanly as auto_pending_audio
    pkt_audio = proj.submit_content(
        voice_a,
        ContentSubmission(
            production_date=date(2026, 11, 27),
            script="",
            title="",
            allow_empty_script=True,
        ),
    )
    assert pkt_audio["has_audio"] is True
    assert pkt_audio["title"] == "voice_raw_take1"
    assert pkt_audio["title_source"] == "auto_pending_audio"
    assert pkt_audio["title_auto_pending"] is True
    orig_script_hash = pkt_audio["script_hash"]

    # After listening to audio, auto-title updates title cleanly without altering script_hash
    heard_title = derive_smart_title("Hook: Cách phân biệt vòng đá thạch anh tóc vàng tự nhiên. Nghe rất dễ nhớ.")
    updated = proj.update_content_auto_title(
        pkt_audio["content_id"], heard_title, transcript_preview="Cách phân biệt vòng đá thạch anh..."
    )
    assert updated is not None
    assert updated["title"] == "Cách phân biệt vòng đá thạch anh tóc vàng tự nhiên"
    assert updated["title_source"] == "auto_from_audio"
    assert updated["title_auto_pending"] is False
    assert updated["script_hash"] == orig_script_hash

    # 3. User-entered title always wins and never gets overwritten
    pkt_user = proj.submit_content(
        voice_a,
        ContentSubmission(
            production_date=date(2026, 11, 27),
            script="",
            title="Tiêu đề anh tự đặt",
            allow_empty_script=True,
        ),
    )
    assert pkt_user["title"] == "Tiêu đề anh tự đặt"
    assert pkt_user["title_source"] == "user"
    assert pkt_user["title_auto_pending"] is False
