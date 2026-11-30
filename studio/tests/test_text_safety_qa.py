"""Arabic text-safety post-render QA: the production trace gate and safe-zone plumbing.

An unusable browser trace (missing, malformed, stale composition or media, truncated,
incomplete geometry) is a blocking ERROR in production; the safe zone comes from
meta.json and reaches the checker unchanged. Render regressions on real videos are
kept out of the repository (they depend on project-specific renders).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)

from studio import prerender  # noqa: E402
from studio import production as P, trace as trace_mod  # noqa: E402


class TraceGateTests(unittest.TestCase):
    """Production mode: unusable browser trace geometry is a blocking ERROR, never a WARNING."""

    def setUp(self):
        self.proj = tempfile.mkdtemp(prefix="ts-gate-")
        with open(os.path.join(self.proj, "index.html"), "w", encoding="utf-8") as fh:
            fh.write("<!doctype html><html><body></body></html>")
        os.makedirs(os.path.join(self.proj, "production"))
        self.ctx = {"fps": 30, "width": 1920, "height": 1080, "frames": 3, "scenes": []}

    def tearDown(self):
        shutil.rmtree(self.proj, ignore_errors=True)

    def _doc(self, **over):
        doc = {"schema": trace_mod.SCHEMA, "composition_hash": trace_mod.composition_hash(self.proj),
               "media_fingerprint": P.media_fingerprint(self.proj),
               "frames": 3, "truncated": 0, "elements": [{"key": "t", "reason": "animated"}],
               "tracks": {"t.alpha": [[0, 1]]},
               "boxes": {"t": {"x": [[0, 1]], "y": [[0, 1]], "w": [[0, 1]], "h": [[0, 1]]}}}
        doc.update(over)
        return doc

    def _write(self, content):
        path = trace_mod.trace_path(self.proj)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content if isinstance(content, str) else json.dumps(content))

    def _problem(self):
        return P.load_text_safety_trace(self.proj, self.ctx)[1]

    def test_missing_trace_is_reported(self):
        self.assertIn("missing", self._problem())

    def test_malformed_json_is_reported(self):
        self._write("{not json")
        self.assertIn("malformed", self._problem())

    def test_non_object_trace_is_reported(self):
        self._write("[1, 2]")
        self.assertIn("malformed", self._problem())

    def test_legacy_schema_is_reported(self):
        self._write(self._doc(schema=1))
        self.assertIn("schema", self._problem())

    def test_stale_composition_is_reported(self):
        self._write(self._doc(composition_hash="0" * 64))
        self.assertIn("stale", self._problem())

    def test_truncated_trace_is_reported(self):
        self._write(self._doc(truncated=2))
        self.assertIn("truncated", self._problem())

    def test_frame_count_mismatch_is_reported(self):
        self._write(self._doc(frames=4))
        self.assertIn("frames", self._problem())

    def test_missing_box_geometry_is_reported(self):
        self._write(self._doc(boxes={}))
        self.assertIn("box geometry", self._problem())

    def test_partial_box_geometry_is_reported(self):
        self._write(self._doc(boxes={"t": {"x": [[0, 1]]}}))
        self.assertIn("box.y,w,h", self._problem())

    def test_missing_alpha_track_is_reported(self):
        self._write(self._doc(tracks={}))
        self.assertIn("alpha", self._problem())

    def test_valid_trace_passes_gate(self):
        self._write(self._doc())
        self.assertIsNone(self._problem())

    def test_gate_turns_missing_trace_into_blocking_error(self):
        # The video path does not exist: the gate must stop before any decode.
        out = P._text_safety_qa(self.proj, os.path.join(self.proj, "absent.mp4"), self.ctx)
        blocking = [f for f in out if f["severity"] == "ERROR" and f["code"] == "text_safety_trace_unusable"]
        self.assertEqual(len(blocking), 1)
        self.assertIn("missing", blocking[0]["reason"])
        self.assertFalse([f for f in out if f["severity"] == "WARNING" and f["source"] == "qa"
                          and "safe_margin" in f["code"]])

    def test_gate_turns_malformed_trace_into_blocking_error(self):
        self._write("{bad")
        out = P._text_safety_qa(self.proj, os.path.join(self.proj, "absent.mp4"), self.ctx)
        self.assertEqual([f["severity"] for f in out if f["code"] == "text_safety_trace_unusable"], ["ERROR"])



class CanvasItemNormalizeTests(unittest.TestCase):
    """Canvas items from styles/lib/canvas-text.js reach text safety, never the validators."""

    def test_canvas_items_are_kept_apart_from_tracks(self):
        raw = {"fps": 30, "frames": 3, "duration": 0.1, "width": 1080, "height": 1920,
               "elements": [], "truncated": False, "stage_visible": [True] * 3,
               "reseek_mismatches": [], "tracks": {},
               "canvas_items": {"note:1990": {"kind": "text", "scene": "s1", "x": [10, 10, 10], "y": [5, 5, 5],
                                              "w": [40, 40, 40], "h": [20, 20, 20], "alpha": [0, 0.5, 1],
                                              "paint": [0, 0, 0]}}}
        doc = trace_mod.normalize(raw)
        self.assertEqual(doc["tracks"], {})
        it = doc["canvas_items"]["note:1990"]
        self.assertEqual((it["kind"], it["scene"]), ("text", "s1"))
        self.assertEqual(it["x"], prerender.compress([10, 10, 10]))
        self.assertEqual(it["alpha"], prerender.compress([0, 0.5, 1]))

    def test_schema_marks_canvas_items(self):
        self.assertGreaterEqual(trace_mod.SCHEMA, 3)


class SafeZonePlumbingTests(unittest.TestCase):
    """_text_safety_qa resolves the zone from meta.json and hands it to the checker."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ts-zone-")
        self.calls = []
        self._orig = (P.load_text_safety_trace, P.textsafety.post_render_findings)
        P.load_text_safety_trace = lambda project, ctx: ({}, None)
        P.textsafety.post_render_findings = lambda *a, **kw: self.calls.append(kw) or []

    def tearDown(self):
        P.load_text_safety_trace, P.textsafety.post_render_findings = self._orig
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _qa(self, meta, width, height):
        if meta is not None:
            with open(os.path.join(self.tmp, "meta.json"), "w", encoding="utf-8") as fh:
                json.dump(meta, fh)
        ctx = {"fps": 30, "width": width, "height": height, "frames": 30, "scenes": []}
        return P._text_safety_qa(self.tmp, os.path.join(self.tmp, "video.mp4"), ctx)

    def test_landscape_project_gets_the_legacy_zone(self):
        self._qa({"format": "landscape"}, 1920, 1080)
        self.assertEqual(self.calls[0]["zone"], P.textsafety.resolve_safe_zone(None, 1920, 1080))

    def test_social_project_gets_platform_zone(self):
        meta = {"profile": "social-short", "outputs": {"platforms": {"tiktok": {
            "enabled": True, "safe_zone": {"top": 270, "bottom": 672, "left": 72, "right": 150,
                                           "status": "provisional"}}}}}
        self._qa(meta, 1080, 1920)
        zone = self.calls[0]["zone"]
        self.assertEqual((zone["bottom"], zone["right"], zone["status"]), (672, 150, "provisional"))

    def test_provisional_zone_text_violation_is_blocking_error(self):
        """A provisional platform safe zone must not let text violations become publishable."""
        meta = {"profile": "social-short", "outputs": {"platforms": {"tiktok": {
            "enabled": True, "safe_zone": {"top": 270, "bottom": 672, "left": 72, "right": 150,
                                           "status": "provisional"}}}}}

        def _fake(*a, **kw):
            return [{
                "severity": "ERROR", "code": "safe_margin", "reason": "text near margin",
                "time": 1.0, "bbox": [0, 0, 10, 10], "owners": ["t"], "classification": "text",
                "edge": False, "zone_status": "provisional",
            }]

        P.textsafety.post_render_findings = _fake
        out = self._qa(meta, 1080, 1920)
        self.assertEqual([(f["severity"], f["code"]) for f in out], [("ERROR", "safe_margin")])
        self.assertEqual(out[0].get("observed", {}).get("zone_status"), "provisional")
        self.assertEqual(prerender.summarize(out)["status"], "FAIL")

    def test_invalid_zone_is_a_blocking_finding(self):
        meta = {"profile": "social-short", "outputs": {"platforms": {"tiktok": {
            "enabled": True, "safe_zone": {"top": -5}}}}}
        out = self._qa(meta, 1080, 1920)
        self.assertEqual([(f["severity"], f["code"]) for f in out], [("ERROR", "safe_zone_invalid")])
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
