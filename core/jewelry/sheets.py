from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit

from pydantic import Field

from .settings import SettingsModel


def parse_google_sheet_url(value: str) -> dict[str, str]:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        value = value[1:-1]
    url = urlsplit(value)
    if (
        url.scheme != "https"
        or url.hostname != "docs.google.com"
        or url.username
        or url.password
        or url.port not in (None, 443)
    ):
        raise ValueError("Dán liên kết Google Sheets HTTPS trên docs.google.com")
    match = re.fullmatch(
        r"/spreadsheets/(?:u/\d+/)?d/([A-Za-z0-9_-]+)(?:/(?:edit|view|preview|copy))?/?",
        url.path,
    )
    if not match:
        raise ValueError(
            "Cần link bảng tính /spreadsheets/d/…/edit, không phải Google Docs văn bản"
        )
    query = parse_qs(url.query)
    fragment = parse_qs(url.fragment)
    gids = set(query.get("gid", []) + fragment.get("gid", []))
    if len(gids) > 1 or any(not gid.isdigit() for gid in gids):
        raise ValueError("Link có gid không hợp lệ hoặc mâu thuẫn")
    return {"spreadsheet_id": match.group(1), "gid": next(iter(gids), ""), "url": value}


class ScriptRow(SettingsModel):
    audio: str = Field(min_length=1, max_length=255)
    script: str = Field(min_length=1, max_length=200000)


class SheetSnapshot(SettingsModel):
    source_url: str
    tab: str = ""
    gid: str = Field(default="", pattern=r"^\d*$")
    audio_column: str = "audio"
    script_column: str = "script"
    expected_jobs: dict[str, int]
    read_reference: str = Field(min_length=1, max_length=2000)
    rows: list[ScriptRow] = Field(min_length=1, max_length=20000)
