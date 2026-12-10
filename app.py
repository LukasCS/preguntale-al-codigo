"""Web page and JSON API. Standard library server, no framework.

    python app.py [--port 8000] [--index index]

Open http://127.0.0.1:8000 and ask a question.
API: GET /api/preguntar?q=...
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from preguntale.engine import Codigo

ROOT = Path(__file__).resolve().parent
PAGE = (ROOT / "web" / "index.html").read_bytes()


def make_handler(codigo: Codigo):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path in ("/", "/index.html"):
                return self._send(200, PAGE, "text/html; charset=utf-8")
            if url.path == "/api/preguntar":
                q = (parse_qs(url.query).get("q") or [""])[0].strip()[:500]
                if not q:
                    return self._send(400, b'{"error":"falta q"}', "application/json")
                body = json.dumps(codigo.answer(q), ensure_ascii=False).encode("utf-8")
                return self._send(200, body, "application/json; charset=utf-8")
            if url.path == "/api/info":
                body = json.dumps({"articulos": len(codigo.articles), **codigo.meta}, ensure_ascii=False).encode("utf-8")
                return self._send(200, body, "application/json; charset=utf-8")
            self._send(404, b"not found", "text/plain")

        def log_message(self, *args):
            pass

    return Handler


def serve(index_dir: Path, port: int, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(Codigo(index_dir)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--index", default=str(ROOT / "index"))
    a = ap.parse_args()
    srv = serve(Path(a.index), a.port)
    print(f"http://127.0.0.1:{a.port}")
    srv.serve_forever()
