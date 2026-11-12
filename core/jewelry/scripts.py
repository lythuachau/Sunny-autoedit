from __future__ import annotations

import csv
import difflib
import hashlib
import re
from pathlib import Path

from .models import ScriptReview, Transcript


def normalized_tokens(text: str) -> list[str]:
    return re.findall(r"\w+(?:[.,]\d+)*", text.casefold(), flags=re.UNICODE)


def compare_script(transcript: Transcript, script: str) -> dict:
    original, expected = normalized_tokens(transcript.text), normalized_tokens(script)
    differences = []
    for operation, a, b, c, d in difflib.SequenceMatcher(
        None, original, expected, autojunk=False
    ).get_opcodes():
        if operation != "equal":
            differences.append(
                {
                    "operation": operation,
                    "transcript_tokens": original[a:b],
                    "script_tokens": expected[c:d],
                    "raw_range": [a, b],
                    "script_range": [c, d],
                }
            )
    return {
        "status": "needs_review" if differences else "matched",
        "raw_text": transcript.text,
        "script_text": script,
        "differences": differences,
        "corrected_text": None,
        "timestamps_rewritten": False,
        "transcript_hash": hashlib.sha256(
            transcript.model_dump_json().encode()
        ).hexdigest(),
        "script_hash": hashlib.sha256(script.encode()).hexdigest(),
    }


def apply_script_review(
    transcript: Transcript, script: str, review: ScriptReview
) -> dict:
    report = compare_script(transcript, script)
    if (review.transcript_hash, review.script_hash) != (
        report["transcript_hash"],
        report["script_hash"],
    ):
        raise ValueError("Transcript/kịch bản đã đổi; đối chiếu lại trước khi chốt")
    differences = report["differences"]
    indexes = [d.difference_index for d in review.decisions]
    if sorted(indexes) != list(range(len(differences))):
        raise ValueError("Cần xử lý đúng một lần từng chênh lệch kịch bản")
    decisions = {d.difference_index: d for d in review.decisions}
    corrected = normalized_tokens(transcript.text)
    for index in reversed(range(len(differences))):
        decision, difference = decisions[index], differences[index]
        if decision.resolution == "keep_spoken":
            if not decision.user_approval.strip():
                raise ValueError("Lời đọc khác kịch bản cần người dùng duyệt cụ thể")
            continue
        start, stop = difference["raw_range"]
        corrected[start:stop] = difference["script_tokens"]
    report.update(
        {
            "status": "reviewed",
            "corrected_text": " ".join(corrected),
            "correction_scope": "semantic_text_only; original word text and timestamps retained",
            "review": review.model_dump(),
        }
    )
    return report


def read_script_rows(
    path: Path, *, audio_column: str, script_column: str, tab: str = ""
) -> dict[str, str]:
    if path.suffix.casefold() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            headers = reader.fieldnames or []
            if not headers or len(headers) != len(set(headers)):
                raise ValueError("CSV thiếu tiêu đề hoặc có cột trùng")
            rows = list(reader)
            if any(None in row for row in rows):
                raise ValueError("CSV có hàng nhiều cột hơn tiêu đề")
    elif path.suffix.casefold() == ".xlsx":
        import openpyxl
        from openpyxl.xml import DEFUSEDXML

        if not DEFUSEDXML:
            raise ValueError("Cần bật defusedxml để đọc kịch bản XLSX")

        with path.open("rb") as stream:
            workbook = openpyxl.load_workbook(stream, read_only=True, data_only=True)
            try:
                if not tab and len(workbook.sheetnames) != 1:
                    raise ValueError("Workbook có nhiều tab; cần chọn tab kịch bản")
                if tab and tab not in workbook.sheetnames:
                    raise ValueError("Tab kịch bản không có trong workbook")
                sheet = workbook[tab or workbook.sheetnames[0]]
                values = sheet.iter_rows(values_only=True)
                headers = next(values, ())
                if len(headers) != len(set(headers)):
                    raise ValueError("Sheet có tiêu đề cột trùng")
                rows = [dict(zip(headers, row)) for row in values]
            finally:
                workbook.close()
    else:
        raise ValueError(
            "Dùng CSV/XLSX; link sheet riêng tư cần đọc qua connector trước"
        )
    result = {}
    for row in rows:
        if not any(value is not None and str(value).strip() for value in row.values()):
            continue
        if audio_column not in row or script_column not in row:
            raise ValueError("Tên cột audio/kịch bản chưa khớp sheet")
        audio, script = (
            str(row[audio_column] or "").strip(),
            str(row[script_column] or "").strip(),
        )
        if not audio or not script:
            raise ValueError("Hàng kịch bản thiếu tên audio hoặc lời đọc")
        key = audio.casefold()
        if key in result:
            raise ValueError("Một audio được ghép nhiều hàng; cần xác định phạm vi rõ")
        result[key] = script
    if not result:
        raise ValueError("Sheet kịch bản trống")
    return result
