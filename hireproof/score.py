"""A scoring function with no magic in it.

Every dimension is a ratio of counted things to a stated ceiling, scaled to 100.
The weights are a policy choice, and they are in WEIGHTS where a reader can argue
with them. Evidence outranks volume: the verified share carries the largest weight,
because a profile of checked claims is worth more than a long one of unchecked ones.
"""

WEIGHTS = {
    "shipped": 0.18,
    "tested": 0.18,
    "sustained": 0.14,
    "breadth": 0.08,
    "documented": 0.07,
    "verified": 0.35,
}

CEILINGS = {
    "shipped_repos": 8,      # 8 recently pushed code repos scores full marks
    "active_months": 24,     # two years of monthly activity scores full marks
    "major_languages": 4,    # 4 languages above 5% of bytes scores full marks
}

DIMENSION_LABELS = {
    "shipped": "Shipped recently",
    "tested": "Tested",
    "sustained": "Sustained over time",
    "breadth": "Language breadth",
    "documented": "Documented",
    "verified": "Claims verified",
}


def _cap(value, ceiling):
    if ceiling <= 0:
        return 0.0
    return round(min(100.0, 100.0 * value / ceiling), 1)


def dimensions(facts, checks):
    code = max(1, facts["code_repo_count"])
    test_ratio = facts["repos_with_tests"] / code
    ci_ratio = facts["repos_with_ci"] / code
    major_langs = sum(1 for v in facts["language_share"].values() if v >= 5.0)
    total_checks = max(1, len(checks))
    verified = sum(1 for c in checks if c.verdict == "verified")

    values = {
        "shipped": _cap(facts["recent_code_repos"], CEILINGS["shipped_repos"]),
        "tested": round(100.0 * (0.7 * test_ratio + 0.3 * ci_ratio), 1),
        "sustained": _cap(facts["distinct_months"], CEILINGS["active_months"]),
        "breadth": _cap(major_langs, CEILINGS["major_languages"]),
        "documented": round(100.0 * facts["repos_with_readme"] / code, 1),
        "verified": round(100.0 * verified / total_checks, 1),
    }

    detail = {
        "shipped": f"{facts['recent_code_repos']} code repos pushed in the last 120 days, "
                   f"ceiling {CEILINGS['shipped_repos']}",
        "tested": f"{facts['repos_with_tests']} of {facts['code_repo_count']} code repos have tests, "
                  f"{facts['repos_with_ci']} have CI (tests weighted 0.7, CI 0.3)",
        "sustained": f"{facts['distinct_months']} active months, ceiling {CEILINGS['active_months']}",
        "breadth": f"{major_langs} languages above 5% of bytes, ceiling {CEILINGS['major_languages']}",
        "documented": f"{facts['repos_with_readme']} of {facts['code_repo_count']} code repos have a README",
        "verified": f"{verified} of {len(checks)} claims verified by a public artifact",
    }

    return [
        {
            "id": k,
            "label": DIMENSION_LABELS[k],
            "value": values[k],
            "weight": WEIGHTS[k],
            "detail": detail[k],
        }
        for k in WEIGHTS
    ]


def score(facts, checks):
    dims = dimensions(facts, checks)
    total = round(sum(d["value"] * d["weight"] for d in dims), 1)
    return {"total": total, "dimensions": dims}
