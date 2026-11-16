from __future__ import annotations

import json
import mimetypes
import os
import re
import shutil
import socket
import threading
import time
from collections import Counter
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address, ip_network
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, quote, unquote, urlsplit
from uuid import uuid4

from pydantic import Field, ValidationError

from draft_ai_agent.config import AgentSettings

from .ai_connections import AIConnections
from .animations import animation_options
from .automation import AutomationSettings, PacingSettings
from .build_runtime import (
    BuildCommand,
    BuildStart,
    BuildTasks,
    ConfirmationStore,
    build_preflight,
)
from .capcut_env import (
    check_capcut_environment,
    default_capcut_drafts_dir,
    ensure_or_install_capcut,
)
from .color_catalog import HSL_CHANNELS, color_parameters
from .connections import check_connection
from .credentials import PROVIDERS, CredentialStore
from .draft import ensure_native_template, mate_library
from .editor_operations import project_operation
from .effect_parameters import parameter_fingerprint, parameter_options
from .handoff_service import HandoffCommand, HandoffService
from .jobs import JewelryJobs
from .library import catalog_session
from .material_catalog import catalog as material_catalog
from .material_catalog import with_selected_items
from .media import file_hash
from .models import JewelryRequest
from .presentation import font_options, validate_logo
from .presentation_preview import PresentationPreview, cached_font, preview_text_layout
from .preset_imports import PresetImports, PresetRecognition, PresetSelection
from .project import (
    DEFAULT_PROJECT_ROOT,
    LOCAL_ZONE,
    TIKTOK_POLICY_CATEGORIES,
    BrollFileOverride,
    BrollSubmission,
    BrollUploadInterruptedError,
    ContentBatchItem,
    ContentSubmission,
    ContentVersionConflict,
    ProjectModel,
    ProjectT,
    audit_script_tiktok_compliance,
    fingerprint,
    load_broll_upload_checkpoint,
)
from .prompts import preset_prompt
from .providers import environment_key
from .queue import JewelryQueue
from .resource_audit import audit_transitions, default_effect_cache
from .settings import KNOWN_PARAMETERS, ConfigurationStore, StudioConfiguration
from .stickers import sticker_options
from .transition_pool import transition_metadata, transition_options
from .vibi import VibiError, VibiSpeech
from .workflow import preflight, write_json

MAX_UPLOAD_BYTES = 2 * 1024**3  # 2 GB per file
LAN_NETWORKS = tuple(
    ip_network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


class SkuStatusRequest(ProjectModel):
    project_root: str = Field(default="", max_length=1000)
    production_date: date
    sku_id: str = Field(pattern=r"^(?:ID_\d+|[A-Z]+\d{3,})$")
    action: Literal["archive", "restore"]
    confirmation_key: str = Field(default="", pattern=r"^(?:[0-9a-f]{32})?$")
    confirmation_code: str = Field(default="", max_length=80)


def _lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


class StudioWebServer:
    def __init__(
        self,
        *,
        role: str = "content",
        port: int = 8781,
        store_root: Path | None = None,
        project_root: str = DEFAULT_PROJECT_ROOT,
        mode: str = "both",
        bind_host: str | None = None,
    ):
        from .studio_runtime import MODES, configure_editor_environment
        if mode not in MODES:
            raise ValueError("Chế độ Studio chưa hợp lệ.")
        if (mode == "editor-local" and role != "editor") or (mode == "content-host" and role != "content"):
            raise ValueError("Vai trò Content/Editor chưa khớp chế độ chạy.")
        if mode == "editor-local":
            configure_editor_environment()
        self.mode = mode
        self.role = role
        self.port = port
        self.workspace = Path(__file__).resolve().parents[2]
        self.store_root = (
            store_root or Path(os.environ.get("SUNNY_STUDIO_STORE_ROOT") or (AgentSettings().artifact_dir / "agent_jobs"))
        ).resolve()
        self.store_root.mkdir(parents=True, exist_ok=True)
        self.upload_staging = self.store_root / "web_studio_uploads"
        self.upload_staging.mkdir(parents=True, exist_ok=True)
        self.checkpoint_path = self.store_root / "broll_upload_checkpoint.json"
        self.default_project_root = project_root
        self.jobs = JewelryJobs(self.store_root)
        self.settings = ConfigurationStore(self.store_root)
        self.ai_connections = AIConnections(self.store_root)
        self.lock = threading.RLock()
        self.sku_confirmations: dict[str, dict] = {}
        self.speech = VibiSpeech(self.store_root / "vibi_speech")
        self.presentation_preview = PresentationPreview()
        self.workflow_confirmations = ConfirmationStore()
        self.build_tasks = BuildTasks(self)
        self.handoffs = HandoffService(self)
        from .workflow_reviews import WorkflowReviews

        self.workflow_reviews = WorkflowReviews(self)
        from .source_workspace import SourceWorkspace

        self.sources = SourceWorkspace(self)

        studio = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def _send_json(self, status: int, payload: dict):
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                if getattr(self, "workstation_cookie", ""):
                    self.send_header("Set-Cookie", self.workstation_cookie)
                if studio.mode == "both" and not urlsplit(self.path).path.startswith(("/api/content/tts/", "/api/editor/")):
                    self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header(
                    "Access-Control-Allow-Headers",
                    "Content-Type, X-File-Name",
                )
                self.send_header(
                    "Access-Control-Allow-Methods",
                    "GET, POST, OPTIONS",
                )
                self.end_headers()
                self.wfile.write(body)

            def _send_html(self, html_path: Path, *, embed_nonce: str = ""):
                html = html_path.read_text(encoding="utf-8")
                if studio.mode == "editor-local":
                    html = html.replace('/ui/editor_workstation.js', '/ui/editor_local.js')
                    html = html.replace('<html lang="vi">', '<html lang="vi" data-studio-mode="editor-local">')
                    html = html.replace('Mở thư mục CapCut máy chủ', 'Mở thư mục CapCut PC này')
                    html = html.replace('Bản CapCut trên máy chủ (không phải PC LAN)', 'Bản CapCut trên PC này')
                    html = html.replace('Máy chủ đã cài CapCut', 'PC này đã cài CapCut').replace('Máy chủ chưa cài CapCut', 'PC này chưa cài CapCut')
                if html_path.name.endswith("3d_studio.html"):
                    html = html.replace("</body>", '<script src="/ui/studio_runtime.js"></script></body>')
                if embed_nonce:
                    html = html.replace("</body>", '<script id="sunnyEditorEmbed" data-nonce="' + embed_nonce + '" src="/ui/editor_embed.js"></script></body>')
                body = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                if embed_nonce:
                    self.send_header("Content-Security-Policy", "frame-ancestors https://barotool.indevs.in; object-src 'none'; base-uri 'self'")
                    self.send_header("Referrer-Policy", "no-referrer")
                elif studio.mode != "both":
                    self.send_header("X-Frame-Options", "DENY")
                if html_path.parent.name == "sunny_portal":
                    from sunny_portal.server import CSP
                    self.send_header("Content-Security-Policy", CSP)
                    self.send_header("Referrer-Policy", "no-referrer")
                    self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)

            def _check_sku_origin(self):
                host = self.headers.get("Host", "").lower()
                local = ip_address(self.connection.getsockname()[0])
                peer = ip_address(self.client_address[0])
                allowed = {f"{local}:{studio.actual_port}"}
                if local.is_loopback:
                    allowed.add(f"localhost:{studio.actual_port}")
                if (
                    host not in allowed
                    or not (peer.is_loopback or any(peer in n for n in LAN_NETWORKS))
                    or self.headers.get("Origin", "").lower() != "http://" + host
                    or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin")
                ):
                    raise ValueError(
                        "Thao tác SKU cần được mở từ trang Editor cùng máy chủ."
                    )
                return f"{host}|{peer}"

            def _check_editor_origin(self, *, navigation=False, local_only=False):
                host = self.headers.get("Host", "").lower()
                peer = ip_address(self.client_address[0])
                local = ip_address(self.connection.getsockname()[0])
                allowed = {f"{local}:{studio.actual_port}"}
                if local.is_loopback:
                    allowed.add(f"localhost:{studio.actual_port}")
                origin = self.headers.get("Origin", "").lower()
                if (
                    host not in allowed
                    or not (peer.is_loopback or any(peer in network for network in LAN_NETWORKS))
                    or (origin and origin != "http://" + host)
                    or (not navigation and not origin)
                    or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none")
                ):
                    raise ValueError("Mở thao tác này từ Editor cùng địa chỉ máy chủ trong LAN.")
                if local_only and not (peer.is_loopback or peer == local):
                    raise ValueError("Thao tác này dùng CapCut trên máy chủ. PC LAN hãy tải draft và gửi ZIP bản sửa của mình.")
                return f"{host}|{peer}"

            def _check_runtime_access(self, *, post=False):
                if studio.mode == "both":
                    return
                peer = ip_address(self.client_address[0])
                local = ip_address(self.connection.getsockname()[0])
                host = self.headers.get("Host", "").lower()
                allowed = {f"{local}:{studio.actual_port}"}
                if local.is_loopback:
                    allowed.add(f"localhost:{studio.actual_port}")
                if len(self.headers.get_all("Host", [])) != 1 or host not in allowed or not (peer.is_loopback or any(peer in network for network in LAN_NETWORKS)):
                    raise ValueError("Mở Studio bằng địa chỉ nội bộ trên cùng LAN hoặc localhost của PC này.")
                origin = self.headers.get("Origin", "").lower()
                if len(self.headers.get_all("Origin", [])) > 1 or (origin and origin != "http://" + host) or (post and (not origin or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin"))):
                    raise ValueError("Thao tác cần được gửi từ chính giao diện Studio đang mở.")

            def _send_download(self, file_path: Path, *, name="SunnyGems-draft.zip"):
                with file_path.open("rb") as stream:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/zip")
                    self.send_header("Content-Length", str(file_path.stat().st_size))
                    self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(name))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    shutil.copyfileobj(stream, self.wfile, 1024 * 1024)

            def _send_file(self, file_path: Path):
                body = file_path.read_bytes()
                ctype = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self):
                if urlsplit(self.path).path.startswith("/api/editor/"):
                    try:
                        self._check_editor_origin(navigation=True)
                    except ValueError as exc:
                        self._send_json(403, {"error": str(exc)})
                        return
                if urlsplit(self.path).path.startswith("/api/content/tts/"):
                    try:
                        self._check_speech_origin()
                    except VibiError as exc:
                        self._send_json(
                            exc.status, {"error": str(exc), "code": exc.code}
                        )
                        return
                self._send_json(200, {"ok": True})

            def _check_speech_origin(self, *, local_only: bool = False):
                host = self.headers.get("Host", "").lower()
                peer = ip_address(self.client_address[0])
                local = ip_address(self.connection.getsockname()[0])
                allowed = {f"{local}:{studio.actual_port}"}
                if local.is_loopback:
                    allowed.add(f"localhost:{studio.actual_port}")
                origin = self.headers.get("Origin")
                if local_only and not (peer.is_loopback and local.is_loopback):
                    raise VibiError(
                        "Cấu hình API key tại localhost trên máy Content. Các máy LAN dùng chung kết nối này.",
                        "VIBI_LOCAL_ONLY",
                        403,
                    )
                if host not in allowed or not (
                    peer.is_loopback or any(peer in network for network in LAN_NETWORKS)
                ):
                    raise VibiError(
                        "Mở Content bằng IP LAN của máy chủ hoặc localhost để dùng Vibi.",
                        "VIBI_LAN_ONLY",
                        403,
                    )
                if self.headers.get("Sec-Fetch-Site") not in (
                    None,
                    "same-origin",
                    "none",
                ) or (origin and origin.lower() != "http://" + host):
                    raise VibiError(
                        "Mở giao diện Content cùng địa chỉ máy chủ để dùng Vibi.",
                        "VIBI_ORIGIN",
                        403,
                    )

            def do_GET(self):
                parsed = urlsplit(self.path)
                path = parsed.path
                query = parse_qs(parsed.query)
                try:
                    self._check_runtime_access()
                    from .studio_runtime import allows_request, runtime_status
                    if not allows_request(studio.mode, path, "GET"):
                        self._send_json(403, {"ok": False, "code": "WRONG_STUDIO_ROLE", "error": "Máy này chỉ host Content. Mở Editor bằng Sunny Launcher trên PC của bạn."})
                        return
                    if path in {"/api/health", "/api/runtime", "/api/editor/server-health"}:
                        self._send_json(200, runtime_status(studio))
                        return
                    from .ai_connection_http import handle_ai_connection
                    if handle_ai_connection(studio, self):
                        return
                    if path.startswith("/api/editor/local/"):
                        from .local_editor_http import handle_local_editor
                        if handle_local_editor(studio, self):
                            return
                    if path in {"/sunnytool", "/sunnytool/"} or (path == "/editor" and studio.mode == "content-host"):
                        self._send_html(studio.workspace / "sunny_portal/index.html")
                        return
                    if path.startswith("/sunnytool/"):
                        from sunny_portal.server import PUBLIC_FILES
                        name = path.removeprefix("/sunnytool/")
                        if name not in PUBLIC_FILES:
                            self._send_json(404, {"ok": False, "error": "Không có tài nguyên này."})
                            return
                        self._send_file(studio.workspace / "sunny_portal" / name)
                        return
                    if path == "/content" and studio.mode == "editor-local":
                        from .studio_runtime import content_url
                        self.send_response(302)
                        self.send_header("Location", content_url())
                        self.end_headers()
                        return
                    from .workstation_http import handle_browser
                    if handle_browser(studio, self):
                        return
                    if studio.sources.handle(self):
                        return
                    if path.startswith("/api/content/tts/"):
                        self._check_speech_origin()
                        first = lambda name, default="": query.get(name, [default])[0]
                        if path == "/api/content/tts/status":
                            self._send_json(
                                200,
                                {
                                    **studio.speech.status(),
                                    "can_manage_key": ip_address(
                                        self.client_address[0]
                                    ).is_loopback
                                    and ip_address(
                                        self.connection.getsockname()[0]
                                    ).is_loopback,
                                },
                            )
                        elif path == "/api/content/tts/catalog":
                            self._send_json(
                                200,
                                studio.speech.catalog(first("provider", "elevenlabs")),
                            )
                        elif path == "/api/content/tts/voices":
                            self._send_json(
                                200,
                                studio.speech.list_voices(
                                    first("provider", "elevenlabs"),
                                    first("library", "shared"),
                                    search=first("search"),
                                    language=first("language"),
                                    gender=first("gender"),
                                    page=int(first("page", "1")),
                                ),
                            )
                        elif path == "/api/content/tts/tasks":
                            self._send_json(200, studio.speech.recent())
                        elif path.startswith("/api/content/tts/tasks/"):
                            self._send_json(
                                200, studio.speech.task(path.rsplit("/", 1)[-1])
                            )
                        elif path.startswith("/api/content/tts/audio/"):
                            self._send_file(
                                studio.speech.audio_path(path.rsplit("/", 1)[-1])
                            )
                        elif path.startswith("/api/content/tts/preview/"):
                            self._send_file(
                                studio.speech.preview_path(path.rsplit("/", 1)[-1])
                            )
                        else:
                            self._send_json(
                                404, {"error": "Chưa có đường dẫn Vibi này."}
                            )
                        return
                    if path == "/api/editor/product-scope/media":
                        from .product_scope import stream_source

                        self._check_editor_origin(navigation=True)
                        project = studio.project(query.get("project_root", [""])[0])
                        stream_source(self, project, query.get("source_hash", [""])[0])
                        return
                    if path == "/api/editor/handoff/download":
                        self._check_editor_origin(navigation=True)
                        data = {"project_root": query.get("project_root", [""])[0], "job_id": query.get("job_id", [""])[0]}
                        self._send_download(studio.handoffs.package(data))
                        return
                    if path == "/api/editor/review/image":
                        self._check_editor_origin(navigation=True)
                        self._send_file(studio.workflow_reviews.image({key: query.get(key, [""])[0] for key in ("project_root", "job_id", "shot_index")}))
                        return
                    if path.startswith("/api/editor/build/tasks"):
                        from .workflow_status import describe_task

                        self._check_editor_origin(navigation=True)
                        root = str(ProjectT(query.get("project_root", [""])[0] or studio.default_project_root).root)
                        if path == "/api/editor/build/tasks":
                            self._send_json(200, {"ok": True, "tasks": [describe_task(studio.jobs, task) for task in studio.build_tasks.list(root)]})
                        else:
                            task = studio.build_tasks.get(path.rsplit("/", 1)[-1])
                            if task["project_root"] != root:
                                raise ValueError("Lượt dựng không thuộc Project đang mở.")
                            self._send_json(200, {"ok": True, "task": describe_task(studio.jobs, task)})
                        return
                    if path == "/api/editor/server-health":
                        from sunny_workstation import VERSION
                        self._send_json(200, {"ok": True, "version": VERSION, "pid": os.getpid(), "instance": os.environ.get("SUNNY_SERVER_INSTANCE", "")})
                        return
                    if path in ("/", "/index.html"):
                        fname = (
                            "content_3d_studio.html"
                            if studio.role == "content"
                            else "editor_3d_studio.html"
                        )
                        self._send_html(studio.workspace / "ui" / fname)
                    elif path == "/content":
                        self._send_html(
                            studio.workspace / "ui" / "content_3d_studio.html"
                        )
                    elif path == "/editor":
                        self._send_html(
                            studio.workspace / "ui" / "editor_3d_studio.html"
                        )
                    elif path in (
                        "/ui/editor_workflow.js", "/ui/editor_workflow.css",
                        "/ui/editor_workstation.js", "/ui/editor_workstation.css",
                        "/ui/studio_brand_shine.js", "/ui/studio_brand_shine.css",
                        "/ui/studio_cursor.js", "/ui/studio_cursor.css",
                        "/ui/content_cursor.json", "/ui/editor_cursor.json",
                        "/ui/editor_preview_model.js", "/ui/editor_preview_canvas.js",
                        "/ui/editor_presentation_preview.js", "/ui/editor_presentation_preview.css",
                        "/ui/editor_settings_workspace.js", "/ui/editor_settings_workspace.css",
                        "/ui/editor_ai_connection.js", "/ui/editor_ai_connection.css",
                        "/ui/studio_product_scope.js", "/ui/studio_product_scope.css",
                        "/ui/source_workspace.js", "/ui/source_workspace.css", "/ui/source_hash_worker.js",
                        "/ui/editor_local.js", "/ui/studio_runtime.js", "/ui/editor_embed.js",
                    ):
                        self._send_file(studio.workspace / "ui" / Path(path).name)
                    elif path in ("/content_studio.js", "/ui/content_studio.js"):
                        self._send_file(studio.workspace / "ui" / "content_studio.js")
                    elif path in ("/content_tts.js", "/ui/content_tts.js"):
                        self._send_file(studio.workspace / "ui" / "content_tts.js")
                    elif path in (
                        "/sunny_gems_logo.png",
                        "/ui/sunny_gems_logo.png",
                        "/favicon.ico",
                    ):
                        logo_file = studio.workspace / "ui" / "sunny_gems_logo.png"
                        if logo_file.is_file():
                            self._send_file(logo_file)
                        else:
                            self._send_json(404, {"error": "Không tìm thấy file logo"})
                    elif path == "/api/editor/presentation/image":
                        self._check_editor_origin(navigation=True)
                        body = studio.presentation_preview.image(query.get("token", [""])[0])
                        self.send_response(200)
                        self.send_header("Content-Type", "image/png")
                        self.send_header("Content-Length", str(len(body)))
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("X-Content-Type-Options", "nosniff")
                        self.end_headers()
                        self.wfile.write(body)
                    elif path == "/api/editor/presentation/font":
                        self._check_editor_origin(navigation=True)
                        rid = query.get("resource_id", [""])[0]
                        option = font_options(mate_library()).get(rid)
                        if option is None:
                            raise ValueError("Font không nằm trong danh sách CapCut.")
                        prefs = studio._load_form_preferences()
                        cache = prefs.get("effect_cache_dir") or default_effect_cache()
                        self._send_file(cached_font(Path(cache) if cache else None, option.value))
                    elif path == "/api/state":
                        root_str = (
                            query.get("project_root", [studio.default_project_root])[0]
                            or studio.default_project_root
                        )
                        day_str = (
                            query.get("date", [None])[0]
                            or query.get("production_date", [None])[0]
                            or datetime.now(LOCAL_ZONE).date().isoformat()
                        )
                        auto_date = query.get("auto_date", ["0"])[0] == "1"
                        self._send_json(
                            200,
                            studio.get_state(root_str, day_str, auto_date=auto_date) | {"client_on_server": ip_address(self.client_address[0]).is_loopback or self.client_address[0] == self.connection.getsockname()[0]},
                        )
                    elif path == "/api/editor/build-logs":
                        root_str = (
                            query.get("project_root", [studio.default_project_root])[0]
                            or studio.default_project_root
                        )
                        self._send_json(200, studio.get_build_logs(root_str))
                    elif path == "/api/settings/full":
                        self._send_json(200, studio.get_settings_full())
                    elif path == "/api/settings/catalog":
                        panel = query.get("panel", ["transitions"])[0]
                        q_str = query.get("query", [""])[0]
                        flt = query.get("filter_mode", ["all"])[0]
                        sel_raw = query.get("selected_ids", [""])[0]
                        sel_ids = [s.strip() for s in sel_raw.split(",") if s.strip()]
                        page = int(query.get("page", ["1"])[0] or "1")
                        page_size = int(query.get("page_size", ["24"])[0] or "24")
                        self._send_json(
                            200,
                            studio.query_settings_catalog(
                                panel=panel,
                                query=q_str,
                                filter_mode=flt,
                                selected_ids=sel_ids,
                                page=page,
                                page_size=page_size,
                            ),
                        )
                    elif path == "/api/settings/import/image":
                        import_id = query.get("import_id", [""])[0]
                        image_id = query.get("image_id", [""])[0]
                        img_path = studio.get_import_image_path(import_id, image_id)
                        self._send_file(img_path)
                    else:
                        self._send_json(404, {"error": f"Không tìm thấy đường dẫn {path}"})
                except VibiError as exc:
                    self._send_json(exc.status, {"error": str(exc), "code": exc.code})
                except Exception as exc:  # noqa: BLE001
                    self._send_json(400, {"error": str(exc)})

            def do_POST(self):
                if urlsplit(self.path).path == "/editor/embed":
                    self._serve_editor_embed()
                    return
                try:
                    self._check_runtime_access(post=True)
                    from .studio_runtime import allows_request
                    if not allows_request(studio.mode, urlsplit(self.path).path, "POST"):
                        self._send_json(403, {"ok": False, "code": "WRONG_STUDIO_ROLE", "error": "Mở đúng Content hoặc Editor trên PC này để thao tác."})
                        return
                except ValueError as exc:
                    self._send_json(403, {"ok": False, "error": str(exc)})
                    return
                from .workstation_hub import workstation_hub
                updates = workstation_hub(studio).updates
                exempt = urlsplit(self.path).path in {"/api/editor/workstation/server-prepare", "/api/editor/workstation/server-apply", "/api/editor/local/update/prepare", "/api/editor/local/update/apply"}
                with updates.lock:
                    if updates.maintenance and not exempt:
                        self._send_json(503, {"ok": False, "error": "Máy chủ đang chuyển phiên bản. Giữ trang mở và chờ kết nối lại."})
                        return
                    if not exempt:
                        updates.active_requests += 1
                try:
                    self._do_POST()
                finally:
                    if not exempt:
                        with updates.lock:
                            updates.active_requests -= 1

            def _serve_editor_embed(self):
                from sunny_workstation.web_bridge import ORIGIN, consume_grant
                from .studio_runtime import editor_home

                try:
                    if (
                        studio.mode != "editor-local"
                        or not ip_address(self.client_address[0]).is_loopback
                        or len(self.headers.get_all("Host", [])) != 1
                        or self.headers.get("Host") != f"127.0.0.1:{studio.actual_port}"
                        or len(self.headers.get_all("Origin", [])) != 1
                        or self.headers.get("Origin") != ORIGIN
                        or self.headers.get("Transfer-Encoding")
                        or len(self.headers.get_all("Content-Length", [])) != 1
                        or self.headers.get_content_type() != "application/x-www-form-urlencoded"
                        or urlsplit(self.path).query
                    ):
                        raise ValueError("Kết nối khung Editor yêu cầu xác nhận từ SunnyTool trên PC này.")
                    length = int(self.headers["Content-Length"])
                    if not 1 <= length <= 256:
                        raise ValueError("Xác nhận kết nối không hợp lệ.")
                    self.connection.settimeout(5)
                    fields = parse_qs(self.rfile.read(length).decode("ascii"), strict_parsing=True, max_num_fields=1)
                    if set(fields) != {"grant"} or len(fields["grant"]) != 1:
                        raise ValueError("Xác nhận kết nối không hợp lệ.")
                    nonce = consume_grant(editor_home(), fields["grant"][0], instance=getattr(studio, "instance", os.environ.get("SUNNY_SERVER_INSTANCE", "")), port=studio.actual_port)
                    self._send_html(studio.workspace / "ui/editor_3d_studio.html", embed_nonce=nonce)
                except (OSError, ValueError) as error:
                    self._send_json(403, {"ok": False, "error": str(error)})

            def _do_POST(self):
                parsed = urlsplit(self.path)
                path = parsed.path
                try:
                    from .studio_runtime import allows_request
                    if not allows_request(studio.mode, path, "POST"):
                        self._send_json(403, {"ok": False, "code": "WRONG_STUDIO_ROLE", "error": "Thao tác này thuộc bộ chạy Studio khác; dữ liệu được giữ nguyên."})
                        return
                    if studio.mode == "editor-local":
                        self._check_editor_origin()
                    from .ai_connection_http import handle_ai_connection
                    if handle_ai_connection(studio, self, post=True):
                        return
                    if path.startswith("/api/editor/local/"):
                        from .local_editor_http import handle_local_editor
                        if handle_local_editor(studio, self, post=True):
                            return
                    from .workstation_http import handle_browser
                    if handle_browser(studio, self, post=True):
                        return
                    if studio.sources.handle(self, post=True):
                        return
                    length = int(self.headers.get("Content-Length", "0"))
                    sku_scope = ""
                    editor_scope = ""
                    protected_editor = path.startswith(("/api/editor/build/", "/api/editor/handoff/", "/api/editor/cleanup/", "/api/editor/review/", "/api/editor/product-scope/")) or path in {"/api/editor/auto-build", "/api/editor/sync-pc-to-nas", "/api/editor/cleanup-old-builds", "/api/editor/open-drafts-dir", "/api/editor/check-capcut", "/api/editor/quick-create-sku", "/api/editor/presentation/text-layout"}
                    if protected_editor:
                        editor_scope = self._check_editor_origin(local_only=path in {"/api/editor/open-drafts-dir", "/api/editor/check-capcut", "/api/editor/sync-pc-to-nas", "/api/editor/handoff/server-preview"})
                        if path == "/api/editor/handoff/upload":
                            if not 0 < length <= 8 * 1024**3 or not unquote(self.headers.get("X-File-Name", "")).lower().endswith(".zip"):
                                raise ValueError("Chọn gói ZIP dự án, tối đa 8 GB.")
                            upload_id = uuid4().hex
                            folder = studio.upload_staging / upload_id
                            folder.mkdir()
                            target = folder / "handoff.zip"
                            remaining = length
                            self.connection.settimeout(180)
                            try:
                                with target.open("xb") as out:
                                    while remaining:
                                        chunk = self.rfile.read(min(1024 * 1024, remaining))
                                        if not chunk:
                                            raise ValueError("Tải gói chưa hoàn tất. Giữ nguyên bản NAS; chọn ZIP và thử lại.")
                                        out.write(chunk)
                                        remaining -= len(chunk)
                            except (OSError, ValueError):
                                target.unlink(missing_ok=True)
                                raise
                            self._send_json(200, {"ok": True, "upload_id": upload_id})
                            return
                        if not 0 < length <= 65536 or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                            raise ValueError("Yêu cầu Editor cần JSON hợp lệ, tối đa 64 KB.")
                    if path.startswith("/api/editor/sku-status/"):
                        sku_scope = self._check_sku_origin()
                        if (
                            not 0 < length <= 8192
                            or self.headers.get("Content-Type", "").split(";")[0]
                            != "application/json"
                        ):
                            raise ValueError("Yêu cầu SKU cần JSON hợp lệ, tối đa 8 KB.")
                    if path.startswith("/api/content/tts/"):
                        self._check_speech_origin()
                        if (
                            not 0 < length <= 512000
                            or self.headers.get("Content-Type", "").split(";")[0]
                            != "application/json"
                        ):
                            raise VibiError(
                                "Yêu cầu Vibi cần JSON hợp lệ và không quá 500 KB.",
                                "VIBI_REQUEST_SIZE",
                            )
                    if path == "/api/upload-file":
                        if length <= 0 or length > MAX_UPLOAD_BYTES:
                            raise ValueError("Kích thước file tải lên không hợp lệ")
                        raw_name = unquote(
                            self.headers.get("X-File-Name", "uploaded_file.bin")
                        )
                        clean_name = Path(raw_name).name or "uploaded_file.bin"
                        folder = studio.upload_staging / uuid4().hex
                        folder.mkdir(parents=True, exist_ok=True)
                        target = folder / clean_name
                        remaining = length
                        with target.open("wb") as out:
                            while remaining > 0:
                                chunk = self.rfile.read(min(4 * 1024 * 1024, remaining))
                                if not chunk:
                                    break
                                out.write(chunk)
                                remaining -= len(chunk)
                        if remaining:
                            target.unlink(missing_ok=True)
                            raise ValueError("Tải tệp chưa hoàn tất. Chọn lại tệp và thử lại.")
                        self._send_json(
                            200,
                            {
                                "ok": True,
                                "staged_path": str(target.resolve()),
                                "file_name": clean_name,
                                "size_bytes": target.stat().st_size,
                            },
                        )
                        return

                    raw_body = self.rfile.read(length) if length > 0 else b"{}"
                    data = json.loads(raw_body.decode("utf-8"))
                    if path.startswith("/api/editor/product-scope/"):
                        from .product_scope import (
                            IdentityCommand,
                            IntentCommand,
                            ProductScopeStore,
                        )

                        model = IntentCommand if path.endswith("/intent") else IdentityCommand if path.endswith("/identity") else None
                        if model is None:
                            raise ValueError("Thao tác phạm vi sản phẩm chưa hợp lệ.")
                        command = model.model_validate(data)
                        project = studio.project(command.project_root)
                        store = ProductScopeStore(project)
                        record = store.save_intent(command) if isinstance(command, IntentCommand) else store.save_identity(command)
                        self._send_json(200, {"ok": True, "record": record})
                        return
                    if (
                        path.startswith("/api/settings/credentials/")
                        and isinstance(data, dict)
                        and str(data.get("provider") or "").strip() == "OPENAI_API_KEY"
                    ):
                        raise ValueError("Quản lý OpenAI trong khung AI đọc hình video tại Thiết lập → Hệ thống của Editor localhost trên PC này.")
                    if (
                        path.startswith("/api/settings/credentials/")
                        and isinstance(data, dict)
                        and str(data.get("provider") or "").strip() == "VIBI_API_KEY"
                    ):
                        self._check_speech_origin(local_only=True)
                    if path.startswith("/api/content/tts/"):
                        if not isinstance(data, dict):
                            raise VibiError("Yêu cầu Vibi cần một đối tượng JSON.")
                        if path == "/api/content/tts/connect":
                            if data.get("api_key"):
                                self._check_speech_origin(local_only=True)
                            result = studio.speech.connect(
                                str(data.get("api_key") or "")
                            )
                        elif path == "/api/content/tts/check-script":
                            result = studio.speech.check_script(
                                str(data.get("task_id") or ""), data.get("text")
                            )
                        elif path == "/api/content/tts/quote":
                            result = studio.speech.quote(data)
                        elif path == "/api/content/tts/create":
                            result = studio.speech.create(
                                str(data.get("quote_id") or ""),
                                data.get("confirmed") is True,
                            )
                        else:
                            raise VibiError("Chưa có thao tác Vibi này.", status=404)
                        self._send_json(200, result)
                        return

                    content_actions = {
                        "/api/content/submit-single": studio.submit_content_single,
                        "/api/content/update-script": studio.update_content_script,
                        "/api/content/attach-audio": studio.attach_content_audio,
                        "/api/content/submit-batch": studio.submit_content_batch,
                    }
                    if path in content_actions:
                        with studio.lock:
                            result = content_actions[path](data)
                        self._send_json(200, result)
                    elif path == "/api/content/run-daily-scan":
                        self._send_json(200, studio.run_daily_scan(data))
                    elif path == "/api/content/check-tiktok-draft":
                        self._send_json(200, studio.check_tiktok_draft(data))
                    elif path == "/api/editor/presentation/text-layout":
                        self._send_json(200, preview_text_layout(data))
                    elif path == "/api/editor/add-taxonomy":
                        self._send_json(200, studio.add_taxonomy(data))
                    elif path == "/api/editor/remove-taxonomy":
                        self._send_json(200, studio.remove_taxonomy(data))
                    elif path == "/api/editor/sku-status/preview":
                        self._send_json(
                            200, studio.preview_sku_status(data, scope=sku_scope)
                        )
                    elif path == "/api/editor/sku-status/apply":
                        self._send_json(200, studio.apply_sku_status(data, scope=sku_scope))
                    elif path == "/api/editor/add-taxonomy-group":
                        self._send_json(200, studio.add_taxonomy_group(data))
                    elif path == "/api/editor/remove-taxonomy-group":
                        self._send_json(200, studio.remove_taxonomy_group(data))
                    elif path == "/api/editor/rename-taxonomy-group":
                        self._send_json(200, studio.rename_taxonomy_group(data))
                    elif path == "/api/editor/clear-taxonomy":
                        self._send_json(200, studio.clear_taxonomy(data))
                    elif path == "/api/editor/restore-tab-taxonomy":
                        self._send_json(200, studio.restore_tab_taxonomy(data))
                    elif path == "/api/editor/submit-broll":
                        self._send_json(200, studio.submit_broll(data))
                    elif path == "/api/editor/submit-broll-tabs":
                        self._send_json(200, studio.submit_broll_tabs(data))
                    elif path == "/api/editor/update-broll-note":
                        self._send_json(200, studio.update_broll_note(data))
                    elif path == "/api/editor/resume-broll":
                        self._send_json(200, studio.resume_broll(data))
                    elif path == "/api/editor/check-capcut":
                        self._send_json(200, studio.check_or_install_capcut(data))
                    elif path == "/api/editor/open-drafts-dir":
                        self._send_json(200, studio.open_drafts_dir())
                    elif path == "/api/editor/build/preflight":
                        command = BuildCommand.model_validate(data)
                        normalized = command.model_dump(mode="json")
                        normalized["project_root"] = str(ProjectT(command.project_root or studio.default_project_root).root)
                        report = build_preflight(studio, normalized)
                        normalized.pop("fallback_confirmed", None)
                        key = studio.workflow_confirmations.issue(editor_scope, "build", {"command": fingerprint(normalized), "revision": report["revision"]})
                        self._send_json(200, report | {"confirmation_key": key})
                    elif path in {"/api/editor/build/start", "/api/editor/auto-build"}:
                        self._send_json(202, studio.build_tasks.submit(BuildStart.model_validate(data), editor_scope))
                    elif path == "/api/editor/review/visual-context":
                        self._send_json(200, studio.workflow_reviews.visual_context(data))
                    elif path == "/api/editor/review/visual":
                        self._send_json(200, studio.workflow_reviews.apply_visual(data))
                    elif path == "/api/editor/handoff/package":
                        command = HandoffCommand.model_validate(data)
                        archive = studio.handoffs.package(data)
                        url = "/api/editor/handoff/download?project_root=" + quote(command.project_root or studio.default_project_root, safe="") + "&job_id=" + quote(command.job_id, safe="")
                        self._send_json(200, {"ok": True, "download_url": url, "size_bytes": archive.stat().st_size})
                    elif path in {"/api/editor/handoff/preview", "/api/editor/handoff/server-preview"}:
                        self._send_json(200, studio.handoffs.preview(data, editor_scope, server_copy=path.endswith("server-preview")))
                    elif path == "/api/editor/handoff/apply":
                        self._send_json(200, studio.handoffs.apply(data, editor_scope))
                    elif path == "/api/editor/cleanup/preview":
                        self._send_json(200, studio.handoffs.cleanup_preview(str(data.get("project_root") or ""), editor_scope))
                    elif path == "/api/editor/cleanup/apply":
                        self._send_json(200, studio.handoffs.cleanup_apply(str(data.get("project_root") or ""), str(data.get("confirmation_key") or ""), editor_scope))
                    elif path == "/api/editor/sync-pc-to-nas":
                        self._send_json(200, studio.sync_pc_draft_to_nas(data, scope=editor_scope))
                    elif path == "/api/editor/quick-create-sku":
                        self._send_json(200, studio.quick_create_sku(data))
                    elif path == "/api/editor/cleanup-old-builds":
                        self._send_json(200, studio.cleanup_old_builds(data, scope=editor_scope))
                    elif path == "/api/settings/save":
                        self._send_json(200, studio.save_settings(data))
                    elif path == "/api/settings/reset":
                        self._send_json(200, studio.reset_settings_draft())
                    elif path == "/api/settings/preset/save":
                        self._send_json(200, studio.save_settings_preset(data))
                    elif path == "/api/settings/preset/load":
                        self._send_json(200, studio.load_settings_preset(data))
                    elif path == "/api/settings/queue":
                        self._send_json(200, studio.configure_settings_queue(data))
                    elif path == "/api/settings/transitions/audit":
                        self._send_json(200, studio.audit_settings_transitions(data))
                    elif path == "/api/settings/credentials/save":
                        self._send_json(200, studio.save_settings_credential(data))
                    elif path == "/api/settings/credentials/delete":
                        self._send_json(200, studio.delete_settings_credential(data))
                    elif path == "/api/settings/credentials/test":
                        self._send_json(200, studio.test_settings_credential(data))
                    elif path == "/api/settings/preferences":
                        self._send_json(200, studio.save_settings_preferences(data))
                    elif path == "/api/settings/logo/verify":
                        self._send_json(200, studio.verify_settings_logo(data))
                    elif path == "/api/settings/import/create":
                        self._send_json(200, studio.create_settings_import(data))
                    elif path == "/api/settings/import/get":
                        self._send_json(200, studio.get_settings_import(data))
                    elif path == "/api/settings/import/remove-image":
                        self._send_json(200, studio.remove_settings_import_image(data))
                    elif path == "/api/settings/import/apply":
                        self._send_json(200, studio.apply_settings_import(data))
                    else:
                        self._send_json(404, {"error": f"Không hỗ trợ API {path}"})
                except VibiError as exc:
                    self._send_json(exc.status, {"error": str(exc), "code": exc.code})
                except ContentVersionConflict as exc:
                    self._send_json(
                        409, {"error": str(exc), "code": "CONTENT_CONFLICT"}
                    )
                except ValidationError as exc:
                    issue = exc.errors(include_url=False, include_input=False)[0]
                    self._send_json(400, {
                        "error": issue["msg"].removeprefix("Value error, "),
                        "code": "LOGO_UNVERIFIED" if issue["type"] == "logo_unverified" else "VALIDATION_ERROR",
                        "field": ".".join(str(part) for part in issue["loc"]),
                    })
                except Exception as exc:  # noqa: BLE001
                    self._send_json(400, {"error": str(exc)})

        host = bind_host or ("127.0.0.1" if mode == "editor-local" else "0.0.0.0")
        if mode == "editor-local" and host not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Editor Local chỉ phục vụ trên chính PC này.")
        self.server = ThreadingHTTPServer((host, self.port), Handler)
        self.server.daemon_threads = True
        self.actual_port = self.server.server_port
        self.local_url = f"http://127.0.0.1:{self.actual_port}"
        self.lan_url = self.local_url if mode == "editor-local" else f"http://{_lan_ip()}:{self.actual_port}"
        from .studio_runtime import register_editor_instance
        try:
            register_editor_instance(self)
        except Exception:
            self.server.server_close()
            raise

    def project(self, project_root: str | None = None) -> ProjectT:
        root_str = (project_root or self.default_project_root).strip()
        proj = ProjectT(root_str)
        proj.initialize()
        return proj

    def _curated_transitions(self, cfg) -> list[dict]:
        meta = transition_metadata()
        counts = Counter(item.value.name for item in meta.values())
        active_ids = set(
            cfg.automation.transitions.resource_ids
            if cfg and cfg.automation
            else ["6724845717472416269"]
        )
        all_items = [
            it
            for it in material_catalog("transitions")
            if it.resource_id in meta
        ]
        chosen = []
        seen = set()
        for it in all_items:
            if it.resource_id in active_ids and it.resource_id not in seen:
                chosen.append(it)
                seen.add(it.resource_id)
        for it in all_items:
            if len(chosen) >= 14:
                break
            if it.resource_id not in seen:
                chosen.append(it)
                seen.add(it.resource_id)
        result = []
        for it in chosen:
            rid = it.resource_id
            m_item = meta[rid]
            plan_name = (
                f"{m_item.value.name} [{rid}]"
                if counts[m_item.value.name] > 1
                else m_item.value.name
            )
            result.append(
                {
                    "resource_id": rid,
                    "title": it.title or m_item.value.name,
                    "plan_name": plan_name,
                    "draft_mapping_available": True,
                    "selected": rid in active_ids or len(active_ids) <= 1,
                }
            )
        return result or transition_options(cfg)

    def _load_build_history(self, proj: ProjectT) -> list[dict]:
        from .build_history import load_history
        from .source_catalog import SourceCatalog

        with SourceCatalog(proj, self.store_root).read():
            return load_history(self, proj)

    def _append_build_history(self, proj: ProjectT, entry: dict) -> None:
        from .build_history import save_history, save_local_history
        try:
            save_history(self, proj, entry)
        except OSError:
            if self.mode != "editor-local":
                raise
            save_local_history(self, proj, entry)

    def get_build_logs(self, project_root: str) -> dict:
        self.handoffs.recover_pending(project_root)
        proj = self.project(project_root)
        log_txt = self.store_root / "auto_build.log"
        tail_text = ""
        if log_txt.is_file():
            tail_text = "\n".join(
                log_txt.read_text(encoding="utf-8", errors="replace").splitlines()[-80:]
            )
        return {
            "ok": True,
            "history": self._load_build_history(proj),
            "log_tail": tail_text,
        }

    def get_state(
        self,
        project_root: str,
        production_date: str,
        *,
        auto_date: bool = False,
    ) -> dict:
        self.handoffs.recover_pending(project_root)
        proj = self.project(project_root)
        all_packets = proj.contents()
        available_dates = sorted(
            {p["production_date"] for p in all_packets if p.get("production_date")},
            reverse=True,
        )
        day_packets = [
            p
            for p in all_packets
            if p.get("production_date") == production_date
        ]
        if auto_date and not day_packets and available_dates:
            production_date = available_dates[0]
            day_packets = [
                p
                for p in all_packets
                if p.get("production_date") == production_date
            ]
        scan_data = proj.load_daily_scan(production_date)
        raw_index = proj.broll_metadata_index()
        meta_idx = self.presentation_preview.broll_index(raw_index, proj.broll)
        broll_batches_today = proj.list_broll_batches(production_date)
        cfg = self.settings.load()
        prefs = self._load_form_preferences()
        ckpt = load_broll_upload_checkpoint(self.checkpoint_path)
        from .product_scope import apply_scope_to_scan, library_index, scope_state
        from .source_catalog import SourceCatalog

        with SourceCatalog(proj, self.store_root).transaction():
            self.sources.ensure(proj, raw_index)
            product_scope = scope_state(proj, day_packets, meta_idx)
            scan_data = apply_scope_to_scan(proj, scan_data, day_packets, product_scope)
            meta_idx = library_index(proj, meta_idx, product_scope)
            source_workspace = self.sources.state(proj, product_scope["inventory"])
        build_history = self._load_build_history(proj)
        return {
            "ok": True,
            "role": self.role,
            "local_url": self.local_url,
            "lan_url": self.lan_url,
            "project_root": str(proj.root),
            "production_date": production_date,
            "available_dates": available_dates,
            "contents": day_packets,
            "all_contents_count": len(all_packets),
            "skus": proj.skus(),
            "taxonomy": proj.taxonomy(),
            "daily_scan": scan_data,
            "tiktok_policy_reference": list(TIKTOK_POLICY_CATEGORIES),
            "metadata_index": meta_idx,
            "product_scope": product_scope,
            "source_workspace": source_workspace,
            "broll_batches_today": broll_batches_today,
            "capcut_env": check_capcut_environment(proj.root),
            "transitions": self._curated_transitions(cfg),
            "settings_summary": self._settings_summary(cfg),
            "build_preferences": {
                "strict_sku_match": bool(prefs.get("strict_sku_match", False)),
                "smart_audio_trim": bool(prefs.get("smart_audio_trim", False)),
            },
            "checkpoint": ckpt,
            "build_history": build_history,
            "jobs": [j.model_dump() for j in self.jobs.list()[:25]],
        }

    def _ensure_daily_scan_if_requested(
        self, proj: ProjectT, day_str: str, auto_scan: bool
    ) -> None:
        if not auto_scan:
            return
        try:
            if proj.load_daily_scan(day_str) is None:
                ctx = proj.daily_scan_context(day_str)
                if ctx.get("scripts"):
                    heur = proj._heuristic_daily_scan(ctx)
                    proj.submit_daily_scan(day_str, heur)
        except Exception:  # noqa: BLE001
            pass

    def submit_content_single(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = (
            data.get("production_date")
            or datetime.now(LOCAL_ZONE).date().isoformat()
        )
        audio_path = str(data.get("audio_path") or "").strip()
        script_text = str(data.get("script") or "")
        title = str(data.get("title") or "").strip()
        content_id = str(data.get("content_id") or "").strip()
        submitted_by = (
            str(data.get("submitted_by") or "Content Team").strip() or "Content Team"
        )
        auto_scan = bool(data.get("auto_scan", False))

        if content_id:
            if audio_path:
                res = proj.attach_content_audio(
                    content_id,
                    audio_path,
                    script=script_text if script_text else None,
                    title=title,
                    submitted_by=submitted_by,
                    expected_updated_at=str(data.get("expected_updated_at") or ""),
                )
            else:
                if not script_text.strip():
                    raise ValueError(
                        "Hãy nhập nội dung Kịch bản mới để cập nhật lên NAS"
                    )
                res = proj.update_content_script(
                    content_id,
                    script_text,
                    title=title,
                    submitted_by=submitted_by,
                    expected_updated_at=str(data.get("expected_updated_at") or ""),
                )
        else:
            if not script_text.strip():
                raise ValueError("Hãy nhập nội dung Kịch bản trước khi đẩy vào NAS")
            res = proj.submit_content(
                audio_path or None,
                ContentSubmission(
                    production_date=day_str,
                    script=script_text,
                    submitted_by=submitted_by,
                    title=title,
                ),
                request_id=str(data.get("request_id") or ""),
            )
        self._ensure_daily_scan_if_requested(proj, day_str, auto_scan)
        audit = audit_script_tiktok_compliance(
            res.get("script", script_text),
            duration_us=int(res.get("duration_us", 0) or 0),
        )
        return {
            "ok": True,
            "result": res,
            "audit": audit,
            "state": self.get_state(str(proj.root), day_str),
        }

    def update_content_script(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = (
            data.get("production_date")
            or datetime.now(LOCAL_ZONE).date().isoformat()
        )
        content_id = str(data.get("content_id") or "").strip()
        script_text = str(data.get("script") or "")
        title = str(data.get("title") or "").strip()
        submitted_by = str(data.get("submitted_by") or "").strip()
        if not content_id:
            raise ValueError("Thiếu mã hồ sơ kịch bản (content_id) để cập nhật")
        if not script_text.strip():
            raise ValueError("Hãy nhập nội dung kịch bản mới trước khi lưu lên NAS")
        res = proj.update_content_script(
            content_id,
            script_text,
            title=title,
            submitted_by=submitted_by,
            expected_updated_at=str(data.get("expected_updated_at") or ""),
        )
        effective_day = res.get("production_date") or day_str
        self._ensure_daily_scan_if_requested(
            proj, effective_day, bool(data.get("auto_scan", False))
        )
        audit = audit_script_tiktok_compliance(
            res.get("script", script_text),
            duration_us=int(res.get("duration_us", 0) or 0),
        )
        return {
            "ok": True,
            "result": res,
            "audit": audit,
            "state": self.get_state(str(proj.root), effective_day),
        }

    def attach_content_audio(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = (
            data.get("production_date")
            or datetime.now(LOCAL_ZONE).date().isoformat()
        )
        content_id = str(data.get("content_id") or "").strip()
        audio_path = str(data.get("audio_path") or "").strip()
        script_text = data.get("script")
        title = str(data.get("title") or "").strip()
        submitted_by = str(data.get("submitted_by") or "").strip()
        if not content_id:
            raise ValueError("Thiếu mã hồ sơ kịch bản (content_id) để gắn Audio")
        if not audio_path:
            raise ValueError("Hãy chọn file Audio (.wav/.mp3/.m4a) để gắn vào kịch bản")
        res = proj.attach_content_audio(
            content_id,
            audio_path,
            script=str(script_text)
            if script_text is not None and str(script_text).strip()
            else None,
            title=title,
            submitted_by=submitted_by,
            expected_updated_at=str(data.get("expected_updated_at") or ""),
        )
        effective_day = res.get("production_date") or day_str
        self._ensure_daily_scan_if_requested(
            proj, effective_day, bool(data.get("auto_scan", False))
        )
        return {
            "ok": True,
            "result": res,
            "state": self.get_state(str(proj.root), effective_day),
        }

    def submit_content_batch(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = data.get("production_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        submitted_by = data.get("submitted_by", "Content Team").strip() or "Content Team"
        raw_items = data.get("items") or []
        if not raw_items:
            raise ValueError("Danh sách lô kịch bản trống")
        batch_items = [
            ContentBatchItem(
                audio_path=str(item.get("audio_path") or ""),
                script=str(item.get("script") or ""),
                submitted_by=item.get("submitted_by") or submitted_by,
                title=str(item.get("title") or ""),
                content_id=str(item.get("content_id") or ""),
            )
            for item in raw_items
        ]
        res = proj.submit_content_batch(
            batch_items,
            production_date=day_str,
            submitted_by=submitted_by,
        )
        self._ensure_daily_scan_if_requested(
            proj, day_str, bool(data.get("auto_scan", False))
        )
        return {
            "ok": True,
            "result": res,
            "state": self.get_state(str(proj.root), day_str),
        }

    def run_daily_scan(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = data.get("production_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        scan_res = proj.run_codex_daily_scan(day_str)
        return {
            "ok": True,
            "result": scan_res,
            "state": self.get_state(str(proj.root), day_str),
        }

    def check_tiktok_draft(self, data: dict) -> dict:
        script_text = str(
            data.get("script") or data.get("script_text") or ""
        ).strip()
        title = str(data.get("title") or "Bản nháp kịch bản đang soạn").strip()
        if not script_text.strip():
            raise ValueError("Hãy nhập nội dung kịch bản để kiểm tra vi phạm TikTok")
        audit = audit_script_tiktok_compliance(script_text)
        return {
            "ok": True,
            "title": title,
            "script": script_text,
            "audit": audit,
            "policy_reference": list(TIKTOK_POLICY_CATEGORIES),
        }

    def add_taxonomy(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = data.get("production_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        category = data.get("category", "").strip()
        value = data.get("value", "").strip()
        code = data.get("code", "").strip()
        tax = proj.add_taxonomy_option(category, value, code=code)
        return {
            "ok": True,
            "taxonomy": tax,
            "state": self.get_state(str(proj.root), day_str),
        }

    def remove_taxonomy(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = data.get("production_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        category = data.get("category", "").strip()
        value = data.get("value", "").strip()
        tax = proj.remove_taxonomy_option(category, value)
        return {
            "ok": True,
            "taxonomy": tax,
            "state": self.get_state(str(proj.root), day_str),
        }

    def preview_sku_status(self, data: dict, *, scope: str) -> dict:
        request = SkuStatusRequest.model_validate(data)
        proj = self.project(request.project_root)
        preview = proj.sku_status_preview(request.sku_id, request.action)
        with self.lock:
            now = time.monotonic()
            self.sku_confirmations = {
                key: value
                for key, value in self.sku_confirmations.items()
                if value["expires_at"] > now
            }
            if len(self.sku_confirmations) >= 256:
                self.sku_confirmations.pop(next(iter(self.sku_confirmations)))
            key = uuid4().hex
            self.sku_confirmations[key] = {
                "root": str(proj.root),
                "scope": scope,
                "day": request.production_date.isoformat(),
                "preview": preview,
                "expires_at": now + 300,
            }
        return {
            "ok": True,
            "preview": preview,
            "confirmation_key": key,
            "expires_in": 300,
        }

    def apply_sku_status(self, data: dict, *, scope: str) -> dict:
        request = SkuStatusRequest.model_validate(data)
        with self.lock:
            pending = self.sku_confirmations.get(request.confirmation_key)
            if not pending or pending["expires_at"] <= time.monotonic():
                raise ValueError(
                    "Xác nhận đã hết hạn hoặc đã dùng; mở lại thao tác SKU."
                )
            proj = ProjectT(request.project_root or self.default_project_root)
            preview = pending["preview"]
            if (
                pending["root"] != str(proj.root)
                or pending["scope"] != scope
                or pending["day"] != request.production_date.isoformat()
                or preview["sku_id"] != request.sku_id
                or preview["action"] != request.action
                or request.confirmation_code != request.sku_id
            ):
                raise ValueError(
                    "Xác nhận cần đúng mã SKU và đúng thao tác đã xem trước."
                )
            tax = proj.set_sku_archived(
                request.sku_id,
                archived=request.action == "archive",
                expected_revision=preview["revision"],
            )
            del self.sku_confirmations[request.confirmation_key]
        return {
            "ok": True,
            "taxonomy": tax,
            "files_preserved": True,
            "state": self.get_state(
                str(proj.root), request.production_date.isoformat()
            ),
        }

    def add_taxonomy_group(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = data.get("production_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        group_name = data.get("group_name", "").strip()
        initial_values = data.get("initial_values") or []
        tax = proj.add_custom_taxonomy_group(group_name, initial_values=initial_values)
        return {
            "ok": True,
            "taxonomy": tax,
            "state": self.get_state(str(proj.root), day_str),
        }

    def remove_taxonomy_group(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = data.get("production_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        group_name = data.get("group_name", "").strip()
        tax = proj.remove_custom_taxonomy_group(group_name)
        return {
            "ok": True,
            "taxonomy": tax,
            "state": self.get_state(str(proj.root), day_str),
        }

    def rename_taxonomy_group(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = data.get("production_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        category = data.get("category", "").strip()
        new_label = data.get("new_label", "").strip()
        tax = proj.rename_taxonomy_group(category, new_label)
        return {
            "ok": True,
            "taxonomy": tax,
            "state": self.get_state(str(proj.root), day_str),
        }

    def clear_taxonomy(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = data.get("production_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        category = data.get("category", "all").strip() or "all"
        tax = proj.clear_taxonomy_category(category)
        return {
            "ok": True,
            "taxonomy": tax,
            "state": self.get_state(str(proj.root), day_str),
        }

    def restore_tab_taxonomy(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = data.get("production_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        tax = proj.restore_taxonomy_snapshot(
            sku_id=data.get("sku_id", ""),
            product_name=data.get("product_name", ""),
            attributes=data.get("attributes") or {},
            attribute_labels=data.get("attribute_labels") or {},
        )
        return {
            "ok": True,
            "taxonomy": tax,
            "state": self.get_state(str(proj.root), day_str),
        }

    def submit_broll(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = data.get("shoot_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        files = data.get("files") or []
        if not files:
            raise ValueError("Hãy chọn ít nhất 1 file video B-roll để đẩy lên NAS")
        raw_per_file = data.get("per_file_metadata") or {}
        per_file = {
            k: BrollFileOverride.model_validate(v)
            for k, v in raw_per_file.items()
        }
        submission = BrollSubmission(
            shoot_date=day_str,
            sku_id=data.get("sku_id", ""),
            shoot_time=data.get("shoot_time") or datetime.now(LOCAL_ZONE).strftime("%H:%M"),
            attributes=data.get("attributes") or {},
            attribute_labels=data.get("attribute_labels") or {},
            description=data.get("description", ""),
            tab_note=data.get("tab_note", ""),
            upload_mode=data.get("upload_mode", "cluster"),
            per_file_metadata=per_file,
            owner_reference=data.get("owner_reference", "Editor Team"),
            metadata_confirmed=True,
        )
        try:
            res = proj.submit_broll(
                files,
                submission,
                copy=True,
                checkpoint_path=self.checkpoint_path,
            )
            interrupted = False
            err_msg = ""
        except BrollUploadInterruptedError as err:
            res = {}
            interrupted = True
            err_msg = str(err)
        return {
            "ok": not interrupted,
            "interrupted": interrupted,
            "error": err_msg,
            "result": res,
            "state": self.get_state(str(proj.root), day_str),
        }

    def submit_broll_tabs(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        default_day = data.get("shoot_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        raw_tabs = data.get("tabs") or []
        if not raw_tabs:
            raise ValueError("Danh sách Tab biến thể B-roll cần upload đang trống")
        tab_results: list[dict] = []
        total_uploaded = 0
        interrupted = False
        err_msg = ""
        for idx, tab in enumerate(raw_tabs):
            tab_day = tab.get("shoot_date") or default_day
            files = tab.get("files") or []
            if not files:
                continue
            raw_per_file = tab.get("per_file_metadata") or {}
            per_file = {
                k: BrollFileOverride.model_validate(v)
                for k, v in raw_per_file.items()
            }
            submission = BrollSubmission(
                shoot_date=tab_day,
                sku_id=tab.get("sku_id", ""),
                shoot_time=tab.get("shoot_time") or datetime.now(LOCAL_ZONE).strftime("%H:%M"),
                attributes=tab.get("attributes") or {},
                attribute_labels=tab.get("attribute_labels") or {},
                description=tab.get("description", ""),
                tab_note=tab.get("tab_note", ""),
                upload_mode=tab.get("upload_mode", "cluster"),
                per_file_metadata=per_file,
                owner_reference=tab.get("owner_reference", "Editor Team"),
                metadata_confirmed=True,
            )
            try:
                res = proj.submit_broll(
                    files,
                    submission,
                    copy=True,
                    checkpoint_path=self.checkpoint_path,
                )
                total_uploaded += int(res.get("count", 0) or 0)
                tab_results.append(
                    {
                        "tab_id": tab.get("tab_id", f"tab_{idx + 1}"),
                        "ok": True,
                        "result": res,
                    }
                )
            except BrollUploadInterruptedError as err:
                interrupted = True
                err_msg = str(err)
                tab_results.append(
                    {
                        "tab_id": tab.get("tab_id", f"tab_{idx + 1}"),
                        "ok": False,
                        "interrupted": True,
                        "error": err_msg,
                    }
                )
                break
        return {
            "ok": not interrupted,
            "interrupted": interrupted,
            "error": err_msg,
            "total_uploaded": total_uploaded,
            "tab_results": tab_results,
            "state": self.get_state(str(proj.root), default_day),
        }

    def update_broll_note(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = data.get("shoot_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        batch_ids = data.get("source_batch_ids") or []
        if isinstance(batch_ids, str):
            batch_ids = [batch_ids]
        res = proj.update_broll_batch_note(
            batch_ids,
            tab_note=data.get("tab_note", ""),
            description=data.get("description"),
        )
        return {
            "ok": True,
            "result": res,
            "state": self.get_state(str(proj.root), day_str),
        }

    def resume_broll(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = data.get("production_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        res = proj.resume_broll_upload(self.checkpoint_path)
        return {
            "ok": True,
            "result": res,
            "state": self.get_state(str(proj.root), day_str),
        }

    def check_or_install_capcut(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        res = ensure_or_install_capcut(proj.root, auto_launch_installer=True)
        return {"ok": True, "result": res}

    def open_drafts_dir(self) -> dict:
        drafts_dir = default_capcut_drafts_dir(create=True)
        if hasattr(os, "startfile"):
            os.startfile(str(drafts_dir))
        return {"ok": True, "drafts_dir": str(drafts_dir)}

    @project_operation
    @catalog_session
    def auto_build_capcut(self, data: dict, *, progress=None) -> dict:
        t0 = time.perf_counter()
        now_iso = datetime.now(LOCAL_ZONE).isoformat(timespec="seconds")
        proj = self.project(data.get("project_root"))
        day_str = data.get("production_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        step_logs: list[str] = []
        batch_id = "-"

        def _log(msg: str) -> None:
            elapsed = time.perf_counter() - t0
            step_logs.append(f"[+{elapsed:5.2f}s] {msg}")
            if progress:
                progress({"message": step_logs[-1]})

        try:
            all_packets = proj.contents()
            day_packets = [
                p for p in all_packets if p.get("production_date") == day_str
            ]
            packets_by_id = {p["content_id"]: p for p in day_packets}
            selected_ids = data.get("content_ids") or [
                p["content_id"]
                for p in day_packets
                if p.get("has_audio", True)
            ]
            selected_ids = [cid for cid in selected_ids if cid in packets_by_id]
            pending_audio_ids = [
                cid
                for cid in selected_ids
                if not packets_by_id[cid].get("has_audio", True)
            ]
            if pending_audio_ids:
                for pcid in pending_audio_ids:
                    plbl = (
                        packets_by_id[pcid].get("title")
                        or packets_by_id[pcid].get("audio_name")
                        or pcid[:11]
                    )
                    _log(
                        f"⚠️ Tạm bỏ qua kịch bản '{plbl}' ({pcid[:11]}) vì mới gửi kịch bản trước, đang chờ Content gắn file Audio."
                    )
                selected_ids = [
                    cid
                    for cid in selected_ids
                    if packets_by_id[cid].get("has_audio", True)
                ]
            if not selected_ids:
                if day_packets and any(
                    not p.get("has_audio", True) for p in day_packets
                ):
                    raise ValueError(
                        f"Các kịch bản trong ngày {day_str} mới chỉ gửi kịch bản chữ (🟠 Chờ gắn Audio), chưa được bổ sung file Audio trên NAS. Hãy gắn file Audio ở Bước 1 trước khi dựng Auto CapCut!"
                    )
                raise ValueError(
                    f"Chưa có hồ sơ kịch bản nào trong ngày {day_str} trên NAS để dựng dự án CapCut."
                )

            prefs = self._load_form_preferences()
            strict_sku_match = bool(
                data.get("strict_sku_match", prefs.get("strict_sku_match", False))
            )
            smart_audio_trim = bool(
                data.get("smart_audio_trim", prefs.get("smart_audio_trim", False))
            )
            pref_updates: dict = {}
            if "strict_sku_match" in data:
                pref_updates["strict_sku_match"] = strict_sku_match
            if "smart_audio_trim" in data:
                pref_updates["smart_audio_trim"] = smart_audio_trim
            if pref_updates:
                prefs = self._save_form_preferences(pref_updates)

            _log(
                f"Khởi tạo lô dựng ngày {day_str} cho {len(selected_ids)} kịch bản từ NAS ({proj.root})."
            )
            cfg = self.settings.load().model_copy(deep=True)
            cfg_base_fingerprint = cfg.fingerprint()
            if cfg.automation is None:
                cfg.automation = AutomationSettings()

            override_pacing = bool(data.get("override_pacing", False))
            override_transitions = bool(data.get("override_transitions", False))

            if override_pacing and any(
                k in data for k in ("min_shot_sec", "target_shot_sec", "max_shot_sec")
            ):
                min_s = float(data.get("min_shot_sec", cfg.automation.pacing.minimum_seconds))
                tgt_s = float(data.get("target_shot_sec", cfg.automation.pacing.target_seconds))
                max_s = float(data.get("max_shot_sec", cfg.automation.pacing.maximum_seconds))
                cfg.automation.pacing = PacingSettings(
                    minimum_seconds=min_s,
                    target_seconds=tgt_s,
                    maximum_seconds=max_s,
                )
            elif "override_pacing" not in data and any(
                k in data for k in ("min_shot_sec", "target_shot_sec", "max_shot_sec")
            ):
                min_s = float(data.get("min_shot_sec", cfg.automation.pacing.minimum_seconds))
                tgt_s = float(data.get("target_shot_sec", cfg.automation.pacing.target_seconds))
                max_s = float(data.get("max_shot_sec", cfg.automation.pacing.maximum_seconds))
                cfg.automation.pacing = PacingSettings(
                    minimum_seconds=min_s,
                    target_seconds=tgt_s,
                    maximum_seconds=max_s,
                )
            else:
                min_s = cfg.automation.pacing.minimum_seconds
                tgt_s = cfg.automation.pacing.target_seconds
                max_s = cfg.automation.pacing.maximum_seconds

            selected_transitions = data.get("selected_transitions")
            use_ui_transitions = (
                override_transitions
                if "override_transitions" in data
                else bool(isinstance(selected_transitions, list) and selected_transitions)
            )
            if use_ui_transitions and isinstance(selected_transitions, list) and selected_transitions:
                meta = transition_metadata()
                counts = Counter(item.value.name for item in meta.values())
                by_plan_name = {}
                for rid, m_item in meta.items():
                    pname = (
                        f"{m_item.value.name} [{rid}]"
                        if counts[m_item.value.name] > 1
                        else m_item.value.name
                    )
                    by_plan_name[pname] = rid
                resolved_rids = []
                for token in selected_transitions:
                    tok = str(token).strip()
                    if tok.isdecimal() and tok in meta:
                        resolved_rids.append(tok)
                    elif tok in by_plan_name:
                        resolved_rids.append(by_plan_name[tok])
                dedup_rids = list(dict.fromkeys(resolved_rids))
                if dedup_rids:
                    cfg.automation.transitions.resource_ids = dedup_rids
                    _log(
                        f"Áp dụng cấu hình đã lưu (+tùy chọn nhanh 4B): {len(dedup_rids)} hiệu ứng chuyển cảnh & nhịp B-roll ({min_s:.1f}s – {max_s:.1f}s / câu, mục tiêu {tgt_s:.1f}s)."
                    )
            else:
                _log(
                    f"Áp dụng cấu hình đã lưu trên PC này: {len(cfg.automation.transitions.resource_ids)} chuyển cảnh & nhịp B-roll ({min_s:.1f}s – {max_s:.1f}s / câu)."
                )
            _log(
                f"Chế độ vận hành: Khớp SKU = {'🔒 Khóa sản phẩm đã xác nhận; thiếu dùng khung chờ'} · "
                f"Xử lý Audio = {'🎙️ Lọc khoảng lặng & căn chữ thông minh' if smart_audio_trim else '⚡ Nguyên bản tốc độ cao'} · "
                f"Lưới khung hình = 30fps chuẩn CapCut PC."
            )

            preflight_data = {k: v for k, v in data.items() if k in BuildCommand.model_fields}
            preflight_data.update(project_root=str(proj.root), production_date=day_str, content_ids=selected_ids, strict_sku_match=strict_sku_match)
            preflight = build_preflight(self, preflight_data)
            if data.get("_preflight_revision") and (preflight["revision"] != data["_preflight_revision"] or preflight["settings_fingerprint"] != cfg_base_fingerprint):
                raise ValueError("Nguồn hoặc cấu hình vừa thay đổi; kiểm tra lại. Chưa thay thế bản dựng cũ.")
            if preflight["fallback_count"] and not data.get("fallback_confirmed"):
                raise ValueError("Cần xem trước và xác nhận SKU dự phòng; không tự mượn nguồn khác sản phẩm.")
            requested_count = len(selected_ids)
            skipped_reports = [
                {"content_id": row["content_id"], "audio_name": row["title"], "error": row["detail"], "missing_product_name": row.get("missing_product_name", ""), "phase": "preflight"}
                for row in preflight["items"] if row["state"] == "blocked"
            ]
            selected_ids = [row["content_id"] for row in preflight["items"] if row["state"] != "blocked"]
            if not selected_ids:
                raise ValueError("Chưa có hồ sơ đủ nguồn. Bản dựng cũ được giữ nguyên.")

            req = JewelryRequest(
                voice_dir=str(proj.voice),
                broll_dir=str(proj.broll),
                output_dir=str(proj.delivery / day_str),
                script_mode="package",
                project_root=str(proj.root),
                production_date=day_str,
                content_ids=selected_ids,
                source_policy="prefer_same_day",
                configuration=cfg,
                music_mode="none",
                external_audio_approved=bool(smart_audio_trim),
            )
            batch_res = self.jobs.create(req, replace_completed=True)
            batch_id = batch_res["batch_id"]
            if progress:
                progress({"batch_id": batch_id, "jobs": [{"content_id": j["content_id"], "job_id": j["job_id"]} for j in batch_res["jobs"]]})
            _log(f"Đã tạo Batch #{batch_id[:8]} gồm {len(batch_res['jobs'])} video.")

            # Order jobs by descending voice duration to pair deterministically with Duration-Balanced Bin Packing
            ordered_jobs = sorted(
                batch_res["jobs"],
                key=lambda jd: (
                    -(packets_by_id.get(jd.get("content_id", ""), {}).get("duration_us") or 0),
                    jd["job_id"],
                ),
            )

            # PHASE 1: Plan ALL jobs in the batch first (required before building!)
            planned_ids: list[str] = []
            for idx, j_dict in enumerate(ordered_jobs, 1):
                jid = j_dict["job_id"]
                cid = j_dict.get("content_id", "")
                audio_lbl = packets_by_id.get(cid, {}).get("audio_name", cid[:12])
                _log(
                    f"[Pha 1 · {idx}/{len(ordered_jobs)}] Đang phân tích nhịp câu 30fps & chia giỏ thời lượng B-roll cho '{audio_lbl}'..."
                )
                if progress:
                    progress({"phase": "planning", "content_id": cid, "state": "planning", "job_id": jid})
                try:
                    planned_job = self.jobs.auto_plan_from_metadata(
                        jid,
                        use_latest_settings=False,
                        strict_sku_match=strict_sku_match,
                        smart_audio_trim=smart_audio_trim,
                    )
                    summary = planned_job.verification.get("auto_plan_summary", {})
                    subtitles = planned_job.verification.get("subtitle_correction", {})
                    if subtitles:
                        _log(f"  Phụ đề theo kịch bản: {subtitles.get('status', 'chưa xác nhận')} · {subtitles.get('change_count', 0)} nhóm chỉnh chữ; giữ audio và mốc từ gốc.")
                        for warning in subtitles.get("warnings", []):
                            _log("  ⚠️ " + warning)
                        timing = subtitles.get("timing", {})
                        if timing.get("policy") in {"phrase_aware_v2", "display_aware_v3"}:
                            _log(f"  Chia phụ đề theo câu/cụm nghĩa: {timing.get('caption_count', 0)} đoạn; giữ chữ kịch bản và mốc nhận dạng, không chia đều thời gian.")
                        if timing.get("policy") == "display_aware_v3":
                            _log("  Bố cục chữ: xuống dòng theo cụm nghĩa và giới hạn dòng trên; tên sản phẩm theo danh mục đã chốt.")
                        if timing.get("policy") == "two_line_four_words_v4":
                            _log(f"  Phụ đề: {timing.get('caption_count', 0)} cụm · tối đa 2 hàng, mỗi hàng tối đa 4 từ; ưu tiên ngắt tự nhiên, giữ mốc từ/audio gốc và đánh dấu cụm cần căn tay.")
                        if timing.get("manual_count"):
                            _log(f"  ⚠️ Phụ đề có {timing['manual_count']} cụm cần sửa tay; vẫn tiếp tục dựng và đánh dấu trên timeline, không đổi audio/mốc từ gốc.")
                    if planned_job.verification.get("audio_fallback"):
                        _log("  ⚠️ " + planned_job.verification["audio_fallback"])
                    alignment = summary.get("timing_alignment", {})
                    _log(f"  Căn điểm cắt: {alignment.get('mode', 'chưa xác nhận')} · {alignment.get('word_aligned_count', 0)}/{alignment.get('cut_count', 0)} mối nối theo ranh giới từ.")
                    for warning in alignment.get("warnings", []):
                        _log("  ⚠️ " + warning)
                    planned_ids.append(jid)
                    if progress:
                        progress({"content_id": cid, "state": "planned"})
                    trim_note = (
                        f" · Đã cắt lặng {summary.get('trimmed_silence_sec', 0)}s"
                        if summary.get("trimmed_silence_sec", 0) > 0
                        else ""
                    )
                    _log(
                        f"  ✓ Chốt kế hoạch '{audio_lbl}': {summary.get('shot_count', 0)} cảnh B-roll "
                        f"({summary.get('min_shot_sec', 0)}s–{summary.get('max_shot_sec', 0)}s, TB {summary.get('avg_shot_sec', 0)}s) "
                        f"từ {summary.get('unique_broll_files', 0)} file SKU {summary.get('sku_id')} (giỏ {summary.get('allocated_pool_sec', 0)}s) · "
                        f"Phủ âm thanh {summary.get('coverage_pct', 100)}% · Trùng hình {summary.get('overlapping_source_frames_sec', 0)}s{trim_note}."
                    )
                    if summary.get("sku_warning"):
                        _log(f"  ⚠️ Lưu ý SKU: {summary['sku_warning']}")
                except Exception as plan_exc:  # noqa: BLE001
                    err_txt = str(plan_exc)
                    missing_prod = ""
                    m_sku = re.match(r"^\[THIẾU_SKU:([^\]]+)\]\s*(.*)$", err_txt)
                    if m_sku:
                        missing_prod = m_sku.group(1).strip()
                        err_txt = m_sku.group(2).strip()
                    _log(f"  ✗ Tạm bỏ qua '{audio_lbl}': {err_txt}")
                    skipped_reports.append(
                        {
                            "job_id": jid,
                            "content_id": cid,
                            "audio_name": audio_lbl,
                            "missing_product_name": missing_prod,
                            "error": err_txt,
                        }
                    )
                    try:
                        self.jobs.fail_build_job(jid, f"Lập kế hoạch chưa hoàn tất: {err_txt[:220]}")
                    except (OSError, ValueError):
                        pass
                    if progress:
                        progress({"content_id": cid, "state": "failed", "message": err_txt})

            if not planned_ids:
                reasons = "; ".join(
                    f"{r['audio_name']}: {r['error']}" for r in skipped_reports
                )
                raise ValueError(
                    f"Không thể lập kế hoạch B-roll cho kịch bản nào ({reasons})"
                )

            # PHASE 2: Build CapCut PC drafts into com.lveditor.draft & NAS 03_BÀN_GIAO
            custom_tpl = str(prefs.get("native_template") or "").strip()
            tpl = (
                Path(custom_tpl).resolve()
                if custom_tpl and (Path(custom_tpl) / "Timelines" / "project.json").is_file()
                else ensure_native_template(self.store_root)
            )
            built_jobs = []
            project_reports = []
            for idx, jid in enumerate(planned_ids, 1):
                cur = self.jobs.get(jid)
                audio_lbl = packets_by_id.get(cur.content_id, {}).get(
                    "audio_name", cur.content_id[:12]
                )
                _log(
                    f"[Pha 2 · {idx}/{len(planned_ids)}] Đang đóng gói dự án CapCut PC cho '{audio_lbl}'..."
                )
                if progress:
                    progress({"phase": "building", "content_id": cur.content_id, "state": "building", "job_id": jid})
                try:
                    built = self.jobs.build(jid, tpl)
                except Exception as build_error:  # noqa: BLE001
                    err_text = str(build_error)
                    skipped_reports.append({"job_id": jid, "content_id": cur.content_id, "audio_name": audio_lbl, "error": err_text, "phase": "build"})
                    try:
                        self.jobs.fail_build_job(jid, err_text)
                    except (OSError, ValueError):
                        pass
                    _log(f"  ✗ Dựng chưa hoàn tất '{audio_lbl}': {err_text}; giữ các hồ sơ đã tạo.")
                    if progress:
                        progress({"content_id": cur.content_id, "state": "failed", "message": err_text})
                    continue
                b_dump = built.model_dump()
                built_jobs.append(b_dump)
                ver = built.verification or {}
                summary = ver.get("auto_plan_summary", {})
                local_path = ver.get("local_draft_path") or ""
                nas_path = ver.get("nas_draft_path") or built.project_path
                _log(
                    f"  ✓ Hoàn tất '{Path(built.project_path).name}' · NAS: {ver.get('nas_sync_status', 'chưa xác nhận')} · {'PC này' if self.mode == 'editor-local' else 'máy chủ'}: {ver.get('local_sync_status', 'chưa xác nhận')}."
                )
                caption_manual_count = ver.get("caption_timing", {}).get("manual_count", 0)
                if caption_manual_count:
                    _log(f"  ⚠️ Draft đã tạo thành công · {caption_manual_count} cụm phụ đề cần sửa tay tại marker SUNNY trên timeline.")
                project_reports.append(
                    {
                        "job_id": jid,
                        "content_id": cur.content_id,
                        "audio_name": audio_lbl,
                        "draft_name": Path(built.project_path).name,
                        "local_draft_path": local_path,
                        "nas_draft_path": nas_path,
                        "nas_revision": ver.get("nas_revision", ""),
                        "nas_sync_status": ver.get("nas_sync_status", "unknown"),
                        "local_sync_status": ver.get("local_sync_status", "unknown"),
                        "local_sync_error": ver.get("local_sync_error", ""),
                        "nas_sync_error": ver.get("nas_sync_error", ""),
                        "job_state": built.state,
                        "caption_manual_count": caption_manual_count,
                        "summary": summary,
                    }
                )
                if summary.get("placeholder_count"):
                    _log(f"  ⚠️ {summary['placeholder_count']} cảnh chờ nguồn đúng · marker SUNNY · CHỜ NGUỒN; bản cũ vẫn giữ trạng thái, chưa sẵn sàng bàn giao hoàn thiện.")
                try:
                    if not summary.get("placeholder_count") and ver.get("nas_sync_status") == "ready":
                        self.jobs.supersede_content_jobs(
                            [cur.content_id], reason=f"Đã có bản thay thế {jid}",
                            archive_unedited_drafts=False, replacement_job_id=jid, project_root=str(proj.root)
                        )
                except (OSError, ValueError) as supersede_error:
                    _log(f"Giữ trạng thái bản cũ do lỗi cập nhật: {supersede_error}")
                interim = {
                    "timestamp": now_iso, "updated_at": datetime.now(LOCAL_ZONE).isoformat(),
                    "status": "running", "production_date": day_str, "batch_id": batch_id,
                    "elapsed_sec": round(time.perf_counter() - t0, 2), "built_count": len(built_jobs),
                    "requested_count": requested_count, "projects": list(project_reports),
                    "skipped": list(skipped_reports), "step_logs": list(step_logs),
                }
                self._append_build_history(proj, interim)
                if progress:
                    progress({"content_id": cur.content_id, "state": "success", "report": interim})

            total_elapsed = round(time.perf_counter() - t0, 2)
            caption_manual_total = sum(item.get("caption_manual_count", 0) for item in project_reports)
            _log(
                f"HOÀN TẤT TOÀN LÔ: Dựng thành công {len(built_jobs)}/{len(batch_res['jobs'])} dự án CapCut trong {total_elapsed}s."
                + (f" Cần sửa tay {caption_manual_total} cụm phụ đề (đã đánh dấu)." if caption_manual_total else "")
            )
            build_entry = {
                "timestamp": now_iso,
                "status": "partial" if built_jobs and skipped_reports else "success" if built_jobs else "failed",
                "production_date": day_str,
                "batch_id": batch_id,
                "elapsed_sec": total_elapsed,
                "built_count": len(built_jobs),
                "requested_count": requested_count,
                "projects": project_reports,
                "skipped": skipped_reports,
                "step_logs": step_logs,
            }
            self._append_build_history(proj, build_entry)

            try:
                final_state = self.get_state(str(proj.root), day_str)
            except (OSError, ValueError):
                final_state = None
            return {
                "ok": bool(built_jobs),
                "batch_id": batch_id,
                "built_jobs": built_jobs,
                "build_report": build_entry,
                "local_drafts_dir": str(default_capcut_drafts_dir(create=True)),
                "nas_delivery_dir": str(proj.delivery / day_str),
                "state": final_state,
            }
        except Exception as exc:
            total_elapsed = round(time.perf_counter() - t0, 2)
            successful_ids = {p["job_id"] for p in locals().get("project_reports", [])}
            for jid in locals().get("planned_ids", []):
                if jid not in successful_ids:
                    try:
                        self.jobs.fail_build_job(jid, str(exc))
                    except (OSError, ValueError):
                        pass
            _log(f"❌ DỪNG DO LỖI: {exc}")
            fail_entry = {
                "timestamp": now_iso,
                "status": "partial" if locals().get("project_reports") else "failed",
                "production_date": day_str,
                "batch_id": batch_id,
                "elapsed_sec": total_elapsed,
                "built_count": len(locals().get("built_jobs", [])),
                "requested_count": locals().get("requested_count", len(data.get("content_ids") or [])),
                "error": str(exc),
                "projects": list(locals().get("project_reports", [])),
                "skipped": skipped_reports if "skipped_reports" in locals() else [],
                "step_logs": step_logs,
            }
            self._append_build_history(proj, fail_entry)
            if progress:
                progress({"report": fail_entry})
            raise

    def sync_pc_draft_to_nas(self, data: dict, *, scope: str = "") -> dict:
        if not scope:
            raise ValueError("Xem trước và xác nhận bản máy chủ tại Editor trước khi đồng bộ.")
        command = HandoffCommand.model_validate(data)
        binding = self.workflow_confirmations.read(command.confirmation_key, scope, "handoff")
        if not binding["server_copy"]:
            raise ValueError("Xác nhận này không thuộc bản CapCut trên máy chủ.")
        return self.handoffs.apply(data, scope)

    def quick_create_sku(self, data: dict) -> dict:
        proj = self.project(data.get("project_root"))
        day_str = data.get("production_date") or datetime.now(LOCAL_ZONE).date().isoformat()
        raw_name = str(data.get("product_name") or "").strip()
        product_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " - ", raw_name)
        product_name = " ".join(product_name.split()).strip("._ -")[:95]
        sku_code = str(data.get("sku_code") or "").strip()
        content_id = str(data.get("content_id") or "").strip()
        if not product_name:
            raise ValueError("Hãy nhập tên sản phẩm để tạo mã SKU trên NAS")
        existing = proj.skus()
        norm_target = " ".join(product_name.casefold().split())
        found = next(
            (
                s
                for s in existing
                if " ".join(s["name"].casefold().split()) == norm_target
            ),
            None,
        )
        if found:
            created = found
        else:
            tax_res = proj.add_taxonomy_option("products", product_name, code=sku_code)
            created = tax_res["added_sku"]
        # Update daily_scan item's sku_id so subsequent builds immediately link this content_id -> created['sku_id']
        try:
            scan = proj.load_daily_scan(day_str)
            if scan and isinstance(scan.get("items"), list):
                changed_scan = False
                for it in scan["items"]:
                    it_prod = " ".join(str(it.get("product_name") or "").casefold().split())
                    if (content_id and it.get("content_id") == content_id) or (
                        it_prod and it_prod == norm_target
                    ):
                        it["sku_id"] = created["sku_id"]
                        changed_scan = True
                if changed_scan:
                    scan_path = proj.within("02_DANH_MỤC", "PHAN_TICH_NGAY", f"{day_str}.json")
                    if scan_path.is_file():
                        raw_scan = json.loads(scan_path.read_text(encoding="utf-8"))
                        for raw_it in raw_scan.get("items", []):
                            r_prod = " ".join(
                                str(raw_it.get("product_name") or "").casefold().split()
                            )
                            if (
                                content_id and raw_it.get("content_id") == content_id
                            ) or (r_prod and r_prod == norm_target):
                                raw_it["sku_id"] = created["sku_id"]
                        scan_path.write_text(
                            json.dumps(raw_scan, ensure_ascii=False, indent=2),
                            encoding="utf-8",
                        )
        except Exception:  # noqa: BLE001
            pass
        return {
            "ok": True,
            "created_sku": created,
            "already_existed": bool(found),
            "message": (
                f"SKU {created['sku_id']} · {created['name']} đã sẵn sàng trên NAS ({created['folder']})! "
                "Giờ anh có thể đẩy B-roll đúng sản phẩm vào Bước 3."
            ),
            "state": self.get_state(str(proj.root), day_str),
        }

    def cleanup_old_builds(self, data: dict, *, scope: str = "") -> dict:
        if not scope:
            raise ValueError("Xem trước danh sách và xác nhận cất nháp. Lịch sử dựng vẫn được giữ lại.")
        return self.handoffs.cleanup_apply(str(data.get("project_root") or ""), str(data.get("confirmation_key") or ""), scope)

    # =========================================================================
    # FULL RUN_CAPCUT_JEWELRY SETTINGS CONTROLLERS (ALL 9 TABS · 100% REAL DB)
    # =========================================================================
    def _load_form_preferences(self) -> dict:
        pref_path = self.store_root / "jewelry_form_preferences.json"
        if pref_path.is_file():
            try:
                raw = json.loads(pref_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return raw
            except (OSError, ValueError):
                pass
        return {}

    def _save_form_preferences(self, updates: dict) -> dict:
        prefs = self._load_form_preferences()
        prefs.update(updates)
        write_json(self.store_root / "jewelry_form_preferences.json", prefs)
        return prefs

    def _settings_summary(self, cfg: StudioConfiguration) -> dict:
        auto = cfg.automation
        creative = auto.creative if auto else None
        pres = auto.presentation if auto else None
        return {
            "version": cfg.version,
            "fingerprint": cfg.fingerprint()[:12],
            "automation_enabled": auto is not None,
            "backend_mode": auto.backend_mode if auto else "prefer_request",
            "pacing": auto.pacing.model_dump()
            if auto
            else {"minimum_seconds": 2.8, "target_seconds": 3.8, "maximum_seconds": 5.0},
            "transitions_count": len(auto.transitions.resource_ids) if auto else 0,
            "transitions_mode": auto.transitions.mode if auto else "semantic",
            "transitions_duration_ms": auto.transitions.duration_ms if auto else 350,
            "voice_layers": list(auto.voice.layers) if auto else [],
            "targets_count": len(cfg.targets),
            "voice_gain_db": round(cfg.mix_reference.voice_gain_db, 2),
            "music_gain_db": round(cfg.mix_reference.music_gain_db, 2),
            "color_filter_enabled": bool(creative and creative.color_filter.enabled),
            "effects_count": len(creative.effects.resource_ids)
            if creative and creative.effects.enabled
            else 0,
            "framing_enabled": bool(creative and creative.framing.enabled),
            "motion_mode": creative.motion.mode if creative else "none",
            "animations_enabled": bool(
                creative and creative.animations and creative.animations.enabled
            ),
            "mask_enabled": bool(creative and creative.mask.enabled),
            "title_enabled": bool(pres and pres.title.enabled),
            "captions_enabled": bool(pres and pres.captions.enabled),
            "logo_enabled": bool(pres and pres.logo.enabled),
            "stickers_count": sum(1 for s in (pres.stickers or []) if s.enabled)
            if pres
            else 0,
        }

    def _credentials_metadata(self) -> list[dict]:
        store = CredentialStore()
        rows = []
        for code, label in PROVIDERS.items():
            if code == "OPENAI_API_KEY":
                continue
            has_win = False
            try:
                has_win = bool(store.read(code))
            except Exception:  # noqa: BLE001
                has_win = False
            has_any = False
            try:
                has_any = bool(environment_key(code))
            except Exception:  # noqa: BLE001
                has_any = False
            rows.append(
                {
                    "name": code,
                    "label": label,
                    "prefix_hint": {
                        "GROQ_API_KEY": "gsk_...",
                        "AUDIOLAB_KEY": "al_...",
                        "VIBI_API_KEY": "API key Vibi",
                    }[code],
                    "stored_in_windows": has_win,
                    "configured_anywhere": has_any,
                }
            )
        return rows

    def _fonts_catalog_payload(self) -> list[dict]:
        lib = mate_library()
        opts = font_options(lib)
        rows = []
        for rid, enum_item in opts.items():
            meta = enum_item.value
            disp = getattr(meta, "name", "") or enum_item.name
            rows.append({"resource_id": rid, "name": str(disp)})
        rows.sort(key=lambda r: r["name"].casefold())
        return rows

    def _animation_catalog_payload(self) -> dict:
        cat_titles = {
            it.resource_id: it.title
            for p in ("video", "unknown")
            for it in material_catalog(p)
        }

        def _pack(kind: str, media: str) -> list[dict]:
            raw = animation_options(kind, media=media)
            out = []
            for rid, native in raw.items():
                title = cat_titles.get(rid) or native.get("name") or rid
                out.append(
                    {
                        "resource_id": rid,
                        "name": str(native.get("name") or title),
                        "title": str(title),
                    }
                )
            out.sort(key=lambda r: r["title"].casefold())
            return out

        return {
            "video_in": _pack("in", "video"),
            "video_out": _pack("out", "video"),
            "text_in": _pack("in", "text"),
            "text_out": _pack("out", "text"),
            "text_loop": _pack("loop", "text"),
        }

    def _enrich_import_record(
        self, data: dict, draft: StudioConfiguration | None = None
    ) -> dict:
        imp_store = PresetImports(self.store_root)
        active_draft = draft or self.settings.load()
        images = []
        for img in data.get("images") or []:
            images.append(
                img
                | {
                    "preview_url": f"/api/settings/import/image?import_id={data['import_id']}&image_id={img['image_id']}"
                }
            )
        enriched_obs = []
        if data.get("recognition"):
            try:
                rec = PresetRecognition.model_validate(data["recognition"])
                for obs in rec.observations:
                    try:
                        if obs.value is None:
                            raise ValueError("Số trong ảnh còn mờ; cần đối chiếu lại")
                        imp_store.target_for(obs, rec, active_draft, obs.value)
                        ready = True
                        reason = "Có thể chọn · kiểm tra số với ảnh gốc"
                    except ValueError as err:
                        ready = False
                        reason = str(err)
                    dest_lbl = next(
                        (
                            t.label
                            for t in active_draft.targets
                            if t.key == obs.parameter_key
                        ),
                        obs.parameter_key,
                    )
                    enriched_obs.append(
                        obs.model_dump()
                        | {
                            "ready": ready,
                            "reason": reason,
                            "destination_label": dest_lbl,
                        }
                    )
            except ValueError:
                pass
        prompt_str = ""
        if images:
            try:
                prompt_str = preset_prompt(self.store_root, data["import_id"])
            except Exception:  # noqa: BLE001
                prompt_str = ""
        return data | {
            "images": images,
            "enriched_observations": enriched_obs,
            "codex_prompt": prompt_str,
        }

    def get_settings_full(self) -> dict:
        cfg = self.settings.load()
        q = JewelryQueue(self.jobs).snapshot()
        prefs = self._load_form_preferences()
        eff_specs = parameter_options()
        eff_fps = {rid: parameter_fingerprint(rid) for rid in eff_specs}
        imp_store = PresetImports(self.store_root)
        history = [
            self._enrich_import_record(it, cfg)
            for it in imp_store.list()
            if it.get("images")
        ]
        stickers_cat = [
            {"resource_id": rid, "name": name}
            for rid, name in sorted(
                sticker_options().items(), key=lambda kv: kv[1].casefold()
            )
        ]
        return {
            "ok": True,
            "configuration": cfg.model_dump(),
            "summary": self._settings_summary(cfg),
            "fingerprint": cfg.fingerprint(),
            "presets": self.settings.list_presets(),
            "queue": {
                "concurrency": q["concurrency"],
                "paused": q["paused"],
                "queued_count": sum(1 for x in q["items"] if x["state"] == "queued"),
                "running_count": sum(1 for x in q["items"] if x["state"] == "running"),
            },
            "preflight": preflight(),
            "credentials": self._credentials_metadata(),
            "preferences": {
                "native_template": str(prefs.get("native_template") or ""),
                "effect_cache_dir": str(
                    prefs.get("effect_cache_dir") or default_effect_cache() or ""
                ),
                "store_root": str(self.store_root),
            },
            "color_catalog": {
                "default_keys": sorted(KNOWN_PARAMETERS),
                "hsl_channels": HSL_CHANNELS,
                "available_parameters": [p.model_dump() for p in color_parameters()],
            },
            "fonts": self._fonts_catalog_payload(),
            "logo_preview_url": self.presentation_preview.register(
                Path(cfg.automation.presentation.logo.path), "image", digest=cfg.automation.presentation.logo.sha256
            ) if cfg.automation and cfg.automation.presentation and cfg.automation.presentation.logo.path else "",
            "animations": self._animation_catalog_payload(),
            "stickers_catalog": stickers_cat,
            "effect_parameter_specs": eff_specs,
            "effect_parameter_fingerprints": eff_fps,
            "imports": history,
        }

    def query_settings_catalog(
        self,
        *,
        panel: str,
        query: str = "",
        filter_mode: str = "all",
        selected_ids: list[str] | None = None,
        page: int = 1,
        page_size: int = 24,
    ) -> dict:
        selected_set = set(selected_ids or [])
        q_norm = query.strip().casefold()
        page_size = max(6, min(100, page_size))

        if panel == "stickers":
            raw_stickers = sticker_options()
            rows = [
                {
                    "resource_id": rid,
                    "title": name,
                    "panel": "stickers",
                    "commercial_status": "free",
                    "cover_url": "",
                    "preview_url": "",
                    "listed": True,
                    "draft_mapping_available": True,
                    "has_param_spec": False,
                }
                for rid, name in raw_stickers.items()
            ]
        else:
            if panel not in {"transitions", "voice-change", "filter", "effects2"}:
                raise ValueError(f"Catalog panel chưa hỗ trợ: {panel}")
            trans_meta = transition_metadata() if panel == "transitions" else {}
            eff_specs = parameter_options() if panel == "effects2" else {}
            base_items = with_selected_items(material_catalog(panel), selected_set)
            rows = []
            for it in base_items:
                mapped = (
                    (it.resource_id in trans_meta)
                    if panel == "transitions"
                    else it.listed
                )
                rows.append(
                    {
                        "resource_id": it.resource_id,
                        "title": it.title,
                        "panel": panel,
                        "commercial_status": it.commercial_status,
                        "cover_url": it.cover_url,
                        "preview_url": it.preview_url,
                        "listed": it.listed,
                        "draft_mapping_available": mapped,
                        "has_param_spec": it.resource_id in eff_specs,
                    }
                )

        filtered = []
        for r in rows:
            rid = r["resource_id"]
            if filter_mode == "selected" and rid not in selected_set:
                continue
            if filter_mode == "mapped" and not r["draft_mapping_available"]:
                continue
            if filter_mode == "free" and r["commercial_status"] != "free":
                continue
            if filter_mode == "pro" and r["commercial_status"] == "pro":
                continue
            if q_norm and (
                q_norm not in r["title"].casefold() and q_norm not in rid.casefold()
            ):
                continue
            filtered.append(r)

        total = len(filtered)
        total_pages = max(1, (total + page_size - 1) // page_size)
        cur_page = max(1, min(page, total_pages))
        start = (cur_page - 1) * page_size
        return {
            "ok": True,
            "panel": panel,
            "total": total,
            "page": cur_page,
            "page_size": page_size,
            "total_pages": total_pages,
            "items": filtered[start : start + page_size],
        }

    def get_import_image_path(self, import_id: str, image_id: str) -> Path:
        data = PresetImports(self.store_root).get(import_id)
        img = next(
            (it for it in data.get("images") or [] if it.get("image_id") == image_id),
            None,
        )
        if not img:
            raise FileNotFoundError("Không tìm thấy ảnh trong lượt đọc thông số")
        p = Path(img["path"]).resolve()
        allowed_root = (self.store_root / "preset_imports").resolve()
        if not p.is_relative_to(allowed_root) or not p.is_file():
            raise FileNotFoundError("Đường dẫn ảnh không hợp lệ hoặc không còn tồn tại")
        return p

    def save_settings(self, data: dict) -> dict:
        raw_cfg = data.get("configuration")
        if not isinstance(raw_cfg, dict):
            raise ValueError("Dữ liệu cấu hình gửi lên không hợp lệ")
        expected_version = int(data.get("expected_version", raw_cfg.get("version", 0)))
        validated = StudioConfiguration.model_validate(raw_cfg)
        presentation = validated.automation.presentation if validated.automation else None
        if presentation and presentation.logo.enabled:
            validate_logo(presentation.logo.path, presentation.logo.sha256)
        saved = self.settings.save(validated, expected_version=expected_version)
        return {
            "ok": True,
            "message": "Đã lưu cấu hình cho các lượt dựng mới. Dự án cũ giữ nguyên.",
            "settings": self.get_settings_full(),
            "curated_transitions": self._curated_transitions(saved),
        }

    def reset_settings_draft(self) -> dict:
        current = self.settings.load()
        fresh = StudioConfiguration(version=current.version)
        return {
            "ok": True,
            "configuration": fresh.model_dump(),
            "message": "Đã khôi phục bản nháp về mặc định chuẩn (bấm Lưu Cấu Hình để ghi chính thức).",
        }

    def save_settings_preset(self, data: dict) -> dict:
        name = str(data.get("name") or "").strip()
        raw_cfg = data.get("configuration")
        if not isinstance(raw_cfg, dict):
            raise ValueError("Thiếu dữ liệu cấu hình để lưu Preset")
        validated = StudioConfiguration.model_validate(raw_cfg)
        self.settings.save_preset(name, validated)
        return {
            "ok": True,
            "presets": self.settings.list_presets(),
            "message": f"Đã lưu Preset '{name}' vào cơ sở dữ liệu!",
        }

    def load_settings_preset(self, data: dict) -> dict:
        name = str(data.get("name") or "").strip()
        current = self.settings.load()
        loaded = self.settings.load_preset(name).model_copy(
            update={"version": current.version}, deep=True
        )
        return {
            "ok": True,
            "configuration": loaded.model_dump(),
            "message": f"Đã nạp Preset '{name}' vào bản nháp (bấm Lưu Cấu Hình nếu muốn đặt làm mặc định cho lô mới).",
        }

    def configure_settings_queue(self, data: dict) -> dict:
        concurrency = int(data.get("concurrency", 1))
        q = JewelryQueue(self.jobs)
        q.configure(concurrency)
        snap = q.snapshot()
        return {
            "ok": True,
            "queue": {
                "concurrency": snap["concurrency"],
                "paused": snap["paused"],
            },
            "message": f"Đã cập nhật mức xử lý hàng đợi trên máy này: {concurrency} tác vụ đồng thời.",
        }

    def audit_settings_transitions(self, data: dict) -> dict:
        rids = [str(x).strip() for x in (data.get("resource_ids") or []) if str(x).strip()]
        if not rids:
            cfg = self.settings.load()
            rids = (
                list(cfg.automation.transitions.resource_ids)
                if cfg.automation
                else ["6724845717472416269"]
            )
        custom_cache = str(data.get("cache_root") or "").strip()
        cache_dir = Path(custom_cache) if custom_cache else default_effect_cache()
        if not cache_dir or not cache_dir.is_dir():
            return {
                "ok": True,
                "audit": {
                    "cache_found": False,
                    "cache_root": str(cache_dir or ""),
                    "items": [],
                    "message": "Chưa tìm thấy thư mục cache hiệu ứng CapCut trên máy này (CapCut/User Data/Cache/effect).",
                },
            }
        res = audit_transitions(rids, cache_dir)
        return {"ok": True, "audit": res | {"cache_found": True}}

    def save_settings_credential(self, data: dict) -> dict:
        provider = str(data.get("provider") or "").strip()
        secret = str(data.get("value") or "").strip()
        CredentialStore().write(provider, secret)
        return {
            "ok": True,
            "credentials": self._credentials_metadata(),
            "preflight": preflight(),
            "message": f"Đã lưu khóa {PROVIDERS.get(provider, provider)} an toàn vào Windows Credential Manager!",
        }

    def delete_settings_credential(self, data: dict) -> dict:
        provider = str(data.get("provider") or "").strip()
        CredentialStore().delete(provider)
        return {
            "ok": True,
            "credentials": self._credentials_metadata(),
            "preflight": preflight(),
            "message": f"Đã xóa khóa {PROVIDERS.get(provider, provider)} khỏi Windows Credential Manager.",
        }

    def test_settings_credential(self, data: dict) -> dict:
        provider = str(data.get("provider") or "").strip()
        conn = check_connection(provider)
        return {"ok": True, "result": conn.as_dict()}

    def save_settings_preferences(self, data: dict) -> dict:
        updates = {}
        if "native_template" in data:
            tpl_str = str(data.get("native_template") or "").strip().strip('"')
            if tpl_str:
                p = Path(tpl_str).expanduser()
                if not p.is_dir():
                    raise ValueError("Thư mục Container CapCut PC không tồn tại trên máy")
                updates["native_template"] = str(p.resolve())
            else:
                updates["native_template"] = ""
        if "effect_cache_dir" in data:
            c_str = str(data.get("effect_cache_dir") or "").strip().strip('"')
            updates["effect_cache_dir"] = c_str
        prefs = self._save_form_preferences(updates)
        return {
            "ok": True,
            "preferences": {
                "native_template": str(prefs.get("native_template") or ""),
                "effect_cache_dir": str(
                    prefs.get("effect_cache_dir") or default_effect_cache() or ""
                ),
                "store_root": str(self.store_root),
            },
            "message": "Đã lưu tùy chọn thư mục hệ thống!",
        }

    def verify_settings_logo(self, data: dict) -> dict:
        raw_path = str(data.get("path") or "").strip().strip('"')
        if not raw_path:
            raise ValueError("Hãy tải lên hoặc nhập đường dẫn file ảnh Logo PNG/JPG/WEBP")
        src = Path(raw_path).expanduser().resolve()
        if not src.is_file():
            raise ValueError(f"Không tìm thấy file ảnh Logo: {src}")
        # Persist staged uploads into store_root/brand_logos so logo remains permanent
        if src.is_relative_to(self.upload_staging.resolve()):
            logos_dir = self.store_root / "brand_logos"
            logos_dir.mkdir(parents=True, exist_ok=True)
            digest_tmp = file_hash(src)
            dest = logos_dir / f"{digest_tmp[:16]}_{src.name}"
            if not dest.exists():
                shutil.copy2(src, dest)
            src = dest.resolve()
        sha = file_hash(src)
        validate_logo(str(src), sha)
        return {
            "ok": True,
            "path": str(src),
            "sha256": sha,
            "file_name": src.name,
            "preview_url": self.presentation_preview.register(src, "image", digest=sha),
            "message": f"Đã xác minh ảnh Logo '{src.name}' (SHA256: {sha[:12]}...)",
        }

    def create_settings_import(self, data: dict) -> dict:
        raw_paths = data.get("paths") or []
        paths = [Path(str(p).strip()).resolve() for p in raw_paths if str(p).strip()]
        imp_store = PresetImports(self.store_root)
        created = imp_store.create(paths)
        cfg = self.settings.load()
        enriched = self._enrich_import_record(created, cfg)
        history = [
            self._enrich_import_record(it, cfg)
            for it in imp_store.list()
            if it.get("images")
        ]
        return {
            "ok": True,
            "import_data": enriched,
            "imports": history,
            "message": f"Đã lưu {len(enriched['images'])} ảnh thông số CapCut và tạo yêu cầu đọc Codex!",
        }

    def get_settings_import(self, data: dict) -> dict:
        import_id = str(data.get("import_id") or "").strip()
        imp_store = PresetImports(self.store_root)
        raw = imp_store.get(import_id)
        raw_cfg = data.get("configuration")
        draft = (
            StudioConfiguration.model_validate(raw_cfg)
            if isinstance(raw_cfg, dict)
            else self.settings.load()
        )
        return {"ok": True, "import_data": self._enrich_import_record(raw, draft)}

    def remove_settings_import_image(self, data: dict) -> dict:
        import_id = str(data.get("import_id") or "").strip()
        image_id = str(data.get("image_id") or "").strip()
        expected_revision = int(data.get("expected_revision", 0))
        imp_store = PresetImports(self.store_root)
        updated = imp_store.remove_image(
            import_id, image_id, expected_revision=expected_revision
        )
        cfg = self.settings.load()
        history = [
            self._enrich_import_record(it, cfg)
            for it in imp_store.list()
            if it.get("images")
        ]
        return {
            "ok": True,
            "import_data": self._enrich_import_record(updated, cfg)
            if updated.get("images")
            else None,
            "imports": history,
            "message": updated.get("cleanup_warning")
            or "Đã gỡ ảnh khỏi lượt nhập (giữ nguyên file gốc và preset đã lưu).",
        }

    def apply_settings_import(self, data: dict) -> dict:
        import_id = str(data.get("import_id") or "").strip()
        raw_cfg = data.get("configuration")
        if not isinstance(raw_cfg, dict):
            raise ValueError("Thiếu bản nháp cấu hình hiện tại")
        draft = StudioConfiguration.model_validate(raw_cfg)
        selection = PresetSelection(
            expected_revision=int(data.get("expected_revision", 0)),
            expected_configuration_version=int(
                data.get("expected_configuration_version", draft.version)
            ),
            values={str(k): float(v) for k, v in (data.get("values") or {}).items()},
            user_confirmed=bool(data.get("user_confirmed", False)),
        )
        updated_draft = PresetImports(self.store_root).preview(
            import_id, selection, draft
        )
        return {
            "ok": True,
            "configuration": updated_draft.model_dump(),
            "message": "Đã điền các thông số anh xác nhận vào bản nháp! Hãy kiểm tra ở tab Hình ảnh & Làn da rồi bấm Lưu Cấu Hình.",
        }


def serve_both_studios(
    *,
    content_port: int = 8781,
    editor_port: int = 8782,
    project_root: str = DEFAULT_PROJECT_ROOT,
):
    content_srv = StudioWebServer(
        role="content", port=content_port, project_root=project_root
    )
    editor_srv = StudioWebServer(
        role="editor", port=editor_port, project_root=project_root
    )
    t1 = threading.Thread(target=content_srv.server.serve_forever, daemon=True)
    t2 = threading.Thread(target=editor_srv.server.serve_forever, daemon=True)
    t1.start()
    t2.start()
    print(
        json.dumps(
            {
                "content_studio": {
                    "localhost": f"http://localhost:{content_srv.actual_port}",
                    "ip_local": content_srv.local_url,
                    "ip_lan": content_srv.lan_url,
                },
                "editor_studio": {
                    "localhost": f"http://localhost:{editor_srv.actual_port}",
                    "ip_local": editor_srv.local_url,
                    "ip_lan": editor_srv.lan_url,
                },
                "nas_project_root": project_root,
            },
            ensure_ascii=False,
            indent=2,
        ),
        flush=True,
    )
    t1.join()
    t2.join()


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("content-host", "editor-local", "both"), default=os.environ.get("SUNNY_STUDIO_MODE", "content-host"))
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    os.environ["SUNNY_STUDIO_MODE"] = args.mode
    if args.mode == "editor-local":
        from .studio_runtime import configure_editor_environment
        configure_editor_environment()
    from .server_updates import dispatch_updated_server
    dispatch_updated_server(Path(os.environ.get("SUNNY_STUDIO_STORE_ROOT") or (AgentSettings().artifact_dir / "agent_jobs")))
    if args.mode == "both":
        serve_both_studios(content_port=int(os.environ.get("SUNNY_CONTENT_PORT", "8781")), editor_port=int(os.environ.get("SUNNY_EDITOR_PORT", "8782")), project_root=os.environ.get("SUNNY_PROJECT_ROOT", DEFAULT_PROJECT_ROOT))
    else:
        role = "editor" if args.mode == "editor-local" else "content"
        port = args.port if args.port is not None else int(os.environ.get("SUNNY_EDITOR_PORT" if role == "editor" else "SUNNY_CONTENT_PORT", "8782" if role == "editor" else "8781"))
        server = StudioWebServer(role=role, port=port, mode=args.mode, project_root=os.environ.get("SUNNY_PROJECT_ROOT", DEFAULT_PROJECT_ROOT))
        print(json.dumps({"mode": args.mode, "url": server.local_url}), flush=True)
        server.server.serve_forever()


if __name__ == "__main__":
    main()
