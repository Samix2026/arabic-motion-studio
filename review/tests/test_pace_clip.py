"""pace-clip: weakest and strongest windows of one render, side by side at half speed.

Run:  python3 -m unittest discover -s review/tests -v
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_ROOT))

from review import analyzer, process, revision, vision  # noqa: E402
from review import cli as review_cli  # noqa: E402

_FIXTURE = os.path.join(_ROOT, "tests", "fixtures", "mini_project")  # 8 s composition
HAS_FFMPEG = bool(shutil.which("ffmpeg"))


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + list(args), check=True)


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg required")
class TestPaceClip(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="paceclip-")
        self.project = os.path.join(self.tmp, "proj")
        shutil.copytree(_FIXTURE, self.project)
        self.out = os.path.join(self.tmp, "out")
        self._orig = revision._STATE_DIR
        revision._STATE_DIR = os.path.join(self.tmp, "state")
        os.makedirs(revision._STATE_DIR)

    def tearDown(self):
        revision._STATE_DIR = self._orig
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _render(self, seconds=8, name="render.mp4") -> str:
        """Box moves 0-1 s, holds 1-6.5 s, moves again 6.5 s to the end."""
        out = os.path.join(self.tmp, name)
        ffmpeg("-f", "lavfi", "-i", "color=c=black:s=320x180:d=%s:r=30" % seconds,
               "-f", "lavfi", "-i", "color=c=white:s=60x60:d=%s:r=30" % seconds,
               "-filter_complex",
               "[0][1]overlay=x='if(lt(t,1),t*100,if(lt(t,6.5),100,100+(t-6.5)*100))':y=60",
               "-t", str(seconds), "-pix_fmt", "yuv420p", out)
        return out

    def test_clip_holds_two_weakest_and_the_strongest_window_at_half_speed(self):
        res = vision.build_pace_clip(self.project, self._render(), self.out)
        self.assertEqual(3, res["panels"])
        self.assertTrue(os.path.isfile(res["path"]))
        stream = process.probe_media(res["path"])["streams"][0]
        self.assertGreater(stream["width"], 2 * stream["height"])  # three panels side by side
        self.assertAlmostEqual(2.8, float(process.probe_media(res["path"])["format"]["duration"]), delta=0.25)
        weakest = res["pace"]["weakest"][0]
        self.assertGreaterEqual(weakest["start"], 0.9)
        self.assertLessEqual(weakest["end"], 6.6)

    def test_windows_match_the_review_report(self):
        render = self._render()
        os.makedirs(os.path.join(self.project, "renders"))
        shutil.copy(render, os.path.join(self.project, "renders", "video.mp4"))
        reported = analyzer.analyze(self.project)["measurements"]["rendered"]["pace"]
        self.assertEqual(reported, vision.build_pace_clip(self.project, render, self.out)["pace"])

    def test_refuses_to_write_inside_the_project(self):
        with self.assertRaises(ValueError):
            vision.build_pace_clip(self.project, self._render(), os.path.join(self.project, "pace"))

    def test_refuses_an_out_dir_that_is_a_symlink_into_the_project(self):
        inside = os.path.join(self.project, "pace-here")
        os.makedirs(inside)
        link = os.path.join(self.tmp, "looks-outside")
        os.symlink(inside, link)
        with self.assertRaises(ValueError):
            vision.build_pace_clip(self.project, self._render(), link)
        self.assertEqual([], os.listdir(inside))

    def test_refuses_to_overwrite_through_a_pace_mp4_symlink(self):
        victim = os.path.join(self.project, "index.html")
        with open(victim, "rb") as fh:
            before = fh.read()
        os.makedirs(self.out)
        os.symlink(victim, os.path.join(self.out, "pace.mp4"))
        with self.assertRaises(ValueError):
            vision.build_pace_clip(self.project, self._render(), self.out)
        with open(victim, "rb") as fh:
            self.assertEqual(before, fh.read())

    def test_refuses_a_render_too_short_for_one_window(self):
        with self.assertRaises(ValueError):
            vision.build_pace_clip(self.project, self._render(seconds=2, name="short.mp4"), self.out)

    def test_cli_writes_the_clip_and_reports_the_windows(self):
        rc = review_cli.main(["pace-clip", self.project, "--render", self._render(), "--out", self.out])
        self.assertEqual(0, rc)
        self.assertTrue(os.path.isfile(os.path.join(self.out, "pace.mp4")))

    def test_cli_fails_cleanly_without_a_render_file(self):
        rc = review_cli.main(["pace-clip", self.project, "--render",
                              os.path.join(self.tmp, "missing.mp4"), "--out", self.out])
        self.assertEqual(1, rc)


if __name__ == "__main__":
    unittest.main(verbosity=2)
