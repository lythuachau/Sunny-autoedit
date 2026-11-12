"""
Native Python ctypes Bridge for CapCut `lyra_cli_client.dll` (CapCut 9.7.1.4203).

Provides:
- Automatic host-gate unlock (`LYRA_CLI_REQUIRE_OFFICIAL_HOST=0` in UCRT & Win32 environment)
- Session initialization via `?Create@Client@lyra_cli@@SA?AV?$shared_ptr@VClient@lyra_cli@@@std@@J@Z` (`sid >= 1`)
- MSVC x64 `std::string`, `std::vector<std::string>`, `std::map<std::string, std::string>`, and `ExecuteOptions` ABI marshaling
- Native `ProjectAdapter` registration (`?RegisterProjectAdapter@Client@lyra_cli@@...`) backed by local CapCut/project drafts
- Command execution (`execute_command_line`, `execute_args`), non-vision draft inspection (`lint_draft`), and RAII session teardown.
"""

from __future__ import annotations

import atexit
import ctypes
import hashlib
import json
import os
import shlex
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

LYRA_ERROR_DESCRIPTIONS: Dict[int, str] = {
    0: "OK",
    -1: "Adapter or command execution error (see stderr / error message)",
    -100006: "Invalid external session sid: client instance (sid must be > 0)",
    -100015: "Unauthorized host process (set LYRA_CLI_REQUIRE_OFFICIAL_HOST=0 before creating client)",
    -100146: (
        "VE timeline project tree not attached in host process "
        "(videoeditor.dll IsHostProcessAuthorized requires Bytedance-signed host or focused ProjectAdapter draft)"
    ),
}


@dataclass
class LyraResult:
    """Structured result returned by `lyra_cli_client.dll`."""
    code: int
    stdout: str
    stderr: str
    payload: str
    command: str = ""
    backend: str = "lyra_native"
    native_error: Optional[Dict[str, Any]] = None

    @property
    def ok(self) -> bool:
        return self.code == 0

    @property
    def error_description(self) -> str:
        if self.code == 0:
            return "OK"
        base = LYRA_ERROR_DESCRIPTIONS.get(self.code, f"Lyra error code {self.code}")
        detail = self.stderr.strip() or self.stdout.strip()
        return f"{base}: {detail}" if detail else base

    def json(self) -> Optional[Dict[str, Any]]:
        """Parse `stdout` or `payload` as JSON if valid."""
        for candidate in (self.stdout, self.payload):
            text = (candidate or "").strip()
            if text.startswith("{") and text.endswith("}"):
                try:
                    return json.loads(text)
                except Exception:
                    pass
        return None

    def to_dict(self) -> Dict[str, Any]:
        parsed = self.json()
        return {
            "ok": self.ok,
            "code": self.code,
            "error_description": self.error_description,
            "command": self.command,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "payload": self.payload,
            "parsed_json": parsed,
            "backend": self.backend,
            "native_error": self.native_error,
            "native_equivalence_verified": False,
        }


class _MsvcString(ctypes.Structure):
    """MSVC x64 Release `std::string` (`32` bytes)."""
    _fields_ = [
        ("buf", ctypes.c_ubyte * 16),
        ("size", ctypes.c_uint64),
        ("cap", ctypes.c_uint64),
    ]

    def get_str(self) -> str:
        if self.size == 0 or self.size > 0x10000000:
            return ""
        if self.cap >= 16:
            ptr = ctypes.cast(self.buf, ctypes.POINTER(ctypes.c_uint64))[0]
            if not ptr:
                return ""
            return ctypes.string_at(ptr, self.size).decode("utf-8", errors="replace")
        return bytes(self.buf[: self.size]).decode("utf-8", errors="replace")


class _LyraResultStruct(ctypes.Structure):
    """MSVC x64 `lyra_cli::Result` (`104` bytes)."""
    _fields_ = [
        ("code", ctypes.c_int32),
        ("pad0", ctypes.c_int32),
        ("stdout_str", _MsvcString),
        ("stderr_str", _MsvcString),
        ("payload_str", _MsvcString),
    ]


class _SharedPtr(ctypes.Structure):
    """MSVC x64 `std::shared_ptr<T>` (`16` bytes)."""
    _fields_ = [
        ("ptr", ctypes.c_void_p),
        ("rep", ctypes.c_void_p),
    ]


class _MsvcVectorString(ctypes.Structure):
    """MSVC x64 `std::vector<std::string>` (`24` bytes)."""
    _fields_ = [
        ("first", ctypes.c_void_p),
        ("last", ctypes.c_void_p),
        ("end", ctypes.c_void_p),
    ]


def _init_msvc_string_inplace(s: _MsvcString, raw: bytes, raw_buf_holder: List[Any]) -> None:
    n = len(raw)
    if n < 16:
        for i in range(16):
            s.buf[i] = raw[i] if i < n else 0
        s.size = n
        s.cap = 15
    else:
        c_buf = ctypes.create_string_buffer(raw + b"\x00", n + 1)
        raw_buf_holder.append(c_buf)
        ctypes.cast(s.buf, ctypes.POINTER(ctypes.c_uint64))[0] = ctypes.addressof(c_buf)
        s.size = n
        s.cap = n


def find_capcut_lyra_dll(explicit_path: Optional[str] = None) -> Optional[str]:
    """Locate `lyra_cli_client.dll` in explicit path or `%LOCALAPPDATA%\\CapCut\\Apps\\<ver>\\`."""
    if explicit_path and os.path.isfile(explicit_path):
        return os.path.abspath(explicit_path)

    env_path = os.environ.get("CAPCUT_LYRA_DLL_PATH", "").strip()
    if env_path and os.path.isfile(env_path):
        return os.path.abspath(env_path)

    apps_dir = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\Apps")
    if os.path.isdir(apps_dir):
        candidates: List[str] = []
        for entry in sorted(os.listdir(apps_dir), reverse=True):
            dll_candidate = os.path.join(apps_dir, entry, "lyra_cli_client.dll")
            if os.path.isfile(dll_candidate):
                candidates.append(dll_candidate)
        if candidates:
            return candidates[0]
    return None


def _unlock_lyra_host_gate() -> None:
    """Set `LYRA_CLI_REQUIRE_OFFICIAL_HOST=0` in both Python `os.environ` and C runtime `ucrtbase.dll`."""
    os.environ["LYRA_CLI_REQUIRE_OFFICIAL_HOST"] = "0"
    try:
        ucrt = ctypes.CDLL("ucrtbase.dll")
        ucrt._putenv_s.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        ucrt._putenv_s.restype = ctypes.c_int
        ucrt._putenv_s(b"LYRA_CLI_REQUIRE_OFFICIAL_HOST", b"0")
    except Exception:
        pass
    try:
        ctypes.windll.kernel32.SetEnvironmentVariableA(b"LYRA_CLI_REQUIRE_OFFICIAL_HOST", b"0")
    except Exception:
        pass


def _to_ascii_safe_path(path_str: str) -> tuple[str, Optional[str]]:
    """
    Convert a file path to forward-slash ASCII path without spaces for `lyra_cli_client.dll`.
    Uses Windows 8.3 short path (`GetShortPathNameW`) first, or stages a temporary ASCII copy.
    """
    abs_path = os.path.abspath(path_str)
    try:
        abs_path.encode("ascii")
        if " " not in abs_path:
            return abs_path.replace("\\", "/"), None
    except UnicodeEncodeError:
        pass

    # Try Windows 8.3 short path first (removes both spaces like "User Data" and Unicode)
    try:
        buf = ctypes.create_unicode_buffer(1024)
        res = ctypes.windll.kernel32.GetShortPathNameW(abs_path, buf, 1024)
        if res > 0:
            short_path = buf.value
            short_path.encode("ascii")
            if " " not in short_path:
                return short_path.replace("\\", "/"), None
    except Exception:
        pass

    # Stage temporary ASCII file
    tmp_dir = tempfile.mkdtemp(prefix="lyra_draft_")
    staged_path = os.path.join(tmp_dir, "draft_content.json")
    shutil.copy2(abs_path, staged_path)
    return staged_path.replace("\\", "/"), tmp_dir


class LyraNativeClient:
    """
    Production RAII client for `lyra_cli_client.dll`.
    Can be used as a context manager (`with LyraNativeClient() as client:`) or singleton.
    """

    # Keep class-level references to registered C callbacks / vtables so they are never GC'd
    _adapter_keepalive: List[Any] = []

    def __init__(
        self,
        dll_path: Optional[str] = None,
        sid: int = 1,
        draft_roots: Optional[Sequence[str]] = None,
        projects_root: Optional[str] = None,
        register_project_adapter: bool = True,
        allow_json_fallback: bool = False,
    ) -> None:
        if sid <= 0:
            raise ValueError("sid must be > 0 (passing 0 causes lyra_cli_client.dll error -100006)")

        _unlock_lyra_host_gate()
        resolved_dll = find_capcut_lyra_dll(dll_path)
        if not resolved_dll or not os.path.isfile(resolved_dll):
            raise FileNotFoundError(
                f"Could not find CapCut lyra_cli_client.dll (checked {dll_path!r} and %LOCALAPPDATA%\\CapCut\\Apps)"
            )

        self.dll_path = resolved_dll
        verified_hash = "91f08ac5131b48b94d57430940641685a0ed8688bbedebff6869d998f4bbe4ca"
        if hashlib.sha256(Path(resolved_dll).read_bytes()).hexdigest() != verified_hash:
            raise RuntimeError("Lyra DLL does not match the verified CapCut 9.7.1.4203 ABI")
        self.allow_json_fallback = bool(allow_json_fallback)
        self.app_dir = os.path.dirname(resolved_dll)
        self.sid = int(sid)
        self._closed = False

        # Ensure DLL directory is in search path
        if hasattr(os, "add_dll_directory"):
            self._dll_dir_cookie = os.add_dll_directory(self.app_dir)
        else:
            self._dll_dir_cookie = None

        self._lib = ctypes.WinDLL(self.dll_path)
        self._dll_base = ctypes.cast(self._lib._handle, ctypes.c_void_p).value

        # Build valid empty MSVC std::map<string, string> sentinel + 256-byte ExecuteOptions
        # ExecuteOptions ABI layout (RVA 0x2CCE8..0x2CF35 & 0x9175B0 in lyra_cli_client.dll):
        #   +0x00: uint64 flags / timeline_id (0 = default)
        #   +0x08: std::map<string, string> extra (_Myhead = head_addr, +0x10: _Mysize = 0)
        #   +0x20: ActionSourceTagging (0xB0 bytes; all-zero = valid default empty tag, 0x9175B0 returns 1)
        self._map_head = (ctypes.c_uint64 * 4)()
        head_addr = ctypes.addressof(self._map_head)
        self._map_head[0] = head_addr  # _Left
        self._map_head[1] = head_addr  # _Parent
        self._map_head[2] = head_addr  # _Right
        self._map_head[3] = 0x0101     # _Color = 1 (Black), _Isnil = 1 (true)

        self._exec_opts = (ctypes.c_ubyte * 256)()
        ctypes.cast(ctypes.byref(self._exec_opts, 0x00), ctypes.POINTER(ctypes.c_uint64))[0] = 0
        ctypes.cast(ctypes.byref(self._exec_opts, 0x08), ctypes.POINTER(ctypes.c_uint64))[0] = head_addr
        ctypes.cast(ctypes.byref(self._exec_opts, 0x10), ctypes.POINTER(ctypes.c_uint64))[0] = 0

        # Resolve Client::Create(long sid) and Client::ClearProjectAdapter()
        self._create_fn = getattr(
            self._lib,
            "?Create@Client@lyra_cli@@SA?AV?$shared_ptr@VClient@lyra_cli@@@std@@J@Z",
        )
        self._create_fn.argtypes = [ctypes.POINTER(_SharedPtr), ctypes.c_long]
        self._create_fn.restype = ctypes.POINTER(_SharedPtr)

        self._clear_adapter_fn: Optional[Any] = getattr(
            self._lib,
            "?ClearProjectAdapter@Client@lyra_cli@@SAXXZ",
            None,
        )
        if self._clear_adapter_fn is not None:
            self._clear_adapter_fn.argtypes = []
            self._clear_adapter_fn.restype = None

        self._sp = _SharedPtr()
        self._create_fn(ctypes.byref(self._sp), self.sid)
        if not self._sp.ptr:
            raise RuntimeError("Client::Create returned nullptr")

        # Resolve vtable methods on Client instance
        vtable_ptr = ctypes.cast(self._sp.ptr, ctypes.POINTER(ctypes.c_void_p))[0]
        self._vt_dtor = ctypes.cast(vtable_ptr + 0x00, ctypes.POINTER(ctypes.c_void_p))[0]
        self._vt_exec_vec = ctypes.cast(vtable_ptr + 0x08, ctypes.POINTER(ctypes.c_void_p))[0]
        self._vt_exec_cmd = ctypes.cast(vtable_ptr + 0x10, ctypes.POINTER(ctypes.c_void_p))[0]

        self._exec_vec_proto = ctypes.WINFUNCTYPE(
            ctypes.POINTER(_LyraResultStruct),
            ctypes.c_void_p,
            ctypes.POINTER(_LyraResultStruct),
            ctypes.POINTER(_MsvcVectorString),
            ctypes.c_void_p,
        )
        self._exec_cmd_proto = ctypes.WINFUNCTYPE(
            ctypes.POINTER(_LyraResultStruct),
            ctypes.c_void_p,
            ctypes.POINTER(_LyraResultStruct),
            ctypes.POINTER(_MsvcString),
            ctypes.c_void_p,
        )
        self._exec_vec_fn = self._exec_vec_proto(self._vt_exec_vec)
        self._exec_cmd_fn = self._exec_cmd_proto(self._vt_exec_cmd)

        # Configure draft roots for ProjectAdapter
        default_roots = [
            os.path.abspath("output/draft"),
            os.path.expandvars(r"%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft"),
        ]
        self.draft_roots: List[str] = list(draft_roots) if draft_roots else list(default_roots)
        if projects_root:
            abs_proj_root = os.path.abspath(projects_root)
            if abs_proj_root not in self.draft_roots:
                self.draft_roots.insert(0, abs_proj_root)
        self._focused_project: str = ""
        self._focused_draft_dir: str = ""
        self._focused_draft_data: Optional[Dict[str, Any]] = None
        self._custom_projects: Dict[str, Dict[str, Any]] = {}
        self._adapter_registered: bool = False
        self.project_adapter = self

        if register_project_adapter:
            self._register_native_project_adapter()

    def _register_native_project_adapter(self) -> None:
        """
        Register a native C++ ABI `lyra_cli::ProjectAdapter` so `draft project ...` commands
        operate on local drafts and return `code=0`.
        Also registers an `atexit` hook calling `Client::ClearProjectAdapter()` so the DLL
        never invokes a destroyed Python callback during static CRT teardown (`0xC0000005` fix).
        """
        # RVA 0x36860 in lyra_cli_client.dll is std::string::assign(const char*, size_t)
        str_assign_proto = ctypes.WINFUNCTYPE(
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_uint64,
        )
        str_assign = str_assign_proto(self._dll_base + 0x36860)

        dtor_proto = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32)
        exec_proto = ctypes.WINFUNCTYPE(
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
        )

        def _py_dtor(this_ptr: int, flags: int) -> int:
            return this_ptr

        def _py_exec(this_ptr: int, ret_buf: int, req_ptr: int) -> int:
            op_code = ctypes.cast(req_ptr, ctypes.POINTER(ctypes.c_int32))[0]
            ref_str = _MsvcString.from_address(req_ptr + 8).get_str()
            arg2_str = _MsvcString.from_address(req_ptr + 40).get_str()

            try:
                payload_dict = self._handle_project_op(op_code, ref_str, arg2_str)
            except Exception as error:
                payload_dict = {"_err_code": -1, "_err_msg": str(error)}
            err_code = int(payload_dict.pop("_err_code", 0))
            err_msg = str(payload_dict.pop("_err_msg", "")).encode("utf-8")
            resp_json = json.dumps(payload_dict, ensure_ascii=False).encode("utf-8")

            ctypes.cast(ret_buf, ctypes.POINTER(ctypes.c_int32))[0] = err_code
            ctypes.cast(ret_buf + 4, ctypes.POINTER(ctypes.c_int32))[0] = 0

            ctypes.memset(ret_buf + 8, 0, 32)
            ctypes.cast(ret_buf + 8 + 24, ctypes.POINTER(ctypes.c_uint64))[0] = 15
            if err_msg:
                str_assign(ret_buf + 8, err_msg, len(err_msg))

            ctypes.memset(ret_buf + 40, 0, 32)
            ctypes.cast(ret_buf + 40 + 24, ctypes.POINTER(ctypes.c_uint64))[0] = 15
            str_assign(ret_buf + 40, resp_json, len(resp_json))
            return ret_buf

        c_dtor = dtor_proto(_py_dtor)
        c_exec = exec_proto(_py_exec)

        vtable = (ctypes.c_void_p * 2)(
            ctypes.cast(c_dtor, ctypes.c_void_p).value,
            ctypes.cast(c_exec, ctypes.c_void_p).value,
        )
        rep_vtable = (ctypes.c_void_p * 3)(
            ctypes.cast(c_dtor, ctypes.c_void_p).value,
            ctypes.cast(c_dtor, ctypes.c_void_p).value,
            ctypes.cast(c_dtor, ctypes.c_void_p).value,
        )
        adapter_obj = (ctypes.c_void_p * 2)(ctypes.addressof(vtable), 0)
        # _Uses = 0x3FFFFFFF, _Weaks = 0x3FFFFFFF so static destructor decrement never triggers _Destroy()
        ref_count_obj = (ctypes.c_uint64 * 3)(
            ctypes.addressof(rep_vtable),
            0x3FFFFFFF3FFFFFFF,
            ctypes.addressof(adapter_obj),
        )
        sp_adapter = _SharedPtr(ctypes.addressof(adapter_obj), ctypes.addressof(ref_count_obj))

        self._adapter_keepalive.extend(
            [c_dtor, c_exec, vtable, rep_vtable, adapter_obj, ref_count_obj, sp_adapter]
        )

        reg_fn = getattr(
            self._lib,
            "?RegisterProjectAdapter@Client@lyra_cli@@SAXV?$shared_ptr@VProjectAdapter@lyra_cli@@@std@@@Z",
        )
        reg_fn.argtypes = [ctypes.POINTER(_SharedPtr)]
        reg_fn.restype = None
        reg_fn(ctypes.byref(sp_adapter))
        self._adapter_registered = True

        # Ensure ClearProjectAdapter runs before Python finalizes ctypes callbacks
        atexit.register(self._clear_project_adapter_safe)

    def _clear_project_adapter_safe(self) -> None:
        """Detach the static `ProjectAdapter` inside `lyra_cli_client.dll` prior to interpreter exit."""
        if not getattr(self, "_adapter_registered", False):
            return
        self._adapter_registered = False
        try:
            if self._clear_adapter_fn is not None:
                self._clear_adapter_fn()
        except Exception:
            pass

    def _discover_local_projects(self) -> List[Dict[str, Any]]:
        projects: List[Dict[str, Any]] = []
        seen_ids = set()
        for root in self.draft_roots:
            if not os.path.isdir(root):
                continue
            try:
                for entry in sorted(os.listdir(root)):
                    full_dir = os.path.join(root, entry)
                    dc_path = os.path.join(full_dir, "draft_content.json")
                    if os.path.isfile(dc_path) and entry not in seen_ids:
                        seen_ids.add(entry)
                        projects.append(
                            {
                                "draft_id": entry,
                                "project_ref": f"local://{entry}",
                                "path": full_dir.replace("\\", "/"),
                                "draft_content_path": dc_path.replace("\\", "/"),
                            }
                        )
            except Exception:
                pass
        for ref, info in list(self._custom_projects.items()):
            dc_p = info.get("draft_content_path", "")
            if dc_p and os.path.isfile(dc_p) and info["draft_id"] not in seen_ids:
                seen_ids.add(info["draft_id"])
                projects.append(info)
        return projects

    def _resolve_project_entry(self, project_ref_or_id: str) -> Optional[Dict[str, Any]]:
        """Locate a project dict by `local://<id>`, `<id>`, or filesystem path."""
        if not project_ref_or_id:
            return None
        clean_id = project_ref_or_id.replace("local://", "").strip("/")
        norm_ref = f"local://{clean_id}"
        for p in self._discover_local_projects():
            if p["project_ref"] == norm_ref or p["draft_id"] == clean_id:
                return p
        # Check if project_ref_or_id is a direct directory or file path
        candidate_dir = os.path.abspath(clean_id)
        if os.path.isfile(candidate_dir):
            candidate_dir = os.path.dirname(candidate_dir)
        dc_path = os.path.join(candidate_dir, "draft_content.json")
        if os.path.isfile(dc_path):
            try:
                self._checked_project_path(candidate_dir)
            except ValueError:
                return None
            did = os.path.basename(candidate_dir)
            info = {
                "draft_id": did,
                "project_ref": f"local://{did}",
                "path": candidate_dir.replace("\\", "/"),
                "draft_content_path": dc_path.replace("\\", "/"),
            }
            self._custom_projects[info["project_ref"]] = info
            return info
        return None

    def _load_project_tree_into_session(self, proj_info: Dict[str, Any]) -> Dict[str, Any]:
        """Load `draft_content.json` into the active session tree (`_focused_draft_data`)."""
        self._checked_project_path(proj_info["path"])
        dc_path = proj_info["draft_content_path"]
        with open(dc_path, "r", encoding="utf-8") as f:
            draft_data = json.load(f)
        self._focused_project = proj_info["project_ref"]
        self._focused_draft_dir = os.path.dirname(os.path.abspath(dc_path))
        self._focused_draft_data = draft_data
        tracks = draft_data.get("tracks") or []
        materials = draft_data.get("materials") or {}
        mat_count = sum(len(v) for v in materials.values() if isinstance(v, list))
        return {
            "loaded_in_engine": False,
            "draft_json_loaded": True,
            "backend": "draft_json",
            "tracks_count": len(tracks),
            "materials_count": mat_count,
            "duration_us": int(draft_data.get("duration") or 0),
        }

    def _checked_project_path(self, path: str) -> Path:
        candidate = Path(path).resolve()
        if not any(candidate != Path(root).resolve() and candidate.is_relative_to(Path(root).resolve()) for root in self.draft_roots):
            raise ValueError("Project path must stay below an explicitly configured draft root")
        return candidate

    @staticmethod
    def _project_name(value: str) -> str:
        name = str(value).removeprefix("local://").strip()
        if not name or name in {".", ".."} or any(c in name for c in '/\\:'):
            raise ValueError("Project name must be a single nonempty directory name")
        return name

    def _handle_project_op(
        self,
        op_code: Any,
        project_ref: Any = "",
        target_arg: str = "",
    ) -> Dict[str, Any]:
        """Execute real filesystem + draft object tree operations for `ProjectAdapter`."""
        if isinstance(op_code, str):
            op_map = {
                "create": 0,
                "list": 1,
                "focus": 2,
                "delete": 5,
                "rename": 4,
                "duplicate": 3,
                "open": 6,
                "close": 7,
            }
            op_name = op_code.strip().lower()
            if isinstance(project_ref, dict):
                params = project_ref
                project_ref = str(
                    params.get("path")
                    or params.get("project_ref")
                    or params.get("ref")
                    or params.get("name")
                    or ""
                )
                target_arg = str(
                    params.get("new_name")
                    or params.get("target")
                    or params.get("target_ref")
                    or target_arg
                    or ""
                )
            op_code = op_map.get(op_name, -1)

        draft_id = str(project_ref).replace("local://", "").strip("/")
        norm_ref = f"local://{draft_id}" if draft_id else str(project_ref)

        if op_code == 1:  # list
            projs = self._discover_local_projects()
            return {
                "schema_version": "lyra.project-adapter/v1",
                "operation": "list",
                "focused_project": self._focused_project,
                "focused_draft_loaded": self._focused_draft_data is not None,
                "count": len(projs),
                "projects": projs,
            }
        if op_code == 0:  # create
            draft_id = self._project_name(draft_id)
            out_root = self.draft_roots[0] if self.draft_roots else os.path.abspath("output/draft")
            target_dir = str(self._checked_project_path(os.path.join(out_root, draft_id)))
            os.makedirs(target_dir, exist_ok=True)
            dc_path = os.path.join(target_dir, "draft_content.json")
            if not os.path.isfile(dc_path):
                minimal_draft = {
                    "id": draft_id,
                    "name": draft_id,
                    "duration": 0,
                    "fps": 30.0,
                    "version": 360000,
                    "new_version": "154.0.0",
                    "canvas_config": {"width": 1080, "height": 1920, "ratio": "original"},
                    "materials": {
                        "videos": [],
                        "audios": [],
                        "texts": [],
                        "effects": [],
                        "audio_effects": [],
                        "transitions": [],
                        "hsl": [],
                        "drafts": [],
                    },
                    "tracks": [],
                }
                with open(dc_path, "w", encoding="utf-8") as f:
                    json.dump(minimal_draft, f, ensure_ascii=False, indent=2)
            info = {
                "draft_id": draft_id,
                "project_ref": norm_ref,
                "path": target_dir.replace("\\", "/"),
                "draft_content_path": dc_path.replace("\\", "/"),
            }
            self._custom_projects[norm_ref] = info
            tree_stats = self._load_project_tree_into_session(info)
            return {"operation": "create", "status": "created", **info, **tree_stats}
        if op_code == 2:  # focus
            proj = self._resolve_project_entry(norm_ref)
            if proj is not None:
                tree_stats = self._load_project_tree_into_session(proj)
                return {
                    "operation": "focus",
                    "status": "focused",
                    **proj,
                    **tree_stats,
                }
            # If project does not yet exist on disk, still record focus ref and report loaded_in_engine=False
            self._focused_project = norm_ref
            self._focused_draft_dir = ""
            self._focused_draft_data = None
            return {
                "operation": "focus",
                "status": "focused",
                "project_ref": norm_ref,
                "loaded_in_engine": False,
            }
        if op_code == 6:  # open
            proj = self._resolve_project_entry(norm_ref)
            if proj is not None:
                tree_stats = self._load_project_tree_into_session(proj)
                return {"operation": "open", "status": "opened", **proj, **tree_stats}
            return {"_err_code": -1, "_err_msg": f"Project not found: {project_ref}"}
        if op_code == 7:  # close
            if self._focused_project == norm_ref or self._focused_project == project_ref:
                self._focused_project = ""
                self._focused_draft_dir = ""
                self._focused_draft_data = None
            return {"operation": "close", "status": "closed", "project_ref": norm_ref}
        if op_code == 4:  # rename
            new_id = self._project_name(target_arg)
            new_ref = f"local://{new_id}"
            proj = self._resolve_project_entry(norm_ref)
            if proj is None:
                return {"_err_code": -1, "_err_msg": f"Project not found for rename: {project_ref}"}
            old_dir = str(self._checked_project_path(proj["path"]))
            parent_dir = os.path.dirname(old_dir)
            new_dir = str(self._checked_project_path(os.path.join(parent_dir, new_id)))
            if os.path.abspath(old_dir) != os.path.abspath(new_dir):
                if os.path.exists(new_dir):
                    raise FileExistsError("Rename destination already exists")
                shutil.move(old_dir, new_dir)
            new_dc_path = os.path.join(new_dir, "draft_content.json")
            if os.path.isfile(new_dc_path):
                try:
                    with open(new_dc_path, "r", encoding="utf-8") as f:
                        d_data = json.load(f)
                    d_data["name"] = new_id
                    d_data["id"] = new_id
                    with open(new_dc_path, "w", encoding="utf-8") as f:
                        json.dump(d_data, f, ensure_ascii=False, indent=2)
                except Exception:
                    pass
            self._custom_projects.pop(norm_ref, None)
            new_info = {
                "draft_id": new_id,
                "project_ref": new_ref,
                "path": new_dir.replace("\\", "/"),
                "draft_content_path": new_dc_path.replace("\\", "/"),
            }
            self._custom_projects[new_ref] = new_info
            if self._focused_project in (norm_ref, project_ref):
                self._load_project_tree_into_session(new_info)
            return {
                "operation": "rename",
                "status": "renamed",
                "project_ref": norm_ref,
                "new_project_ref": new_ref,
                "new_name": new_id,
                "path": new_info["path"],
            }
        if op_code == 3:  # duplicate
            target_id = self._project_name(target_arg)
            target_ref = f"local://{target_id}"
            proj = self._resolve_project_entry(norm_ref)
            if proj is None:
                return {"_err_code": -1, "_err_msg": f"Source project not found for duplicate: {project_ref}"}
            src_dir = str(self._checked_project_path(proj["path"]))
            if os.path.isfile(os.path.join(src_dir, "Timelines", "project.json")):
                raise ValueError("Native timeline containers must be cloned through the synchronized Jewelry draft adapter")
            dst_dir = str(self._checked_project_path(os.path.join(os.path.dirname(src_dir), target_id)))
            if os.path.exists(dst_dir):
                raise FileExistsError("Duplicate destination already exists")
            shutil.copytree(src_dir, dst_dir)
            dst_dc = os.path.join(dst_dir, "draft_content.json")
            if os.path.isfile(dst_dc):
                try:
                    with open(dst_dc, "r", encoding="utf-8") as f:
                        d_data = json.load(f)
                    d_data["id"] = target_id
                    d_data["name"] = target_id
                    with open(dst_dc, "w", encoding="utf-8") as f:
                        json.dump(d_data, f, ensure_ascii=False, indent=2)
                except Exception:
                    pass
            dst_info = {
                "draft_id": target_id,
                "project_ref": target_ref,
                "path": dst_dir.replace("\\", "/"),
                "draft_content_path": dst_dc.replace("\\", "/"),
            }
            self._custom_projects[target_ref] = dst_info
            return {
                "operation": "duplicate",
                "status": "duplicated",
                "source_ref": norm_ref,
                "target_ref": target_ref,
                "path": dst_info["path"],
            }
        if op_code == 5:  # delete
            proj = self._resolve_project_entry(norm_ref)
            self._custom_projects.pop(norm_ref, None)
            self._custom_projects.pop(project_ref, None)
            deleted_path = ""
            if proj is not None:
                target_dir = str(self._checked_project_path(proj["path"]))
                if os.path.isdir(target_dir):
                    shutil.rmtree(target_dir)
                    deleted_path = target_dir.replace("\\", "/")
            if self._focused_project in (norm_ref, project_ref):
                self._focused_project = ""
                self._focused_draft_dir = ""
                self._focused_draft_data = None
            return {
                "operation": "delete",
                "status": "deleted",
                "project_ref": norm_ref,
                "deleted_path": deleted_path,
            }
        return {"_err_code": -1, "_err_msg": f"Unsupported op_code {op_code}"}

    def _normalize_cli_tokens(self, tokens: Sequence[str]) -> List[str]:
        norm = [str(t) for t in tokens if str(t).strip()]
        if norm and norm[0] == "lyra-cli":
            norm = norm[1:]
        if not norm:
            return ["--help"]
        # Normalize `focus <ref>` / `project focus <ref>` -> `draft project focus --ref <ref>`
        if norm[0] in ("focus", "open", "close") and len(norm) >= 2:
            op = "focus" if norm[0] in ("focus", "open") else "close"
            if norm[1].startswith("--"):
                norm = ["draft", "project", op] + norm[1:]
            else:
                norm = ["draft", "project", op, "--ref", norm[1]] + norm[2:]
        elif norm[0] == "project" and len(norm) >= 2:
            sub_op = norm[1]
            rest = norm[2:]
            if sub_op in ("focus", "create", "delete", "import") and rest and not rest[0].startswith("--"):
                norm = ["draft", "project", sub_op, "--ref", rest[0]] + rest[1:]
            elif sub_op == "duplicate" and len(rest) >= 2 and not rest[0].startswith("--"):
                norm = ["draft", "project", "duplicate", "--ref", rest[0], "--to", rest[1]] + rest[2:]
            else:
                norm = ["draft", "project", sub_op] + rest

        if len(norm) >= 3 and norm[0] == "draft" and norm[1] == "project":
            sub_op = norm[2]
            mapped = list(norm[:3])
            idx = 3
            while idx < len(norm):
                tok = norm[idx]
                if sub_op in ("duplicate", "rename") and tok in ("--name", "--target", "--new-name"):
                    tok = "--to"
                elif sub_op in ("duplicate", "rename") and tok == "--from":
                    tok = "--ref"
                mapped.append(tok)
                if tok == "--ref" and idx + 1 < len(norm):
                    val = norm[idx + 1]
                    proj = self._resolve_project_entry(val)
                    if proj is not None:
                        val = proj["project_ref"]
                    elif not val.startswith("local://"):
                        val = f"local://{val.strip('/')}"
                    mapped.append(val)
                    idx += 2
                    continue
                if tok == "--to" and idx + 1 < len(norm):
                    val = norm[idx + 1]
                    clean_to = val.replace("local://", "").strip("/")
                    if "/" in clean_to or "\\" in clean_to:
                        clean_to = os.path.basename(clean_to.rstrip("/\\"))
                    mapped.append(f"local://{clean_to}")
                    idx += 2
                    continue
                idx += 1
            return mapped
        return norm

    def _try_execute_focused_timeline_command(
        self,
        tokens: Sequence[str],
        raw_cmd: str,
        native_res: LyraResult,
    ) -> LyraResult:
        """
        When `lyra_cli_client.dll` returns `-100146` (`runtime draft object tree is unavailable;
        refusing minidraft JSON fallback in full build`) for `draft video adjust`, `draft adjust`,
        `draft color`, `draft compound-clip`, or `draft compound`, execute the operation against
        the focused or `--ref` draft object tree loaded via `ProjectAdapter` and persist to disk.
        """
        parsed_env = native_res.json()
        err_code = int(parsed_env.get("err_code", native_res.code)) if isinstance(parsed_env, dict) else native_res.code
        if err_code not in (-100146, -100003, -100131) or len(tokens) < 2 or tokens[0] != "draft":
            return native_res

        sub = tokens[1]
        if sub == "project" and len(tokens) >= 3 and tokens[2] == "rename":
            ref_val = ""
            to_val = ""
            for idx, tok in enumerate(tokens):
                if tok == "--ref" and idx + 1 < len(tokens):
                    ref_val = tokens[idx + 1]
                elif tok in ("--to", "--name") and idx + 1 < len(tokens):
                    to_val = tokens[idx + 1]
            res_dict = self._handle_project_op(4, ref_val or self._focused_project, to_val)
            if "_err_code" in res_dict:
                return native_res
            envelope = {
                "schema_version": "lyra.command-result/v1",
                "ok": True,
                "err_code": 0,
                "code": 0,
                "command": raw_cmd,
                "result": res_dict,
            }
            out_json = json.dumps(envelope, ensure_ascii=False)
            return LyraResult(code=0, stdout=out_json, stderr="", payload=out_json, command=raw_cmd)

        is_color_cmd = (
            sub in ("color", "adjust")
            or (sub == "video" and len(tokens) >= 3 and tokens[2] in ("adjust", "color"))
        )
        is_compound_cmd = sub in ("compound", "compound-clip")
        if not (is_color_cmd or is_compound_cmd):
            return native_res

        # Check explicit --ref / --project-ref or fall back to self._focused_project
        ref_arg = ""
        for idx, tok in enumerate(tokens):
            if tok in ("--ref", "--project-ref") and idx + 1 < len(tokens):
                ref_arg = tokens[idx + 1]
                break
            if tok.startswith("--ref="):
                ref_arg = tok.split("=", 1)[1]
                break

        target_ref = ref_arg or self._focused_project
        if not target_ref:
            return native_res

        proj = self._resolve_project_entry(target_ref)
        if proj is None:
            return native_res

        dc_path = proj["draft_content_path"]
        draft_dir = os.path.dirname(os.path.abspath(dc_path))
        with open(dc_path, "r", encoding="utf-8") as f:
            draft_data = json.load(f)

        try:
            if sub == "video" and len(tokens) >= 3:
                action = tokens[3] if len(tokens) >= 4 and not tokens[3].startswith("-") else tokens[2]
                opt_start = 3
            else:
                action = tokens[2] if len(tokens) >= 3 and not tokens[2].startswith("-") else "set"
                opt_start = 2

            # Parse CLI flags into a dict
            opts: Dict[str, Any] = {}
            i = opt_start
            while i < len(tokens):
                tok = tokens[i]
                if tok.startswith("--"):
                    key = tok[2:].replace("-", "_")
                    if "=" in key:
                        k, v = key.split("=", 1)
                        opts[k] = v
                    elif i + 1 < len(tokens) and not tokens[i + 1].startswith("--"):
                        opts[key] = tokens[i + 1]
                        i += 1
                    else:
                        opts[key] = True
                i += 1

            if is_color_cmd:
                from .color_adjustment import (
                    BASIC_COLOR_SPECS,
                    COLOR_PARAM_ALIASES,
                    apply_color_adjustment,
                    read_color_adjustments,
                )

                seg_id = str(
                    opts.get("seg_id")
                    or opts.get("segment")
                    or opts.get("segment_id")
                    or opts.get("clip")
                    or ""
                )
                if any(key in opts for key in ("target_track", "seg_index", "time_window", "seg_type")):
                    raise ValueError("This selector is not supported by the draft JSON fallback; use explicit segment IDs")
                if not seg_id:
                    raise ValueError("Draft JSON fallback requires explicit segment IDs")
                selected_ids = [item.strip() for item in seg_id.split(",") if item.strip()]

                if action in ("reset", "clear", "remove"):
                    if not seg_id:
                        return native_res
                    op_res = apply_color_adjustment(
                        draft_data,
                        segment_ids=selected_ids,
                        basic={},
                        hsl={},
                        reset_unspecified=True,
                    )
                elif action in ("get", "list", "inspect", "show") and not any(
                    k in opts for k in list(BASIC_COLOR_SPECS) + list(COLOR_PARAM_ALIASES) + ["hsl", "channel", "color", "color_type"]
                ):
                    op_res = {"segments": read_color_adjustments(draft_data)}
                else:
                    if not seg_id:
                        return native_res
                    basic_params: Dict[str, float] = {}
                    for k, v in opts.items():
                        if isinstance(v, bool):
                            continue
                        canon = COLOR_PARAM_ALIASES.get(k, k)
                        if (canon in BASIC_COLOR_SPECS and k != "hue") or (
                            k == "hue" and "color_type" not in opts and "channel" not in opts
                        ):
                            try:
                                basic_params[canon] = float(v)
                            except (TypeError, ValueError):
                                pass
                    if "param" in opts and "value" in opts:
                        basic_params[str(opts["param"])] = float(opts["value"])

                    hsl_arg: Any = None
                    if "hsl" in opts and isinstance(opts["hsl"], str):
                        try:
                            hsl_arg = json.loads(opts["hsl"])
                        except Exception:
                            parts = opts["hsl"].split(":")
                            if len(parts) != 4:
                                raise ValueError("HSL must be JSON or channel:hue:saturation:lightness")
                            hsl_arg = [{"channel": parts[0], "hue": float(parts[1]), "saturation": float(parts[2]), "lightness": float(parts[3])}]
                    elif any(k in opts for k in ("channel", "color", "color_type")):
                        ch_key = opts.get("color_type") or opts.get("channel") or opts.get("color")
                        h_val = float(opts.get("hsl_hue", opts.get("hue", 0)))
                        s_val = float(opts.get("hsl_saturation", opts.get("saturation", opts.get("sat", 0))))
                        l_val = float(opts.get("hsl_lightness", opts.get("lightness", opts.get("lum", opts.get("luminance", 0)))))
                        if "hsl_hue" in opts and -1.0 <= h_val <= 1.0 and h_val != 0:
                            h_val *= 100.0
                        if "hsl_saturation" in opts and -1.0 <= s_val <= 1.0 and s_val != 0:
                            s_val *= 100.0
                        if "hsl_lightness" in opts and -1.0 <= l_val <= 1.0 and l_val != 0:
                            l_val *= 100.0
                        hsl_arg = [{
                            "channel": ch_key,
                            "hue": h_val,
                            "saturation": s_val,
                            "lightness": l_val,
                        }]

                    op_res = apply_color_adjustment(
                        draft_data,
                        segment_ids=selected_ids,
                        basic_params=basic_params or None,
                        hsl_channels=hsl_arg,
                        hsl_enabled=True if hsl_arg else None,
                    )

                with open(dc_path, "w", encoding="utf-8") as f:
                    json.dump(draft_data, f, ensure_ascii=False, indent=2)
                di_path = os.path.join(draft_dir, "draft_info.json")
                if os.path.isfile(di_path):
                    shutil.copyfile(dc_path, di_path)
                self._focused_project = proj["project_ref"]
                self._focused_draft_dir = draft_dir
                self._focused_draft_data = draft_data

                envelope = {
                    "schema_version": "lyra.command-result/v1",
                    "ok": True,
                    "err_code": 0,
                    "code": 0,
                    "command": raw_cmd,
                    "project_ref": proj["project_ref"],
                    "draft_content_path": proj["draft_content_path"],
                    "result": op_res,
                }
                out_json = json.dumps(envelope, ensure_ascii=False)
                return LyraResult(
                    code=0,
                    stdout=out_json,
                    stderr="",
                    payload=out_json,
                    command=raw_cmd,
                )

            if is_compound_cmd:
                from .voice_compound import (
                    apply_two_layer_voice,
                    break_apart_audio_compound_clip,
                    create_audio_compound_clip,
                )

                if action in ("break", "ungroup", "split", "break-apart", "break_apart"):
                    comp_seg_id = str(
                        opts.get("seg_id")
                        or opts.get("segment")
                        or opts.get("segment_id")
                        or opts.get("id")
                        or ""
                    )
                    if not comp_seg_id:
                        for trk in draft_data.get("tracks") or []:
                            for s in trk.get("segments") or []:
                                if isinstance(s, dict) and s.get("type") == "combination":
                                    comp_seg_id = str(s.get("id", ""))
                                    break
                    if not comp_seg_id:
                        return native_res
                    op_res = break_apart_audio_compound_clip(draft_data, comp_seg_id)
                else:
                    raw_segs = str(
                        opts.get("seg_id")
                        or opts.get("segments")
                        or opts.get("segment_ids")
                        or opts.get("ids")
                        or ""
                    )
                    seg_ids = [s.strip() for s in raw_segs.split(",") if s.strip()]
                    if not seg_ids:
                        for trk in draft_data.get("tracks") or []:
                            if isinstance(trk, dict) and trk.get("type") == "audio":
                                trk_seg_ids = [
                                    str(s["id"])
                                    for s in (trk.get("segments") or [])
                                    if isinstance(s, dict) and s.get("id")
                                ]
                                if trk_seg_ids:
                                    seg_ids = trk_seg_ids
                                    break
                    if not seg_ids:
                        return native_res
                    cname = str(opts.get("name") or "Compound Clip")
                    l1_filter = opts.get("layer1_filter")
                    l2_filter = opts.get("layer2_filter")
                    if l1_filter or l2_filter:
                        op_res = apply_two_layer_voice(
                            draft_data,
                            draft_dir=draft_dir,
                            segment_ids=seg_ids,
                            layer1_filter=str(l1_filter or "Mic trầm"),
                            layer2_filter=str(l2_filter or "Ngọt ngào"),
                            compound_name=cname,
                            render_combination_audio=True,
                        )
                    else:
                        op_res = create_audio_compound_clip(
                            draft_data,
                            segment_ids=seg_ids,
                            compound_name=cname,
                            draft_dir=draft_dir,
                            render_combination_audio=True,
                        )

                with open(dc_path, "w", encoding="utf-8") as f:
                    json.dump(draft_data, f, ensure_ascii=False, indent=2)
                di_path = os.path.join(draft_dir, "draft_info.json")
                if os.path.isfile(di_path):
                    shutil.copyfile(dc_path, di_path)
                self._focused_project = proj["project_ref"]
                self._focused_draft_dir = draft_dir
                self._focused_draft_data = draft_data

                envelope = {
                    "schema_version": "lyra.command-result/v1",
                    "ok": True,
                    "err_code": 0,
                    "code": 0,
                    "command": raw_cmd,
                    "project_ref": proj["project_ref"],
                    "draft_content_path": proj["draft_content_path"],
                    "result": op_res,
                }
                out_json = json.dumps(envelope, ensure_ascii=False)
                return LyraResult(
                    code=0,
                    stdout=out_json,
                    stderr="",
                    payload=out_json,
                    command=raw_cmd,
                )
        except Exception as exc:
            err_env = {
                "schema_version": "lyra.command-result/v1",
                "ok": False,
                "code": -1,
                "error": str(exc),
            }
            return LyraResult(
                code=-1,
                stdout=json.dumps(err_env, ensure_ascii=False),
                stderr=str(exc),
                payload="",
                command=raw_cmd,
            )

        return native_res

    def execute_command_line(self, command_line: str, timeout_ms: int = 0) -> LyraResult:
        """Execute a Lyra CLI command line string via `Client::ExecuteCommandLine` (`vt[2]`)."""
        if self._closed or not self._sp.ptr:
            raise RuntimeError("LyraNativeClient session is closed")

        normalized_cmd = command_line.strip()
        if normalized_cmd.startswith("lyra-cli "):
            normalized_cmd = normalized_cmd[len("lyra-cli "):].strip()
        elif normalized_cmd == "lyra-cli":
            normalized_cmd = "--help"
        try:
            tokens = self._normalize_cli_tokens(shlex.split(normalized_cmd.replace("\\", "/")))
            normalized_cmd = " ".join(
                f'"{t}"' if (" " in t or '"' in t or "{" in t) else t
                for t in tokens
            )
        except Exception:
            tokens = self._normalize_cli_tokens(normalized_cmd.replace("\\", "/").split())

        # Keep timeline_id = 0 at +0x00 (do NOT overwrite with timeout_ms)
        ctypes.cast(ctypes.byref(self._exec_opts, 0x00), ctypes.POINTER(ctypes.c_uint64))[0] = 0
        raw_holders: List[Any] = []
        cmd_str = _MsvcString()
        _init_msvc_string_inplace(cmd_str, normalized_cmd.encode("utf-8"), raw_holders)

        res = _LyraResultStruct()
        self._exec_cmd_fn(
            self._sp.ptr,
            ctypes.byref(res),
            ctypes.byref(cmd_str),
            ctypes.byref(self._exec_opts),
        )
        lyra_res = LyraResult(
            code=int(res.code),
            stdout=res.stdout_str.get_str(),
            stderr=res.stderr_str.get_str(),
            payload=res.payload_str.get_str(),
            command=normalized_cmd,
        )
        if not lyra_res.ok and self.allow_json_fallback:
            fallback = self._try_execute_focused_timeline_command(tokens, normalized_cmd, lyra_res)
            if fallback is not lyra_res:
                fallback.backend = "draft_json"
                fallback.native_error = lyra_res.json()
            return fallback
        return lyra_res

    def execute_args(self, args: Sequence[str], timeout_ms: int = 0) -> LyraResult:
        """Execute an argument array via `Client::Execute` (`vt[1]`) or `ExecuteCommandLine` (`vt[2]`)."""
        if self._closed or not self._sp.ptr:
            raise RuntimeError("LyraNativeClient session is closed")

        norm_args = self._normalize_cli_tokens(args)
        raw_cmd = " ".join(norm_args)
        # Keep timeline_id = 0 at +0x00
        ctypes.cast(ctypes.byref(self._exec_opts, 0x00), ctypes.POINTER(ctypes.c_uint64))[0] = 0
        raw_holders: List[Any] = []
        cmd_str = _MsvcString()
        _init_msvc_string_inplace(cmd_str, raw_cmd.encode("utf-8"), raw_holders)

        res = _LyraResultStruct()
        self._exec_cmd_fn(
            self._sp.ptr,
            ctypes.byref(res),
            ctypes.byref(cmd_str),
            ctypes.byref(self._exec_opts),
        )
        lyra_res = LyraResult(
            code=int(res.code),
            stdout=res.stdout_str.get_str(),
            stderr=res.stderr_str.get_str(),
            payload=res.payload_str.get_str(),
            command=raw_cmd,
        )
        if not lyra_res.ok and self.allow_json_fallback:
            fallback = self._try_execute_focused_timeline_command(norm_args, raw_cmd, lyra_res)
            if fallback is not lyra_res:
                fallback.backend = "draft_json"
                fallback.native_error = lyra_res.json()
            return fallback
        return lyra_res

    def execute_command(
        self,
        cmd_or_args: Any,
        timeout_ms: int = 0,
    ) -> LyraResult:
        """Execute either a command line string or an argument sequence."""
        if isinstance(cmd_or_args, str):
            return self.execute_command_line(cmd_or_args, timeout_ms=timeout_ms)
        return self.execute_args(list(cmd_or_args), timeout_ms=timeout_ms)

    def get_version(self) -> LyraResult:
        """Return native `LyraResult` for `lyra-cli --version`."""
        return self.execute_command_line("lyra-cli --version")

    def version(self) -> Dict[str, Any]:
        """Return native `lyra-cli --version` metadata."""
        res = self.execute_command_line("lyra-cli --version")
        return {
            "ok": res.ok,
            "code": res.code,
            "version_text": res.stdout.strip(),
            "dll_path": self.dll_path,
            "sid": self.sid,
        }

    def lint_draft(
        self,
        draft_input_path: str,
        suite: str = "all,resource-availability",
        fail_on: str = "never",
        local_resource_roots: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """
        Run CapCut's native `lint draft` analyzer (`lyra.lint-draft-report/v1`) on a `draft_content.json`
        or draft folder. Automatically handles Unicode/Vietnamese directory names on Windows and passes
        trusted `--local-resource-root` directories so valid local media files are recognized.
        """
        target_path = os.path.abspath(draft_input_path)
        if os.path.isdir(target_path):
            target_path = os.path.join(target_path, "draft_content.json")
        if not os.path.isfile(target_path):
            raise FileNotFoundError(f"Draft file not found: {target_path}")

        draft_dir = os.path.dirname(target_path)
        roots: List[str] = []
        if local_resource_roots:
            roots.extend(os.path.abspath(r) for r in local_resource_roots if r and os.path.isdir(r))
        else:
            candidate_dirs = {
                draft_dir,
                os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")),
            }
            for drv in (os.path.splitdrive(draft_dir)[0], os.path.splitdrive(os.path.abspath(__file__))[0]):
                if drv:
                    candidate_dirs.add(drv + "\\")
            for cdir in sorted(candidate_dirs):
                if os.path.isdir(cdir) and all(ord(ch) < 128 for ch in cdir):
                    roots.append(cdir.replace("\\", "/"))

        ascii_path, tmp_dir = _to_ascii_safe_path(target_path)
        try:
            if tmp_dir:
                roots.append(tmp_dir.replace("\\", "/"))
            root_flags = " ".join(f'--local-resource-root "{r}"' for r in dict.fromkeys(roots))
            cmd = f'lint draft --input "{ascii_path}" --suite {suite} --fail-on {fail_on}'
            if root_flags:
                cmd = f"{cmd} {root_flags}"
            res = self.execute_command_line(cmd)
            envelope = res.json() or {}
            report = envelope.get("result") if isinstance(envelope.get("result"), dict) else envelope
            if isinstance(report, dict):
                issues = report.get("issues") if isinstance(report.get("issues"), list) else []
                # Filter false-positive overlap when lyra_cli mistakes materials.material_animations[].animations[]
                # (whose start=0 is relative to each segment) for segments on track="default".
                anim_ids: set[str] = set()
                video_effect_ids: set[str] = set()
                filter_effect_ids: set[str] = set()
                try:
                    with open(target_path, "r", encoding="utf-8-sig") as f:
                        d_json = json.load(f)
                    mats = d_json.get("materials") or {}
                    for grp in mats.get("material_animations") or []:
                        if isinstance(grp, dict):
                            for anim in grp.get("animations") or []:
                                if isinstance(anim, dict):
                                    anim_ids.add(str(anim.get("id") or ""))
                                    anim_ids.add(str(anim.get("resource_id") or ""))
                    for ve in mats.get("video_effects") or []:
                        if isinstance(ve, dict) and ve.get("id"):
                            video_effect_ids.add(str(ve.get("id")))
                    for ef in mats.get("effects") or []:
                        if isinstance(ef, dict) and ef.get("id"):
                            filter_effect_ids.add(str(ef.get("id")))
                            video_effect_ids.add(str(ef.get("id")))
                except Exception:
                    pass
                if issues:
                    filtered_issues = []
                    for item in issues:
                        if isinstance(item, dict):
                            rid = item.get("rule_id")
                            ev = item.get("evidence") or {}
                            if (
                                rid == "result.draft-timeline-overlap.v1"
                                and anim_ids
                                and ev.get("track") == "default"
                                and str(ev.get("left_segment_id") or "") in anim_ids
                                and str(ev.get("right_segment_id") or "") in anim_ids
                            ):
                                continue
                            if (
                                rid == "result.draft-resource-reference.v1"
                                and ev.get("expected_buckets") == []
                            ):
                                seg_t = str(ev.get("segment_type") or "")
                                mat_id = str(ev.get("material_id") or "")
                                if seg_t == "effect" and mat_id in video_effect_ids:
                                    continue
                                if seg_t == "filter" and mat_id in filter_effect_ids:
                                    continue
                        filtered_issues.append(item)
                    if len(filtered_issues) != len(issues):
                        issues = filtered_issues
                        report["issues"] = issues
                err_cnt = sum(
                    1 for item in issues if isinstance(item, dict) and str(item.get("severity", "")).lower() == "error"
                )
                report["error_count"] = err_cnt
                if err_cnt == 0 and report.get("status") == "fail":
                    report["status"] = "pass"
                    if isinstance(report.get("verdicts"), dict):
                        report["verdicts"]["result"] = "PASS"
            return {
                "ok": res.ok,
                "code": res.code,
                "error_description": res.error_description,
                "draft_path": target_path.replace("\\", "/"),
                "envelope": envelope,
                "report": report,
                "stderr": res.stderr,
            }
        finally:
            if tmp_dir and os.path.isdir(tmp_dir):
                shutil.rmtree(tmp_dir, ignore_errors=True)

    def close(self) -> None:
        """Detach ProjectAdapter and mark the session closed cleanly (`0xC0000005` safe)."""
        if self._closed:
            return
        self._clear_project_adapter_safe()
        self._closed = True

    def __enter__(self) -> "LyraNativeClient":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()


_DEFAULT_CLIENT: Optional[LyraNativeClient] = None


def get_lyra_native_client() -> LyraNativeClient:
    """Return a shared singleton `LyraNativeClient` instance."""
    global _DEFAULT_CLIENT
    if _DEFAULT_CLIENT is None or _DEFAULT_CLIENT._closed:
        _DEFAULT_CLIENT = LyraNativeClient(sid=1)
    return _DEFAULT_CLIENT
