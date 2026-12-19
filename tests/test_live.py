import json
import os
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

from hireproof import mcp_proxy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "live.html")


class TestLivePage(unittest.TestCase):
    def setUp(self):
        self.html = open(PAGE, encoding="utf-8").read()

    def test_page_is_self_contained(self):
        self.assertNotRegex(self.html, r'<script[^>]+src="http')
        self.assertIn("search_jobs", self.html)

    def test_token_is_never_persisted(self):
        for bad in ("localStorage", "sessionStorage", "document.cookie", "indexedDB"):
            self.assertNotIn(bad, self.html, f"the page must not persist the key, found {bad}")

    def test_token_field_is_masked_and_not_autocompleted(self):
        self.assertIn('type="password"', self.html)
        self.assertIn('autocomplete="off"', self.html)

    def test_page_offers_the_proxy_fallback(self):
        self.assertIn("mcp-proxy", self.html)
        self.assertIn("127.0.0.1:8765", self.html)

    def test_page_calls_initialize_then_tools(self):
        for call in ("initialize", "notifications/initialized", "tools/list", "tools/call"):
            self.assertIn(call, self.html)

    def test_index_links_to_the_live_page(self):
        index = open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8").read()
        self.assertIn("live.html", index)


class TestProxy(unittest.TestCase):
    def setUp(self):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), mcp_proxy.Handler)
        self.httpd.mcp_url = "https://example.test/mcp"
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def test_serves_the_page_with_cors(self):
        with urllib.request.urlopen(self.url("/live.html")) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers["Access-Control-Allow-Origin"], "*")
            self.assertIn(b"search_jobs", resp.read())

    def test_unknown_path_is_404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(self.url("/nope.html"))
        self.assertEqual(ctx.exception.code, 404)

    def test_options_preflight(self):
        req = urllib.request.Request(self.url("/mcp"), method="OPTIONS")
        with urllib.request.urlopen(req) as resp:
            self.assertEqual(resp.status, 204)
            self.assertIn("Authorization", resp.headers["Access-Control-Allow-Headers"])

    def test_post_forwards_and_returns_upstream_body(self):
        upstream = mock.MagicMock()
        upstream.status = 200
        upstream.headers = {"Content-Type": "application/json", "Mcp-Session-Id": "s1"}
        upstream.read = lambda: b'{"jsonrpc":"2.0","id":1,"result":{"ok":true}}'
        upstream.__enter__ = lambda s: upstream
        upstream.__exit__ = lambda *a: False
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["headers"] = dict(req.headers)
            captured["body"] = req.data
            return upstream

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            req = urllib.request.Request(self.url("/mcp"), data=b'{"jsonrpc":"2.0","method":"tools/list","id":1}',
                                         headers={"Authorization": "Bearer tg_secret", "Content-Type": "application/json"},
                                         method="POST")
            with urllib.request.urlopen(req) as resp:
                body = json.loads(resp.read())
                self.assertEqual(resp.headers["Mcp-Session-Id"], "s1")
        self.assertTrue(body["result"]["ok"])
        sent = {k.lower(): v for k, v in captured["headers"].items()}
        self.assertEqual(sent.get("authorization"), "Bearer tg_secret")

    def test_upstream_failure_is_reported_not_hidden(self):
        import urllib.error
        err = urllib.error.HTTPError("https://example.test/mcp", 401, "unauthorized", {}, None)
        err.read = lambda: b'{"error":"bad key"}'
        with mock.patch("urllib.request.urlopen", side_effect=err):
            req = urllib.request.Request(self.url("/mcp"), data=b"{}", method="POST")
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
        self.assertEqual(ctx.exception.code, 401)

    def test_log_line_carries_no_token(self):
        lines = []
        handler = mcp_proxy.Handler.__new__(mcp_proxy.Handler)
        handler.command = "POST"
        handler.path = "/mcp"
        with mock.patch("builtins.print", side_effect=lambda *a, **k: lines.append(" ".join(map(str, a)))):
            handler.log_message("%s %s", "POST", "/mcp")
        self.assertTrue(lines)
        self.assertNotIn("tg_", " ".join(lines))


if __name__ == "__main__":
    unittest.main()
