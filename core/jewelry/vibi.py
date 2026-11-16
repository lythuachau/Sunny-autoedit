from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urljoin, urlsplit
from uuid import uuid4

import requests
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .credentials import CredentialError, CredentialStore
from .media import probe_media
from .providers import environment_key

VIBI_BASE_URL = "https://api.vibi.pro"
VIBI_PROVIDERS = {
    "elevenlabs": {"name": "ElevenLabs", "libraries": ["shared", "default"]},
    "minimax": {"name": "MiniMax", "libraries": ["system", "cloned"]},
    "capcut": {"name": "CapCut", "libraries": ["system"]},
}
MEDIA_HOSTS = (
    "api.vibi.pro",
    "storage.googleapis.com",
    "storage.cloud.google.com",
    ".googleusercontent.com",
    ".hailuoai.video",
    ".byteoversea.com",
    ".ibyteimg.com",
    ".capcutcdn.com",
    ".capcut.com",
)
MAX_AUDIO_BYTES = 100 * 1024 * 1024


class VibiError(ValueError):
    def __init__(self, message: str, code: str = "VIBI_ERROR", status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


class SpeechInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    provider: Literal["elevenlabs", "minimax", "capcut"]
    model_id: str = Field(min_length=1, max_length=100, pattern=r"^[\w.-]+$")
    voice_id: str = Field(min_length=1, max_length=200, pattern=r"^[\w.-]+$")
    language_code: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=100000)
    speed: float = Field(default=1, ge=0.5, le=2)
    stability: Literal[0.0, 0.5, 1.0] = 0.5
    pitch: int = Field(default=0, ge=-12, le=12)

    @model_validator(mode="after")
    def validate_settings(self):
        if not self.text.strip():
            raise ValueError("Nhập kịch bản trước khi tạo giọng đọc.")
        if self.provider == "elevenlabs" and not 0.7 <= self.speed <= 1.2:
            raise ValueError("Tốc độ ElevenLabs nằm trong khoảng 0,7–1,2.")
        return self

    def upstream_body(self) -> dict:
        settings = {"speed": self.speed}
        if self.provider == "elevenlabs":
            settings["stability"] = self.stability
        else:
            settings["pitch"] = self.pitch
        return {
            "text": self.text,
            "provider": self.provider,
            "model_id": self.model_id,
            "language_code": self.language_code,
            "voice_settings": settings,
            "export_transcript": False,
        }


def _number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) and 0 <= value <= 10**18 else None


def _label(value, limit: int = 200) -> str:
    return value[:limit] if isinstance(value, str) else ""


def _media_url(value) -> str:
    if not isinstance(value, str) or len(value) > 8192:
        return ""
    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError:
        return ""
    allowed = any(
        host.endswith(item) if item.startswith(".") else host == item
        for item in MEDIA_HOSTS
    )
    if (
        parsed.scheme != "https"
        or not allowed
        or parsed.username
        or parsed.password
        or port not in (None, 443)
        or any(ord(c) < 32 for c in value)
    ):
        return ""
    return value


class VibiSpeech:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.database = self.root / "tasks.sqlite3"
        self.lock = threading.RLock()
        self.cache: dict = {}
        self.accounts: dict = {}
        self.voices: dict = {}
        self.previews: dict = {}
        self.last_poll: dict = {}
        with self._connection() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS tasks ("
                "id TEXT PRIMARY KEY, state TEXT NOT NULL, spec TEXT NOT NULL, "
                "info TEXT NOT NULL, account TEXT NOT NULL, provider_id TEXT, "
                "error TEXT NOT NULL DEFAULT '', expires REAL NOT NULL, created REAL NOT NULL)"
            )

    @contextmanager
    def _connection(self):
        connection = sqlite3.connect(self.database, timeout=20)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _key(self) -> str:
        try:
            key = environment_key("VIBI_API_KEY")
        except (CredentialError, OSError):
            raise VibiError(
                "Chưa đọc được khóa Vibi trong kho Windows.", "VIBI_KEY_STORE"
            ) from None
        if not key:
            raise VibiError(
                "Nhập API key Vibi để tải giọng và tạo audio.", "VIBI_KEY_REQUIRED"
            )
        if not key.isascii() or any(not 33 <= ord(c) <= 126 for c in key):
            raise VibiError("API key Vibi có ký tự không hợp lệ.", "VIBI_KEY_INVALID")
        return key

    def _owner(self, profile) -> str:
        identity = profile.get("id") if isinstance(profile, dict) else None
        if not isinstance(identity, str) or not re.fullmatch(r"[\w-]{1,200}", identity):
            raise VibiError(
                "Vibi chưa xác nhận được tài khoản của khóa này.", "VIBI_ACCOUNT"
            )
        return hashlib.sha256(("vibi-user:" + identity).encode()).hexdigest()

    def _account(self, api_key: str | None = None) -> str:
        key = api_key if api_key is not None else self._key()
        fingerprint = hashlib.sha256(key.encode()).hexdigest()
        cached = self.accounts.get(fingerprint)
        if cached and time.monotonic() - cached[0] < 300:
            return cached[1]
        account = self._owner(self._api("GET", "/v1/auth/me", key=key))
        with self.lock:
            if len(self.accounts) >= 32:
                self.accounts.clear()
            self.accounts[fingerprint] = (time.monotonic(), account)
        return account

    def _api(
        self, method: str, path: str, *, params=None, body=None, key: str | None = None
    ):
        api_key = key if key is not None else self._key()
        uncertain = method == "POST"
        try:
            with requests.Session() as session:
                session.auth = lambda request: request
                with session.request(
                    method,
                    VIBI_BASE_URL + path,
                    headers={"xi-api-key": api_key, "Accept": "application/json"},
                    params=params,
                    json=body,
                    timeout=(8, 45),
                    allow_redirects=False,
                    stream=True,
                ) as response:
                    status = response.status_code
                    if not 200 <= status < 300:
                        if status in (401, 403):
                            raise VibiError(
                                "Vibi chưa chấp nhận khóa hoặc quyền tài khoản.",
                                "VIBI_AUTH",
                                401,
                            )
                        if status == 402:
                            raise VibiError(
                                "Số credit Vibi chưa đủ cho lượt tạo này.",
                                "VIBI_CREDITS",
                                402,
                            )
                        if status == 429:
                            raise VibiError(
                                "Vibi đang giới hạn lượt gọi. Chờ rồi kiểm tra lại.",
                                "VIBI_RATE_LIMIT",
                                429,
                            )
                        if uncertain and (status >= 500 or 300 <= status < 400):
                            raise VibiError(
                                "Kết quả gửi tới Vibi chưa xác định. Kiểm tra lịch sử Vibi trước khi tạo lượt mới.",
                                "VIBI_UNCERTAIN",
                                409,
                            )
                        raise VibiError(
                            f"Vibi trả HTTP {status}. Kiểm tra model, giọng và quyền tài khoản.",
                            "VIBI_REJECTED",
                            400,
                        )
                    raw = bytearray()
                    for chunk in response.iter_content(8192):
                        raw.extend(chunk)
                        if len(raw) > 4 * 1024 * 1024:
                            raise ValueError("response too large")
                    return json.loads(raw)
        except VibiError:
            raise
        except (requests.RequestException, ValueError):
            if uncertain:
                raise VibiError(
                    "Kết quả gửi tới Vibi chưa xác định. Tool giữ nguyên lượt này và không tự gửi lại.",
                    "VIBI_UNCERTAIN",
                    409,
                ) from None
            raise VibiError(
                "Chưa nhận được phản hồi hợp lệ từ Vibi. Kiểm tra mạng rồi tải lại.",
                "VIBI_CONNECTION",
                502,
            ) from None

    def _cached(self, path: str, params: dict):
        api_key = self._key()
        cache_key = (self._account(api_key), path, json.dumps(params, sort_keys=True))
        cached = self.cache.get(cache_key)
        if cached and time.monotonic() - cached[0] < 300:
            return cached[1]
        result = self._api("GET", path, params=params, key=api_key)
        with self.lock:
            if len(self.cache) > 100:
                self.cache.clear()
            self.cache[cache_key] = (time.monotonic(), result)
        return result

    def status(self) -> dict:
        try:
            self._key()
            configured = True
        except VibiError as exc:
            if exc.code != "VIBI_KEY_REQUIRED":
                raise
            configured = False
        return {"ok": True, "configured": configured, "providers": VIBI_PROVIDERS}

    def connect(self, value: str = "") -> dict:
        secret = value.strip()
        if secret and (
            len(secret) < 16
            or len(secret) > 2048
            or not secret.isascii()
            or any(not 33 <= ord(c) <= 126 for c in secret)
        ):
            raise VibiError("Kiểm tra lại định dạng API key Vibi.", "VIBI_KEY_INVALID")
        profile = self._api("GET", "/v1/auth/me", key=secret or self._key())
        balance = (
            _number(profile.get("credit_balance"))
            if isinstance(profile, dict)
            else None
        )
        if balance is None:
            raise VibiError("Vibi chưa trả số dư credit hợp lệ.", "VIBI_RESPONSE")
        account = self._owner(profile)
        if secret:
            CredentialStore().write("VIBI_API_KEY", secret)
        with self.lock:
            self.cache.clear()
            self.voices.clear()
            self.previews.clear()
            self.accounts[
                hashlib.sha256((secret or self._key()).encode()).hexdigest()
            ] = (time.monotonic(), account)
        return {"ok": True, "configured": True, "credit_balance": balance}

    def catalog(self, provider: str) -> dict:
        if provider not in VIBI_PROVIDERS:
            raise VibiError("Chọn một dịch vụ giọng đọc được hỗ trợ.")
        raw_models = self._cached("/v1/models", {"provider": provider})
        raw_languages = self._cached("/v1/languages", {"provider": provider})
        if not isinstance(raw_models, list) or not isinstance(raw_languages, list):
            raise VibiError(
                "Vibi chưa trả danh sách model hoặc ngôn ngữ hợp lệ.", "VIBI_RESPONSE"
            )
        models = []
        for model in raw_models:
            if (
                not isinstance(model, dict)
                or model.get("can_do_text_to_speech") is False
            ):
                continue
            identity = _label(model.get("model_id"), 100)
            if not re.fullmatch(r"[\w.-]+", identity):
                continue
            rates = (
                model.get("model_rates")
                if isinstance(model.get("model_rates"), dict)
                else {}
            )
            rate = _number(model.get("credit_ratio"))
            if rate is None:
                rate = _number(rates.get("character_cost_multiplier"))
            limits = [
                n
                for field in (
                    "maximum_text_length_per_request",
                    "max_characters_request_free_user",
                    "max_characters_request_subscribed_user",
                )
                if (n := _number(model.get(field))) and n >= 1
            ]
            languages = (
                model.get("languages")
                if isinstance(model.get("languages"), list)
                else []
            )
            codes = [
                _label(item.get("language_id") if isinstance(item, dict) else item, 80)
                for item in languages
                if isinstance(item, (dict, str))
            ]
            models.append(
                {
                    "id": identity,
                    "name": _label(model.get("name")) or identity,
                    "credit_rate": rate,
                    "max_characters": min(int(min(limits)), 100000)
                    if limits
                    else 100000,
                    "languages": codes,
                    "supports_speed": model.get("supports_speed", True) is not False,
                }
            )
        languages = [
            {"code": _label(row.get("code"), 80), "name": _label(row.get("name"), 100)}
            for row in raw_languages
            if isinstance(row, dict) and isinstance(row.get("code"), str)
        ]
        return {"ok": True, "models": models, "languages": languages}

    def list_voices(
        self,
        provider: str,
        library: str,
        *,
        search: str = "",
        language: str = "",
        gender: str = "",
        page: int = 1,
    ) -> dict:
        if (
            provider not in VIBI_PROVIDERS
            or library not in VIBI_PROVIDERS[provider]["libraries"]
        ):
            raise VibiError("Chọn thư viện giọng hợp lệ.")
        page = max(1, min(int(page), 10000))
        search, language = search.strip()[:120], language.strip()[:80]
        gender = gender if gender in ("male", "female", "neutral") else ""
        params = {"page_size": 12, "search": search}
        local_paging = library in ("default", "cloned")
        if provider == "elevenlabs":
            path = "/v1/shared-voices" if library == "shared" else "/v1/default-voices"
            if library == "shared":
                params.update(
                    page=page - 1,
                    sort="trending",
                    required_languages=language,
                    gender=gender,
                )
            else:
                params["page_size"] = 100
        elif provider == "minimax" and library == "cloned":
            path, params = "/v1/minimax/voices", {}
        else:
            path = f"/v1/{provider}/system-voices"
            upstream_gender = gender.title() if gender else ""
            if gender == "neutral":
                upstream_gender = "Gender Diversity" if provider == "capcut" else ""
            params.update(page=page, language=language, gender=upstream_gender)
        body = self._cached(path, {k: v for k, v in params.items() if v != ""})
        rows = (
            body.get("voices", body.get("voice_list"))
            if isinstance(body, dict)
            else None
        )
        if not isinstance(rows, list):
            raise VibiError("Vibi chưa trả danh sách giọng hợp lệ.", "VIBI_RESPONSE")
        voices = []
        account = self._account()
        for row in rows:
            if not isinstance(row, dict) or (
                library == "cloned" and row.get("status") != "done"
            ):
                continue
            identity = _label(row.get("voice_id") or row.get("id"), 200)
            if not re.fullmatch(r"[\w.-]+", identity):
                continue
            name = _label(row.get("name") or row.get("voice_name")) or identity
            tags = row.get("tags") or row.get("tag_list") or []
            tags = (
                [_label(tag, 60) for tag in tags[:8] if isinstance(tag, str)]
                if isinstance(tags, list)
                else []
            )
            voice_language = _label(row.get("language") or row.get("language_tag"), 80)
            voice_gender = _label(row.get("gender"), 40)
            if local_paging:
                combined = " ".join(
                    [
                        name,
                        _label(row.get("description"), 500),
                        voice_language,
                        voice_gender,
                        *tags,
                    ]
                ).casefold()
                if search and search.casefold() not in combined:
                    continue
                if (
                    library == "cloned"
                    and language
                    and language.casefold() != voice_language.casefold()
                ):
                    continue
                if gender and gender != voice_gender.lower():
                    continue
            verified = row.get("verified_languages")
            matching = (
                next(
                    (
                        item
                        for item in verified
                        if isinstance(item, dict)
                        and item.get("language_id") == language
                    ),
                    {},
                )
                if isinstance(verified, list)
                else {}
            )
            preview = _media_url(
                matching.get("preview_url")
                or row.get("preview_url")
                or row.get("sample_audio")
                or row.get("sample_audio_url")
            )
            token = (
                hashlib.sha256(
                    (account + provider + identity + preview).encode()
                ).hexdigest()
                if preview
                else ""
            )
            voice = {
                "id": identity,
                "name": name,
                "description": _label(row.get("description"), 500),
                "language": voice_language,
                "gender": voice_gender,
                "tags": tags,
                "preview_url": "/api/content/tts/preview/" + token if token else "",
            }
            with self.lock:
                self.voices[(account, provider, identity)] = voice
                if token:
                    self.previews[token] = preview
            voices.append(voice)
        if local_paging:
            more = len(voices) > page * 12
            voices = voices[(page - 1) * 12 : page * 12]
        else:
            more = bool(body.get("has_more", False))
        return {"ok": True, "voices": voices, "has_more": more, "page": page}

    def quote(self, data: dict) -> dict:
        try:
            spec = SpeechInput.model_validate(data)
        except ValidationError:
            raise VibiError(
                "Kiểm tra kịch bản, giọng, model, ngôn ngữ và thông số đọc.",
                "VIBI_VALIDATION",
            ) from None
        account = self._account()
        voice = self.voices.get((account, spec.provider, spec.voice_id))
        if not voice:
            raise VibiError(
                "Tải lại thư viện và chọn giọng trước khi tạo audio.",
                "VIBI_VOICE_REQUIRED",
            )
        catalog = self.catalog(spec.provider)
        model = next(
            (item for item in catalog["models"] if item["id"] == spec.model_id), None
        )
        if not model or model["credit_rate"] is None:
            raise VibiError(
                "Chọn model có đơn giá credit do Vibi cung cấp.", "VIBI_MODEL_REQUIRED"
            )
        if not any(
            item["code"] == spec.language_code for item in catalog["languages"]
        ) or (model["languages"] and spec.language_code not in model["languages"]):
            raise VibiError(
                "Ngôn ngữ chưa phù hợp với model đang chọn.", "VIBI_LANGUAGE"
            )
        if len(spec.text) > model["max_characters"]:
            raise VibiError(
                f"Model này nhận tối đa {model['max_characters']:,} ký tự mỗi lượt.",
                "VIBI_TEXT_LIMIT",
            )
        profile = self._api("GET", "/v1/auth/me")
        balance = (
            _number(profile.get("credit_balance"))
            if isinstance(profile, dict)
            else None
        )
        estimated = math.ceil(len(spec.text) * model["credit_rate"])
        if balance is None or balance < estimated:
            raise VibiError(
                "Số credit Vibi chưa đủ cho chi phí ước tính của lượt này.",
                "VIBI_CREDITS",
                402,
            )
        if not model["supports_speed"]:
            spec.speed = 1
        info = {
            "provider": spec.provider,
            "provider_name": VIBI_PROVIDERS[spec.provider]["name"],
            "model_name": model["name"],
            "voice_name": voice["name"],
            "character_count": len(spec.text),
            "script_hash": hashlib.sha256(spec.text.encode()).hexdigest(),
            "estimated_credits": estimated,
            "credit_balance": balance,
            "credits_deducted": None,
            "progress": 0,
            "supports_speed": model["supports_speed"],
        }
        identity = uuid4().hex
        now = time.time()
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO tasks (id,state,spec,info,account,expires,created) VALUES (?,?,?,?,?,?,?)",
                (
                    identity,
                    "quoted",
                    spec.model_dump_json(),
                    json.dumps(info, ensure_ascii=False),
                    account,
                    now + 300,
                    now,
                ),
            )
        return self._public(self._row(identity))

    def _row(self, identity: str):
        if not re.fullmatch(r"[a-f0-9]{32}", identity):
            raise VibiError(
                "Mã lượt tạo audio chưa hợp lệ.", "VIBI_TASK_NOT_FOUND", 404
            )
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM tasks WHERE id=?", (identity,)
            ).fetchone()
        if row is None:
            raise VibiError(
                "Chưa tìm thấy lượt tạo audio trên máy này.", "VIBI_TASK_NOT_FOUND", 404
            )
        return row

    def check_script(self, identity: str, text: object) -> dict:
        if not isinstance(text, str) or len(text) > 100000:
            raise VibiError("Kịch bản đối chiếu cần là văn bản tối đa 100.000 ký tự.")
        row = self._row(identity)
        return {"ok": True, "matches": json.loads(row["spec"])["text"] == text}

    def recent(self) -> dict:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM tasks WHERE account=? AND (state!='quoted' OR expires>?) ORDER BY created DESC LIMIT 20",
                (self._account(), time.time()),
            ).fetchall()
        return {"ok": True, "tasks": [self._public(row) for row in rows]}

    def has_active_tasks(self) -> bool:
        with self._connection() as connection:
            return (
                connection.execute(
                    "SELECT 1 FROM tasks WHERE state IN "
                    "('queued','running','pending','processing','submitting','downloading','unknown') LIMIT 1"
                ).fetchone()
                is not None
            )

    def _public(self, row) -> dict:
        info = json.loads(row["info"])
        state = row["state"]
        if (
            state == "submitting"
            and time.time() - info.get("submitted_at", row["created"]) > 90
        ):
            state = "unknown"
        if state == "quoted" and time.time() > row["expires"]:
            state = "expired"
        return {
            "ok": True,
            "id": row["id"],
            "created_at": row["created"],
            "status": state,
            "error": row["error"],
            **{
                k: v
                for k, v in info.items()
                if k not in ("file_name", "submitted_at", "supports_speed")
            },
            "audio_url": f"/api/content/tts/audio/{row['id']}"
            if state == "completed"
            else "",
            "file_name": f"sunny-gems-{row['id'][:8]}{Path(info.get('file_name', 'audio.mp3')).suffix}",
        }

    def _update(
        self, identity: str, state: str, *, info=None, provider_id=None, error=""
    ):
        with self._connection() as connection:
            connection.execute(
                "UPDATE tasks SET state=?,info=COALESCE(?,info),provider_id=COALESCE(?,provider_id),error=? WHERE id=?",
                (
                    state,
                    json.dumps(info, ensure_ascii=False) if info is not None else None,
                    provider_id,
                    error[:500],
                    identity,
                ),
            )

    def create(self, identity: str, confirmed: bool) -> dict:
        if confirmed is not True:
            raise VibiError(
                "Xác nhận số credit ước tính trước khi gửi kịch bản tới Vibi.",
                "VIBI_CONFIRMATION",
            )
        row = self._row(identity)
        api_key = self._key()
        if row["account"] != self._account(api_key):
            raise VibiError(
                "Tài khoản Vibi đã thay đổi. Tải lại giọng và xác nhận lượt mới.",
                "VIBI_ACCOUNT_CHANGED",
            )
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM tasks WHERE id=?", (identity,)
            ).fetchone()
            if row["state"] != "quoted":
                return self._public(row)
            if time.time() > row["expires"]:
                raise VibiError(
                    "Báo giá đã hết hạn. Bấm tạo giọng đọc để lấy ước tính mới.",
                    "VIBI_QUOTE_EXPIRED",
                    409,
                )
            info = json.loads(row["info"])
            info["submitted_at"] = time.time()
            connection.execute(
                "UPDATE tasks SET state='submitting',info=? WHERE id=?",
                (json.dumps(info, ensure_ascii=False), identity),
            )
        spec = SpeechInput.model_validate_json(row["spec"])
        try:
            payload = spec.upstream_body()
            if not info["supports_speed"]:
                payload["voice_settings"].pop("speed", None)
            body = self._api(
                "POST",
                "/v1/text-to-speech/" + quote(spec.voice_id, safe=""),
                body=payload,
                key=api_key,
            )
            provider_id = body.get("id") if isinstance(body, dict) else None
            if not isinstance(provider_id, str) or not re.fullmatch(
                r"[\w-]{1,200}", provider_id
            ):
                raise VibiError(
                    "Vibi chưa trả mã tác vụ hợp lệ. Kiểm tra lịch sử trước khi tạo lượt mới.",
                    "VIBI_UNCERTAIN",
                    409,
                )
            self._update(identity, "pending", provider_id=provider_id)
        except VibiError as exc:
            self._update(
                identity,
                "unknown" if exc.code == "VIBI_UNCERTAIN" else "failed",
                error=str(exc),
            )
            raise
        return self._public(self._row(identity))

    def task(self, identity: str) -> dict:
        with self.lock:
            row = self._row(identity)
            if (
                row["state"] not in ("pending", "processing", "downloading")
                or time.monotonic() - self.last_poll.get(identity, 0) < 2
            ):
                return self._public(row)
            if row["account"] != self._account():
                raise VibiError(
                    "Kết nối đúng tài khoản Vibi của lượt tạo này để kiểm tra kết quả.",
                    "VIBI_ACCOUNT_CHANGED",
                )
            self.last_poll[identity] = time.monotonic()
            body = self._api("GET", "/v1/history/" + quote(row["provider_id"], safe=""))
            state = body.get("status") if isinstance(body, dict) else None
            if state not in ("pending", "processing", "completed", "failed"):
                raise VibiError(
                    "Trạng thái Vibi chưa hợp lệ. Giữ nguyên lượt và kiểm tra lại.",
                    "VIBI_RESPONSE",
                )
            info = json.loads(row["info"])
            info["progress"] = min(100, _number(body.get("progress")) or 0)
            actual = _number(body.get("credits_deducted"))
            if actual is not None:
                info["credits_deducted"] = actual
            if state == "failed":
                self._update(
                    identity,
                    "failed",
                    info=info,
                    error="Vibi báo xử lý thất bại. Kiểm tra lịch sử Vibi; tạo lại sẽ là lượt tính phí mới.",
                )
            elif state == "completed":
                result = (
                    body.get("result") if isinstance(body.get("result"), dict) else {}
                )
                url = _media_url(result.get("audio_url") or body.get("audio_url"))
                self._update(identity, "downloading", info=info)
                if not url:
                    raise VibiError(
                        "Vibi đã xử lý xong nhưng URL audio chưa hợp lệ. Giữ lượt để kiểm tra lại.",
                        "VIBI_AUDIO_URL",
                    )
                audio = self._download(url, self.root / identity)
                info.update(file_name=audio.name, progress=100)
                self._update(identity, "completed", info=info)
            else:
                self._update(identity, state, info=info)
            return self._public(self._row(identity))

    def _download(self, url: str, folder: Path) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        for _ in range(4):
            if not _media_url(url):
                raise VibiError(
                    "Địa chỉ audio nằm ngoài dịch vụ đã xác minh.", "VIBI_AUDIO_URL"
                )
            headers = (
                {"xi-api-key": self._key()}
                if urlsplit(url).hostname == "api.vibi.pro"
                else {}
            )
            try:
                with requests.Session() as session:
                    session.auth = lambda request: request
                    with session.get(
                        url,
                        headers=headers,
                        stream=True,
                        timeout=(8, 45),
                        allow_redirects=False,
                    ) as response:
                        if response.status_code in (301, 302, 303, 307, 308):
                            url = urljoin(url, response.headers.get("Location", ""))
                            continue
                        if response.status_code != 200:
                            raise VibiError(
                                "Chưa tải được audio từ Vibi. Kiểm tra lại lượt này, không cần tạo lại.",
                                "VIBI_AUDIO_DOWNLOAD",
                                502,
                            )
                        content_type = (
                            response.headers.get("Content-Type", "")
                            .split(";")[0]
                            .lower()
                        )
                        suffix = Path(urlsplit(url).path).suffix.lower()
                        extension = {
                            "audio/mpeg": ".mp3",
                            "audio/wav": ".wav",
                            "audio/x-wav": ".wav",
                            "audio/ogg": ".ogg",
                            "audio/mp4": ".m4a",
                            "audio/flac": ".flac",
                            "audio/aac": ".aac",
                        }.get(
                            content_type,
                            suffix
                            if suffix
                            in (".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac")
                            else ".mp3",
                        )
                        target = folder / ("audio" + extension)
                        partial = folder / "audio.part"
                        size = 0
                        try:
                            with partial.open("wb") as stream:
                                for chunk in response.iter_content(65536):
                                    size += len(chunk)
                                    if size > MAX_AUDIO_BYTES:
                                        raise VibiError(
                                            "Audio vượt giới hạn 100 MB của chức năng tạo giọng đọc.",
                                            "VIBI_AUDIO_SIZE",
                                        )
                                    stream.write(chunk)
                            if not size:
                                raise VibiError(
                                    "Tệp audio Vibi trả về đang trống.",
                                    "VIBI_AUDIO_EMPTY",
                                )
                            media = probe_media(partial)
                            if not media.has_audio or media.duration_us <= 0:
                                raise ValueError("invalid audio")
                            partial.replace(target)
                            return target
                        finally:
                            partial.unlink(missing_ok=True)
            except VibiError:
                raise
            except (
                requests.RequestException,
                OSError,
                ValueError,
                subprocess.SubprocessError,
            ):
                raise VibiError(
                    "Chưa tải hoặc xác minh được audio. Giữ nguyên lượt để thử tải lại.",
                    "VIBI_AUDIO_DOWNLOAD",
                    502,
                ) from None
        raise VibiError(
            "Audio chuyển địa chỉ quá nhiều lần. Giữ lượt để kiểm tra lại.",
            "VIBI_AUDIO_URL",
        )

    def audio_path(self, identity: str) -> Path:
        row = self._row(identity)
        info = json.loads(row["info"])
        name = info.get("file_name", "")
        if row["state"] != "completed" or not re.fullmatch(
            r"audio\.(mp3|wav|ogg|m4a|flac|aac)", name
        ):
            raise VibiError(
                "Audio chưa sẵn sàng. Kiểm tra tiến độ lượt hiện tại.",
                "VIBI_AUDIO_PENDING",
                409,
            )
        path = self.root / identity / name
        if not path.is_file():
            raise VibiError(
                "Tệp audio trên máy này chưa có. Kiểm tra thư mục lưu của dịch vụ.",
                "VIBI_AUDIO_MISSING",
                404,
            )
        return path

    def preview_path(self, token: str) -> Path:
        url = self.previews.get(token) if re.fullmatch(r"[a-f0-9]{64}", token) else None
        if not url:
            raise VibiError(
                "Tải lại danh sách giọng để nghe mẫu.", "VIBI_PREVIEW_MISSING", 404
            )
        folder = self.root / "previews" / token
        with self.lock:
            existing = (
                next(
                    (file for file in folder.glob("audio.*") if file.suffix != ".part"),
                    None,
                )
                if folder.is_dir()
                else None
            )
            if existing:
                return existing
            return self._download(url, folder)
