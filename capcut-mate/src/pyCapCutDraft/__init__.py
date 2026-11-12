"""
pyCapCutDraft — Native CapCut International (CapCut PC) Draft & Headless Automation SDK.
100% compatible with pyJianYingDraft while outputting CapCut International (app_id=359289, app_source='cc') schemas
and supporting headless HTTP API requests & direct FFmpeg/Lyra video rendering without opening the CapCut GUI.
"""

import config
from src.pyJianYingDraft import *  # noqa: F401, F403
from src.pyJianYingDraft.capcut_api_client import (
    CapCutApiClient,
    generate_capcut_sign,
    extract_ticket_channel_id_from_installer,
    EFFECT_TYPE_BY_PANEL,
)
from src.pyJianYingDraft.headless_renderer import (
    FFmpegDirectDraftRenderer,
    LyraCliBridge,
    resolve_ffmpeg_binary,
    resolve_draft_media_path,
)

CAPCUT_APP_ID = config.CAPCUT_APP_ID
CAPCUT_APP_SOURCE = config.CAPCUT_APP_SOURCE
CAPCUT_CHANNEL = config.CAPCUT_CHANNEL
CAPCUT_APP_VERSION = config.CAPCUT_APP_VERSION
CapCutDraft = ScriptFile
