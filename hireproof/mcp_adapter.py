"""The seam where a hiring platform's data can replace GitHub as the source.

The hackathon build targets the hirist MCP, which was handed out at the door and
was not reachable during the build. Rather than guess at its tool names, the
engine talks to this interface. A real adapter implements three methods and
nothing above it changes.

    from hireproof.mcp_adapter import get_adapter
    source = get_adapter()            # HIRIST_MCP_URL set -> MCP adapter, else GitHub
    raw = source.fetch(handle)

Everything in this file is mocked. It is labelled as mocked in the README and it
raises a clear error rather than returning invented data.
"""

import os


class EvidenceSource:
    """Anything that can produce the raw shape facts.aggregate() consumes."""

    kind = "abstract"
    label = "abstract source"

    def fetch(self, handle, **kwargs):
        raise NotImplementedError

    def describe(self):
        return {"kind": self.kind, "label": self.label}


class GitHubSource(EvidenceSource):
    kind = "github"
    label = "GitHub public API"

    def fetch(self, handle, token=None, include_private=False):
        from .github_source import fetch
        return fetch(handle, token=token, include_private=include_private)


class HiristMCPAdapter(EvidenceSource):
    """Placeholder for the hirist MCP.

    A working adapter would call the MCP's own tools, likely something like
    `get_candidate_profile` and `list_applications`, and map the result into the
    same raw dict: {"login", "fetched_at", "repos": [...]}. The mapping is the only
    thing that would change. Until the tool names and the credential are in hand,
    this class refuses to invent them.
    """

    kind = "hirist_mcp"
    label = "hirist MCP (not configured)"

    def __init__(self, url=None, credential=None):
        self.url = url or os.environ.get("HIRIST_MCP_URL")
        self.credential = credential or os.environ.get("HIRIST_MCP_TOKEN")

    def fetch(self, handle, **kwargs):
        raise NotImplementedError(
            "The hirist MCP adapter is a stub. Set HIRIST_MCP_URL and HIRIST_MCP_TOKEN, "
            "then implement fetch() to map the MCP response into "
            '{"login": ..., "fetched_at": ..., "repos": [...]}.'
        )


def get_adapter(url=None):
    if url or os.environ.get("HIRIST_MCP_URL"):
        return HiristMCPAdapter(url=url)
    return GitHubSource()
