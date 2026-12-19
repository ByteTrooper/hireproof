"""Read public GitHub artifacts into the raw shape the engine consumes.

Only public data is read. A token is optional and only raises the rate limit and
lets a private repo be included when the candidate asks for it by name.
"""

import json
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor

API = "https://api.github.com"
CODE_EXT = (".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rb", ".rs", ".java", ".kt")
MANIFESTS = {
    "pyproject.toml", "requirements.txt", "package.json", "go.mod", "Cargo.toml",
    "setup.py", "Pipfile", "Dockerfile", "docker-compose.yml",
}


class GitHubError(RuntimeError):
    pass


def _get(path, token=None, soft=True):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "hireproof"}
    if token:
        headers["Authorization"] = f"token {token}"
    req = urllib.request.Request(API + path, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except Exception as exc:
        if soft:
            return None
        raise GitHubError(f"GET {path} failed: {exc}") from exc


def _enrich(repo, login, token):
    full = repo["full_name"]
    langs = _get(f"/repos/{full}/languages", token) or {}
    tree = _get(f"/repos/{full}/git/trees/{repo['default_branch']}?recursive=1", token) or {}
    paths = [t["path"] for t in tree.get("tree", []) if t.get("type") == "blob"]
    releases = _get(f"/repos/{full}/releases?per_page=100", token) or []
    commits = _get(f"/repos/{full}/commits?author={login}&per_page=50", token) or []
    dates = [c["commit"]["author"]["date"] for c in commits
             if c.get("commit") and c["commit"].get("author")]
    return {
        "name": repo["name"],
        "full_name": full,
        "description": repo.get("description"),
        "html_url": repo["html_url"],
        "homepage": repo.get("homepage"),
        "language": repo.get("language"),
        "topics": repo.get("topics", []),
        "stargazers_count": repo.get("stargazers_count", 0),
        "forks_count": repo.get("forks_count", 0),
        "size_kb": repo.get("size", 0),
        "created_at": repo["created_at"],
        "pushed_at": repo["pushed_at"],
        "default_branch": repo["default_branch"],
        "license": (repo.get("license") or {}).get("spdx_id"),
        "languages": langs,
        "file_count": len(paths),
        "has_readme": any(p.lower().startswith("readme") for p in paths),
        "has_tests": any(
            ("test" in p.lower() and p.endswith(CODE_EXT)) or p.startswith(("tests/", "test/", "spec/"))
            for p in paths
        ),
        "has_ci": any(p.startswith(".github/workflows/") for p in paths),
        "manifests": sorted({p for p in paths if p.split("/")[-1] in MANIFESTS}),
        "release_count": len(releases),
        "release_tags": [r.get("tag_name") for r in releases][:10],
        "commit_months": sorted({d[:7] for d in dates}),
        "commit_sample_count": len(dates),
        "first_commit": min(dates) if dates else None,
        "last_commit": max(dates) if dates else None,
    }


def fetch(user, token=None, include_private=False, max_workers=10):
    token = token or os.environ.get("GITHUB_TOKEN")
    login = _get("/user", token, soft=False)["login"] if token else user
    repos = _get(f"/users/{user}/repos?per_page=100&sort=pushed&type=owner", token, soft=False)
    if repos is None:
        raise GitHubError(f"no repositories returned for {user}")
    keep = [r for r in repos if not r["fork"] and (include_private or not r["private"])]
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        entries = list(pool.map(lambda r: _enrich(r, login, token), keep))
    from datetime import datetime, timezone
    return {
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "login": user,
        "repos": entries,
    }
