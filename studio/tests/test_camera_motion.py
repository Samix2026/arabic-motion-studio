"""Camera vocabulary (lib/motion.js MS.camera.*).

1. Node harness (needs node): every move targets the scene's .camera wrapper, never
   the scene's text; handheld is seeded and repeatable; sizes and sweeps follow the
   speed presets.
2. Browser determinism (needs the pinned tracer and a local GSAP build): the same
   fixture traced twice gives identical frames. GSAP is not bundled in the
   repository (NOTICE), so point MS_GSAP_JS at a local gsap.min.js 3.14.2; the test
   skips explicitly otherwise. No network access.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from studio import trace as T  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "camera_project"
MOTION = ROOT / "templates" / "tech-news-ar" / "lib" / "motion.js"
GSAP = os.environ.get("MS_GSAP_JS")
CTX = {"fps": 30, "width": 320, "height": 180, "duration": 3.0, "frames": 90}
SELECTORS = {"camera": "#scene1 .camera"}

HARNESS = r"""
const fs = require("fs"), vm = require("vm");
function el(name, cls) {
  return { name, classList: { contains: (c) => (cls || []).includes(c) },
           closest: (s) => (s === ".clip" && name !== "orphan" ? scene : null),
           querySelector: (s) => (s === ".camera" && name === "scene" ? camera : null) };
}
const scene = el("scene", ["clip"]), camera = el("camera", ["camera"]), text = el("text");
text.closest = (s) => (s === ".clip" ? scene : null);
const nodes = { "#scene1": scene, "#t": text, "#a": text, "#b": camera };
const calls = [];
const rec = (kind) => (t, a, b, c) => calls.push({ kind, target: Array.isArray(t) ? t.map(x => x.name) : t.name,
  a: JSON.parse(JSON.stringify(a || null)), b: JSON.parse(JSON.stringify(b || null)), at: c });
const sb = { document: { querySelector: (s) => nodes[s] || null, querySelectorAll: () => [] },
             console: { warn: () => calls.push({ kind: "warn" }) }, Math, JSON, Array, Object };
sb.window = sb; sb.self = sb;
vm.createContext(sb);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), sb);
const rec2 = (kind) => (t, a, at) => calls.push({ kind, target: t.name, a: JSON.parse(JSON.stringify(a)), at });
const MS = sb.MS, tl = { fromTo: rec("fromTo"), to: rec2("to"), set: rec2("set") };
for (const [m, o] of JSON.parse(process.argv[3])) MS.camera[m](tl, o.target || "#scene1", 1, 2, o);
console.log(JSON.stringify(calls));
"""


def _run(moves):
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as fh:
        fh.write(HARNESS)
    try:
        out = subprocess.run(["node", fh.name, str(MOTION), json.dumps(moves)], capture_output=True, text=True,
                             timeout=30)
    finally:
        os.unlink(fh.name)
    if out.returncode != 0:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "node required")
class CameraVocabularyTest(unittest.TestCase):
    MOVES = ["pullBack", "pan", "tilt", "truck", "dolly", "zoom", "crane", "handheld", "crashZoom"]

    def test_every_move_targets_the_camera_wrapper(self):
        calls = _run([[m, {"speed": "medium"}] for m in self.MOVES])
        self.assertEqual(len(calls), len(self.MOVES))
        self.assertEqual({c["target"] for c in calls}, {"camera"})
        self.assertEqual({c["at"] for c in calls}, {1})

    def test_text_inside_the_scene_resolves_to_its_camera(self):
        self.assertEqual(_run([["pan", {"target": "#t"}]])[0]["target"], "camera")

    def test_handheld_is_seeded_and_repeatable(self):
        a = _run([["handheld", {"seed": 7}]])[0]
        b = _run([["handheld", {"seed": 7}]])[0]
        c = _run([["handheld", {"seed": 8}]])[0]
        self.assertEqual(a, b)
        self.assertNotEqual(a["a"]["keyframes"], c["a"]["keyframes"])
        self.assertTrue(all(abs(k["x"]) <= 4 and abs(k["y"]) <= 4 for k in a["a"]["keyframes"]))

    def test_speed_presets(self):
        slow, fast = (_run([["zoom", {"speed": s}]])[0]["b"]["scale"] for s in ("slow", "fast"))
        self.assertAlmostEqual(slow, 1 + 0.08 * 2)
        self.assertAlmostEqual(fast, 1.5)          # 0.30 x 2 s capped at +0.5
        pan = _run([["pan", {"speed": "slow", "direction": "left"}]])[0]["b"]["xPercent"]
        self.assertAlmostEqual(pan, 100 * 2 / 6)

    def test_rack_focus_needs_both_planes(self):
        self.assertEqual(_run([["rackFocus", {}]]), [{"kind": "warn"}])
        calls = _run([["rackFocus", {"from": "#a", "to": "#b", "blur": 6}]])
        self.assertEqual([c["b"]["filter"] for c in calls], ["blur(6px)", "blur(0px)"])


@unittest.skipUnless(GSAP and os.path.isfile(GSAP), "set MS_GSAP_JS to a local gsap.min.js (3.14.2)")
class CameraMotionDeterminismTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ms-camera-")
        self.project = Path(self.tmp.name) / "camera"
        shutil.copytree(FIXTURE, self.project)
        lib = self.project / "lib"
        lib.mkdir()
        shutil.copy(MOTION, lib / "motion.js")
        shutil.copy(GSAP, lib / "gsap.min.js")

    def tearDown(self):
        self.tmp.cleanup()

    def test_two_traces_of_the_same_hash_match_frame_by_frame(self):
        available = T.availability(str(self.project))
        if not available["available"]:
            self.skipTest(available["reason"])
        first = T.get_trace(str(self.project), CTX, SELECTORS, refresh=True)
        second = T.get_trace(str(self.project), CTX, SELECTORS, refresh=True)
        self.assertEqual(first["status"], "traced", first["reason"])
        self.assertEqual(second["status"], "traced", second["reason"])
        self.assertEqual(first["trace"]["composition_hash"], second["trace"]["composition_hash"])
        self.assertEqual(json.dumps(first["trace"]["tracks"], sort_keys=True),
                         json.dumps(second["trace"]["tracks"], sort_keys=True),
                         "the same composition hash must produce identical frames")
        moved = [k for k, v in first["trace"]["tracks"].items()
                 if k.startswith("camera.") and len({json.dumps(x) for x in v}) > 1]
        self.assertTrue(moved, "the .camera wrapper should carry the three moves: %s" % sorted(
            first["trace"]["tracks"]))


if __name__ == "__main__":
    unittest.main()
