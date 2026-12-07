from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from collections.abc import Callable
from contextlib import contextmanager
from itertools import pairwise
from pathlib import Path

import requests

from .audio import merge_ranges, seconds_to_us
from .credentials import PROVIDERS, CredentialStore
from .media import AudioChunk, file_hash
from .models import MediaAsset, SpeechAnalysis, TimeRange, Transcript, Word


class ProviderError(RuntimeError):
    pass


def environment_key(name: str) -> str:
    if name in PROVIDERS:
        saved = CredentialStore().read(name)
        if saved:
            return saved
    value = os.environ.get(name, "").strip()
    if value or os.name != "nt":
        return value
    import winreg

    for hive, location in (
        (winreg.HKEY_CURRENT_USER, "Environment"),
        (
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
        ),
    ):
        try:
            with winreg.OpenKey(hive, location) as key:
                value = str(winreg.QueryValueEx(key, name)[0]).strip()
            if value:
                return value
        except OSError:
            continue
    return ""


class ProviderCache:
    def __init__(self, root: Path):
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "provider_cache.sqlite3"
        with self.connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS calls (key TEXT PRIMARY KEY, provider TEXT NOT NULL, "
                "state TEXT NOT NULL, response TEXT, http_status INTEGER)"
            )

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=15)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def call(
        self,
        provider: str,
        identity: dict,
        send: Callable[[], requests.Response],
        *,
        approved: bool,
    ) -> dict:
        key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT state,response FROM calls WHERE key=?", (key,)
            ).fetchone()
            if row and row[0] == "succeeded":
                return json.loads(row[1])
            if row and row[0] in {"inflight", "uncertain"}:
                raise ProviderError(
                    f"{provider}: lượt gọi đang chạy hoặc kết quả chưa xác định; cần kiểm tra trước khi gửi lại"
                )
            if not approved:
                raise ProviderError(f"{provider}: cần xác nhận gửi audio tới dịch vụ")
            connection.execute(
                "INSERT INTO calls VALUES (?, ?, 'inflight', NULL, NULL) "
                "ON CONFLICT(key) DO UPDATE SET state='inflight',response=NULL,http_status=NULL",
                (key, provider),
            )
        try:
            response = send()
        except requests.RequestException:
            self._finish(key, "uncertain")
            raise ProviderError(
                f"{provider}: mất kết nối; chưa xác định kết quả, không tự gọi lại"
            ) from None
        except ProviderError:
            self._finish(key, "rejected")
            raise
        except Exception:
            self._finish(key, "uncertain")
            raise
        if not 200 <= response.status_code < 300:
            state = "uncertain" if response.status_code >= 500 else "rejected"
            code = "request_rejected"
            message = ""
            try:
                error = response.json().get("error", {})
                candidate = error.get("code", "") if isinstance(error, dict) else ""
                if re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", str(candidate)):
                    code = str(candidate)
                if isinstance(error, dict) and isinstance(error.get("message"), str):
                    message = error["message"]
                    for name in ("GROQ_API_KEY", "AUDIOLAB_KEY"):
                        secret = environment_key(name)
                        if secret:
                            message = message.replace(secret, "[REDACTED]")
                    message = re.sub(
                        r"(?:gsk_|al_live_)[A-Za-z0-9_-]+", "[REDACTED]", message
                    )[:400]
            except (ValueError, AttributeError):
                pass
            self._finish(
                key,
                state,
                {"error_code": code, "message": message},
                status=response.status_code,
            )
            raise ProviderError(
                f"{provider}: HTTP {response.status_code} ({code}) {message}"
            )
        try:
            body = response.json()
            if not isinstance(body, dict):
                raise TypeError("Expected an object")
        except (ValueError, TypeError):
            self._finish(key, "uncertain", status=response.status_code)
            raise ProviderError(
                f"{provider}: phản hồi thiếu JSON hợp lệ; không tự gửi lại"
            ) from None
        self._finish(key, "succeeded", body, response.status_code)
        return body

    def _finish(
        self, key: str, state: str, body: dict | None = None, status: int | None = None
    ):
        with self.connect() as connection:
            connection.execute(
                "UPDATE calls SET state=?,response=?,http_status=? WHERE key=?",
                (
                    state,
                    json.dumps(body, ensure_ascii=False) if body is not None else None,
                    status,
                    key,
                ),
            )


class AudioProviders:
    GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
    AUDIOLAB_URL = "https://audiolab.tools/v1/voicelab/segments"

    def __init__(self, cache: ProviderCache, session: requests.Session | None = None):
        self.cache = cache
        self.session = session or requests.Session()

    def transcribe(
        self, source: MediaAsset, chunks: list[AudioChunk], *, approved: bool
    ) -> Transcript:
        words: list[Word] = []
        word_chunks: list[int] = []
        timing_warnings: list[str] = []
        raw_text = ""
        for chunk_index, chunk in enumerate(chunks):
            configuration = {
                "provider": "groq",
                "model": "whisper-large-v3",
                "language": "vi",
                "response_format": "verbose_json",
                "temperature": 0,
                "timestamp_granularities[]": ["word", "segment"],
            }
            identity = {
                **configuration,
                "source_hash": source.sha256,
                "chunk_hash": file_hash(chunk.path),
            }

            def send(chunk=chunk, configuration=configuration):
                key = environment_key("GROQ_API_KEY")
                if not key:
                    raise ProviderError("Chưa cấu hình GROQ_API_KEY trong môi trường")
                data = {k: v for k, v in configuration.items() if k != "provider"}
                with chunk.path.open("rb") as stream:
                    return self.session.post(
                        self.GROQ_URL,
                        data=data,
                        files={"file": (chunk.path.name, stream, "audio/wav")},
                        headers={"Authorization": f"Bearer {key}"},
                        timeout=(20, 300),
                        allow_redirects=False,
                    )

            raw = self.cache.call("groq", identity, send, approved=approved)
            if len(chunks) == 1:
                raw_text = str(raw.get("text", "")).strip()
            expected = chunk.source_end_us - chunk.source_start_us
            if abs(seconds_to_us(raw.get("duration", 0)) - expected) > 50000:
                raise ProviderError(
                    "Groq: thời lượng trả về không khớp audio phân tích"
                )
            entries = raw.get("words")
            if not isinstance(entries, list) or not entries:
                raise ProviderError(
                    "Groq: thiếu word timestamps; giữ kết quả gốc để kiểm tra"
                )
            for entry in entries:
                text = str(entry.get("word") or "").strip()
                if not text:
                    continue
                start = seconds_to_us(entry["start"]) + chunk.source_start_us
                end = seconds_to_us(entry["end"]) + chunk.source_start_us
                if (
                    start > chunk.source_end_us + 50_000
                    or end > chunk.source_end_us + 2_000_000
                ):
                    raise ProviderError("Groq: word timestamp vượt nguồn")
                if start < chunk.source_start_us:
                    start = chunk.source_start_us
                clamped = False
                if end > chunk.source_end_us:
                    end = chunk.source_end_us
                    if start >= end:
                        start = max(chunk.source_start_us, end - 1_000)
                    clamped = True
                if end <= start:
                    continue
                center = (start + end) // 2
                if chunk.core_start_us <= center < chunk.core_end_us:
                    if clamped:
                        timing_warnings.append(
                            f"Groq: từ cuối chunk {chunk_index + 1} ('{text}') hơi vượt biên "
                            f"({chunk.source_end_us / 1_000_000:.2f}s); đã kẹp gọn về ranh giới chunk."
                        )
                    words.append(
                        Word(start_us=start, end_us=end, text=text)
                    )
                    word_chunks.append(chunk_index)
        dedup_words: list[Word] = []
        dedup_chunks: list[int] = []
        for word, c_idx in zip(words, word_chunks):
            if dedup_words:
                previous = dedup_words[-1]
                prev_chunk = dedup_chunks[-1]
                if (
                    word.start_us < previous.end_us
                    and word.text.casefold() == previous.text.casefold()
                ):
                    if prev_chunk != c_idx:
                        timing_warnings.append(
                            f"Groq: bỏ từ trùng '{word.text}' tại ranh giới chunk {prev_chunk + 1}/{c_idx + 1} "
                            f"({word.start_us / 1_000_000:.3f}s)."
                        )
                        continue
                    timing_warnings.append(
                        f"Groq: từ lặp có timestamp chồng trong cùng chunk {c_idx + 1} "
                        f"tại {min(previous.start_us, word.start_us) / 1_000_000:.3f}–"
                        f"{max(previous.end_us, word.end_us) / 1_000_000:.3f}s; "
                        "giữ nguyên lời và mốc gốc, cần đối chiếu khi ghép hình"
                    )
            dedup_words.append(word)
            dedup_chunks.append(c_idx)
        words = dedup_words
        return Transcript(
            source_hash=source.sha256,
            duration_us=source.duration_us,
            text=raw_text or " ".join(word.text for word in words),
            words=words,
            timing_warnings=timing_warnings,
        )

    def speech_regions(
        self, source: MediaAsset, chunks: list[AudioChunk], *, approved: bool
    ) -> SpeechAnalysis:
        regions: list[TimeRange] = []
        for chunk in chunks:
            identity = {
                "provider": "audiolab",
                "route": "voicelab/segments",
                "speechDetector": "k2",
                "transport": "raw_wav",
                "source_hash": source.sha256,
                "chunk_hash": file_hash(chunk.path),
            }

            def send(chunk=chunk):
                key = environment_key("AUDIOLAB_KEY")
                if not key:
                    raise ProviderError("Chưa cấu hình AUDIOLAB_KEY trong môi trường")
                with chunk.path.open("rb") as stream:
                    return self.session.post(
                        self.AUDIOLAB_URL,
                        params={"speechDetector": "k2"},
                        data=stream,
                        headers={
                            "Authorization": f"Bearer {key}",
                            "Content-Type": "audio/wav",
                        },
                        timeout=(20, 300),
                        allow_redirects=False,
                    )

            raw = self.cache.call("audiolab", identity, send, approved=approved)
            expected = chunk.source_end_us - chunk.source_start_us
            if abs(seconds_to_us(raw.get("durationSec", 0)) - expected) > 50000:
                raise ProviderError(
                    "AudioLab: thời lượng trả về không khớp audio phân tích"
                )
            if not isinstance(raw.get("segments"), list):
                raise ProviderError(
                    "AudioLab: thiếu vị trí vùng nói, không suy từ tổng silenceSec"
                )
            for entry in raw["segments"]:
                raw_start = seconds_to_us(entry["startSec"]) + chunk.source_start_us
                raw_end = seconds_to_us(entry["endSec"]) + chunk.source_start_us
                if raw_end > chunk.source_end_us + 50000 or raw_end <= raw_start:
                    raise ProviderError("AudioLab: vùng nói không hợp lệ")
                start, end = (
                    max(raw_start, chunk.core_start_us),
                    min(raw_end, chunk.core_end_us),
                )
                if end > start:
                    regions.append(TimeRange(start_us=start, end_us=end))
        return SpeechAnalysis(
            source_hash=source.sha256,
            duration_us=source.duration_us,
            regions=merge_ranges(regions),
        )
