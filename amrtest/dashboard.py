"""Serve a read-only local simulation workbench at http://127.0.0.1:8765."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .__main__ import DEFAULT, load
from .engine import simulate
from .fleet import exercise
from .recovery import reconcile
from .report import result
from .wire import HOST, loopback


def experiment(data):
    case = data["case"]
    bug = data.get("bug", "none")
    mode = data.get("mode", "memory")
    if mode not in ("memory", "loopback"):
        raise ValueError("Invalid mode")
    rows = (loopback if mode == "loopback" else simulate)(case, bug)
    return {"schema": 1, "mode": mode, "bug": bug, "results": [result(case, rows)],
            "recovery": reconcile(case, rows, data.get("decision", "hold"))}


class Dashboard(BaseHTTPRequestHandler):
    def allowed(self):
        port = self.server.server_port
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        return host in (f"{HOST}:{port}", f"localhost:{port}") and origin in (None, "http://" + host)

    def answer(self, body, mime="application/json", code=200):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        path = urlsplit(self.path).path
        if path == "/":
            self.answer(Path(__file__).with_name("dashboard.html").read_bytes(), "text/html")
        elif path == "/cases":
            self.answer({"cases": load(DEFAULT), "fleet": exercise()})
        else:
            self.send_error(404)

    def do_POST(self):
        if not self.allowed() or self.path != "/run" or self.headers.get_content_type() != "application/json":
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 4096:
                raise ValueError("Invalid request size")
            data = json.loads(self.rfile.read(size))
            self.answer(experiment(data))
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            self.answer({"error": "Check scenario settings and numeric ranges."}, code=400)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=8765)
    opts = cli.parse_args()
    with ThreadingHTTPServer((HOST, opts.port), Dashboard) as server:
        print(f"http://{HOST}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
