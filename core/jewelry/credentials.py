from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

PROVIDERS = {
    "GROQ_API_KEY": "Groq",
    "AUDIOLAB_KEY": "AudioLab",
    "VIBI_API_KEY": "Vibi",
    "ELEVENLABS_API_KEY": "ElevenLabs",
    "OPENAI_API_KEY": "OpenAI",
    "ANTHROPIC_API_KEY": "Claude (Anthropic)",
    "ANTHROPIC_AUTH_TOKEN": "Claude Auth Token",
    "GEMINI_API_KEY": "Gemini (Google)",
}


class CredentialError(RuntimeError):
    pass


class Credential(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


class CredentialStore:
    def __init__(self, namespace: str = "CapCutJewelry"):
        self.namespace = namespace

    def _target(self, name: str) -> str:
        if name not in PROVIDERS:
            raise CredentialError("Dịch vụ chưa được hỗ trợ")
        return f"{self.namespace}/{name}"

    def _api(self):
        if os.name != "nt":
            raise CredentialError("Kho khóa này yêu cầu Windows Credential Manager")
        api = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
        api.CredReadW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(ctypes.POINTER(Credential)),
        ]
        api.CredReadW.restype = wintypes.BOOL
        api.CredWriteW.argtypes = [ctypes.POINTER(Credential), wintypes.DWORD]
        api.CredWriteW.restype = wintypes.BOOL
        api.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        api.CredDeleteW.restype = wintypes.BOOL
        api.CredFree.argtypes = [ctypes.c_void_p]
        api.CredFree.restype = None
        return api

    def read(self, name: str) -> str:
        target = self._target(name)
        if os.name != "nt":
            return ""
        api = self._api()
        pointer = ctypes.POINTER(Credential)()
        if not api.CredReadW(target, 1, 0, ctypes.byref(pointer)):
            if ctypes.get_last_error() == 1168:
                return ""
            raise CredentialError(
                "Chưa đọc được kho khóa Windows; kiểm tra phiên đăng nhập"
            )
        try:
            value = ctypes.string_at(
                pointer.contents.CredentialBlob, pointer.contents.CredentialBlobSize
            )
            return value.decode("utf-8")
        finally:
            api.CredFree(pointer)

    def write(self, name: str, value: str) -> None:
        target = self._target(name)
        value = value.strip()
        prefix = {
            "GROQ_API_KEY": "gsk_",
            "AUDIOLAB_KEY": "al_",
            "OPENAI_API_KEY": "sk-",
        }.get(name, "")
        if (
            not value.startswith(prefix)
            or not value.isascii()
            or len(value) < 16
            or len(value.encode("utf-8")) > 2048
            or any(not 33 <= ord(character) <= 126 for character in value)
        ):
            raise CredentialError("Định dạng khóa chưa hợp lệ; chưa lưu thay đổi")
        data = value.encode("utf-8")
        blob = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        credential = Credential(
            Type=1,
            TargetName=target,
            CredentialBlobSize=len(data),
            CredentialBlob=blob,
            Persist=2,
            UserName="Jewelry Studio",
        )
        try:
            if not self._api().CredWriteW(ctypes.byref(credential), 0):
                raise CredentialError(
                    "Chưa lưu được khóa vào Windows; khóa cũ được giữ nguyên"
                )
        finally:
            ctypes.memset(blob, 0, len(data))

    def delete(self, name: str) -> None:
        if (
            not self._api().CredDeleteW(self._target(name), 1, 0)
            and ctypes.get_last_error() != 1168
        ):
            raise CredentialError("Chưa xóa được khóa trong Windows")
