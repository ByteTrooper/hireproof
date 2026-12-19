"""A small MCP client over Streamable HTTP, standard library only.

The hirist MCP speaks JSON-RPC 2.0 over HTTP with a Bearer key. That is a small
enough protocol to implement honestly rather than depend on an SDK, and doing it
here keeps the adapter testable without a server.

Nothing in this file guesses at hirist's tool names. Those live in mcp_adapter.py
and came from a public README (see the note there).
"""

import json
import urllib.error
import urllib.request

PROTOCOL_VERSION = "2025-06-18"


class MCPError(RuntimeError):
    pass


class MCPClient:
    def __init__(self, url, token, timeout=30, transport=None):
        if not url:
            raise MCPError("no MCP URL configured")
        if not token:
            raise MCPError("no MCP token configured")
        self.url = url
        self.token = token
        self.timeout = timeout
        self.session_id = None
        self._next_id = 0
        self._transport = transport or self._http_post

    # ---- transport -------------------------------------------------------
    def _http_post(self, payload):
        body = json.dumps(payload).encode()
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {self.token}",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                self.session_id = resp.headers.get("Mcp-Session-Id") or self.session_id
                raw = resp.read().decode("utf-8", "replace")
                ctype = resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            raise MCPError(f"hirist MCP returned HTTP {exc.code} for {payload.get('method')}") from exc
        except Exception as exc:
            raise MCPError(f"hirist MCP unreachable: {exc}") from exc
        return _decode(raw, ctype)

    # ---- protocol --------------------------------------------------------
    def _rpc(self, method, params=None, notification=False):
        payload = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        if not notification:
            self._next_id += 1
            payload["id"] = self._next_id
        result = self._transport(payload)
        if notification:
            return None
        if "error" in result:
            raise MCPError(f"{method} failed: {result['error']}")
        return result.get("result", result)

    def initialize(self, client_name="hireproof", client_version="0.1.0"):
        result = self._rpc("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": client_name, "version": client_version},
        })
        self._rpc("notifications/initialized", {}, notification=True)
        return result

    def list_tools(self):
        return self._rpc("tools/list", {}).get("tools", [])

    def call_tool(self, name, arguments=None):
        result = self._rpc("tools/call", {"name": name, "arguments": arguments or {}})
        if isinstance(result, dict) and result.get("isError"):
            raise MCPError(f"tool {name} reported an error: {result.get('content')}")
        return _unwrap(result)


def _decode(raw, content_type):
    """A Streamable HTTP server may answer with JSON or with server-sent events."""
    raw = raw.strip()
    if not raw:
        return {}
    if "text/event-stream" in content_type or raw.startswith("event:") or raw.startswith("data:"):
        for line in raw.splitlines():
            if line.startswith("data:"):
                chunk = line[5:].strip()
                if chunk and chunk != "[DONE]":
                    return json.loads(chunk)
        raise MCPError("event stream contained no data line")
    return json.loads(raw)


def _unwrap(result):
    """MCP tool results wrap their payload in content blocks. Return the data."""
    if not isinstance(result, dict):
        return result
    if "structuredContent" in result:
        return result["structuredContent"]
    blocks = result.get("content") or []
    for block in blocks:
        if block.get("type") == "text":
            text = block.get("text", "")
            try:
                return json.loads(text)
            except ValueError:
                return text
    return result
