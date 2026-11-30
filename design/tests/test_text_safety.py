"""Arabic typography and animated text safety tests (stdlib unittest).

Run:  python3 -m unittest discover -s design/tests -v
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)

from design import text_safety as ts  # noqa: E402



def _project(html: str) -> str:
    d = tempfile.mkdtemp()
    with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(html)
    return d


def _page(body: str, script: str = "", style: str = "") -> str:
    return ("<!doctype html><html lang=\"ar\"><head><meta charset=\"UTF-8\"><title>x</title>"
            "<style>%s</style></head><body><div id=\"root\" data-composition-id=\"main\" "
            "data-start=\"0\" data-duration=\"3\">%s</div><script>%s</script></body></html>"
            % (style, body, script))


class InkBoundsTests(unittest.TestCase):
    W, H = 1920, 1080

    def _frame(self, boxes):
        buf = bytearray([250]) * (self.W * self.H)
        for x0, x1, y0, y1 in boxes:
            for y in range(y0, y1):
                buf[y * self.W + x0:y * self.W + x1] = bytes([20]) * (x1 - x0)
        return bytes(buf)

    def test_chrome_band_ignored(self):
        b = ts.ink_bounds(self._frame([(100, 300, 40, 60)]), self.W, self.H)
        self.assertIsNone(b)

    def test_text_bounds_measured(self):
        b = ts.ink_bounds(self._frame([(1850, 1899, 200, 260)]), self.W, self.H)
        self.assertEqual((b[0], b[1]), (1850, 1898))

    def test_margin_violation_right_and_left(self):
        self.assertEqual(ts.margin_violations((100, 1820, 0, 0), self.W, 100), [])
        self.assertEqual(len(ts.margin_violations((70, 1852, 0, 0), self.W, 100)), 2)
        self.assertEqual(len(ts.margin_violations((70, 1920, 0, 0), self.W, 100)), 2)


class StaticScanTests(unittest.TestCase):
    def _codes(self, project):
        return [(f["severity"], f["code"]) for f in ts.static_findings(project)]

    def test_clean_document_has_no_errors(self):
        p = _project(_page('<p id="t" class="h">نص واضح</p>'))
        self.assertFalse([c for c in self._codes(p) if c[0] == "ERROR"])

    def test_mask_reveal_on_text_is_error(self):
        p = _project(_page('<p id="t">نص</p>',
                           'MS.enter.maskReveal(tl, "#t", 0, { start: 0.65, duration: 0.9 });'))
        self.assertIn(("ERROR", "text_clip_reveal"), self._codes(p))

    def test_clip_path_tween_on_text_is_error(self):
        p = _project(_page('<p id="t">نص</p>',
                           'tl.fromTo("#t", { clipPath: "inset(0 0 0 35%)" }, { clipPath: "inset(0 0 0 0)" }, 0);'))
        self.assertIn(("ERROR", "text_clip_reveal"), self._codes(p))

    def test_mask_reveal_from_hidden_is_transient_warning(self):
        p = _project(_page('<p id="t">نص</p>', 'MS.enter.maskReveal(tl, "#t", 4.2, { duration: 0.7 });'))
        codes = self._codes(p)
        self.assertIn(("WARNING", "text_clip_transient"), codes)
        self.assertNotIn(("ERROR", "text_clip_reveal"), codes)

    def test_mask_out_is_transient_warning(self):
        p = _project(_page('<p id="t">نص</p>', 'MS.exit.maskOut(tl, "#t", 9);'))
        self.assertEqual(self._codes(p), [("WARNING", "text_clip_transient")])

    def test_explicit_start_zero_is_transient(self):
        p = _project(_page('<p id="t">نص</p>', 'MS.enter.maskReveal(tl, "#t", 0, { start: 0, duration: 0.8 });'))
        self.assertEqual(self._codes(p), [("WARNING", "text_clip_transient")])

    def test_clip_tween_hidden_to_open_is_transient(self):
        p = _project(_page('<p id="t">نص</p>',
                           'tl.fromTo("#t", { clipPath: "inset(0% 0% 0% 100%)" }, { clipPath: "inset(0% 0% 0% 0%)", duration: 0.6 }, 2);'))
        self.assertEqual(self._codes(p), [("WARNING", "text_clip_transient")])

    def test_clip_tween_ending_partial_is_error(self):
        p = _project(_page('<p id="t">نص</p>',
                           'tl.to("#t", { clipPath: "inset(0% 0% 0% 40%)", duration: 0.6 }, 2);'))
        self.assertIn(("ERROR", "text_clip_reveal"), self._codes(p))

    def test_clip_on_non_text_is_ignored(self):
        p = _project(_page('<div id="m"><img src="a.png"></div>', 'MS.enter.maskReveal(tl, "#m", 0, { start: 0.6 });'))
        self.assertFalse([c for c in self._codes(p) if c[1].startswith("text_clip")])

    def test_overflow_hidden_on_text_is_error(self):
        p = _project(_page('<p id="t" style="overflow:hidden">نص</p>'))
        self.assertIn(("ERROR", "text_concealment"), self._codes(p))

    def test_ellipsis_on_text_is_error(self):
        p = _project(_page('<p id="t" class="c">نص</p>', style=".c{text-overflow:ellipsis}"))
        self.assertIn(("ERROR", "text_concealment"), self._codes(p))

    def test_root_overflow_hidden_is_allowed(self):
        p = _project(_page('<p id="t">نص</p>', style="#root{overflow:hidden}"))
        self.assertFalse([c for c in self._codes(p) if c[0] == "ERROR"])

    def test_mixed_script_needs_isolation(self):
        bad = _project(_page('<p>المصدر: Anthropic</p>'))
        good = _project(_page('<p>المصدر: <bdi class="lat">Anthropic</bdi></p>'))
        self.assertIn(("WARNING", "bidi_reorder_risk"), self._codes(bad))
        self.assertNotIn(("WARNING", "bidi_reorder_risk"), self._codes(good))


if __name__ == "__main__":
    unittest.main()
