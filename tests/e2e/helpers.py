"""Shared opaque-box E2E test infrastructure for Sunny Editor Studio.

Pure Python stdlib + project modules only (NO pytest/playwright/bs4 imports in .venv).
"""

from __future__ import annotations

import contextlib
import gc
import hashlib
import importlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
import zlib
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
CAPCUT_MATE_SRC = REPO_ROOT / "capcut-mate" / "src"
if CAPCUT_MATE_SRC.is_dir() and str(CAPCUT_MATE_SRC) not in sys.path:
    sys.path.insert(0, str(CAPCUT_MATE_SRC))

LOCAL_TZ = timezone(timedelta(hours=7))

DRAFTPATH_PLACEHOLDER = (
    "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##"
)

ISOLATION_ENV_KEYS: tuple[str, ...] = (
    "SUNNY_EDITOR_HOME",
    "SUNNY_STUDIO_MODE",
    "SUNNY_STUDIO_STORE_ROOT",
    "SUNNY_PROJECT_ROOT",
    "SUNNY_SOURCE_CATALOG_ROOT",
    "SUNNY_STUDIO_CONFIG_ROOT",
    "SUNNY_MIX_REFERENCE",
    "DRAFT_AI_ARTIFACT_DIR",
    "DRAFT_AI_CAPCUT_ROOT",
    "DRAFT_AI_CAPCUT_CACHE_ROOT",
    "DRAFT_AI_CUSTOM_SFX_ROOT",
    "CAPCUT_JEWELRY_LOCALAPPDATA",
    "CAPCUT_JEWELRY_DRAFTS_DIR",
    "CAPCUT_JEWELRY_EXE_PATH",
    "CAPCUT_JEWELRY_OFFLINE_AUDIO",
    "SUNNY_DRAFT_WORKSPACE",
)

FORBIDDEN_PORTS: frozenset[int] = frozenset({8782, 8795})
FORBIDDEN_PATH_FRAGMENTS: tuple[str, ...] = (
    "\\\\mycloudpr4100",
    "appdata\\local\\capcut",
    "appdata/local/capcut",
    "e:\\capcut rv",
    "e:/capcut rv",
)


def _ensure_safe_path(path: Path | str, label: str = "path") -> Path:
    resolved = Path(path).expanduser().resolve()
    norm = str(resolved).replace("/", "\\").casefold()
    for frag in FORBIDDEN_PATH_FRAGMENTS:
        frag_norm = frag.replace("/", "\\").casefold()
        if frag_norm in norm:
            raise RuntimeError(
                f"Isolation violation: {label} ({resolved}) points into protected location ({frag})"
            )
    return resolved


def _find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    choco = Path(r"C:\ProgramData\chocolatey\bin\ffmpeg.exe")
    if choco.is_file():
        return str(choco)
    raise FileNotFoundError("ffmpeg executable not found on PATH or Chocolatey bin")


def _find_ffprobe() -> str:
    found = shutil.which("ffprobe")
    if found:
        return found
    choco = Path(r"C:\ProgramData\chocolatey\bin\ffprobe.exe")
    if choco.is_file():
        return str(choco)
    raise FileNotFoundError("ffprobe executable not found on PATH or Chocolatey bin")


def _find_node() -> str:
    found = shutil.which("node")
    if found:
        return found
    default_node = Path(r"C:\Program Files\nodejs\node.exe")
    if default_node.is_file():
        return str(default_node)
    raise FileNotFoundError("node executable not found on PATH")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _rmtree_retry(path: Path, retries: int = 8, delay_sec: float = 0.15) -> None:
    if not path.exists():
        return
    last_err: OSError | None = None
    for attempt in range(retries):
        try:
            shutil.rmtree(path)
            return
        except OSError as exc:
            last_err = exc
            time.sleep(delay_sec * (attempt + 1))
    shutil.rmtree(path, ignore_errors=True)
    if path.exists() and last_err is not None:
        # Best-effort fallback on Windows if a third-party handle lingered.
        pass


def mutate_pacing_target_within_bounds(cfg: dict[str, Any]) -> tuple[float, float]:
    """Mutate cfg['automation']['pacing']['target_seconds'] to a distinct valid value.

    Respects PacingSettings constraints (0.3 <= minimum <= target <= maximum <= 10.0)
    regardless of whether the server starts with Isolated defaults or Live persisted values.
    Returns (previous_target_seconds, new_target_seconds).
    """
    from core.jewelry.automation import PacingSettings
    from core.jewelry.settings import AutomationSettings

    if not isinstance(cfg.get("automation"), dict):
        cfg["automation"] = AutomationSettings().model_dump()
    if not isinstance(cfg["automation"].get("pacing"), dict):
        cfg["automation"]["pacing"] = PacingSettings().model_dump()

    pacing = cfg["automation"]["pacing"]
    min_s = max(0.3, min(10.0, float(pacing.get("minimum_seconds", 2.8))))
    max_s = max(min_s, min(10.0, float(pacing.get("maximum_seconds", 5.0))))
    cur_s = max(
        min_s,
        min(max_s, float(pacing.get("target_seconds", (min_s + max_s) / 2.0))),
    )

    if max_s - min_s < 0.2:
        if max_s <= 9.5:
            max_s = round(min(10.0, max_s + 0.5), 2)
            pacing["maximum_seconds"] = max_s
        else:
            min_s = round(max(0.3, min_s - 0.5), 2)
            pacing["minimum_seconds"] = min_s

    span = max_s - min_s
    candidates = [
        round(min_s + span * frac, 2) for frac in (0.25, 0.35, 0.5, 0.65, 0.75)
    ]
    valid = [c for c in candidates if min_s <= c <= max_s and 0.3 <= c <= 10.0]
    if not valid:
        valid = [round(min_s, 2), round(max_s, 2)]
    new_target = max(valid, key=lambda c: abs(c - cur_s))
    if abs(new_target - cur_s) < 0.05:
        endpoints = [
            p for p in (round(min_s, 2), round(max_s, 2)) if min_s <= p <= max_s
        ]
        if endpoints:
            new_target = max(endpoints, key=lambda c: abs(c - cur_s))

    pacing["target_seconds"] = new_target
    return cur_s, new_target


# ---------------------------------------------------------------------------
# 1. E2EClient
# ---------------------------------------------------------------------------


class E2EClient:
    """HTTP client over urllib.request with automatic Host/Origin/Sec-Fetch-Site injection."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 15.0,
        default_project_root: str = "",
    ) -> None:
        self.base_url = str(base_url).strip().rstrip("/")
        if not self.base_url:
            raise ValueError("base_url must not be empty")
        parsed = urllib.parse.urlsplit(self.base_url)
        self.scheme = parsed.scheme or "http"
        self.netloc = parsed.netloc
        if not self.netloc:
            raise ValueError(f"Invalid base_url: {self.base_url!r}")
        self.timeout = float(timeout)
        self.default_project_root = str(default_project_root or "")

    def _build_url(self, path: str, params: dict[str, Any] | None = None) -> str:
        rel = path if path.startswith("/") else f"/{path}"
        url = f"{self.base_url}{rel}"
        if params:
            filtered = {
                k: (str(v) if not isinstance(v, str) else v)
                for k, v in params.items()
                if v is not None
            }
            if filtered:
                sep = "&" if "?" in url else "?"
                url = f"{url}{sep}{urllib.parse.urlencode(filtered)}"
        return url

    def _build_headers(
        self,
        extra: dict[str, str | None] | None = None,
        *,
        omit_origin: bool = False,
        default_content_type: str | None = None,
    ) -> dict[str, str]:
        headers: dict[str, str] = {
            "Host": self.netloc,
            "Sec-Fetch-Site": "same-origin",
        }
        if not omit_origin:
            headers["Origin"] = f"{self.scheme}://{self.netloc}"
        if default_content_type:
            headers["Content-Type"] = default_content_type
        if extra:
            for key, val in extra.items():
                # Case-insensitive replacement or deletion when val is None
                existing_key = next(
                    (k for k in list(headers.keys()) if k.lower() == key.lower()),
                    None,
                )
                if existing_key is not None:
                    del headers[existing_key]
                if val is not None:
                    headers[key] = str(val)
        return headers

    @staticmethod
    def _parse_response(
        status: int,
        raw_headers: Any,
        raw_bytes: bytes,
        *,
        as_raw: bool = False,
    ) -> tuple[int, dict[str, str], Any]:
        headers_dict = {str(k): str(v) for k, v in dict(raw_headers).items()}
        if as_raw:
            return status, headers_dict, raw_bytes
        content_type = ""
        for k, v in headers_dict.items():
            if k.lower() == "content-type":
                content_type = v.lower()
                break
        text = raw_bytes.decode("utf-8", errors="replace")
        stripped = text.lstrip()
        if "application/json" in content_type or stripped.startswith(("{", "[")):
            try:
                return status, headers_dict, json.loads(text)
            except json.JSONDecodeError:
                return status, headers_dict, text
        return status, headers_dict, text

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        raw_body: bytes | None = None,
        headers: dict[str, str | None] | None = None,
        omit_origin: bool = False,
        timeout: float | None = None,
        as_raw: bool = False,
    ) -> tuple[int, dict[str, str], Any]:
        url = self._build_url(path, params=params)
        default_ct: str | None = None
        body_bytes: bytes | None = raw_body
        if json_body is not None:
            body_bytes = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            default_ct = "application/json"
        req_headers = self._build_headers(
            headers,
            omit_origin=omit_origin,
            default_content_type=default_ct,
        )
        if body_bytes is not None and not any(
            k.lower() == "content-length" for k in req_headers
        ):
            req_headers["Content-Length"] = str(len(body_bytes))

        req = urllib.request.Request(
            url,
            data=body_bytes,
            headers=req_headers,
            method=method.upper(),
        )
        eff_timeout = self.timeout if timeout is None else float(timeout)
        try:
            with urllib.request.urlopen(req, timeout=eff_timeout) as resp:
                return self._parse_response(
                    resp.getcode(), resp.headers, resp.read(), as_raw=as_raw
                )
        except urllib.error.HTTPError as err:
            try:
                err_bytes = err.read()
            except OSError:
                err_bytes = b""
            return self._parse_response(
                err.code, err.headers or {}, err_bytes, as_raw=as_raw
            )

    def get_json(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        headers: dict[str, str | None] | None = None,
        omit_origin: bool = False,
        timeout: float | None = None,
    ) -> tuple[int, dict[str, str], Any]:
        return self.request(
            "GET",
            path,
            params=params,
            headers=headers,
            omit_origin=omit_origin,
            timeout=timeout,
            as_raw=False,
        )

    def get_raw(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        headers: dict[str, str | None] | None = None,
        omit_origin: bool = False,
        timeout: float | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        return self.request(
            "GET",
            path,
            params=params,
            headers=headers,
            omit_origin=omit_origin,
            timeout=timeout,
            as_raw=True,
        )

    def post_json(
        self,
        path: str,
        payload: Any,
        *,
        headers: dict[str, str | None] | None = None,
        omit_origin: bool = False,
        timeout: float | None = None,
    ) -> tuple[int, dict[str, str], Any]:
        return self.request(
            "POST",
            path,
            json_body=payload,
            headers=headers,
            omit_origin=omit_origin,
            timeout=timeout,
            as_raw=False,
        )

    def upload_file(
        self,
        file_path: str | Path,
        *,
        filename: str | None = None,
        headers: dict[str, str | None] | None = None,
        omit_origin: bool = False,
        timeout: float | None = None,
    ) -> tuple[int, dict[str, str], Any]:
        src = Path(file_path)
        raw_bytes = src.read_bytes()
        target_name = filename or src.name
        merged_headers: dict[str, str | None] = {
            "X-File-Name": urllib.parse.quote(target_name),
            "Content-Length": str(len(raw_bytes)),
            "Content-Type": "application/octet-stream",
        }
        if headers:
            merged_headers.update(headers)
        return self.request(
            "POST",
            "/api/upload-file",
            raw_body=raw_bytes,
            headers=merged_headers,
            omit_origin=omit_origin,
            timeout=timeout,
            as_raw=False,
        )

    def run_full_build_flow(
        self,
        audio_path: str | Path,
        script_text: str,
        broll_paths: list[str | Path],
        *,
        title: str = "E2E Jewelry Clip",
        sku_name: str = "Nhan E2E",
        sku_code: str = "ID_01",
        poll_timeout: float = 120.0,
        project_root: str | None = None,
        production_date: str | None = None,
        smart_audio_trim: bool = True,
        strict_sku_match: bool = True,
        override_pacing: bool = True,
        override_transitions: bool = False,
        min_shot_sec: float = 0.8,
        target_shot_sec: float = 1.2,
        max_shot_sec: float = 2.5,
        selected_transitions: list[str] | None = None,
    ) -> dict[str, Any]:
        proj_root = str(project_root or self.default_project_root)
        day_str = production_date or datetime.now(LOCAL_TZ).date().isoformat()

        def _require_ok(step: str, expected_statuses: tuple[int, ...], resp_tuple):
            status, hdrs, body = resp_tuple
            if status not in expected_statuses or (
                isinstance(body, dict) and body.get("ok") is False
            ):
                raise RuntimeError(
                    f"Build flow step '{step}' failed (HTTP {status}): {body!r}"
                )
            return status, hdrs, body

        # 1. Upload voice audio
        _, _, audio_up = _require_ok(
            "upload_audio", (200,), self.upload_file(audio_path)
        )
        staged_audio = audio_up["staged_path"]

        # 2. Submit single content
        _, _, content_res = _require_ok(
            "submit_single",
            (200,),
            self.post_json(
                "/api/content/submit-single",
                {
                    "project_root": proj_root,
                    "production_date": day_str,
                    "script": script_text,
                    "title": title,
                    "audio_path": staged_audio,
                    "request_id": uuid4().hex,
                },
            ),
        )
        content_packet = content_res["result"]
        content_id = content_packet["content_id"]
        script_hash = content_packet["script_hash"]

        # 3. Quick-create SKU
        _, _, sku_res = _require_ok(
            "quick_create_sku",
            (200,),
            self.post_json(
                "/api/editor/quick-create-sku",
                {
                    "project_root": proj_root,
                    "production_date": day_str,
                    "product_name": sku_name,
                    "sku_code": sku_code,
                    "content_id": content_id,
                },
            ),
        )
        created_sku_id = sku_res["created_sku"]["sku_id"]

        # 4. Upload B-roll files
        broll_uploads: list[dict[str, Any]] = []
        staged_brolls: list[str] = []
        expected_hashes: list[str] = []
        for bp in broll_paths:
            bp_path = Path(bp)
            expected_hashes.append(_sha256_file(bp_path))
            _, _, up_body = _require_ok(
                f"upload_broll:{bp_path.name}", (200,), self.upload_file(bp_path)
            )
            broll_uploads.append(up_body)
            staged_brolls.append(up_body["staged_path"])

        # 5. Submit B-roll to SKU
        _, _, broll_res = _require_ok(
            "submit_broll",
            (200,),
            self.post_json(
                "/api/editor/submit-broll",
                {
                    "project_root": proj_root,
                    "shoot_date": day_str,
                    "sku_id": created_sku_id,
                    "files": staged_brolls,
                    "upload_mode": "cluster",
                    "owner_reference": "E2E Harness",
                },
            ),
        )
        # Resolve source_hashes from metadata_index (preferring matching sha256s)
        meta_items = (
            (broll_res.get("state") or {})
            .get("metadata_index", {})
            .get("items", [])
        )
        indexed_hashes = [
            it.get("sha256")
            for it in meta_items
            if isinstance(it, dict)
            and it.get("sha256")
            and (it.get("sku_id") == created_sku_id or it.get("sha256") in expected_hashes)
        ]
        source_hashes = list(dict.fromkeys(indexed_hashes or expected_hashes))

        # 6. Confirm product-scope intent
        _, _, intent_res = _require_ok(
            "product_scope_intent",
            (200,),
            self.post_json(
                "/api/editor/product-scope/intent",
                {
                    "project_root": proj_root,
                    "content_id": content_id,
                    "script_hash": script_hash,
                    "expected_revision": 0,
                    "confirmed": True,
                    "intent": {
                        "mode": "single",
                        "primary_sku_id": created_sku_id,
                        "allowed_sku_ids": [created_sku_id],
                        "source_hashes": source_hashes,
                        "note": "E2E full build flow confirmed",
                    },
                },
            ),
        )

        # 7. Preflight
        build_cmd: dict[str, Any] = {
            "project_root": proj_root,
            "production_date": day_str,
            "content_ids": [content_id],
            "strict_sku_match": strict_sku_match,
            "smart_audio_trim": smart_audio_trim,
            "override_pacing": override_pacing,
            "override_transitions": override_transitions,
            "min_shot_sec": min_shot_sec,
            "target_shot_sec": target_shot_sec,
            "max_shot_sec": max_shot_sec,
            "selected_transitions": list(selected_transitions or []),
            "fallback_confirmed": False,
        }
        _, _, preflight_res = _require_ok(
            "build_preflight",
            (200,),
            self.post_json("/api/editor/build/preflight", build_cmd),
        )
        confirmation_key = preflight_res["confirmation_key"]

        # 8. Start build
        start_payload = dict(build_cmd)
        start_payload["request_id"] = uuid4().hex
        start_payload["confirmation_key"] = confirmation_key
        _, _, start_res = _require_ok(
            "build_start",
            (200, 202),
            self.post_json("/api/editor/build/start", start_payload),
        )
        task_id = start_res["task"]["task_id"]

        # 9. Poll until terminal
        deadline = time.monotonic() + float(poll_timeout)
        task_data: dict[str, Any] = start_res["task"]
        while time.monotonic() < deadline:
            t_status, _, t_body = self.get_json(
                f"/api/editor/build/tasks/{task_id}",
                params={"project_root": proj_root},
            )
            if t_status == 200 and isinstance(t_body, dict) and t_body.get("task"):
                task_data = t_body["task"]
                if task_data.get("status") in {
                    "success",
                    "partial",
                    "failed",
                    "interrupted",
                }:
                    break
            time.sleep(0.25)
        else:
            raise TimeoutError(
                f"Build task {task_id} did not reach terminal state within {poll_timeout}s; last={task_data!r}"
            )

        projects = (
            ((task_data.get("result") or {}).get("build_report") or {}).get("projects")
            or []
        )
        draft_dir = ""
        if projects:
            draft_dir = (
                projects[0].get("local_draft_path")
                or projects[0].get("nas_draft_path")
                or ""
            )

        return {
            "project_root": proj_root,
            "production_date": day_str,
            "title": title,
            "content_id": content_id,
            "script_hash": script_hash,
            "sku_id": created_sku_id,
            "source_hashes": source_hashes,
            "task_id": task_id,
            "draft_dir": draft_dir,
            "audio_upload": audio_up,
            "content_submit": content_res,
            "sku_create": sku_res,
            "broll_uploads": broll_uploads,
            "broll_submit": broll_res,
            "intent": intent_res,
            "preflight": preflight_res,
            "build_start": start_res,
            "task": task_data,
        }


# ---------------------------------------------------------------------------
# 2. SunnyE2EServerHarness
# ---------------------------------------------------------------------------


class SunnyE2EServerHarness:
    """Dual-mode server harness: live SUNNY_E2E_BASE_URL or isolated ephemeral StudioWebServer."""

    _initial_mix_ref: Path | None = None

    def __init__(
        self,
        *,
        base_url: str | None = None,
        project_root: str | Path | None = None,
        client_timeout: float = 15.0,
    ) -> None:
        env_url = (
            base_url if base_url is not None else os.environ.get("SUNNY_E2E_BASE_URL", "")
        ).strip().rstrip("/")
        self.is_live = bool(env_url)
        self._explicit_base_url = env_url
        self._explicit_project_root = str(
            project_root
            if project_root is not None
            else os.environ.get("SUNNY_E2E_PROJECT_ROOT", "")
        ).strip()
        self.explicit_project_root: bool = bool(self._explicit_project_root)
        self.client_timeout = float(client_timeout)

        self._tmpdir: Path | None = None
        self._saved_env: dict[str, str | None] = {}
        self._saved_mix_ref: Path | None = None
        self._patched_mix_ref = False
        self._catalog_roots: list[Path] = []

        self.editor_home: Path | None = None
        self.store_root: Path | None = None
        self.temp_store_root: Path | None = None
        self.project_root: Path | None = None
        self.drafts_dir: Path | None = None
        self.fixtures_dir: Path | None = None

        self.server: Any = None
        self.thread: threading.Thread | None = None
        self.actual_port: int | None = None
        self.base_url: str = ""
        self.client: E2EClient | None = None
        self._started = False

    def __enter__(self) -> Self:
        return self.start()

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.stop()

    def ensure_project_catalog(
        self, project_root: str | Path | None = None
    ) -> Path | None:
        """Initialize ProjectT + SourceCatalog (catalog_shared.json) using an isolated store_root.

        Never passes store_root=None to SourceCatalog so SQLite files never leak into repo artifacts.
        Skips initialization when targeting an explicit live project_root (e.g. NAS Project T).
        """
        if project_root is None and self.is_live and self.explicit_project_root:
            return None
        target_raw = project_root if project_root is not None else self.project_root
        if target_raw is None:
            raise RuntimeError(
                "SunnyE2EServerHarness.project_root is not initialized"
            )
        target = Path(target_raw).expanduser().resolve()
        if (
            self.is_live
            and self.explicit_project_root
            and self.project_root is not None
            and target == self.project_root
        ):
            return None

        eff_store_root = self.store_root or self.temp_store_root
        if eff_store_root is None:
            if self._tmpdir is None:
                raise RuntimeError(
                    "SunnyE2EServerHarness must be started before calling ensure_project_catalog()"
                )
            eff_store_root = _ensure_safe_path(
                self._tmpdir / "temp_store_root", "temp_store_root"
            )
            eff_store_root.mkdir(parents=True, exist_ok=True)
            self.temp_store_root = eff_store_root

        from core.jewelry.project import ProjectT
        from core.jewelry.source_catalog import SourceCatalog

        prev_mode = os.environ.get("SUNNY_STUDIO_MODE")
        os.environ["SUNNY_STUDIO_MODE"] = "both"
        try:
            target.mkdir(parents=True, exist_ok=True)
            proj = ProjectT(target)
            proj.initialize()
            SourceCatalog(proj, eff_store_root).initialize()
            if target not in self._catalog_roots:
                self._catalog_roots.append(target)
        finally:
            if prev_mode is None:
                os.environ.pop("SUNNY_STUDIO_MODE", None)
            else:
                os.environ["SUNNY_STUDIO_MODE"] = prev_mode
        return target

    def start(self) -> Self:
        if self._started:
            return self
        self._tmpdir = Path(tempfile.mkdtemp(prefix="sunny_e2e_")).resolve()
        self.fixtures_dir = self._tmpdir / "fixtures"
        self.fixtures_dir.mkdir(parents=True, exist_ok=True)

        if self.is_live:
            try:
                self.temp_store_root = _ensure_safe_path(
                    self._tmpdir / "temp_store_root", "temp_store_root"
                )
                self.temp_store_root.mkdir(parents=True, exist_ok=True)
                if self._explicit_project_root:
                    self.project_root = (
                        Path(self._explicit_project_root).expanduser().resolve()
                    )
                else:
                    self.project_root = (self._tmpdir / "live_project_t").resolve()
                    self.project_root.mkdir(parents=True, exist_ok=True)
                    self.ensure_project_catalog(self.project_root)
                self.base_url = self._explicit_base_url
                parsed = urllib.parse.urlsplit(self.base_url)
                self.actual_port = parsed.port
                self.client = E2EClient(
                    self.base_url,
                    timeout=self.client_timeout,
                    default_project_root=str(self.project_root),
                )
                self._started = True
                return self
            except Exception:
                self.stop()
                raise

        # Ephemeral isolated mode
        self.editor_home = _ensure_safe_path(
            self._tmpdir / "editor_home", "editor_home"
        )
        self.store_root = _ensure_safe_path(
            self.editor_home / "data" / "agent_jobs", "store_root"
        )
        self.temp_store_root = self.store_root
        self.project_root = _ensure_safe_path(
            self._tmpdir / "project_t", "project_root"
        )
        source_catalog_root = _ensure_safe_path(
            self.editor_home / "data" / "source_catalog", "source_catalog_root"
        )
        config_root = _ensure_safe_path(
            self.editor_home / "config", "config_root"
        )
        sfx_root = _ensure_safe_path(
            self.editor_home / "data" / "sfx_library", "sfx_root"
        )
        capcut_local = _ensure_safe_path(
            self._tmpdir / "capcut_local", "capcut_local"
        )
        self.drafts_dir = _ensure_safe_path(
            capcut_local / "CapCut" / "User Data" / "Projects" / "com.lveditor.draft",
            "drafts_dir",
        )
        capcut_cache = _ensure_safe_path(
            capcut_local / "CapCut" / "User Data" / "Cache", "capcut_cache"
        )
        mix_ref = _ensure_safe_path(
            self.editor_home / "data" / "mix_reference.json", "mix_reference"
        )

        for folder in (
            self.editor_home,
            self.store_root,
            self.project_root,
            source_catalog_root,
            config_root,
            sfx_root,
            self.drafts_dir,
            capcut_cache,
            mix_ref.parent,
        ):
            folder.mkdir(parents=True, exist_ok=True)

        env_overrides: dict[str, str] = {
            "SUNNY_EDITOR_HOME": str(self.editor_home),
            "SUNNY_STUDIO_MODE": "editor-local",
            "SUNNY_STUDIO_STORE_ROOT": str(self.store_root),
            "SUNNY_PROJECT_ROOT": str(self.project_root),
            "SUNNY_SOURCE_CATALOG_ROOT": str(source_catalog_root),
            "SUNNY_STUDIO_CONFIG_ROOT": str(config_root),
            "SUNNY_MIX_REFERENCE": str(mix_ref),
            "DRAFT_AI_ARTIFACT_DIR": str(self.editor_home / "data"),
            "DRAFT_AI_CAPCUT_ROOT": str(self.drafts_dir),
            "DRAFT_AI_CAPCUT_CACHE_ROOT": str(capcut_cache),
            "DRAFT_AI_CUSTOM_SFX_ROOT": str(sfx_root),
            "CAPCUT_JEWELRY_LOCALAPPDATA": str(capcut_local),
            "CAPCUT_JEWELRY_DRAFTS_DIR": str(self.drafts_dir),
            "CAPCUT_JEWELRY_EXE_PATH": "__NONE__",
            "CAPCUT_JEWELRY_OFFLINE_AUDIO": "1",
            "SUNNY_DRAFT_WORKSPACE": "1",
        }

        self._saved_env = {k: os.environ.get(k) for k in ISOLATION_ENV_KEYS}
        orig_env_mix = self._saved_env.get("SUNNY_MIX_REFERENCE")
        pre_override_mix = (
            Path(orig_env_mix)
            if orig_env_mix
            else (REPO_ROOT / "work" / "jewelry_mix_reference.json")
        )
        pre_mix_mod = sys.modules.get("core.jewelry.mix")
        if pre_mix_mod is not None and hasattr(pre_mix_mod, "DEFAULT_MIX_REFERENCE"):
            if (
                SunnyE2EServerHarness._initial_mix_ref is None
                and "sunny_e2e_" not in str(pre_mix_mod.DEFAULT_MIX_REFERENCE).casefold()
            ):
                SunnyE2EServerHarness._initial_mix_ref = (
                    pre_mix_mod.DEFAULT_MIX_REFERENCE
                )
            self._saved_mix_ref = pre_mix_mod.DEFAULT_MIX_REFERENCE
        else:
            self._saved_mix_ref = None

        for key, val in env_overrides.items():
            os.environ[key] = val

        try:
            web_studio_mod = importlib.import_module("core.jewelry.web_studio")
            mix_mod = sys.modules.get("core.jewelry.mix") or importlib.import_module(
                "core.jewelry.mix"
            )
            jobs_mod = sys.modules.get("core.jewelry.jobs") or importlib.import_module(
                "core.jewelry.jobs"
            )
            if SunnyE2EServerHarness._initial_mix_ref is None:
                SunnyE2EServerHarness._initial_mix_ref = pre_override_mix
            if (
                self._saved_mix_ref is None
                or "sunny_e2e_" in str(self._saved_mix_ref).casefold()
            ):
                self._saved_mix_ref = SunnyE2EServerHarness._initial_mix_ref
            if hasattr(mix_mod, "DEFAULT_MIX_REFERENCE"):
                mix_mod.DEFAULT_MIX_REFERENCE = mix_ref
            if hasattr(jobs_mod, "DEFAULT_MIX_REFERENCE"):
                jobs_mod.DEFAULT_MIX_REFERENCE = mix_ref
            self._patched_mix_ref = True

            StudioWebServer = web_studio_mod.StudioWebServer

            self.server = StudioWebServer(
                role="editor",
                mode="editor-local",
                port=0,
                bind_host="127.0.0.1",
                store_root=self.store_root,
                project_root=str(self.project_root),
            )
            self.actual_port = int(self.server.actual_port)
            if self.actual_port in FORBIDDEN_PORTS:
                raise RuntimeError(
                    f"Ephemeral server bound forbidden port {self.actual_port}"
                )
            self.base_url = str(self.server.local_url).rstrip("/")
            self.thread = threading.Thread(
                target=self.server.server.serve_forever,
                name=f"sunny-e2e-server-{self.actual_port}",
                daemon=True,
            )
            self.thread.start()

            self.client = E2EClient(
                self.base_url,
                timeout=self.client_timeout,
                default_project_root=str(self.project_root),
            )
            # Wait briefly for /api/health readiness
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                status, _, payload = self.client.get_json("/api/health")
                if status == 200 and isinstance(payload, dict) and payload.get("ok"):
                    break
                time.sleep(0.05)
            else:
                raise RuntimeError("Ephemeral StudioWebServer failed health check")

            self._started = True
            return self
        except Exception:
            self.stop()
            raise

    def stop(self) -> None:
        try:
            if self.server is not None:
                with contextlib.suppress(OSError, RuntimeError):
                    self.server.server.shutdown()
                with contextlib.suppress(OSError, RuntimeError):
                    self.server.server.server_close()
            if self.thread is not None:
                with contextlib.suppress(RuntimeError):
                    self.thread.join(timeout=5)
            # Clean SourceCatalog class-level cache entries for our project_root(s)
            sc_mod = sys.modules.get("core.jewelry.source_catalog")
            if sc_mod is not None and hasattr(sc_mod, "SourceCatalog"):
                roots_to_pop: list[Path] = list(self._catalog_roots)
                if self.project_root is not None:
                    roots_to_pop.append(self.project_root)
                for root_path in roots_to_pop:
                    sc_mod.SourceCatalog.locations.pop(
                        str(root_path).casefold(), None
                    )
            self._catalog_roots.clear()
        finally:
            self.server = None
            self.thread = None
            if self._patched_mix_ref:
                restore_val = (
                    self._saved_mix_ref or SunnyE2EServerHarness._initial_mix_ref
                )
                mix_mod = sys.modules.get("core.jewelry.mix")
                jobs_mod = sys.modules.get("core.jewelry.jobs")
                if mix_mod is not None and restore_val is not None:
                    mix_mod.DEFAULT_MIX_REFERENCE = restore_val
                if jobs_mod is not None and restore_val is not None:
                    jobs_mod.DEFAULT_MIX_REFERENCE = restore_val
                self._patched_mix_ref = False
            for key, old_val in self._saved_env.items():
                if old_val is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old_val
            self._saved_env.clear()
            gc.collect()
            if self._tmpdir is not None:
                _rmtree_retry(self._tmpdir)
                self._tmpdir = None
            self._started = False


# ---------------------------------------------------------------------------
# 3. MediaFixtureFactory
# ---------------------------------------------------------------------------


class MediaFixtureFactory:
    """Generates fast deterministic synthetic audio/video/image/skill fixtures."""

    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._ffmpeg: str | None = None
        try:
            self._ffmpeg = _find_ffmpeg()
        except FileNotFoundError:
            self._ffmpeg = None

    @staticmethod
    def _write_pcm_wav(
        path: Path,
        segments: list[tuple[float, float | None, float]],
        *,
        sample_rate: int = 44100,
    ) -> Path:
        """Pure Python stdlib WAV synthesizer.

        segments: list of (duration_sec, freq_hz_or_None, amplitude_0_to_1)
        """
        frames = bytearray()
        for dur_sec, freq_hz, amp in segments:
            n_samples = max(1, round(dur_sec * sample_rate))
            if freq_hz is None or amp <= 0.0:
                frames.extend(b"\x00\x00" * n_samples)
            else:
                peak = int(32767 * min(1.0, max(0.0, amp)))
                omega = 2.0 * math.pi * float(freq_hz) / sample_rate
                chunk = [
                    int(peak * math.sin(omega * i)) for i in range(n_samples)
                ]
                frames.extend(struct.pack(f"<{len(chunk)}h", *chunk))
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(bytes(frames))
        return path

    def _transcode_audio_to_mp3(self, wav_path: Path, mp3_path: Path) -> Path:
        if not self._ffmpeg:
            raise RuntimeError("ffmpeg unavailable to transcode MP3")
        subprocess.run(
            [
                self._ffmpeg,
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(wav_path),
                "-c:a",
                "libmp3lame",
                "-b:a",
                "128k",
                str(mp3_path),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        return mp3_path

    def create_voice_with_silence(
        self,
        *,
        wav_name: str = "voice_with_silence.wav",
        mp3_name: str = "voice_with_silence.mp3",
        with_mp3: bool = True,
    ) -> dict[str, Path]:
        """[0.0-1.0s 440Hz] + [1.0-2.0s silence] + [2.0-3.2s 520Hz] + [3.2-4.0s silence] + [4.0-5.0s 660Hz]"""
        segments = [
            (1.0, 440.0, 0.30),
            (1.0, None, 0.0),
            (1.2, 520.0, 0.30),
            (0.8, None, 0.0),
            (1.0, 660.0, 0.30),
        ]
        wav_path = self._write_pcm_wav(self.base_dir / wav_name, segments)
        out: dict[str, Path] = {"wav": wav_path}
        if with_mp3 and self._ffmpeg:
            out["mp3"] = self._transcode_audio_to_mp3(
                wav_path, self.base_dir / mp3_name
            )
        return out

    def create_voice_continuous(
        self, name: str = "voice_continuous.mp3", duration: float = 3.0
    ) -> Path:
        wav_tmp = self.base_dir / f"{Path(name).stem}_tmp.wav"
        self._write_pcm_wav(wav_tmp, [(duration, 440.0, 0.30)])
        target = self.base_dir / name
        if target.suffix.lower() == ".wav" or not self._ffmpeg:
            final = target if target.suffix.lower() == ".wav" else target.with_suffix(".wav")
            wav_tmp.replace(final)
            return final
        self._transcode_audio_to_mp3(wav_tmp, target)
        wav_tmp.unlink(missing_ok=True)
        return target

    def create_silence_only(
        self, name: str = "silence_only.mp3", duration: float = 3.0
    ) -> Path:
        wav_tmp = self.base_dir / f"{Path(name).stem}_tmp.wav"
        self._write_pcm_wav(wav_tmp, [(duration, None, 0.0)])
        target = self.base_dir / name
        if target.suffix.lower() == ".wav" or not self._ffmpeg:
            final = target if target.suffix.lower() == ".wav" else target.with_suffix(".wav")
            wav_tmp.replace(final)
            return final
        self._transcode_audio_to_mp3(wav_tmp, target)
        wav_tmp.unlink(missing_ok=True)
        return target

    def create_sfx_pop(
        self, name: str = "sfx_pop.mp3", duration: float = 0.4
    ) -> Path:
        wav_tmp = self.base_dir / f"{Path(name).stem}_tmp.wav"
        self._write_pcm_wav(
            wav_tmp,
            [(duration * 0.5, 880.0, 0.40), (duration * 0.5, 1320.0, 0.25)],
        )
        target = self.base_dir / name
        if target.suffix.lower() == ".wav" or not self._ffmpeg:
            final = target if target.suffix.lower() == ".wav" else target.with_suffix(".wav")
            wav_tmp.replace(final)
            return final
        self._transcode_audio_to_mp3(wav_tmp, target)
        wav_tmp.unlink(missing_ok=True)
        return target

    def create_bgm_pad(
        self, name: str = "bgm_pad.mp3", duration: float = 6.0
    ) -> Path:
        wav_tmp = self.base_dir / f"{Path(name).stem}_tmp.wav"
        self._write_pcm_wav(wav_tmp, [(duration, 220.0, 0.12)])
        target = self.base_dir / name
        if target.suffix.lower() == ".wav" or not self._ffmpeg:
            final = target if target.suffix.lower() == ".wav" else target.with_suffix(".wav")
            wav_tmp.replace(final)
            return final
        self._transcode_audio_to_mp3(wav_tmp, target)
        wav_tmp.unlink(missing_ok=True)
        return target

    def create_broll_portrait(
        self,
        name: str = "broll_portrait_1.mp4",
        *,
        color: str = "blue",
        duration: float = 3.0,
        width: int = 1080,
        height: int = 1920,
        fps: int = 30,
    ) -> Path:
        if not self._ffmpeg:
            raise RuntimeError("ffmpeg required to synthesize MP4 B-roll fixtures")
        out = self.base_dir / name
        subprocess.run(
            [
                self._ffmpeg,
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s={width}x{height}:r={fps}:d={duration}",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                str(out),
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )
        return out

    def create_broll_rotated(
        self,
        name: str = "broll_rotated.mov",
        *,
        color: str = "teal",
        duration: float = 3.0,
        fps: int = 30,
    ) -> Path:
        """1920x1080 raw frames with -90 deg Display Matrix rotation metadata (display 1080x1920)."""
        if not self._ffmpeg:
            raise RuntimeError("ffmpeg required to synthesize MOV rotated fixture")
        out = self.base_dir / name
        raw_tmp = self.base_dir / f".raw_{Path(name).stem}.mov"
        try:
            subprocess.run(
                [
                    self._ffmpeg,
                    "-nostdin",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color=c={color}:s=1920x1080:r={fps}:d={duration}",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "ultrafast",
                    "-pix_fmt",
                    "yuv420p",
                    str(raw_tmp),
                ],
                check=True,
                capture_output=True,
                timeout=60,
            )
            subprocess.run(
                [
                    self._ffmpeg,
                    "-nostdin",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-display_rotation:v:0",
                    "-90",
                    "-i",
                    str(raw_tmp),
                    "-c",
                    "copy",
                    str(out),
                ],
                check=True,
                capture_output=True,
                timeout=60,
            )
        finally:
            raw_tmp.unlink(missing_ok=True)
        return out

    def create_logo_png(
        self,
        name: str = "logo_test.png",
        *,
        width: int = 64,
        height: int = 64,
        rgba: tuple[int, int, int, int] = (212, 175, 55, 255),
    ) -> Path:
        """Pure Python RGBA PNG generator using zlib + struct."""
        out = self.base_dir / name

        def _chunk(tag: bytes, data: bytes) -> bytes:
            return (
                struct.pack("!I", len(data))
                + tag
                + data
                + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
            )

        ihdr = struct.pack("!IIBBBBB", width, height, 8, 6, 0, 0, 0)
        pixel = bytes(rgba)
        row = b"\x00" + pixel * width
        raw_img = row * height
        idat = zlib.compress(raw_img, level=6)
        png = (
            b"\x89PNG\r\n\x1a\n"
            + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", idat)
            + _chunk(b"IEND", b"")
        )
        out.write_bytes(png)
        return out

    def create_all_standard_fixtures(self) -> dict[str, Path]:
        voice = self.create_voice_with_silence()
        res: dict[str, Path] = {
            "voice_with_silence_wav": voice["wav"],
            "voice_with_silence": voice.get("mp3", voice["wav"]),
            "voice_continuous": self.create_voice_continuous(),
            "silence_only": self.create_silence_only(),
            "broll_portrait_1": self.create_broll_portrait(
                "broll_portrait_1.mp4", color="navy"
            ),
            "broll_portrait_2": self.create_broll_portrait(
                "broll_portrait_2.mp4", color="darkgreen"
            ),
            "broll_rotated": self.create_broll_rotated("broll_rotated.mov"),
            "sfx_pop": self.create_sfx_pop(),
            "bgm_pad": self.create_bgm_pad(),
            "logo_test": self.create_logo_png(),
        }
        return res

    @staticmethod
    def create_temp_skill_dir(
        base_dir: str | Path,
        *,
        skill_id: str = "e2e_custom_skill",
        name: str = "E2E Custom Skill",
        version: str = "1.0.0",
        hooks: list[str] | None = None,
        requires_ai: bool = False,
        valid: bool = True,
        params_schema: dict[str, Any] | None = None,
    ) -> Path:
        root = Path(base_dir).resolve()
        skill_dir = root / skill_id
        skill_dir.mkdir(parents=True, exist_ok=True)
        entry_file = skill_dir / "skill_entry.py"

        if not valid:
            (skill_dir / "skill.json").write_text(
                "{invalid-json-manifest", encoding="utf-8"
            )
            return skill_dir

        hook_list = list(hooks or ["workbench_action"])
        manifest = {
            "id": skill_id,
            "name": name,
            "version": version,
            "hooks": hook_list,
            "entrypoint": "skill_entry.py:run_skill",
            "requires_ai": bool(requires_ai),
            "params_schema": params_schema
            or {
                "type": "object",
                "properties": {
                    "intensity": {"type": "number", "default": 0.5},
                    "label": {"type": "string", "default": "e2e"},
                },
            },
        }
        (skill_dir / "skill.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        entry_code = f'''"""Synthetic E2E external skill entrypoint."""

from __future__ import annotations


def run_skill(context: dict, params: dict | None = None) -> dict:
    cfg = dict(params or {{}})
    hook = str(context.get("hook") or "workbench_action")
    out = dict(context)
    notes = list(out.get("e2e_skill_trace") or [])
    notes.append(
        {{
            "skill_id": {skill_id!r},
            "hook": hook,
            "params": cfg,
        }}
    )
    out["e2e_skill_trace"] = notes
    out["ok"] = True
    return out


if __name__ == "__main__":
    import json
    import sys

    raw = sys.stdin.read().strip() or "{{}}"
    payload = json.loads(raw)
    print(json.dumps(run_skill(payload, payload.get("params")), ensure_ascii=False))
'''
        entry_file.write_text(entry_code, encoding="utf-8")
        return skill_dir


# ---------------------------------------------------------------------------
# 4. DraftInspector
# ---------------------------------------------------------------------------


class DraftInspector:
    """Opaque-box CapCut draft JSON verifier covering all 8 goals & non-hardcoding."""

    REFERENCE_FORBIDDEN_LITERALS: tuple[str, ...] = (
        "độ cứng của vòng đá",
        "độ cứng của vòng đá_AI_A_TISO_Montserrat_20261119_143203",
        "143203",
        "A385B3CF-9821-40ae-8C79-AF41BEED9AD9",
        "6afea44e256c4d0200874296_8_0",
        "D:/COMMON_ASSETS/tuấn sfx/",
        "D:\\COMMON_ASSETS\\tuấn sfx\\",
        "D:\\\\COMMON_ASSETS\\\\tuấn sfx\\\\",
        "TISO.mp4",
        "Mấy giờ\nmới nhập môn",
        "Mấy giờ\\nmới nhập môn",
    )
    SOURCE_FORBIDDEN_LITERALS: tuple[str, ...] = (
        "độ cứng của vòng đá",
        "143203",
        "A385B3CF-9821-40ae-8C79-AF41BEED9AD9",
        "6afea44e256c4d0200874296_8_0",
        "D:/COMMON_ASSETS/tuấn sfx/",
        "D:\\COMMON_ASSETS\\tuấn sfx\\",
        "D:\\\\COMMON_ASSETS\\\\tuấn sfx\\\\",
        "TISO.mp4",
        "Mấy giờ\nmới nhập môn",
        "Mấy giờ\\nmới nhập môn",
    )

    @staticmethod
    def resolve_media_path(raw_path: str, draft_dir: str | Path) -> Path:
        project_path = Path(draft_dir).expanduser().resolve()
        text = str(raw_path or "").strip()
        if not text:
            return Path("")
        norm = text.replace("\\", "/")
        if norm.startswith(f"{DRAFTPATH_PLACEHOLDER}/"):
            rel = norm[len(DRAFTPATH_PLACEHOLDER) + 1 :]
            return (project_path / Path(rel)).resolve()
        if norm == DRAFTPATH_PLACEHOLDER:
            return project_path.resolve()
        return Path(text)

    @staticmethod
    def resolve_draft(
        draft_dir: str | Path,
    ) -> tuple[Path, dict[str, Any], dict[str, Any], dict[str, Any]]:
        root = Path(draft_dir).expanduser().resolve()
        if root.is_file() and root.name == "draft_content.json":
            content_path = root
            if content_path.parent.parent.name == "Timelines":
                root = content_path.parents[2]
            else:
                root = content_path.parent
        else:
            if not root.is_dir():
                raise FileNotFoundError(f"Draft directory does not exist: {root}")
            project_json_path = root / "Timelines" / "project.json"
            content_path = root / "draft_content.json"
            if project_json_path.is_file():
                proj_data = json.loads(project_json_path.read_text(encoding="utf-8-sig"))
                main_id = str(proj_data.get("main_timeline_id") or "")
                if main_id:
                    cand = root / "Timelines" / main_id / "draft_content.json"
                    if cand.is_file():
                        content_path = cand
            if not content_path.is_file():
                cands = list((root / "Timelines").glob("*/draft_content.json"))
                if cands:
                    content_path = cands[0]
        if not content_path.is_file():
            raise FileNotFoundError(f"draft_content.json not found in {root}")

        content = json.loads(content_path.read_text(encoding="utf-8-sig"))
        meta_path = root / "draft_meta_info.json"
        meta = (
            json.loads(meta_path.read_text(encoding="utf-8-sig"))
            if meta_path.is_file()
            else {}
        )
        proj_path = root / "Timelines" / "project.json"
        project_json = (
            json.loads(proj_path.read_text(encoding="utf-8-sig"))
            if proj_path.is_file()
            else {}
        )
        return content_path, content, meta, project_json

    @classmethod
    def _extract_voice_segments(
        cls, content: dict[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, dict[str, Any]]]:
        tracks = content.get("tracks") or []
        materials = content.get("materials") or {}
        audio_mats = {
            m["id"]: m
            for m in (materials.get("audios") or [])
            if isinstance(m, dict) and "id" in m
        }
        draft_mats = {
            d["id"]: d
            for d in (materials.get("drafts") or [])
            if isinstance(d, dict) and "id" in d
        }
        audio_tracks = [t for t in tracks if t.get("type") == "audio"]
        voice_track = next(
            (t for t in audio_tracks if t.get("name") == "Voice-over"), None
        )
        if voice_track is None:
            excluded_terms = ("music", "sfx", "bgm", "nhạc", "ambient")
            voice_track = next(
                (
                    t
                    for t in audio_tracks
                    if not any(
                        term in str(t.get("name") or "").casefold()
                        for term in excluded_terms
                    )
                    and t.get("segments")
                ),
                {},
            )
        segs = list((voice_track or {}).get("segments") or [])
        # Unwrap 2-layer compound subdraft if used
        if len(segs) == 1:
            refs = segs[0].get("extra_material_refs") or []
            compound_ref = next((r for r in refs if r in draft_mats), None)
            if compound_ref is not None:
                inner = (draft_mats[compound_ref].get("draft") or {})
                inner_mats = {
                    m["id"]: m
                    for m in ((inner.get("materials") or {}).get("audios") or [])
                    if isinstance(m, dict) and "id" in m
                }
                inner_tracks = [
                    t
                    for t in (inner.get("tracks") or [])
                    if t.get("type") == "audio" and t.get("segments")
                ]
                if inner_tracks:
                    return voice_track or {}, list(inner_tracks[0]["segments"]), inner_mats
        return voice_track or {}, segs, audio_mats

    @classmethod
    def assert_goal1_audio_linked(
        cls,
        draft_dir: str | Path,
        *,
        expected_audio_name: str | None = None,
        min_segments: int = 1,
    ) -> dict[str, Any]:
        root = Path(draft_dir).expanduser().resolve()
        _, content, meta, _ = cls.resolve_draft(root)
        duration = int(content.get("duration") or 0)
        if duration <= 0:
            raise AssertionError(f"Goal 1: draft duration must be > 0, got {duration}")
        if meta:
            if not str(meta.get("draft_id") or "").strip():
                raise AssertionError("Goal 1: draft_meta_info.json missing draft_id")
            if not str(meta.get("draft_name") or "").strip():
                raise AssertionError("Goal 1: draft_meta_info.json missing draft_name")
            if int(meta.get("tm_duration") or 0) != duration:
                raise AssertionError(
                    f"Goal 1: tm_duration ({meta.get('tm_duration')}) != content.duration ({duration})"
                )

        voice_track, segs, audio_mats = cls._extract_voice_segments(content)
        if not voice_track:
            raise AssertionError("Goal 1: No voice audio track found in draft")
        if int(voice_track.get("attribute") or 0) & 1:
            raise AssertionError("Goal 1: Voice audio track is muted (attribute & 1 != 0)")
        if len(segs) < min_segments:
            raise AssertionError(
                f"Goal 1: Expected >= {min_segments} voice segments, got {len(segs)}"
            )

        linked_files: list[str] = []
        for idx, seg in enumerate(segs):
            mid = seg.get("material_id")
            mat = audio_mats.get(mid)
            if not mat:
                raise AssertionError(
                    f"Goal 1: Voice segment {idx} material_id {mid!r} missing from materials.audios"
                )
            if int(mat.get("duration") or 0) <= 0:
                raise AssertionError(
                    f"Goal 1: Voice audio material {mid!r} has non-positive duration"
                )
            mtype = str(mat.get("type") or "")
            if mtype not in {"extract_music", "music", "video_original_sound", "sound"}:
                raise AssertionError(
                    f"Goal 1: Unexpected audio material type {mtype!r}"
                )
            resolved = cls.resolve_media_path(mat.get("path", ""), root)
            if not resolved.is_file() or resolved.stat().st_size <= 0:
                raise AssertionError(
                    f"Goal 1: Linked voice audio missing on disk: {resolved}"
                )
            if (
                expected_audio_name
                and expected_audio_name.casefold() not in resolved.name.casefold()
                and expected_audio_name.casefold()
                not in str(mat.get("name") or "").casefold()
            ):
                raise AssertionError(
                    f"Goal 1: Voice audio {resolved.name!r} does not match expected {expected_audio_name!r}"
                )
            linked_files.append(str(resolved))

        return {
            "duration_us": duration,
            "voice_segments": len(segs),
            "linked_files": list(dict.fromkeys(linked_files)),
        }

    @classmethod
    def assert_goal2_silence_cut(
        cls,
        draft_dir: str | Path,
        *,
        raw_audio_duration_us: int | None = None,
        require_silence_trimmed: bool = True,
    ) -> dict[str, Any]:
        _, content, _, _ = cls.resolve_draft(draft_dir)
        _, segs, audio_mats = cls._extract_voice_segments(content)
        if not segs:
            raise AssertionError("Goal 2: No voice segments to verify silence cutting")

        prev_tgt_end = 0
        prev_src_end = 0
        total_src_dur = 0
        total_tgt_dur = 0
        skipped_gaps: list[int] = []
        mat_durations: list[int] = []

        for idx, seg in enumerate(segs):
            src = seg.get("source_timerange") or {}
            tgt = seg.get("target_timerange") or {}
            s_start = int(src.get("start", -1))
            s_dur = int(src.get("duration", -1))
            t_start = int(tgt.get("start", -1))
            t_dur = int(tgt.get("duration", -1))
            if s_start < 0 or s_dur <= 0 or t_start < 0 or t_dur <= 0:
                raise AssertionError(
                    f"Goal 2: Invalid timerange on voice segment {idx}: src={src}, tgt={tgt}"
                )
            if idx > 0:
                if abs(t_start - prev_tgt_end) > 33_334:
                    raise AssertionError(
                        f"Goal 2: Voice timeline discontinuity at seg {idx}: t_start={t_start}, prev_end={prev_tgt_end}"
                    )
                if s_start < prev_src_end - 1:
                    raise AssertionError(
                        f"Goal 2: Voice source reversed/overlapping at seg {idx}: s_start={s_start}, prev_src_end={prev_src_end}"
                    )
                if s_start > prev_src_end + 1000:
                    skipped_gaps.append(s_start - prev_src_end)
            prev_tgt_end = t_start + t_dur
            prev_src_end = s_start + s_dur
            total_src_dur += s_dur
            total_tgt_dur += t_dur
            mat = audio_mats.get(seg.get("material_id"), {})
            if mat.get("duration"):
                mat_durations.append(int(mat["duration"]))

        full_dur = raw_audio_duration_us or (max(mat_durations) if mat_durations else 0)
        first_src_start = int((segs[0].get("source_timerange") or {}).get("start", 0))
        lead_or_tail_trimmed = (
            first_src_start > 1000 or (full_dur > 0 and prev_src_end < full_dur - 1000)
        )
        if require_silence_trimmed:
            if full_dur > 0 and total_src_dur >= full_dur - 1000:
                raise AssertionError(
                    f"Goal 2: Silence not trimmed (total_src_dur={total_src_dur} >= full_dur={full_dur})"
                )
            if not skipped_gaps and not lead_or_tail_trimmed:
                raise AssertionError(
                    f"Goal 2: No internal gaps skipped and no lead/tail trimmed across {len(segs)} voice segments"
                )

        return {
            "segment_count": len(segs),
            "total_source_us": total_src_dur,
            "total_target_us": total_tgt_dur,
            "raw_audio_duration_us": full_dur,
            "skipped_gaps_us": skipped_gaps,
        }

    @classmethod
    def assert_goal3_subtitles(
        cls,
        draft_dir: str | Path,
        *,
        expected_text_substrings: list[str] | None = None,
        require_custom_font: bool = False,
    ) -> dict[str, Any]:
        _, content, _, _ = cls.resolve_draft(draft_dir)
        duration = int(content.get("duration") or 0)
        tracks = content.get("tracks") or []
        materials = content.get("materials") or {}
        text_mats = {
            m["id"]: m
            for m in (materials.get("texts") or [])
            if isinstance(m, dict) and "id" in m
        }
        template_mats = {
            m["id"]: m
            for m in (materials.get("text_templates") or [])
            if isinstance(m, dict) and "id" in m
        }

        text_tracks = [
            t for t in tracks if t.get("type") == "text" and t.get("segments")
        ]
        if not text_tracks:
            raise AssertionError("Goal 3: No non-empty text/subtitle track found")

        all_texts: list[str] = []
        seg_count = 0
        for trk in text_tracks:
            prev_end = 0
            for idx, seg in enumerate(trk.get("segments") or []):
                seg_count += 1
                tgt = seg.get("target_timerange") or {}
                t_start = int(tgt.get("start", -1))
                t_dur = int(tgt.get("duration", -1))
                if t_start < 0 or t_dur <= 0:
                    raise AssertionError(
                        f"Goal 3: Invalid text timerange at seg {idx}: {tgt}"
                    )
                if t_start + t_dur > duration + 33_334:
                    raise AssertionError(
                        f"Goal 3: Text segment {idx} exceeds draft duration ({t_start + t_dur} > {duration})"
                    )
                if idx > 0 and t_start < prev_end - 33_334:
                    raise AssertionError(
                        f"Goal 3: Overlapping text segments at seg {idx}: {t_start} < {prev_end}"
                    )
                prev_end = t_start + t_dur

                mid = seg.get("material_id")
                t_mat = text_mats.get(mid)
                if t_mat is None and mid in template_mats:
                    refs = template_mats[mid].get("text_info_resources") or []
                    if refs:
                        t_mat = text_mats.get(refs[0].get("text_material_id"))
                if t_mat is None:
                    raise AssertionError(
                        f"Goal 3: Text segment {idx} material_id {mid!r} missing"
                    )
                if str(t_mat.get("type") or "") not in {"text", "subtitle"}:
                    raise AssertionError(
                        f"Goal 3: Unexpected text material type {t_mat.get('type')!r}"
                    )
                if float(t_mat.get("font_size") or 0) <= 0:
                    raise AssertionError("Goal 3: Text material font_size must be > 0")
                raw_content = t_mat.get("content") or ""
                try:
                    body = json.loads(raw_content)
                except (TypeError, json.JSONDecodeError) as exc:
                    raise AssertionError(
                        f"Goal 3: Text material content is not valid JSON: {exc}"
                    ) from exc
                txt = body.get("text")
                if not isinstance(txt, str) or not txt.strip():
                    raise AssertionError("Goal 3: Subtitle text string is empty")
                styles = body.get("styles")
                if not isinstance(styles, list) or not styles:
                    raise AssertionError("Goal 3: Subtitle styles array is empty")
                for st in styles:
                    rng = st.get("range")
                    if (
                        not isinstance(rng, list)
                        or len(rng) != 2
                        or rng[0] < 0
                        or rng[1] > len(txt)
                        or rng[0] > rng[1]
                    ):
                        raise AssertionError(
                            f"Goal 3: Invalid style range {rng!r} for text len {len(txt)}"
                        )
                    if float(st.get("size") or 0) <= 0:
                        raise AssertionError("Goal 3: Style size must be > 0")
                    color = (
                        ((st.get("fill") or {}).get("content") or {})
                        .get("solid", {})
                        .get("color")
                    )
                    if (
                        not isinstance(color, list)
                        or len(color) != 3
                        or any(not (0.0 <= float(c) <= 1.0) for c in color)
                    ):
                        raise AssertionError(f"Goal 3: Invalid style color {color!r}")
                    font_obj = st.get("font")
                    if font_obj is None or not isinstance(font_obj, dict):
                        raise AssertionError("Goal 3: Style font must be a dict")
                    font_resource_id = str(t_mat.get("font_resource_id") or "").strip()
                    if (require_custom_font or font_resource_id) and not (
                        font_obj.get("id") or font_obj.get("path")
                    ):
                        raise AssertionError("Goal 3: Style font missing id and path")
                all_texts.append(txt)

        joined = " ".join(all_texts).casefold()
        for needle in expected_text_substrings or []:
            if needle.casefold() not in joined:
                raise AssertionError(
                    f"Goal 3: Expected subtitle substring {needle!r} not found in {joined!r}"
                )
        return {"subtitle_count": seg_count, "texts": all_texts}

    @classmethod
    def assert_goal4_transitions(
        cls,
        draft_dir: str | Path,
        *,
        require_if_multi_clip: bool = True,
    ) -> dict[str, Any]:
        _, content, _, _ = cls.resolve_draft(draft_dir)
        tracks = content.get("tracks") or []
        materials = content.get("materials") or {}
        transitions = {
            m["id"]: m
            for m in (materials.get("transitions") or [])
            if isinstance(m, dict) and "id" in m
        }
        video_tracks = [t for t in tracks if t.get("type") == "video"]
        main_track = next(
            (t for t in video_tracks if t.get("name") == "B-roll"), None
        ) or next((t for t in video_tracks if t.get("flag") == 0), None) or (
            video_tracks[0] if video_tracks else None
        )
        if not main_track:
            raise AssertionError("Goal 4: No main video track found")
        segs = main_track.get("segments") or []
        if len(segs) < 2:
            if require_if_multi_clip:
                raise AssertionError(
                    f"Goal 4: Need >= 2 B-roll clips to verify transitions, got {len(segs)}"
                )
            return {"video_segments": len(segs), "transition_count": 0}

        attached: list[dict[str, Any]] = []
        for idx, seg in enumerate(segs):
            refs = [
                transitions[r]
                for r in (seg.get("extra_material_refs") or [])
                if r in transitions
            ]
            if idx < len(segs) - 1:
                if len(refs) != 1:
                    raise AssertionError(
                        f"Goal 4: Expected 1 transition on join {idx}, found {len(refs)}"
                    )
                tr = refs[0]
                if tr.get("type") != "transition":
                    raise AssertionError(
                        f"Goal 4: Unexpected transition type {tr.get('type')!r}"
                    )
                if not str(tr.get("resource_id") or "").strip() or not str(
                    tr.get("effect_id") or ""
                ).strip():
                    raise AssertionError(
                        f"Goal 4: Transition {idx} missing resource_id or effect_id"
                    )
                tr_dur = int(tr.get("duration") or 0)
                if tr_dur <= 0:
                    raise AssertionError(
                        f"Goal 4: Transition {idx} duration must be > 0"
                    )
                max_adj = min(
                    int((seg.get("target_timerange") or {}).get("duration", 0)),
                    int((segs[idx + 1].get("target_timerange") or {}).get("duration", 0)),
                )
                if tr_dur > max_adj + 33_334:
                    raise AssertionError(
                        f"Goal 4: Transition {idx} duration ({tr_dur}) exceeds adjacent clip ({max_adj})"
                    )
                attached.append(
                    {"name": tr.get("name", ""), "resource_id": tr.get("resource_id"), "duration": tr_dur}
                )
            elif refs:
                raise AssertionError(
                    "Goal 4: Trailing video segment must not carry a transition ref"
                )

        return {"video_segments": len(segs), "transition_count": len(attached), "transitions": attached}

    @classmethod
    def assert_goal5_sfx(cls, draft_dir: str | Path) -> dict[str, Any]:
        root = Path(draft_dir).expanduser().resolve()
        _, content, _, _ = cls.resolve_draft(root)
        duration = int(content.get("duration") or 0)
        tracks = content.get("tracks") or []
        materials = content.get("materials") or {}
        audio_mats = {
            m["id"]: m
            for m in (materials.get("audios") or [])
            if isinstance(m, dict) and "id" in m
        }

        sfx_tracks = [
            t
            for t in tracks
            if t.get("type") == "audio"
            and t.get("segments")
            and (
                "sfx" in str(t.get("name") or "").lower()
                or any(
                    (audio_mats.get(seg.get("material_id")) or {}).get("type") == "sound"
                    for seg in (t.get("segments") or [])
                )
            )
        ]
        if not sfx_tracks:
            raise AssertionError("Goal 5: No dedicated SFX audio track found")

        sfx_segments: list[dict[str, Any]] = []
        for trk in sfx_tracks:
            if int(trk.get("attribute") or 0) & 1:
                raise AssertionError(
                    f"Goal 5: SFX track {trk.get('name')!r} is muted"
                )
            for seg in trk.get("segments") or []:
                tgt = seg.get("target_timerange") or {}
                t_start = int(tgt.get("start", -1))
                t_dur = int(tgt.get("duration", -1))
                if t_start < 0 or t_dur <= 0:
                    raise AssertionError(f"Goal 5: Invalid SFX timerange {tgt}")
                if t_start + t_dur > duration + 33_334:
                    raise AssertionError(
                        f"Goal 5: SFX segment extends past timeline ({t_start + t_dur} > {duration})"
                    )
                if float(seg.get("volume", 1.0)) <= 0:
                    raise AssertionError("Goal 5: SFX segment volume must be > 0")
                mat = audio_mats.get(seg.get("material_id"))
                if not mat:
                    raise AssertionError(
                        f"Goal 5: SFX material_id {seg.get('material_id')!r} missing"
                    )
                mat_type = str(mat.get("type") or "").strip().casefold()
                mat_name = str(mat.get("name") or "").strip()
                mat_name_low = mat_name.casefold()
                mat_path_low = str(mat.get("path") or "").strip().casefold()
                mat_cat_low = str(mat.get("category_name") or "").strip().casefold()
                bgm_markers = ("bgm_", "bgm-", "background_music", "background music")
                is_bgm_name = any(tok in mat_name_low or tok in mat_path_low for tok in bgm_markers)
                if mat_type == "music" or mat_type == "video_original_sound":
                    raise AssertionError(
                        f"Goal 5: SFX segment references non-SFX material type {mat.get('type')!r} ({mat_name!r})"
                    )
                if mat_type == "sound":
                    if is_bgm_name:
                        raise AssertionError(
                            f"Goal 5: SFX track contains disguised BGM material {mat_name!r}"
                        )
                elif mat_type == "extract_music":
                    non_sfx_markers = ("bgm", "music", "voice", "nhac", "nhạc")
                    has_sfx_hint = (
                        "sfx" in mat_name_low
                        or "sfx" in mat_path_low
                        or "sound" in mat_name_low
                        or "sound" in mat_path_low
                        or "sfx" in mat_cat_low
                        or "sound" in mat_cat_low
                    )
                    if is_bgm_name or any(m in mat_name_low for m in non_sfx_markers) or not has_sfx_hint:
                        raise AssertionError(
                            f"Goal 5: SFX segment has non-sound material type {mat.get('type')!r} ({mat_name!r}) without SFX provenance"
                        )
                else:
                    raise AssertionError(
                        f"Goal 5: SFX segment requires material type 'sound', got {mat.get('type')!r} ({mat_name!r})"
                    )
                resolved = cls.resolve_media_path(mat.get("path", ""), root)
                if not resolved.is_file() or resolved.stat().st_size <= 0:
                    raise AssertionError(
                        f"Goal 5: SFX media file missing or empty on disk: {resolved}"
                    )
                sfx_segments.append(
                    {"name": mat.get("name", ""), "path": str(resolved), "start": t_start, "duration": t_dur}
                )
        if not sfx_segments:
            raise AssertionError("Goal 5: SFX track contains 0 segments")
        return {"sfx_count": len(sfx_segments), "segments": sfx_segments}

    @classmethod
    def assert_goal6_text_effects(
        cls,
        draft_dir: str | Path,
        *,
        require_native_effect_or_anim: bool = True,
    ) -> dict[str, Any]:
        _, content, _, _ = cls.resolve_draft(draft_dir)
        tracks = content.get("tracks") or []
        materials = content.get("materials") or {}
        effects_by_id = {
            e["id"]: e
            for e in (materials.get("effects") or [])
            if isinstance(e, dict) and "id" in e
        }
        anims_by_id = {
            a["id"]: a
            for a in (materials.get("material_animations") or [])
            if isinstance(a, dict) and "id" in a
        }
        texts_by_id = {
            t["id"]: t
            for t in (materials.get("texts") or [])
            if isinstance(t, dict) and "id" in t
        }
        text_tracks = [
            t for t in tracks if t.get("type") == "text" and t.get("segments")
        ]
        if not text_tracks:
            raise AssertionError("Goal 6: No text track found")

        found_text_effect = 0
        found_text_glow = 0
        found_text_bubble = 0
        found_text_anim = 0
        found_keyword_highlight = 0

        for trk in text_tracks:
            for seg in trk.get("segments") or []:
                refs = seg.get("extra_material_refs") or []
                for ref in refs:
                    eff = effects_by_id.get(ref)
                    if eff:
                        etype = eff.get("type")
                        if etype == "text_effect" and (
                            eff.get("resource_id") or eff.get("effect_id")
                        ):
                            found_text_effect += 1
                        elif etype == "bloom" and eff.get("panel_id") == "text_glow":
                            found_text_glow += 1
                        elif etype == "text_shape" and (
                            eff.get("resource_id") or eff.get("effect_id")
                        ):
                            found_text_bubble += 1
                    anim = anims_by_id.get(ref)
                    if (
                        anim
                        and anim.get("type") == "sticker_animation"
                        and len(anim.get("animations") or []) >= 1
                    ):
                        found_text_anim += 1
                t_mat = texts_by_id.get(seg.get("material_id")) or {}
                try:
                    body = json.loads(t_mat.get("content") or "{}")
                except json.JSONDecodeError:
                    body = {}
                styles = body.get("styles") or []
                if any((st.get("effectStyle") or {}).get("id") for st in styles):
                    found_text_effect += 1
                if len(styles) >= 2:
                    colors = {
                        tuple(
                            ((st.get("fill") or {}).get("content") or {})
                            .get("solid", {})
                            .get("color", [])
                        )
                        for st in styles
                    }
                    bolds = {bool(st.get("bold", False)) for st in styles}
                    if len(colors) >= 2 or len(bolds) >= 2:
                        found_keyword_highlight += 1

        native_total = (
            found_text_effect + found_text_glow + found_text_bubble + found_text_anim
        )
        if require_native_effect_or_anim and native_total == 0:
            raise AssertionError(
                "Goal 6: No native TextEffect, TextGlow, TextBubble, or Text Animation found on text segments"
            )
        if native_total == 0 and found_keyword_highlight == 0:
            raise AssertionError(
                "Goal 6: No text effects, animations, or keyword highlight styles found"
            )
        return {
            "text_effect": found_text_effect,
            "text_glow": found_text_glow,
            "text_bubble": found_text_bubble,
            "text_animation": found_text_anim,
            "keyword_highlight": found_keyword_highlight,
        }

    @staticmethod
    def _is_container_rotated_portrait(media_path: Path) -> bool:
        if not media_path.is_file():
            return False
        try:
            from core.jewelry import media as jewelry_media

            asset = jewelry_media.probe_media(media_path)
            rot = int(getattr(asset, "rotation", 0) or 0)
            disp_w = int(getattr(asset, "display_width", 0) or 0)
            disp_h = int(getattr(asset, "display_height", 0) or 0)
            if abs(rot) % 180 == 90 and 0 < disp_w <= disp_h:
                return True
            if disp_w > 0 and disp_h > 0:
                return False
        except FileNotFoundError:
            pass
        except (subprocess.SubprocessError, OSError, ValueError, ImportError):
            return False

        try:
            ffprobe = _find_ffprobe()
            proc = subprocess.run(
                [
                    ffprobe,
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_streams",
                    "-of",
                    "json",
                    str(media_path),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=20,
            )
            streams = json.loads(proc.stdout).get("streams") or []
        except (FileNotFoundError, subprocess.SubprocessError, OSError, ValueError):
            return False
        if not streams:
            return False
        s0 = streams[0]
        raw_w = int(s0.get("width") or 0)
        raw_h = int(s0.get("height") or 0)
        rotations = [s0.get("tags", {}).get("rotate")] + [
            sd.get("rotation") for sd in (s0.get("side_data_list") or [])
        ]
        for val in rotations:
            if val is None or val == "":
                continue
            try:
                deg = float(val)
            except (TypeError, ValueError):
                continue
            if abs((abs(deg) % 180.0) - 90.0) < 1.0 and raw_w > 0 and raw_h > 0:
                return True
        return False

    @classmethod
    def assert_goal7_broll_portrait(
        cls,
        draft_dir: str | Path,
        *,
        check_media_exists: bool = True,
    ) -> dict[str, Any]:
        root = Path(draft_dir).expanduser().resolve()
        _, content, _, _ = cls.resolve_draft(root)
        canvas = content.get("canvas_config") or {}
        if int(canvas.get("width") or 0) != 1080 or int(canvas.get("height") or 0) != 1920:
            raise AssertionError(
                f"Goal 7: Expected 1080x1920 portrait canvas, got {canvas!r}"
            )
        fps = float(content.get("fps") or 0)
        if fps not in (30.0,):
            raise AssertionError(f"Goal 7: Expected 30 fps, got {fps}")

        tracks = content.get("tracks") or []
        materials = content.get("materials") or {}
        video_mats = {
            m["id"]: m
            for m in (materials.get("videos") or [])
            if isinstance(m, dict) and "id" in m
        }
        video_tracks = [t for t in tracks if t.get("type") == "video"]
        main_track = next(
            (t for t in video_tracks if t.get("name") == "B-roll"), None
        ) or next((t for t in video_tracks if t.get("flag") == 0), None) or (
            video_tracks[0] if video_tracks else None
        )
        if not main_track:
            raise AssertionError("Goal 7: No B-roll video track found")
        segs = main_track.get("segments") or []
        if not segs:
            raise AssertionError("Goal 7: B-roll track has 0 segments")

        expected_cursor = 0
        linked_videos: list[str] = []
        for idx, seg in enumerate(segs):
            tgt = seg.get("target_timerange") or {}
            t_start = int(tgt.get("start", -1))
            t_dur = int(tgt.get("duration", -1))
            if t_start < 0 or t_dur <= 0:
                raise AssertionError(
                    f"Goal 7: Invalid B-roll timerange at seg {idx}: {tgt}"
                )
            if abs(t_start - expected_cursor) > 33_334:
                raise AssertionError(
                    f"Goal 7: B-roll gap/overlap at seg {idx}: start={t_start}, expected={expected_cursor}"
                )
            expected_cursor = t_start + t_dur
            if float(seg.get("volume", 0.0)) != 0.0:
                raise AssertionError(
                    f"Goal 7: B-roll segment {idx} volume must be 0, got {seg.get('volume')}"
                )
            mat = video_mats.get(seg.get("material_id"))
            if not mat:
                raise AssertionError(
                    f"Goal 7: B-roll segment {idx} material_id {seg.get('material_id')!r} missing"
                )
            mat_w = int(mat.get("width") or 0)
            mat_h = int(mat.get("height") or 0)
            if mat_w <= 0 or mat_h <= 0:
                raise AssertionError(
                    f"Goal 7: B-roll material {mat.get('id')!r} invalid dimensions"
                )
            if int(mat.get("duration") or 0) <= 0:
                raise AssertionError(
                    f"Goal 7: B-roll material {mat.get('id')!r} non-positive duration"
                )
            resolved = cls.resolve_media_path(mat.get("path", ""), root)
            if check_media_exists and not resolved.is_file():
                raise AssertionError(
                    f"Goal 7: B-roll media file missing on disk: {resolved}"
                )
            if mat_w > mat_h:
                clip_cfg = seg.get("clip") or {}
                try:
                    clip_rot = float(clip_cfg.get("rotation") or 0.0)
                except (TypeError, ValueError):
                    clip_rot = 0.0
                clip_rotated_portrait = abs((abs(clip_rot) % 180.0) - 90.0) < 1.0
                if not clip_rotated_portrait and not cls._is_container_rotated_portrait(resolved):
                    raise AssertionError(
                        f"Goal 7: B-roll segment {idx} is unrotated landscape "
                        f"({mat_w}x{mat_h}, clip.rotation={clip_rot}) on 1080x1920 portrait canvas"
                    )
            linked_videos.append(str(resolved))

        return {
            "canvas": {"width": canvas.get("width"), "height": canvas.get("height")},
            "fps": fps,
            "broll_segments": len(segs),
            "timeline_covered_us": expected_cursor,
            "linked_videos": list(dict.fromkeys(linked_videos)),
        }

    @classmethod
    def assert_goal8_auto_skin_color(cls, draft_dir: str | Path) -> dict[str, Any]:
        _, content, _, _ = cls.resolve_draft(draft_dir)
        tracks = content.get("tracks") or []
        materials = content.get("materials") or {}
        effects_by_id = {
            e["id"]: e
            for e in (materials.get("effects") or [])
            if isinstance(e, dict) and "id" in e
        }
        video_mats = {
            m["id"]: m
            for m in (materials.get("videos") or [])
            if isinstance(m, dict) and "id" in m
        }
        video_tracks = [t for t in tracks if t.get("type") == "video"]
        main_track = next(
            (t for t in video_tracks if t.get("name") == "B-roll"), None
        ) or next((t for t in video_tracks if t.get("flag") == 0), None) or (
            video_tracks[0] if video_tracks else None
        )
        if not main_track or not main_track.get("segments"):
            raise AssertionError("Goal 8: No B-roll video segments to verify skin/color")

        segs = main_track["segments"]
        skin_figure_count = 0
        makeup_root_count = 0
        adjust_enabled_count = 0
        beauty_mat_flagged = 0

        for seg in segs:
            if seg.get("enable_adjust") is True:
                adjust_enabled_count += 1
            refs = seg.get("extra_material_refs") or []
            has_fig = False
            has_root = False
            for ref in refs:
                eff = effects_by_id.get(ref)
                if not eff:
                    continue
                if eff.get("type") == "figure":
                    val = float(eff.get("value") or 0.0)
                    ap_nonzero = any(
                        float(p.get("value") or 0.0) > 0
                        for p in (eff.get("adjust_params") or [])
                    )
                    fap_nonzero = any(
                        float(sub.get("value") or 0.0) > 0
                        for fap in (eff.get("face_adjust_params") or [])
                        for sub in (fap.get("adjust_params") or [])
                    )
                    if val > 0 or ap_nonzero or fap_nonzero:
                        has_fig = True
                        skin_figure_count += 1
                elif eff.get("type") == "makeup_root":
                    has_root = True
                    makeup_root_count += 1
            if has_fig and has_root:
                vmat = video_mats.get(seg.get("material_id"), {})
                if (
                    (int(vmat.get("check_flag") or 0) & 0x01000010) != 0
                    and vmat.get("is_unified_beauty_mode") is True
                    and vmat.get("is_set_beauty_mode") is True
                ):
                    beauty_mat_flagged += 1

        if skin_figure_count == 0:
            raise AssertionError("Goal 8: No active skin/beauty figure effect found")
        if makeup_root_count == 0:
            raise AssertionError("Goal 8: Missing makeup_root effect for skin/beauty")
        if beauty_mat_flagged == 0:
            raise AssertionError(
                "Goal 8: Video material beauty flags (check_flag / is_unified_beauty_mode / is_set_beauty_mode) not set"
            )
        if adjust_enabled_count == 0:
            raise AssertionError("Goal 8: No video segments have enable_adjust == True")

        from pyJianYingDraft import color_adjustment

        readback = color_adjustment.read_color_adjustments(content)
        active_color_segs = 0
        for item in readback.get("segments") or []:
            has_basic = any(
                abs(float(v.get("ui_slider_value") or 0.0)) > 1e-6
                for v in (item.get("basic_color") or {}).values()
            )
            has_hsl = any(
                bool(v.get("is_active"))
                for v in (item.get("hsl_channels") or {}).values()
            )
            if has_basic or has_hsl:
                active_color_segs += 1
        if active_color_segs == 0:
            raise AssertionError(
                "Goal 8: read_color_adjustments() reported 0 active Basic Color or HSL adjustments"
            )

        return {
            "skin_figure_count": skin_figure_count,
            "makeup_root_count": makeup_root_count,
            "beauty_mat_flagged": beauty_mat_flagged,
            "active_color_segments": active_color_segs,
        }

    @classmethod
    def assert_all_8_goals(
        cls,
        draft_dir: str | Path,
        *,
        expected_audio_name: str | None = None,
        raw_audio_duration_us: int | None = None,
        require_silence_trimmed: bool = True,
        require_transitions_if_multi: bool = True,
        require_native_text_effect: bool = True,
    ) -> dict[str, Any]:
        return {
            "goal1": cls.assert_goal1_audio_linked(
                draft_dir, expected_audio_name=expected_audio_name
            ),
            "goal2": cls.assert_goal2_silence_cut(
                draft_dir,
                raw_audio_duration_us=raw_audio_duration_us,
                require_silence_trimmed=require_silence_trimmed,
            ),
            "goal3": cls.assert_goal3_subtitles(draft_dir),
            "goal4": cls.assert_goal4_transitions(
                draft_dir, require_if_multi_clip=require_transitions_if_multi
            ),
            "goal5": cls.assert_goal5_sfx(draft_dir),
            "goal6": cls.assert_goal6_text_effects(
                draft_dir, require_native_effect_or_anim=require_native_text_effect
            ),
            "goal7": cls.assert_goal7_broll_portrait(draft_dir),
            "goal8": cls.assert_goal8_auto_skin_color(draft_dir),
        }

    @classmethod
    def assert_reference_draft_not_hardcoded(
        cls,
        draft_dir: str | Path | None = None,
        repo_root: str | Path | None = None,
        *,
        check_source: bool = True,
        check_draft: bool = True,
    ) -> dict[str, Any]:
        source_hits: list[tuple[str, str]] = []
        draft_hits: list[tuple[str, str]] = []

        if check_source:
            root = Path(repo_root or REPO_ROOT).resolve()
            scan_dirs = (
                "core",
                "capcut-mate",
                "draft_ai_agent",
                "ui",
                "sunny_portal",
                "sunny_workstation",
            )
            excluded_parts = {
                "__pycache__",
                "re_artifacts",
                "artifacts",
                "tests",
                "reports",
                "docs",
                ".git",
            }
            exts = {".py", ".js", ".html", ".css", ".json"}
            for sub in scan_dirs:
                base = root / sub
                if not base.is_dir():
                    continue
                for fpath in base.rglob("*"):
                    if not fpath.is_file() or fpath.suffix.lower() not in exts:
                        continue
                    rel_parts = set(fpath.relative_to(root).parts)
                    if rel_parts & excluded_parts:
                        continue
                    text_low = fpath.read_text(encoding="utf-8", errors="ignore").casefold()
                    for literal in cls.SOURCE_FORBIDDEN_LITERALS:
                        if literal.casefold() in text_low:
                            source_hits.append(
                                (str(fpath.relative_to(root)), literal)
                            )
            if source_hits:
                raise AssertionError(
                    f"Reference draft literal(s) found in source files: {source_hits}"
                )

        if check_draft and draft_dir is not None:
            root_d = Path(draft_dir).expanduser().resolve()
            content_path, content, meta, _ = cls.resolve_draft(root_d)
            meta_id = str(meta.get("draft_id") or "")
            if meta_id.casefold() == "a385b3cf-9821-40ae-8c79-af41beed9ad9":
                draft_hits.append(("draft_meta_info.draft_id", meta_id))
            meta_text_low = json.dumps(meta, ensure_ascii=False).casefold()
            raw_content_text = content_path.read_text(
                encoding="utf-8-sig", errors="ignore"
            )
            content_text_low = raw_content_text.casefold()
            try:
                content_obj = json.loads(raw_content_text)
                content_decoded_low = json.dumps(
                    content_obj, ensure_ascii=False
                ).casefold()
            except (TypeError, ValueError):
                content_decoded_low = (
                    json.dumps(content, ensure_ascii=False).casefold()
                    if isinstance(content, (dict, list))
                    else ""
                )
            for literal in cls.REFERENCE_FORBIDDEN_LITERALS:
                lit_low = literal.casefold()
                if lit_low in meta_text_low:
                    draft_hits.append(("draft_meta_info.json", literal))
                if lit_low in content_text_low or lit_low in content_decoded_low:
                    draft_hits.append((str(content_path.name), literal))
            mats = content.get("materials") or {}
            for txt_mat in mats.get("texts") or []:
                if (
                    str(txt_mat.get("recognize_task_id") or "").casefold()
                    == "6afea44e256c4d0200874296_8_0"
                ):
                    draft_hits.append(
                        ("materials.texts.recognize_task_id", "6afea44e256c4d0200874296_8_0")
                    )
            if draft_hits:
                raise AssertionError(
                    f"Reference draft bleed detected in {root_d}: {draft_hits}"
                )

        return {"source_hits": source_hits, "draft_hits": draft_hits}


# ---------------------------------------------------------------------------
# 5. EnvSafetyGuard
# ---------------------------------------------------------------------------


class EnvSafetyGuard:
    """R5 safety verifier for E:\\capcut rv, reference draft, and port 8782 (Sunny 1.3.14)."""

    DEFAULT_CAPCUT_RV = Path(r"E:\capcut rv")
    DEFAULT_REFERENCE_DRAFT = Path(
        r"C:\Users\Administrator\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft\độ cứng của vòng đá_AI_A_TISO_Montserrat_20261119_143203"
    )
    PORT_8782_HEALTH_URL = "http://127.0.0.1:8782/api/health"

    @staticmethod
    def snapshot_dir(path: str | Path) -> dict[str, Any]:
        root = Path(path)
        if not root.exists():
            return {
                "root": str(root),
                "exists": False,
                "file_count": 0,
                "sha256": hashlib.sha256(b"MISSING").hexdigest(),
            }
        entries: list[tuple[str, int, int]] = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames.sort()
            filenames.sort()
            dp = Path(dirpath)
            for fname in filenames:
                fp = dp / fname
                try:
                    st = fp.stat()
                except OSError:
                    continue
                rel = fp.relative_to(root).as_posix()
                entries.append((rel, int(st.st_size), int(st.st_mtime_ns)))
        entries.sort(key=lambda item: item[0])
        digest = hashlib.sha256()
        for rel, size, mtime_ns in entries:
            digest.update(f"{rel}|{size}|{mtime_ns}\n".encode())
        return {
            "root": str(root),
            "exists": True,
            "file_count": len(entries),
            "sha256": digest.hexdigest(),
        }

    @classmethod
    def assert_snapshot_unchanged(
        cls, before: dict[str, Any], path: str | Path | None = None
    ) -> dict[str, Any]:
        target = Path(path or before["root"])
        after = cls.snapshot_dir(target)
        if (
            after["exists"] != before["exists"]
            or after["file_count"] != before["file_count"]
            or after["sha256"] != before["sha256"]
        ):
            raise AssertionError(
                f"Protected directory modified ({target}): before={before}, after={after}"
            )
        return after

    @classmethod
    def check_port_8782(
        cls, *, timeout: float = 3.0, require_running: bool = False
    ) -> dict[str, Any]:
        req = urllib.request.Request(
            cls.PORT_8782_HEALTH_URL,
            headers={"Host": "127.0.0.1:8782"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=float(timeout)) as resp:
                status = int(resp.getcode())
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            if require_running:
                raise AssertionError(
                    f"Port 8782 (Sunny 1.3.14) unreachable: {exc}"
                ) from exc
            return {
                "listening": False,
                "status": 0,
                "ok": False,
                "version": "",
                "pid": 0,
                "instance": "",
                "payload": {},
            }

        if status != 200 or body.get("ok") is not True:
            raise AssertionError(
                f"Port 8782 health invalid (HTTP {status}): {body!r}"
            )
        if str(body.get("version") or "") != "1.3.14":
            raise AssertionError(
                f"Port 8782 version mismatch: expected '1.3.14', got {body.get('version')!r}"
            )
        return {
            "listening": True,
            "status": status,
            "ok": True,
            "version": str(body.get("version") or ""),
            "pid": int(body.get("pid") or 0),
            "instance": str(body.get("instance") or ""),
            "payload": body,
        }

    @classmethod
    def assert_port_8782_invariant(
        cls,
        before: dict[str, Any],
        *,
        test_server_pid: int | None = None,
        test_server_instance: str | None = None,
        timeout: float = 3.0,
    ) -> dict[str, Any]:
        after = cls.check_port_8782(
            timeout=timeout, require_running=bool(before.get("listening"))
        )
        if before.get("listening"):
            if after["pid"] != before["pid"]:
                raise AssertionError(
                    f"Port 8782 PID changed: before={before['pid']}, after={after['pid']}"
                )
            if after["instance"] != before["instance"]:
                raise AssertionError(
                    f"Port 8782 instance changed: before={before['instance']}, after={after['instance']}"
                )
            if test_server_instance and after["instance"] == test_server_instance:
                raise AssertionError(
                    "Test server instance collided with port 8782 instance!"
                )
            if (
                test_server_pid is not None
                and test_server_pid == after["pid"]
                and test_server_instance == after["instance"]
            ):
                raise AssertionError(
                    "Test server is indistinguishable from port 8782 process!"
                )
        return after


# ---------------------------------------------------------------------------
# 6. UIAuditHelper
# ---------------------------------------------------------------------------


class _EditorHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.scripts: list[str] = []
        self.stylesheets: list[str] = []
        self.inline_scripts: list[str] = []
        self.ids: list[str] = []
        self.elements: list[dict[str, Any]] = []
        self._in_script = False
        self._script_src = ""
        self._script_buf: list[str] = []
        self._in_style = False
        self._text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v if v is not None else "") for k, v in attrs}
        el_id = attr_map.get("id", "")
        if el_id:
            self.ids.append(el_id)
        self.elements.append({"tag": tag.lower(), "id": el_id, "attrs": attr_map})
        t = tag.lower()
        if t == "script":
            self._in_script = True
            self._script_src = attr_map.get("src", "").strip()
            self._script_buf = []
            if self._script_src:
                self.scripts.append(self._script_src)
        elif t == "link":
            rel = attr_map.get("rel", "").lower()
            href = attr_map.get("href", "").strip()
            if "stylesheet" in rel and href:
                self.stylesheets.append(href)
        elif t == "style":
            self._in_style = True

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "script" and self._in_script:
            if not self._script_src:
                body = "".join(self._script_buf)
                if body.strip():
                    self.inline_scripts.append(body)
            self._in_script = False
            self._script_src = ""
            self._script_buf = []
        elif t == "style":
            self._in_style = False

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self._script_buf.append(data)
        elif not self._in_style:
            stripped = data.strip()
            if stripped:
                self._text_parts.append(stripped)


class UIAuditHelper:
    """HTML asset extraction, node --check JS syntax verifier, and Playwright Chromium audit."""

    @staticmethod
    def parse_editor_assets(html_text: str) -> dict[str, Any]:
        parser = _EditorHTMLParser()
        parser.feed(html_text)
        parser.close()
        return {
            "scripts": parser.scripts,
            "stylesheets": parser.stylesheets,
            "inline_scripts": parser.inline_scripts,
            "ids": parser.ids,
            "id_set": set(parser.ids),
            "elements": parser.elements,
            "visible_text": "\n".join(parser._text_parts),
        }

    @staticmethod
    def check_js_syntax(
        js_paths_or_contents: list[str | Path],
    ) -> dict[str, Any]:
        node_exe = _find_node()
        errors: list[dict[str, str]] = []
        checked = 0
        with tempfile.TemporaryDirectory(prefix="sunny_js_chk_") as tmp:
            tmp_dir = Path(tmp)
            for idx, item in enumerate(js_paths_or_contents):
                label = f"inline_{idx}.js"
                if isinstance(item, Path) or (
                    isinstance(item, str)
                    and "\n" not in item
                    and len(item) < 512
                    and Path(item).is_file()
                ):
                    target = Path(item)
                    label = str(target)
                else:
                    target = tmp_dir / f"inline_{idx}.js"
                    target.write_text(str(item), encoding="utf-8")
                checked += 1
                proc = subprocess.run(
                    [node_exe, "--check", str(target)],
                    check=False,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=20,
                )
                if proc.returncode != 0:
                    errors.append(
                        {
                            "target": label,
                            "stderr": (proc.stderr or proc.stdout or "").strip(),
                        }
                    )
        return {"ok": len(errors) == 0, "checked": checked, "errors": errors}

    @staticmethod
    def find_playwright_python() -> str | None:
        candidates: list[str] = []
        env_py = os.environ.get("PLAYWRIGHT_PYTHON", "").strip()
        if env_py:
            candidates.append(env_py)
        candidates.append(r"C:\Python314\python.exe")
        which_py = shutil.which("python")
        if which_py:
            candidates.append(which_py)

        seen: set[str] = set()
        for cand in candidates:
            p = Path(cand)
            if not p.is_file():
                continue
            key = str(p.resolve()).casefold()
            if key in seen:
                continue
            seen.add(key)
            proc = subprocess.run(
                [str(p), "-c", "import playwright; print(playwright.__file__)"],
                check=False,
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode == 0:
                return str(p)
        return None

    @classmethod
    def run_playwright_audit(
        cls,
        base_url: str,
        *,
        timeout: int = 30,
        playwright_python: str | None = None,
    ) -> dict[str, Any]:
        py_exe = playwright_python or cls.find_playwright_python()
        if not py_exe:
            raise RuntimeError(
                "Playwright Python runtime not found (checked PLAYWRIGHT_PYTHON and C:\\Python314\\python.exe)"
            )
        target_url = f"{base_url.rstrip('/')}/editor"
        audit_script = r'''
import json
import sys
from playwright.sync_api import sync_playwright

url = sys.argv[1]
timeout_ms = int(float(sys.argv[2]) * 1000)

report = {
    "url": url,
    "status": 0,
    "title": "",
    "console_errors": [],
    "page_errors": [],
    "http_errors": [],
    "layout": {},
    "settings_audit": {},
    "mode_tabs_audit": [],
    "body_text_sample": "",
    "sap_mo_count": 0,
    "sap_mo_after_clicks": 0,
}

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    page.set_default_timeout(timeout_ms)

    page.on("console", lambda msg: report["console_errors"].append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda exc: report["page_errors"].append(str(exc)))
    page.on("response", lambda resp: report["http_errors"].append({"url": resp.url, "status": resp.status}) if resp.status >= 400 else None)

    resp = page.goto(url, wait_until="load", timeout=timeout_ms)
    report["status"] = resp.status if resp else 0
    page.wait_for_timeout(1500)
    report["title"] = page.title()

    report["layout"] = page.evaluate("""() => {
        const docEl = document.documentElement;
        const modeBar = document.querySelector('.atelier-mode-bar');
        const modeTabs = Array.from(document.querySelectorAll('.atelier-mode-tab')).filter(el => {
            const st = getComputedStyle(el);
            return st.display !== 'none' && st.visibility !== 'hidden' && !el.hidden;
        });
        let gridCols = 0;
        if (modeBar) {
            const tpl = getComputedStyle(modeBar).gridTemplateColumns || '';
            gridCols = tpl.trim() ? tpl.trim().split(/\\s+/).length : 0;
        }
        const tabRects = modeTabs.map(el => {
            const r = el.getBoundingClientRect();
            return {id: el.id || '', text: (el.innerText || '').trim(), width: r.width, height: r.height};
        });
        const bodyText = document.body ? (document.body.innerText || '') : '';
        return {
            scrollWidth: docEl.scrollWidth,
            innerWidth: window.innerWidth,
            horizontalOverflow: docEl.scrollWidth > window.innerWidth + 2,
            modeBarGridCols: gridCols,
            visibleModeTabCount: modeTabs.length,
            modeTabRects: tabRects,
            bodyTextLength: bodyText.length,
        };
    }""")

    body_text = page.evaluate("() => document.body ? (document.body.innerText || '') : ''")
    report["body_text_sample"] = body_text[:1000]
    report["sap_mo_count"] = body_text.lower().count("sắp mở")

    # Click visible mode tabs
    sap_mo_after_clicks = 0
    mode_tabs = page.locator(".atelier-mode-tab")
    tab_total = mode_tabs.count()
    for i in range(tab_total):
        el = mode_tabs.nth(i)
        if el.is_visible():
            tid = el.get_attribute("id") or f"idx_{i}"
            el.click()
            page.wait_for_timeout(150)
            box = el.bounding_box()
            report["mode_tabs_audit"].append({"id": tid, "box": box})
            tab_body_text = page.evaluate("() => document.body ? (document.body.innerText || '') : ''")
            sap_mo_after_clicks = max(sap_mo_after_clicks, tab_body_text.lower().count("sắp mở"))

    # Click Settings button and test 5-pillar tabs if present
    settings_btn = page.locator("#topSettingsBtn")
    if settings_btn.count() > 0 and settings_btn.first.is_visible():
        settings_btn.first.click()
        page.wait_for_timeout(250)
        pillar_btns = page.locator(".studio-tool, button[data-studio-tool], [data-settings-pillar], [data-pillar], .sw-pillar-btn, .stg-pillar-tab")
        pillar_results = []
        p_count = pillar_btns.count()
        for i in range(min(p_count, 10)):
            pb = pillar_btns.nth(i)
            if pb.is_visible():
                pb.click()
                page.wait_for_timeout(100)
                pillar_results.append({
                    "text": (pb.inner_text() or "").strip(),
                    "box": pb.bounding_box(),
                })
                pillar_body_text = page.evaluate("() => document.body ? (document.body.innerText || '') : ''")
                sap_mo_after_clicks = max(sap_mo_after_clicks, pillar_body_text.lower().count("sắp mở"))
        report["settings_audit"] = {
            "opened": True,
            "pillar_tabs_clicked": pillar_results,
        }
    else:
        report["settings_audit"] = {"opened": False, "pillar_tabs_clicked": []}

    final_body_text = page.evaluate("() => document.body ? (document.body.innerText || '') : ''")
    sap_mo_after_clicks = max(sap_mo_after_clicks, final_body_text.lower().count("sắp mở"))
    report["sap_mo_after_clicks"] = sap_mo_after_clicks
    report["sap_mo_count"] = max(int(report["sap_mo_count"]), int(sap_mo_after_clicks))

    browser.close()

print(json.dumps(report, ensure_ascii=False))
'''
        proc = subprocess.run(
            [py_exe, "-c", audit_script, target_url, str(timeout)],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(timeout + 15, 45),
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Playwright audit subprocess failed (rc={proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}"
            )
        stdout_lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        if not stdout_lines:
            raise RuntimeError("Playwright audit subprocess returned empty stdout")
        return json.loads(stdout_lines[-1])
