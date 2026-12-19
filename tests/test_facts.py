import json
import os
import unittest

from hireproof.facts import aggregate, is_code_repo

FIXTURE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "fixtures", "github_bytetrooper.json")


def repo(name, langs, files=10, pushed="2026-12-01T00:00:00Z", **kw):
    base = {
        "name": name, "full_name": f"u/{name}", "html_url": f"https://github.com/u/{name}",
        "languages": langs, "file_count": files, "pushed_at": pushed, "commit_months": ["2026-11"],
        "has_tests": False, "has_ci": False, "has_readme": True, "release_count": 0,
        "stargazers_count": 0, "size_kb": 1, "language": next(iter(langs), None), "description": "",
    }
    base.update(kw)
    return base


class TestAggregate(unittest.TestCase):
    def test_language_share_is_percentage_of_bytes(self):
        raw = {"login": "u", "fetched_at": "2026-12-19T00:00:00Z",
               "repos": [repo("a", {"Python": 750, "HTML": 250})]}
        f = aggregate(raw)
        self.assertEqual(f["language_share"]["Python"], 75.0)
        self.assertEqual(f["language_share"]["HTML"], 25.0)

    def test_forks_are_not_aggregated_here_but_empty_repos_are_excluded(self):
        raw = {"login": "u", "fetched_at": "2026-12-19T00:00:00Z",
               "repos": [repo("code", {"Python": 100}), repo("empty", {}, files=0)]}
        f = aggregate(raw)
        self.assertEqual(f["repo_count"], 2)
        self.assertEqual(f["code_repo_count"], 1)

    def test_recent_window_uses_fetch_date(self):
        raw = {"login": "u", "fetched_at": "2026-12-19T00:00:00Z", "repos": [
            repo("new", {"Python": 10}, pushed="2026-12-01T00:00:00Z"),
            repo("old", {"Python": 10}, pushed="2025-01-01T00:00:00Z"),
        ]}
        f = aggregate(raw)
        self.assertEqual(f["recent_code_repos"], 1)

    def test_is_code_repo_needs_languages_and_files(self):
        self.assertTrue(is_code_repo(repo("a", {"Go": 1})))
        self.assertFalse(is_code_repo(repo("b", {}, files=1)))
        self.assertFalse(is_code_repo(repo("c", {"Go": 1}, files=1)))

    def test_real_fixture_shape(self):
        raw = json.load(open(FIXTURE, encoding="utf-8"))
        f = aggregate(raw)
        self.assertEqual(f["login"], "ByteTrooper")
        self.assertGreater(f["repo_count"], 10)
        self.assertEqual(round(sum(f["language_share"].values()), 0), 100.0)
        self.assertIsNotNone(f["first_month"])
        self.assertLess(f["first_month"], f["last_month"])


if __name__ == "__main__":
    unittest.main()
