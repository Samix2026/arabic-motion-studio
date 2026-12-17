"""The last scene may keep a longer clean static ending than the other scenes.

Run:  python3 -m unittest discover -s review/tests -v
"""

from __future__ import annotations

import json
import os
import re
import sys
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_ROOT))

from review import analyzer, reviewer  # noqa: E402
from review.tests.test_review import ReviewTestBase  # noqa: E402

# Fixture: scene 1 holds 0.1 s, scene 2 (the last) holds 3.2 s.


def _rules(**timing):
    rules = json.loads(json.dumps(analyzer.load_rules()))
    rules["timing"].update(timing)
    return rules


def _static_findings(report):
    return {f["scene"] for f in report["findings"]
            if f["category"] == "scene_pacing" and "static" in f["description"].lower()}


class TestFinalSceneHold(ReviewTestBase):
    def test_defaults_allow_a_longer_final_hold(self):
        timing = analyzer.load_rules()["timing"]
        self.assertEqual(1.5, timing["final_scene_max_static_hold_seconds"])
        self.assertEqual(1.2, timing["final_scene_target_static_hold_seconds"])

    def test_final_hold_within_its_own_limit_is_not_flagged(self):
        report = analyzer.analyze(self.project, rules=_rules(final_scene_max_static_hold_seconds=3.5))
        self.assertNotIn(2, _static_findings(report))

    def test_final_hold_over_its_own_limit_is_flagged(self):
        report = analyzer.analyze(self.project, rules=_rules(final_scene_max_static_hold_seconds=3.0))
        self.assertIn(2, _static_findings(report))

    def test_other_scenes_keep_the_standard_limit(self):
        report = analyzer.analyze(self.project, rules=_rules(
            final_scene_max_static_hold_seconds=3.5, max_static_hold_seconds=0.05))
        self.assertEqual({1}, _static_findings(report))

    def test_final_scene_trim_stops_at_the_final_target_not_the_standard_one(self):
        report = analyzer.analyze(self.project)
        proposals, _notes = reviewer.review(self.project, report)
        p = next(p for p in proposals if p["operation"]["type"] == "adjust_scene_duration"
                 and p["operation"]["scene"] == 2)
        self.assertAlmostEqual(2.5, p["operation"]["to"], places=3)  # 4.5 - (3.2 - 1.2)


class TestFinalSceneFollowsTheTimeline(ReviewTestBase):
    """The closing scene is the one that ends last, not the last <section> in the HTML."""

    def setUp(self):
        super().setUp()
        path = os.path.join(self.project, "index.html")
        with open(path, encoding="utf-8") as fh:
            html = fh.read()
        first, second = re.findall(r"<section\b.*?</section>", html, re.S)[:2]
        html = html.replace(first, "__FIRST__").replace(second, first).replace("__FIRST__", second)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(html)

    def _index_of(self, report, scene_id):
        return next(s["index"] for s in report["measurements"]["scenes"] if s["id"] == scene_id)

    def test_relaxed_limit_goes_to_the_scene_that_ends_last(self):
        report = analyzer.analyze(self.project, rules=_rules(
            final_scene_max_static_hold_seconds=3.5, max_static_hold_seconds=0.05))
        self.assertEqual({self._index_of(report, "scene1")}, _static_findings(report))

    def test_final_target_applies_to_the_scene_that_ends_last(self):
        report = analyzer.analyze(self.project)
        proposals, _notes = reviewer.review(self.project, report)
        p = next(p for p in proposals if p["operation"]["type"] == "adjust_scene_duration")
        self.assertEqual(self._index_of(report, "scene2"), p["operation"]["scene"])
        self.assertAlmostEqual(2.5, p["operation"]["to"], places=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
