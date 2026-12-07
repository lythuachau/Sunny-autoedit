from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from time import sleep
from uuid import uuid4

from .audio import plan_audio_edits
from .media import (
    file_hash,
    input_path,
    prepare_audio,
    probe_media,
    quiet_waveform_guard,
)
from .providers import AudioProviders, ProviderCache, environment_key


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_text(
            json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        for attempt in range(5):
            try:
                temporary.replace(path)
                break
            except PermissionError as error:
                if os.name != "nt" or error.winerror not in {5, 32, 33} or attempt == 4:
                    raise
                sleep(0.02 * (attempt + 1))
    finally:
        temporary.unlink(missing_ok=True)


def preflight() -> dict:
    from .request_editing import capabilities

    return {
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "ffprobe": bool(shutil.which("ffprobe")),
        "GROQ_API_KEY": bool(environment_key("GROQ_API_KEY")),
        "AUDIOLAB_KEY": bool(environment_key("AUDIOLAB_KEY")),
        "ELEVENLABS_API_KEY": bool(environment_key("ELEVENLABS_API_KEY")),
        "export_automatic": False,
        "request_editing": capabilities(),
    }


def analyze_source(
    source_path: str,
    work_root: Path,
    *,
    approved_external: bool,
    pilot_without_sheet_approval: str = "",
    without_sheet_approval: str = "",
    script_text: str = "",
    artifact_root: Path | None = None,
) -> dict:
    if not script_text.strip() and not (
        pilot_without_sheet_approval.strip() or without_sheet_approval.strip()
    ):
        raise ValueError("Cần kịch bản hoặc ngoại lệ cho video thử trước khi gọi API")
    source = probe_media(input_path(source_path))
    folder = (artifact_root or work_root) / "audio" / source.sha256
    folder.mkdir(parents=True, exist_ok=True)
    write_json(folder / "source.json", source.model_dump())
    chunks = prepare_audio(source, folder)
    if file_hash(Path(source.path)) != source.sha256:
        raise ValueError("Nguồn đã thay đổi trong khi chuẩn bị audio")
    provider = AudioProviders(ProviderCache(work_root / "cache"))
    try:
        transcript = provider.transcribe(source, chunks, approved=approved_external)
        write_json(folder / "transcript.json", transcript.model_dump())
        if script_text.strip():
            from .scripts import compare_script

            report = compare_script(transcript, script_text)
            write_json(folder / "script_comparison.json", report)
            sheet_status = report["status"]
        else:
            sheet_status = (
                "not_provided" if without_sheet_approval else "pilot_exception"
            )
        speech = provider.speech_regions(source, chunks, approved=approved_external)
        write_json(folder / "speech.json", speech.model_dump())
        plan = plan_audio_edits(
            source.path,
            transcript,
            speech,
            sheet_status=sheet_status,
            sheet_exception=without_sheet_approval or pilot_without_sheet_approval,
            waveform_guard=quiet_waveform_guard(chunks),
        )
        write_json(folder / "audio_plan.json", plan.model_dump())
        result = {
            "state": "needs_review"
            if sheet_status == "needs_review"
            else "audio_ready",
            "source": source.path,
            "source_name": source.file_name,
            "source_hash": source.sha256,
            "original_duration_us": source.duration_us,
            "edited_duration_us": plan.duration_us,
            "audio_parts": len(plan.spans),
            "removed_regions": len(plan.removed),
            "sheet_status": sheet_status,
            "warnings": plan.warnings,
            "timing_boundary_adjustments": len(plan.boundary_adjustments),
            "audio_plan_path": str((folder / "audio_plan.json").resolve()),
            "analysis_folder": str(folder.resolve()),
            "exported": False,
        }
        write_json(folder / "result.json", result)
        return result
    finally:
        provider.session.close()
