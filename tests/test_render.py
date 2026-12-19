import json
import os
import re
import unittest

from hireproof import render

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestRender(unittest.TestCase):
    def setUp(self):
        self.profile = json.load(open(os.path.join(ROOT, "docs", "profile.json"), encoding="utf-8"))
        self.html = render.render(self.profile)

    def test_placeholder_is_replaced(self):
        self.assertNotIn("__PROFILE_JSON__", self.html)

    def test_page_carries_the_profile_data(self):
        self.assertIn('id="profile-data"', self.html)
        self.assertIn(self.profile["subject"]["name"], self.html)

    def test_page_needs_no_network(self):
        self.assertNotRegex(self.html, r'<script[^>]+src="http')

    def test_closing_script_tag_in_data_cannot_break_out(self):
        p = json.loads(json.dumps(self.profile))
        p["checks"][0]["claim"] = "tricky </script><script>alert(1)</script>"
        html = render.render(p)
        self.assertNotIn("</script><script>alert(1)", html)

    def test_html_escaping_helper_is_used_for_claims(self):
        self.assertIn("const esc =", self.html)

    def test_no_em_dash_in_copy(self):
        self.assertNotIn("\u2014", self.html)


if __name__ == "__main__":
    unittest.main()


class TestCompare(unittest.TestCase):
    def setUp(self):
        self.left = json.load(open(os.path.join(ROOT, "docs", "profile.json"), encoding="utf-8"))
        self.right = json.load(open(os.path.join(ROOT, "docs", "profile_padded.json"), encoding="utf-8"))

    def test_compare_renders_both_profiles(self):
        html = render.render_compare(self.left, self.right)
        self.assertNotIn("__COMPARE_JSON__", html)
        self.assertIn("honest resume", html)
        self.assertIn("padded resume", html)

    def test_compare_escaping(self):
        import copy
        right = copy.deepcopy(self.right)
        right["checks"][0]["claim"] = "</script><script>alert(1)</script>"
        self.assertNotIn("</script><script>alert(1)", render.render_compare(self.left, right))

    def test_padded_profile_verifies_fewer_claims(self):
        def verified(p):
            return sum(1 for c in p["checks"] if c["verdict"] == "verified")
        self.assertGreater(verified(self.left), verified(self.right))
        self.assertGreater(sum(1 for c in self.right["checks"] if c["verdict"] == "contradicted"),
                           sum(1 for c in self.left["checks"] if c["verdict"] == "contradicted"))
