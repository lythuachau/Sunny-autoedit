"""
core/file_server.py
HTTP file-server nội bộ cho AutoCapSync Pro.

Lý do tồn tại: capcut-mate CHỈ tải media qua URL http/https (schema chặn path
local). Vì vậy trước khi gọi add_images/add_audios, ta bật 1 server tĩnh nhỏ
phục vụ đúng các thư mục chứa ảnh + audio, rồi map path local -> URL http.

Server chạy trên thread daemon, tự chọn cổng trống nếu port=0.
"""
from __future__ import annotations

import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote

LogFn = Callable[[str], None]


class _RootHandler(SimpleHTTPRequestHandler):
    """Handler phục vụ file theo 1 thư mục gốc, tắt log ra stdout."""

    # server_root được gán động khi tạo server
    server_root: str = "."

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=self.server_root, **kwargs)

    def log_message(self, *args) -> None:  # noqa: D401 - tắt log mặc định
        """Không in log request ra console (tránh nhiễu)."""
        return


class LocalFileServer:
    """
    Phục vụ 1 thư mục gốc chung qua HTTP.
    Mọi file cần đưa cho backend phải nằm trong (hoặc dưới) thư mục gốc này.
    """

    def __init__(
        self,
        root_dir: str,
        host: str = "127.0.0.1",
        port: int = 0,
        log: Optional[LogFn] = None,
    ):
        self.root = Path(root_dir).resolve()
        self.host = host
        self.port = port
        self.log = log or (lambda msg: None)
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        """Khởi động server trên thread nền."""
        if self._server is not None:
            return

        root_str = str(self.root)

        # Tạo subclass gắn sẵn thư mục gốc (mỗi server 1 root riêng)
        handler = type("BoundHandler", (_RootHandler,), {"server_root": root_str})

        self._server = ThreadingHTTPServer((self.host, self.port), handler)
        self.port = self._server.server_address[1]  # cổng thực tế OS cấp
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        self.log(f"[HTTP] File-server chạy tại {self.base_url} (root: {self.root})")

    def stop(self) -> None:
        """Tắt server (gọi khi pipeline kết thúc)."""
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
            self.log("[HTTP] Đã tắt file-server.")

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def url_for(self, file_path: str) -> str:
        """
        Đổi 1 đường dẫn local (nằm dưới root) thành URL http tương ứng.
        Ném ValueError nếu file nằm ngoài thư mục gốc.
        """
        target = Path(file_path).resolve()
        try:
            rel = target.relative_to(self.root)
        except ValueError as exc:
            raise ValueError(
                f"File {target} không nằm trong thư mục phục vụ {self.root}"
            ) from exc
        # quote từng phần path, giữ dấu '/'
        rel_url = "/".join(quote(part) for part in rel.parts)
        return f"{self.base_url}/{rel_url}"

    # Cho phép dùng theo context manager: with LocalFileServer(...) as fs:
    def __enter__(self) -> "LocalFileServer":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()
