"""Hook Gate (design/hook.py): storyboard + composition checks, pure render checks,
human review status. Synthetic projects only.

Run:  python3 -m unittest discover -s design/tests -p test_hook.py -v
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)

from design import hook  # noqa: E402

HOOK = """## Hook
HOOK_TYPE:   question
HOOK_VISUAL: a shop front with no customers
HOOK_LINE:   لماذا لا يدخل أحد؟
HOOK_CLAIM:  none
LANDS_BY:    1.2
PAYOFF_AT:   18
"""
HOOK_SCENE = ('<section id="s1" class="clip" data-visual="footage" data-start="0" data-duration="20">'
              '<video id="shop" data-hook-visual src="assets/a.mp4"></video>'
              '<p id="line" data-hook-line>لماذا لا يدخل أحد؟</p></section>')
END_SCENE = ('<section id="end" class="clip" data-visual="object" data-start="22.5" data-duration="2.5">'
             '<img id="logo" data-brand-logo src="assets/brand/lockup-horizontal-1024.png" alt="" />'
             '<p id="endHandle">@your_handle</p></section>')
HANDLE = '<span id="chromeHandle" class="t-handle">@your_handle</span>'
META = {"publisher": "example-publisher"}   # handle: @your_handle (assets/brand/example-publisher)
APPROVAL = {"justification": "a quote is the story", "approved_by": "Reviewer", "approved_at": "2026-10-16T10:00:00+03:00"}


def project(tmp, *, scenes=HOOK_SCENE + END_SCENE, extra=HANDLE, storyboard=HOOK, research=None):
    with open(os.path.join(tmp, "index.html"), "w", encoding="utf-8") as fh:
        fh.write('<html><body><div id="root" data-composition-id="main" data-duration="25">%s%s</div>'
                 '</body></html>' % (scenes, extra))
    with open(os.path.join(tmp, "storyboard.md"), "w", encoding="utf-8") as fh:
        fh.write("# x\n\n" + storyboard + "\n## Duration\nPLANNED_S: 25\n")
    if research is not None:
        with open(os.path.join(tmp, "research.md"), "w", encoding="utf-8") as fh:
            fh.write(research)
    return tmp


def codes(findings, sev="ERROR"):
    return sorted(f["code"] for f in findings if f["severity"] == sev)


class StaticHookTests(unittest.TestCase):
    def check(self, meta=None, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            return hook.static_findings(project(tmp, **kw), dict(META, **(meta or {})))

    def test_valid_visual_hook_passes(self):
        self.assertEqual(self.check(), [])

    def test_missing_block(self):
        self.assertIn("hook_block_missing", codes(self.check(storyboard="")))

    def test_hook_landing_after_two_seconds(self):
        self.assertIn("hook_lands_late", codes(self.check(storyboard=HOOK.replace("1.2", "2.5"))))

    def test_payoff_must_follow_the_hook_and_precede_the_end(self):
        for bad in ("1.0", "30"):
            self.assertIn("hook_payoff_invalid", codes(self.check(storyboard=HOOK.replace("PAYOFF_AT:   18",
                                                                                          "PAYOFF_AT: " + bad))))

    def test_hook_that_starts_late(self):
        late = HOOK_SCENE.replace('data-start="0"', 'data-start="0.6"')
        self.assertIn("hook_starts_late", codes(self.check(scenes=late + END_SCENE)))

    def test_logo_only_introduction(self):
        intro = ('<section id="intro" class="clip" data-visual="object" data-start="0" data-duration="2">'
                 '<img id="logo0" data-brand-logo src="assets/brand/mark.svg" alt="" /></section>')
        found = codes(self.check(scenes=intro + HOOK_SCENE.replace('data-start="0"', 'data-start="2"')))
        self.assertIn("hook_logo_intro", found)
        self.assertIn("hook_visual_unmarked", found)

    def test_persistent_logo_outside_scenes_is_an_intro(self):
        found = codes(self.check(extra=HANDLE + '<img id="bug" data-brand-logo src="assets/brand/mark.svg" />'))
        self.assertIn("hook_logo_intro", found)

    def test_text_only_hook_needs_approval(self):
        text = ('<section id="s1" class="clip" data-visual="text" data-start="0" data-duration="20">'
                '<p id="line" data-hook-line data-hook-visual>لماذا لا يدخل أحد؟</p></section>')
        self.assertEqual(codes(self.check(scenes=text + END_SCENE)), ["hook_text_only", "hook_visual_is_text"])
        self.assertEqual(codes(self.check({"hook_text_only": APPROVAL}, scenes=text + END_SCENE)), [])
        self.assertIn("hook_text_only_invalid",
                      codes(self.check({"hook_text_only": {"justification": "x"}}, scenes=text + END_SCENE)))

    def test_marked_visual_must_be_visual(self):
        scene = HOOK_SCENE.replace('<video id="shop" data-hook-visual src="assets/a.mp4"></video>',
                                   '<p id="shop" data-hook-visual>متجر</p>')
        self.assertIn("hook_visual_is_text", codes(self.check(scenes=scene + END_SCENE)))

    def test_root_level_timed_video_can_carry_the_hook(self):
        video = ('<video id="shop" class="clip" data-hook-visual data-start="0" data-duration="10" '
                 'src="assets/a.mp4" muted playsinline></video>')
        scene = HOOK_SCENE.replace('<video id="shop" data-hook-visual src="assets/a.mp4"></video>', "")
        self.assertEqual(self.check(scenes=video + scene + END_SCENE), [])

    def test_markers_need_ids(self):
        scene = HOOK_SCENE.replace('<video id="shop" data-hook-visual', '<video data-hook-visual')
        self.assertIn("hook_marker_needs_id", codes(self.check(scenes=scene + END_SCENE)))

    def test_generic_opener(self):
        sb = HOOK.replace("لماذا لا يدخل أحد؟", "في هذا الفيديو نشرح")
        self.assertIn("hook_generic_opener", codes(self.check(storyboard=sb)))

    def test_hook_line_needs_a_marked_element(self):
        scene = HOOK_SCENE.replace(" data-hook-line", "")
        self.assertIn("hook_line_unmarked", codes(self.check(scenes=scene + END_SCENE)))
        sb = HOOK.replace("HOOK_LINE:   لماذا لا يدخل أحد؟", "HOOK_LINE:   none")
        self.assertNotIn("hook_line_unmarked", codes(self.check(scenes=scene + END_SCENE, storyboard=sb)))

    def test_hook_claim_must_be_verified(self):
        sb = HOOK.replace("HOOK_CLAIM:  none", "HOOK_CLAIM:  C2")
        research = "| C# | Claim |\n|---|---|\n| C1 | real claim | primary |\n| C2 | [[claim]] | x |\n"
        self.assertIn("hook_claim_unverified", codes(self.check(storyboard=sb, research=research)))
        self.assertNotIn("hook_claim_unverified",
                         codes(self.check(storyboard=sb.replace("C2", "C1"), research=research)))

    def test_handle_comes_from_the_publisher_profile(self):
        self.assertEqual(hook.handle_of(META), "@your_handle")
        self.assertIsNone(hook.handle_of({"publisher": "nobody"}))
        with tempfile.TemporaryDirectory() as tmp:
            out = hook.static_findings(project(tmp), {"publisher": "nobody"})
        self.assertIn("handle_missing", codes(out))

    def test_handle_required(self):
        self.assertIn("handle_missing", codes(self.check(scenes=HOOK_SCENE, extra="")))

    def test_selectors_cover_every_marked_element(self):
        with tempfile.TemporaryDirectory() as tmp:
            sel = hook.trace_selectors(hook.load_composition(project(tmp), "@your_handle"))
        self.assertEqual(sel, {"shop": "#shop", "line": "#line", "logo": "#logo",
                               "endHandle": "#endHandle", "chromeHandle": "#chromeHandle"})

    def test_selectors_include_every_media_element_with_an_id(self):
        extra = HANDLE + '<video id="b2" class="clip" data-start="4" data-duration="2" src="b.mp4" muted></video>'
        with tempfile.TemporaryDirectory() as tmp:
            sel = hook.trace_selectors(hook.load_composition(project(tmp, extra=extra), "@your_handle"))
        self.assertEqual(sel["b2"], "#b2")


def states(tracks):
    """tracks: {key: [(frame, alpha, box)]} step functions → state(key, frame)."""
    def state(key, f):
        if key not in tracks:
            return None, None
        cur = (None, None)
        for frame, a, box in tracks[key]:
            if frame <= f:
                cur = (a, box)
        return cur
    return state


BIG = (0, 400, 1080, 1400)


class RenderHookTests(unittest.TestCase):
    def run_gate(self, tracks, lands_by=1.2, line=("line",), logos=("logo",)):
        return hook.render_findings(states(tracks), fps=30, frames=750, width=1080, height=1920,
                                    lands_by=lands_by, visual_ids=["shop"], line_ids=list(line),
                                    logo_ids=list(logos))

    def base(self, **over):
        t = {"shop": [(0, 1.0, BIG)], "line": [(0, 0.6, BIG), (20, 1.0, BIG)],
             "logo": [(0, 0.0, BIG), (676, 1.0, BIG)]}
        t.update(over)
        return t

    def test_valid_visual_hook(self):
        self.assertEqual(self.run_gate(self.base()), [])

    def test_hook_visual_that_starts_late(self):
        out = self.run_gate(self.base(shop=[(0, 0.0, BIG), (18, 1.0, BIG)]))
        self.assertEqual(codes(out), ["hook_visual_late"])
        self.assertIn("0.60s", out[0]["detail"])

    def test_empty_first_frame(self):
        out = self.run_gate(self.base(shop=[(0, 0.0, BIG), (90, 1.0, BIG)], line=[(0, 0.0, BIG)]))
        self.assertEqual(codes(out), ["hook_line_late", "hook_not_landed", "hook_visual_late"])

    def test_hook_exceeding_two_seconds(self):
        out = self.run_gate(self.base(line=[(0, 0.6, BIG), (75, 1.0, BIG)]), lands_by=2.5)
        self.assertEqual(codes(out), ["hook_line_late"])     # LANDS_BY is capped at 2.0 s

    def test_logo_visible_before_two_seconds(self):
        out = self.run_gate(self.base(logo=[(0, 0.0, BIG), (30, 1.0, BIG)]))
        self.assertEqual(codes(out), ["hook_logo_intro"])

    def test_small_visual_is_advisory(self):
        out = self.run_gate(self.base(shop=[(0, 1.0, (500, 900, 600, 1000))]))
        self.assertEqual(codes(out), [])
        self.assertEqual(codes(out, "WARNING"), ["hook_visual_small"])

    def test_untraced_marker_is_an_error(self):
        out = self.run_gate(self.base(), line=("line", "ghost"))
        self.assertIn("hook_untraced", codes(out))


class ReviewStatusTests(unittest.TestCase):
    ANSWERS = {k: True for k in hook.REVIEW_ANSWERS}

    def status(self, review):
        return hook.review_status({"hook_review": review} if review is not None else {})

    def test_missing_human_approval_is_pending(self):
        self.assertEqual(self.status(None), ("pending", []))

    def test_approved_and_rejected(self):
        ok = {"status": "approved", "reviewer": "Reviewer", "at": "2026-10-16T10:00:00+03:00", "answers": self.ANSWERS}
        self.assertEqual(self.status(ok), ("approved", []))
        self.assertEqual(self.status(dict(ok, status="rejected"))[0], "rejected")

    def test_incomplete_or_contradictory_review_is_invalid(self):
        base = {"status": "approved", "reviewer": "Reviewer", "at": "2026-10-16T10:00:00+03:00"}
        self.assertEqual(self.status(dict(base, answers={}))[0], "invalid")
        self.assertEqual(self.status(dict(base, answers=dict(self.ANSWERS, no_clickbait=False)))[0], "invalid")
        self.assertEqual(self.status(dict(base, reviewer="", answers=self.ANSWERS))[0], "invalid")
        self.assertEqual(self.status("yes")[0], "invalid")


if __name__ == "__main__":
    unittest.main()
