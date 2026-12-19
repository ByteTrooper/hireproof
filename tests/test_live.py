import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestRolesPage(unittest.TestCase):
    def setUp(self):
        self.html = open(os.path.join(ROOT, "docs", "roles.html"), encoding="utf-8").read()

    def test_page_is_self_contained(self):
        self.assertNotRegex(self.html, r'<script[^>]+src="http')

    def test_page_holds_no_key_field_and_no_storage(self):
        for bad in ('type="password"', "localStorage", "sessionStorage", "document.cookie"):
            self.assertNotIn(bad, self.html, f"the page must not collect or store a key, found {bad}")

    def test_page_states_provenance(self):
        self.assertIn("Real hirist MCP data", self.html)
        self.assertIn("pulled", self.html)

    def test_data_file_is_real_json(self):
        data = json.load(open(os.path.join(ROOT, "docs", "roles.json"), encoding="utf-8"))
        self.assertTrue(data["results"])
        self.assertIn("pulled_at", data)
        self.assertIn("source", data)

    def test_index_links_to_roles(self):
        index = open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8").read()
        self.assertIn("roles.html", index)


class TestNoKeyInRepo(unittest.TestCase):
    def test_no_bearer_token_anywhere(self):
        import re
        pattern = re.compile(r"tg_[A-Za-z0-9]{20,}")
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__")]
            for name in filenames:
                path = os.path.join(dirpath, name)
                try:
                    text = open(path, encoding="utf-8", errors="ignore").read()
                except OSError:
                    continue
                self.assertIsNone(pattern.search(text), f"a token appears in {path}")


if __name__ == "__main__":
    unittest.main()
