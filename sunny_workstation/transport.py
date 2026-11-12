from __future__ import annotations

import http.client
import json
import ssl
from pathlib import Path
from urllib.parse import urlsplit


class Transport:
    def __init__(self, config: dict, token: str = ""):
        address = urlsplit(config["server_url"])
        if (
            address.scheme != "https"
            or not address.hostname
            or address.path not in ("", "/")
            or address.username
            or address.password
            or address.query
            or address.fragment
        ):
            raise ValueError("Máy trạm yêu cầu địa chỉ HTTPS của Editor.")
        self.address = address
        self.token = token
        self.context = ssl.create_default_context(cadata=config["server_certificate"])
        self.context.check_hostname = False

    def connection(self):
        return http.client.HTTPSConnection(
            self.address.hostname,
            self.address.port or 443,
            context=self.context,
            timeout=180,
        )

    def headers(self):
        return {"Authorization": "Bearer " + self.token} if self.token else {}

    @staticmethod
    def result(response):
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise ValueError("Phản hồi máy chủ vượt giới hạn.")
        result = json.loads(body)
        if response.status >= 400 or not result.get("ok"):
            raise ValueError(result.get("error", "Kết nối máy chủ chưa hoàn tất."))
        return result

    def post(self, path: str, data: dict):
        connection = self.connection()
        try:
            connection.request(
                "POST",
                path,
                json.dumps(data).encode(),
                self.headers() | {"Content-Type": "application/json"},
            )
            return self.result(connection.getresponse())
        finally:
            connection.close()

    def download(self, path: str, target: Path, *, maximum=8 * 1024**3, progress=None):
        connection = self.connection()
        try:
            connection.request("GET", path, headers=self.headers())
            response = connection.getresponse()
            if response.status != 200:
                return self.result(response)
            size = int(response.getheader("Content-Length", "0"))
            if not 0 < size <= maximum:
                raise ValueError("Dung lượng tải xuống không hợp lệ.")
            count = 0
            with target.open("xb") as out:
                while chunk := response.read(1024**2):
                    count += len(chunk)
                    if count > size:
                        raise ValueError("Gói tải xuống vượt dung lượng công bố.")
                    out.write(chunk)
                    if progress:
                        progress(count, size)
            if count != size:
                raise ValueError("Kết nối bị ngắt; gói tải chưa hoàn tất.")
        except Exception:
            target.unlink(missing_ok=True)
            raise
        finally:
            connection.close()

    def upload(self, path: str, source: Path, *, progress=None):
        size = source.stat().st_size
        if not 0 < size <= 8 * 1024**3:
            raise ValueError("Gói draft tối đa 8 GB.")
        connection = self.connection()
        try:
            connection.putrequest("POST", path)
            for key, value in (
                self.headers()
                | {"Content-Length": str(size), "Content-Type": "application/zip"}
            ).items():
                connection.putheader(key, value)
            connection.endheaders()
            with source.open("rb") as stream:
                sent = 0
                while chunk := stream.read(1024**2):
                    connection.send(chunk)
                    sent += len(chunk)
                    if progress:
                        progress(sent, size)
            return self.result(connection.getresponse())
        finally:
            connection.close()
