"""apply-brand.py: brand block (unchanged behaviour), darkVariant, publisher role.

Run:  python3 -m unittest discover -s templates/tech-news-ar/tools/tests -v
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(TOOLS, "apply-brand.py")
BRANDS = os.path.join(os.path.dirname(TOOLS), "brands")
EXAMPLE_PUBLISHER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(TOOLS))),
                                 "assets", "brand", "example-publisher", "brand.json")

HTML = """<style>:root {
  /* brand:start — x */
  --brand-primary: #000;
  /* brand:end */
  /* publisher:start — x */
  --pub-primary: #000;
  /* publisher:end */
}</style>"""


class ApplyBrandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.html = os.path.join(self.tmp.name, "index.html")
        self.meta = os.path.join(self.tmp.name, "meta.json")
        with open(self.html, "w", encoding="utf-8") as fh:
            fh.write(HTML)
        with open(self.meta, "w", encoding="utf-8") as fh:
            json.dump({"brand": "generic"}, fh)

    def tearDown(self):
        self.tmp.cleanup()

    def run_tool(self, profile, *extra):
        path = EXAMPLE_PUBLISHER if profile == "example-publisher" else os.path.join(BRANDS, profile + ".json")
        return subprocess.run([sys.executable, TOOL, path, self.html] + list(extra), capture_output=True, text=True)

    def read(self):
        with open(self.html, encoding="utf-8") as fh, open(self.meta, encoding="utf-8") as fm:
            return fh.read(), json.load(fm)

    def test_brand_role_is_unchanged_for_existing_profiles(self):
        self.assertEqual(self.run_tool("anthropic").returncode, 0)
        html, meta = self.read()
        self.assertIn("--brand-primary: #d97757;", html)
        self.assertNotIn("--brand-dark-", html)          # no darkVariant in that profile
        self.assertIn("--pub-primary: #000;", html)       # publisher block untouched
        self.assertEqual((meta["brand"], meta["brandCompany"]), ("anthropic", "Anthropic"))
        self.assertNotIn("publisher", meta)

    def test_dark_variant_is_emitted(self):
        self.assertEqual(self.run_tool("example-publisher").returncode, 0)
        html, _meta = self.read()
        self.assertIn("--brand-dark-background: #111820;", html)
        self.assertIn("--brand-dark-border-color: #33404D;", html)
        self.assertIn("--brand-radius: 0px;", html)

    def test_publisher_role_writes_pub_block_and_keeps_brand(self):
        self.assertEqual(self.run_tool("example-publisher", "--as", "publisher").returncode, 0)
        html, meta = self.read()
        self.assertIn("--pub-primary: #1F2933;", html)
        self.assertIn("--pub-dark-text: #FFFFFF;", html)
        self.assertIn("--brand-primary: #000;", html)     # subject block untouched
        self.assertEqual((meta["brand"], meta["publisher"], meta["publisherCompany"]),
                         ("generic", "example-publisher", "Your Publisher"))

    def test_unknown_role_is_rejected(self):
        self.assertEqual(self.run_tool("example-publisher", "--as", "sponsor").returncode, 2)
        self.assertEqual(self.read()[0], HTML)

    def test_missing_publisher_markers_fail(self):
        with open(self.html, "w", encoding="utf-8") as fh:
            fh.write(HTML.split("/* publisher:start")[0])
        self.assertEqual(self.run_tool("example-publisher", "--as", "publisher").returncode, 1)


if __name__ == "__main__":
    unittest.main()
