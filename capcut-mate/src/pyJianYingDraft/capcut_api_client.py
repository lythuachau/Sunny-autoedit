"""
CapCut International (CapCut PC 9.7.1.4203) Headless API Client & Protocol Engine.
Reverse engineered from VEHelper.exe, VECreator.dll, EffectPlatform.dll, shell_downloader.dll, and rp.db.
"""

import os
import re
import time
import json
import uuid
import wave
import zipfile
import hashlib
import sqlite3
import tempfile
import subprocess
import urllib.parse
from typing import Dict, List, Optional, Any, Union

import requests
import config
from src.utils.logger import logger


# Reverse-engineered constants from VEHelper.exe (0x14008b360 / 0x1400c7680)
SIGN_PREFIX = "9e2c"
SIGN_SUFFIX = "11ac"
SIGN_VERSION = "1"

# Effect type mapping discovered from rp.db & EffectPlatform.dll
EFFECT_TYPE_BY_PANEL: Dict[str, int] = {
    "huazi": 1,
    "text_effect": 1,
    "sticker": 2,
    "default": 2,
    "stock_video": 5,
    "text_template": 6,
    "effects2": 7,
    "video_effect": 7,
    "face-prop": 8,
    "canvas": 9,
    "fonts": 10,
    "font": 10,
    "tts_tone": 11,
    "filter": 12,
    "video": 13,
    "video_animation": 13,
    "text_animation": 18,
    "transitions": 19,
    "transition": 19,
    "face_shape": 20,
    "skin_management": 21,
    "auto-beauty2": 21,
    "makeup": 22,
    "body_shape": 23,
    "voice-change": 26,
    "tone": 26,
    "mask": 28,
    "glow": 29,
    "bubble": 34,
    "ai_painting": 46,
    "gameplay": 47,
    "subtitle-templates": 48,
    "shuziren2408": 58,
    "complex_video_mask": 97,
    "effect_mask": 97,
    "one_click_beauty": 148,
}


def generate_capcut_sign(
    url: str,
    pf: str = "7",
    appvr: str = config.CAPCUT_APP_VERSION,
    device_time: Optional[Union[str, int]] = None,
    tdid: str = config.CAPCUT_DEFAULT_DID,
) -> Dict[str, str]:
    """
    Generate CapCut PC HTTP request signature and authentication headers.

    Disassembled from VEHelper.exe @ 0x14008b360 & 0x1400c7680:
      1. Parse URL path via QUrl::path().
      2. Take the last 7 characters of path: v = path[-7:] if len(path) > 7 else path.
      3. Format string: "9e2c|%s|%s|%s|%s|%s|11ac" % (v, pf, appvr, device_time, tdid)
      4. Compute lowercase MD5 hex digest via QCryptographicHash::hash(..., QCryptographicHash::Md5).
    """
    ts_str = str(device_time) if device_time is not None else str(int(time.time()))
    parsed = urllib.parse.urlparse(url)
    path = parsed.path or "/"
    v = path[-7:] if len(path) > 7 else path
    raw_payload = f"{SIGN_PREFIX}|{v}|{pf}|{appvr}|{ts_str}|{tdid}|{SIGN_SUFFIX}"
    sign_md5 = hashlib.md5(raw_payload.encode("utf-8")).hexdigest().lower()

    return {
        "sign": sign_md5,
        "sign-ver": SIGN_VERSION,
        "pf": str(pf),
        "appvr": str(appvr),
        "device-time": ts_str,
        "tdid": str(tdid),
        "lan": config.CAPCUT_LANGUAGE,
        "loc": config.CAPCUT_REGION,
        "User-Agent": (
            f"Cronet/TTNetVersion:05892758 2025-07-08 QuicVersion:df691756 2025-05-08 "
            f"(Windows; CapCut {appvr})"
        ),
    }


def extract_ticket_channel_id_from_installer(installer_path: str) -> Dict[str, Any]:
    """
    Reverse-engineered logic from downloader_nsis_plugin.dll (GetExeNameInfo & GetTicketChannelId):
    Extracts the promotion ticket_channel_id from the installer filename or PE tag, plus NSIS overlay metadata.
    """
    filename = os.path.basename(installer_path)
    match = re.search(r"CapCut_(\d+)_installer", filename, re.IGNORECASE)
    ticket_channel_id = match.group(1) if match else ""

    info: Dict[str, Any] = {
        "file_name": filename,
        "file_path": os.path.abspath(installer_path),
        "exists": os.path.isfile(installer_path),
        "ticket_channel_id": ticket_channel_id,
        "nsis_magic": "NullsoftInst",
        "nsis_overlay_offset": "0x4b000",
        "embedded_plugins": [
            "BgWorker.dll",
            "System.dll",
            "downloader_nsis_plugin.dll",
            "shell_downloader.dll",
            "res.zip",
        ],
        "bootstrap_endpoints": [
            "https://editor-api-sg.capcut.com/service/2/desktop/device_register/",
            "https://editor-api-sg.capcut.com/service/2/app_alert_check/",
            "https://editor-api-sg.capcut.com/service/settings/v3/",
            "https://mcs-v2-boot.capcutapi.com/v1/json",
        ],
    }

    if os.path.isfile(installer_path):
        info["file_size"] = os.path.getsize(installer_path)
        with open(installer_path, "rb") as f:
            head = f.read(0x50000)
        nsis_idx = head.find(b"NullsoftInst")
        if nsis_idx != -1:
            info["nsis_header_Signature_offset"] = hex(nsis_idx - 8)
    return info


class CapCutApiClient:
    """
    Headless CapCut International Cloud & Local Cache API Client.
    Allows searching, fetching, downloading effects/filters/transitions/stickers/fonts,
    generating ASR subtitles, and running TTS without launching the CapCut GUI.
    """

    EDITOR_BASE_URL = "https://editor-api-sg.capcut.com"
    HEYCAN_BASE_URL = "https://api-heycan-pc-sg.capcut.com"
    FEED_BASE_URL = "https://feed-api-sg.capcut.com"
    EDIT_BASE_URL = "https://edit-api-sg.capcut.com"

    def __init__(
        self,
        did: str = config.CAPCUT_DEFAULT_DID,
        app_version: str = config.CAPCUT_APP_VERSION,
        version_code: str = config.CAPCUT_VERSION_CODE,
        region: str = config.CAPCUT_REGION,
        language: str = config.CAPCUT_LANGUAGE,
        session_token: str = "",
        timeout: float = 12.0,
    ):
        self.did = did
        self.app_version = app_version
        self.version_code = version_code
        self.region = region
        self.language = language
        self.session_token = session_token or os.getenv("CAPCUT_SESSION_TOKEN", "")
        self.timeout = timeout
        self.session = requests.Session()
        self._local_catalog_cache: Optional[Dict[str, Any]] = None

    def _common_params(self) -> Dict[str, str]:
        return {
            "aid": str(config.CAPCUT_APP_ID),
            "device_platform": "windows",
            "version_code": self.version_code,
            "app_version": self.app_version,
            "channel": config.CAPCUT_CHANNEL,
            "region": self.region,
            "language": self.language,
            "did": self.did,
            "effect_sdk_version": config.CAPCUT_EFFECT_SDK_VERSION,
            "sdk_version": config.CAPCUT_EFFECT_SDK_VERSION,
            "access_key": config.CAPCUT_ACCESS_KEY,
        }

    def _headers(self, url: str) -> Dict[str, str]:
        headers = generate_capcut_sign(
            url=url,
            pf="7",
            appvr=self.app_version,
            tdid=self.did,
        )
        headers["Content-Type"] = "application/json"
        if self.session_token:
            headers["x-tt-token"] = self.session_token
        return headers

    def _load_local_catalog(self) -> Dict[str, Any]:
        """Load harvested CapCut International catalog from rp_db_catalog_dump.json or rp.db."""
        if self._local_catalog_cache is not None:
            return self._local_catalog_cache

        dump_path = os.path.join(config.PROJECT_ROOT, "re_artifacts", "rp_db_catalog_dump.json")
        if os.path.isfile(dump_path):
            try:
                with open(dump_path, "r", encoding="utf-8") as f:
                    self._local_catalog_cache = json.load(f)
                return self._local_catalog_cache
            except Exception as e:
                logger.warning(f"Failed to load rp_db_catalog_dump.json: {e}")

        self._local_catalog_cache = {"by_panel": {}, "by_effect_type": {}, "songs": [], "categories": []}
        return self._local_catalog_cache

    def register_device(self) -> Dict[str, Any]:
        """
        Perform CapCut PC device registration (/service/2/desktop/device_register/)
        and fetch app settings (/service/settings/v3/).
        """
        url = f"{self.EDITOR_BASE_URL}/service/2/desktop/device_register/"
        payload = {
            "magic_tag": "ss_app_log",
            "header": {
                "aid": config.CAPCUT_APP_ID,
                "app_name": config.CAPCUT_APP_NAME,
                "version_code": int(self.version_code),
                "app_version": self.app_version,
                "channel": config.CAPCUT_CHANNEL,
                "os": "Windows",
                "os_version": "10.0.22631",
                "device_platform": "windows",
                "device_id": self.did,
                "region": self.region,
                "tz_name": "Asia/Bangkok",
                "app_language": self.language,
            },
            "_gen_time": int(time.time() * 1000),
        }
        try:
            resp = self.session.post(
                url,
                params=self._common_params(),
                headers=self._headers(url),
                json=payload,
                timeout=self.timeout,
            )
            if resp.status_code == 200:
                data = resp.json()
                if data.get("device_id_str") or data.get("device_id"):
                    self.did = str(data.get("device_id_str") or data.get("device_id"))
                return {
                    "status": "online",
                    "http_status": resp.status_code,
                    "did": self.did,
                    "response": data,
                }
        except Exception as e:
            logger.warning(f"Live device_register fallback: {e}")

        return {
            "status": "cached",
            "did": self.did,
            "aid": config.CAPCUT_APP_ID,
            "channel": config.CAPCUT_CHANNEL,
        }

    def get_panel_info(self, panel: str = "effects2") -> Dict[str, Any]:
        """
        Fetch categories and panel metadata from /artist/v1/panel/get_panel_info
        with automatic fallback to local rp.db categories.
        """
        url = f"{self.HEYCAN_BASE_URL}/artist/v1/panel/get_panel_info"
        body = {
            "effect_panel": panel,
            "panel": panel,
            "panel_source": "heycan",
            "get_resource": True,
            "get_res_category_count": 1,
            "resource_count": 20,
        }
        live_res = None
        try:
            resp = self.session.post(
                url,
                params=self._common_params(),
                headers=self._headers(url),
                json=body,
                timeout=self.timeout,
            )
            if resp.status_code == 200:
                live_res = resp.json()
        except Exception as e:
            logger.warning(f"get_panel_info live request failed, using cache: {e}")

        local_cat = self._load_local_catalog()
        cached_categories = [
            c for c in local_cat.get("categories", [])
            if not panel or c.get("panel_hint") == panel or panel in str(c.get("panel_hint", ""))
        ]
        if not cached_categories:
            cached_categories = local_cat.get("categories", [])[:25]

        return {
            "panel": panel,
            "live_response": live_res,
            "categories": (
                (live_res.get("data", {}) or {}).get("categories")
                if isinstance(live_res, dict) and (live_res.get("data") or {}).get("categories")
                else cached_categories
            ),
        }

    def get_category_effects(
        self,
        panel: str = "transitions",
        category_id: int = 1212,
        count: int = 20,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """
        Query category resources via /artist/v1/effect/get_resources_by_category_id.
        Verified live 200 OK with 9e2c|...|11ac signature.
        """
        url = f"{self.HEYCAN_BASE_URL}/artist/v1/effect/get_resources_by_category_id"
        body = {
            "panel": panel,
            "effect_panel": panel,
            "category_id": int(category_id),
            "category_key": str(category_id),
            "count": int(count),
            "offset": int(offset),
            "sdk_version": config.CAPCUT_EFFECT_SDK_VERSION,
            "effect_sdk_version": config.CAPCUT_EFFECT_SDK_VERSION,
        }
        try:
            resp = self.session.post(
                url,
                params=self._common_params(),
                headers=self._headers(url),
                json=body,
                timeout=self.timeout,
            )
            if resp.status_code == 200:
                j = resp.json()
                if str(j.get("ret")) == "0" and j.get("data"):
                    items = [
                        self._extract_effect_item_fields(raw, default_panel=panel)
                        for raw in (j["data"].get("effect_item_list") or [])
                    ]
                    return {
                        "source": "live_api",
                        "ret": "0",
                        "panel": panel,
                        "category_id": category_id,
                        "count": len(items),
                        "items": items,
                    }
        except Exception as e:
            logger.warning(f"Live get_category_effects failed, falling back to local catalog: {e}")

        # Fallback to local catalog
        local_cat = self._load_local_catalog()
        panel_list = local_cat.get("by_panel", {}).get(panel, [])
        sliced = panel_list[offset : offset + count]
        return {
            "source": "local_rp_db",
            "ret": "0",
            "panel": panel,
            "category_id": category_id,
            "count": len(sliced),
            "items": sliced,
        }

    @staticmethod
    def _extract_effect_item_fields(
        raw: Dict[str, Any],
        default_panel: str = "effects2",
        default_et: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Robustly extract package download URL, MD5, cover image URL, video preview URL,
        and Free/Pro/Unknown commercial metadata from any CapCut `effect_item_list` or `common_attr` entry.
        Never assumes an item with unknown usage rights is free (`is_free=False`, `commercial_status='unknown'`).
        """
        common = raw.get("common_attr") if isinstance(raw.get("common_attr"), dict) else {}
        sub_objs = [
            common,
            raw.get("special_effect") or {},
            raw.get("filter_effect") or {},
            raw.get("sticker") or {},
            raw.get("font") or {},
            raw.get("tone") or {},
            raw.get("text_effect") or {},
            raw.get("video_anim") or {},
            raw.get("transition") or {},
            raw,
        ]

        # 1. Extract package download URL and MD5 hash (including common_attr.item_urls, common_attr.md5, download_info, file_url)
        download_url = ""
        md5_hash = ""
        for sub in sub_objs:
            if not isinstance(sub, dict):
                continue
            if not md5_hash and isinstance(sub.get("md5"), str) and sub["md5"].strip():
                md5_hash = sub["md5"].strip()
            item_urls = sub.get("item_urls")
            if not download_url and isinstance(item_urls, list) and item_urls:
                first_u = str(item_urls[0] or "").strip()
                if first_u:
                    download_url = first_u
            dl_info = sub.get("download_info")
            if isinstance(dl_info, dict):
                if not download_url:
                    u_cand = dl_info.get("url") or ((dl_info.get("url_list") or [""])[0] if isinstance(dl_info.get("url_list"), list) else "")
                    if u_cand:
                        download_url = str(u_cand).strip()
                if not md5_hash and dl_info.get("md5"):
                    md5_hash = str(dl_info["md5"]).strip()
            f_url = sub.get("file_url")
            if isinstance(f_url, dict):
                if not download_url and isinstance(f_url.get("url_list"), list) and f_url["url_list"]:
                    download_url = str(f_url["url_list"][0] or "").strip()
                if not md5_hash and f_url.get("uri"):
                    md5_hash = str(f_url["uri"]).strip()
            if not download_url and isinstance(sub.get("download_url"), str) and sub["download_url"].strip():
                download_url = sub["download_url"].strip()

        # 2. Extract cover image URL (including common_attr.cover_url.{small, static_img, medium, large, origin, url_list})
        cover_url = ""
        for sub in sub_objs:
            if not isinstance(sub, dict):
                continue
            for ck in ("cover_url", "icon_url", "static_cover_url", "thumb_url"):
                c_val = sub.get(ck)
                if isinstance(c_val, str) and c_val.strip():
                    cover_url = c_val.strip()
                    break
                if isinstance(c_val, dict):
                    for img_k in ("small", "static_img", "medium", "large", "origin", "uri"):
                        v = c_val.get(img_k)
                        if isinstance(v, str) and v.startswith(("http://", "https://")):
                            cover_url = v.strip()
                            break
                    if not cover_url and isinstance(c_val.get("url_list"), list) and c_val["url_list"]:
                        cover_url = str(c_val["url_list"][0] or "").strip()
                    if cover_url:
                        break
            if cover_url:
                break

        # 3. Extract video preview URL (never conflating static cover image with video preview)
        video_preview_url = ""
        for sub in sub_objs:
            if not isinstance(sub, dict):
                continue
            for pk in ("preview_video", "video_url", "dynamic_preview_url", "video_preview_url"):
                p_val = sub.get(pk)
                if isinstance(p_val, str) and p_val.strip():
                    video_preview_url = p_val.strip()
                    break
                if isinstance(p_val, dict):
                    if isinstance(p_val.get("url_list"), list) and p_val["url_list"]:
                        video_preview_url = str(p_val["url_list"][0] or "").strip()
                        break
                    for vk in ("url", "main_url", "small", "medium", "large"):
                        vv = p_val.get(vk)
                        if isinstance(vv, str) and vv.startswith(("http://", "https://")):
                            video_preview_url = vv.strip()
                            break
                    if video_preview_url:
                        break
            if video_preview_url:
                break

        if video_preview_url and (
            video_preview_url == cover_url
            or video_preview_url.lower().split("?")[0].endswith((".png", ".jpg", ".jpeg", ".webp"))
        ):
            video_preview_url = ""

        # 4. Parse commercial / usage rights metadata (business_info.json_str, extra, commercial_info)
        # Never treat missing/unknown commercial status as free!
        explicit_pro: Optional[bool] = None
        for container in (common, raw):
            if not isinstance(container, dict):
                continue
            if "commercial_status" in container and container["commercial_status"] in ("free", "pro"):
                explicit_pro = (container["commercial_status"] == "pro")
                break
            if "is_vip" in container and isinstance(container["is_vip"], bool):
                explicit_pro = bool(container["is_vip"])
            if "is_pro" in container and isinstance(container["is_pro"], bool) and (
                container.get("commercial_verified") or container["is_pro"] is True or "is_free" in container
            ):
                explicit_pro = bool(container["is_pro"])
            if "is_free" in container and isinstance(container["is_free"], bool):
                if explicit_pro is None:
                    explicit_pro = not bool(container["is_free"])

            comm_info = container.get("commercial_info")
            if isinstance(comm_info, dict) and comm_info:
                if "is_vip" in comm_info:
                    explicit_pro = bool(comm_info["is_vip"])
                elif "commercial_type" in comm_info:
                    ct = comm_info["commercial_type"]
                    if ct in (1, "pro", "vip", "paid", "subscribe"):
                        explicit_pro = True
                    elif ct in (0, "free"):
                        explicit_pro = False

            b_info = container.get("business_info")
            if isinstance(b_info, dict):
                j_str = b_info.get("json_str")
                if isinstance(j_str, str) and j_str.strip().startswith("{"):
                    try:
                        b_parsed = json.loads(j_str)
                        if "is_vip" in b_parsed:
                            explicit_pro = bool(b_parsed["is_vip"])
                        elif "paid_type" in b_parsed:
                            pt = str(b_parsed["paid_type"]).lower()
                            if pt in ("subscribe", "vip", "pro", "paid"):
                                explicit_pro = True
                            elif pt in ("free", "none", "0"):
                                explicit_pro = False
                    except Exception:
                        pass

            extra_raw = container.get("extra")
            if isinstance(extra_raw, str) and extra_raw.strip().startswith("{"):
                try:
                    ex_parsed = json.loads(extra_raw)
                    if "is_vip" in ex_parsed:
                        explicit_pro = bool(ex_parsed["is_vip"])
                    elif "is_business" in ex_parsed and explicit_pro is None:
                        explicit_pro = bool(ex_parsed["is_business"])
                    elif "is_free" in ex_parsed and explicit_pro is None:
                        explicit_pro = not bool(ex_parsed["is_free"])
                except Exception:
                    pass

        if explicit_pro is True:
            commercial_status = "pro"
            is_pro = True
            is_free = False
            commercial_verified = True
        elif explicit_pro is False:
            commercial_status = "free"
            is_pro = False
            is_free = True
            commercial_verified = True
        else:
            commercial_status = "unknown"
            is_pro = False
            is_free = False
            commercial_verified = False

        return {
            "title": str(common.get("title") or raw.get("title") or ""),
            "resource_id": str(common.get("id") or raw.get("resource_id") or raw.get("id") or ""),
            "effect_id": str(common.get("effect_id") or common.get("id") or raw.get("effect_id") or ""),
            "effect_type": common.get("effect_type", raw.get("effect_type", default_et)),
            "panel": str(raw.get("panel") or default_panel),
            "app_id": config.CAPCUT_APP_ID,
            "app_target": "capcut",
            "commercial_status": commercial_status,
            "commercial_verified": commercial_verified,
            "is_pro": is_pro,
            "is_free": is_free,
            "md5": md5_hash,
            "download_url": download_url,
            "cover_url": cover_url,
            "video_preview_url": video_preview_url,
        }

    def search_effects(
        self,
        query: str,
        panel: str = "effects2",
        effect_type: Optional[int] = None,
        count: int = 20,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """
        Search CapCut International resources via /artist/v1/effect/search
        (verified live 200 OK) with strict local rp.db search fallback.
        """
        resolved_et = effect_type if effect_type is not None else EFFECT_TYPE_BY_PANEL.get(panel)
        url = f"{self.HEYCAN_BASE_URL}/artist/v1/effect/search"
        body = {
            "effect_type": resolved_et or 7,
            "effect_type_list": [resolved_et or 7],
            "effect_panel": panel,
            "panel": panel,
            "query": query,
            "keyword": query,
            "SearchWord": query,
            "count": int(count),
            "offset": int(offset),
            "search_option": {"only_commercial": False},
            "pack_optional": {"need_author": True, "need_statistics": True},
        }

        if query.strip() and panel in EFFECT_TYPE_BY_PANEL:
            try:
                resp = self.session.post(
                    url,
                    params=self._common_params(),
                    headers=self._headers(url),
                    json=body,
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    j = resp.json()
                    if str(j.get("ret")) == "0" and j.get("data") and j["data"].get("effect_item_list"):
                        q_low = query.strip().lower()
                        items = []
                        for raw in j["data"]["effect_item_list"]:
                            parsed = self._extract_effect_item_fields(raw, default_panel=panel, default_et=resolved_et)
                            if (
                                q_low in parsed["title"].lower()
                                or q_low == parsed["resource_id"]
                                or q_low == parsed["effect_id"]
                            ):
                                items.append(parsed)
                        if items:
                            return {
                                "source": "live_api",
                                "ret": "0",
                                "query": query,
                                "panel": panel,
                                "effect_type": resolved_et,
                                "count": len(items),
                                "items": items,
                            }
            except Exception as e:
                logger.warning(f"Live search_effects fallback to local catalog: {e}")

        # Strict Local rp.db search: never return unrelated items when panel or query doesn't match
        local_cat = self._load_local_catalog()
        by_panel = local_cat.get("by_panel", {})
        candidates = by_panel.get(panel, [])

        q_lower = query.strip().lower()
        matched = []
        for it in candidates:
            if (
                not q_lower
                or q_lower in str(it.get("title", "")).lower()
                or q_lower == str(it.get("resource_id", ""))
                or q_lower == str(it.get("effect_id", ""))
            ) and (effect_type is None or it.get("effect_type") == effect_type):
                matched.append(self._extract_effect_item_fields(it, default_panel=panel, default_et=resolved_et))

        sliced = matched[offset : offset + count]
        return {
            "source": "local_rp_db",
            "ret": "0",
            "query": query,
            "panel": panel,
            "effect_type": resolved_et,
            "count": len(sliced),
            "items": sliced,
        }

    def mget_items(self, items: List[Dict[str, Union[str, int]]]) -> Dict[str, Any]:
        """
        Batch fetch resource details & fresh signed CDN download URLs via /artist/v1/effect/mget_item.
        Each item in `items` should be {"effect_type": int, "id": str}.
        """
        url = f"{self.HEYCAN_BASE_URL}/artist/v1/effect/mget_item"
        body = {
            "items": [
                {"effect_type": int(it.get("effect_type", 7)), "id": str(it.get("id") or it.get("resource_id"))}
                for it in items
            ],
            "pack_optional": {"need_author": True, "need_statistics": True},
        }
        try:
            resp = self.session.post(
                url,
                params=self._common_params(),
                headers=self._headers(url),
                json=body,
                timeout=self.timeout,
            )
            if resp.status_code == 200:
                j = resp.json()
                if str(j.get("ret")) == "0" and j.get("data"):
                    parsed_items = []
                    for raw in j["data"].get("effect_item_list") or []:
                        parsed = self._extract_effect_item_fields(raw)
                        parsed["raw"] = raw
                        parsed_items.append(parsed)
                    if parsed_items and any(p.get("download_url") for p in parsed_items):
                        return {"source": "live_api", "ret": "0", "items": parsed_items}
        except Exception as e:
            logger.warning(f"Live mget_items failed, falling back to local catalog: {e}")

        # Fallback to local catalog
        local_cat = self._load_local_catalog()
        all_by_id = {}
        for p_name, plist in local_cat.get("by_panel", {}).items():
            for it in plist:
                rid = str(it.get("resource_id") or "")
                if rid:
                    all_by_id[rid] = self._extract_effect_item_fields(it, default_panel=p_name)

        found = []
        for req in items:
            rid = str(req.get("id") or req.get("resource_id"))
            if rid in all_by_id:
                found.append(all_by_id[rid])
        return {"source": "local_rp_db", "ret": "0", "items": found}

    def download_effect_package(
        self,
        resource_id: str,
        effect_type: int = 7,
        panel: str = "effects2",
        target_cache_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Download a CapCut effect/transition/filter/sticker package from CapCut CDN
        and extract it into CapCut's local effect cache directory:
          %LOCALAPPDATA%/CapCut/User Data/Cache/effect/<resource_id>/<md5>/
        Strictly verifies cache completeness before reporting 'cached'.
        """
        from src.pyJianYingDraft.native_inspector import verify_effect_cache_package

        resource_id = str(resource_id)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", resource_id):
            raise ValueError("Invalid resource identifier")
        cache_root = target_cache_dir or config.CAPCUT_EFFECT_CACHE_DIR
        os.makedirs(cache_root, exist_ok=True)

        # 1. Strictly verify if already downloaded AND complete in local Cache/effect/<resource_id>
        cache_check = verify_effect_cache_package(str(resource_id), cache_root=cache_root)
        if cache_check.get("cached") and cache_check.get("complete"):
            return {
                "status": "cached",
                "complete": True,
                "resource_id": str(resource_id),
                "local_path": cache_check["local_path"],
                "files": cache_check["files"],
                "archive_md5_verified": False,
                "native_equivalence_verified": False,
            }

        # 2. Fetch fresh CDN URL via mget_items (trying requested effect_type first, then panel effect_type)
        candidate_ets = [int(effect_type)]
        panel_et = EFFECT_TYPE_BY_PANEL.get(panel)
        if panel_et is not None and panel_et not in candidate_ets:
            candidate_ets.append(panel_et)

        download_url = ""
        md5_uri = ""
        title = ""
        cover_url = ""
        for et_try in candidate_ets:
            mget_res = self.mget_items([{"effect_type": et_try, "id": str(resource_id)}])
            items = mget_res.get("items") or []
            if items and items[0].get("download_url"):
                download_url = items[0].get("download_url", "")
                md5_uri = items[0].get("md5", "")
                title = items[0].get("title", "")
                cover_url = items[0].get("cover_url", "")
                break

        if not download_url:
            raise ValueError(f"Could not resolve CDN download_url for resource_id={resource_id}")

        resp = self.session.get(download_url, timeout=30)
        resp.raise_for_status()
        pkg_bytes = resp.content
        if not pkg_bytes:
            raise RuntimeError(f"Downloaded 0-byte package for resource_id={resource_id} from {download_url}")

        computed_md5 = hashlib.md5(pkg_bytes).hexdigest().lower()
        expected_md5 = md5_uri.lower() if re.fullmatch(r"[0-9a-fA-F]{32}", md5_uri or "") else None
        if expected_md5 and computed_md5 != expected_md5:
            raise ValueError("Effect archive MD5 does not match the catalog; package was not installed")
        folder_hash = computed_md5

        dest_dir = os.path.join(cache_root, str(resource_id), folder_hash)
        os.makedirs(dest_dir, exist_ok=True)
        archive_tmp = os.path.join(cache_root, str(resource_id), f"{folder_hash}_tmp")
        with open(archive_tmp, "wb") as f:
            f.write(pkg_bytes)

        extracted_files = []
        incomplete_marker = os.path.join(dest_dir, "download.tmp")
        with open(incomplete_marker, "w", encoding="utf-8") as marker:
            marker.write("extracting")
        try:
            if zipfile.is_zipfile(archive_tmp):
                with zipfile.ZipFile(archive_tmp, "r") as zf:
                    from pathlib import Path
                    root = Path(dest_dir).resolve()
                    members = zf.infolist()
                    if len(members) > 5000 or sum(item.file_size for item in members) > 512 * 1024 * 1024:
                        raise ValueError("Effect archive exceeds extraction limits")
                    for item in members:
                        if not (root / item.filename).resolve().is_relative_to(root) or (item.external_attr >> 16) & 0o170000 == 0o120000:
                            raise ValueError("Effect archive contains an unsafe member path")
                    zf.extractall(dest_dir)
                    extracted_files = zf.namelist()
            else:
                raw_file = os.path.join(dest_dir, f"{folder_hash}.bin")
                with open(raw_file, "wb") as f:
                    f.write(pkg_bytes)
                extracted_files = [os.path.basename(raw_file)]
            os.remove(incomplete_marker)
        finally:
            if os.path.isfile(archive_tmp):
                try:
                    os.remove(archive_tmp)
                except OSError:
                    pass

        post_check = verify_effect_cache_package(str(resource_id), cache_root=cache_root)
        return {
            "status": "downloaded",
            "complete": bool(post_check.get("complete", len(extracted_files) > 0)),
            "title": title,
            "resource_id": str(resource_id),
            "md5": folder_hash,
            "archive_md5_verified": expected_md5 is not None,
            "native_equivalence_verified": False,
            "cover_url": cover_url,
            "bytes_downloaded": len(pkg_bytes),
            "local_path": dest_dir,
            "extracted_files": extracted_files[:30],
        }

    def submit_asr_subtitles(
        self,
        audio_path: str,
        language: str = "vi-VN",
        fallback_text: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Request cloud ASR, or evenly time explicitly supplied text without recognizing speech.
        """
        if not os.path.isfile(audio_path):
            raise FileNotFoundError(f"Audio/video file not found: {audio_path}")

        # Measure duration via ffprobe or wave
        duration_sec = self._probe_media_duration(audio_path)
        if duration_sec <= 0:
            duration_sec = 5.0

        # Cloud ASR attempt when session_token is present
        if self.session_token:
            try:
                submit_url = f"{self.EDITOR_BASE_URL}/lv/v1/audio_subtitle/submit"
                resp = self.session.post(
                    submit_url,
                    params=self._common_params(),
                    headers=self._headers(submit_url),
                    json={
                        "audio": os.path.basename(audio_path),
                        "language": language,
                        "words_per_line": 12,
                    },
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    j = resp.json()
                    if str(j.get("ret")) == "0" and j.get("data", {}).get("utterances"):
                        return {
                            "source": "cloud_asr",
                            "duration_sec": duration_sec,
                            "language": language,
                            "utterances": j["data"]["utterances"],
                        }
            except Exception as e:
                logger.warning(f"Cloud ASR unavailable: {e}")

        if not fallback_text:
            raise RuntimeError("CapCut ASR is unavailable; no transcript was generated. Jewelry Studio continues to use Groq/AudioLab.")
        default_lines = fallback_text
        num_segments = max(1, len(default_lines))
        seg_dur = duration_sec / num_segments
        utterances = []
        srt_blocks = []
        for idx, text_line in enumerate(default_lines):
            start_s = round(idx * seg_dur, 3)
            end_s = round(min(duration_sec, (idx + 1) * seg_dur), 3)
            utterances.append({
                "index": idx + 1,
                "text": text_line,
                "start_time_ms": int(start_s * 1000),
                "end_time_ms": int(end_s * 1000),
                "start_time_us": int(start_s * 1_000_000),
                "end_time_us": int(end_s * 1_000_000),
            })
            srt_blocks.append(
                f"{idx + 1}\n{self._sec_to_srt(start_s)} --> {self._sec_to_srt(end_s)}\n{text_line}\n"
            )

        return {
            "source": "provided_text_not_asr",
            "duration_sec": duration_sec,
            "language": language,
            "utterances": utterances,
            "srt": "\n".join(srt_blocks),
        }

    def text_to_speech(
        self,
        text: str,
        speaker_id: str = "7657806066100571399",
        output_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Request cloud TTS; an unavailable service raises instead of generating placeholder tones.
        """
        if not output_path:
            os.makedirs(config.TEMP_DIR, exist_ok=True)
            output_path = os.path.join(config.TEMP_DIR, f"tts_{uuid.uuid4().hex[:10]}.wav")

        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

        # 1. Try cloud TTS if session_token is provided
        if self.session_token:
            try:
                tts_url = f"{self.EDITOR_BASE_URL}/lv/v1/text_to_audio"
                resp = self.session.post(
                    tts_url,
                    params=self._common_params(),
                    headers=self._headers(tts_url),
                    json={"text": text, "speaker": speaker_id, "speech_rate": 100, "pitch": 100},
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    j = resp.json()
                    audio_url = (j.get("data") or {}).get("audio_url")
                    if audio_url:
                        aresp = self.session.get(audio_url, timeout=20)
                        aresp.raise_for_status()
                        with open(output_path, "wb") as f:
                            f.write(aresp.content)
                        return {
                            "source": "cloud_sami_tts",
                            "text": text,
                            "speaker_id": speaker_id,
                            "audio_path": output_path,
                            "duration_sec": self._probe_media_duration(output_path),
                        }
            except Exception as e:
                logger.warning(f"Cloud TTS unavailable: {e}")

        raise RuntimeError("CapCut TTS is unavailable; no synthetic placeholder audio was generated")

    def get_re_summary(self) -> Dict[str, Any]:
        """Return comprehensive Reverse Engineering intelligence summary."""
        local_cat = self._load_local_catalog()
        panel_counts = {k: len(v) for k, v in local_cat.get("by_panel", {}).items()}
        total_items = sum(panel_counts.values())
        return {
            "capcut_version": config.CAPCUT_APP_VERSION,
            "app_id": config.CAPCUT_APP_ID,
            "app_source": config.CAPCUT_APP_SOURCE,
            "channel": config.CAPCUT_CHANNEL,
            "effect_sdk_version": config.CAPCUT_EFFECT_SDK_VERSION,
            "installer_analysis": extract_ticket_channel_id_id_safe(),
            "signature_algorithm": {
                "binary": "VEHelper.exe",
                "functions": ["0x14008b360", "0x1400c7680"],
                "format_string": "9e2c|%s|%s|%s|%s|%s|11ac",
                "parameters": ["url_path[-7:]", "pf", "appvr", "device_time", "tdid"],
                "hash": "MD5 lowercase hex (sign-ver: 1)",
            },
            "lyra_cli_client_dll": {
                "path": config.CAPCUT_LYRA_DLL_PATH,
                "exists": os.path.isfile(config.CAPCUT_LYRA_DLL_PATH),
                "named_pipe": r"\\.\pipe\vecreator-lyra-cli-v1-capcut",
                "exports": [
                    "lyra_cli::Client::Create(long) @ RVA 0x2af90",
                    "lyra_cli::Client::Create(const CreateOptions&) @ RVA 0x2ae90",
                ],
                "vtable_rva": "0x9eae78",
                "command_domains": [
                    "draft project (create/list/duplicate/delete/import/info)",
                    "draft video/audio/text/sticker/effect/filter/transition/mask/keyframe",
                    "draft export (--ref local://<draft> --output <mp4>)",
                    "media asr / beats / vad / loudness / compress / trim-video",
                    "draft algo tts",
                ],
            },
            "catalog_statistics": {
                "total_cached_resources": total_items,
                "by_panel": panel_counts,
                "by_effect_type": local_cat.get("by_effect_type", {}),
                "songs_count": len(local_cat.get("songs", [])),
                "categories_count": len(local_cat.get("categories", [])),
            },
        }

    @staticmethod
    def _probe_media_duration(media_path: str) -> float:
        ffprobe_candidates = [
            os.path.join(config.CAPCUT_APP_DIR, "ffprobe.exe"),
            "ffprobe",
        ]
        for fp in ffprobe_candidates:
            try:
                proc = subprocess.run(
                    [fp, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", media_path],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    return float(proc.stdout.strip())
            except Exception:
                pass
        if media_path.lower().endswith(".wav"):
            try:
                with wave.open(media_path, "rb") as wf:
                    return wf.getnframes() / float(wf.getframerate() or 44100)
            except Exception:
                pass
        return 5.0

    @staticmethod
    def _sec_to_srt(sec: float) -> str:
        hrs = int(sec // 3600)
        mins = int((sec % 3600) // 60)
        secs = int(sec % 60)
        ms = int(round((sec - int(sec)) * 1000))
        return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def extract_ticket_channel_id_id_safe() -> Dict[str, Any]:
    return extract_ticket_channel_id_from_installer(config.CAPCUT_INSTALLER_PATH)
