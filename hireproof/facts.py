"""Turn raw source data into the aggregate facts every check reads from.

The only source implemented today is GitHub. Anything that produces the same
shape can feed the engine: see mcp_adapter.py for the hirist MCP seam.
"""

from collections import Counter


def _pct(part, whole):
    if not whole:
        return 0.0
    return round(100.0 * part / whole, 1)


def is_code_repo(repo):
    """A repo counts as code if it has a language breakdown and real files."""
    return bool(repo.get("languages")) and repo.get("file_count", 0) >= 3


def aggregate(raw):
    """Aggregate a raw source dump into facts.

    raw: {"login": str, "fetched_at": ISO8601, "repos": [repo, ...]}
    """
    repos = raw.get("repos", [])
    code = [r for r in repos if is_code_repo(r)]

    lang_bytes = Counter()
    for r in repos:
        for lang, n in (r.get("languages") or {}).items():
            lang_bytes[lang] += n
    total_bytes = sum(lang_bytes.values())

    months = set()
    for r in repos:
        months.update(r.get("commit_months") or [])

    fetched_day = (raw.get("fetched_at") or "")[:10]
    recent = [
        r for r in code
        if (r.get("pushed_at") or "")[:10] >= _days_before(fetched_day, 120)
    ]

    return {
        "login": raw.get("login", ""),
        "fetched_at": raw.get("fetched_at", ""),
        "repo_count": len(repos),
        "code_repo_count": len(code),
        "recent_code_repos": len(recent),
        "repos_with_tests": sum(1 for r in code if r.get("has_tests")),
        "repos_with_ci": sum(1 for r in code if r.get("has_ci")),
        "repos_with_readme": sum(1 for r in code if r.get("has_readme")),
        "release_count": sum(int(r.get("release_count") or 0) for r in repos),
        "stars": sum(int(r.get("stargazers_count") or 0) for r in repos),
        "total_bytes": total_bytes,
        "language_share": {k: _pct(v, total_bytes) for k, v in lang_bytes.most_common()},
        "language_bytes": dict(lang_bytes.most_common()),
        "distinct_months": len(months),
        "first_month": min(months) if months else None,
        "last_month": max(months) if months else None,
        "repos": [
            {
                "name": r.get("name"),
                "url": r.get("html_url"),
                "description": r.get("description") or "",
                "language": r.get("language"),
                "stars": r.get("stargazers_count", 0),
                "pushed_at": r.get("pushed_at"),
                "has_tests": bool(r.get("has_tests")),
                "has_ci": bool(r.get("has_ci")),
                "release_count": int(r.get("release_count") or 0),
                "size_kb": r.get("size_kb", 0),
            }
            for r in sorted(repos, key=lambda x: x.get("pushed_at") or "", reverse=True)
        ],
    }


def _days_before(day, n):
    """Return the date n days before an ISO date, without importing datetime logic into callers."""
    from datetime import date, timedelta

    if not day:
        return "0000-00-00"
    y, m, d = (int(p) for p in day.split("-"))
    return (date(y, m, d) - timedelta(days=n)).isoformat()
