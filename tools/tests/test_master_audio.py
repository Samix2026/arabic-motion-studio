"""Tests for tools/master-audio.py.

Run:
  python3 -m pytest -q tools/tests

The test builds an 8 s colour video with quiet, level-varying pink noise, masters
it to -16 LUFS, and checks that linear mode ran (no compression), the delivered
loudness, the true peak and that the video stream was copied, not encoded again.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "master-audio.py"


def ffmpeg_encoder(name: str) -> bool:
    out = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return name in out


def measure(path: Path) -> dict:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-vn",
                        "-filter_complex", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    summary = p.stderr[p.stderr.rfind("Summary:"):]
    get = lambda key: re.search(rf"{key}:\s+(-?[\d.]+|-inf)", summary)
    value = lambda key: get(key).group(1) if get(key) else "?"
    return {"I": float(value("I")), "Peak": float(value("Peak"))}


def stream(path: Path, selector: str) -> dict:
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", selector,
                        "-show_entries", "stream=codec_name,bit_rate,sample_rate",
                        "-of", "json", str(path)], capture_output=True, text=True, check=True)
    return json.loads(p.stdout)["streams"][0]


class MasterAudioTest(unittest.TestCase):
    def setUp(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("ffmpeg/ffprobe not installed")
        self.tmp = tempfile.TemporaryDirectory(prefix="ms-master-")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def make_input(self) -> Path:
        codec = "libx264" if ffmpeg_encoder("libx264") else "mpeg4"
        path = self.dir / "in.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=navy:s=320x180:r=30:d=8",
             # Seeded pink noise whose level alternates every 2 s, so the measured
             # loudness range is above 0. A steady tone measures LRA 0, and
             # ffmpeg's loudnorm then refuses linear mode and compresses instead,
             # which would hide the property this test exists to check.
             "-f", "lavfi", "-i", "anoisesrc=color=pink:seed=7:sample_rate=48000:duration=8:amplitude=0.05",
             "-filter:a", "volume='if(lt(mod(t,4),2),1,0.4)':eval=frame",
             "-c:v", codec, "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-shortest", str(path)],
            check=True, capture_output=True)
        return path

    def test_masters_to_default_target_and_copies_video(self):
        source = self.make_input()
        before = measure(source)
        self.assertLess(before["I"], -20.0, "the fixture should start well below the target")

        output = self.dir / "out.mp4"
        p = subprocess.run([sys.executable, str(TOOL), str(source), "--target", "-16", "--out", str(output)],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("pass 1:", p.stdout)
        self.assertIn("re-measured", p.stdout)
        self.assertIn("normalization_type=linear", p.stdout, "the mix must not be compressed")
        self.assertNotIn("dynamic mode ran", p.stdout)

        after = measure(output)
        self.assertGreaterEqual(after["I"], -17.0)
        self.assertLessEqual(after["I"], -15.0)
        self.assertLessEqual(after["Peak"], -1.0)

        video_in, video_out = stream(source, "v:0"), stream(output, "v:0")
        self.assertEqual(video_in["codec_name"], video_out["codec_name"])
        self.assertAlmostEqual(int(video_in["bit_rate"]) / int(video_out["bit_rate"]), 1.0, delta=0.05,
                               msg="the video stream must be copied, not encoded again")
        self.assertEqual(stream(output, "a:0")["sample_rate"], "48000")

    def test_default_output_is_next_to_the_input(self):
        source = self.make_input()
        p = subprocess.run([sys.executable, str(TOOL), str(source), "--target", "-16"],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.dir / "in-master.mp4").is_file())


if __name__ == "__main__":
    unittest.main()
