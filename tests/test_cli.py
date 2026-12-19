import json
import os
import tempfile
import unittest

from hireproof.cli import main

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestCli(unittest.TestCase):
    def test_build_then_render_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = os.path.join(tmp, "profile.json")
            page = os.path.join(tmp, "index.html")
            rc = main([
                "build",
                "--raw", os.path.join(ROOT, "fixtures", "github_bytetrooper.json"),
                "--claims", os.path.join(ROOT, "fixtures", "claims.json"),
                "--out", profile,
                "--name", "Test Person", "--handle", "@test",
            ])
            self.assertEqual(rc, 0)
            doc = json.load(open(profile, encoding="utf-8"))
            self.assertEqual(doc["subject"]["name"], "Test Person")
            self.assertGreater(len(doc["checks"]), 0)

            rc = main(["render", "--profile", profile, "--out", page])
            self.assertEqual(rc, 0)
            self.assertTrue(os.path.getsize(page) > 5000)

    def test_verify_exits_zero_on_a_good_profile(self):
        self.assertEqual(main(["verify", "--profile", os.path.join(ROOT, "docs", "profile.json")]), 0)


if __name__ == "__main__":
    unittest.main()
