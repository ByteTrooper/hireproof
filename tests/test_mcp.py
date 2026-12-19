import json
import unittest

from hireproof.mcp_client import MCPClient, MCPError, _decode, _unwrap
from hireproof import mcp_adapter


class FakeTransport:
    """Answers the MCP handshake and records what was asked."""

    def __init__(self, tool_payload=None, error=None):
        self.calls = []
        self.tool_payload = tool_payload if tool_payload is not None else {"jobs": []}
        self.error = error

    def __call__(self, payload):
        self.calls.append(payload)
        if self.error:
            return {"jsonrpc": "2.0", "id": payload.get("id"), "error": self.error}
        method = payload.get("method")
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": payload["id"], "result": {"protocolVersion": "x"}}
        if method == "notifications/initialized":
            return {}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": payload["id"], "result": {"tools": [{"name": "search_jobs"}]}}
        if method == "tools/call":
            return {"jsonrpc": "2.0", "id": payload["id"],
                    "result": {"content": [{"type": "text", "text": json.dumps(self.tool_payload)}]}}
        return {"jsonrpc": "2.0", "id": payload.get("id"), "result": {}}


class TestClient(unittest.TestCase):
    def test_initialize_then_call(self):
        t = FakeTransport()
        c = MCPClient("https://x/mcp", "tg_key", transport=t)
        c.initialize()
        self.assertEqual([p["method"] for p in t.calls], ["initialize", "notifications/initialized"])

    def test_call_tool_unwraps_content(self):
        c = MCPClient("https://x/mcp", "k", transport=FakeTransport({"jobs": [1, 2]}))
        self.assertEqual(c.call_tool("search_jobs", {})["jobs"], [1, 2])

    def test_error_response_raises(self):
        c = MCPClient("https://x/mcp", "k", transport=FakeTransport(error={"code": -32601, "message": "no"}))
        with self.assertRaises(MCPError):
            c.list_tools()

    def test_missing_url_or_token_raises(self):
        with self.assertRaises(MCPError):
            MCPClient("", "k")
        with self.assertRaises(MCPError):
            MCPClient("https://x", "")

    def test_sse_decoding(self):
        raw = 'event: message\ndata: {"jsonrpc":"2.0","id":1,"result":{}}\n\n'
        self.assertEqual(_decode(raw, "text/event-stream")["id"], 1)

    def test_plain_json_decoding(self):
        self.assertEqual(_decode('{"a":1}', "application/json")["a"], 1)

    def test_structured_content_wins(self):
        self.assertEqual(_unwrap({"structuredContent": {"a": 2}}), {"a": 2})

    def test_plain_text_content_returns_text(self):
        self.assertEqual(_unwrap({"content": [{"type": "text", "text": "hello"}]}), "hello")


class TestAdapter(unittest.TestCase):
    def test_no_token_raises_with_instructions(self):
        a = mcp_adapter.HiristMCPAdapter(url="https://x", token=None)
        a.token = None
        with self.assertRaises(MCPError) as ctx:
            a.search()
        self.assertIn("HIRIST_MCP_TOKEN", str(ctx.exception))

    def test_search_normalises_jobs(self):
        payload = {"jobs": [{"id": "j1", "title": "AI Engineer", "company": "Acme",
                             "location": "Bengaluru", "skills": ["python"]}]}
        c = MCPClient("https://x/mcp", "k", transport=FakeTransport(payload))
        a = mcp_adapter.HiristMCPAdapter(url="https://x", token="k", client=c)
        jobs = a.search(skills=["python"])
        self.assertEqual(jobs[0]["title"], "AI Engineer")
        self.assertEqual(jobs[0]["id"], "j1")

    def test_search_arguments_carry_skills_and_city(self):
        t = FakeTransport({"jobs": []})
        c = MCPClient("https://x/mcp", "k", transport=t)
        a = mcp_adapter.HiristMCPAdapter(url="https://x", token="k", client=c)
        a.search(skills=["python"], city="bengaluru", limit=5)
        call = [p for p in t.calls if p["method"] == "tools/call"][0]
        self.assertEqual(call["params"]["name"], "search_jobs")
        self.assertEqual(call["params"]["arguments"]["location"], "bengaluru")

    def test_match_weights_are_recorded_as_theirs(self):
        self.assertEqual(mcp_adapter.MATCH_WEIGHTS["skills"], 45)
        self.assertEqual(sum(mcp_adapter.MATCH_WEIGHTS.values()), 100)

    def test_describe_says_configured_or_not(self):
        self.assertFalse(mcp_adapter.HiristMCPAdapter(token=None).describe()["configured"])


if __name__ == "__main__":
    unittest.main()
