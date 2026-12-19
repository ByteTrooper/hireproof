import json
import os
import unittest

from hireproof import schema

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestSchema(unittest.TestCase):
    def setUp(self):
        self.good = json.load(open(os.path.join(ROOT, "docs", "profile.json"), encoding="utf-8"))

    def test_generated_profile_is_valid(self):
        self.assertEqual(schema.validate(self.good), [])

    def test_missing_required_block_is_reported(self):
        bad = json.loads(json.dumps(self.good))
        del bad["score"]
        errors = schema.validate(bad)
        self.assertTrue(any("missing required key 'score'" in e for e in errors))

    def test_bad_verdict_is_reported(self):
        bad = json.loads(json.dumps(self.good))
        bad["checks"][0]["verdict"] = "probably"
        errors = schema.validate(bad)
        self.assertTrue(any("not one of" in e for e in errors))

    def test_score_above_one_hundred_is_reported(self):
        bad = json.loads(json.dumps(self.good))
        bad["score"]["total"] = 140
        errors = schema.validate(bad)
        self.assertTrue(any("above the maximum" in e for e in errors))

    def test_nullable_first_month_is_allowed(self):
        doc = json.loads(json.dumps(self.good))
        doc["facts"]["first_month"] = None
        self.assertEqual(schema.validate(doc), [])


if __name__ == "__main__":
    unittest.main()
