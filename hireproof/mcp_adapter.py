"""The hirist MCP adapter.

Where the tool names came from: the public README of another attendee's
techground build (github.com/Lokendra-egov/fairshot), read on 19 December 2026.
It documents the MCP endpoint, the Bearer key prefix and the scoring formulas the
server exposes. Those names were not exercised against the live server, because
the credential is handed out at the venue door and was not available during this
build. The adapter therefore raises a clear error when it cannot reach the
server, and never invents a result.

Tools used, as documented by that README:
  search_jobs              find postings
  get_job                  full posting by id
  match_jobs_to_candidate  the server's own fit score, weights skills 45,
                           experience 20, location 15, pay 12, role 8
"""

import os

from .mcp_client import MCPClient, MCPError

DEFAULT_URL = "https://www.hirist.com/hiristTechground/mcp"

MATCH_WEIGHTS = {"skills": 45, "experience": 20, "location": 15, "pay": 12, "role": 8}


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


class HiristMCPAdapter:
    """Live roles for a candidate, from the hirist MCP.

    This is not a profile source: hirist knows postings and applicants, not
    repositories, so it cannot stand in for GitHub in facts.aggregate(). It is a
    second source that answers a different question, "which live roles does this
    profile fit", and it plugs in beside the GitHub one rather than replacing it.
    """

    kind = "hirist_mcp"
    label = "hirist MCP"

    def __init__(self, url=None, token=None, client=None):
        self.url = url or os.environ.get("HIRIST_MCP_URL") or DEFAULT_URL
        self.token = token or os.environ.get("HIRIST_MCP_TOKEN")
        self._client = client

    @property
    def client(self):
        if self._client is None:
            self._client = MCPClient(self.url, self.token)
        return self._client

    def available(self):
        return bool(self.token)

    def search(self, query=None, skills=None, city=None, limit=10):
        """Return normalised postings. Raises MCPError when the server is not reachable."""
        if not self.available():
            raise MCPError(
                "No hirist MCP token. Set HIRIST_MCP_TOKEN to the key from the Techground "
                "brief page (it starts with tg_) and HIRIST_MCP_URL if it differs from "
                f"{DEFAULT_URL}."
            )
        self.client.initialize()
        args = {"limit": limit}
        if query:
            args["query"] = query
        if skills:
            args["skills"] = skills
        if city:
            args["location"] = city
        raw = self.client.call_tool("search_jobs", args)
        return [normalize_job(j) for j in _as_list(raw)]

    def job(self, job_id):
        self.client.initialize()
        return normalize_job(self.client.call_tool("get_job", {"job_id": job_id}))

    def match(self, job_id, candidate):
        """The server's own fit score. The weights are theirs, not ours."""
        self.client.initialize()
        return self.client.call_tool("match_jobs_to_candidate",
                                     {"job_id": job_id, "candidate": candidate})

    def describe(self):
        return {"kind": self.kind, "label": self.label, "url": self.url,
                "configured": self.available(), "tools": ["search_jobs", "get_job",
                                                          "match_jobs_to_candidate"]}


def _as_list(raw):
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        for key in ("jobs", "results", "items", "data"):
            if isinstance(raw.get(key), list):
                return raw[key]
    return []


def normalize_job(job):
    """Map a hirist posting into a shape this repo can print or reason about."""
    if not isinstance(job, dict):
        return {"raw": job}
    return {
        "id": job.get("id") or job.get("job_id"),
        "title": job.get("title") or job.get("designation") or "",
        "company": job.get("company") or job.get("company_name") or "",
        "location": job.get("location") or job.get("city") or "",
        "experience": job.get("experience") or job.get("min_experience"),
        "salary": job.get("salary") or job.get("salary_range"),
        "skills": job.get("skills") or job.get("must_have_skills") or [],
        "url": job.get("url") or job.get("job_url") or "",
    }


def get_adapter(url=None):
    if os.environ.get("HIRIST_MCP_TOKEN"):
        return HiristMCPAdapter(url=url)
    return GitHubSource()
