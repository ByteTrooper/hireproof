import json
import os
import unittest

from hireproof import facts as facts_mod
from hireproof import score as score_mod
from hireproof import verify as v

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def facts(**kw):
    f = {
        "login": "u", "repo_count": 10, "code_repo_count": 10, "recent_code_repos": 8,
        "repos_with_tests": 10, "repos_with_ci": 10, "repos_with_readme": 10,
        "release_count": 0, "distinct_months": 24, "first_month": "2023-01",
        "last_month": "2026-12", "total_bytes": 100,
        "language_share": {"Python": 40.0, "Go": 30.0, "TS": 20.0, "Shell": 10.0},
        "repos": [],
    }
    f.update(kw)
    return f


class FakeCheck:
    def __init__(self, verdict):
        self.verdict = verdict


class TestScore(unittest.TestCase):
    def test_weights_sum_to_one(self):
        self.assertAlmostEqual(sum(score_mod.WEIGHTS.values()), 1.0, places=6)

    def test_a_full_marks_profile_scores_one_hundred(self):
        checks = [FakeCheck("verified") for _ in range(4)]
        s = score_mod.score(facts(), checks)
        self.assertEqual(s["total"], 100.0)

    def test_an_empty_profile_scores_zero(self):
        checks = [FakeCheck("unverified") for _ in range(4)]
        s = score_mod.score(facts(recent_code_repos=0, repos_with_tests=0, repos_with_ci=0,
                                  repos_with_readme=0, distinct_months=0,
                                  language_share={}, total_bytes=0), checks)
        self.assertEqual(s["total"], 0.0)

    def test_tested_blends_tests_and_ci(self):
        dims = {d["id"]: d for d in score_mod.dimensions(
            facts(repos_with_tests=5, repos_with_ci=0), [FakeCheck("verified")])}
        self.assertEqual(dims["tested"]["value"], 35.0)

    def test_verified_share_drives_the_largest_single_term(self):
        checks = [FakeCheck("verified"), FakeCheck("unverified"), FakeCheck("unverified"),
                  FakeCheck("contradicted")]
        dims = {d["id"]: d for d in score_mod.dimensions(facts(), checks)}
        self.assertEqual(dims["verified"]["value"], 25.0)
        self.assertEqual(max(score_mod.WEIGHTS, key=score_mod.WEIGHTS.get), "verified")

    def test_total_is_a_weighted_sum_of_the_dimensions(self):
        checks = [FakeCheck("verified"), FakeCheck("unverified")]
        s = score_mod.score(facts(repos_with_tests=4, repos_with_ci=2), checks)
        manual = round(sum(d["value"] * d["weight"] for d in s["dimensions"]), 1)
        self.assertEqual(s["total"], manual)

    def test_values_are_capped_at_one_hundred(self):
        checks = [FakeCheck("verified")]
        s = score_mod.score(facts(recent_code_repos=50, distinct_months=200), checks)
        for d in s["dimensions"]:
            self.assertLessEqual(d["value"], 100.0)
        self.assertLessEqual(s["total"], 100.0)


class TestScoreOnRealFixture(unittest.TestCase):
    def test_fixture_score_is_in_range_and_reproducible(self):
        raw = json.load(open(os.path.join(ROOT, "fixtures", "github_bytetrooper.json"), encoding="utf-8"))
        f = facts_mod.aggregate(raw)
        checks = [FakeCheck("verified"), FakeCheck("verified"), FakeCheck("unverified")]
        a = score_mod.score(f, checks)
        b = score_mod.score(facts_mod.aggregate(raw), checks)
        self.assertEqual(a, b)
        self.assertGreater(a["total"], 0.0)
        self.assertLessEqual(a["total"], 100.0)


if __name__ == "__main__":
    unittest.main()
