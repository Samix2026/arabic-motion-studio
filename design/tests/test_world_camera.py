"""World camera (lib/world.js) tests (stdlib unittest).

Run:  python3 -m unittest discover -s design/tests -v
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)

from review import htmlmodel  # noqa: E402

WORLD = os.path.join(_ROOT, "templates", "tech-news-ar", "lib", "world.js")
HARNESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "world_harness.js")


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _sha(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _run(scenario: str) -> dict:
    res = subprocess.run(["node", HARNESS, WORLD, scenario], capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


def _timeline(out: dict, kind=None):
    return [c for c in out["calls"] if c["kind"] in (("set", "to") if kind is None else (kind,))]


class TestWorldCopies(unittest.TestCase):
    def test_every_lib_ships_the_same_world_js(self):
        libs = [os.path.dirname(p) for p in glob.glob(os.path.join(_ROOT, "templates", "**", "lib", "motion.js"),
                                                     recursive=True)]
        self.assertGreaterEqual(len(libs), 5)
        for lib in libs:
            copy = os.path.join(lib, "world.js")
            self.assertTrue(os.path.isfile(copy), "missing: %s" % copy)
            self.assertEqual(_sha(WORLD), _sha(copy), "drift: %s" % copy)

    def test_runtime_never_touches_pixels_network_or_clocks(self):
        js = _read(WORLD)
        for token in ("getImageData", "putImageData", "toDataURL", "toBlob", "getContext",
                      "fetch(", "XMLHttpRequest", "Math.random", "Date.now", "new Date",
                      "performance.now", "setTimeout", "requestAnimationFrame", "repeat: -1",
                      ".src =", "</script"):
            self.assertNotIn(token, js)

    def test_notice_credits_the_design_source(self):
        notice = _read(os.path.join(_ROOT, "NOTICE"))
        self.assertIn("video-explainer", notice)
        self.assertIn("MIT", notice)

    @unittest.skipUnless(shutil.which("node"), "node required")
    def test_world_js_syntax(self):
        res = subprocess.run(["node", "--check", WORLD], capture_output=True, text=True)
        self.assertEqual(0, res.returncode, res.stderr)


@unittest.skipUnless(shutil.which("node"), "node required")
class TestWorldTextFade(unittest.TestCase):
    """Text on the world layer fades at the safe margin and is withheld past it."""

    @classmethod
    def setUpClass(cls):
        cls.rec = [c for c in _run("fade")["calls"] if c["kind"] == "fade"][0]

    def test_text_inside_is_untouched(self):
        self.assertEqual(self.rec["atMount"][0], ["", ""])

    def test_text_in_the_band_is_faded(self):
        self.assertEqual(self.rec["atMount"][1], ["opacity(0.500)", ""])

    def test_text_crossing_the_margin_is_withheld_and_hidden(self):
        self.assertEqual(self.rec["atMount"][2], ["opacity(0.000)", "hidden"])

    def test_text_past_the_frame_edge_is_withheld(self):
        self.assertEqual(self.rec["atMount"][3], ["opacity(0.000)", "hidden"])

    def test_every_render_recomputes_and_restores(self):
        self.assertEqual(self.rec["renders"], 1)
        self.assertEqual(self.rec["afterRender"][2], ["", ""])


@unittest.skipUnless(shutil.which("node"), "node required")
class TestWorldBehaviour(unittest.TestCase):
    def test_mount_styles_and_pose_at_time_zero(self):
        out = _run("move")
        self.assertEqual("hidden", out["mountStyle"]["view"]["overflow"])
        self.assertEqual("50%", out["mountStyle"]["pivot"]["left"])
        self.assertEqual("visible", out["mountStyle"]["world"]["overflow"])
        sets = [c for c in _timeline(out, "set") if c["at"] == 0]
        world0 = next(c for c in sets if c["target"] == "world")
        pivot0 = next(c for c in sets if c["target"] == "pivot")
        self.assertEqual({"x": -10, "y": -20}, world0["vars"])
        self.assertEqual(1.5, pivot0["vars"]["scale"])

    def test_move_to_inverts_world_position_and_scales_pivot(self):
        tos = _timeline(_run("move"), "to")
        world = next(c for c in tos if c["target"] == "world")
        pivot = next(c for c in tos if c["target"] == "pivot")
        self.assertEqual((-300, 400, 2), (world["vars"]["x"], world["vars"]["y"], world["at"]))
        self.assertEqual(0.6, pivot["vars"]["scale"])
        self.assertEqual(1.1, world["vars"]["duration"])

    def test_whip_is_fast_and_only_moves_what_was_asked(self):
        tos = _timeline(_run("whip"), "to")
        self.assertEqual(1, len(tos), "x only: no pivot tween")
        self.assertEqual(0.55, tos[0]["vars"]["duration"])
        self.assertEqual("expo.inOut", tos[0]["vars"]["ease"])
        self.assertNotIn("y", tos[0]["vars"])

    def test_focus_centres_and_fits_a_place(self):
        tos = _timeline(_run("focus"), "to")
        world = next(c for c in tos if c["target"] == "world")
        pivot = next(c for c in tos if c["target"] == "pivot")
        self.assertAlmostEqual(-300, world["vars"]["x"])
        self.assertAlmostEqual(400, world["vars"]["y"])
        self.assertAlmostEqual(2.7, pivot["vars"]["scale"])  # min(1080*.5/200, 1920*.5/100)
        self.assertNotIn("rotation", pivot["vars"])

    def test_dive_portal_jumps_at_the_peak(self):
        calls = _timeline(_run("dive"))
        peak = next(c for c in calls if c["kind"] == "to" and c["vars"].get("scale") == 5)
        jump = next(c for c in calls if c["kind"] == "set" and c["at"] == 4.5)
        out = next(c for c in calls if c["kind"] == "to" and c["vars"].get("scale") == 1.2)
        self.assertEqual(4, peak["at"])
        self.assertEqual({"x": -900, "y": -50}, jump["vars"])
        self.assertEqual(4.5, out["at"])

    def test_shake_is_deterministic_and_ends_at_rest(self):
        a, b = _run("shake"), _run("shake")
        self.assertEqual(a, b)
        shake = next(c for c in _timeline(a, "to") if "keyframes" in c["vars"])
        frames = shake["vars"]["keyframes"]
        self.assertEqual({"x": 0, "y": 0}, frames[-1])
        self.assertTrue(all(abs(f["x"]) <= 10 for f in frames))
        self.assertEqual(0.4, shake["vars"]["duration"])

    def test_unmounted_view_fails_loudly(self):
        calls = _run("unmounted")["calls"]
        self.assertIn("mount(tl", calls[0]["message"])


class TestWorldReviewParsing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="world-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _parse(self, script: str):
        html = ('<html><body><div id="root" data-composition-id="main" data-width="1080" data-height="1920">'
                '<section class="clip" data-start="0" data-duration="4"><div id="world-view"></div></section>'
                '<section class="clip" data-start="4" data-duration="4"></section></div>'
                '<script src="lib/motion.js"></script><script src="lib/world.js"></script>'
                '<script>%s</script></body></html>' % script)
        with open(os.path.join(self.tmp, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(html)
        return htmlmodel.parse(self.tmp)

    def test_camera_calls_count_as_scene_motion(self):
        model = self._parse('MS.world.mount(tl, "#world-view", {scale: 1});'
                            'MS.world.focus(tl, "#world-view", 0.5, {target: "#shop", duration: 1.4});'
                            'MS.world.whipTo(tl, "#world-view", 4.2, {x: 900});')
        self.assertTrue(model.motion_parse_complete, model.unparsed_motion)
        events = sorted(model.events, key=lambda e: e.start)
        self.assertEqual(["helper:world.focus", "helper:world.whipTo"], [e.source for e in events])
        self.assertAlmostEqual(1.4, events[0].duration)
        self.assertAlmostEqual(0.55, events[1].duration)
        for scene in model.scenes:
            self.assertEqual(htmlmodel.MOTION_DETECTED, model.motion_state(scene))

    def test_world_loaded_without_calls_is_not_assumed_static(self):
        model = self._parse('MS.world.mount(tl, "#world-view", {});')
        self.assertFalse(model.motion_parse_complete)


if __name__ == "__main__":
    unittest.main()
