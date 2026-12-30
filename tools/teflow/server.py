"""Small, opt-in loopback viewer. One fixed profile per process. No file server."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
import threading
import time
import webbrowser

from .monitor import QueryError, snapshot


def create(profile, port=0, collect=snapshot):
    from ..research_lab.site import build, render_html
    data = build()
    data["liveJobs"] = {"interval": profile["refresh_seconds"]}
    page = render_html(data, live=True).encode("utf-8")
    route = "/" + secrets.token_urlsafe(24) + "/"
    gate = threading.Lock()
    last = 0.0

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # The path grants access to this one read-only view.

        def reply(self, status, body=b"", kind="text/plain"):
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Security-Policy", "frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") == host and self.path == route:
                return self.reply(200, page, "text/html")
            self.reply(404)

        def do_POST(self):
            nonlocal last
            if (self.path != route + "jobs" or self.headers.get("Host") != host
                    or self.headers.get("Origin") != "http://" + host
                    or self.headers.get("X-Workbench-Read") != "jobs"
                    or self.headers.get("Content-Length", "0") != "0"
                    or "Transfer-Encoding" in self.headers):
                return self.reply(403)
            if not gate.acquire(blocking=False):
                return self.reply(409)
            try:
                if time.monotonic() - last < 2:
                    return self.reply(429)
                last = time.monotonic()
                try:
                    result = collect(profile)
                    self.reply(200, json.dumps(result, ensure_ascii=False, allow_nan=False).encode(), "application/json")
                except QueryError as exc:
                    self.reply(502, str(exc).encode())
                except (OSError, ValueError, KeyError, TypeError):
                    self.reply(502, b"Invalid response. Check the CLI snapshot.")
            finally:
                gate.release()

    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    host = "127.0.0.1:" + str(httpd.server_port)
    return httpd, "http://" + host + route


def serve(profile, port=0, launch=False):
    httpd, url = create(profile, port)
    with httpd:
        print("Read-only local workbench. Keep the URL private. Ctrl+C stops the service.", flush=True)
        print(url + "#jobs", flush=True)
        if launch:
            webbrowser.open(url + "#jobs")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
