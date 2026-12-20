"""Phục vụ bản build frontend (frontend/dist) kèm proxy /api và /uploads tới backend.

Dùng khi không muốn chạy Vite dev server, hoặc để xem nhanh bản production build:
    .venv\\Scripts\\python.exe scripts\\serve_frontend.py --port 5173 --backend http://127.0.0.1:8000

Sau đó mở http://127.0.0.1:5173
"""
from __future__ import annotations

import argparse
import mimetypes
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"
PROXY_PREFIXES = ("/api", "/uploads")


class Handler(BaseHTTPRequestHandler):
    backend = "http://127.0.0.1:8000"
    dist = DIST

    def log_message(self, fmt, *args):  # noqa: A003 - gọn log
        print(f"[{self.address_string()}] {fmt % args}")

    def _proxy(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        req = urllib.request.Request(self.backend + self.path, data=body, method=self.command)
        for header in ("Content-Type", "Authorization", "Accept"):
            if self.headers.get(header):
                req.add_header(header, self.headers[header])
        try:
            with urllib.request.urlopen(req, timeout=600) as resp:
                data = resp.read()
                self.send_response(resp.status)
                self.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        except urllib.error.HTTPError as exc:
            data = exc.read()
            self.send_response(exc.code)
            self.send_header("Content-Type", exc.headers.get("Content-Type", "application/json"))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except urllib.error.URLError as exc:
            data = f'{{"detail": "Không kết nối được backend: {exc.reason}"}}'.encode()
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    def _serve_file(self, path: Path) -> None:
        data = path.read_bytes()
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix == ".js":
            ctype = "text/javascript"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _handle(self) -> None:
        if self.path.startswith(PROXY_PREFIXES):
            return self._proxy()
        clean = self.path.split("?")[0]
        target = (self.dist / clean.lstrip("/")).resolve()
        try:
            target.relative_to(self.dist.resolve())
        except ValueError:
            self.send_error(403)
            return
        if clean == "/" or not target.exists() or target.is_dir():
            index = self.dist / "index.html"
            if index.exists():
                return self._serve_file(index)
            self.send_error(404, "Chưa build frontend: chạy npm run build trong thư mục frontend")
            return
        self._serve_file(target)

    do_GET = _handle
    do_POST = _handle
    do_PUT = _handle
    do_DELETE = _handle
    do_PATCH = _handle


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5173)
    parser.add_argument("--backend", default="http://127.0.0.1:8000")
    parser.add_argument("--dist", default=str(DIST))
    args = parser.parse_args()
    Handler.backend = args.backend.rstrip("/")
    Handler.dist = Path(args.dist)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"SmartSpend frontend: http://127.0.0.1:{args.port}  →  backend {Handler.backend}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
