from __future__ import annotations

import hashlib
import importlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from draft_ai_agent.draft_store import DraftStore

from .animations import apply_text_animations, apply_video_animations
from .caption_timing import (
    POLICY as CAPTION_POLICY,
)
from .caption_timing import (
    REPORT_NAME as CAPTION_REPORT_NAME,
)
from .caption_timing import (
    add_review_markers,
    layout_captions,
)
from .creative import apply_creative, validate_creative, validate_framing_sources
from .effect_parameters import apply_effect_parameters
from .ledger import SourceLedger
from .material_catalog import catalog as material_catalog
from .media import file_hash, probe_media
from .models import JewelryPlan
from .presentation import (
    add_presentation,
    clean_placeholder_font_paths,
    presentation_for,
    validate_presentation,
)
from .request_editing import prepare_configuration
from .settings import StudioConfiguration
from .transition_pool import require_automation_backend, resolve_transition
from .validation import inspect_native_project, plan_fingerprint, validate_sources
from .workflow import write_json


def mate_library():
    root = Path(__file__).resolve().parents[2] / "capcut-mate" / "src"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    module = importlib.import_module("pyJianYingDraft")
    if not Path(module.__file__).resolve().is_relative_to(root.resolve()):
        raise ValueError("Thư viện draft đã nạp từ repo khác")
    return module


def ensure_native_template(store_root: Path) -> Path:
    template_dir = (store_root / "auto_native_template").resolve()
    project_json = template_dir / "Timelines" / "project.json"
    if project_json.is_file() and (template_dir / "draft_content.json").is_file():
        return template_dir
    draft = mate_library()
    timeline_id = "00000000-0000-4000-8000-000000000001"
    project_id = "00000000-0000-4000-8000-000000000002"
    timeline_dir = template_dir / "Timelines" / timeline_id
    timeline_dir.mkdir(parents=True, exist_ok=True)
    script = draft.ScriptFile(1080, 1920, 30, False)
    content = json.loads(script.dumps())
    content["id"] = timeline_id
    content["name"] = template_dir.name
    content["path"] = str(template_dir)
    content["tracks"] = []
    for key in ("videos", "audios", "effects", "transitions"):
        content.setdefault("materials", {})[key] = []
    content.setdefault("config", {})["maintrack_adsorb"] = True
    write_json(template_dir / "draft_content.json", content)
    write_json(timeline_dir / "draft_content.json", content)
    write_json(
        project_json,
        {
            "id": project_id,
            "main_timeline_id": timeline_id,
            "timelines": [{"id": timeline_id, "update_time": 0}],
            "update_time": 0,
        },
    )
    write_json(
        template_dir / "draft_meta_info.json",
        {
            "draft_id": project_id,
            "draft_name": template_dir.name,
            "draft_fold_path": template_dir.as_posix(),
            "draft_root_path": str(template_dir.parent),
            "draft_need_rename_folder": False,
            "tm_draft_create": 0,
            "tm_draft_modified": 0,
            "tm_duration": 0,
        },
    )
    return template_dir


class MateDraftBuilder:
    def __init__(self, native_template: Path, ledger: SourceLedger):
        resolved = native_template.resolve()
        if not resolved.exists() and resolved.name == "auto_native_template":
            resolved = ensure_native_template(resolved.parent)
        self.template = resolved
        self.store = DraftStore()
        self.ledger = ledger
        _, content = self.store.load(self.template)
        if any(t.get("segments") for t in content.get("tracks", [])):
            raise ValueError("Container CapCut PC mẫu phải trống")
        if any(
            content.get("materials", {}).get(k)
            for k in ("videos", "audios", "effects", "transitions")
        ):
            raise ValueError("Container mẫu còn tài nguyên dự án khác")
        if not (self.template / "Timelines" / "project.json").is_file():
            raise ValueError("Cần container native có Timelines/project.json")

    def build(
        self,
        plan: JewelryPlan,
        destination: Path,
        configuration: StudioConfiguration | None = None,
        *,
        allow_pending_script: bool = False,
        display_name: str | None = None,
        skills=None,
    ) -> dict:
        destination = destination.resolve()
        if (
            configuration is not None
            and plan.configuration_fingerprint != configuration.fingerprint()
        ):
            raise ValueError(
                "Cấu hình request không khớp snapshot đã chốt trong kế hoạch"
            )
        fingerprint = plan_fingerprint(plan)
        manifest_path = destination / "jewelry_manifest.json"
        if destination.exists():
            if manifest_path.is_file():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                if manifest.get("plan_fingerprint") == fingerprint:
                    return self._result(plan, destination, configuration)
            raise FileExistsError("Đích đã có dữ liệu; giữ nguyên, không ghi đè dự án")
        require_automation_backend(configuration)
        validate_sources(plan, configuration, allow_pending_script=allow_pending_script)
        validate_creative(configuration, mate_library(), len(plan.shots))
        validate_framing_sources(plan, configuration)
        validate_presentation(plan, configuration, mate_library())
        self.ledger.reserve(plan)
        draft = mate_library()
        raw_folder = destination.parent / f".{destination.name}_building"
        if raw_folder.exists():
            shutil.rmtree(raw_folder, ignore_errors=True)
        raw_folder.mkdir(parents=True, exist_ok=True)
        assets = raw_folder / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        try:
            staged_hashes: dict[Path, str] = {}
            audio_path = self._stage_voice(plan, assets)
            staged_audio_hash = (
                plan.audio.source_hash
                if str(audio_path.resolve()) == str(Path(plan.audio.source_path).resolve())
                else file_hash(audio_path)
            )
            staged_hashes[audio_path] = staged_audio_hash
            script = draft.ScriptFile(1080, 1920, 30, False)
            script.save_path = str(raw_folder / "generated.json")
            script.add_track(draft.TrackType.audio, "Voice-over")
            audio_material = draft.AudioMaterial(
                str(audio_path), material_name=plan.audio.source_name
            )
            if 0 < plan.audio.original_duration_us - audio_material.duration <= 50_000:
                audio_material.duration = plan.audio.original_duration_us
            voice_volume = 10 ** (plan.mix.voice_gain_db / 20) if plan.mix else 1
            music_volume = 10 ** (plan.mix.music_gain_db / 20) if plan.mix else 0.08
            for span in plan.audio.spans:
                script.add_segment(
                    draft.AudioSegment(
                        audio_material,
                        draft.Timerange(span.target_start_us, span.duration_us),
                        source_timerange=draft.Timerange(
                            span.source_start_us, span.duration_us
                        ),
                        volume=voice_volume,
                    ),
                    "Voice-over",
                )
            script.add_track(
                draft.TrackType.video, "B-roll", absolute_index=0, mute=True
            )
            staged = {}
            for index, shot in enumerate(plan.shots):
                from .broll_fill import is_repeated_broll
                from .product_planning import is_placeholder

                if is_placeholder(plan, shot):
                    path = assets / f"waiting_{shot.asset.sha256[:16]}.mp4"
                    if not path.is_file():
                        shutil.copy2(shot.asset.path, path)
                else:
                    if os.environ.get(
                        "SUNNY_STUDIO_MODE"
                    ) == "editor-local" or is_repeated_broll(plan, shot):
                        path = self._stage_file(
                            Path(shot.asset.path), shot.asset.sha256, assets / "video"
                        )
                    else:
                        path = self._reference_direct_media(
                            Path(shot.asset.path), shot.asset.sha256
                        )
                staged_hashes[path] = shot.asset.sha256
                if shot.asset.sha256 not in staged:
                    vid_mat = draft.VideoMaterial(str(path))
                    if 0 < shot.asset.duration_us - vid_mat.duration <= 50_000:
                        vid_mat.duration = shot.asset.duration_us
                    staged[shot.asset.sha256] = vid_mat
                material = staged[shot.asset.sha256]
                segment = draft.VideoSegment(
                    material,
                    draft.Timerange(shot.target_start_us, shot.duration_us),
                    source_timerange=draft.Timerange(
                        shot.source_start_us, shot.duration_us
                    ),
                    volume=0,
                )
                if shot.transition_name:
                    transition = resolve_transition(shot.transition_name)
                    segment.add_transition(
                        transition, duration=shot.transition_duration_us
                    )
                apply_creative(
                    segment, index, configuration, draft, shot_count=len(plan.shots)
                )
                script.add_segment(segment, "B-roll")
            staged_music_hash = None
            if plan.music_mode != "none":
                music_source = Path(plan.music_path)
                music_path = self._stage_audio(music_source, assets / "music")
                staged_music_hash = file_hash(music_path)
                staged_hashes[music_path] = staged_music_hash
                music_material = draft.AudioMaterial(str(music_path))
                script.add_track(draft.TrackType.audio, "Music")
                total_music_us = int(plan.audio.duration_us)
                src_music_us = int(music_material.duration or 0)
                fade_in_us = min(
                    configuration.automation.music_fade_in_ms * 1000
                    if configuration and configuration.automation
                    else 350000,
                    total_music_us // 4,
                )
                fade_out_us = min(
                    configuration.automation.music_fade_out_ms * 1000
                    if configuration and configuration.automation
                    else 800000,
                    total_music_us // 4,
                )
                if src_music_us <= 0:
                    raise ValueError("File nhạc nền không đọc được thời lượng hợp lệ")
                cursor_us = 0
                tile_idx = 0
                while cursor_us < total_music_us:
                    chunk_us = min(src_music_us, total_music_us - cursor_us)
                    music_seg = draft.AudioSegment(
                        music_material,
                        draft.Timerange(cursor_us, chunk_us),
                        source_timerange=draft.Timerange(0, chunk_us),
                        volume=music_volume,
                    )
                    seg_fi = fade_in_us if tile_idx == 0 else min(150000, chunk_us // 4)
                    seg_fo = fade_out_us if (cursor_us + chunk_us >= total_music_us) else min(150000, chunk_us // 4)
                    music_seg.add_fade(min(seg_fi, chunk_us // 2), min(seg_fo, chunk_us // 2))
                    script.add_segment(music_seg, "Music")
                    cursor_us += chunk_us
                    tile_idx += 1
            add_presentation(
                script,
                plan,
                configuration,
                draft,
                assets,
                lambda src, expected_hash, parent: (
                    self._stage_file(src, expected_hash, parent)
                    if os.environ.get("SUNNY_STUDIO_MODE") == "editor-local"
                    else self._reference_direct_media(src, expected_hash)
                ),
            )
            generated = json.loads(script.dumps())
            clean_placeholder_font_paths(generated)
            apply_video_animations(generated, configuration)
            apply_text_animations(generated, configuration)
            apply_effect_parameters(generated, configuration)
            output = self.store.clone(
                self.template, destination, "", exclude_locks=True
            )
            _, content = self.store.load(output)
            self.store.refresh_clone_identity(output, content)
            for key in ("tracks", "duration", "fps", "canvas_config"):
                content[key] = generated[key]
            content["materials"].update(generated["materials"])
            content["config"]["maintrack_adsorb"] = True
            content["render_index_track_mode_on"] = True
            content["name"], content["path"] = display_name or output.name, str(output)
            request_report = None
            if configuration is not None:
                content, request_report = prepare_configuration(
                    content, configuration, draft
                )
            from .skills import SkillRegistry
            from .skills.builtins.text_effect_pack import extract_auto_keywords

            skills_reg = skills or SkillRegistry(self.ledger.path.parent / "skills_registry.json")
            skill_keywords = extract_auto_keywords(
                plan.caption_script or "",
                list(plan.caption_products or []),
                limit=6,
            )
            has_configured_presentation = presentation_for(configuration) is not None
            has_configured_color = bool(
                configuration
                and any(
                    t.key.startswith(("basic.", "hsl."))
                    for t in (configuration.targets or [])
                )
            )
            hook_out = skills_reg.run_hook(
                "apply_draft",
                {
                    "draft": content,
                    "plan": plan.model_dump(),
                    "assets_dir": str(assets),
                    "keywords": skill_keywords,
                    "allow_video_animations": False,
                    "allow_text_animations": False,
                    "allow_text_highlights": not has_configured_presentation,
                    "allow_color_adjustment": not has_configured_color,
                    "has_configured_color": has_configured_color,
                },
            )
            if isinstance(hook_out.get("draft"), dict):
                content = hook_out["draft"]
            assets_resolved = assets.resolve()
            assets_target = (output / "assets").resolve()
            if any(assets.iterdir()):
                if (
                    not assets_resolved.is_relative_to(raw_folder.resolve())
                    or assets_target.parent != output.resolve()
                    or assets_target.exists()
                ):
                    raise ValueError(
                        "Đường dẫn tài nguyên di chuyển chưa hợp lệ; giữ nguyên để kiểm tra"
                    )
                shutil.move(str(assets_resolved), str(assets_target))
            known_file_hashes: dict[str, tuple[int, int, str]] = {}
            for orig_path, digest in staged_hashes.items():
                resolved_orig = orig_path.resolve()
                if resolved_orig.is_relative_to(assets_resolved):
                    final_path = (assets_target / resolved_orig.relative_to(assets_resolved)).resolve()
                else:
                    final_path = resolved_orig
                if final_path.is_file():
                    st = final_path.stat()
                    known_file_hashes[str(final_path)] = (st.st_size, st.st_mtime_ns, digest)
            content, _ = self.store._rewrite_value(
                content, {str(raw_folder), raw_folder.as_posix()}, str(output)
            )
            voice_report = self._apply_native_voice_layers(
                content, output, configuration, draft
            )
            caption_report_hash = ""
            presentation = presentation_for(configuration)
            if presentation and presentation.captions.enabled:
                caption_report = layout_captions(
                    plan.audio,
                    presentation.captions,
                    plan.caption_script,
                    timing_source=plan.caption_timing_source,
                    products=plan.caption_products,
                    title_case=presentation.product_title_case is not False,
                ).report()
                caption_report["plan_fingerprint"] = fingerprint
                add_review_markers(content, caption_report)
                caption_report_path = output / CAPTION_REPORT_NAME
                write_json(caption_report_path, caption_report)
                caption_report_hash = file_hash(caption_report_path)
            from .product_planning import add_source_markers

            add_source_markers(content, plan)
            self.store.synchronize_after_edit(
                output, content, display_name=content["name"]
            )
            if request_report is not None:
                if voice_report is not None:
                    request_report["voice_layers_applied"] = voice_report
                write_json(output / "jewelry_request_edit.json", request_report)
            write_json(
                manifest_path,
                {
                    "plan_fingerprint": fingerprint,
                    "job_id": plan.job_id,
                    "batch_id": plan.batch_id,
                    "source_audio_hash": plan.audio.source_hash,
                    "staged_audio_hash": staged_audio_hash,
                    "staged_music_hash": staged_music_hash,
                    "source_broll_hashes": sorted(staged),
                    "caption_timing_policy": CAPTION_POLICY,
                    "caption_review_sha256": caption_report_hash,
                    "pc_preset_status": "draft_applied_pc_review_pending"
                    if request_report
                    else "pending_ui_multiselection",
                    "configuration_fingerprint": configuration.fingerprint()
                    if configuration
                    else "",
                    "exported": False,
                },
            )
            return self._result(
                plan,
                output,
                configuration,
                known_file_hashes=known_file_hashes,
                skip_reread_check=True,
            )
        finally:
            shutil.rmtree(raw_folder, ignore_errors=True)

    def _result(
        self,
        plan: JewelryPlan,
        output: Path,
        configuration: StudioConfiguration | None = None,
        *,
        known_file_hashes: dict[str, tuple[int, int, str]] | None = None,
        skip_reread_check: bool = False,
    ) -> dict:
        inspection = inspect_native_project(
            plan,
            output,
            configuration=configuration,
            known_file_hashes=known_file_hashes,
            skip_reread_check=skip_reread_check,
        )
        report_path = output / "jewelry_request_edit.json"
        if report_path.is_file():
            report = json.loads(report_path.read_text(encoding="utf-8"))
            inspection["request_editing"] = {
                "backend": report["backend"],
                "configuration_fingerprint": report["configuration_fingerprint"],
                "applied_count": len(report["applied_targets"]),
                "pending_targets": report["pending_targets"],
                "report_path": str(report_path),
                "native_engine_verified": False,
                "pc_review_required": True,
            }
        write_json(output / "jewelry_structural_check.json", inspection)
        if not inspection["structural_passed"]:
            raise ValueError(
                "Dự án chưa đạt kiểm tra cấu trúc: " + "; ".join(inspection["issues"])
            )
        return {
            "state": "pc_review",
            "project_path": str(output),
            "verification": inspection,
            "exported": False,
        }

    @staticmethod
    def _apply_native_voice_layers(
        content: dict,
        output: Path,
        configuration: StudioConfiguration | None,
        draft_module,
    ) -> dict | None:
        if not (
            configuration
            and configuration.automation
            and configuration.automation.voice.layers
        ):
            return None
        layers = [
            str(r).strip()
            for r in configuration.automation.voice.layers
            if str(r).strip()
        ][:2]
        if not layers:
            return None
        voice_tracks = [
            t
            for t in content.get("tracks", [])
            if t.get("type") == "audio" and t.get("name") == "Voice-over"
        ]
        if not voice_tracks:
            return None
        voice_seg_ids = [
            s["id"] for s in voice_tracks[0].get("segments", []) if s.get("id")
        ]
        if not voice_seg_ids:
            return None
        vc_titles = {
            item.resource_id: item.title for item in material_catalog("voice-change")
        }
        vc_mod = importlib.import_module(f"{draft_module.__name__}.voice_compound")
        if len(layers) == 1:
            rid = layers[0]
            title = vc_titles.get(rid, rid)
            for sid in voice_seg_ids:
                vc_mod.apply_or_update_voice_filter(
                    content,
                    filter_name_or_id=title,
                    resource_id=rid,
                    segment_id=sid,
                    enabled=True,
                )
            return {
                "mode": "1_layer",
                "layers": [{"resource_id": rid, "title": title}],
            }
        rid1, rid2 = layers[0], layers[1]
        title1, title2 = vc_titles.get(rid1, rid1), vc_titles.get(rid2, rid2)
        for sid in voice_seg_ids:
            vc_mod.apply_or_update_voice_filter(
                content,
                filter_name_or_id=title1,
                resource_id=rid1,
                segment_id=sid,
                enabled=True,
            )
        comp = vc_mod.create_audio_compound_clip(
            content,
            draft_dir=str(output),
            segment_ids=voice_seg_ids,
            compound_name="Clip ghép1",
            render_combination_audio=True,
        )
        vc_mod.apply_or_update_voice_filter(
            content,
            filter_name_or_id=title2,
            resource_id=rid2,
            segment_id=comp["compound_segment_id"],
            enabled=True,
        )
        return {
            "mode": "2_layer",
            "layers": [
                {"resource_id": rid1, "title": title1},
                {"resource_id": rid2, "title": title2},
            ],
            "compound_segment_id": comp["compound_segment_id"],
            "subdraft_id": comp["subdraft_id"],
            "combination_audio_path": comp["combination_audio_path"],
        }

    @staticmethod
    def _reference_direct_media(source: Path, expected_hash: str) -> Path:
        if not source.is_file() or file_hash(source) != expected_hash:
            raise ValueError("Bản sao media không khớp nguồn; giữ lại để kiểm tra")
        return source

    @staticmethod
    def _stage_file(source: Path, expected_hash: str, parent: Path) -> Path:
        target = parent / expected_hash[:16] / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if file_hash(target) != expected_hash:
                raise ValueError("Bản sao media không khớp nguồn; giữ lại để kiểm tra")
            return target
        if not source.is_file():
            raise ValueError("Bản sao media không khớp nguồn; giữ lại để kiểm tra")
        try:
            if file_hash(source) != expected_hash:
                raise ValueError("Bản sao media không khớp nguồn; giữ lại để kiểm tra")
            os.link(source, target)
            return target
        except OSError:
            tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
            digest = hashlib.sha256()
            try:
                with source.open("rb") as src_f, tmp.open("wb") as dst_f:
                    while chunk := src_f.read(4 * 1024 * 1024):
                        digest.update(chunk)
                        dst_f.write(chunk)
                if digest.hexdigest() != expected_hash:
                    raise ValueError(
                        "Bản sao media không khớp nguồn; giữ lại để kiểm tra"
                    )
                shutil.copystat(source, tmp)
                tmp.replace(target)
            finally:
                try:
                    tmp.unlink(missing_ok=True)
                except PermissionError:
                    os.chmod(tmp, stat.S_IWRITE)
                    tmp.unlink(missing_ok=True)
        return target

    def _stage_voice(self, plan: JewelryPlan, assets: Path) -> Path:
        return self._stage_audio(Path(plan.audio.source_path), assets / "audio")

    @staticmethod
    def _stage_audio(source: Path, parent: Path) -> Path:
        asset = probe_media(source)
        has_video = bool(asset.width or asset.height)
        if not has_video:
            return source
        target = parent / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-n",
                "-i",
                str(source),
                "-map",
                "0:a:0",
                "-vn",
                "-c:a",
                "copy",
                str(target),
            ],
            check=True,
            capture_output=True,
            timeout=120,
        )

        def stream_hash(path: Path) -> bytes:
            return subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-i",
                    str(path),
                    "-map",
                    "0:a:0",
                    "-c:a",
                    "copy",
                    "-f",
                    "hash",
                    "-hash",
                    "sha256",
                    "-",
                ],
                check=True,
                capture_output=True,
                timeout=90,
            ).stdout.strip()

        if stream_hash(source) != stream_hash(target):
            raise ValueError(
                "Luồng audio sau tách không còn nguyên gốc; chưa dựng timeline"
            )
        return target
