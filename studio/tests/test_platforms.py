"""Social short-form (TikTok / Instagram Reels): presets, duration policy, publisher
identity and profiles, brand asset integrity, covers. Pure unless MS_RENDER_TESTS=1.

Publisher tests run against the shipped example-publisher; integrity tests also run
for every other publisher folder present in assets/brand/ (a private identity added
locally is checked the same way, and is never committed: .gitignore).

Run:  python3 -m unittest discover -s studio/tests -p test_platforms.py -v
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)

from design import publisher, typography  # noqa: E402
from review import text_safety  # noqa: E402
from studio import platforms as PL, production as P  # noqa: E402

EXAMPLE = publisher.EXAMPLE
BRAND = publisher.folder(EXAMPLE)
TNA = os.path.join(_ROOT, "templates", "tech-news-ar")
SOCIAL = os.path.join(_ROOT, "templates", "social-short-ar")
APPLY = os.path.join(TNA, "tools", "apply-brand.py")
RENDER = os.environ.get("MS_RENDER_TESTS") == "1"


def social_meta(**over):
    meta = PL.apply_presets(None, ["tiktok", "instagram_reels"], EXAMPLE)
    meta.update(over)
    return meta


def codes(findings, sev=None):
    return sorted(f["code"] for f in findings if sev is None or f["severity"] == sev)


def make_project(tmp, *, meta=None, storyboard=None, duration=25):
    """A social project from the real starter, lib and verified assets."""
    p = os.path.join(tmp, "p")
    os.makedirs(os.path.join(p, "assets", "brand"))
    shutil.copytree(os.path.join(TNA, "lib"), os.path.join(p, "lib"))
    shutil.copy(os.path.join(SOCIAL, "lib", "social.css"), os.path.join(p, "lib"))
    shutil.copytree(os.path.join(BRAND, "fonts"), os.path.join(p, "assets", "fonts"))
    shutil.copy(os.path.join(BRAND, "logo", "lockup-horizontal-1024.png"), os.path.join(p, "assets", "brand"))
    for name in ("hyperframes.json", "package.json"):
        shutil.copy(os.path.join(TNA, name), p)
    with open(os.path.join(SOCIAL, "starter-social.html"), encoding="utf-8") as fh:
        html = fh.read().replace('data-duration="25"', 'data-duration="%s"' % duration, 1)
    with open(os.path.join(p, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(html)
    with open(os.path.join(p, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(social_meta() if meta is None else meta, fh)
    with open(os.path.join(p, "storyboard.md"), "w", encoding="utf-8") as fh:
        fh.write(storyboard if storyboard is not None else
                 "# x\n\n## Hook\nHOOK_TYPE: question\nHOOK_VISUAL: an empty frame filling up\n"
                 "HOOK_LINE: لماذا يبقى المكان فارغا\nHOOK_CLAIM: none\nLANDS_BY: 1.0\nPAYOFF_AT: 20\n\n"
                 "## Duration\nPLANNED_S:   %s\nFITS_IDEA:   one idea, three beats\nEXCEPTION:   none\n\n"
                 "## Visual story\n" % duration)
    return p


def _ink_share(path):
    """Share of a PNG's height that carries opaque pixels (alpha > 32), via ffmpeg."""
    w, h = (int(v) for v in subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", path],
        capture_output=True, text=True).stdout.split(","))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "alphaextract", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True).stdout
    rows = [y for y in range(h) if max(raw[y * w:(y + 1) * w]) > 32]
    return (rows[-1] - rows[0] + 1) / float(h)


class PublisherProfileTests(unittest.TestCase):
    """Every publisher folder present (the example, plus any local private identity)."""

    def setUp(self):
        self.pubs = [publisher.load(n) for n in publisher.available()]
        self.assertIn(EXAMPLE, [p["id"] for p in self.pubs])

    def test_profile_shape(self):
        for pub in self.pubs:
            self.assertEqual(pub["profile"]["role"], "publisher", pub["id"])
            self.assertRegex(pub["handle"] or "", r"^@\w+$", pub["id"])
            self.assertTrue(pub["font"], pub["id"])
            for kind, rule in pub["checks"]["logoMin"].items():
                self.assertIn(rule[0], ("width", "height"), (pub["id"], kind))
                self.assertGreater(rule[1], 0, (pub["id"], kind))

    def test_every_recorded_hash_matches_its_file(self):
        for pub in self.pubs:
            sums = PL.verified_hashes(pub)
            self.assertTrue(sums, pub["id"])
            for digest, rel in sums.items():
                self.assertEqual(PL.sha256(os.path.join(pub["dir"], rel)), digest, (pub["id"], rel))

    def test_every_asset_file_is_recorded(self):
        for pub in self.pubs:
            recorded = set(PL.verified_hashes(pub).values())
            for base, _dirs, names in os.walk(pub["dir"]):
                for n in names:
                    rel = os.path.normpath(os.path.relpath(os.path.join(base, n), pub["dir"]))
                    if rel in ("SHA256SUMS", "SOURCES.md", "brand.json") or n.endswith(".txt"):
                        continue
                    self.assertIn(rel, recorded, (pub["id"], rel))

    def test_fonts_are_bundled_with_their_licence(self):
        for pub in self.pubs:
            fonts = os.path.join(pub["dir"], "fonts")
            names = os.listdir(fonts)
            self.assertTrue([n for n in names if n.endswith(".woff2")], pub["id"])
            for n in names:
                if n.endswith(".woff2"):
                    with open(os.path.join(fonts, n), "rb") as fh:
                        self.assertEqual(fh.read(4), b"wOF2", (pub["id"], n))
            lic = [n for n in names if n.startswith("OFL") and n.endswith(".txt")]
            self.assertTrue(lic, pub["id"])
            with open(os.path.join(fonts, lic[0]), encoding="utf-8") as fh:
                self.assertIn("SIL OPEN FONT LICENSE", fh.read().upper())

    def test_live_text_lockup_svgs_are_not_shipped(self):
        for pub in self.pubs:
            self.assertFalse([n for n in os.listdir(os.path.join(pub["dir"], "logo"))
                              if n.startswith("lockup") and n.endswith(".svg")], pub["id"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_mark_share_matches_the_verified_files(self):
        for pub in self.pubs:
            for n in sorted(os.listdir(os.path.join(pub["dir"], "logo"))):
                if not n.endswith(".png"):
                    continue
                kind, _variant, share = PL.logo_kind(n, pub["checks"])
                # Measurable where all the ink is the mark: the mark itself, or a file whose mark
                # spans its full height (a horizontal lockup). A stacked lockup's share is the
                # mark part only, which ink height cannot separate from the wordmark.
                if share is None or not (kind == "mark" or share == 1.0):
                    continue
                self.assertAlmostEqual(_ink_share(os.path.join(pub["dir"], "logo", n)), share, delta=0.02,
                                       msg="%s/%s" % (pub["id"], n))

    def test_example_publisher_is_neutral(self):
        pub = publisher.load(EXAMPLE)
        self.assertEqual((pub["handle"], pub["font"]), ("@your_handle", "Alexandria"))
        for name in ("SHA256SUMS", "SOURCES.md", "brand.json"):
            self.assertTrue(os.path.isfile(os.path.join(BRAND, name)), name)

    def test_example_fonts_are_the_template_fonts(self):
        for n in ("Alexandria-arabic.woff2", "Alexandria-latin.woff2", "OFL-Alexandria.txt"):
            self.assertEqual(PL.sha256(os.path.join(BRAND, "fonts", n)),
                             PL.sha256(os.path.join(TNA, "assets", "fonts", n)), n)

    def test_unknown_or_malformed_ids_have_no_profile(self):
        for bad in (None, "", "nobody", "../etc", "Example-Publisher", 7):
            self.assertIsNone(publisher.load(bad), bad)

    def test_private_identities_are_ignored_by_git(self):
        if not shutil.which("git") or not os.path.isdir(os.path.join(_ROOT, ".git")):
            self.skipTest("not a git checkout")
        res = subprocess.run(["git", "-C", _ROOT, "check-ignore", "-q", "assets/brand/someone-else/brand.json"])
        self.assertEqual(res.returncode, 0)
        res = subprocess.run(["git", "-C", _ROOT, "check-ignore", "-q", "assets/brand/%s/brand.json" % EXAMPLE])
        self.assertEqual(res.returncode, 1)


class PresetTests(unittest.TestCase):
    def test_both_presets_declare_the_portrait_master(self):
        for name in ("tiktok", "instagram_reels"):
            p = PL.load_preset(name)
            self.assertEqual((p["profile"], p["format"]), ("social-short", "portrait"))
            self.assertNotIn("publisher", p)                     # the publisher profile decides
            self.assertEqual(p["production"], {"fps": 30, "loudness_lufs": -16})
            self.assertEqual((p["narration"], p["narration_source"]["mode"]), ("required", "my_voice"))
            self.assertIsNone(p["narration_source"]["my_voice"]["file"])
            self.assertEqual(p["outputs"]["master"]["resolution"], "1080x1920")
            self.assertEqual(p["outputs"]["master"]["aspect_ratio"], "9:16")
            plat = p["outputs"]["platforms"][name]
            self.assertTrue(plat["enabled"])
            d = plat["duration"]
            self.assertEqual((d["target_s"], d["preferred_s"], d["max_s"]), (25, [15, 30], 30))
            self.assertEqual(PL.policy_problems(d), [])
            self.assertEqual(plat["safe_zone"]["status"], "provisional")
            self.assertIsNone(plat["safe_zone"]["source"])

    def test_platform_specific_values(self):
        tk = PL.load_preset("tiktok")["outputs"]["platforms"]["tiktok"]
        ig = PL.load_preset("instagram_reels")["outputs"]["platforms"]["instagram_reels"]
        self.assertEqual((tk["safe_zone"]["right"], ig["safe_zone"]["right"]), (150, 72))
        self.assertEqual(ig["cover"]["grid_crop"], "3:4")
        self.assertNotIn("grid_crop", tk["cover"])

    def test_merge_keeps_project_values_and_adds_both_platforms(self):
        meta = PL.apply_presets({"narration": "required", "brand": "anthropic"}, ["tiktok", "instagram_reels"])
        self.assertEqual((meta["narration"], meta["brand"]), ("required", "anthropic"))
        self.assertEqual(sorted(meta["outputs"]["platforms"]), ["instagram_reels", "tiktok"])

    def test_unknown_preset_is_rejected(self):
        with self.assertRaises(ValueError):
            PL.load_preset("youtube")

    def test_publisher_fills_identity_without_overwriting(self):
        meta = PL.apply_presets(None, ["tiktok"], EXAMPLE)
        self.assertEqual((meta["publisher"], meta["production"]["typography"]), (EXAMPLE, "Alexandria"))
        kept = PL.apply_presets({"production": {"typography": "X"}}, ["tiktok"], EXAMPLE)
        self.assertEqual(kept["production"]["typography"], "X")
        self.assertNotIn("publisher", PL.apply_presets(None, ["tiktok"]))
        with self.assertRaises(ValueError):
            PL.apply_presets(None, ["tiktok"], "nobody")

    def test_brief_reads_the_preset_as_portrait_30fps(self):
        with tempfile.TemporaryDirectory() as tmp:
            brief, _ = P.load_brief(make_project(tmp))
        self.assertEqual((brief["resolution"], brief["fps"]), ("1080x1920", 30))

    def test_union_safe_zone_matches_social_css(self):
        zone = text_safety.resolve_safe_zone(social_meta(), 1080, 1920)
        with open(os.path.join(SOCIAL, "lib", "social.css"), encoding="utf-8") as fh:
            css = fh.read()
        for side in ("top", "bottom", "left", "right"):
            self.assertIn("--safe-%s: %dpx;" % (side, zone[side]), css)
        self.assertEqual(zone["status"], "provisional")


class DurationPolicyTests(unittest.TestCase):
    PLAN = {"PLANNED_S": "25", "FITS_IDEA": "one idea", "EXCEPTION": "none"}
    APPROVED = {"justification": "three steps cannot be cut", "approved_by": "Reviewer",
                "approved_at": "2026-10-16T12:00:00+03:00"}

    def run_policy(self, duration, meta=None, plan=None):
        plan = dict(self.PLAN, PLANNED_S=str(duration)) if plan is None else plan
        return PL.duration_findings(meta or social_meta(), plan, duration)

    def test_boundaries(self):
        self.assertEqual(codes(self.run_policy(14.9)), ["duration_short", "duration_short"])
        for ok in (15, 25, 30):
            self.assertEqual(self.run_policy(ok), [], ok)
        self.assertEqual(set(codes(self.run_policy(30.1), "ERROR")), {"duration_over_max"})

    def test_target_is_never_a_gate(self):
        self.assertEqual(self.run_policy(17), [])

    def test_approved_exception_turns_error_into_info(self):
        out = self.run_policy(36, social_meta(duration_exception=self.APPROVED))
        self.assertEqual(codes(out, "ERROR"), [])
        self.assertIn("duration_exception_approved", codes(out, "INFO"))

    def test_incomplete_or_malformed_exception_is_not_approval(self):
        for exc in ({"justification": "x"}, dict(self.APPROVED, approved_at="yesterday"), "yes"):
            out = self.run_policy(36, social_meta(duration_exception=exc))
            self.assertIn("duration_over_max", codes(out, "ERROR"), exc)
            self.assertIn("duration_exception_invalid", codes(out, "ERROR"), exc)

    def test_storyboard_exception_requires_user_approval(self):
        plan = dict(self.PLAN, PLANNED_S="34", EXCEPTION="the case needs all five steps")
        self.assertIn("duration_exception_unapproved", codes(self.run_policy(34, plan=plan), "ERROR"))
        out = self.run_policy(34, social_meta(duration_exception=self.APPROVED), plan=plan)
        self.assertEqual(codes(out, "ERROR"), [])

    def test_missing_or_invalid_plan(self):
        self.assertIn("duration_block_missing", codes(PL.duration_findings(social_meta(), None, 25), "ERROR"))
        self.assertIn("duration_plan_invalid", codes(self.run_policy(25, plan=dict(self.PLAN, PLANNED_S="x"))))
        self.assertIn("duration_fit_unstated", codes(self.run_policy(25, plan=dict(self.PLAN, FITS_IDEA=""))))

    def test_plan_mismatch_warns(self):
        self.assertIn("duration_plan_mismatch", codes(self.run_policy(25, plan=dict(self.PLAN, PLANNED_S="22"))))

    def test_policy_is_data_not_code(self):
        meta = social_meta()
        for p in meta["outputs"]["platforms"].values():
            p["duration"].update(max_s=35, preferred_s=[15, 35])
        self.assertEqual(self.run_policy(33, meta), [])

    def test_invalid_policy_is_an_error(self):
        meta = social_meta()
        meta["outputs"]["platforms"]["tiktok"]["duration"]["target_s"] = 40   # above max_s
        self.assertIn("duration_policy_invalid", codes(self.run_policy(25, meta), "ERROR"))

    def test_no_enabled_platform(self):
        meta = social_meta()
        for p in meta["outputs"]["platforms"].values():
            p["enabled"] = False
        self.assertEqual(codes(self.run_policy(25, meta)), ["social_no_platform"])

    def test_storyboard_block_parsing_ignores_comments(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp, storyboard="## Duration\n<!-- PLANNED_S: 99 -->\nPLANNED_S:   24\n"
                                              "FITS_IDEA: a\nEXCEPTION:   none\n## Next\nPLANNED_S: 1\n")
            self.assertEqual(PL.storyboard_block(p, "Duration"),
                             {"PLANNED_S": "24", "FITS_IDEA": "a", "EXCEPTION": "none"})
            self.assertEqual(PL.composition_duration(p), 25.0)

    def test_narration_pace(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            ctx = {"fps": 30, "scenes": [{"id": "s1", "start": 0, "end": 300}]}
            def words(rate):
                step = int(1000 / rate)
                return {"words": [{"word": "w", "start_ms": i * step, "end_ms": i * step + step - 10}
                                  for i in range(12)]}
            for rate, expected in ((2.5, []), (3.2, ["narration_rushed"])):
                with open(os.path.join(p, "word-timings.json"), "w") as fh:
                    json.dump(words(rate), fh)
                self.assertEqual(codes(PL.narration_findings(p, ctx, social_meta())), expected, rate)


class PublisherVsSubjectTests(unittest.TestCase):
    def apply(self, profile, html, meta, *extra):
        path = os.path.join(BRAND, "brand.json") if profile == EXAMPLE else os.path.join(TNA, "brands", profile + ".json")
        return subprocess.run([sys.executable, APPLY, path, html, meta] + list(extra), capture_output=True, text=True)

    def test_subject_brand_and_publisher_coexist(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            html, meta = os.path.join(p, "index.html"), os.path.join(p, "meta.json")
            self.assertEqual(self.apply("anthropic", html, meta).returncode, 0)
            with open(html, encoding="utf-8") as fh:
                src = fh.read()
            with open(meta, encoding="utf-8") as fh:
                m = json.load(fh)
            self.assertIn("--brand-primary: #d97757;", src)        # subject identity in scenes
            self.assertIn("--pub-primary: #1F2933;", src)           # publisher layer untouched
            self.assertIn("--pub-radius: 0px;", src)
            self.assertEqual((m["brand"], m["publisher"]), ("anthropic", EXAMPLE))
            self.assertEqual(PL.identity_findings(p, m), [])
            self.assertEqual(self.apply(EXAMPLE, html, meta, "--as", "publisher").returncode, 0)
            with open(meta, encoding="utf-8") as fh:
                m = json.load(fh)
            self.assertEqual((m["brand"], m["publisher"], m["publisherCompany"]),
                             ("anthropic", EXAMPLE, "Your Publisher"))

    def test_publisher_and_font_are_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            meta = social_meta()
            meta["publisher"] = "anthropic"                 # a subject brand, not a publisher profile
            self.assertEqual(codes(PL.identity_findings(p, meta), "ERROR"), ["publisher_missing"])
            meta = social_meta()
            meta["production"]["typography"] = "Some Other Font"
            self.assertEqual(codes(PL.identity_findings(p, meta), "ERROR"), ["social_font"])

    def test_altered_logo_or_font_fails_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            self.assertEqual(PL.identity_findings(p, social_meta()), [])
            with open(os.path.join(p, "assets", "brand", "lockup-horizontal-1024.png"), "ab") as fh:
                fh.write(b"\0")
            with open(os.path.join(p, "assets", "fonts", "Alexandria-arabic.woff2"), "ab") as fh:
                fh.write(b"\0")
            self.assertEqual(codes(PL.identity_findings(p, social_meta()), "ERROR"),
                             ["brand_font_unverified", "brand_logo_unverified"])

    def test_social_build_findings_are_clean_for_the_starter(self):
        with tempfile.TemporaryDirectory() as tmp:          # default my_voice: the recording is required
            self.assertEqual(codes(PL.build_findings(make_project(tmp))), ["narration_recording_missing"])
        with tempfile.TemporaryDirectory() as tmp:
            meta = social_meta(narration="off")
            meta["narration_source"]["mode"] = "none"
            self.assertEqual(PL.build_findings(make_project(tmp, meta=meta)), [])


class TypographyTests(unittest.TestCase):
    def test_publisher_font_is_required_primary_and_bundled(self):
        with tempfile.TemporaryDirectory() as tmp:
            rep = typography.static_font_report(make_project(tmp))
        self.assertEqual((rep["required_family"], rep["required_source"]), ("Alexandria", "meta.production.typography"))
        self.assertEqual((rep["primary_family"], rep["status"]), ("Alexandria", "bundled"))

    @unittest.skipUnless(RENDER, "set MS_RENDER_TESTS=1 (needs npx hyperframes and Chrome)")
    def test_publisher_font_loads_in_the_render_browser(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = typography.render_font_check(make_project(tmp))
        self.assertEqual(res["status"], "loaded", res)


class NonSocialIsolationTests(unittest.TestCase):
    def test_non_social_projects_get_no_social_findings(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp, meta={"format": "portrait", "brand": "generic"}, storyboard="")
            self.assertEqual(PL.build_findings(p), [])
            self.assertEqual(PL.qa_findings(p, os.path.join(p, "renders", "video.mp4"),
                                            {"fps": 30, "frames": 750, "width": 1080, "height": 1920,
                                             "scenes": []}), [])
            self.assertEqual(PL.trace_selectors(p), {})
            spec = {"trace": {"selectors": {"x": "#x"}}}
            self.assertEqual(P.trace_selectors(p, spec), {"x": "#x"})
            self.assertFalse(PL.covers(p)["ok"])

    def test_storyboard_joins_the_production_hash_only_for_social(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp, meta={"format": "portrait"})
            h = P.production_hash(p)
            with open(os.path.join(p, "storyboard.md"), "a") as fh:
                fh.write("edit\n")
            self.assertEqual(P.production_hash(p), h)
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            h = P.production_hash(p)
            with open(os.path.join(p, "storyboard.md"), "a") as fh:
                fh.write("edit\n")
            self.assertNotEqual(P.production_hash(p), h)


W, H = 1080, 1920
PAPER, NAVY_ACTIVE, NAVY = 245, 22, 32


def canvas(bg, rects=(), ink=NAVY):
    buf = bytearray([bg]) * (W * H)
    for x0, y0, x1, y1 in rects:
        for y in range(y0, y1):
            buf[y * W + x0:y * W + x1] = bytes([ink]) * (x1 - x0)
    return bytes(buf)


class LogoRenderTests(unittest.TestCase):
    LOCKUP = (260, 900, 820, 1036)        # 560 x 136, like the starter end card

    def check(self, gray, box=LOCKUP, kind="lockup-horizontal", variant="color", share=1.0):
        return PL.logo_render_findings("logo", kind, variant, box, gray, W, H, 23.0, share)

    def test_correct_lockup_passes(self):
        self.assertEqual(self.check(canvas(PAPER, [self.LOCKUP])), [])

    def test_logo_below_minimum_size(self):
        box = (400, 900, 700, 973)        # 300 px wide < 333
        self.assertEqual(codes(self.check(canvas(PAPER, [box]), box)), ["logo_too_small"])
        mark = (500, 900, 554, 960)       # 60 px tall < 67
        self.assertEqual(codes(self.check(canvas(PAPER, [mark]), mark, "mark")), ["logo_too_small"])
        png = (500, 900, 600, 1000)       # 100 px PNG box, glyph 64 px < 67
        self.assertEqual(codes(self.check(canvas(PAPER, [(518, 918, 582, 982)]), png, "mark", share=0.64)),
                         ["logo_too_small"])

    def test_clear_space_intrusion(self):
        cta = (260, 1046, 820, 1090)      # text 10 px under the lockup; 1u = 27 px
        self.assertEqual(codes(self.check(canvas(PAPER, [self.LOCKUP, cta]))), ["logo_clear_space"])
        far = (260, 1100, 820, 1140)
        self.assertEqual(codes(self.check(canvas(PAPER, [self.LOCKUP, far]))), [])

    def test_variant_against_background(self):
        self.assertEqual(codes(self.check(canvas(NAVY_ACTIVE))), ["logo_variant_mismatch"])
        self.assertEqual(codes(self.check(canvas(PAPER), variant="white")), ["logo_variant_mismatch"])
        self.assertEqual(self.check(canvas(NAVY_ACTIVE), variant="white"), [])

    def test_logo_kind_from_verified_file(self):
        self.assertEqual(PL.logo_kind("logo/lockup-stacked-white-1024.png"), ("lockup-stacked", "white", 0.5))
        self.assertEqual(PL.logo_kind("logo/mark.svg"), ("mark", "color", 1.0))
        self.assertEqual(PL.logo_kind("logo/avatar-master-1024.png"), ("avatar", "color", None))

    def test_avatar_has_no_clear_space_check(self):
        box = (300, 700, 780, 1180)
        self.assertEqual(self.check(canvas(PAPER, [(0, 1185, 1080, 1200)]), box, "avatar", share=None), [])

    def test_rules_come_from_the_publisher_profile(self):
        strict = dict(publisher.DEFAULT_CHECKS, logoMin={"lockup-horizontal": ["width", 600]})
        self.assertEqual(codes(PL.logo_render_findings("logo", "lockup-horizontal", "color", self.LOCKUP,
                                                       canvas(PAPER, [self.LOCKUP]), W, H, 23.0, 1.0, strict)),
                         ["logo_too_small"])
        custom = dict(publisher.DEFAULT_CHECKS, logoKinds=["badge"], markShare={"badge.png": 0.8})
        self.assertEqual(PL.logo_kind("logo/badge-white.png", custom), ("badge", "white", 0.8))


class HandleAndCoverTests(unittest.TestCase):
    def test_contrast_ratio(self):
        box = (100, 1200, 400, 1240)
        dark_on_paper = PL._region(canvas(PAPER, [(120, 1210, 380, 1230)], NAVY), W, H, box)
        faint = PL._region(canvas(PAPER, [(120, 1210, 380, 1230)], 214), W, H, box)   # #d6d4cf on paper
        self.assertGreater(PL.contrast_ratio(dark_on_paper), 10)
        self.assertLess(PL.contrast_ratio(faint), PL.HANDLE_MIN_CONTRAST)

    def test_instagram_cover_crop_violation(self):
        crop = PL.grid_crop_box(W, H, "3:4")
        inside = {"line": (100, 300, 980, 420)}
        above = {"line": (100, 150, 980, 260)}          # above y 240: cut by the profile grid
        self.assertEqual(PL.cover_crop_findings("instagram_reels", 60, 30, inside, crop), [])
        out = PL.cover_crop_findings("instagram_reels", 60, 30, above, crop)
        self.assertEqual(codes(out, "ERROR"), ["cover_text_cropped"])

    def test_padding_is_a_warning_never_a_rejection(self):
        holds = [{"start": 5.0, "end": 9.5, "duration": 4.5}, {"start": 12.0, "end": 14.0, "duration": 2.0}]
        out = PL.padding_findings(holds, social_meta())
        self.assertEqual([(f["severity"], f["code"]) for f in out], [("WARNING", "duration_padding")])
        meta = social_meta()
        for p in meta["outputs"]["platforms"].values():
            p["duration"]["max_hold_s"] = 5.0
        self.assertEqual(PL.padding_findings(holds, meta), [])
        self.assertEqual(codes(PL.duration_findings(social_meta(), {"PLANNED_S": "18", "FITS_IDEA": "x",
                                                                   "EXCEPTION": "none"}, 18), "ERROR"), [])


class ConsistentAssetTests(unittest.TestCase):
    def test_unmarked_verified_logo_and_redrawn_logo(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            with open(os.path.join(p, "index.html"), encoding="utf-8") as fh:
                html = fh.read()
            html = html.replace(' data-brand-logo src="assets/brand/lockup', ' src="assets/brand/lockup')
            html = html.replace('<div class="g-chrome-bottom"', '<svg id="fake" data-brand-logo></svg><div class="g-chrome-bottom"')
            with open(os.path.join(p, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(html)
            self.assertEqual(codes(PL.identity_findings(p, social_meta()), "ERROR"),
                             ["brand_logo_not_file", "brand_logo_unmarked"])


class PublishGateTests(unittest.TestCase):
    BREAKDOWN = {"accuracy_sourcing": 30, "hook_editorial_clarity": 20, "asset_quality": 10,
                 "brand_identity_fit": 10, "arabic_rtl_quality": 10, "technical_validation": 5}
    VISUAL = {"score": 15, "source": "human_review"}

    def test_missing_hook_review_blocks_ready_to_publish(self):
        from review import quality
        self.assertTrue(quality.score(self.BREAKDOWN, self.VISUAL)["ready_to_publish"])        # non-social
        for status, decision in (("approved", "ready_to_publish"), ("pending", "minor_review_required"),
                                 ("invalid", "minor_review_required"), ("rejected", "do_not_publish")):
            res = quality.score(self.BREAKDOWN, self.VISUAL, hook_review=status)
            self.assertEqual((res["decision"], res["hook_review_status"]), (decision, status))

    def test_run_record_needs_approved_hook_review(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("crr", os.path.join(_ROOT, "tools", "check-run-record.py"))
        crr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(crr)
        base = {"started_at": "2026-10-16T10:00:00+03:00", "ended_at": "2026-10-16T11:00:00+03:00",
                "total_production_seconds": 3600, "quality_score": 95, "render_retries": 0,
                "manual_interventions": 0}
        self.assertEqual(crr.problems(base), [])                                                 # non-social
        social = dict(base, profile="social-short", ready_to_publish=True)
        self.assertTrue(crr.problems(dict(social, hook_review_status="pending")))
        self.assertTrue(crr.problems(social))
        self.assertEqual(crr.problems(dict(social, hook_review_status="approved")), [])

    def test_qa_review_findings(self):
        self.assertEqual(codes(PL._review_findings(social_meta()), "INFO"), ["hook_review_pending"])
        self.assertEqual(codes(PL._review_findings(social_meta(hook_review={"status": "rejected"}))),
                         ["hook_review_invalid"])


class CoverTests(unittest.TestCase):
    def test_plan_defaults_to_the_landed_hook_and_clamps(self):
        plan = PL.cover_plan(social_meta(), 25.0)
        self.assertEqual([(c["platform"], c["time_s"], c["grid_crop"]) for c in plan],
                         [("instagram_reels", 2.0, "3:4"), ("tiktok", 2.0, None)])
        meta = social_meta()
        meta["outputs"]["platforms"]["tiktok"]["cover"]["time_s"] = 99
        self.assertLess(PL.cover_plan(meta, 25.0)[1]["time_s"], 25.0)

    def test_grid_crop_math(self):
        self.assertEqual(PL.grid_crop_box(1080, 1920, "3:4"), (1080, 1440, 0, 240))
        self.assertEqual(PL.grid_crop_box(1080, 1920, "1:1"), (1080, 1080, 0, 420))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_covers_with_a_relative_project_path(self):
        def fake_snapshot(project, times, out_dir, timeout=600):
            os.makedirs(out_dir, exist_ok=True)
            png = os.path.join(out_dir, "frame-00.png")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=white:s=1080x1920",
                            "-frames:v", "1", png], check=True)
            return {"ok": True, "files": [png], "sheets": [], "reason": None}
        orig = P.snapshot
        P.snapshot = fake_snapshot
        cwd = os.getcwd()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                make_project(tmp)
                os.chdir(tmp)
                try:
                    res = PL.covers("p")
                finally:
                    os.chdir(cwd)   # leave before cleanup: Windows cannot remove the cwd
        finally:
            os.chdir(cwd)
            P.snapshot = orig
        self.assertTrue(res["ok"], res)
        self.assertEqual({c["platform"]: c.get("grid", {}).get("size") for c in res["covers"]},
                         {"instagram_reels": [1080, 1440], "tiktok": None})

    @unittest.skipUnless(RENDER, "set MS_RENDER_TESTS=1 (needs npx hyperframes and Chrome)")
    def test_covers_are_written_from_the_composition(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            res = PL.covers(p)
            self.assertTrue(res["ok"], res)
            by = {c["platform"]: c for c in res["covers"]}
            self.assertEqual(by["tiktok"]["size"], [1080, 1920])
            self.assertEqual(by["instagram_reels"]["grid"]["size"], [1080, 1440])


if __name__ == "__main__":
    unittest.main()
