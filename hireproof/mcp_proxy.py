"""A local proxy so a browser page can talk to the hirist MCP.

Why this exists: the MCP server is a third party. A page served from GitHub Pages
cannot read its response unless that server sends CORS headers, and it almost
certainly does not. So the page offers two routes: a direct call, which works only
if the server allows cross-origin requests, and this proxy, which runs on the
candidate's own machine, adds the CORS headers, and forwards the request with the
token the page sent.

The token is never stored here. It arrives in the Authorization header of the
request, is used for exactly one upstream call, and is not logged: the handler
logs the method and the path, never the headers or the body.
"""

import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_MCP_URL = "https://www.hirist.com/hiristTechground/mcp"
DOCS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".json": "application/json",
                 ".png": "image/png", ".css": "text/css", ".js": "text/javascript"}


class Handler(BaseHTTPRequestHandler):
    server_version = "hireproof-proxy"

    def log_message(self, fmt, *args):
        # Deliberately narrow: method and path only. No headers, no body, no token.
        print(f"{self.command} {self.path.split('?')[0]}")

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, MCP-Protocol-Version, Mcp-Session-Id")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self):
        if not self.path.startswith("/mcp"):
            self.send_error(404, "only /mcp is proxied")
            return
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        upstream = self.server.mcp_url
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": self.headers.get("MCP-Protocol-Version", "2025-06-18"),
        }
        token = self.headers.get("Authorization")
        if token:
            headers["Authorization"] = token
        session = self.headers.get("Mcp-Session-Id")
        if session:
            headers["Mcp-Session-Id"] = session
        req = urllib.request.Request(upstream, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                payload = resp.read()
                ctype = resp.headers.get("Content-Type", "application/json")
                sid = resp.headers.get("Mcp-Session-Id")
                self.send_response(resp.status)
                self.send_header("Content-Type", ctype)
                if sid:
                    self.send_header("Mcp-Session-Id", sid)
        except urllib.error.HTTPError as exc:
            payload = exc.read() or json.dumps({"error": f"upstream HTTP {exc.code}"}).encode()
            self.send_response(exc.code)
            self.send_header("Content-Type", "application/json")
        except Exception as exc:
            payload = json.dumps({"error": f"proxy could not reach the MCP: {exc}"}).encode()
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
        self._cors()
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        rel = self.path.split("?")[0].lstrip("/") or "live.html"
        path = os.path.normpath(os.path.join(DOCS_DIR, rel))
        if not path.startswith(DOCS_DIR) or not os.path.isfile(path):
            self.send_error(404, "not found")
            return
        with open(path, "rb") as f:
            payload = f.read()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(os.path.splitext(path)[1], "application/octet-stream"))
        self.send_header("Content-Length", str(len(payload)))
        self._cors()
        self.end_headers()
        self.wfile.write(payload)


def serve(port=8765, mcp_url=None):
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.mcp_url = mcp_url or os.environ.get("HIRIST_MCP_URL") or DEFAULT_MCP_URL
    print(f"serving docs/ at http://127.0.0.1:{port}/live.html and proxying /mcp to {httpd.mcp_url}")
    print("the token stays in the page and in this process's memory; nothing is written to disk")
    httpd.serve_forever()
