from __future__ import annotations

import importlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tests.unit._helpers import REPO_ROOT


class TestM2CleanupAndSelfCheck(unittest.TestCase):
    def test_dead_modules_deleted_and_unreferenced(self) -> None:
        dead_paths = (
            REPO_ROOT / "core" / "jewelry" / "broll_cluster.py",
            REPO_ROOT / "core" / "jewelry" / "broll_composition.py",
            REPO_ROOT / "core" / "jewelry" / "scene_library.py",
            REPO_ROOT / "core" / "jewelry" / "t11_replay.py",
            REPO_ROOT / "ui" / "t11_replay.html",
            REPO_ROOT / "ui" / "t11_replay.js",
        )
        for p in dead_paths:
            self.assertFalse(p.exists(), f"Dead file still exists: {p}")

        web_studio_src = (REPO_ROOT / "core" / "jewelry" / "web_studio.py").read_text(encoding="utf-8")
        self.assertNotIn("t11_replay", web_studio_src)
        self.assertNotIn("/editor/t11", web_studio_src)

    def test_keep_list_modules_present_and_importable(self) -> None:
        keep_modules = (
            "draft_ai_agent.sfx_selector",
            "core.jewelry.capcut_workbench",
            "core.jewelry.ai_connections",
        )
        for mod_name in keep_modules:
            mod = importlib.import_module(mod_name)
            self.assertIsNotNone(mod)

    def test_timeline_http_routes_intact_after_t11_removal(self) -> None:
        from email.message import Message
        from core.jewelry.timeline_http import handle_timeline

        with tempfile.TemporaryDirectory(prefix="unit_tl_") as tmp:
            studio = SimpleNamespace(
                store_root=Path(tmp),
                instance="inst_test",
                mode="editor-local",
                draft_revisions=None,
                actual_port=8795,
            )
            hdrs = Message()
            hdrs["Host"] = "127.0.0.1:8795"
            wbuf = io.BytesIO()
            captured = {}

            def send_response(code: int) -> None:
                captured["code"] = code

            handler = SimpleNamespace(
                path="/api/editor/timeline/status",
                command="GET",
                headers=hdrs,
                client_address=("127.0.0.1", 55555),
                connection=SimpleNamespace(getsockname=lambda: ("127.0.0.1", 8795)),
                wfile=wbuf,
                send_response=send_response,
                send_header=lambda *a: None,
                end_headers=lambda: None,
            )
            handled = handle_timeline(studio, handler)
            self.assertTrue(handled)
            self.assertEqual(captured["code"], 200)
            payload = json.loads(wbuf.getvalue().decode("utf-8"))
            self.assertTrue(payload["ok"])

    def test_sunny_workstation_self_check(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-m", "sunny_workstation.agent", "--self-check"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data.get("ok"))
        self.assertEqual(data.get("protocol"), 1)
