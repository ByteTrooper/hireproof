import json
import os
import unittest

from hireproof import claims as claims_mod
from hireproof import facts as facts_mod
from hireproof import verify as v

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, "fixtures", "github_bytetrooper.json")
CLAIMS = os.path.join(ROOT, "fixtures", "claims.json")


def base_facts(**kw):
    f = {
        "login": "u", "fetched_at": "2026-12-19T00:00:00Z", "repo_count": 10,
        "code_repo_count": 10, "recent_code_repos": 5, "repos_with_tests": 6,
        "repos_with_ci": 4, "repos_with_readme": 9, "release_count": 3, "stars": 0,
        "total_bytes": 1000, "language_share": {"Python": 70.0, "TypeScript": 5.0},
        "language_bytes": {"Python": 700, "TypeScript": 50},
        "distinct_months": 20, "first_month": "2023-05", "last_month": "2026-12",
        "repos": [{"name": "thing", "url": "https://github.com/u/thing", "description": "",
                   "language": "Python", "stars": 1, "pushed_at": "2026-12-01T00:00:00Z",
                   "has_tests": True, "has_ci": True, "release_count": 1, "size_kb": 10}],
    }
    f.update(kw)
    return f


def check(kind, **claim):
    c = {"id": "x", "text": "t", "kind": kind}
    c.update(claim)
    return v.verify_claim(base_facts(), c)


class TestVerdicts(unittest.TestCase):
    def test_leading_language_is_verified(self):
        self.assertEqual(check("language_primary", value="Python").verdict, v.VERIFIED)

    def test_minority_language_contradicts_primary_claim(self):
        r = check("language_primary", value="TypeScript")
        self.assertEqual(r.verdict, v.CONTRADICTED)
        self.assertIn("Python leads", r.reason)

    def test_absent_language_contradicts(self):
        self.assertEqual(check("language_primary", value="Rust").verdict, v.CONTRADICTED)

    def test_tests_above_and_below_threshold(self):
        self.assertEqual(check("tests", threshold=0.5).verdict, v.VERIFIED)
        self.assertEqual(check("tests", threshold=0.9).verdict, v.UNVERIFIED)

    def test_no_tests_contradicts(self):
        c = {"id": "x", "text": "t", "kind": "tests", "threshold": 0.1}
        r = v.verify_claim(base_facts(repos_with_tests=0), c)
        self.assertEqual(r.verdict, v.CONTRADICTED)

    def test_missing_project_contradicts(self):
        self.assertEqual(check("project", value="not-a-repo").verdict, v.CONTRADICTED)

    def test_metric_is_never_verified(self):
        r = check("metric")
        self.assertEqual(r.verdict, v.UNVERIFIED)
        self.assertTrue(r.settling_evidence)

    def test_tenure_inside_public_span_is_verified(self):
        self.assertEqual(check("tenure", value=2).verdict, v.VERIFIED)

    def test_tenure_beyond_public_span_stays_unverified(self):
        r = check("tenure", value=9)
        self.assertEqual(r.verdict, v.UNVERIFIED)
        self.assertIn("3.7 years", r.reason)

    def test_sustained_uses_span(self):
        self.assertEqual(check("sustained", threshold=18).verdict, v.VERIFIED)

    def test_unknown_kind_is_unverified_not_a_crash(self):
        self.assertEqual(check("astrology").verdict, v.UNVERIFIED)

    def test_confidence_is_bounded(self):
        for kind, extra in [("language_primary", {"value": "Python"}), ("tests", {"threshold": 0.4}),
                            ("metric", {}), ("tenure", {"value": 1})]:
            conf = check(kind, **extra).confidence
            self.assertGreaterEqual(conf, 0.0)
            self.assertLessEqual(conf, 1.0)


class TestRealFixture(unittest.TestCase):
    def setUp(self):
        self.facts = facts_mod.aggregate(json.load(open(FIXTURE, encoding="utf-8")))
        self.claims = claims_mod.load(CLAIMS)
        self.checks = v.verify_all(self.facts, self.claims)

    def test_every_claim_gets_exactly_one_check(self):
        self.assertEqual(len(self.checks), len(self.claims))
        self.assertEqual([c.claim_id for c in self.checks], [c["id"] for c in self.claims])

    def test_verdicts_are_in_the_allowed_set(self):
        for c in self.checks:
            self.assertIn(c.verdict, v.VERDICTS)

    def test_verified_claims_carry_evidence(self):
        for c in self.checks:
            if c.verdict == v.VERIFIED:
                self.assertTrue(c.evidence, f"{c.claim_id} verified with no evidence")
                self.assertTrue(any(e.url for e in c.evidence), f"{c.claim_id} has no link")

    def test_summary_counts_match(self):
        s = v.summary(self.checks)
        self.assertEqual(s["verified"] + s["unverified"] + s["contradicted"], s["total"])
        self.assertEqual(s["total"], len(self.claims))


if __name__ == "__main__":
    unittest.main()
