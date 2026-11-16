from __future__ import annotations

import argparse
import json
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from .content_proxy import content_route, proxy_content
    from .editor_shell import policy as editor_policy
else:
    from content_proxy import content_route, proxy_content
    from editor_shell import policy as editor_policy

PUBLIC_FILES = frozenset(
    {
        "index.html",
        "editor.html",
        "editor_web.js",
        "editor_web.css",
        "app.js",
        "styles.css",
        "config.json",
        "prompts.json",
        "logo.png",
        "neko.js",
        "studio_neko.js",
        "studio_neko.css",
        "neko_LICENSE.txt",
        "neko_GPL-3.0.txt",
    }
)
ROOT = Path(__file__).resolve().parent
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self' http://127.0.0.1:8784; base-uri 'none'; frame-ancestors 'none'; "
    "form-action 'none'; object-src 'none'"
)


class PortalHandler(BaseHTTPRequestHandler):
    def valid_host(self):
        if len(self.headers.get_all("Host", [])) != 1 or self.headers.get(
            "Host"
        ) not in {
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        }:
            self.send_error(403)
            return False
        return True

    def do_GET(self):
        if not self.valid_host():
            return
        path = urlsplit(self.path).path
        if content_route("GET", path):
            proxy_content(self)
            return
        if path == "/healthz":
            body = json.dumps({"ok": True, "application": "SunnyTool Portal"}).encode()
            content_type = "application/json"
        else:
            name = (
                path.removeprefix("/sunnytool/")
                if path.startswith("/sunnytool/")
                else path.lstrip("/")
            )
            if path in {"/editor", "/editor/", "/sunnytool", "/sunnytool/"}:
                name = "editor.html"
            asset = (ROOT / name).resolve()
            editor_asset = (
                name.startswith("editor-assets/")
                and asset.is_relative_to((ROOT / "editor-assets").resolve())
                and asset.suffix in {".css", ".png", ".svg", ".woff", ".woff2", ".ttf"}
            )
            if (name not in PUBLIC_FILES and not editor_asset) or not asset.is_file():
                self.send_error(404)
                return
            body = asset.read_bytes()
            content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
        editor_document = content_type == "text/html" and asset.name == "editor.html"
        self.send_response(200)
        self.send_header(
            "Content-Type",
            content_type
            + (
                "; charset=utf-8"
                if content_type.startswith(
                    ("text/", "application/json", "application/javascript")
                )
                else ""
            ),
        )
        self.send_header("Content-Length", str(len(body)))
        self.send_header(
            "Cache-Control",
            "no-store" if content_type == "application/json" else "no-cache",
        )
        self.send_header(
            "Content-Security-Policy",
            editor_policy(body.decode("utf-8")) if editor_document else CSP,
        )
        self.send_header(
            "Permissions-Policy",
            'loopback-network=(self "http://127.0.0.1:8782" "http://127.0.0.1:8784")',
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Referrer-Policy", "origin" if editor_document else "no-referrer"
        )
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if not self.valid_host():
            return
        if not content_route("POST", urlsplit(self.path).path):
            self.send_error(404)
            return
        proxy_content(self)

    def do_HEAD(self):
        self.send_response(405)
        self.send_header("Allow", "GET")
        self.end_headers()

    def log_message(self, format, *args):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8790")))
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), PortalHandler)
    print(f"SunnyTool Portal: http://{args.host}:{server.server_port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
