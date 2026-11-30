"""Tests for styles/check.py. stdlib unittest; tracked fixtures only (the styles' starters)."""

import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

from styles import check  # noqa: E402

SHEET = os.path.join(ROOT, "styles", "spreadsheet-ar", "starter")
DATA = os.path.join(ROOT, "styles", "datastory-ar", "starter")


def _rj(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _wj(path, obj):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False)


def _rt(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _wt(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def _copy(src):
    d = tempfile.mkdtemp(prefix="ms-style-")
    shutil.copytree(src, d, dirs_exist_ok=True)
    return d


def _edit_story(project, fn):
    path = os.path.join(project, "index.html")
    html = _rt(path)
    m = check.STORY_RE.search(html)
    story = json.loads(m.group(1))
    fn(story)
    html = html[:m.start(1)] + "\n" + json.dumps(story, ensure_ascii=False) + "\n    " + html[m.end(1):]
    _wt(path, html)


class RegistryTest(unittest.TestCase):
    def test_both_styles_registered(self):
        self.assertEqual(sorted(check.registry()), ["datastory-ar", "spreadsheet-ar"])

    def test_styles_and_starters_pass(self):
        for slug in check.registry():
            rep = check.check_style(slug)
            self.assertEqual(rep.errors, [], slug)

    def test_style_doc_sections_required(self):
        d = tempfile.mkdtemp()
        try:
            shutil.copytree(os.path.join(ROOT, "styles", "spreadsheet-ar"), os.path.join(d, "x"))
            doc = os.path.join(d, "x", "STYLE.md")
            text = _rt(doc).replace("## 9. Pitfalls", "## 9. Notes")
            _wt(doc, text)
            missing = [s for s in check.STYLE_SECTIONS if s not in text]
            self.assertEqual(missing, ["## 9. Pitfalls"])
        finally:
            shutil.rmtree(d)


class SharedMathTest(unittest.TestCase):
    def test_js_round_half_up(self):
        self.assertEqual(check.js_round(2.5), 3)
        self.assertEqual(check.js_round(-0.5), 0)

    def test_zoom_interpolates_in_inverse(self):
        keys = [[0, 0, 0, 1.0], [1, 0, 0, 2.0]]
        self.assertAlmostEqual(check.zoom_at(keys, 0.5), 1 / ((1 + 0.5) / 2))
        self.assertEqual(check.zoom_at(keys, 5), 2.0)

    def test_formula_evaluation(self):
        vals = {"B6": 105000.0, "B7": 75000.0, "B3": 300000.0}
        self.assertEqual(check.evaluate_formula("=SUM(B6:B7)", vals), 180000.0)
        self.assertEqual(check.evaluate_formula("=B3-SUM(B6:B7)", vals), 120000.0)
        with self.assertRaises(ValueError):
            check.evaluate_formula("=__import__('os')", vals)

    def test_shown_formats(self):
        self.assertTrue(check.shown_matches(9000 / 300000, "3%"))
        self.assertTrue(check.shown_matches(48000 / 9000, "533%"))
        self.assertTrue(check.shown_matches(291000, "291,000"))
        self.assertFalse(check.shown_matches(291000, "290,000"))

    def test_placeholders(self):
        vals = {2017: 19.9, 2021: 34.2}
        self.assertEqual(check.fill_placeholders("{v:2021}% / {v1:2017} / {d:2017:2021}", vals), "34% / 19.9 / 14")


class SpreadsheetTest(unittest.TestCase):
    def setUp(self):
        self.p = _copy(SHEET)

    def tearDown(self):
        shutil.rmtree(self.p)

    def codes(self):
        return [i["code"] for i in check.check_project(self.p).errors]

    def test_starter_clean(self):
        self.assertEqual(self.codes(), [])

    def test_wrong_result_is_caught(self):
        def f(s):
            next(e for e in s["edits"] if e["ref"] == "B16")["shown"] = "500%"
        _edit_story(self.p, f)
        self.assertIn("sheet_arithmetic", self.codes())

    def test_formula_before_its_inputs_is_caught(self):
        def f(s):
            next(e for e in s["edits"] if e["ref"] == "B11")["input"] = "=SUM(B6:B12)"
        _edit_story(self.p, f)
        self.assertIn("sheet_formula_ref", self.codes())

    def test_zoomed_out_typing_is_caught(self):
        _edit_story(self.p, lambda s: s.__setitem__("camera", [[0, 0, 0, 0.9], [40, 0, 0, 0.9]]))
        self.assertIn("sheet_unreadable", self.codes())

    def test_edit_inside_cold_open_is_caught(self):
        _edit_story(self.p, lambda s: s["edits"][0].__setitem__("t", 1.0))
        self.assertIn("sheet_edit_in_cold_open", self.codes())

    def test_hook_required_and_early(self):
        _edit_story(self.p, lambda s: s["cold_open"].__setitem__("until", 4.0))
        self.assertIn("hook_late", self.codes())
        _edit_story(self.p, lambda s: s.pop("cold_open"))
        self.assertIn("hook_missing", self.codes())

    def test_html_dir_attribute_is_caught(self):
        path = os.path.join(self.p, "index.html")
        _wt(path, _rt(path).replace('<html lang="ar"', '<html lang="ar" dir="rtl"', 1))
        self.assertIn("html_dir_attribute", self.codes())

    def test_engine_fork_is_caught(self):
        with open(os.path.join(self.p, "lib", "sheet.js"), "a", encoding="utf-8") as fh:
            fh.write("\n// local change\n")
        self.assertIn("engine_modified", self.codes())

    def test_tashkeel_is_caught(self):
        _edit_story(self.p, lambda s: s["captions"].__setitem__(0, [2.4, 6.0, "مَطعم"]))
        self.assertIn("tashkeel", self.codes())

    def test_handle_follows_identity(self):
        meta_path = os.path.join(self.p, "meta.json")
        meta = _rj(meta_path)
        meta["design_manifest"]["user_identity"]["x_handle"] = "@someone"
        _wj(meta_path, meta)
        self.assertIn("handle_mismatch", self.codes())

    def test_duration_mismatch_is_caught(self):
        _edit_story(self.p, lambda s: s.__setitem__("duration", 40))
        self.assertIn("duration_mismatch", self.codes())


class DataStoryTest(unittest.TestCase):
    def setUp(self):
        self.p = _copy(DATA)

    def tearDown(self):
        shutil.rmtree(self.p)

    def codes(self):
        return [i["code"] for i in check.check_project(self.p).errors]

    def test_starter_clean(self):
        self.assertEqual(self.codes(), [])

    def test_starter_numbers_match_the_data(self):
        story, _ = check.load_story(DATA)
        vals = {int(y): v for y, v in story["series"]}
        self.assertEqual(check.fill_placeholders("{v:1990}|{v:2016}|{v:2017}|{v:2021}|{d:2017:2021}|{v:2025}", vals),
                         "15|23|20|34|14|34")

    def test_missing_source_is_caught(self):
        os.remove(os.path.join(self.p, "data", "source.json"))
        self.assertIn("data_no_source", self.codes())

    def test_source_without_licence_is_caught(self):
        path = os.path.join(self.p, "data", "source.json")
        src = _rj(path)
        src["licence"] = ""
        _wj(path, src)
        self.assertIn("data_source_field", self.codes())

    def test_edited_series_is_caught(self):
        _edit_story(self.p, lambda s: s["series"][-1].__setitem__(1, 40.0))
        self.assertIn("data_series_mismatch", self.codes())

    def test_typed_percentage_is_caught(self):
        _edit_story(self.p, lambda s: s["captions"][3].__setitem__(2, "واستقرت بعدها حول 34%"))
        self.assertIn("data_typed_number", self.codes())

    def test_placeholder_outside_series_is_caught(self):
        _edit_story(self.p, lambda s: s["notes"][0].__setitem__("text", "{v:1980}% عام 1980"))
        self.assertIn("data_placeholder_year", self.codes())

    def test_note_before_its_mark_is_caught(self):
        _edit_story(self.p, lambda s: s["notes"][2].__setitem__("t", 5.0))
        self.assertIn("data_note_early", self.codes())

    def test_missing_landing_is_caught(self):
        _edit_story(self.p, lambda s: s["marks"].pop())
        self.assertIn("data_mark_missing", self.codes())

    def test_truncated_axis_is_caught(self):
        _edit_story(self.p, lambda s: s["axis"].__setitem__("y", [10, 40]))
        self.assertIn("data_axis_zero", self.codes())

    def test_unreadable_zoom_is_caught(self):
        _edit_story(self.p, lambda s: s["camera"].__setitem__(-1, [29, 525, 900, 0.8]))
        self.assertIn("data_unreadable", self.codes())

    def test_source_line_names_licence(self):
        _edit_story(self.p, lambda s: s.__setitem__("source_line", "المصدر: البنك الدولي"))
        self.assertIn("data_source_line", self.codes())


class InitTest(unittest.TestCase):
    def test_init_copies_starter_and_refuses_non_empty(self):
        d = tempfile.mkdtemp()
        try:
            dest = os.path.join(d, "v")
            check.init_project("spreadsheet-ar", dest)
            self.assertEqual(check.check_project(dest).errors, [])
            with self.assertRaises(FileExistsError):
                check.init_project("spreadsheet-ar", dest)
            with self.assertRaises(KeyError):
                check.init_project("nope", os.path.join(d, "w"))
        finally:
            shutil.rmtree(d)


class EngineContractTest(unittest.TestCase):
    """The checker mirrors engine maths; keep the two in step."""

    def test_engines_use_inverse_zoom_and_smoothstep(self):
        for path in ("spreadsheet-ar/starter/lib/sheet.js", "datastory-ar/starter/lib/datastory.js"):
            src = _rt(os.path.join(ROOT, "styles", path))
            self.assertIn("u * u * (3 - 2 * u)", src, path)
            self.assertTrue(re.search(r"1 / lerp\(1 / \w+, 1 / \w+, u\)", src), path)
            self.assertIn('addEventListener("hf-seek"', src, path)

    def test_placeholder_syntax_matches_engine(self):
        src = _rt(os.path.join(ROOT, "styles", "datastory-ar/starter/lib/datastory.js"))
        self.assertIn(r"/\{(v1?|d):(\d{4})(?::(\d{4}))?\}/g", src)
        self.assertEqual(check.PLACEHOLDER.pattern, r"\{(v1?|d):(\d{4})(?::(\d{4}))?\}")


if __name__ == "__main__":
    unittest.main()
